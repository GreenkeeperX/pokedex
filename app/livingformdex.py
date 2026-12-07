"""Editionsgenaue Erhaltsbelege aus dem gzip-Export von Living Form Dex, ohne Netz."""
import gzip
import io
import json
import zlib
from collections import defaultdict

from . import sources

PROJEKT = "https://github.com/luff211/living-form-dex"
EXPORT = "https://raw.githubusercontent.com/luff211/living-form-dex/gh-pages/data/dex.json.gz"
DATEI = "living-form-dex.json"
EVENTBELEG = "Frühere Eventverteilung"

# Quellcodes innerhalb ihrer Gruppe. GN bezeichnet hier das internationale Blau.
EDITIONEN = {
    "RBY": {"RD": "red", "GN": "blue", "YW": "yellow"},
    "GSC": {"GD": "gold", "SI": "silver", "C": "crystal"},
    "RSE": {"R": "ruby", "S": "sapphire", "E": "emerald"},
    "FRLG": {"FR": "firered", "LG": "leafgreen"},
    "DPPt": {"D": "diamond", "P": "pearl", "Pt": "platinum"},
    "HGSS": {"HG": "heartgold", "SS": "soulsilver"},
    "BW": {"B": "black", "W": "white"}, "B2W2": {"B2": "black-2", "W2": "white-2"},
    "XY": {"X": "x", "Y": "y"}, "ORAS": {"OR": "omega-ruby", "AS": "alpha-sapphire"},
    "SM": {"SN": "sun", "MN": "moon"}, "USUM": {"US": "ultra-sun", "UM": "ultra-moon"},
    "LGPE": {"GP": "lets-go-pikachu", "GE": "lets-go-eevee"}, "SwSh": {"SW": "sword", "SH": "shield"},
    "BDSP": {"BD": "brilliant-diamond", "SP": "shining-pearl"}, "PLA": {"PLA": "legends-arceus"},
    "SV": {"SL": "scarlet", "VL": "violet"}, "ZA": {"ZA": "legends-za"},
}
EVENTARCHIV = {"RBY", "GSC", "RSE", "FRLG", "DPPt", "HGSS", "BW", "B2W2", "XY", "ORAS", "SM", "USUM"}
DLC = {"SwSh": {"Isle of Armor": "Rüstungsinsel", "Crown Tundra": "Schneelande der Krone"},
       "SV": {"The Teal Mask": "Die Türkisgrüne Maske", "The Indigo Disk": "Die Indigoblaue Scheibe"},
       "ZA": {"Mega Dimension": "Mega-Dimension"}}


def lesen(body):
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(body)) as quelle:
            text = quelle.read(sources.MAX_BODY + 1)
    except zlib.error as e:
        raise ValueError("Beschädigte gzip-Daten") from e
    if len(text) > sources.MAX_BODY:
        raise ValueError("Entpackter Export zu groß")
    daten = json.loads(text)
    if not isinstance(daten, dict) or not isinstance(daten.get("groups"), list) or not isinstance(daten.get("rows"), list):
        raise ValueError("Spielgruppen und Formzeilen erwartet")
    editionen = {g["id"]: {v["code"] for v in g["versions"]} for g in daten["groups"]}
    return daten, editionen


def wege(daten, editionen):
    for zeile in daten["rows"]:
        art = zeile["dex"]
        if type(art) is not int or art <= 0:
            raise ValueError("Ungültige Nationaldexnummer")
        if not isinstance(zeile["cells"], dict):
            raise ValueError("Erhaltswege je Spielgruppe erwartet")
        for gruppe, eintraege in zeile["cells"].items():
            for weg in eintraege:
                versionen = weg["versions"]
                if not isinstance(versionen, list) or not versionen or not editionen.get(gruppe, set()).issuperset(versionen):
                    raise ValueError(f"Erhaltsweg mit unbekannter Edition in {gruppe}")
                if not all(type(weg[k]) is bool for k in ("ended", "needs_other_game", "unverified")):
                    raise ValueError("Erhaltsweg mit ungültiger Bedingung")
                yield zeile, gruppe, weg


WILD_DPPT = "Wildfang ohne Slot-2-Prüfung"
ENTWICKLUNG = "Entwicklung im Spiel"
ZUCHT = "Zucht"
TAUSCH = "Tauschentwicklung"


def _methode(gruppe, zeile, weg):
    if any(weg[k] for k in ("ended", "needs_other_game", "unverified", "note", "until")):
        return None
    art, methode = zeile["dex"], weg["method"]
    if methode == "Wild":
        # In den DS-Sinnoh-Tabellen fehlen die Slot-2-Bedingungen. Die Abfrage zieht dort Arten ab, die die PokéAPI
        # nur mit eingestecktem GBA-Modul führt.
        return WILD_DPPT if gruppe == "DPPt" else "Wildfang"
    # 0.86.0: Ohne Markierung gelten Entwicklung, Zucht, feste Begegnung und Geschenk auch vor Paldea. Living Form Dex
    # führt Tauschentwicklungen nicht als „Evolve“. Die Entwicklung zählt nur, wenn die Vorstufe in derselben
    # Edition erreichbar ist, die Zucht nur mit Ditto und einem Elternteil (beides prüft der Planer).
    ort = weg.get("place") or ""
    # Tauschentwicklungen stehen als „Vorstufe (trade)“. Sie zählen nur beim Eigentausch (seit 0.87.0, der Planer prüft
    # die zweite Edition). Der Pokéwalker ist ein eigenes Gerät; keine Art gibt es in HGSS nur über ihn.
    if "(trade" in ort:
        return TAUSCH if methode == "Evolve" else None
    if "Pokéwalker" in ort:
        return None
    if methode == "Evolve" and gruppe not in ("SV", "ZA"):
        return ENTWICKLUNG
    if methode == "Breed" and not zeile["form"] and gruppe not in ("SV", "ZA"):
        return ZUCHT
    # Die Galar-Vögel streifen erst mit „Die Schneelande der Krone“ durch Galar; im Export fehlt dort die DLC-Kennung.
    if gruppe == "SwSh" and methode == "Static" and art in (144, 145, 146) and not weg["dlc"]:
        return None
    if methode in ("Static", "Gift") and gruppe not in ("SV", "ZA"):
        return "Feste Begegnung" if methode == "Static" else "Spielgeschenk"
    if gruppe == "SV":
        # Galar fasst bei Raids auch DLC-Nester unter „Pokémon Den“ ohne DLC-Kennung zusammen.
        if methode == "Breed" and not zeile["form"] and weg["place"] == zeile["name"]:
            return ZUCHT
        if methode == "Raid":
            return "Regulärer Tera-Raid"
        # Schätze des Unheils, Reit-Pokémon und die vier Paradox-Funde aus der Indigoblauen Scheibe.
        # Andere feste Wege können ein Event-Item oder Gruppenaufgaben voraussetzen.
        if methode == "Static" and ((art in (1001, 1002, 1003, 1004, 1007, 1008) and weg["dlc"] is None)
                                    or (art in (1020, 1021, 1022, 1023) and weg["dlc"] == "The Indigo Disk")):
            return "Feste Begegnung"
    # Der Ort eines Geschenks in Illumina verrät seine DLC-Pflicht nicht zuverlässig.
    if gruppe == "ZA" and methode == "Gift" and weg["dlc"] is None:
        if weg["place"] == "the Pokémon Research Lab (-)" and art in (1, 4, 7, 142, 696, 698):
            return "Spielgeschenk im Forschungslabor"
    return None


def auswerten(body):
    daten, editionen = lesen(body)
    if daten["meta"]["rows"] != len(daten["rows"]) or len({r["id"] for r in daten["rows"]}) != len(daten["rows"]):
        raise ValueError("Formzeilen im Export fehlen oder sind doppelt")
    if any(not editionen.get(g, set()).issuperset(codes) for g, codes in EDITIONEN.items()):
        raise ValueError("Editionskatalog im Export unvollständig")
    funde = defaultdict(set)
    gesehen = set()
    hinweise = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    for zeile, gruppe, weg in wege(daten, editionen):
        codes = EDITIONEN.get(gruppe, {})
        versionen = [codes[code] for code in weg["versions"] if code in codes]
        gesehen.update(versionen)
        dlc = weg["dlc"]
        if dlc is not None and dlc not in DLC.get(gruppe, {}):
            continue
        if (gruppe in EVENTARCHIV and weg["method"] == "Event" and weg["ended"] and not dlc
                and not any(weg[k] for k in ("unverified", "needs_other_game", "note"))):
            for edition in versionen:
                hinweise[edition]["basis"][EVENTBELEG].add(zeile["dex"])
            continue
        methode = _methode(gruppe, zeile, weg)
        if methode:
            teil = DLC[gruppe][dlc] if dlc else ""
            for edition in versionen:
                funde[edition, teil, methode].add(zeile["dex"])
        else:
            ort = weg.get("place") or ""
            grund = ("Anderes Spiel erforderlich" if weg["needs_other_game"] else
                     "Tauschentwicklung" if "(trade" in ort else
                     "Pokéwalker erforderlich" if "Pokéwalker" in ort else
                     "Zeitgebundener Weg" if weg["ended"] or weg["until"] else
                     "Tausch mit Spielfigur · Gegenleistung ungeprüft" if weg["method"] == "In-game trade" else
                     "Tauschweg" if "trade" in weg["method"].lower() else
                     "Unbestätigter Weg" if weg["unverified"] else "Voraussetzungen ungeprüft")
            for edition in versionen:
                hinweise[edition]["dlc" if dlc else "basis"][grund].add(zeile["dex"])
    if not funde or gesehen != {e for gruppe in EDITIONEN.values() for e in gruppe.values()}:
        raise ValueError("Erhaltswege für bekannte Editionen fehlen")
    positiv = [{"edition": e, "dlc": teil, "weg": methode, "arten": sorted(arten)}
            for (e, teil, methode), arten in sorted(funde.items())]
    # Die Formnamen bleiben Quellbezeichner. Ein Katalogeintrag allein belegt keinen Erhaltsweg.
    varianten = defaultdict(list)
    for zeile in daten["rows"]:
        form = zeile["form"]
        if not isinstance(form, str):
            raise ValueError("Formbezeichnung erwartet")
        varianten[str(zeile["dex"])].append(form)
    return positiv, {e: {teil: {k: sorted(ids) for k, ids in gruppen.items()} for teil, gruppen in teile.items()}
                     for e, teile in hinweise.items()}, dict(varianten)


def belege(body):
    return auswerten(body)[0]


def platzbedarf(geschlechter, varianten):
    """Je Sammelregel die Zahl einfacher Plätze. Erweiterte Ziele brauchen den vollständigen lokalen Formenkatalog."""
    anzahl = len(geschlechter)
    ziel = {"arten": anzahl}
    if not anzahl or any(not varianten.get(str(art)) for art in geschlechter):
        return ziel
    regional, sichtbar, alle, katalog = 0, 0, 0, 0
    for art, rate in geschlechter.items():
        namen = varianten[str(art)]
        # Die Pikachu-Kappe „Alola“ ist eine Kappe. Bei Hisui-Sniebel gehört das Geschlecht zur selben Regionalform.
        regionen = {name.split(",")[0] for name in namen if (name == "Alola" and art != 25) or name == "Galar"
                    or name.split(",")[0] == "Hisui" or name.split(" ")[0] == "Paldea"}
        regional += len(regionen)
        sichtbar += sum(name in ("Female", "Hisui, Female", "♀") for name in namen)
        if rate is not None and 0 < rate < 8:
            alle += 1 + len(regionen)
        katalog += len(namen)
    ziel.update(regional=anzahl + regional, sichtbar=anzahl + regional + sichtbar, katalog=katalog)
    if all(rate is not None for rate in geschlechter.values()):
        ziel["geschlechter"] = ziel["regional"] + alle
    return ziel
