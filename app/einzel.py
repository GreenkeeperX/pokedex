"""Teams für Einzelkämpfe bewerten (Champions: sechs melden, drei auswählen). Reine Funktionen ohne Datenbank.

Die Mitglieder sehen aus wie in doppel.py; je Attacke zählt dazu klasse (2 physisch, 3 speziell).

Bewertet werden Rollen, die im Einzel zählen (je eine Attacke oder Fähigkeit reicht), ob das Team physisch und speziell
angreift und ob jemand zuerst zieht. Umlenken, Partner und Flächenattacken spielen im Einzel keine Rolle. Die Rollen und ihre
Gewichte sind eine eigene Faustregel (docs/formeln.md, „Einzelkampf-Bewertung“).
"""
from .doppel import FAST, SLOW, rollen

ROLES = (
    ("fallen", "Eingangsfallen", "Schadet oder bremst jedes Pokémon, das der Gegner einwechselt",
     ("stealth-rock", "spikes", "toxic-spikes", "sticky-web", "stone-axe", "ceaseless-edge")),
    ("aufbau", "Aufbau", "Steigert die eigenen Werte, um danach mehrere Gegner zu besiegen",
     ("swords-dance", "dragon-dance", "nasty-plot", "calm-mind", "bulk-up", "shell-smash", "quiver-dance", "curse", "agility",
      "rock-polish", "coil", "growth", "belly-drum", "clangorous-soul", "tail-glow", "victory-dance", "no-retreat", "tidy-up",
      "geomancy", "fillet-away")),
    ("erstschlag", "Erstschlag", "Greift zuerst an, auch wenn der Gegner schneller ist",
     ("extreme-speed", "sucker-punch", "bullet-punch", "aqua-jet", "ice-shard", "mach-punch", "shadow-sneak", "quick-attack",
      "vacuum-wave", "water-shuriken", "fake-out", "first-impression", "accelerock", "jet-punch", "thunderclap")),
    ("erholung", "Erholung", "Stellt eigene KP wieder her und hält so länger durch",
     ("recover", "roost", "slack-off", "soft-boiled", "milk-drink", "heal-order", "wish", "rest", "moonlight", "morning-sun",
      "synthesis", "shore-up", "strength-sap", "leech-seed", "drain-punch", "giga-drain", "leech-life", "horn-leech")),
    ("status", "Statusprobleme", "Schwächt den Gegner auf Dauer: Verbrennung, Paralyse, Vergiftung oder Schlaf",
     ("will-o-wisp", "thunder-wave", "toxic", "yawn", "spore", "sleep-powder", "hypnosis", "stun-spore", "glare", "nuzzle")),
    ("wechsel", "Auswechsel-Attacke", "Wechselt nach der Attacke aus und bringt das passende Pokémon ins Spiel",
     ("u-turn", "volt-switch", "flip-turn", "parting-shot", "teleport", "chilly-reception", "baton-pass", "shed-tail")),
)
# Fähigkeiten, die eine Rolle übernehmen
ROLE_ABIL = {"toxic-debris": "fallen", "speed-boost": "aufbau", "regenerator": "erholung"}


def evaluate(ms):
    """ms: Mitglieder (siehe oben) → {wertung, rollen (wie doppel.evaluate), angriff: {physisch, speziell},
    tempo: {schnell, langsam, rat}}."""
    roles = rollen(ms, ROLES, ROLE_ABIL)
    phys, spez = ([m["name"] for m in ms if any(a["schaden"] and a["klasse"] == k for a in m["attacken"])] for k in (2, 3))
    fast = [m["name"] for m in ms if m["init"] >= FAST]
    slow = [m["name"] for m in ms if m["init"] <= SLOW]
    first = next(r["wer"] for r in roles if r["key"] == "erstschlag")
    moves = {a["kennung"] for m in ms for a in m["attacken"]}
    if ms and not fast and not first and "trick-room" not in moves:
        rat = "Niemand ist schnell und niemand hat eine Erstschlag-Attacke: Gegner ziehen fast immer zuerst."
    elif len(slow) >= 3 and "trick-room" not in moves:
        rat = "Viele langsame Mitglieder: Bizarroraum würde passen."
    else:
        rat = ""
    score = sum(1 for r in roles if r["wer"]) / len(ROLES) * 70
    score += (bool(phys) + bool(spez)) / 2 * 15 + (15 if fast or first else 0)
    return {"wertung": round(score * min(1.0, len(ms) / 4)), "rollen": roles, "angriff": {"physisch": phys, "speziell": spez},
            "tempo": {"schnell": fast, "langsam": slow, "rat": rat}}
