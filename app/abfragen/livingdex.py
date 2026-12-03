"""Lesender Arten-Katalog für den Living-Dex-Planer. Die Auswahl wird im Browser ausgewertet."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .. import db, spiele

LIVINGDEX_UNGEKLAERT = ("Shiny-Erhalt", "Lagerbarkeit", "Transfer", "Champions", "Persönliche Sammlung")
LIVINGDEX_BELEGE = Path(__file__).resolve().parents[2] / "extra" / "livingdex_belege.json"
# Direkte Begegnungen. Raids, Geschenke, externe Spiele und Wege mit ungeprüften Voraussetzungen bleiben offen.
LIVINGDEX_FANGMETHODEN = (
    "walk", "old-rod", "good-rod", "super-rod", "surf", "rock-smash", "headbutt", "dark-grass",
    "grass-spots", "cave-spots", "bridge-spots", "super-rod-spots", "surf-spots", "yellow-flowers", "purple-flowers",
    "red-flowers", "rough-terrain", "headbutt-low", "headbutt-normal", "headbutt-high", "seaweed", "roaming-grass",
    "roaming-water", "feebas-tile-fishing", "sos", "bubbling-spots", "berry-trees", "sos-from-bubbling-spot",
    "overworld", "overworld-water", "overworld-flying", "overworld-special", "overworld-flying-special",
    "overworld-water-special", "horde", "snag", "snag-rematch", "pokespot", "hidden-grotto", "honey-tree",
    "overworld-dirt", "wanderer", "wanderer-water", "chase-water", "trash-can-ambush", "rustling-bush-ambush",
    "ceiling-ambush", "ground-ambush", "sky-ambush",
)
LIVINGDEX_STARTERORTE = {
    "pallet-town": "bulbasaur charmander squirtle pikachu",
    "new-bark-town": "chikorita cyndaquil totodile",
    "hoenn-route-101": "treecko torchic mudkip",
    "lake-verity": "turtwig chimchar piplup",
    "sinnoh-route-201": "turtwig chimchar piplup",
    "nuvema-town": "snivy tepig oshawott",
    "aspertia-city": "snivy tepig oshawott",
    "aquacorde-town": "chespin fennekin froakie",
    "iki-town": "rowlet litten popplio",
    "alola-route-1": "rowlet litten popplio",
    "postwick": "grookey scorbunny sobble",
}
LIVINGDEX_SPIELGESCHENKE = {
    "galar-route-5": "toxel",
    "galar-battle-tower": "type-null",
    "iron-island": "riolu",
    "master-dojo": "kubfu",
    "mossdeep-city": "beldum",
}
LIVINGDEX_LEVELFELDER = {"id", "evolved_species_id", "evolution_trigger_id", "version_group_id",
                       "is_default", "minimum_level", "vorstufe", "ab"}


def livingdex_katalog():
    """Ein Snapshot aus pokeapi.db, ohne Zugriff auf user.db. Dex-Mengen enthalten Art-IDs und sind null ohne Einträge."""
    con = db.game()
    if con is None:
        return None
    try:
        # Dieselbe SQLite-Sicht für Editionen, Arten und Dex-Mengen, auch beim Abgleich.
        con.execute("BEGIN")
        katalog = _livingdex_lesen(con)
        katalog["datenstand"] = datetime.fromtimestamp(os.path.getmtime(db.pokeapi_path()), timezone.utc).date().isoformat()
        return katalog
    finally:
        con.close()


def _livingdex_lesen(con):
    tabellen = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    arten = [dict(r) for r in con.execute(
        "SELECT s.id AS art, COALESCE(n.name, s.identifier) AS name, s.generation_id AS gen, "
        "COALESCE(f.standard, f.id) AS id FROM pokemon_species s "
        "LEFT JOIN pokemon_species_names n ON n.pokemon_species_id = s.id AND n.local_language_id = 6 "
        "LEFT JOIN (SELECT art, MIN(CASE WHEN standard = 1 THEN id END) AS standard, MIN(id) AS id "
        "FROM form WHERE relevant = 1 AND kampfform = 0 GROUP BY art) f ON f.art = s.id ORDER BY s.id")]
    ziel = {a["art"] for a in arten}
    regional, nach_dex, regional_luecken = {}, {}, set()
    dlc_dexe = {dex for _, _, teile in spiele.PLANER_DLC.values() for _, dex in teile}
    if {"pokedexes", "pokemon_dex_numbers"} <= tabellen:
        for dex, art in con.execute(
            "SELECT d.identifier, n.species_id FROM pokedexes d JOIN pokemon_dex_numbers n ON n.pokedex_id = d.id"):
            if art in ziel:
                nach_dex.setdefault(dex, set()).add(art)
        if "pokedex_version_groups" in tabellen:
            for spiel_id, dex in con.execute(
                "SELECT p.version_group_id, d.identifier FROM pokedex_version_groups p "
                "JOIN pokedexes d ON d.id = p.pokedex_id WHERE d.identifier <> 'national'"):
                if dex not in dlc_dexe:
                    regional.setdefault(spiel_id, set()).update(nach_dex.get(dex, ()))
                    if dex not in nach_dex:
                        regional_luecken.add(spiel_id)

    fang = _livingdex_fang(con, tabellen)
    geschenke = _livingdex_geschenke(con, tabellen)
    levelregeln = _livingdex_levelregeln(con, tabellen)
    pkhex = {}
    if "fundort_edition" in tabellen:
        for edition, art in con.execute("SELECT edition, art FROM fundort_edition"):
            if art in ziel:
                pkhex.setdefault(edition, set()).add(art)
    if "fundort" in tabellen:
        for spiel, art in con.execute(
            "SELECT DISTINCT f.spiel, p.species_id FROM fundort f JOIN pokemon p ON p.id = f.form "
            "WHERE f.quelle = 'PKHeX' AND f.art IN (0, 1, 2, 3, 4)"
        ):
            if spiel in spiele.PLANER_EINZELSPIEL_FUNDORTE and art in ziel:
                pkhex.setdefault(spiel, set()).add(art)
    amtlich = _livingdex_belege(con)
    versionen = con.execute(
        "SELECT s.id, s.kennung, s.gen, v.identifier, COALESCE(n.name, v.identifier), s.reihenfolge FROM spiel s "
        "JOIN versions v ON v.version_group_id = s.id "
        "LEFT JOIN version_names n ON n.version_id = v.id AND n.local_language_id = 6 "
        "ORDER BY s.reihenfolge DESC, v.id").fetchall()
    je_gruppe = {}
    for _, spiel, _, edition, _, _ in versionen:
        je_gruppe.setdefault(spiel, []).append(edition)

    editionen = []
    for spiel_id, spiel, gen, edition, name, reihenfolge in versionen:
        if spiel in spiele.PLANER_OHNE_EDITIONEN:
            continue
        dlc = spiele.PLANER_DLC.get(spiel)
        basisdex = regional.get(spiel_id, set())
        level_basis = [weg for ab, weg in levelregeln if ab <= reihenfolge and weg["art"] in basisdex]
        zusatz = None
        if dlc:
            dlc_id, titel, teile = dlc
            dexe = [dex for _, dex in teile]
            dlc_fang, dlc_geschenke = set(), set()
            for teil, _ in teile:
                # Die PokéAPI führt z. B. „the-isle-of-armor-sword“ und „the-isle-of-armor-shield“.
                for version in je_gruppe.get(teil, ()):
                    if version == f"{teil}-{edition}" or (version == teil and len(je_gruppe[spiel]) == 1):
                        dlc_fang.update(fang.get(version, ()))
                        dlc_geschenke.update(geschenke.get(version, {}).get("geschenke", ()))
            dlc_dex = set().union(*(nach_dex[k] for k in dexe if k in nach_dex))
            zusatz = {"id": dlc_id, "name": titel, "dex": sorted(dlc_dex) or None,
                      "luecke": any(not nach_dex.get(k) for k in dexe), "fang": sorted(dlc_fang & ziel),
                      "geschenke": sorted(dlc_geschenke & ziel),
                      "levelwege": [weg for ab, weg in levelregeln if ab <= reihenfolge and weg["art"] in dlc_dex - basisdex]}
        cover = f"{edition}.png"
        editionen.append({"id": edition, "spiel": spiel, "gen": gen,
                          "name": name + spiele.PLANER_EDITIONSZUSATZ.get(spiel, ""), "dlc": zusatz,
                          "dex": sorted(basisdex) or None, "dex_luecke": spiel_id in regional_luecken,
                          "fang": sorted(fang.get(edition, set()) & ziel), "fang_pkhex": sorted(pkhex.get(edition, ())),
                          "belege": amtlich.get(edition, []), "levelwege": level_basis,
                          "geschenke": sorted(geschenke.get(edition, {}).get("geschenke", set()) & ziel),
                          "starter": sorted(geschenke.get(edition, {}).get("starter", set()) & ziel),
                          "cover": f"/cover/{cover}" if os.path.isfile(os.path.join(db.data_dir(), "cover", cover)) else ""})
    return {"editionen": editionen, "arten": arten, "unbekannt": list(LIVINGDEX_UNGEKLAERT),
            "quelle": "PokéAPI · lokaler Import"}


def _livingdex_fang(con, tabellen):
    """Positive Begegnungsbelege aus exakten Versions-IDs, ohne gruppenweite PKHeX-Fundorte."""
    if not {"encounters", "encounter_slots", "encounter_methods", "encounter_condition_value_map"} <= tabellen:
        return {}
    bedingungen, bedingungstabelle = "", ""
    if "encounter_condition_values" in tabellen:
        # Nur nachweislich spielinterne Zeit-, Wetter- und Umweltbedingungen zulassen.
        bedingungstabelle = "LEFT JOIN encounter_condition_values c ON c.id = b.encounter_condition_value_id "
        bedingungen = (
            "AND (c.identifier IS NULL OR NOT (c.identifier IN ('slot2-none', 'other-none') "
            "OR c.identifier LIKE 'time-%' OR c.identifier LIKE 'weather-%' OR c.identifier LIKE 'season-%' "
            "OR c.identifier LIKE 'weekday-%' OR c.identifier LIKE 'swarm-%' OR c.identifier LIKE 'radar-%' "
            "OR c.identifier LIKE 'berry-tree-type-%'))"
        )
    methoden = ",".join("?" for _ in LIVINGDEX_FANGMETHODEN)
    fang = {}
    for edition, art in con.execute(
        "SELECT DISTINCT v.identifier, p.species_id FROM encounters e "
        "JOIN versions v ON v.id = e.version_id JOIN pokemon p ON p.id = e.pokemon_id "
        "JOIN encounter_slots s ON s.id = e.encounter_slot_id AND s.version_group_id = v.version_group_id "
        "JOIN encounter_methods m ON m.id = s.encounter_method_id "
        f"WHERE m.identifier IN ({methoden}) AND s.rarity > 0 "
        f"AND e.id NOT IN (SELECT b.encounter_id FROM encounter_condition_value_map b {bedingungstabelle}"
        f"WHERE b.encounter_id IS NOT NULL {bedingungen})", LIVINGDEX_FANGMETHODEN
    ):
        fang.setdefault(edition, set()).add(art)
    return fang


def _livingdex_belege(con):
    """Offizielle positive Nachweise. Artenschlüssel werden gegen den lokalen Import aufgelöst."""
    arten = dict(con.execute("SELECT identifier, id FROM pokemon_species"))
    belege = {}
    for quelle in json.loads(LIVINGDEX_BELEGE.read_text(encoding="utf-8")):
        for edition, namen in quelle["editionen"].items():
            ids = sorted({arten[k] for k in namen if k in arten})
            belege.setdefault(edition, []).append({"titel": quelle["titel"], "url": quelle["url"],
                                                   "umfang": quelle["umfang"], "arten": ids,
                                                   "weg": quelle.get("weg", "Beleg im Spiel")})
    return belege


def _livingdex_geschenke(con, tabellen):
    """Gezielte, spielinterne Standardgeschenke. Gift-Zeilen können sonst z. B. fremde Speicherstände verlangen."""
    if not {"encounters", "encounter_slots", "encounter_methods", "location_areas", "locations"} <= tabellen:
        return {}
    ergebnis = {}
    for edition, art, kennung, ort in con.execute(
        "SELECT DISTINCT v.identifier, p.species_id, p.identifier, l.identifier FROM encounters e "
        "JOIN versions v ON v.id = e.version_id JOIN pokemon p ON p.id = e.pokemon_id "
        "JOIN encounter_slots s ON s.id = e.encounter_slot_id AND s.version_group_id = v.version_group_id "
        "JOIN encounter_methods m ON m.id = s.encounter_method_id JOIN location_areas a ON a.id = e.location_area_id "
        "JOIN locations l ON l.id = a.location_id WHERE m.identifier IN ('gift', 'gift-egg')"
    ):
        if kennung in LIVINGDEX_STARTERORTE.get(ort, "").split():
            ergebnis.setdefault(edition, {}).setdefault("starter", set()).add(art)
        elif kennung in LIVINGDEX_SPIELGESCHENKE.get(ort, "").split():
            ergebnis.setdefault(edition, {}).setdefault("geschenke", set()).add(art)
    return ergebnis


def _livingdex_levelregeln(con, tabellen):
    """Eindeutige Entwicklungen durch Level ohne weitere Bedingungen. Mehrdeutige Formregeln bleiben offen."""
    if "pokemon_evolution" not in tabellen:
        return []
    spalten = {r[1] for r in con.execute("PRAGMA table_info(pokemon_evolution)")}
    if not {"version_group_id", "minimum_level"} <= spalten:
        return []
    regeln = {}
    for row in con.execute(
        'SELECT e.*, s.evolves_from_species_id AS vorstufe, v."order" AS ab FROM pokemon_evolution e '
        "JOIN pokemon_species s ON s.id = e.evolved_species_id "
        "LEFT JOIN version_groups v ON v.id = e.version_group_id WHERE s.evolves_from_species_id IS NOT NULL"
    ):
        r = dict(row)
        regeln.setdefault(r["evolved_species_id"], []).append(r)
    wege = []
    for art, gruppe in regeln.items():
        if any(r["ab"] is None or r["evolution_trigger_id"] != 1 or not r["minimum_level"]
               or any(wert not in (None, "", 0) for k, wert in r.items() if k not in LIVINGDEX_LEVELFELDER)
               or r.get("relative_physical_stats") not in (None, "") for r in gruppe):
            continue
        if len({r["minimum_level"] for r in gruppe}) != 1:
            continue
        r = min(gruppe, key=lambda x: x["ab"])
        wege.append((r["ab"], {"von": r["vorstufe"], "art": art, "level": r["minimum_level"]}))
    return sorted(wege, key=lambda paar: paar[1]["art"])
