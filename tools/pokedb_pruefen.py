"""Lokale PokeDB-JSON-Exporte für Karmesin und Purpur prüfen."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


EDITIONEN = ("scarlet", "violet")
REGIONEN = ("paldea", "kitakami", "blueberry-academy")
STICHPROBEN = {246: "Larvitar", 371: "Kindwurm", 874: "Humanolith", 875: "Kubuin"}


def tabelle(ordner, datei):
    pfad = ordner / datei
    with pfad.open(encoding="utf-8-sig") as quelle:
        try:
            zeilen = json.load(quelle)
        except ValueError as fehler:
            raise ValueError(f"{datei}: {fehler}") from fehler
    if not isinstance(zeilen, list) or not all(isinstance(z, dict) for z in zeilen):
        raise ValueError(f"{datei}: erwartet wird eine JSON-Liste aus Objekten")
    return zeilen


def kennung(wert):
    return isinstance(wert, str) and bool(wert.strip())


def index(ordner, datei):
    nach_kennung = {}
    for nummer, zeile in enumerate(tabelle(ordner, datei), 1):
        wert = zeile.get("identifier")
        if not kennung(wert) or wert in nach_kennung:
            raise ValueError(f"{datei}, Eintrag {nummer}: fehlende oder doppelte Kennung ({wert!r})")
        nach_kennung[wert] = zeile
    return nach_kennung


def pruefen(ordner):
    versionen = index(ordner, "versions.json")
    formen = index(ordner, "pokemon_forms.json")
    gebiete = index(ordner, "location_areas.json")
    orte = index(ordner, "locations.json")
    zeilen = tabelle(ordner, "encounters.json")
    anzahl = Counter()
    arten = defaultdict(set)
    stichproben = Counter()
    auffaellig = Counter()
    for edition in EDITIONEN:
        if edition not in versionen:
            auffaellig[f"Editionskennung fehlt in versions.json: {edition}"] += 1
    for zeile in zeilen:
        rohversionen = zeile.get("version_identifiers")
        if not isinstance(rohversionen, list) or not rohversionen or not all(map(kennung, rohversionen)):
            auffaellig["Fehlende oder ungültige Editionsliste"] += 1
            continue
        belegte_versionen = set(rohversionen)
        for version in belegte_versionen - versionen.keys():
            auffaellig[f"Kennung fehlt in versions.json: {version}"] += 1
        if "scarlet-violet" in belegte_versionen:
            auffaellig["Sammelkennung scarlet-violet"] += 1
        editionen = belegte_versionen.intersection(EDITIONEN, versionen)
        if not editionen:
            continue

        form_id = zeile.get("pokemon_form_identifier")
        form = formen.get(form_id, {}) if kennung(form_id) else {}
        dexnummer = form.get("ndex_id")
        gebiet_id = zeile.get("location_area_identifier")
        gebiet = gebiete.get(gebiet_id, {}) if kennung(gebiet_id) else {}
        ort_id = gebiet.get("location_identifier")
        ort = orte.get(ort_id, {}) if kennung(ort_id) else {}
        region = ort.get("region_area_identifier")
        methode = zeile.get("encounter_method_identifier")

        if type(dexnummer) is not int or dexnummer < 1:
            auffaellig["Begegnung ohne zuordenbare Nationaldexnummer"] += 1
            dexnummer = None
        if not gebiet or not ort:
            auffaellig["Begegnung ohne zuordenbaren Ort"] += 1
        if region not in REGIONEN:
            auffaellig["Begegnung außerhalb der drei bekannten Regionskennungen"] += 1
        if not kennung(methode):
            auffaellig["Begegnung ohne Methodenkennung"] += 1
            methode = "unbekannt"
        for feld in ("trade_for", "note_markup", "note_html"):
            if zeile.get(feld):
                auffaellig[f"Begegnung mit {feld}"] += 1

        region = region if kennung(region) else "unbekannt"
        for edition in editionen:
            anzahl[edition, region, methode] += 1
            if dexnummer is not None:
                arten[edition].add(dexnummer)
            if dexnummer in STICHPROBEN:
                stichproben[dexnummer, edition] += 1

    print(f"PokeDB · Karmesin und Purpur · {len(zeilen)} Begegnungszeilen im Export")
    for edition in EDITIONEN:
        print(f"\n{edition} · {len(arten[edition])} zugeordnete Arten")
        for (kennung_edition, region, methode), wert in sorted(anzahl.items()):
            if kennung_edition == edition:
                print(f"  {region} / {methode}: {wert}")
    print("\nStichproben · Begegnungszeilen (scarlet / violet)")
    for dexnummer, name in STICHPROBEN.items():
        print(f"  #{dexnummer:04d} {name}: {stichproben[dexnummer, 'scarlet']} / {stichproben[dexnummer, 'violet']}")
    print("\nAuffälligkeiten und Hinweise")
    for hinweis, wert in sorted(auffaellig.items()):
        print(f"  {hinweis}: {wert}")
    print("  Eine Regionskennung allein belegt keine DLC-Voraussetzung.")
    print("  Fehlende Zeilen lassen den Erhalt offen. Solo-Erhalt und Bedingungen sind gesondert zu prüfen.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ordner", type=Path, help="Ordner mit den entpackten JSON-Tabellen von PokeDB")
    args = parser.parse_args(argv)
    try:
        pruefen(args.ordner)
    except (OSError, ValueError) as fehler:
        parser.exit(1, f"PokeDB-Prüfung abgebrochen: {fehler}\n")


if __name__ == "__main__":
    main()
