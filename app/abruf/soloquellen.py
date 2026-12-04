"""Inhaltsproben für mögliche Quellen des editionsgenauen Solo-Erhalts."""

import json
import re
from collections import Counter
from html import unescape
from datetime import datetime, timezone

from .. import eventraids, livingformdex


def living_form_dex_info(body):
    daten, editionen = livingformdex.lesen(body)
    wege = Counter()
    wild = {246: set(), 371: set()}
    dlc, fremdspiel = 0, 0
    for zeile, gruppe, weg in livingformdex.wege(daten, editionen):
        wege[weg["method"]] += 1
        dlc += bool(weg["dlc"])
        fremdspiel += bool(weg["needs_other_game"])
        if (gruppe == "SV" and zeile["dex"] in wild and weg["method"] == "Wild"
                and not (weg["ended"] or weg["needs_other_game"] or weg["unverified"] or weg["dlc"])):
            wild[zeile["dex"]].update(weg["versions"])
    if not wege:
        raise ValueError("Keine Erhaltswege im Export")
    larvitar, kindwurm = (", ".join(sorted(wild[nr])) or "kein Eintrag" for nr in (246, 371))
    return (f"gzip-JSON, {sum(map(len, editionen.values()))} Editionscodes, {len(daten['rows'])} Formzeilen, "
            f"{sum(wege.values())} Erhaltswege in {len(wege)} Methoden ({dlc} DLC, {fremdspiel} mit Fremdspiel/Mehrspieler); "
            f"Wildfänge im Basisspiel: Larvitar {larvitar}, Kindwurm {kindwurm}")


def pelagix_index_info(text):
    daten = json.loads(text)
    spiele = daten["games"]
    if not isinstance(spiele, list) or not all(isinstance(s, str) for s in spiele) or not spiele:
        raise ValueError("Keine Spielkennungen im Index")
    ziel = ("colosseum", "xd", "scarlet", "violet")
    kennungen = ", ".join(f"{spiel} (Index {spiele.index(spiel)})" if spiel in spiele else f"{spiel} fehlt" for spiel in ziel)
    return f"JSON, {len(spiele)} Spiel-/Dienstkennungen, {len(daten['species'])} Arten im Index; {kennungen}"


def pelagix_larvitar_info(text):
    daten = json.loads(text)
    if daten["id"] != 246:
        raise ValueError("Erwartet wurde die Artdatei für Larvitar")
    zeilen = [z for form in daten["forms"].values() for z in form["rows"]]
    wild = {i for z in zeilen if z["k"] == "wild" for i in z["g"]}
    if not wild or any(type(i) is not int or i < 0 for i in wild):
        raise ValueError("Keine auswertbaren Spielindizes bei den Wildfängen")
    return f"JSON mit {len(zeilen)} Erhaltszeilen; Wildfänge bei Spielindizes {', '.join(map(str, sorted(wild)))}"


def takumi_felstunnel_info(text):
    text = unescape(re.sub(r"<[^>]*>", " ", text))
    abschnitte = re.split(r"野生での出現\s*[（(]\s*(赤|緑|青|ピカチュウ)\s*[）)]", text)
    editionen = dict(zip(abschnitte[1::2], abschnitte[2::2]))
    if not editionen:
        raise ValueError("Keine Wildfang-Abschnitte je Edition erkannt")
    ditto = [edition for edition, inhalt in editionen.items() if re.search(r"No\.\s*132\b|メタモン", inhalt)]
    namen = {"赤": "Rot", "緑": "Grün", "青": "Blau", "ピカチュウ": "Gelb"}
    return (f"HTML mit Wildfang-Abschnitten für {', '.join(namen[k] for k in editionen)}; "
            f"Ditto: {', '.join(namen[k] for k in ditto) or 'kein Eintrag in dieser Probe'}")


def japanblau_felstunnel_info(text):
    gras = re.search(r"RockTunnelB1FWildMons:\s*def_grass_wildmons [1-9]\d*[^\n]*\n(.*?)end_grass_wildmons", text, re.S)
    if not gras:
        raise ValueError("Grastabelle des japanischen Felstunnels fehlt")
    level = re.findall(r"(?m)^\s*db\s+(\d+),\s*DITTO\b", gras[1])
    return "Japanische Grastabelle; Ditto: " + (f"Level {', '.join(level)}" if level else "kein Eintrag")


def asm_blau_info(text, pokemon):
    blau = re.search(r"(?ms)^\s*IF DEF\(_BLUE\)[^\n]*\n(.*?)^\s*(?:ELSE|ENDC)\b", text)
    if not blau:
        raise ValueError("Kein _BLUE-Abschnitt erkannt")
    level = re.findall(rf"(?m)^\s*db\s+(\d+),\s*{pokemon}\b", blau[1])
    return f"Assembler mit _BLUE-Abschnitt; {pokemon}: " + (f"Level {', '.join(level)}" if level else "kein Eintrag")


def scotts_rotblau_info(text):
    if not text.lstrip().startswith("export const encounters_by_pokemon = {"):
        raise ValueError("Kein erwartetes Begegnungsmodul erkannt")
    editionen = Counter(re.findall(r'\bversion:\s*"(Red|Blue)"', text))
    if not editionen:
        raise ValueError("Keine editionsgenauen Slots erkannt")
    return f"JavaScript-Modul mit ausdrücklich versionierten Slots: Rot {editionen['Red']}, Blau {editionen['Blue']}"


def pokeportal_info(text):
    links = eventraids.ankuendigungen(text, datetime.now(timezone.utc))
    return f"{len(links)} veröffentlichte Raid-Meldungen für Windewoge oder Eisenblatt"


SOLO_QUELLPROBEN = (
    ("PokéPortal, Eventraid-Index", eventraids.INDEX, pokeportal_info, False),
    ("Living Form Dex, Editions- und DLC-Export",
     livingformdex.EXPORT, living_form_dex_info, True),
    ("Pelagix, Spielindex einschließlich Orre",
     "https://raw.githubusercontent.com/HydrosPlays/Pelagix/main/src/renderer/public/data/dex.json", pelagix_index_info, False),
    ("Pelagix, Larvitar-Erhaltswege",
     "https://raw.githubusercontent.com/HydrosPlays/Pelagix/main/src/renderer/public/data/species/246.json", pelagix_larvitar_info, False),
    ("G-Takumi, Felstunnel (Japan-Editionen)",
     "https://pokemon.g-takumi.com/area/19/", takumi_felstunnel_info, False),
    ("pokejp, Japan-Blau (Ditto im Felstunnel)",
     "https://raw.githubusercontent.com/digita-LUNA/pokejp/master/data/wild/maps/RockTunnelB1F.asm",
     lambda t: asm_blau_info(t, "DITTO"), False),
    ("Scotts-Thoughts, Rot/Blau",
     "https://raw.githubusercontent.com/Scotts-Thoughts/pokemon-data/main/encounters/by_pokemon/red_blue.js",
     scotts_rotblau_info, False),
    ("pret, Rot/Blau (Vulpix auf Route 8)",
     "https://raw.githubusercontent.com/pret/pokered/master/data/wild/maps/Route8.asm",
     lambda t: asm_blau_info(t, "VULPIX"), False),
    ("Japanisch Blau, Original-Fangtabelle im Felstunnel",
     "https://raw.githubusercontent.com/Narishma-gb/pokeblue/69cd1814203dd24533c46af383d7cff5591aea90/data/wild/maps/RockTunnelB1F.asm",
     japanblau_felstunnel_info, False),
)
