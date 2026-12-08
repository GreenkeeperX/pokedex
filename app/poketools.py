"""Karten von Pokopia von PokeTools lesen, ohne Netz (den Abruf macht abruf._poketools).

Die Kartenseite (/pokopia-map) ist eine Next.js-Seite: In den Skriptblöcken self.__next_f.push([1, "…"]) steht als Text
ein Objekt {"regions": [{slug, title, w, h}], "pins": [{id, region, category, group, title, description, x, y, href}],
"categories": [{name, group, count}]}. x und y sind Anteile (0 bis 1) der Breite und Höhe des Gebietsbilds
/art/pokopia-map/<slug>.webp. Daraus wird je Gebiet eine Bildkarte wie bei den Raid-Nestern: das Bild als eine
Bildebene, je Punkt ein Ort. (Recherche 08.12.2026: 7 Gebiete mit 438 Punkten, mehr als die anderen Pokopia-Karten.)
"""
import json
import math
import re

from . import mapgenie

BASE = "https://www.poketools.com"
PAGE = BASE + "/pokopia-map"
BILD = BASE + "/art/pokopia-map/{}.webp"
GAMES = ("pokopia",)
TILE = 256
ID0 = 49_000_000            # Nummern der Orte: ID0 + 10 000 je Gebiet
_PUSH = re.compile(r"self\.__next_f\.push\((\[.*?\])\)</script>", re.S)
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# Gruppen und Kategorien auf Deutsch („Orte …“ ist gleich sichtbar); unbekannte bleiben englisch
GRUPPEN = {"Locations": (940, "Orte", "#5a9bd5"), "Collectibles": (941, "Sammelobjekte", "#e0b030"),
           "Items": (942, "Items", "#5fae5f")}
KAT_DE = {"Workbench": "Werkbank", "Area Gate": "Gebietstor", "Transition": "Übergang", "Point of Interest": "Sehenswürdigkeit",
          "PC": "PC", "Pokémon Center": "Pokémon-Center", "Magazine": "Zeitschriften", "Recipe": "Rezepte",
          "Newspapers": "Zeitungen", "Photos": "Fotos", "Notes": "Notizen", "Diary Entry": "Tagebucheinträge",
          "Letters": "Briefe", "Papers": "Papiere", "Misc": "Verschiedenes", "Materials": "Materialien", "Furniture": "Möbel",
          "Nature": "Natur", "Utilities": "Nützliches", "Other": "Sonstiges", "Outdoor": "Draußen", "Kits": "Bausätze",
          "Blocks": "Blöcke", "Buildings": "Gebäude", "Food": "Essen"}
# Feldnamen in den Texten → deutsch
FELDER = ((r"\*\*Repair Cost:\*\*", "**Reparaturkosten:**"), (r"\*\*Time to Complete:\*\*", "**Dauer:**"),
          (r"\*\*Prerequisite:\*\*", "**Voraussetzung:**"), (r"\b(\d+) Days?\b", lambda m: m.group(1) + (" Tag" if m.group(1) == "1" else " Tage")),
          (r"(?<=\w) x(\d+)\b", r" ×\1"))


def extract(page):
    """Kartenseite → {"regions": […], "pins": […]} oder None."""
    text = []
    for m in _PUSH.finditer(page or ""):
        try:
            p = json.loads(m.group(1))
        except ValueError:
            continue
        if isinstance(p, list) and len(p) > 1 and isinstance(p[1], str):
            text.append(p[1])
    flight = "".join(text)
    i = flight.find('{"regions"')
    if i < 0:
        return None
    try:
        d, _ = json.JSONDecoder().raw_decode(flight, i)
    except ValueError:
        return None
    return d if isinstance(d, dict) and isinstance(d.get("regions"), list) and isinstance(d.get("pins"), list) else None


def regions(d):
    """Gebiete [(slug, Titel, Breite, Höhe)] mit gültigem Kürzel und Größe."""
    out = []
    for r in (d or {}).get("regions") or []:
        if not isinstance(r, dict):
            continue
        slug, w, h = str(r.get("slug") or ""), r.get("w"), r.get("h")
        if _SLUG.fullmatch(slug) and isinstance(w, (int, float)) and isinstance(h, (int, float)) and w > 0 and h > 0:
            out.append((slug, str(r.get("title") or slug)[:80], int(w), int(h)))
    return out


def bild_url(slug):
    return BILD.format(slug) if _SLUG.fullmatch(slug or "") else None


def text_de(text):
    """Text eines Punkts (Markdown, englisch) mit deutschen Feldnamen."""
    t = str(text or "").strip()
    for rx, ersatz in FELDER:
        t = re.sub(rx, ersatz, t)
    return t[:1500]


def parse(d, slug, w, h, titel=None):
    """Kartendaten, ein Gebiet und die Größe seines Bilds → Karte wie mapgenie.parse mit einem Bild oder None."""
    pins = [p for p in (d or {}).get("pins") or [] if isinstance(p, dict) and p.get("region") == slug]
    if not (w and h):
        return None
    alle = [s for s, *_ in regions(d)]
    if slug not in alle:
        return None
    z1 = max(0, math.ceil(math.log2(max(w, h) / TILE)))
    ll = lambda x, y: tuple(round(v, 6) for v in mapgenie.unproject(x, y, z1))
    base = ID0 + 10_000 * alle.index(slug)
    kats, orte = {}, []
    for p in pins:
        x, y = p.get("x"), p.get("y")
        if not (isinstance(x, (int, float)) and isinstance(y, (int, float)) and 0 <= x <= 1 and 0 <= y <= 1):
            continue
        gruppe = str(p.get("group") or "Items")
        kat = str(p.get("category") or "Other")
        if (gruppe, kat) not in kats:
            kats[(gruppe, kat)] = {"id": len(kats) + 1, "titel": KAT_DE.get(kat, kat), "icon": "", "n": 0}
        k = kats[(gruppe, kat)]
        k["n"] += 1
        la, lo = ll(x * w, y * h)
        orte.append([base + len(orte), k["id"], la, lo, str(p.get("title") or KAT_DE.get(kat, kat))[:120], text_de(p.get("description"))])
    if not orte:
        return None
    gruppen = []
    for g in dict.fromkeys(g for g, _ in kats):
        gid, gt, farbe = GRUPPEN.get(g, (943 + len(gruppen), g, "#999999"))
        gruppen.append({"id": gid, "titel": gt, "farbe": farbe, "kategorien": [v for (gg, _), v in kats.items() if gg == g]})
    n0, w0 = ll(0, 0)
    s0, e0 = ll(w, h)
    return {"id": 0, "slug": "pt-" + slug, "titel": f"{titel or slug} (PokeTools)", "quelle": "poketools", "kacheln": "",
            "endung": "webp", "kachel": TILE, "dim": {"w": w, "h": h}, "min_zoom": max(0, z1 - 2), "max_zoom": z1 + 1,
            "bild_z": z1, "bounds": [w0, s0, e0, n0], "region": slug, "gruppen": gruppen, "orte": orte, "gebiete": [],
            "bilder": [[0, 0, 0, w, h, f"pt/{slug}.webp"]]}


def tile(m, z, x, y):
    """Keine Kacheln: die Karte ist ein Bild (siehe abruf.mg_image)."""
    return None


def tile_list(m, top=None):
    return []
