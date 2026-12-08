"""Lesender Arten-Katalog für den Living-Dex-Planer. Die Auswahl wird im Browser ausgewertet."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .. import db, editionscover, eventraids, livingformdex, pokemongo, spiele, store
from .home import lagerbar
from .eikette import DITTO, NO_EGGS

LIVINGDEX_UNGEKLAERT = ("Vollständige Shiny-Erhaltswege", "Lagerbarkeit aller Formen je Spiel", "Besuchsfähige Formen in Champions")
LIVINGDEX_BELEGE = Path(__file__).resolve().parents[2] / "extra" / "livingdex_belege.json"
LIVINGDEX_WAHLEN = LIVINGDEX_BELEGE.with_name("livingdex_wahlen.json")   # 0.99.0: Entweder-oder-Wahlen (Durchgänge)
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
    "outskirt-stand": "espeon umbreon",
    "pokemon-hq-lab": "eevee",
    "postwick": "grookey scorbunny sobble",
}
# Starter je Region (Grundstufen). Ein Ort mit mehreren Startern derselben Region ist eine Entweder-oder-Wahl, etwa in
# Omega Rubin, wo Birch nach der Liga je Region einen weiteren Starter anbietet. Psiana und Nachtara in Colosseum sind keine Wahl.
LIVINGDEX_STARTERREGIONEN = (("Kanto", (1, 4, 7)), ("Johto", (152, 155, 158)), ("Hoenn", (252, 255, 258)),
                             ("Sinnoh", (387, 390, 393)), ("Einall", (495, 498, 501)), ("Kalos", (650, 653, 656)),
                             ("Alola", (722, 725, 728)), ("Galar", (810, 813, 816)))
LIVINGDEX_SPIELGESCHENKE = {
    "pyrite-town": "plusle",
    "outskirt-stand": "togepi",
    "mt-battle": "chikorita cyndaquil totodile ho-oh",
    "galar-route-5": "toxel",
    "galar-battle-tower": "type-null",
    "iron-island": "riolu",
    "master-dojo": "kubfu",
    "mossdeep-city": "beldum",
}
LIVINGDEX_LEVELFELDER = {"id", "evolved_species_id", "evolution_trigger_id", "version_group_id",
                       "is_default", "minimum_level", "vorstufe", "ab"}
# Zeilen für eine Regionalform (z. B. Galar-Gallopa, Hisui-Tornupto). Sie beschreiben die Form, nicht die Art.
LIVINGDEX_FORMFELDER = ("required_pokemon_form_id", "evolved_pokemon_form_id", "region_id")


def livingdex_sammlung():
    """Persönliche Formmarken getrennt vom öffentlichen Katalog. Beide Tabellen aus derselben SQLite-Sicht."""
    con = db.user()
    try:
        return [dict(spiel=spiel, form=form, shiny=bool(shiny)) for spiel, form, shiny in con.execute(
            "SELECT spiel, form, MAX(shiny) FROM (SELECT spiel, form, 0 AS shiny FROM gefangen "
            "UNION ALL SELECT spiel, form, 1 FROM schillernd) GROUP BY spiel, form ORDER BY spiel, form")]
    finally:
        con.close()


def laufende_aktionen(jetzt=None):
    """Zeitlich begrenzte Erhaltswege, die gerade laufen (gepflegte Sonderwege und Eventraids vom PokéPortal), mit
    deutschen Namen. Für den Hinweis auf allen Seiten; ohne Spieldatenbank stehen dort die Kennungen."""
    jetzt = jetzt or datetime.now(timezone.utc)
    with LIVINGDEX_BELEGE.with_name("livingdex_regeln.json").open(encoding="utf-8") as datei:
        wege = list(json.load(datei)["sonderwege"])
    wege += store.load_json(eventraids.DATEI, {}).get("wege", [])

    def zeit(text):
        return datetime.fromisoformat(text) if text else None
    laufend = [w for w in wege if w.get("bis") and zeit(w["bis"]) > jetzt and (not w.get("ab") or zeit(w["ab"]) <= jetzt)]
    if not laufend:
        return []
    arten, editionen = {}, {}
    con = db.game()
    if con is not None:
        try:
            arten = dict(con.execute("SELECT pokemon_species_id, name FROM pokemon_species_names WHERE local_language_id = 6"))
            editionen = dict(con.execute("SELECT v.identifier, n.name FROM versions v JOIN version_names n "
                                         "ON n.version_id = v.id AND n.local_language_id = 6"))
        finally:
            con.close()
    return [{"schluessel": f"{w['art']}-{w['bis']}", "art": w["art"], "name": arten.get(w["art"], str(w["art"])),
             "kennungen": list(w.get("editionen", [])),
             "editionen": [editionen.get(e, e) for e in w.get("editionen", [])], "ab": w.get("ab", ""), "bis": w["bis"],
             "weg": w.get("weg", ""), "quelle": w.get("quelle", "")}
            for w in sorted(laufend, key=lambda w: w["bis"])]


_KATALOG = {}       # 0.96.0: der Katalog im Speicher, solange sich keine seiner Quellen ändert (Schlüssel: Änderungszeiten)


def _katalog_stand():
    """Änderungszeiten aller Dateien, aus denen der Katalog entsteht: pokeapi.db, die Daten aus dem Abgleich (Living Form Dex,
    Eventraids, Pokémon GO, Cover) und die gepflegten JSON-Dateien in extra/."""
    def zeit(pfad):
        try:
            return os.path.getmtime(pfad)
        except OSError:
            return None
    dateien = [db.pokeapi_path(), *(store._path(n) for n in (livingformdex.DATEI, eventraids.DATEI, pokemongo.DATEI)),
               os.path.join(db.data_dir(), "cover"), *sorted(str(x) for x in LIVINGDEX_BELEGE.parent.glob("*.json")),
               str(LIVINGDEX_WAHLEN)]
    return tuple((f, zeit(f)) for f in dateien)


def livingdex_katalog():
    """Ein Snapshot aus pokeapi.db, ohne Zugriff auf user.db. Dex-Mengen enthalten Art-IDs und sind null ohne Einträge.
    Seit 0.96.0 bleibt er im Speicher, bis sich eine seiner Quellen ändert (vorher etwa eine Sekunde je Aufruf)."""
    stand = _katalog_stand()
    if stand in _KATALOG:
        return _KATALOG[stand]
    katalog = _katalog_neu()
    if katalog is not None:
        _KATALOG.clear()
        _KATALOG[stand] = katalog
    return katalog


def _katalog_neu():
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
        "COALESCE(f.standard, f.id) AS id, s.is_legendary AS legendaer FROM pokemon_species s "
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
    nester = _livingdex_nester(con, tabellen)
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
    belege = _livingdex_belege(con, tabellen, ziel)
    with LIVINGDEX_BELEGE.with_name("livingdex_regeln.json").open(encoding="utf-8") as datei:
        voraussetzungen = json.load(datei).get("voraussetzungen", [])
    wahldaten = json.loads(LIVINGDEX_WAHLEN.read_text(encoding="utf-8"))
    gepflegte_wahlen, abgabe = wahldaten["wahlen"], wahldaten.get("abgabe", {})
    export = store.load_json(livingformdex.DATEI, {})
    archiv, archivstand = _livingdex_eventarchiv(export)
    zusatzbelege, zuchtwege, tauschwege = _livingdex_export(con, tabellen, ziel, export)
    versionen = con.execute(
        "SELECT s.id, s.kennung, s.gen, v.identifier, COALESCE(n.name, v.identifier), s.reihenfolge FROM spiel s "
        "JOIN versions v ON v.version_group_id = s.id "
        "LEFT JOIN version_names n ON n.version_id = v.id AND n.local_language_id = 6 "
        "ORDER BY s.reihenfolge DESC, v.id").fetchall()
    je_gruppe, regelstand = {}, {}
    for spiel_id, spiel, _, edition, _, reihenfolge in versionen:
        regelstand[spiel] = (spiel_id, reihenfolge)
        je_gruppe.setdefault(spiel, []).append(edition)

    editionen = []
    for spiel_id, spiel, gen, edition, name, reihenfolge in versionen:
        if spiel in spiele.PLANER_OHNE_EDITIONEN:
            continue
        dlc = spiele.PLANER_DLC.get(spiel)
        basisdex = regional.get(spiel_id, set())
        regel_id, regel_ab = regelstand.get(spiele.PLANER_LEVELREFERENZ.get(spiel), (spiel_id, reihenfolge))
        leveldex = regional.get(regel_id, set())
        level = [weg for ab, varianten_ab, weg in levelregeln
                 if ab <= regel_ab and (varianten_ab is None or gen < varianten_ab)
                 and edition in spiele.PLANER_LEVEL_EDITIONEN.get(weg["art"], (edition,))]
        zusatz = None
        if dlc:
            dlc_id, titel, teile = dlc
            dexe = [dex for _, dex in teile]
            dlc_fang, dlc_geschenke, dlc_nester = set(), set(), set()
            for teil, _ in teile:
                # Die PokéAPI führt z. B. „the-isle-of-armor-sword“ und „the-isle-of-armor-shield“.
                for version in je_gruppe.get(teil, ()):
                    if version == f"{teil}-{edition}" or (version == teil and len(je_gruppe[spiel]) == 1):
                        dlc_nester.update(nester.get(version, ()))
                        dlc_fang.update(fang.get(version, ()))
                        dlc_geschenke.update(geschenke.get(version, {}).get("geschenke", ()))
            dlc_dex = set().union(*(nach_dex[k] for k in dexe if k in nach_dex))
            zusatz = {"id": dlc_id, "name": titel, "dex": sorted(dlc_dex) or None,
                      "luecke": any(not nach_dex.get(k) for k in dexe), "fang": sorted(dlc_fang & ziel),
                      "nester": sorted(dlc_nester & ziel), "geschenke": sorted(dlc_geschenke & ziel),
                      "belege": _livingdex_voraussetzung(belege.get((edition, True), []) + zusatzbelege.get((edition, True), []),
                                                         voraussetzungen, edition, True),
                      "zuchtwege": zuchtwege.get((edition, True), []),
                      "levelwege": [weg for weg in level if weg["art"] in dlc_dex and weg["art"] not in basisdex]}
        hinweise = dict(export.get("hinweise", {}).get(edition, {}))
        basis_hinweise = dict(hinweise.get("basis", {}))
        eventarten = sorted(ziel.intersection(archiv.get(edition, ())))
        if eventarten:
            basis_hinweise[livingformdex.EVENTBELEG] = eventarten
            hinweise["basis"] = basis_hinweise
        grafik = editionscover.KATALOG.get(edition, {})
        editionen.append({"id": edition, "spiel": spiel, "gen": gen,
                          "reihe": spiele.PLANER_COVERREIHE.get(spiel, ""),
                          "name": name + spiele.PLANER_EDITIONSZUSATZ.get(spiel, ""), "dlc": zusatz,
                          "dex": sorted(basisdex) or None, "dex_luecke": spiel_id in regional_luecken,
                          "fang": sorted(fang.get(edition, set()) & ziel), "fang_pkhex": sorted(pkhex.get(edition, ())),
                          "belege": _livingdex_voraussetzung(belege.get((edition, False), []) + zusatzbelege.get((edition, False), []),
                                                             voraussetzungen, edition, False),
                          "levelwege": [weg for weg in level if weg["art"] in leveldex],
                          "zuchtwege": zuchtwege.get((edition, False), []),
                          "geschenke": sorted(geschenke.get(edition, {}).get("geschenke", set()) & ziel),
                          "nester": sorted(nester.get(edition, set()) & ziel),
                          "starter": sorted(geschenke.get(edition, {}).get("starter", set()) & ziel),
                          "wahlen": _livingdex_wahlen(geschenke.get(edition, {}).get("starterorte", {}), gepflegte_wahlen,
                                                      edition, ziel),
                          "abgabe": abgabe.get(edition),
                          "cover": editionscover.bild(edition), "farbe": grafik.get("farbe", "637788"),
                          "plattform": grafik.get("plattform", ""), "hinweise": hinweise})
    formen = [{"id": f["id"], "art": f["art"], "name": f["name"], "home": lagerbar(f)} for f in con.execute(
        "SELECT * FROM form WHERE relevant = 1 ORDER BY art, standard DESC, id")]
    sperren = {}
    if "shinysperre" in tabellen:
        for spiel, form, stufe in con.execute("SELECT spiel, form, stufe FROM shinysperre ORDER BY spiel, form"):
            sperren.setdefault(spiel, {}).setdefault(stufe, []).append(form)
    with LIVINGDEX_BELEGE.with_name("livingdex_regeln.json").open(encoding="utf-8") as datei:
        regeln = json.load(datei)
    regeln.pop("voraussetzungen", None)        # schon in die Belege eingerechnet (_livingdex_voraussetzung)
    raidkalender = store.load_json(eventraids.DATEI, {})
    regeln["sonderwege"].extend(raidkalender.get("wege", []))
    # Gepflegte Tauschwege (Partner, Item, Edition) gehen den Wegen aus Living Form Dex vor.
    gepflegt = {weg["art"] for weg in regeln["eigentausch"]["wege"]}
    regeln["eigentausch"]["wege"].extend(weg for weg in tauschwege if weg["art"] not in gepflegt)
    platzbedarf = livingformdex.platzbedarf(dict(con.execute("SELECT id, gender_rate FROM pokemon_species")),
                                           export.get("varianten", {}))
    return {"platzbedarf": platzbedarf, "regeln": regeln, "editionen": editionen, "arten": arten, "formen": formen, "sperren": sperren, "home": dict(spiele.HOME_PLAETZE), "unbekannt": list(LIVINGDEX_UNGEKLAERT),
            "quelle": "PokéAPI und PKHeX · lokaler Import",
            "eventarchiv": archivstand, "raidstand": raidkalender.get("stand", ""),
            "exportstand": export.get("stand", ""), "exporthash": export.get("hash", ""),
            "go": _livingdex_go(ziel)}


def _livingdex_voraussetzung(belege, regeln, edition, dlc):
    """0.99.22: Eine feste Begegnung, die andere Arten im Team verlangt (Regigigas), zählt erst, wenn diese in derselben
    Edition erreichbar sind: Der Beleg wird zu einem Weg mit „von“ und „braucht“ wie eine Entwicklung mit Bedingung.
    Regeln aus `voraussetzungen` in extra/livingdex_regeln.json."""
    je_art = {r["art"]: r for r in regeln if edition in r["editionen"] and bool(r.get("dlc")) == dlc}
    if not je_art:
        return belege
    ergebnis = []
    for beleg in belege:
        betroffen = [art for art in beleg["arten"] if art in je_art] if beleg.get("von") is None else []
        rest = [art for art in beleg["arten"] if art not in betroffen]
        if rest or not betroffen:
            ergebnis.append(dict(beleg, arten=rest) if betroffen else beleg)
        for art in betroffen:
            regel = je_art[art]
            ergebnis.append(dict(beleg, arten=[art], weg=regel["weg"], von=regel["braucht"][0], braucht=regel["braucht"][1:]))
    return ergebnis


def _livingdex_go(ziel):
    """In Pokémon GO veröffentlichte Arten (über HOME übertragbar). Vor dem ersten Abgleich leer."""
    go = store.load_json(pokemongo.DATEI, {})
    return {"arten": sorted(ziel.intersection(go.get("arten", ()))), "stand": go.get("stand", ""),
            "quelle": pokemongo.PROJEKT, "aktuell": [w for w in go.get("aktuell", []) if w["art"] in ziel],
            "aktuell_stand": go.get("aktuell_stand", ""), "aktuell_quelle": pokemongo.AKTUELL_PROJEKT}


def _livingdex_eventarchiv(export):
    """Frühere Verteilungen sind schon vor dem ersten erfolgreichen Abgleich verfügbar."""
    if export.get("eventarchiv"):
        archiv = {e: set(t.get("basis", {}).get(livingformdex.EVENTBELEG, ()))
                  for e, t in export.get("hinweise", {}).items()}
        stand = {"quelle": "Living Form Dex · Abgleich", "datum": export.get("stand", "")[:10]}
    else:
        basis = json.loads(LIVINGDEX_BELEGE.with_name("livingdex_eventarchiv.json").read_text(encoding="utf-8"))
        archiv = {e: set(ids) for e, ids in basis["editionen"].items()}
        stand = {"quelle": "Living Form Dex · mitgelieferter Stand", "datum": basis["stand"]}
    # Mew wurde auch für Gelb und die japanischen Ausgaben verteilt (Quellen in docs/livingdex.md).
    for edition in ("red", "blue", "yellow", "red-japan", "green-japan", "blue-japan"):
        archiv.setdefault(edition, set()).add(151)
    return archiv, stand


def _livingdex_bedingungen(tabellen, erlaubt):
    """SQL-Prädikat für Begegnung e. Jede zugeordnete Bedingung muss bekannt und spielintern erfüllbar sein."""
    join, pruefung = "", ""
    if "encounter_condition_values" in tabellen:
        join = "LEFT JOIN encounter_condition_values c ON c.id = b.encounter_condition_value_id "
        pruefung = f"AND (c.identifier IS NULL OR NOT ({erlaubt}))"
    return (f"e.id NOT IN (SELECT b.encounter_id FROM encounter_condition_value_map b {join}"
            f"WHERE b.encounter_id IS NOT NULL {pruefung})")


def _livingdex_fang(con, tabellen):
    """Positive Begegnungsbelege aus exakten Versions-IDs, ohne gruppenweite PKHeX-Fundorte."""
    if not {"encounters", "encounter_slots", "encounter_methods", "encounter_condition_value_map"} <= tabellen:
        return {}
    bedingungen = _livingdex_bedingungen(tabellen,
        "c.identifier IN ('slot2-none', 'other-none', 'swarm-yes', 'swarm-no', 'radar-on', 'radar-off') "
        "OR c.identifier LIKE 'time-%' OR c.identifier LIKE 'weather-%' OR c.identifier LIKE 'season-%' "
        "OR c.identifier LIKE 'weekday-%' OR c.identifier LIKE 'berry-tree-type-%'")
    # Die Kartenleser-Begegnungen in Orre tragen in der PokéAPI reguläre Snag-Slots.
    # Ohne Gebietstabelle bleiben die davon betroffenen Methoden offen.
    snag = "m.identifier NOT IN ('snag', 'snag-rematch')"
    if "location_areas" in tabellen:
        snag += " OR e.location_area_id IN (SELECT id FROM location_areas WHERE COALESCE(identifier, '') <> 'card-e-room')"
    methoden = ",".join("?" for _ in LIVINGDEX_FANGMETHODEN)
    parameter = list(LIVINGDEX_FANGMETHODEN)
    eventgebiete = "1"
    if {"location_areas", "locations"} <= tabellen and spiele.PLANER_EVENTGEBIETE:
        paare = " OR ".join("(l.identifier = ? AND a.identifier = ?)" for ort, gebiete in spiele.PLANER_EVENTGEBIETE.items() for _ in gebiete)
        parameter += [x for ort, gebiete in spiele.PLANER_EVENTGEBIETE.items() for g in gebiete for x in (ort, g)]
        eventgebiete = ("e.location_area_id NOT IN (SELECT a.id FROM location_areas a JOIN locations l ON l.id = a.location_id "
                        f"WHERE {paare})")
    fang = {}
    for edition, art in con.execute(
        "SELECT DISTINCT v.identifier, p.species_id FROM encounters e "
        "JOIN versions v ON v.id = e.version_id JOIN pokemon p ON p.id = e.pokemon_id "
        "JOIN encounter_slots s ON s.id = e.encounter_slot_id AND s.version_group_id = v.version_group_id "
        "JOIN encounter_methods m ON m.id = s.encounter_method_id "
        f"WHERE m.identifier IN ({methoden}) AND s.rarity > 0 "
        f"AND ({snag}) AND {bedingungen} AND {eventgebiete}", parameter
    ):
        fang.setdefault(edition, set()).add(art)
    return fang


def _livingdex_nester(con, tabellen):
    """Eigene reguläre Galar-Nester mit positiver Rate. Sondernester und zusätzliche Bedingungen bleiben offen."""
    if not {"encounters", "encounter_slots", "encounter_methods", "encounter_condition_value_map",
            "encounter_condition_values"} <= tabellen:
        return {}
    nester = {}
    for edition, art in con.execute(
        "SELECT DISTINCT v.identifier, p.species_id FROM encounters e JOIN versions v ON v.id = e.version_id "
        "JOIN pokemon p ON p.id = e.pokemon_id JOIN encounter_slots s ON s.id = e.encounter_slot_id "
        "AND s.version_group_id = v.version_group_id JOIN encounter_methods m ON m.id = s.encounter_method_id "
        "JOIN encounter_condition_value_map b ON b.encounter_id = e.id "
        "LEFT JOIN encounter_condition_values c ON c.id = b.encounter_condition_value_id "
        "WHERE m.identifier = 'max-raid' AND s.rarity > 0 GROUP BY e.id "
        "HAVING MAX(c.identifier IN ('max-den-rarity-common', 'max-den-rarity-rare')) = 1 "
        "AND MIN(COALESCE(c.identifier IN ('max-den-rarity-common', 'max-den-rarity-rare') "
        "OR c.identifier GLOB 'max-den-rating-[1-5]-star', 0)) = 1"
    ):
        nester.setdefault(edition, set()).add(art)
    return nester


def _livingdex_export(con, tabellen, ziel, export):
    """Die lokal gespeicherten Erhaltswege nach Edition und Basis/DLC aufteilen."""
    zusatzbelege, zuchtwege, tauschwege = {}, {}, {}
    eltern = _livingdex_zuchteltern(con, tabellen)
    vorstufe = dict(con.execute("SELECT id, evolves_from_species_id FROM pokemon_species WHERE evolves_from_species_id IS NOT NULL"))
    slot2 = _livingdex_nur_slot2(con, tabellen)
    for gruppe in export.get("wege", []):
        edition, teil = gruppe["edition"], gruppe["dlc"]
        kontext = (edition, bool(teil))
        ids = sorted(ziel.intersection(gruppe["arten"]))
        if gruppe["weg"] == livingformdex.WILD_DPPT:
            ids = [art for art in ids if art not in slot2.get(edition, ())]
        if gruppe["weg"] == livingformdex.ZUCHT:
            zuchtwege.setdefault(kontext, []).extend(
                {"art": art, "von": von} for art in ids for von in eltern.get(art, ()))
        elif gruppe["weg"] == livingformdex.TAUSCH:
            # Eigentausch: die Vorstufe aus dieser Edition entwickelt sich in einer zweiten gewählten Edition.
            for art in ids:
                if art in vorstufe:
                    tauschwege[edition, art] = {"von": vorstufe[art], "art": art, "edition": edition}
        elif gruppe["weg"] == livingformdex.ENTWICKLUNG:
            # Je Art ein Beleg mit Vorstufe. Der Planer zählt ihn erst, wenn die Vorstufe in der Edition erreichbar ist.
            for art in ids:
                if art in vorstufe:
                    zusatzbelege.setdefault(kontext, []).append({"titel": "Living Form Dex", "url": livingformdex.PROJEKT,
                        "umfang": teil or "Basisspiel", "weg": "Entwicklung", "arten": [art], "von": vorstufe[art]})
        elif ids:
            zusatzbelege.setdefault(kontext, []).append({"titel": "Living Form Dex", "url": livingformdex.PROJEKT,
                "umfang": teil or "Basisspiel", "weg": gruppe["weg"], "arten": ids})
    return zusatzbelege, zuchtwege, [tauschwege[k] for k in sorted(tauschwege)]


def _livingdex_nur_slot2(con, tabellen):
    """Arten, die die PokéAPI in einer Edition nur mit einem GBA-Modul im zweiten Schacht führt (gibt es nur in Sinnoh auf dem DS)."""
    if not {"encounters", "versions", "pokemon", "encounter_condition_value_map", "encounter_condition_values"} <= tabellen:
        return {}
    mit, ohne = {}, {}
    for edition, art, slot2 in con.execute(
        "SELECT v.identifier, p.species_id, MAX(CASE WHEN c.identifier LIKE 'slot2-%' AND c.identifier <> 'slot2-none' "
        "THEN 1 ELSE 0 END) FROM encounters e JOIN versions v ON v.id = e.version_id JOIN pokemon p ON p.id = e.pokemon_id "
        "LEFT JOIN encounter_condition_value_map m ON m.encounter_id = e.id "
        "LEFT JOIN encounter_condition_values c ON c.id = m.encounter_condition_value_id GROUP BY e.id"
    ):
        (mit if slot2 else ohne).setdefault(edition, set()).add(art)
    return {edition: arten - ohne.get(edition, set()) for edition, arten in mit.items()}


def _livingdex_belege(con, tabellen, ziel):
    """Redaktionell geprüfte positive Nachweise. Artenschlüssel werden gegen den lokalen Import aufgelöst."""
    arten = dict(con.execute("SELECT identifier, id FROM pokemon_species"))
    belege = {}
    for quelle in json.loads(LIVINGDEX_BELEGE.read_text(encoding="utf-8")):
        vorstufe = arten.get(quelle.get("von"))
        if "von" in quelle and vorstufe is None:
            continue
        for edition, namen in quelle["editionen"].items():
            ids = sorted({arten[k] for k in namen if k in arten})
            if not ids:
                continue
            beleg = {"titel": quelle["titel"], "url": quelle["url"], "umfang": quelle["umfang"],
                     "arten": ids, "weg": quelle.get("weg", "Beleg im Spiel")}
            if vorstufe is not None:
                beleg["von"] = vorstufe
            belege.setdefault((edition, quelle.get("dlc", False)), []).append(beleg)
    for gruppe in json.loads(LIVINGDEX_BELEGE.with_name("livingdex_tausche.json").read_text(encoding="utf-8")):
        dlc = gruppe.get("dlc", False)
        for von, art, ort, *voraussetzung in gruppe["angebote"]:
            if arten.get(art) not in ziel or (von and von not in arten) or any(k not in arten for k in voraussetzung):
                continue
            beleg = {"titel": "Tausche mit Spielfiguren", "url": "https://bulbapedia.bulbagarden.net/wiki/In-game_trade",
                     "umfang": "DLC" if dlc else "Basisspiel", "weg": f"Tausch mit einer Spielfigur · {ort}",
                     "arten": [arten[art]]}
            if von:
                beleg["von"] = arten[von]
            if voraussetzung:
                beleg["braucht"] = [arten[k] for k in voraussetzung]
            for edition in gruppe["editionen"]:
                belege.setdefault((edition, dlc), []).append(beleg)
    if "crypto" in tabellen:
        crypto = {}
        for edition, art in con.execute("SELECT DISTINCT c.spiel, p.species_id FROM crypto c JOIN pokemon p ON p.id = c.form"):
            if art in ziel:
                crypto.setdefault(edition, []).append(art)
        for edition, ids in crypto.items():
            belege.setdefault((edition, False), []).append({"weg": "Crypto-Pokémon", "titel": "PKHeX",
                "url": "https://github.com/kwsch/PKHeX/tree/master/PKHeX.Core/Legality/Encounters/Data/Gen3",
                "umfang": "Crypto-Begegnungen dieser Edition", "arten": sorted(ids)})
    return belege


def _livingdex_geschenke(con, tabellen):
    """Gezielte, spielinterne Standardgeschenke. Gift-Zeilen können sonst z. B. fremde Speicherstände verlangen."""
    if not {"encounters", "encounter_slots", "encounter_methods", "location_areas", "locations",
            "encounter_condition_value_map"} <= tabellen:
        return {}
    bedingungen = _livingdex_bedingungen(tabellen,
        "c.identifier IN ('story-progress-beat-red', 'other-complete-mt-battle', 'story-progress-catch-all-shadow-pokemon', "
        "'story-progress-beat-team-galactic-iron-island', 'story-progress-hall-of-fame', "
        "'story-progress-master-dojo-complete-third-trial')")
    ergebnis = {}
    for edition, art, kennung, ort in con.execute(
        "SELECT DISTINCT v.identifier, p.species_id, p.identifier, l.identifier FROM encounters e "
        "JOIN versions v ON v.id = e.version_id JOIN pokemon p ON p.id = e.pokemon_id "
        "JOIN encounter_slots s ON s.id = e.encounter_slot_id AND s.version_group_id = v.version_group_id "
        "JOIN encounter_methods m ON m.id = s.encounter_method_id JOIN location_areas a ON a.id = e.location_area_id "
        "JOIN locations l ON l.id = a.location_id WHERE m.identifier IN ('gift', 'gift-egg') "
        f"AND s.rarity > 0 AND {bedingungen}"
    ):
        if kennung in LIVINGDEX_STARTERORTE.get(ort, "").split():
            ergebnis.setdefault(edition, {}).setdefault("starter", set()).add(art)
            ergebnis[edition].setdefault("starterorte", {}).setdefault(ort, set()).add(art)
        elif kennung in LIVINGDEX_SPIELGESCHENKE.get(ort, "").split():
            ergebnis.setdefault(edition, {}).setdefault("geschenke", set()).add(art)
    return ergebnis


def _livingdex_wahlen(starterorte, gepflegt, edition, ziel):
    """Entweder-oder-Wahlen einer Edition: je Ort und Region die Starterwahl (PokéAPI), dazu die gepflegten Wahlen aus
    extra/livingdex_wahlen.json (Fossilien, Geschenke). In einem Durchgang gibt es je Wahl nur eine Option. Eine Option ist
    eine Art oder ein Bündel (`buendel`, etwa Starter mit dem Affen in Schwarz/Weiß); ein Bündel ersetzt die Starterwahl."""
    gepflegt = [w for w in gepflegt if edition in w["editionen"]]
    # Ein Bündel im Basisspiel ersetzt die Starterwahl; ein Bündel im DLC nennt sie unter `ersetzt` (gilt nur mit DLC).
    gebuendelt = set().union(*(set().union(*map(set, w["buendel"])) for w in gepflegt if "buendel" in w and not w.get("dlc")))
    ersetzt = {w["ersetzt"] for w in gepflegt if w.get("ersetzt") and not w.get("dlc")}
    wahlen = []
    for ort, arten in sorted(starterorte.items()):
        for region, starter in LIVINGDEX_STARTERREGIONEN:
            auswahl = sorted(arten.intersection(starter) & ziel)
            if len(auswahl) > 1 and not set(auswahl) <= gebuendelt and f"Starterwahl ({region})" not in ersetzt:
                wahlen.append({"name": f"Starterwahl ({region})", "arten": auswahl, "optionen": [[art] for art in auswahl],
                               "dlc": False, "quelle": "PokéAPI", "url": "", "zeit": "start", "wann": "Spielbeginn",
                               "ersetzt": "", "kopplung": "", "linien": []})
    for w in gepflegt:
        if w.get("form"):   # Formwahl (Wulaosu): ändert keine Art, steht nur im Plan
            wahlen.append({"name": w["name"], "arten": [], "optionen": [], "form": w["optionen"], "dlc": bool(w.get("dlc")),
                           "quelle": "Bulbapedia", "url": w["quelle"], "zeit": w["zeit"], "wann": w["wann"], "ersetzt": "",
                           "kopplung": "", "linien": []})
            continue
        optionen = [[art for art in option if art in ziel] for option in w.get("buendel", [[art] for art in w.get("arten", ())])]
        optionen = [option for option in optionen if option]
        arten = sorted({art for option in optionen for art in option})
        if len(optionen) > 1:
            # Die gepflegte Wahl ersetzt dieselbe Wahl aus der PokéAPI (Kanto-Starter in HeartGold: erst nach Red).
            wahlen = [g for g in wahlen if set(g["arten"]) != set(arten)]
            wahlen.append({"name": w["name"], "arten": arten, "optionen": optionen, "dlc": bool(w.get("dlc")),
                           "quelle": "Bulbapedia" if "bulbagarden" in w["quelle"] else "Serebii" if "serebii" in w["quelle"] else "Spielführer",
                           "url": w["quelle"], "zeit": w["zeit"], "wann": w["wann"],
                           "ersetzt": w.get("ersetzt", "") if w.get("dlc") else "", "kopplung": w.get("kopplung", ""),
                           # Für den Pokédex (registrieren statt besitzen) zählt eine ganze Entwicklungslinie als eine Option.
                           "linien": [linie for linie in ([art for art in l if art in ziel] for l in w.get("linien", ())) if linie]})
    return wahlen


def _livingdex_zuchteltern(con, tabellen):
    """Zucht mit Ditto in Paldea. Nur zuchtfähige Nachkommen einer Grundart kommen als Eltern infrage."""
    if "pokemon_egg_groups" not in tabellen:
        return {}
    eltern = {}
    for art, von in con.execute(
        "SELECT DISTINCT s.id, wurzel.id FROM pokemon_species s JOIN pokemon_species wurzel "
        "ON wurzel.evolution_chain_id = s.evolution_chain_id AND wurzel.evolves_from_species_id IS NULL "
        "JOIN pokemon_egg_groups p ON p.species_id = s.id "
        "WHERE s.id <> wurzel.id AND p.egg_group_id NOT IN (?, ?) ORDER BY s.id", (DITTO, NO_EGGS)
    ):
        eltern.setdefault(von, []).append(art)
    return eltern


def _livingdex_levelregeln(con, tabellen):
    """Eindeutige Entwicklungen durch Level ohne weitere Bedingungen. Mehrdeutige Formregeln bleiben offen."""
    if "pokemon_evolution" not in tabellen:
        return []
    spalten = {r[1] for r in con.execute("PRAGMA table_info(pokemon_evolution)")}
    if not {"version_group_id", "minimum_level"} <= spalten:
        return []
    # Ein Beleg auf Artebene sagt z. B. nicht, ob Felino in seiner Johto- oder Paldea-Form vorliegt.
    varianten = dict(con.execute(
        "SELECT art, MIN(gen) FROM form WHERE standard = 0 AND kampfform = 0 GROUP BY art"))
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
        # 0.85.2: Eine Formzeile verwarf früher die ganze Art, etwa Gallopa in Rot (21 Arten).
        gruppe = [r for r in gruppe if not any(r.get(k) for k in LIVINGDEX_FORMFELDER)]
        if not gruppe:
            continue
        if any(r["ab"] is None or r["evolution_trigger_id"] != 1 or not r["minimum_level"]
               or any(wert not in (None, "", 0) for k, wert in r.items() if k not in LIVINGDEX_LEVELFELDER)
               or r.get("relative_physical_stats") not in (None, "") for r in gruppe):
            continue
        if len({r["minimum_level"] for r in gruppe}) != 1:
            continue
        r = min(gruppe, key=lambda x: x["ab"])
        wege.append((r["ab"], varianten.get(r["vorstufe"]), {"von": r["vorstufe"], "art": art, "level": r["minimum_level"]}))
    return sorted(wege, key=lambda paar: paar[2]["art"])
