"""Legenden: Arceus aus den Seiten von Altissimo (altissimo1.github.io, GPL-3.0), ohne Netz gelesen:

- Kartensymbole: Bäume, Erzbrocken, Laub- und Heuhaufen, Kisten (Landmarks/json/<Gebiet>-spawns.json)
- Sammelobjekte: Geisterlichter, Icognito, Gedichte, Grabstellen (Collectibles/json/<Gebiet>.json), auch in Jubeldorf
- Rezepte zum Herstellen mit Zutaten (recipes.html)

Altissimo gibt die Lage in Prozent seines Kartenbilds an. FIT rechnet sie in Spielkoordinaten um wie die Spawnpunkte
(JS-Finder): die Geraden sind aus den 1213 Bäumen und Erzbrocken bestimmt, die in beiden Quellen stehen (Abweichung
unter 0,1 %). Jubeldorf hat keine Spawnpunkte; dort gilt das Kartenbild von Altissimo selbst (100 % = 1024).
"""
import html
import json
import re

BASE = "https://raw.githubusercontent.com/Altissimo1/altissimo1.github.io/main/"
PLA = BASE + "Supplementary-Series/Legends/Legends-Arceus/"
VILLAGE = "jubilifevillage"
VILLAGE_NAME = "Jubeldorf"
VILLAGE_IMAGE = BASE + "Resources/images/pla-icons/Jubilife/map.png"
# Karte (wie PLA_MAPS in abruf) → Name der Dateien bei Altissimo
AREAS = {"obsidianfieldlands": "fieldlands", "crimsonmirelands": "mirelands", "cobaltcoastlands": "coastlands",
         "coronethighlands": "highlands", "alabastericelands": "icelands"}
# Prozent = a · Spielkoordinate + b, je Achse (x, z)
FIT = {"obsidianfieldlands": (0.09778, -1.3062, 0.09708, -1.3662),
       "crimsonmirelands": (0.09744, -1.1739, 0.09745, -1.4446),
       "cobaltcoastlands": (0.09775, -1.4611, 0.09752, -1.5754),
       "coronethighlands": (0.09719, -1.3154, 0.09689, -1.2523),
       "alabastericelands": (0.09812, -1.6874, 0.09718, -1.4266)}
GEBIETE = {VILLAGE: VILLAGE_NAME, "obsidianfieldlands": "Obsidian-Grasland", "crimsonmirelands": "Rotes Sumpfland",
           "cobaltcoastlands": "Kobalt-Küstenland", "coronethighlands": "Kraterberg-Hochland",
           "alabastericelands": "Weißes Frostland"}
VILLAGE_FIT = (0.09765625, 0.0, 0.09765625, 0.0)    # 100 % = 1024 Spieleinheiten = ganze Karte

# Art eines Symbols: Schlüssel → (Name, Name in der Mehrzahl)
ARTEN = {"aprikoko": ("Aprikoko-Baum", "Aprikoko-Bäume"), "beere": ("Beerenbaum", "Beerenbäume"),
         "baum": ("Baum", "Bäume mit Zutaten"), "erz": ("Erzbrocken", "Erzbrocken"), "laub": ("Laubhaufen", "Laubhaufen"),
         "heu": ("Heuhaufen", "Heuhaufen"), "kiste": ("Kiste", "Kisten"), "truhe": ("Truhe", "Truhen"),
         "irrlicht": ("Geisterlicht", "Geisterlichter"), "icognito": ("Icognito", "Icognito"), "vers": ("Gedicht", "Gedichte"),
         "graben": ("Grabstelle", "Grabstellen")}
_LANDMARK = {"ore": "erz", "leaf": "laub", "hay": "heu", "box": "kiste", "chest": "truhe"}
_COLLECT = {"wisp": "irrlicht", "unown": "icognito", "verse": "vers", "dig": "graben"}
ORTE = {"Jubilife Village": VILLAGE_NAME, "Obsidian Fieldlands": "Obsidian-Grasland", "Crimson Mirelands": "Rotes Sumpfland",
        "Cobalt Coastlands": "Kobalt-Küstenland", "Coronet Highlands": "Kraterberg-Hochland",
        "Alabaster Icelands": "Weißes Frostland"}


def landmarks_url(area):
    return PLA + f"Landmarks/json/{area}-spawns.json"


def collectibles_url(area):
    return PLA + f"Collectibles/json/{area}.json"


RECIPES_URL = PLA + "recipes.html"


def _pct(v):
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)\s*%?", str(v or ""))
    return float(m.group(1)) if m else None


def _pos(item, fit):
    px, pz = _pct(item.get("iconLeft")), _pct(item.get("iconTop"))
    if px is None or pz is None:
        return None
    ax, bx, az, bz = fit
    return round((px - bx) / ax, 1), round((pz - bz) / az, 1)


def _tree_kind(names):
    low = [n.lower() for n in names]
    if any("apricorn" in n for n in low):
        return "aprikoko"
    if low and all(n.endswith(" berry") for n in low):
        return "beere"
    return "baum"


def landmarks(text, fit):
    """Symbole aus <Gebiet>-spawns.json: [{art, x, z, menge, items: [[Name englisch, Anteil]]}]."""
    out = []
    for x in json.loads(text or "[]"):
        for g in x.get("groups") or []:
            conds = g.get("conditions") or []
            kind = conds[-1] if conds else ""
            pos = _pos(g, fit)
            if not pos:
                continue
            full = (x.get("full") or [{}])[0]
            items = [[n, p] for n, p in zip(full.get("itemName") or [], full.get("spawn") or [])]
            art = _tree_kind([n for n, _ in items]) if kind == "tree" else _LANDMARK.get(kind)
            if not art:
                continue
            menge = next((d.split(":", 1)[1].strip() for d in g.get("display") or [] if d.startswith("Items:")), "")
            out.append({"art": art, "x": pos[0], "z": pos[1], "menge": menge, "items": items})
    return out


def collectibles(text, fit):
    """Sammelobjekte aus <Gebiet>.json: [{art, x, z, nr}] (nr: laufende Nummer je Art, wie bei Altissimo)."""
    out, count = [], {}
    for x in json.loads(text or "[]"):
        art = _COLLECT.get(x.get("type"))
        pos = _pos(x, fit)
        if not art or not pos:
            continue
        count[art] = count.get(art, 0) + 1
        out.append({"art": art, "x": pos[0], "z": pos[1], "nr": count[art], "menge": "", "items": []})
    return out


def _cells(row):
    return [c for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]


def _text(cell):
    t = re.sub(r"<br\s*/?>", "\n", cell)
    t = re.sub(r"<[^>]+>", "", t)
    return [" ".join(html.unescape(x).split()) for x in t.split("\n") if x.strip()]


def recipes(page):
    """Rezepte aus recipes.html: ([{item, zutaten: [[Anzahl, Name]], ort, hinweis}], {Zutat: [Fundorte]}), englisch."""
    tables = re.findall(r"<table[^>]*>(.*?)</table>", page or "", re.S)
    recs, mats = [], {}
    for t in tables:
        head = [" ".join(_text(h)) for h in re.findall(r"<th[^>]*>(.*?)</th>", t, re.S)]
        rows = [_cells(r) for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S)]
        if head[:2] == ["Item", "Materials"]:
            for c in rows:
                if len(c) < 4:
                    continue
                parts = []
                for z in _text(c[1]):
                    m = re.match(r"(\d+)\s*x\s*(.+)", z)
                    if m:
                        parts.append([int(m.group(1)), m.group(2).strip()])
                name = " ".join(_text(c[0]))
                if name and parts:
                    recs.append({"item": name, "zutaten": parts, "ort": " ".join(_text(c[2])), "hinweis": " ".join(_text(c[3]))})
        elif head[:1] == ["Material"]:
            for c in rows:
                if len(c) >= 3 and _text(c[0]):
                    mats[" ".join(_text(c[0]))] = _text(c[2])
    return recs, mats


def place(name):
    """Ort auf Deutsch, sonst wie bei Altissimo."""
    return ORTE.get(name, name)


# ------------------------------------------------------------------ 0.99.59: Hinweise der Rezepte auf Deutsch
# Altissimo schreibt, wie man ein Rezept bekommt und wo eine Zutat liegt, in wenigen festen Sätzen. Die werden hier nach
# Mustern übersetzt; Aufträge und Missionen tragen ihren deutschen Namen (BisaFans, Tabellen auftrag und mission).
# Personen und Orte nur, wo der deutsche Name belegt ist (PokéWiki: Zelestis „en Cyllene“, Ginnan „en Ginter“,
# Raum-Zeit-Verzerrung „en Space-Time Distortion“, Galaktik-Expedition „Galaxy Team“; Iria, Volo, Lumius/Lumia aus dem
# Artikel zum Spiel). Andere Namen (Anvin, Taeko, Craftworks …) bleiben englisch; ein Satz ohne Muster bleibt ganz englisch.
PERSONEN = {"Cyllene": "Zelestis", "Ginter": "Ginnan", "Irida": "Iria", "Volo": "Volo", "Rei/Akari": "Lumius/Lumia"}
_ERNTE = {"Apricorn": "Aprikokos", "Berry": "Beeren", "Medicinal": "Heilkräuter", "Mushroom": "Pilze", "Vegetable": "Gemüse"}
_QUELLE = {"Ursaluna dig spots": "Grabstellen von Ursaluna", "space-time distortions": "Raum-Zeit-Verzerrungen",
           "hay piles": "Heuhaufen", "leaf piles": "Laubhaufen", "snow piles": "Schneehaufen", "ores": "Erzbrocken",
           "trees": "Bäume", "the overworld": "frei in der Landschaft"}
_TEIL = r"(?:Ursaluna dig spots|space-time distortions|hay piles|leaf piles|snow piles|ores|trees|the overworld)"


def _liste(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " und " + xs[-1]


def _orte(s):
    """„Crimson Mirelands, Cobalt Coastlands, and Coronet Highlands“ → deutsche Orte; „all wilderness areas“ → alle Gebiete."""
    s = s.strip()
    if s == "all wilderness areas":
        return "alle Gebiete"
    m = re.fullmatch(r"(.+?) \((.+)\)", s)
    if m:
        return _orte(m.group(1)) + f" ({m.group(2)})"
    xs = [x.strip() for x in re.split(r",\s*(?:and\s+)?|\s+and\s+", s) if x.strip()]
    if not xs or any(x not in ORTE for x in xs):
        return None
    return _liste([place(x) for x in xs])


def _auftrag(nr, auftraege):
    name = (auftraege or {}).get(int(nr))
    return f"Auftrag {nr}" + (f" „{name}“" if name else "")


def _mission(nr, missionen):
    name = (missionen or {}).get(int(nr))
    return f"Mission {nr}" + (f" „{name}“" if name else "")


def deutsch(text, auftraege=None, missionen=None):
    """Hinweis zu einem Rezept oder Fundort einer Zutat auf Deutsch, so weit die Muster reichen: (Text, deutsch?).
    auftraege, missionen: {Nummer: deutscher Name} für Legenden: Arceus. Ohne passendes Muster bleibt der Text, wie er ist."""
    t = " ".join((text or "").split())
    if t in ("", "N/A"):
        return ("–" if t else ""), True
    neu = re.sub(r"\s*\((?:all but 40 are|all|both)? ?in the Daybreak update\)|\s*\(Daybreak update\)", "", t)
    seit = " (seit Version 1.1)" if neu != t else ""
    t = neu
    req = lambda s: [n for n in re.findall(r"\d+", s)]
    m = re.fullmatch(r"Reward for [Rr]equests? ([\d, and]+)", t)
    if m:
        ns = req(m.group(1))
        return ("Belohnung für " + ("" if len(ns) == 1 else "die Aufträge ") + _liste([_auftrag(n, auftraege) if len(ns) == 1 else n for n in ns])
                + seit, True)
    m = re.fullmatch(r"Obtained during Request (\d+)(?: and as a reward for Request (\d+))?", t)
    if m:
        return (f"Während {_auftrag(m.group(1), auftraege)}" + (f", Belohnung für {_auftrag(m.group(2), auftraege)}" if m.group(2) else "") + seit, True)
    m = re.fullmatch(r"Reward for Requests ([\d ]+?) and (\d+), and obtained during Request (\d+)", t)
    if m:
        return (f"Belohnung für die Aufträge {m.group(1)} und {m.group(2)}, außerdem während {_auftrag(m.group(3), auftraege)}" + seit, True)
    m = re.fullmatch(r"Obtained from (.+?) (?:in (.+?) )?(during|after completing|after battling them during|after listening to all their tutorials during|at the Wallflower after completing) Mission (\d+)(?::.*)?", t)
    if m and m.group(1) in PERSONEN and (not m.group(2) or _orte(m.group(2))):
        wann = {"during": "während", "after completing": "nach", "after battling them during": "nach dem Kampf in",
                "after listening to all their tutorials during": "nach allen Erklärungen in",
                "at the Wallflower after completing": "im Speiselokal nach"}[m.group(3)]
        wo = f" ({_orte(m.group(2))})" if m.group(2) else ""
        return (f"Von {PERSONEN[m.group(1)]}{wo} {wann} {_mission(m.group(4), missionen)}" + seit, True)
    m = re.fullmatch(r"Obtained from Cyllene after attaining Survey Corps Rank (\d+)", t)
    if m:
        return (f"Von Zelestis ab Rang {m.group(1)} (Sterne) der Galaktik-Expedition" + seit, True)
    m = re.fullmatch(r"After completing Mission (\d+)(?::.*)?", t) or re.fullmatch(r"After quelling .+ during Mission (\d+)(?::.*)?", t)
    if m:
        return (("Nach " if t.startswith("After completing") else "Nach dem Besänftigen in ") + _mission(m.group(1), missionen) + seit, True)
    m = re.fullmatch(r"Complete Mission (\d+)(?::.*?)? and attain Survey Corps Rank (\d+)", t)
    if m:
        return (f"Nach {_mission(m.group(1), missionen)} und ab Rang {m.group(2)} (Sterne)" + seit, True)
    m = re.fullmatch(r"Obtained from (\w+) as (?:part of|a reward for completing) Request (\d+)(?::.*)?", t)
    if m:
        return (f"Von {PERSONEN.get(m.group(1), m.group(1))} bei {_auftrag(m.group(2), auftraege)}" + seit, True)
    m = re.fullmatch(r"In the (\w+) harvest on Jubilife farm", t)
    if m and m.group(1) in _ERNTE:
        return (f"Ernte auf den Feldern von {VILLAGE_NAME} ({_ERNTE[m.group(1)]})", True)
    if t == "Dropped by wild Pokémon":
        return "Von wilden Pokémon", True
    if t == "Craft it at the Craftworks":
        return "Selbst herstellen", True
    m = re.fullmatch(r"(?:On|In) (" + _TEIL + r"(?:(?:,| and|, and) " + _TEIL + r")*) in (.+)", t)
    if m and _orte(m.group(2)):
        teile = [x for x in re.split(r",\s*(?:and\s+)?|\s+and\s+", m.group(1)) if x]
        de = [_QUELLE[x] for x in teile]
        return _liste(de) + ": " + _orte(m.group(2)), True
    return t, False
