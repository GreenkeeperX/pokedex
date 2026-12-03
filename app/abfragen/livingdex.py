"""Lesender Arten-Katalog für den Living-Dex-Planer. Die Auswahl wird im Browser ausgewertet."""
import os
from datetime import datetime, timezone

from .. import db, spiele

LIVINGDEX_UNGEKLAERT = ("Selbstständiger Erhalt", "Shiny-Erhalt", "Lagerbarkeit", "Transfer",
                       "Champions", "Persönliche Sammlung")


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
    dlc_dexe = {dex for _, _, dexe in spiele.PLANER_DLC.values() for dex in dexe}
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

    editionen = []
    for spiel_id, spiel, gen, edition, name in con.execute(
        "SELECT s.id, s.kennung, s.gen, v.identifier, COALESCE(n.name, v.identifier) FROM spiel s "
        "JOIN versions v ON v.version_group_id = s.id "
        "LEFT JOIN version_names n ON n.version_id = v.id AND n.local_language_id = 6 "
        "ORDER BY s.reihenfolge DESC, v.id"):
        if spiel in spiele.PLANER_OHNE_EDITIONEN:
            continue
        dlc = spiele.PLANER_DLC.get(spiel)
        zusatz = None
        if dlc:
            dlc_id, titel, dexe = dlc
            zusatz = {"id": dlc_id, "name": titel,
                      "dex": sorted(set().union(*(nach_dex[k] for k in dexe if k in nach_dex))) or None,
                      "luecke": any(not nach_dex.get(k) for k in dexe)}
        cover = f"{edition}.png"
        editionen.append({"id": edition, "spiel": spiel, "gen": gen,
                          "name": name + spiele.PLANER_EDITIONSZUSATZ.get(spiel, ""), "dlc": zusatz,
                          "dex": sorted(regional.get(spiel_id, ())) or None, "dex_luecke": spiel_id in regional_luecken,
                          "cover": f"/cover/{cover}" if os.path.isfile(os.path.join(db.data_dir(), "cover", cover)) else ""})
    return {"editionen": editionen, "arten": arten, "unbekannt": list(LIVINGDEX_UNGEKLAERT),
            "quelle": "PokéAPI · lokaler Import"}
