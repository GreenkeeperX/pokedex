"""Nutzungsstatistik von Smogon (ab 0.21.0), ohne Netz und ohne Datenbank.

Smogon veröffentlicht jeden Monat unter https://www.smogon.com/stats/<Monat>/ Statistiken je Format, ausführlich als
`chaos/<Format>-<Grenze>.json` (Grenze = Mindestwertung der gezählten Kämpfe). Daraus nehmen wir je Kampfart das passende
Format (seit 0.99.101 auch Einzel): zuerst eines mit „champions“ im Namen, sonst die neueste Regel der Generation 9 (Doppel: VGC,
Einzel: BSS, Battle Stadium Singles, drei aus sechs); nie die getrennt gezählte Fassung „bo3“, Best of 3. Wir kürzen es auf die
häufigsten Pokémon mit ihren Attacken, Items, Fähigkeiten, Wesen mit Punkteverteilung, Tera-Typen und Partnern.
"""
import re

INDEX = "https://www.smogon.com/stats/"
TOP = 60            # so viele Pokémon behalten
KEEP = 6            # so viele Attacken, Items … je Pokémon
FASSUNG = 2         # Aufbau der Kurzfassung; steigt er, holt der nächste Abgleich die Datei auch im selben Monat neu
DATEIEN = {"doppel": "smogon.json", "einzel": "smogon_einzel.json"}      # je Kampfart die gekürzte Statistik im Datenordner


def months(html):
    """Monatsordner aus der Übersicht, neuester zuerst (2026-10, 2026-10-DLC1 …)."""
    out = set(re.findall(r'href="(\d{4}-\d{2}(?:-[A-Za-z0-9]+)?)/"', html or ""))
    return sorted(out, key=lambda m: (m[:7], len(m)), reverse=True)


def chaos_files(html):
    """{Format: [Grenzen]} aus der Liste eines chaos-Ordners."""
    out = {}
    for fmt, cut in re.findall(r'href="([a-z0-9]+)-(\d+)\.json"', html or ""):
        out.setdefault(fmt, []).append(int(cut))
    return {k: sorted(v) for k, v in out.items()}


def pick(files, art="doppel"):
    """(Format, Grenze) für die Kampfansicht oder None. Champions vor der Generation 9, mittlere Grenze vor der höchsten
    (mehr Kämpfe, trotzdem gute Spieler). Doppel: VGC (Ranglistenkämpfe), in Champions sonst ein anderes Doppel; Einzel: BSS."""
    names = sorted(n for n in files if not n.endswith("bo3"))
    champs = [n for n in names if "champions" in n]
    if art == "einzel":
        fmt = ([n for n in champs if "bss" in n] or [n for n in names if n.startswith("gen9bss")] or [None])[-1]
    else:
        champ = [n for n in champs if "vgc" in n] or [n for n in champs if "doubles" in n]
        fmt = (champ or [n for n in names if n.startswith("gen9vgc")] or [None])[-1]
    if not fmt:
        return None
    cuts = files[fmt]
    for want in (1630, 1500, 1760):
        if want in cuts:
            return fmt, want
    return fmt, max(cuts)


def _top(d, n=KEEP):
    """Die n häufigsten Einträge als [[Name, Anteil in Prozent]]; Anteile aus Gewichten."""
    if not isinstance(d, dict):
        return []
    total = sum(v for v in d.values() if isinstance(v, (int, float)) and v > 0) or 1
    xs = sorted(((k, v) for k, v in d.items() if isinstance(v, (int, float)) and v > 0 and k not in ("", "nothing", "Nothing")),
                key=lambda x: -x[1])
    return [[k, round(v / total * 100, 1)] for k, v in xs[:n]]


def verteilung(text):
    """„Impish:32/0/32/0/2/0“ → (Wesen, [sechs Zahlen]) oder None. In Champions sind es Statuspunkte, sonst EVs."""
    m = re.fullmatch(r"([A-Za-z]+):(\d+(?:/\d+){5})", str(text or ""))
    return (m.group(1), [int(x) for x in m.group(2).split("/")]) if m else None


def digest(chaos, fmt="", cutoff=0, month=""):
    """Kurzfassung einer chaos-Datei: {format, grenze, monat, kaempfe, pokemon: [{name, anteil, attacken, items,
    faehigkeiten, verteilungen, tera, partner}]}. verteilungen: „Wesen:KP/Ang/Vert/SpA/SpV/Init“ mit Anteil. Attacken zählen je Pokémon vier Plätze; ihr Anteil ist auf das Pokémon bezogen."""
    info = (chaos or {}).get("info") or {}
    data = (chaos or {}).get("data") or {}
    rows = []
    for name, d in data.items():
        if not isinstance(d, dict):
            continue
        use = d.get("usage")
        if not isinstance(use, (int, float)) or use <= 0:
            continue
        moves = _top(d.get("Moves"), KEEP)
        for m in moves:            # vier Attacken je Pokémon: Anteil an allen Plätzen × 4
            m[1] = round(min(100.0, m[1] * 4), 1)
        rows.append({"name": name, "anteil": round(use * 100, 1), "attacken": moves, "items": _top(d.get("Items"), 3),
                     "faehigkeiten": _top(d.get("Abilities"), 2), "tera": _top(d.get("Tera Types"), 3),
                     "verteilungen": _top(d.get("Spreads"), 3),
                     "partner": [k for k, _ in _top(d.get("Teammates"), KEEP)]})
    rows.sort(key=lambda r: -r["anteil"])
    return {"fassung": FASSUNG, "format": fmt or info.get("metagame", ""), "grenze": cutoff or info.get("cutoff", 0), "monat": month,
            "kaempfe": info.get("number of battles", 0), "pokemon": rows[:TOP]}
