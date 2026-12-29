"""HOME-Boxen (0.75.0): die Sammlung in Pokémon HOME als Living Dex in Boxen zu 30, mit Lücken und freien Plätzen.

Seit 0.91.0 mit Spiel (p spiel): die Arten oder Formen seines Pokédex in dessen Reihenfolge (fortschritt.vertreter), die
Nummer im Spiel als nr, belegt nach den Marken dieses Spiels; „in“ nennt dann auch HOME. Ohne Spiel oder mit HOME wie
bisher nach Nationaldex.

Teil des Pakets app.abfragen; alle Namen sind auch dort erreichbar. Grundlage sind die Marken in HOME (gefangen, schillernd),
wie in „Fortschritt“ und „Was fehlt mir noch“. Es gibt keine eigenen Boxen in user.db: Die Einteilung folgt der Nummer im
Nationaldex, so wie man eine Living Dex in HOME einsortiert; wo ein Pokémon hingehört, sagt sein Platz (Box, Reihe, Spalte).

- Arten: ein Platz je Art (die Standardform). Belegt ist er, sobald eine Form der Art in HOME gefangen ist.
- Formen: ein Platz je Form, die HOME lagert (keine Kampfform, nichts aus spiele.HOME_NICHT_LAGERBAR); die Formen einer Art
  folgen ihrer Standardform. Formen aus spiele.HOME_FRAGLICH stehen getrennt und zählen nicht.
- Shiny: belegt ist ein Platz erst mit der Marke „schillernd“ in HOME.

Für jeden leeren Platz nennt die Antwort die Spiele, in denen die Art (bei Formen: die Form) als gefangen markiert ist (mit
Shiny: als schillernd). Die Marken nennen mögliche Ausgangsorte. Größe der Boxen und Plätze im Plan: spiele.HOME_BOX,
spiele.HOME_PLAETZE (Quellen in docs/formeln.md).
"""
import re

from .. import db, fehler, spiele

from .basis import HOME, data, form_types, game_of
from .fortschritt import vertreter
from .karten import shiny_locks

MODI = (("arten", "Arten"), ("formen", "mit Formen"))
_FRAGLICH = re.compile(spiele.HOME_FRAGLICH)


def lagerbar(f):
    """Lagert HOME diese Form als eigenen Platz? True, False oder None (nicht belegt: spiele.HOME_FRAGLICH)."""
    if not f["relevant"] or f["kampfform"] or f["mega"] or f["kennung"] in spiele.HOME_NICHT_LAGERBAR:
        return False
    if _FRAGLICH.search(f["kennung"] or ""):
        return None
    return True


def _marken(tabelle):
    """{Spiel: {Form}} einer Marke (gefangen oder schillernd) aus user.db, in einer Abfrage."""
    out = {}
    con = db.user()
    try:
        for spiel, form in con.execute(f"SELECT spiel, form FROM {tabelle}"):
            out.setdefault(spiel, set()).add(form)
    except Exception as err:
        fehler.melden(err)
    finally:
        con.close()
    return out


def spielbar_im_kampf(D, spiel):
    """(Kampfspiel, {Art: [Form]}): was aus spiel über HOME in das Kampfspiel (Spielprofil `kampf`) kommt und dort im Kader steht, ohne Mega-
    und Kampfformen. (None, {}), wenn es keins gibt, spiel es selbst ist oder nichts abgibt."""
    ziel = next((x for x in D.games if spiele.profil(x["kennung"])["kampf"]), None)
    out = {}
    for i in D.in_game.get(ziel["id"], ()) if ziel else ():
        f = D.forms.get(i)
        if f and f["relevant"] and not f["kampfform"] and not f["mega"] and spiele.home_weg(spiel, ziel["kennung"], f["art"]):
            out.setdefault(f["art"], []).append(f)
    for formen in out.values():
        formen.sort(key=lambda f: (not f["standard"], f["id"]))
    return (ziel, out) if out else (None, {})


def aus_home(D, spiel, marke="gefangen"):
    """{Form}: in HOME markiert (gefangen oder schillernd), im Kampfspiel spiel spielbar und dort selbst noch nicht markiert. In allen anderen
    Spielen leer: Nur ein Kampfspiel lebt davon, dass Pokémon aus HOME zu Besuch kommen."""
    if not spiel or not spiele.profil(spiel)["kampf"]:
        return set()
    kader = spielbar_im_kampf(D, HOME)[1]
    marken = _marken(marke)
    return {f["id"] for formen in kader.values() for f in formen} & marken.get(HOME, set()) - marken.get(spiel, set())


def einteilen(plaetze, groesse):
    """Plätze der Reihe nach in Boxen: [{nr, plaetze}] (die letzte Box kann kürzer sein)."""
    return [{"nr": i // groesse + 1, "plaetze": plaetze[i:i + groesse]} for i in range(0, len(plaetze), groesse)]


def home_boxen(p):
    """{spiel, spiel_name, in_home, anderswo, modus, modi: [{id, name}], shiny, box, spalten, plaene: {basis, premium},
    eintraege, belegt, fehlt, frei, boxen_noetig, boxen: [{nr, von, bis, belegt, fehlt, plaetze: [{id, art, nr, name, typen,
    platz, reihe, spalte, hat, in, marken, kampf}]}], fraglich: [{id, art, name, hat}], ausgenommen}. p: spiel (Kennung, sonst HOME), modus
    (arten, formen), shiny (1). frei: Plätze des Premium-Plans, die nach der vollen Living Dex bleiben. in: Namen der Spiele
    (auch HOME), in denen ein leerer Platz gefangen ist (mit shiny: schillernd); anderswo: ids dieser Plätze. nr, von, bis:
    kampfspiel: {name, spielbar, vorhanden} oder None; kampf je Platz: Namen der Formen, die im Kampfspiel antreten können (spielbar_im_kampf),
    vorhanden zählt Plätze, von denen eine solche Form markiert ist.
    Nummer im Spiel (in HOME die Nationaldex-Nummer). marken: die markierten Formen des Platzes (Arten: alle der Art)."""
    D = data()
    if not D:
        return None
    modus = p.get("modus") if p.get("modus") in dict(MODI) else "arten"
    shiny = str(p.get("shiny") or "") in ("1", "ja", "true")
    # 0.91.0: Boxen des gewählten Spiels (sein Pokédex in Boxen zu 30); ohne Spiel oder mit HOME die HOME-Boxen.
    g = game_of(D, p.get("spiel"))[0] if p.get("spiel") and p.get("spiel") != HOME else None
    spiel = g["kennung"] if g else HOME
    alle = _marken("schillernd" if shiny else "gefangen")
    marken = alle.get(spiel, set())
    arten_mit = {D.forms[i]["art"] for i in marken if i in D.forms}
    marken_je_art = {}                       # 0.93.0: welche Formen einer Art markiert sind (zum Übertragen)
    for i in sorted(marken):
        if i in D.forms:
            marken_je_art.setdefault(D.forms[i]["art"], []).append(i)
    namen = {HOME: "Pokémon HOME", **{x["kennung"]: x["name"] for x in D.games}}
    # je Art und je Form: in welchen anderen Spielen (auch HOME) gefangen
    je_art, je_form = {}, {}
    # 0.99.33: nur Spiele, aus denen ein Pokémon über HOME in dieses Spiel kommt (spiele.home_weg; Pokopia, Let's Go, GO
    # und die Spiele bis Generation 7 empfangen nichts aus HOME)
    for kennung, ids in alle.items():
        if kennung not in namen:
            continue
        for i in ids:
            if i in D.forms and spiele.home_weg(kennung, spiel, D.forms[i]["art"]):
                je_form.setdefault(i, []).append(kennung)
                je_art.setdefault(D.forms[i]["art"], []).append(kennung)
    reihe = {HOME: -1, **{x["kennung"]: n for n, x in enumerate(reversed(D.games))}}   # HOME, dann das neueste Spiel

    def spiele_von(ks):
        return [namen[k] for k in sorted(set(ks), key=lambda k: reihe.get(k, 999))]

    ausgenommen, fraglich, liste, nummer = 0, [], [], {}
    if g is not None:
        # Im Spiel: die Arten (oder Formen) seines Pokédex in dessen Reihenfolge, mit der Nummer im Spiel.
        rep = vertreter(D, g)
        if modus == "arten":
            for art in sorted(rep, key=lambda a: rep[a][0]):
                f = rep[art][1]
                nummer[f["id"]] = rep[art][2]
                liste.append((f, art in arten_mit, je_art.get(art, [])))
        else:
            im_spiel = D.in_game.get(g["id"], {})
            formen = [D.forms[i] for i in im_spiel if i in D.forms and D.forms[i]["relevant"] and not D.forms[i]["kampfform"]]
            # die Formen einer Art bleiben beisammen, an der Stelle der Art im Dex des Spiels
            for f in sorted(formen, key=lambda f: (rep[f["art"]][0], not f["standard"], f["id"])):
                fid = f["id"]
                nummer[fid] = rep[f["art"]][2]
                liste.append((f, fid in marken, je_form.get(fid, [])))
    elif modus == "arten":
        rep = vertreter(D, None)
        for art in sorted(rep):
            f = rep[art][1]
            liste.append((f, art in arten_mit, je_art.get(art, [])))
    else:
        for f in sorted(D.forms.values(), key=lambda f: (f["art"], not f["standard"], f["id"])):
            ok = lagerbar(f)
            if ok is False:
                ausgenommen += bool(f["relevant"])
            elif ok is None:
                fraglich.append({"id": f["id"], "art": f["art"], "name": f["name"], "hat": f["id"] in marken})
            else:
                liste.append((f, f["id"] in marken, je_form.get(f["id"], [])))
    gen = D.max_gen
    # 0.99.34: Schillernd übertragen ändert nichts am Schillern; nur wo es im Spiel nie schillernd gibt (Shiny-Sperre „nie“,
    # Bulbapedia zählt Tausch und Übertragen schon als „~“), kommt auch kein schillerndes hin
    gesperrt = set(shiny_locks(spiel)["nie"]) if shiny and spiel != HOME else set()
    ziel, kader = spielbar_im_kampf(D, spiel)
    vorhanden, plaetze = 0, []
    for n, (f, hat, wo) in enumerate(liste):
        r = n % spiele.HOME_BOX
        kann = [x for x in kader.get(f["art"], []) if modus == "arten" or x["id"] == f["id"]]
        vorhanden += any(x["id"] in marken for x in kann)
        plaetze.append({"id": f["id"], "art": f["art"], "name": f["name"], "typen": form_types(D, f, gen),
                        "nr": nummer.get(f["id"]) or f["art"], "kampf": [x["name"] for x in kann],
                        "platz": n + 1, "reihe": r // 6 + 1, "spalte": r % 6 + 1, "hat": hat,
                        "in": [] if hat or f["id"] in gesperrt else spiele_von(wo),
                        "marken": ([f["id"]] if hat else []) if modus == "formen" else marken_je_art.get(f["art"], [])})
    boxen = []
    for b in einteilen(plaetze, spiele.HOME_BOX):
        belegt = sum(x["hat"] for x in b["plaetze"])
        boxen.append({**b, "von": b["plaetze"][0]["nr"], "bis": b["plaetze"][-1]["nr"], "belegt": belegt,
                      "fehlt": len(b["plaetze"]) - belegt})
    belegt = sum(x["hat"] for x in plaetze)
    premium = spiele.HOME_PLAETZE["premium"]
    # Weg nach HOME je Spiel, das nicht direkt verbunden ist (Text hinter dem Namen)
    ueber = [{"spiel": namen[k], "weg": spiele.HOME_UEBER[spiele.profil(k)["home"]]} for k in namen
             if k != HOME and spiele.profil(k)["home"] in spiele.HOME_UEBER]
    return {"spiel": spiel, "spiel_name": namen[spiel], "in_home": spiel == HOME, "ueber": ueber,
            "empfaengt": spiel == HOME or spiele.profil(spiel)["home"] in ("beide", "rein"), "modus": modus,
            "kampfspiel": {"name": ziel["name"], "spielbar": sum(bool(x["kampf"]) for x in plaetze), "vorhanden": vorhanden} if ziel else None,
            "anderswo": [x["id"] for x in plaetze if not x["hat"] and x["in"]], "modi": [{"id": k, "name": v} for k, v in MODI], "shiny": shiny,
            "box": spiele.HOME_BOX, "spalten": 6, "plaene": dict(spiele.HOME_PLAETZE), "eintraege": len(plaetze),
            "belegt": belegt, "fehlt": len(plaetze) - belegt, "frei": max(0, premium - len(plaetze)),
            "boxen_noetig": len(boxen), "boxen": boxen, "fraglich": fraglich, "ausgenommen": ausgenommen}
