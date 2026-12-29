"""Auswahlhilfe für die Teamvorschau (0.99.109): welche drei (Doppel: vier) des Teams gegen die sechs des Gegners. Ohne Datenbank.

Eine eigene Faustregel, keine Siegchance; Herleitung und Offenes in docs/formeln.md („Auswahlhilfe“). Je Paar zählt das Duell:
wie viele Treffer das eigene Pokémon mit seiner besten Attacke braucht, wie viele der Gegner, und wer zuerst angreift.
"""
from itertools import combinations
from math import ceil, comb

STAND = 1                # Fassung der Regel; ändert sich etwas an duell, bewerte oder den Gewichten, erhöhen (alte Wertungen sind dann nicht vergleichbar)
GROESSE = {"einzel": 3, "doppel": 4}
TREFFER_MAX = 6          # mehr Treffer entscheiden kein Duell mehr
TEMPO = 0.5              # Vorsprung des Schnelleren in Treffern
BESTE, ZWEITE = 0.7, 0.3 # Gewicht der besten und der zweitbesten Antwort auf einen Gegner
NOETIG = 30              # so viele Kämpfe mit Wertung, bevor pruefe() ein Urteil abgibt
ZUFALL = 0.1             # so wahrscheinlich darf ein Unterschied höchstens Zufall sein, damit er zählt


def treffer(prozent):
    """Treffer bis zum K.O. bei durchschnittlichem Schaden in Prozent der KP; None: über TREFFER_MAX oder keine Wirkung."""
    n = ceil(100 / prozent) if prozent > 0 else TREFFER_MAX + 1
    return n if n <= TREFFER_MAX else None


def duell(ich, er, tempo):
    """Wert eines Duells von −1 (verloren) bis 1 (gewonnen). ich, er: Treffer bis zum K.O. (None: gar nicht), tempo: 1, wenn das eigene
    Pokémon schneller ist, −1 wenn langsamer, 0 bei Gleichstand. Können beide nichts ausrichten, ist es offen (0)."""
    if ich is None and er is None:
        return 0.0
    a, b = ich or TREFFER_MAX + 1, er or TREFFER_MAX + 1
    return round(max(-1.0, min(1.0, (b - a + TEMPO * tempo) / max(a, b))), 3)


def bewerte(werte, g):
    """Eine Gruppe g (Plätze) gegen alle Gegner: {slots, wertung, antworten, offen, _s}, siehe waehle. _s: ungerundete Summe."""
    summe, antworten, offen = 0.0, [], []
    for k in range(len(werte[0])):
        reihe = sorted(g, key=lambda i: -werte[i][k])
        beste, zweite = werte[reihe[0]][k], werte[reihe[1]][k] if len(reihe) > 1 else werte[reihe[0]][k]
        summe += BESTE * beste + ZWEITE * zweite
        antworten.append(reihe[0])
        if beste <= 0:
            offen.append(k)
    return {"slots": list(g), "wertung": round(50 + 50 * summe / len(werte[0])), "antworten": antworten, "offen": offen, "_s": summe}


def waehle(werte, groesse, mega=(), n=3):
    """Die n besten Gruppen: [{slots, wertung, antworten, offen}]. werte: je Mitglied die Duelle gegen jeden Gegner; mega: Mitglieder mit
    Mega-Entwicklung, davon höchstens eins je Gruppe, solange es solche Gruppen gibt. wertung: 0 bis 100. antworten: je Gegner der
    Platz mit dem besten Duell; offen: Gegner, gegen die keiner der Gruppe das Duell gewinnt."""
    if not werte or not werte[0]:
        return []
    gruppen = list(combinations(range(len(werte)), min(groesse, len(werte))))
    gruppen = [g for g in gruppen if sum(i in mega for i in g) <= 1] or gruppen
    out = [bewerte(werte, g) for g in gruppen]
    out.sort(key=lambda x: (-x["_s"], x["slots"]))
    return [{k: v for k, v in x.items() if k != "_s"} for x in out[:n]]


def fisher(a, n, b, m):
    """Einseitiger exakter Test nach Fisher: Wie wahrscheinlich wären in der ersten Gruppe (n Kämpfe) mindestens a Siege, wenn sich die
    a + b Siege rein zufällig auf beide Gruppen (n und m Kämpfe) verteilten?"""
    siege = a + b
    return sum(comb(n, i) * comb(m, siege - i) for i in range(a, min(n, siege) + 1) if siege - i <= m) / comb(n + m, siege)


def pruefe(kaempfe):
    """Taugt die Faustregel? kaempfe: [(Wertung der eingesetzten Gruppe, gewonnen, Vorschlag befolgt)]. {kaempfe, noetig, grenze, oben, unten,
    gefolgt, anders: je {kaempfe, siege}, urteil} oder None ohne Kämpfe. oben: Wertung über grenze (dem Median), unten: der Rest. urteil:
    wenig (unter NOETIG Kämpfe), hilft (oben gewinnt öfter, und das ist kaum Zufall), schadet (umgekehrt) oder offen."""
    if not kaempfe:
        return None
    werte = sorted(w for w, _, _ in kaempfe)
    grenze = werte[(len(werte) - 1) // 2]
    teil = lambda pred: {"kaempfe": sum(1 for x in kaempfe if pred(x)), "siege": sum(1 for x in kaempfe if pred(x) and x[1])}
    oben, unten = teil(lambda x: x[0] > grenze), teil(lambda x: x[0] <= grenze)
    a, n, b, m = oben["siege"], oben["kaempfe"], unten["siege"], unten["kaempfe"]
    urteil = "wenig" if len(kaempfe) < NOETIG else "hilft" if fisher(a, n, b, m) <= ZUFALL else "schadet" if fisher(b, m, a, n) <= ZUFALL else "offen"
    return {"kaempfe": len(kaempfe), "noetig": NOETIG, "grenze": grenze, "oben": oben, "unten": unten,
            "gefolgt": teil(lambda x: x[2]), "anders": teil(lambda x: not x[2]), "urteil": urteil}
