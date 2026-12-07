"""Arten, die in Pokémon GO veröffentlicht sind, aus den Spieldaten von PvPoke, ohne Netz."""
import json
import re

PROJEKT = "https://github.com/pvpoke/pvpoke"
QUELLE = "https://raw.githubusercontent.com/pvpoke/pvpoke/master/src/data/gamemaster/pokemon.json"
DATEI = "pokemon-go.json"
# PvPoke führt nur Arten für Kämpfe als veröffentlicht. Ditto (seit 2018) und Ninjatom (seit 2019) gibt es in GO,
# sie kämpfen dort aber nicht sinnvoll. Entscheidung 07.12.2026: von Hand ergänzt.
ERGAENZT = (132, 292)
MINDESTENS = 500       # weniger veröffentlichte Arten deuten auf eine geänderte Datei


def auswerten(body):
    daten = json.loads(body)
    if not isinstance(daten, list):
        raise ValueError("Liste der Pokémon erwartet")
    arten = set()
    for eintrag in daten:
        art = eintrag.get("dex") if isinstance(eintrag, dict) else None
        if type(art) is not int or art <= 0 or type(eintrag.get("released", False)) is not bool:
            raise ValueError("Eintrag ohne gültige Nationaldexnummer oder Freigabe")
        if eintrag.get("released"):
            arten.add(art)
    if len(arten) < MINDESTENS:
        raise ValueError(f"Nur {len(arten)} veröffentlichte Arten")
    return sorted(arten | set(ERGAENZT))


# Was gerade läuft: ScrapedDuck liest Leek Duck aus (inoffiziell). Nur ein Hinweis, die Zählung nutzt es nicht.
AKTUELL_PROJEKT = "https://github.com/bigfoott/ScrapedDuck"
AKTUELL = {"raids": ("https://raw.githubusercontent.com/bigfoott/ScrapedDuck/data/raids.min.json", "Raid"),
           "eggs": ("https://raw.githubusercontent.com/bigfoott/ScrapedDuck/data/eggs.min.json", "Ei"),
           "research": ("https://raw.githubusercontent.com/bigfoott/ScrapedDuck/data/research.min.json", "Feldforschung")}
_BILD = re.compile(r"/pm(\d+)\.|poke_capture_(\d{4})_")


def _art(bild):
    treffer = _BILD.search(bild or "")
    if not treffer:
        return None
    return int(treffer.group(1) or treffer.group(2))


def aktuell(teil, body):
    """[(Art, Weg)] aus einer Liste von ScrapedDuck; Belohnungen ohne Pokémon (Items, Sternenstaub) fallen weg."""
    daten = json.loads(body)
    if not isinstance(daten, list):
        raise ValueError(f"{teil}: Liste erwartet")
    weg = AKTUELL[teil][1]
    funde = set()
    for eintrag in daten:
        if not isinstance(eintrag, dict):
            raise ValueError(f"{teil}: Eintrag erwartet")
        if teil == "research":
            for belohnung in eintrag.get("rewards") or ():
                art = _art(belohnung.get("image"))
                if art:
                    funde.add((art, weg))
            continue
        art = _art(eintrag.get("image"))
        zusatz = eintrag.get("tier") if teil == "raids" else eintrag.get("eggType")
        if art:
            funde.add((art, f"{weg} · {zusatz}" if isinstance(zusatz, str) and zusatz else weg))
    return sorted(funde)
