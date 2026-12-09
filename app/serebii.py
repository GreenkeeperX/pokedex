"""Seiten von Serebii lesen, ohne Netz (den Abruf macht abruf._serebii):

- Legenden: Z-A, „Usable Attacks“ (legendsz-a/attacks.shtml): die Abklingzeit jeder Attacke in Sekunden
- Pokopia, Pokédex (pokemonpokopia/availablepokemon.shtml, basinpokedex.shtml, eventpokedex.shtml): Nummer, Art
  (aus dem Bild, nationale Nummer), Name und Spezialitäten
- Pokopia, Items (pokemonpokopia/items.shtml, 0.99.41): Gruppe, Name, Beschreibung, Schlagwort und Herkunft je Item

Die Leser hängen nicht an der Tabellenform: sie schneiden die Seite an den Links und Bildern, die jede Zeile hat.
"""
import html
import re

BASE = "https://www.serebii.net/"
ZA_ATTACKS = BASE + "legendsz-a/attacks.shtml"
POKOPIA = {"haupt": BASE + "pokemonpokopia/availablepokemon.shtml", "becken": BASE + "pokemonpokopia/basinpokedex.shtml",
           "event": BASE + "pokemonpokopia/eventpokedex.shtml"}
POKOPIA_DEX = {"haupt": "Pokédex", "becken": "Pokédex (Sprudelbecken)", "event": "Pokédex (Event)"}
# Spezialitäten in Pokopia (Serebii-Kennung → deutscher Spielname, im PokéWiki „Talent“); Unbekanntes bleibt englisch.
# 0.99.45: Namen aus den Pokémon-Seiten des PokéWiki ({{Spin-off/Pokopia|Talent1=…}}), zugeordnet über die Pokémon, die
# beide Seiten nennen (Abgleich 08.12.2026: jede Kennung mit Jaccard ≥ 0,96 genau einem Talent)
SPEZIAL = {"appraise": "Begutachten", "build": "Bauen", "bulldoze": "Plattwalzen", "burn": "Anzünden", "chop": "Holzhacken",
           "collect": "Sammeln", "crush": "Zerkleinern", "dj": "Auflegen", "dreamisland": "Wunderinsel", "eat": "Mampfen",
           "engineer": "Werkeln", "explode": "Sprengen", "fly": "Fliegen", "gather": "Aufheben", "gatherhoney": "Honigsammeln",
           "generate": "Elektrisieren", "grow": "Düngen", "hype": "Motivieren", "illuminate": "Erleuchten",
           "litter": "Verstreuen", "paint": "Anmalen", "party": "Party", "rarify": "Rarität", "recycle": "Recyceln", "scrub": "Putzen",
           "search": "Aufspüren", "storage": "Lagern", "teleport": "Teleportieren", "trade": "Tauschen", "transform": "Doppelgänger",
           "water": "Bewässern", "yawn": "Gähnen"}


def _text(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())


def key(name):
    """Vergleichsschlüssel für englische Namen: klein, nur Buchstaben und Ziffern (Aqua Jet, aqua-jet → aquajet)."""
    return re.sub(r"[^a-z0-9]", "", html.unescape(str(name or "")).lower())


_MOVE = re.compile(r'<a href="(?:https?://www\.serebii\.net)?/attackdex-[a-z0-9]+/([a-z0-9-]+)\.shtml"[^>]*>(.*?)</a>', re.S)


def za_cooldowns(page):
    """Attackenliste von Legenden: Z-A → {Schlüssel: {"name", "abkling", "staerke", "typ", "klasse"}}. Die Abklingzeit ist
    die erste ganze Zahl nach dem Namen, die Stärke die Angabe danach („--“ ohne Stärke)."""
    page = str(page or "")
    hits = [m for m in _MOVE.finditer(page) if _text(m.group(2))]
    out = {}
    for i, m in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else min(len(page), m.end() + 4000)
        chunk = page[m.end():end]
        cut = re.search(r"</table>", chunk)
        if cut:
            chunk = chunk[:cut.start()]
        toks = re.findall(r"--|\d+", _text(chunk))
        if not toks or toks[0] == "--":
            continue
        typ = re.search(r'/type/([a-z]+)\.gif', chunk)
        cls = re.search(r'/type/(physical|special|other)\.png', chunk)
        name = _text(m.group(2))
        out[key(m.group(1))] = {"name": name, "abkling": int(toks[0]),
                                "staerke": int(toks[1]) if len(toks) > 1 and toks[1] != "--" else None,
                                "typ": typ.group(1) if typ else "", "klasse": cls.group(1) if cls else ""}
    return out


_NR = re.compile(r">\s*#\s*(\d{3,4})\s*<")
_IMG = re.compile(r'/pokemonpokopia/pokemon/(?:small/)?(\d{3,4})(?:-([a-z0-9-]+))?\.png')
_NAME = re.compile(r'<a href="(?:https?://(?:www\.)?serebii\.net)?/pokemonpokopia/pokedex/([a-z0-9_-]+)\.shtml"[^>]*>(.*?)</a>', re.S)
_SPEZ = re.compile(r'/pokemonpokopia/pokedex/specialty/([a-z0-9_-]+)\.(?:shtml|png)')


def pokopia_dex(page):
    """Pokédex-Seite von Pokopia → [{"nr", "national", "form", "name", "seite", "spezial": [Kennungen]}] in Seitenfolge.
    Eine Zeile beginnt mit „#001“; dazu gehören Bild, Name und Spezialitäten bis zur nächsten Nummer."""
    page = str(page or "")
    starts = list(_NR.finditer(page))
    out = []
    for i, m in enumerate(starts):
        chunk = page[m.end():starts[i + 1].start() if i + 1 < len(starts) else min(len(page), m.end() + 6000)]
        img = _IMG.search(chunk)
        names = [(s, _text(n)) for s, n in _NAME.findall(chunk) if _text(n)]
        if not img or not names:
            continue
        spez = list(dict.fromkeys(_SPEZ.findall(chunk)))
        out.append({"nr": int(m.group(1)), "national": int(img.group(1)), "form": img.group(2) or "",
                    "name": names[0][1], "seite": names[0][0], "spezial": spez})
    return out


def spezial_de(k):
    return SPEZIAL.get(k, k.replace("-", " ").title())


# Pokopia, Items (pokemonpokopia/items.shtml, 0.99.41): alle Gruppen stehen als Abschnitte auf einer Seite, je Abschnitt eine
# Tabelle mit Bild, Name, Beschreibung, Schlagwort und Herkunft. Gruppen, Schlagwörter und Gebiete auf Deutsch: Gruppen nach den
# Sammlungskategorien im PokéWiki (0.99.42; Serebiis „Lost Relics“ sind dort die Fundsachen, die man begutachten lässt), Gebiete nach BisaFans
# (Attacken-Seite), Schlagwörter eigene Übersetzung; Unbekanntes bleibt englisch.
POKOPIA_ITEMS = BASE + "pokemonpokopia/items.shtml"
POKOPIA_ITEMBILD = BASE + "pokemonpokopia/items/"
# 0.99.53: Bilder der Habitate (Habitatdex): <Nr>.png, Becken b<Nr>.png, Events e<Nr>.png; Nummern wie im PokéWiki (209/36/12)
POKOPIA_HABITATBILD = BASE + "pokemonpokopia/habitatdex/"
HABITAT_PRAEFIX = {"haupt": "", "becken": "b", "events": "e"}
POKOPIA_GRUPPEN = {"materials": "Materialien", "food": "Nahrung", "furniture": "Möbel", "outdoor": "Außenbereich",
                   "utilities": "Nützliches", "nature": "Natur", "buildings": "Gebäudeteile", "blocks": "Blöcke", "kits": "Bausätze",
                   "keyitems": "Wichtiges", "lostrelics(l)": "Aus großen Fundsachen", "lostrelics(s)": "Aus kleinen Fundsachen", "fossils": "Fossilien",
                   "misc.": "Verschiedenes", "other": "Sonstiges"}
POKOPIA_SCHLAGWORT = {"Decoration": "Dekoration", "Toy": "Spielzeug", "Relaxation": "Entspannung", "Road": "Weg", "Food": "Essen"}
POKOPIA_GEBIET = {"Withered Wastelands": "Welkwüstia", "Bleak Beach": "Trübküstia", "Rocky Ridges": "Kargbergia",
                  "Sparkling Skylands": "Glitzerwolkia"}
_ABSCHNITT = re.compile(r'<a name="([^"]+)"></a>')
_ITEMZEILE = re.compile(r'<a href="items/([a-z0-9_-]+)\.shtml"><img src="items/\1\.png"[^>]*height="64"')
_ZELLE = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S)
_GEBIET_RX = re.compile("|".join(re.escape(k) for k in POKOPIA_GEBIET))


def pokopia_items(page):
    """Items-Seite von Pokopia → [{"id" (Kennung bei Serebii, auch Name des Bildes), "name" (englisch), "gruppe" (Schlüssel
    aus POKOPIA_GRUPPEN, die erste), "gruppen" (alle, in denen es steht: Relikte und Fossilien stehen zusätzlich in einer
    anderen Gruppe), "text" (englisch), "schlagwort" (deutsch, wo bekannt), "herkunft": [Texte]}] in Seitenfolge, jedes Item
    einmal. Zeilen außerhalb bekannter Gruppen fallen weg."""
    page = str(page or "")
    teile = list(_ABSCHNITT.finditer(page))
    out, gesehen = [], {}
    for i, m in enumerate(teile):
        gruppe = m.group(1)
        if gruppe not in POKOPIA_GRUPPEN:
            continue
        abschnitt = page[m.end():teile[i + 1].start() if i + 1 < len(teile) else len(page)]
        for zeile in abschnitt.split("<tr")[1:]:
            k = _ITEMZEILE.search(zeile)
            zellen = _ZELLE.findall(zeile)
            if not k or len(zellen) < 5:
                continue
            if k.group(1) in gesehen:
                if gruppe not in gesehen[k.group(1)]["gruppen"]:
                    gesehen[k.group(1)]["gruppen"].append(gruppe)
                continue
            schlag = _text(zellen[3])
            herkunft = [_GEBIET_RX.sub(lambda x: POKOPIA_GEBIET[x.group(0)], _text(t))
                        for t in re.split(r"<br\s*/?>", zellen[4])]
            gesehen[k.group(1)] = {"id": k.group(1), "name": _text(zellen[1]), "gruppe": gruppe, "gruppen": [gruppe],
                                   "text": _text(zellen[2]), "schlagwort": POKOPIA_SCHLAGWORT.get(schlag, schlag),
                                   "herkunft": [t for t in herkunft if t]}
            out.append(gesehen[k.group(1)])
    return out
