"""pokeapi.db bauen, ohne Netz: alle PokéAPI-Tabellen 1:1, dazu aufbereitete Tabellen, Showdown und die
gepflegten Ergänzungen. Abgerufen wird in app.abruf; hier kommen nur fertige Texte an.

Aufbereitete Tabellen (deutsche Namen, Sprache 6, sonst Englisch 9):
- spiel: Editionsgruppen (Karmesin / Purpur …) mit Generation und Reihenfolge
- form: jede Form mit eigenen Werten (Typ, Basiswerte oder Fähigkeiten anders als die Standardform)
- attacke: Attacken mit deutschem Namen, Werten, Zusatzangaben und Showdown-Merkmalen
- pruefung: Abweichungen zwischen PokéAPI und Showdown für „Zu erledigen“
- fundort: Begegnungen aus den Spieldaten (PKHeX) je Spiel, Form, Gebiet und Art, mit Level und Alpha
- spawnpunkt, spawn: Spawnpunkte mit Koordinaten und wer dort bei welcher Tageszeit und welchem Wetter erscheint
- item: Items der PokéAPI, dazu die Itemlisten von PKHeX für Spiele ohne eigene Liste (Namen aus den Spieltexten)
- kartenobjekt, rezept, zutat: Kartensymbole, Sammelobjekte und Rezepte in Legenden: Arceus (Altissimo)
"""
import csv
import io
import json
import os
import re
import sqlite3

from . import altissimo, bulbapedia, companion, fehler, pokemongo, pokewiki, serebii, shiny, showdown, spiele

VERSION = "47"                 # erhöhen, wenn sich die aufbereiteten Tabellen ändern: dann baut der nächste Abgleich neu
DE, EN = 6, 9
_INT = re.compile(r"-?\d+")

# Ohne Liste der Pokémon-API (GitHub) holt der Abgleich wenigstens diese Dateien
NEEDED = (
    "abilities", "ability_names", "ability_flavor_text", "encounter_condition_value_map", "encounter_condition_value_prose",
    "encounter_condition_values", "encounter_method_prose", "encounter_methods", "encounter_slots", "encounters",
    "evolution_chains", "evolution_trigger_prose",
    "generations", "item_names", "items", "location_area_prose", "location_areas", "location_names", "locations", "move_changelog",
    "move_damage_class_prose", "move_flavor_text", "move_meta", "move_meta_stat_changes", "move_names", "moves", "pokedex_prose", "pokedex_version_groups",
    "pokedexes", "pokemon", "pokemon_abilities", "pokemon_dex_numbers", "pokemon_evolution", "pokemon_form_names", "pokemon_forms",
    "pokemon_move_method_prose", "pokemon_move_methods", "pokemon_moves", "pokemon_species", "pokemon_species_flavor_text",
    "pokemon_species_names", "pokemon_stats", "pokemon_types", "pokemon_types_past", "regions", "stat_names", "stats",
    "time_of_day_prose", "type_efficacy", "type_efficacy_past", "type_names", "types", "version_group_regions", "version_groups",
    "version_names", "versions",
    # Mehr Details, TM-Nummern und Items
    "egg_group_prose", "growth_rates", "item_categories", "item_flavor_text", "item_game_indices", "item_prose", "machines",
    "pokemon_egg_groups",
    # getragene Items wilder Pokémon (fehlte bis 0.58.1 in dieser Liste: ohne die Dateiliste von GitHub blieben sie leer)
    "pokemon_items",
    # noch ungenutzt, für Wesen und Beeren
    "berries", "nature_names", "natures",
)
# Ohne diese Dateien ist die Datenbank unbrauchbar: Der Abgleich bricht ab und die alte bleibt
REQUIRED = ("pokemon", "pokemon_species", "pokemon_species_names", "pokemon_types", "pokemon_stats", "types", "type_names",
            "type_efficacy", "moves", "move_names", "pokemon_moves", "version_groups", "versions", "version_names")

# Mindestmengen für die Selbstprüfung
MIN_SPECIES, MIN_MOVES, MIN_GAMES = 1025, 900, 25
EIGENE_SPIELE = spiele.EIGENE        # Spiele, die die PokéAPI nicht führt: stehen im Spielprofil (app/spiele.py, Feld „eigen“)


def _table_name(name):
    if not re.fullmatch(r"[a-z0-9_]+", name):
        raise ValueError(f"ungültiger Tabellenname {name!r}")
    return name


def import_csv(con, name, text):
    """Eine CSV-Datei als Tabelle; Spalten nur aus Zahlen werden INTEGER, alles andere TEXT."""
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return 0
    head, body = rows[0], [r for r in rows[1:] if r]
    if not all(re.fullmatch(r"[a-z0-9_]+", h) for h in head):
        raise ValueError(f"{name}: unerwartete Kopfzeile")
    width = len(head)
    body = [r + [""] * (width - len(r)) if len(r) < width else r[:width] for r in body]
    kinds = []
    for i in range(width):
        vals = [r[i] for r in body if r[i] != ""]
        kinds.append("INTEGER" if vals and all(_INT.fullmatch(v) for v in vals) else "TEXT")
    t = _table_name(name)
    cols = ", ".join(f'"{h}" {k}' for h, k in zip(head, kinds))
    con.execute(f'DROP TABLE IF EXISTS "{t}"')
    con.execute(f'CREATE TABLE "{t}" ({cols})')
    conv = [(lambda v: int(v) if v != "" else None) if k == "INTEGER" else (lambda v: v if v != "" else None) for k in kinds]
    con.executemany(f'INSERT INTO "{t}" VALUES ({", ".join("?" * width)})',
                    ([c(v) for c, v in zip(conv, r)] for r in body))
    return len(body)


def _has(con, table):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def _names(con, table, key, col="name"):
    """{id: deutscher Name, sonst englischer} aus einer *_names- oder *_prose-Tabelle."""
    out = {}
    if not _has(con, table):
        return out
    for k, lang, n in con.execute(f'SELECT "{key}", local_language_id, "{col}" FROM "{table}" WHERE local_language_id IN (?, ?)', (DE, EN)):
        if n and (lang == DE or k not in out):
            out[k] = n
    return out


def _derive_spiel(con):
    vn = _names(con, "version_names", "version_id")
    groups = {}
    for vid, vg, ident in con.execute("SELECT id, version_group_id, identifier FROM versions ORDER BY id"):
        groups.setdefault(vg, []).append(vn.get(vid) or ident)
    con.execute("CREATE TABLE spiel (id INTEGER PRIMARY KEY, kennung TEXT, name TEXT, gen INTEGER, reihenfolge INTEGER)")
    con.executemany("INSERT INTO spiel VALUES (?, ?, ?, ?, ?)",
                    [(i, k, game_name(groups.get(i) or [k]), g, o)
                     for i, k, g, o in con.execute('SELECT id, identifier, generation_id, "order" FROM version_groups')])
    # Spiele, die die PokéAPI (noch) nicht führt: als eigener Eintrag ohne Pokédex, damit Karte und Spielwissen sie finden
    for kennung, name, gen in EIGENE_SPIELE:
        if not con.execute("SELECT 1 FROM spiel WHERE kennung = ?", (kennung,)).fetchone():
            i, o = con.execute("SELECT MAX(id) + 1, MAX(reihenfolge) + 1 FROM spiel").fetchone()
            con.execute("INSERT INTO spiel VALUES (?, ?, ?, ?, ?)", (max(i or 1, 1000), kennung, name, gen, o or 1))


def game_name(names):
    """„Schwert: Die Insel der Rüstung“ und „Schild: Die Insel der Rüstung“ → „Schwert / Schild: Die Insel der Rüstung“."""
    parts = [n.split(": ", 1) for n in names]
    if len(names) > 1 and all(len(p) == 2 for p in parts) and len({p[1] for p in parts}) == 1:
        return " / ".join(p[0] for p in parts) + ": " + parts[0][1]
    return " / ".join(names)


# Kürzel weiterer Regional-Dexe eines Spiels vor der Nummer (der erste Dex hat keins)
DEX_KURZ = {"kalos-coastal": "K", "kalos-mountain": "B", "original-melemele": "M", "original-akala": "A", "original-ulaula": "U",
            "original-poni": "P", "updated-melemele": "M", "updated-akala": "A", "updated-ulaula": "U", "updated-poni": "P",
            "isle-of-armor": "R", "crown-tundra": "K", "kitakami": "K", "blueberry": "B", "hyperspace": "H"}


def _derive_spiel_form(con, mods=()):
    """Welche Formen es in welchem Spiel gibt, mit Nummer im Regional-Dex. Grundlage: die Regional-Dexe des Spiels;
    je Art die Formen mit eigener Lernliste im Spiel, sonst die Standardform. Spiele ohne Regional-Dex
    (Colosseum, XD …): alle Formen mit Lernliste im Spiel. mods: Kennungen der Spiele, deren Lernlisten Showdown führt
    (_derive_mod_lernen); dort zählt eine Art mit Lernliste auch, wenn ihr die Nummer im Dex des Spiels noch fehlt."""
    learn = set(con.execute("SELECT DISTINCT pokemon_id, version_group_id FROM pokemon_moves"))
    forms = {}
    for fid, art, std in con.execute("SELECT id, art, standard FROM form WHERE relevant = 1"):
        forms.setdefault(art, []).append((fid, std))
    dex = {}
    if _has(con, "pokedex_version_groups") and _has(con, "pokemon_dex_numbers"):
        # mehrere Regional-Dexe (X/Y, Sonne/Mond mit Inseln, Schwert/Schild mit Erweiterungen …): die Nummer aus dem ersten
        # Dex des Spiels, in dem die Art steht; dazu welcher Dex (0 = der erste) und sein Kürzel
        q = ("SELECT pvg.version_group_id, n.species_id, n.pokedex_number, d.identifier FROM pokedex_version_groups pvg "
             "JOIN pokemon_dex_numbers n ON n.pokedex_id = pvg.pokedex_id JOIN pokedexes d ON d.id = pvg.pokedex_id "
             "WHERE d.identifier != 'national' ORDER BY pvg.version_group_id, d.id, n.pokedex_number")
        order = {}
        for vg, sp, nr, ident in con.execute(q):
            k = order.setdefault(vg, [])
            if ident not in k:
                k.append(ident)
            dex.setdefault(vg, {}).setdefault(sp, (nr, k.index(ident), DEX_KURZ.get(ident, "") if k.index(ident) else ""))
    rows = []
    mods = {r[0] for k in mods for r in con.execute("SELECT id FROM spiel WHERE kennung = ?", (k,))}
    for vg, in con.execute("SELECT id FROM spiel"):
        species = dex.get(vg)
        if species:
            if vg in mods:                    # erlaubt laut Showdown, bei der PokéAPI noch ohne Nummer im Dex des Spiels
                species = {**{sp: (None, 0, "") for sp, fs in forms.items() if any((f, vg) in learn for f, _ in fs)}, **species}
            for sp, (nr, di, dk) in species.items():
                fs = forms.get(sp) or []
                own = [f for f, _ in fs if (f, vg) in learn]
                for f in own or [f for f, std in fs if std]:
                    rows.append((vg, f, nr, di, dk))
        else:
            for sp, fs in forms.items():
                for f, _ in fs:
                    if (f, vg) in learn:
                        rows.append((vg, f, None, 0, ""))
    con.execute("CREATE TABLE spiel_form (spiel INTEGER, form INTEGER, nr INTEGER, dex INTEGER DEFAULT 0, dexk TEXT DEFAULT '', "
                "PRIMARY KEY (spiel, form))")
    con.executemany("INSERT OR IGNORE INTO spiel_form VALUES (?, ?, ?, ?, ?)", rows)


def mega_name(art, ident, variante=None):
    """Deutscher Name einer Mega-Form ohne deutschen Eintrag in der PokéAPI, gebildet wie die vorhandenen: „Mega-Glurak X“.
    variante: Name der Grundform, wenn die Art mehrere hat („Mega-Nigiragi (Gebogene Form)“)."""
    zusatz = ident.rsplit("-", 1)[-1]
    return f"Mega-{art}" + (f" {zusatz.upper()}" if zusatz in ("x", "y", "z") else "") + (f" ({variante})" if variante else "")


def _derive_form(con):
    """Formen mit eigenen Werten. Rein optische Formen und Formen, die sich nur im Aussehen unterscheiden
    (Gigadynamax, Pikachu mit Kappe), fallen weg: gleiche Typen, Werte und Fähigkeiten wie die Standardform."""
    species = {r[0]: r for r in con.execute(
        "SELECT id, identifier, generation_id, evolves_from_species_id, is_legendary, is_mythical, is_baby, evolution_chain_id "
        "FROM pokemon_species")}
    sname = _names(con, "pokemon_species_names", "pokemon_species_id")
    parents = {r[3] for r in species.values() if r[3]}
    types, stats, abil = {}, {}, {}
    for pid, tid, slot in con.execute("SELECT pokemon_id, type_id, slot FROM pokemon_types ORDER BY slot"):
        types.setdefault(pid, []).append(tid)
    for pid, sid, val in con.execute("SELECT pokemon_id, stat_id, base_stat FROM pokemon_stats ORDER BY stat_id"):
        if 1 <= sid <= 6:
            stats.setdefault(pid, [0] * 6)[sid - 1] = val
    for pid, aid, hidden in con.execute("SELECT pokemon_id, ability_id, is_hidden FROM pokemon_abilities ORDER BY slot"):
        abil.setdefault(pid, []).append([aid, hidden])
    ohne_name = set()   # Mega-Formen ohne deutschen Namen
    form = {}           # Standardform je Pokémon: Name, Formname, Einführung, Kampfform
    fnames, deutsch = {}, set()
    if _has(con, "pokemon_form_names"):
        for fid, lang, fn, pn in con.execute("SELECT pokemon_form_id, local_language_id, form_name, pokemon_name FROM pokemon_form_names "
                                             "WHERE local_language_id IN (?, ?)", (DE, EN)):
            if lang == DE or fid not in fnames:
                fnames[fid] = (fn, pn)
            if lang == DE and pn:
                deutsch.add(fid)
    vg_gen = dict(con.execute("SELECT id, generation_id FROM version_groups"))
    if _has(con, "pokemon_forms"):
        for fid, pid, vg, battle, mega in con.execute(
                "SELECT id, pokemon_id, introduced_in_version_group_id, is_battle_only, is_mega FROM pokemon_forms WHERE is_default = 1"):
            form[pid] = (fnames.get(fid, (None, None)), vg_gen.get(vg), battle, mega)
            if mega and fid not in deutsch:
                ohne_name.add(pid)
    rows = []
    pokemon = list(con.execute("SELECT id, identifier, species_id, is_default FROM pokemon ORDER BY id"))
    default = {sp: pid for pid, _, sp, d in pokemon if d}
    ids = {ident: pid for pid, ident, _, _ in pokemon}
    for pid, ident, sp, is_def in pokemon:
        s = species.get(sp)
        if not s or pid not in types or pid not in stats:
            continue
        base = default.get(sp)
        same = (not is_def and base in types and types[pid] == types.get(base) and stats[pid] == stats.get(base)
                and sorted(a for a, _ in abil.get(pid, [])) == sorted(a for a, _ in abil.get(base, [])))
        (fname, pname), fgen, battle, mega = form.get(pid, ((None, None), None, 0, 0))
        name = sname.get(sp) or s[1]
        if not is_def:
            if pid in ohne_name and "-mega" in ident and sp in sname:
                grund = ids.get(ident.split("-mega")[0])           # Grundform mit eigenem Namen: Nigiragi, Psiaugon, Magearna
                mehrere = sum(x == sp and "-mega" in k and k[-2:] not in ("-x", "-y", "-z") for _, k, x, _ in pokemon) > 1
                fname = pname = mega_name(name, ident, form[grund][0][0] if mehrere and grund in form else None)
            name = pname or (f"{name} ({fname})" if fname else f"{name} ({ident[len(s[1]) + 1:] or ident})")
        t = types[pid] + [None]
        rows.append((pid, sp, ident, name, fname if not is_def else None, t[0], t[1], *stats[pid], sum(stats[pid]),
                     max(s[2] or 0, fgen or 0), int(bool(s[4])), int(bool(s[5])), int(bool(s[6])), int(sp not in parents),
                     int(bool(is_def)), int(bool(battle)), int(bool(mega)), int(not same), json.dumps(abil.get(pid, [])), s[7]))
    con.execute("""CREATE TABLE form (id INTEGER PRIMARY KEY, art INTEGER, kennung TEXT, name TEXT, formname TEXT, typ1 INTEGER, typ2 INTEGER,
        kp INTEGER, ang INTEGER, vert INTEGER, spang INTEGER, spvert INTEGER, init INTEGER, summe INTEGER, gen INTEGER,
        legendaer INTEGER, mysterioes INTEGER, baby INTEGER, endstufe INTEGER, standard INTEGER, kampfform INTEGER, mega INTEGER,
        relevant INTEGER, faehigkeiten TEXT, kette INTEGER)""")
    con.executemany(f"INSERT INTO form VALUES ({', '.join('?' * 25)})", rows)
    con.execute("CREATE INDEX form_art ON form(art)")


# Merkmale aus Showdown, die die Attackenwertung braucht
SD_FLAGS = ("recharge", "charge", "contact", "punch", "bite", "sound", "pulse", "slicing")


# Kurz-Info einer Attacke aus den Metadaten der PokéAPI (Statuswirkung, Wertänderung, Heilung)
AILMENT = {1: "paralysiert", 2: "schläfert ein", 3: "friert ein", 4: "verbrennt", 5: "vergiftet", 6: "verwirrt", 7: "macht verliebt",
           8: "hält fest", 9: "Albtraum", 12: "verhindert Wiederholung", 13: "blockiert eine Attacke", 14: "macht müde (schläft nächste Runde ein)",
           15: "verhindert Heilung", 18: "Egelsamen: saugt jede Runde KP ab", 19: "verhindert Items", 20: "alle gehen in 3 Runden k. o.",
           21: "Verwurzler: heilt jede Runde"}
STAT_KURZ = {1: "KP", 2: "Angriff", 3: "Verteidigung", 4: "Sp.-Angriff", 5: "Sp.-Verteidigung", 6: "Initiative", 7: "Genauigkeit",
             8: "Fluchtwert"}
SELF_TARGETS = (3, 4, 5, 7, 13, 15)        # Ziel der Attacke: Anwender oder eigene Seite
UNUSABLE = "kann nicht eingesetzt werden"  # Beschreibung gestrichener Attacken in neueren Spielen


def move_short(cat, ailment, ail_chance, stat_chance, changes, healing, drain, target, status, flinch=0):
    """Kurz-Info wie „Verteidigung −1 (Gegner)“ oder „paralysiert (30 %)“; leer, wenn die Metadaten nichts hergeben.
    cat: Kategorie der PokéAPI (2 Werte ändern, 6 Schaden und Gegner senken, 7 Schaden und selbst erhöhen); changes: [(Wert, Stufen)]."""
    parts = []
    if ailment in AILMENT:
        parts.append(AILMENT[ailment] + (f" ({ail_chance} %)" if ail_chance and ail_chance < 100 else ""))
    if flinch and flinch > 0:
        parts.append("Gegner schreckt zurück" + (f" ({flinch} %)" if flinch < 100 else ""))
    if changes:
        self_side = cat == 7 or (cat not in (5, 6) and target in SELF_TARGETS)
        for up in (True, False):
            xs = [(STAT_KURZ.get(s, "?"), c) for s, c in changes if (c > 0) == up]
            if not xs:
                continue
            who = "Gegner" if cat == 5 or not self_side else "selbst"       # Angeberei, Schmeichler erhöhen den Gegner
            sign = "+" if up else "−"
            steps = {abs(c) for _, c in xs}
            txt = f"{', '.join(n for n, _ in xs)} {sign}{min(steps)}" if len(steps) == 1 \
                else ", ".join(f"{n} {sign}{abs(c)}" for n, c in xs)
            parts.append(f"{txt} ({who}{f', {stat_chance} %' if stat_chance and stat_chance < 100 else ''})")
    if healing and healing > 0:
        parts.append(f"heilt {healing} % der KP")
    if drain and drain > 0:
        parts.append(f"saugt {drain} % des Schadens als KP ab")
    if cat == 9:
        parts.append("K.-o.-Attacke")
    if cat == 12 and status:
        parts.append("erzwingt einen Wechsel")
    return " · ".join(parts)


def _sd_formen(con, sd_dex):
    """Showdown-Kennung → Pokémon der PokéAPI, für alle Einträge von pokedex.ts, die sich zuordnen lassen."""
    pokemon = {showdown.sd_id(k): i for i, k in con.execute("SELECT id, identifier FROM pokemon")}
    standard = dict(con.execute("SELECT species_id, id FROM pokemon WHERE is_default = 1"))
    out = {}
    for k, v in sd_dex.items():
        pid = pokemon.get(showdown.sd_id(showdown.FORM_KENNUNG.get(k, k))) or (None if v.get("forme") else standard.get(v.get("num")))
        if pid:
            out[k] = pid
    return out


def _derive_mod_lernen(con, sd_dex, sd_texts):
    """Lernlisten der Spiele mit eigenem Showdown-Mod (showdown.MOD_SPIELE: Champions). Showdown führt sie auf dem Stand des
    laufenden Regelwerks, die PokéAPI hängt nach; deshalb ersetzt seine Liste die der PokéAPI, Form für Form. Mega- und
    Kampfformen nehmen die Liste der Form, aus der sie entstehen. Formen, die Showdown nicht führt, behalten ihre Liste.
    Damit stehen auch alle erlaubten Formen in spiel_form (dort zählt, wer im Spiel eine Lernliste hat).
    Gibt ({Spiel: Zahl der Formen}, [Kennungen ohne Gegenstück in der PokéAPI oder ohne Liste]) zurück."""
    zahl, offen = {}, []
    if not _has(con, "pokemon_moves"):
        return zahl, offen
    vgs = {k: i for i, k in con.execute("SELECT id, kennung FROM spiel")}
    moves = {showdown.sd_id(k): i for i, k in con.execute("SELECT id, identifier FROM moves WHERE id < 10000")}
    formen = _sd_formen(con, sd_dex)
    for spiel, mod in showdown.MOD_SPIELE.items():
        listen = showdown.learnsets(sd_texts.get(f"{mod}/learnsets"))
        erlaubt = showdown.erlaubte_formen(sd_texts.get(f"{mod}/formats-data"))
        vg = vgs.get(spiel)
        if vg is None or not listen or not erlaubt:
            continue
        # Lernweg wie bei der PokéAPI für dieses Spiel („train“ in Champions), sonst Maschine
        r = con.execute("SELECT pokemon_move_method_id FROM pokemon_moves WHERE version_group_id = ? GROUP BY 1 ORDER BY COUNT(*) DESC",
                        (vg,)).fetchone()
        weg, neu = r[0] if r else 4, {}
        for k in sorted(erlaubt & set(sd_dex)):
            v = sd_dex[k]
            liste = next((listen[x] for x in (k, showdown.sd_id(v.get("battleOnly") if isinstance(v.get("battleOnly"), str) else ""),
                                              showdown.sd_id(v.get("baseSpecies"))) if x in listen), None)
            ids = [moves[m] for m in liste or () if m in moves]
            if k not in formen or not ids:
                offen.append(k)
                continue
            neu.setdefault(formen[k], ids)
        for pid, ids in neu.items():
            con.execute("DELETE FROM pokemon_moves WHERE version_group_id = ? AND pokemon_id = ?", (vg, pid))
            con.executemany("INSERT INTO pokemon_moves (pokemon_id, version_group_id, move_id, pokemon_move_method_id, level) "
                            "VALUES (?, ?, ?, ?, 0)", [(pid, vg, m, weg) for m in dict.fromkeys(ids)])
        zahl[spiel] = len(neu)
    return zahl, offen


SD_WERT = {"atk": 2, "def": 3, "spa": 4, "spd": 5, "spe": 6, "accuracy": 7}         # Wert bei Showdown → STAT_KURZ


def mod_kurz(kurz, neu, vorher):
    """Kurz-Info einer Attacke (move_short) mit den Änderungen eines Mods: andere Chance der Zusatzwirkung (0: gestrichen) und
    andere Stufen einer Wertänderung. Was sich nicht eindeutig zuordnen lässt, bleibt."""
    teile = kurz.split(" · ") if kurz else []
    alt = f"{vorher.get('chance')} %"
    if "chance" in neu and vorher.get("chance"):
        teile = [t.replace(alt, f"{neu['chance']} %") if neu["chance"] else "" if alt in t else t for t in teile]
    for wert, stufen in (neu.get("boosts") or {}).items():
        war = (vorher.get("boosts") or {}).get(wert)
        text = lambda n: f"{STAT_KURZ.get(SD_WERT.get(wert), '?')} {'+' if n > 0 else '−'}{abs(n)}"
        if war and war != stufen:
            teile = [t.replace(text(war), text(stufen)) for t in teile]
    return " · ".join(t for t in teile if t)


def _namen_ergaenzen(con, regeln):
    """Deutsche Namen neuer Fähigkeiten aus extra/champions_regeln.json, solange die PokéAPI keinen führt."""
    if not _has(con, "abilities") or not _has(con, "ability_names"):
        return
    for r in (regeln or {}).values():
        for k, v in (r.get("faehigkeiten") or {}).items():
            if v.get("name"):
                con.execute("INSERT INTO ability_names (ability_id, local_language_id, name) SELECT id, ?, ? FROM abilities WHERE identifier = ? "
                            "AND NOT EXISTS (SELECT 1 FROM ability_names n WHERE n.ability_id = abilities.id AND n.local_language_id = ?)", (DE, v["name"], k, DE))


def _mod_regeln_offen(con, sd_texts, regeln):
    """Regeln der Mods, die als Programmtext dastehen und die extra/champions_regeln.json nicht oder in einem anderen Stand kennt
    (Prüfsumme): ["champions/moves/saltcure", …]. Attacken zählen nur, wenn sie im Spiel erlernbar sind, Fähigkeiten nur, wenn eine
    Form im Spiel sie hat. Der Wächter macht daraus einen Hinweis."""
    offen = []
    for spiel, mod in showdown.MOD_SPIELE.items():
        r = (regeln or {}).get(spiel) or {}
        bekannt = {("moves", showdown.sd_id(k)): v.get("programm") for k, v in (r.get("attacken") or {}).items()}
        bekannt.update({("abilities", showdown.sd_id(k)): v.get("programm") for k, v in (r.get("faehigkeiten") or {}).items()})
        bekannt.update({("conditions", k): v.get("programm") for k, v in (r.get("status") or {}).items()})
        bekannt.update({tuple(k.split("/", 1)): v for k, v in (r.get("gleich") or {}).items()})
        im_spiel = {}
        if _has(con, "pokemon_moves"):
            im_spiel["moves"] = {showdown.sd_id(k) for (k,) in con.execute(
                "SELECT DISTINCT a.kennung FROM attacke a JOIN pokemon_moves p ON p.move_id = a.id JOIN spiel s ON s.id = p.version_group_id "
                "WHERE s.kennung = ?", (spiel,))}
        if _has(con, "pokemon_abilities") and _has(con, "abilities"):
            im_spiel["abilities"] = {showdown.sd_id(k) for (k,) in con.execute(
                "SELECT DISTINCT b.identifier FROM abilities b JOIN pokemon_abilities p ON p.ability_id = b.id JOIN spiel_form f ON f.form = p.pokemon_id "
                "JOIN spiel s ON s.id = f.spiel WHERE s.kennung = ?", (spiel,))}
        for datei in showdown.MOD_REGELN:
            for k, summe in sorted(showdown.programm(sd_texts.get(f"{mod}/{datei}")).items()):
                if bekannt.get((datei, k)) != summe and k in im_spiel.get(datei, {k}):
                    offen.append(f"{spiel}/{datei}/{k}")
    return offen


def _derive_mod_attacken(con, sd_texts, regeln=None):
    """Attackenwerte der Spiele mit eigenem Showdown-Mod nach attacke_spiel: für jede dort erlernbare Attacke die AP, dazu
    Stärke, Genauigkeit (0: trifft immer), Typ, Merkmale, Wertänderungen am Anwender und Kurz-Info, wo der Mod sie ändert.
    regeln (extra/champions_regeln.json): gepflegte Kurz-Info, wo die Wirkung bei Showdown als Programmtext steht; sie geht vor.
    geaendert sagt, ob außer den AP etwas anders ist (die AP rechnet Champions für alle Attacken um). Gibt die Zahl der
    Attacken mit anderen Werten zurück."""
    n = 0
    typen = {str(k).lower(): i for i, k in con.execute("SELECT id, identifier FROM types")}
    for spiel, mod in showdown.MOD_SPIELE.items():
        werte = showdown.mod_attacken(sd_texts.get("moves"), sd_texts.get(f"{mod}/moves")) if sd_texts.get(f"{mod}/moves") else {}
        if not werte or not _has(con, "pokemon_moves"):
            continue
        for mid, ident, kurz in con.execute("SELECT DISTINCT a.id, a.kennung, a.kurz FROM attacke a JOIN pokemon_moves p ON p.move_id = a.id "
                                            "JOIN spiel s ON s.id = p.version_group_id WHERE s.kennung = ?", (spiel,)).fetchall():
            v = werte.get(showdown.sd_id(ident))
            if not v:
                continue
            neu = v["neu"]
            ap = showdown.MOD_AP[mod](v["pp"], v["fest"]) if mod in showdown.MOD_AP and v["pp"] else v["pp"]
            regel = (((regeln or {}).get(spiel) or {}).get("attacken") or {}).get(ident) or {}
            kurz_neu = regel.get("text") or mod_kurz(kurz or "", neu, v["vorher"])
            zeile = {"staerke": neu.get("basePower"), "genauigkeit": 0 if neu.get("accuracy") is True else neu.get("accuracy"),
                     "typ": typen.get(str(neu.get("type")).lower()),
                     "merkmale": json.dumps(sorted(f for f in neu["flags"] if f in SD_FLAGS)) if "flags" in neu else None,
                     "selbst": json.dumps(neu["selfBoosts"]) if "selfBoosts" in neu else None,
                     "kurz": kurz_neu if kurz_neu != (kurz or "") else None}
            anders = any(x is not None for x in zeile.values())
            con.execute("INSERT OR REPLACE INTO attacke_spiel (spiel, attacke, ap, geaendert, staerke, genauigkeit, typ, merkmale, selbst, kurz) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (spiel, mid, ap, int(anders), *zeile.values()))
            n += anders
    return n


def _derive_mod_items(con, sd_texts):
    """Items der Spiele mit eigenem Showdown-Mod: in item.spiele steht das Spiel genau bei
    den Items, die dort erlaubt sind. Gibt ihre Zahl zurück."""
    n = 0
    for spiel, mod in showdown.MOD_SPIELE.items():
        r = con.execute("SELECT id FROM spiel WHERE kennung = ?", (spiel,)).fetchone()
        if not r or not sd_texts.get("items") or not sd_texts.get(f"{mod}/items"):
            continue
        erlaubt = {showdown.sd_id(showdown.ITEM_KENNUNG.get(k, k)) for k in showdown.erlaubte_items(sd_texts["items"], sd_texts[f"{mod}/items"])}
        for iid, ident, spiele_ in con.execute("SELECT id, kennung, spiele FROM item").fetchall():
            da = set(json.loads(spiele_ or "[]"))
            soll = da | {r[0]} if showdown.sd_id(ident) in erlaubt else da - {r[0]}
            n += r[0] in soll
            if soll != da:
                con.execute("UPDATE item SET spiele = ? WHERE id = ?", (json.dumps(sorted(soll)), iid))
    return n


def _derive_attacke(con, sd_moves, kurz_extra=None):
    kurz_extra = kurz_extra or {}
    names = _names(con, "move_names", "move_id")
    meta = {}
    if _has(con, "move_meta"):
        for r in con.execute("SELECT move_id, min_hits, max_hits, drain, healing, crit_rate, flinch_chance, meta_category_id, "
                             "meta_ailment_id, ailment_chance, stat_chance FROM move_meta"):
            meta[r[0]] = r[1:]
    changes = {}
    if _has(con, "move_meta_stat_changes"):
        for mid, stat, change in con.execute("SELECT move_id, stat_id, change FROM move_meta_stat_changes"):
            changes.setdefault(mid, []).append((stat, change))
    targets = dict(con.execute("SELECT id, target_id FROM moves"))
    text = {}
    if _has(con, "move_flavor_text"):
        # Neuester deutscher Text; „kann nicht eingesetzt werden“ (gestrichene Attacke) nur, wenn es keinen anderen gibt
        for mid, txt in con.execute("SELECT move_id, flavor_text FROM move_flavor_text WHERE language_id = ? ORDER BY version_group_id", (DE,)):
            txt = " ".join(str(txt).split())
            if UNUSABLE not in txt or mid not in text:
                text[mid] = txt
    rows = []
    for mid, ident, gen, typ, power, pp, acc, prio, cls, eff in con.execute(
            "SELECT id, identifier, generation_id, type_id, power, pp, accuracy, priority, damage_class_id, effect_id FROM moves"):
        if mid >= 10000:            # Z- und Dyna-Attacken der Spieldaten-Sonderfälle
            continue
        m = meta.get(mid, (None,) * 10)
        kurz = move_short(m[6], m[7], m[8], m[9], changes.get(mid), m[3], m[2], targets.get(mid), cls == 1, m[5]) if m[6] is not None else ""
        kurz = kurz or str(kurz_extra.get(ident) or "")        # gepflegt in extra/attacken_kurz.json, wo die Metadaten nichts hergeben
        sd = sd_moves.get(showdown.sd_id(ident), {})
        flags = sorted(f for f in (sd.get("flags") or {}) if f in SD_FLAGS)
        hits = sd.get("multihit")
        rows.append((mid, ident, names.get(mid) or ident, gen, typ, power, acc, pp, prio, cls, eff,
                     m[0], m[1], m[2], m[3], m[4], m[5], json.dumps(flags), json.dumps(sd.get("selfBoosts") or {}),
                     json.dumps(hits) if hits else None, text.get(mid), kurz))
    con.execute("""CREATE TABLE attacke (id INTEGER PRIMARY KEY, kennung TEXT, name TEXT, gen INTEGER, typ INTEGER, staerke INTEGER,
        genauigkeit INTEGER, ap INTEGER, prio INTEGER, klasse INTEGER, effekt INTEGER, min_treffer INTEGER, max_treffer INTEGER,
        entzug INTEGER, heilung INTEGER, krit INTEGER, zurueckschrecken INTEGER, merkmale TEXT, selbst TEXT, mehrfach TEXT, text TEXT,
        kurz TEXT)""")
    con.executemany(f"INSERT INTO attacke VALUES ({', '.join('?' * 22)})", rows)


def _sd_tables(con, sd_dex, sd_moves):
    con.execute("CREATE TABLE sd_pokemon (id TEXT PRIMARY KEY, num INTEGER, name TEXT, typen TEXT, werte TEXT, item TEXT)")
    con.executemany("INSERT INTO sd_pokemon VALUES (?, ?, ?, ?, ?, ?)",
                    [(k, v.get("num"), v.get("name"), json.dumps(v.get("types") or []), json.dumps(v.get("baseStats") or {}),
                      v.get("requiredItem"))                       # Mega-Stein, Tafel … der Form
                     for k, v in sd_dex.items()])
    con.execute("CREATE TABLE sd_attacke (id TEXT PRIMARY KEY, num INTEGER, name TEXT, typ TEXT, staerke INTEGER, genauigkeit INTEGER, "
                "ap INTEGER, prio INTEGER, klasse TEXT)")
    con.executemany("INSERT INTO sd_attacke VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [(k, v.get("num"), v.get("name"), v.get("type"), v.get("basePower"),
                      v.get("accuracy") if isinstance(v.get("accuracy"), int) and v.get("accuracy") is not True else None,
                      v.get("pp"), v.get("priority"), v.get("category")) for k, v in sd_moves.items()])


SD_STATS = ("hp", "atk", "def", "spa", "spd", "spe")


def _derive_werte_alt(con, mods):
    """Basiswerte früherer Generationen (Tabelle werte_alt: form, gen, sechs Werte), nur wo sie von heute abweichen.
    mods: {Generation: {Showdown-Kennung: baseStats}}; Generation N gilt der erste Mod ab N, der den Wert ändert.
    In Generation 1 ist Sp.-Angriff = Sp.-Verteidigung = Spezial."""
    con.execute("CREATE TABLE werte_alt (form INTEGER, gen INTEGER, kp INTEGER, ang INTEGER, vert INTEGER, spang INTEGER, "
                "spvert INTEGER, init INTEGER, PRIMARY KEY (form, gen))")
    gens = sorted(mods)
    rows = []
    for fid, ident, *now in con.execute("SELECT id, kennung, kp, ang, vert, spang, spvert, init FROM form"):
        key = showdown.sd_id(ident)
        for g in range(1, 9):
            bs = next((mods[m][key] for m in gens if m >= g and key in mods[m]), None)
            if not bs:
                continue
            vals = [bs.get(k, now[i]) for i, k in enumerate(SD_STATS)]
            if vals != list(now) and all(isinstance(v, int) for v in vals):
                rows.append((fid, g, *vals))
    con.executemany("INSERT INTO werte_alt VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    return len(rows)


STAT_DE = ("KP", "Angriff", "Verteidigung", "Sp.-Angriff", "Sp.-Verteidigung", "Initiative")


def _derive_pruefung(con, sd_dex, sd_moves):
    """Abweichungen zwischen PokéAPI und Showdown: Basiswerte und Typen je Form, Stärke, Genauigkeit, AP,
    Priorität und Typ je Attacke. Nur was in beiden Quellen steht, wird verglichen."""
    tname = dict(con.execute("SELECT id, identifier FROM types"))
    out = []
    for fid, ident, name, t1, t2, *st in con.execute(
            "SELECT id, kennung, name, typ1, typ2, kp, ang, vert, spang, spvert, init FROM form"):
        sd = sd_dex.get(showdown.sd_id(ident))
        if not sd:
            continue
        bs = sd.get("baseStats") or {}
        for i, k in enumerate(SD_STATS):
            if k in bs and bs[k] != st[i]:
                out.append(("form", str(fid), name, STAT_DE[i], str(st[i]), str(bs[k])))
        mine = [tname.get(t, "").lower() for t in (t1, t2) if t]
        theirs = [str(t).lower() for t in sd.get("types") or []]
        if theirs and mine != theirs:
            out.append(("form", str(fid), name, "Typen", " / ".join(mine), " / ".join(theirs)))
    for mid, ident, name, typ, power, acc, pp, prio in con.execute(
            "SELECT id, kennung, name, typ, staerke, genauigkeit, ap, prio FROM attacke"):
        sd = sd_moves.get(showdown.sd_id(ident))
        if not sd or sd.get("isNonstandard") in ("CAP", "LGPE", "Custom"):
            continue
        sacc = sd.get("accuracy")
        # Stärke 1 heißt bei der PokéAPI „berechnet“ (Vendetta, Verderben), Showdown schreibt dafür 0: gleichwertig
        pairs = [("Stärke", 0 if (power or 0) <= 1 else power, sd.get("basePower") or 0),
                 ("Genauigkeit", acc, None if sacc is True else sacc),
                 ("AP", pp, sd.get("pp")),
                 ("Priorität", prio, sd.get("priority")),
                 ("Typ", (tname.get(typ) or "").lower(), str(sd.get("type") or "").lower())]
        for feld, a, b in pairs:
            if b is not None and a != b:
                out.append(("attacke", str(mid), name, feld, "–" if a is None else str(a), str(b)))
    con.execute("CREATE TABLE pruefung (art TEXT, schluessel TEXT, name TEXT, feld TEXT, pokeapi TEXT, showdown TEXT)")
    con.executemany("INSERT INTO pruefung VALUES (?, ?, ?, ?, ?, ?)", out)
    return len(out)


# Arten der Begegnung in Legenden: Arceus (SlotType8a in PKHeX)
PKHEX_ART = {0: "frei", 1: "Raum-Zeit-Verzerrung", 2: "Baum oder Erzbrocken", 3: "Massenauftreten", 4: "Massives Massenauftreten",
             9: "fest (Geschenk oder einmalig)",
             # Strahlender Diamant/Leuchtende Perle (SlotType8b + 100)
             101: "Gras", 102: "Surfer", 103: "Angel", 104: "Profiangel", 105: "Superangel", 106: "Zertrümmerer", 108: "Honigbaum"}
BDSP_ART = 100
# Reihenfolge der beiden Dateien aus PKHEX_GAMES: encounter_bd.pkl, dann encounter_sp.pkl.
PKHEX_EDITIONEN = {"brilliant-diamond-shining-pearl": ("brilliant-diamond", "shining-pearl")}
PKHEX_EDITIONSFANG = frozenset((101, 102, 103, 104, 105, 106, 108))
FEST = 9
# Erweiterungen teilen die Begegnungen ihres Hauptspiels (PKHeX führt sie in einer Datei)
PKHEX_SHARE = {"scarlet-violet": ("the-teal-mask", "the-indigo-disk"), "legends-za": ("mega-dimension",)}


def pkhex_areas(data):
    """Begegnungen aus einer PKHeX-Datei, nach der Kennung am Anfang: „la“ (Legenden: Arceus), „sv“ (Karmesin/Purpur)
    oder „za“ (Legenden: Z-A). Gibt [(orte, art, [(nr, form, min, max, alpha)])] zurück; orte: das erste ist das Gebiet,
    die übrigen die Stellen darin. Alpha: 0 nie, 1 möglich, 2 immer."""
    if len(data) < 4:
        return []
    kind = data[:2]
    if kind == b"sv":
        return _areas_sv(data)
    if kind == b"za":
        return _areas_za(data)
    if kind == b"bs":
        return _areas_bdsp(data)
    return _areas_la(data)


def _areas_bdsp(data):
    """Strahlender Diamant/Leuchtende Perle (encounter_bd.pkl, encounter_sp.pkl; BinLinker): Ort (u16), Art (Byte),
    1 Byte frei, dann Plätze zu 4 Bytes (u16: Art in den unteren 10 Bits, Form ab Bit 11; Level von, bis)."""
    import struct
    out = []
    for a in _binlinker(data):
        if len(a) < 4:
            continue
        slots = []
        for k in range(4, len(a) - 3, 4):
            v = struct.unpack_from("<H", a, k)[0]
            slots.append((v & 0x3FF, v >> 11, a[k + 2], a[k + 3], 0))
        if slots:
            out.append(([struct.unpack_from("<H", a)[0]], BDSP_ART + a[2], slots))
    return out


def _binlinker(data):
    """Einträge einer BinLinker-Datei (2 Byte Kennung, u16 Anzahl, u32-Offsets)."""
    import struct
    n = struct.unpack_from("<H", data, 2)[0]
    offs = [struct.unpack_from("<I", data, 4 + 4 * i)[0] for i in range(n + 1)]
    return [data[offs[i]:offs[i + 1]] for i in range(n)]


def _areas_sv(data):
    """Karmesin/Purpur (encounter_wild_paldea.pkl): Ort (Byte 0), Herkunft (Byte 2, nur bei Pokémon aus dem Nachbargebiet),
    dann Plätze zu 8 Bytes (u16 Art, Form, Geschlecht, Level von, bis, Tageszeit, Wetter). Gebiete mit Herkunft sind
    Doppel der Nachbargebiete und fallen weg."""
    import struct
    out = []
    for a in _binlinker(data):
        if a[2]:
            continue
        slots = [(struct.unpack_from("<H", a, k)[0], a[k + 2], a[k + 4], a[k + 5], 0) for k in range(4, len(a) - 7, 8)]
        out.append(([a[0]], 0, slots))
    return out


def _areas_za(data):
    """Legenden: Z-A (encounter_za.pkl, encounter_hyperspace_za.pkl; BinLinker16: u16 Anfang und Ende je Eintrag):
    Ort (u16), 2 Bytes frei, dann Plätze zu 8 Bytes (u16 Art, Form, Geschlecht, Level von, bis, Alpha, Schillernd)."""
    import struct
    n = struct.unpack_from("<H", data, 2)[0]
    out = []
    for i in range(n):
        s, e = struct.unpack_from("<HH", data, 4 + 2 * i)
        a = data[s:e]
        slots = [(struct.unpack_from("<H", a, k)[0], a[k + 2], a[k + 4], a[k + 5], 2 if a[k + 6] == 1 else 0)
                 for k in range(4, len(a) - 7, 8)]
        out.append(([struct.unpack_from("<H", a)[0]], 0, slots))
    return out


def _areas_la(data):
    """Legenden: Arceus (encounter_la.pkl): Ortsnummern, Art und Plätze mit Art, Form, Alpha und Level."""
    import struct
    n = struct.unpack_from("<H", data, 2)[0]
    offs = [struct.unpack_from("<I", data, 4 + 4 * i)[0] for i in range(n + 1)]
    out = []
    for i in range(n):
        a = data[offs[i]:offs[i + 1]]
        lc = a[0]
        locs = list(a[1:1 + lc])
        al = lc + 1
        al += al & 1
        kind, count, rest = a[al], a[al + 1], a[al + 2:]
        slots = []
        for k in range(count):
            e = rest[8 * k:8 * k + 8]
            slots.append((struct.unpack_from("<H", e)[0], e[2], e[4], e[5], e[3]))
        out.append((locs, kind, slots))
    return out


_STATIC = re.compile(r"new\(([^)]*)\)\s*\{([^}]*)\}")
_FIELD = re.compile(r"\b(Species|Form|Level|Location)\s*=\s*(\d+)")


def pkhex_static(text):
    """Feste Begegnungen aus einer PKHeX-Quelldatei (Encounters8a.cs, Encounters9.cs …): Geschenke, Legendäre und
    feste Pokémon. Gibt [(nr, form, level, ort)] zurück; Einträge ohne Ort fehlen."""
    out = []
    for m in _STATIC.finditer(text or ""):
        args = [int(x) for x in re.findall(r"\d+", m.group(1))]
        f = {k: int(v) for k, v in _FIELD.findall(m.group(2))}
        if len(args) >= 3:                  # new(Art, Form, Level, …) { Location = … }
            f.setdefault("Species", args[0]), f.setdefault("Form", args[1]), f.setdefault("Level", args[2])
        if "Species" in f and "Location" in f:
            out.append((f["Species"], f.get("Form", 0), f.get("Level", 0), f["Location"]))
    return out


def pkhex_names(text):
    """Ortsnamen aus einer PKHeX-Textdatei: Zeile = Ortsnummer."""
    return (text or "").lstrip("\ufeff").splitlines()


# Lernlisten aus PKHeX für Spiele, die in der PokéAPI noch keine haben. Kürzel → (Spiel, Erweiterung mit allen TMs)
PKHEX_LEARN = {"za": ("legends-za", "mega-dimension")}
# TMs in Legenden: Z-A (PersonalInfo9ZA.MachineMoves): Bit i der TM-Flags = Attacke; ab ZA_TM_BASE erst mit Mega-Dimension
ZA_TM = (29, 337, 473, 249, 46, 347, 92, 86, 812, 280, 339, 157, 58, 424, 423, 113, 182, 612, 408, 583,
         422, 332, 9, 8, 242, 412, 129, 91, 7, 14, 115, 104, 34, 400, 203, 317, 446, 126, 435, 331,
         352, 202, 19, 63, 282, 341, 97, 120, 196, 315, 219, 414, 188, 434, 416, 38, 261, 442, 428, 248,
         421, 53, 94, 76, 444, 521, 85, 257, 89, 250, 304, 83, 57, 247, 406, 710, 398, 523, 542, 334,
         404, 369, 417, 430, 164, 528, 231, 191, 390, 399, 174, 605, 200, 18, 269, 56, 377, 127, 118, 441,
         527, 411, 526, 394, 59, 87, 370,
         4, 263, 886, 47, 491, 490, 488, 885, 6, 318, 325, 466, 246, 259, 206, 305, 706, 102, 443, 138,
         402, 509, 451, 409, 458, 299, 814, 530, 815, 480, 524, 207, 330, 252, 660, 799, 813, 13, 130, 161,
         503, 333, 410, 80, 669, 143, 90, 329, 800, 796, 307, 308, 338)
ZA_TM_BASE = 107
PERSONAL_SIZE, PERSONAL_TM = 0x50, 0x2C


def pkhex_learnsets(lvl, personal):
    """Lernlisten aus PKHeX (lvlmove_za.pkl: BinLinker16, je Eintrag n Attacken als u16, dann n Level als Byte;
    personal_za: 0x50 Bytes je Eintrag, Formen ab FormStatsIndex, TM-Flags ab 0x2C).
    Gibt {(Art, Form im Spiel): ([(Attacke, Level)], [TM-Index])} für die Einträge im Spiel zurück."""
    import struct
    if len(lvl) < 4 or len(personal) < PERSONAL_SIZE:
        return {}
    n = struct.unpack_from("<H", lvl, 2)[0]
    offs = [struct.unpack_from("<H", lvl, 4 + 2 * i)[0] for i in range(n + 1)]
    count = len(personal) // PERSONAL_SIZE

    def entry(i):
        p = personal[i * PERSONAL_SIZE:(i + 1) * PERSONAL_SIZE]
        if i >= n or not p[0x1C]:                       # nicht im Spiel
            return None
        e = lvl[offs[i]:offs[i + 1]]
        k = len(e) // 3
        up = [(struct.unpack_from("<H", e, 2 * j)[0], e[2 * k + j]) for j in range(k)]
        tms = [b for b in range(len(ZA_TM)) if p[PERSONAL_TM + (b >> 3)] & (1 << (b & 7))]
        return up, tms

    # Arten bis vor den ersten Formeintrag (FormStatsIndex), danach folgen nur Formen
    fsis = [struct.unpack_from("<H", personal, i * PERSONAL_SIZE + 0x18)[0] for i in range(count)]
    last = min([f for f in fsis if f] or [count])
    out = {}
    for art in range(1, min(last, n)):
        p = personal[art * PERSONAL_SIZE:(art + 1) * PERSONAL_SIZE]
        fsi, fc = fsis[art], p[0x1A]
        for form in range(fc or 1):
            i = art if form == 0 or not fsi else fsi + form - 1
            if i < count and (x := entry(i)):
                out[(art, form)] = x
    return out


def _derive_lernen(con, pkhex):
    """Lernlisten vereinheitlichen und aus PKHeX ergänzen, wo noch keine PokéAPI-Liste vorliegt.
    Level-up und TMs; die TMs der Erweiterung nur in der Erweiterung. Gibt die Zahl der ergänzten Zeilen zurück."""
    spalten = {r[1] for r in con.execute("PRAGMA table_info(pokemon_moves)")}
    if "mastery" not in spalten:
        # Die PokéAPI verwendet enhancement_level für Arceus und Z-A. Ältere CSVs führen teils keine Angabe.
        if "enhancement_level" in spalten:
            con.execute("ALTER TABLE pokemon_moves RENAME COLUMN enhancement_level TO mastery")
        else:
            con.execute("ALTER TABLE pokemon_moves ADD COLUMN mastery INTEGER")
    n = 0
    by_form, by_art = _form_maps(con)
    vgs = {k: i for i, k in con.execute("SELECT id, identifier FROM version_groups")} if _has(con, "version_groups") else {}
    for key, (spiel, dlc) in PKHEX_LEARN.items():
        src = (pkhex or {}).get(f"_lernen_{key}") or {}
        data = pkhex_learnsets(src.get("lvl") or b"", src.get("personal") or b"")
        targets = [(vgs.get(spiel), False), (vgs.get(dlc), True)]
        for vg, full in targets:
            if not data or vg is None or con.execute("SELECT 1 FROM pokemon_moves WHERE version_group_id = ? LIMIT 1", (vg,)).fetchone():
                continue                    # die PokéAPI hat schon eine Lernliste: die gilt
            rows, seen = [], set()
            for (art, form), (up, tms) in data.items():
                pid = by_form.get((art, form)) or (by_art.get(art) if form == 0 else None)
                if not pid or pid in seen:      # Formen nur zum Ansehen (Vivillon …) teilen sich ein Pokémon
                    continue
                seen.add(pid)
                rows += [(pid, vg, m, 1, lv, k + 1, None) for k, (m, lv) in enumerate(up) if m]
                rows += [(pid, vg, ZA_TM[b], 4, 0, None, None) for b in tms if full or b < ZA_TM_BASE]
            con.executemany("INSERT INTO pokemon_moves (pokemon_id, version_group_id, move_id, pokemon_move_method_id, level, "
                            "\"order\", mastery) VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
            n += len(rows)
    return n


def _form_maps(con):
    """({(Art, Formnummer im Spiel): Form}, {Art: Standardform}) aus pokemon_forms (form_order) und pokemon."""
    by_form, by_art = {}, {}
    if _has(con, "pokemon_forms"):
        for art, order, pid in con.execute("SELECT p.species_id, f.form_order, f.pokemon_id FROM pokemon_forms f "
                                           "JOIN pokemon p ON p.id = f.pokemon_id ORDER BY f.form_order"):
            by_form.setdefault((int(art), int(order or 1) - 1), int(pid))
    for art, pid in con.execute("SELECT species_id, id FROM pokemon WHERE is_default = 1"):
        by_art[int(art)] = int(pid)
    return by_form, by_art


# Spawnpunkte in Legenden: Arceus (PLA-Live-Map und JS-Finder, GPL-3.0): Tageszeiten und Wetter der Tabellen
ZEITEN = ("Dawn", "Day", "Dusk", "Night")
WETTER = ("None", "Sunny", "Cloudy", "Rain", "Snow", "Drought", "Fog", "Rainstorm", "Snowstorm")


def spawn_cells(conds):
    """Tabelle eines Spawnpunkts {"Day/Rain": {Name: Gewicht}} → {(Zeit, Wetter): {Name: Anteil in %}}; „Any Time“
    und „All Weather“ gelten für alle Tageszeiten und jedes Wetter."""
    cells = {}
    for key, weights in (conds or {}).items():
        t, _, w = key.partition("/")
        for zt in (ZEITEN if t == "Any Time" else (t,)):
            for wt in (WETTER if w in ("All Weather", "") else (w,)):
                cells[(zt, wt)] = weights
    out = {}
    for cell, weights in cells.items():
        total = sum(v for k, v in weights.items() if v > 0 and k.strip() != "None")
        if total:
            out[cell] = {k: round(100 * v / total, 1) for k, v in weights.items() if v > 0 and k.strip() != "None"}
    return out


def _spawn_name(name, by_name):
    """„AlphaGrowlithe-1“ → (Art, Formnummer, Alpha) über die Kennung der PokéAPI; None, wenn unbekannt."""
    alpha = name.startswith("Alpha")
    base = name[5:] if alpha else name
    base, _, form = base.partition("-") if re.search(r"-\d+$", base) else (base, "", "")
    key = re.sub(r"[^a-z0-9]+", "-", base.strip().lower().replace("♀", "-f").replace("♂", "-m")).strip("-")
    art = by_name.get(key)
    return (art, int(form or 0), alpha) if art else None


def _derive_spawn(con, spawns):
    """spawns: {Spielkennung: {Karte: {"gebiet": Name, "punkte": Text, "plaetze": Text}}}. Tabellen spawnpunkt
    (Koordinaten) und spawn (wer an welchem Punkt bei welcher Tageszeit und welchem Wetter, Anteil in %)."""
    con.execute("CREATE TABLE spawnpunkt (spiel TEXT, karte TEXT, gebiet TEXT, nr INTEGER, name TEXT, x REAL, z REAL, alpha INTEGER)")
    con.execute("CREATE TABLE spawn (spiel TEXT, karte TEXT, gebiet TEXT, name TEXT, form INTEGER, alpha INTEGER, anteile TEXT)")
    by_form, by_art = _form_maps(con)
    by_name = dict(con.execute("SELECT identifier, id FROM pokemon_species")) if _has(con, "pokemon_species") else {}
    n = 0
    for spiel, maps in (spawns or {}).items():
        for karte, src in maps.items():
            punkte = json.loads(src.get("punkte") or "{}")
            con.executemany("INSERT INTO spawnpunkt VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            [(spiel, karte, src["gebiet"], int(k), p.get("name", ""), p["coords"][0], p["coords"][2],
                              int("alpha" in str(p.get("icon", "")))) for k, p in punkte.items() if len(p.get("coords", [])) == 3])
            for name, conds in json.loads(src.get("plaetze") or "{}").items():
                per = {}
                for (zt, wt), shares in spawn_cells(conds).items():
                    for mon, pct in shares.items():
                        per.setdefault(mon, {})[f"{zt}/{wt}"] = pct
                for mon, cells in per.items():
                    hit = _spawn_name(mon, by_name)
                    if not hit:
                        continue
                    art, form, alpha = hit
                    pid = by_form.get((art, form)) or by_art.get(art)
                    if pid:
                        con.execute("INSERT INTO spawn VALUES (?, ?, ?, ?, ?, ?, ?)",
                                    (spiel, karte, src["gebiet"], name, pid, int(alpha), json.dumps(cells, separators=(",", ":"))))
                        n += 1
    con.execute("CREATE INDEX spawn_form ON spawn(form, spiel)")
    return n


# Tera-Raids in Karmesin/Purpur (PKHeX, EncounterTera9/Dist9/Might9): Datei → (Gebiet, Satzlänge)
PKHEX_RAIDS = {"gem_paldea": ("Paldea", 0x18), "gem_kitakami": ("Kitakami", 0x18), "gem_blueberry": ("Blaubeer-Akademie", 0x18),
               "dist_paldea": ("Event", 0x3E), "might_paldea": ("7-Sterne-Event", 0x3E)}


def pkhex_raids(data, size):
    """Tera-Raids aus einer PKHeX-Datei: [(Art, Formnummer, Level, Sterne, Tera-Typ oder None, [Attacken], Gewicht,
    perfekte IVs)]. Tera: 0 Standard, 1 zufällig, ab 2 Normal, Kampf … (Reihenfolge der Typen wie in der PokéAPI, also Typ = Wert - 1)."""
    out = []
    for i in range(0, len(data or b"") - size + 1, size):
        r = data[i:i + size]
        nr = int.from_bytes(r[0:2], "little")
        if not nr:
            continue
        moves = [int.from_bytes(r[j:j + 2], "little") for j in (8, 10, 12, 14)]
        gem = r[0x10]
        out.append((nr, r[2], r[7], r[0x12], gem - 1 if gem >= 2 else None, [m for m in moves if m], r[0x13], r[5]))
    return out


def _derive_raid(con, pkhex):
    """Tabelle raid aus pkhex["_raids"] ({Datei: Bytes}): gleiche Begegnungen (Art, Form, Sterne, Level, Tera, Attacken) einmal."""
    con.execute("CREATE TABLE raid (spiel TEXT, gebiet TEXT, sterne INTEGER, form INTEGER, level INTEGER, tera INTEGER, "
                "attacken TEXT, gewicht INTEGER, ivs INTEGER)")
    by_form, by_art = _form_maps(con)
    rows, seen = [], set()
    for key, data in ((pkhex or {}).get("_raids") or {}).items():
        if key not in PKHEX_RAIDS:
            continue
        gebiet, size = PKHEX_RAIDS[key]
        for nr, form, level, stars, tera, moves, weight, ivs in pkhex_raids(data, size):
            pid = by_form.get((nr, form)) or by_art.get(nr)
            k = (gebiet, stars, pid, level, tera, tuple(moves))
            if pid and k not in seen:
                seen.add(k)
                rows.append(("scarlet-violet", gebiet, stars, pid, level, tera, json.dumps(moves), weight, ivs))
    con.executemany("INSERT INTO raid VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.execute("CREATE INDEX raid_form ON raid(form)")
    return len(rows)


# Crypto-Pokémon (Shadow) in Colosseum und XD: Quelltext von PKHeX, je Spiel
PKHEX_SHADOW = {"colosseum": "Gen3/Encounters3Colo.cs", "xd": "Gen3/Encounters3XD.cs"}
_SHADOW = re.compile(r"new\(\s*(\d+)\s*,\s*(\d+)\s*,[^)]*\)\s*\{([^}]*)\}\s*,?\s*//\s*([^\n]*)")


def pkhex_shadow(text):
    """Crypto-Pokémon aus Encounters3Colo.cs/Encounters3XD.cs (Liste Shadow): [(Nummer, Art, Level, [Attacken],
    Läuterungswert (Heart Gauge), Trainer, Ort)]. Trainer und Ort stehen (englisch) im Kommentar „Art: Trainer @ Ort“."""
    m = re.search(r"Shadow\s*=\s*\[(.*?)\n\s*\];", text or "", re.S)
    out = []
    for nr, gauge, body, note in _SHADOW.findall(m.group(1) if m else ""):
        sp, lv = re.search(r"Species\s*=\s*(\d+)", body), re.search(r"Level\s*=\s*(\d+)", body)
        if not sp or not lv:
            continue
        mv = re.search(r"Moves\s*=\s*new\(([\d,\s]+)\)", body)
        moves = [int(x) for x in mv.group(1).split(",") if x.strip() and int(x)] if mv else []
        note = note.split("--")[0].strip()
        who, _, where = note.partition("@")
        out.append((int(nr), int(sp.group(1)), int(lv.group(1)), moves, int(gauge), who.split(":", 1)[-1].strip(), where.strip()))
    return out


LA_PERSONAL_SIZE = 0xB0         # PKHeX PersonalInfo8LA: Fangrate bei 0x08, „im Spiel“ in Bit 6 von 0x21


def pkhex_catch_la(personal):
    """Fangraten in Legenden: Arceus aus personal_la: {Art: Fangrate}, nur Arten im Spiel (Grundform)."""
    out = {}
    for art in range(1, len(personal) // LA_PERSONAL_SIZE):
        e = personal[art * LA_PERSONAL_SIZE:(art + 1) * LA_PERSONAL_SIZE]
        if len(e) == LA_PERSONAL_SIZE and (e[0x21] >> 6) & 1 and e[0x08]:
            out[art] = e[0x08]
        if art >= 1025:
            break
    return out


def _derive_fangrate(con, pkhex):
    """0.50: Tabelle fangrate (spiel, art, rate): eigene Fangraten der Spiele, die von der PokéAPI abweichen (bisher
    Legenden: Arceus, aus PKHeX). Gibt die Zahl der Zeilen zurück."""
    con.execute("CREATE TABLE fangrate (spiel TEXT, art INTEGER, rate INTEGER)")
    rates = pkhex_catch_la(((pkhex or {}).get("_fang_la") or {}).get("personal") or b"")
    con.executemany("INSERT INTO fangrate VALUES ('legends-arceus', ?, ?)", sorted(rates.items()))
    return len(rates)


def _derive_shiny(con, wiki):
    """0.51: Tabelle shinysperre (spiel, form, stufe) aus Bulbapedia (app/shiny.py): „tausch“ (nur per Tausch) oder „nie“."""
    con.execute("CREATE TABLE shinysperre (spiel TEXT, form INTEGER, stufe TEXT)")
    text = (wiki or {}).get("shiny") or ""
    if not text or not _has(con, "spiel"):
        return 0
    forms = {k: (i, sp, d) for i, k, sp, d in con.execute(
        "SELECT p.id, p.identifier, s.identifier, p.is_default FROM pokemon p JOIN pokemon_species s ON s.id = p.species_id")}
    games = {k: g for k, g in con.execute("SELECT kennung, gen FROM spiel")}
    rows = sorted((g, i, st) for (g, i), st in shiny.locks(shiny.parse(text), forms, games).items())
    con.executemany("INSERT INTO shinysperre VALUES (?, ?, ?)", rows)
    con.execute("CREATE INDEX shinysperre_spiel ON shinysperre(spiel)")
    return len(rows)


def _derive_crypto(con, pkhex, de=None):
    """Tabelle crypto aus pkhex["_crypto"] ({Spiel: Quelltext}): eine Zeile je Crypto-Pokémon, Orte zusammengefasst.
    0.99.62: Trainer und Orte deutsch aus den Crypto-Listen des PokéWiki (de: {Spiel: [{art, level, orte, trainer}]}),
    zugeordnet über Art und Level; jede Zeile der Liste einmal, ohne Treffer bleibt PKHeX (englisch)."""
    con.execute("CREATE TABLE crypto (spiel TEXT, nr INTEGER, form INTEGER, level INTEGER, attacken TEXT, messer INTEGER, "
                "trainer TEXT, orte TEXT)")
    _, by_art = _form_maps(con)
    n = 0
    for spiel, text in ((pkhex or {}).get("_crypto") or {}).items():
        rows, arten = {}, {}
        for nr, art, level, moves, gauge, who, where in pkhex_shadow(text):
            pid = by_art.get(art)
            if not pid:
                continue
            arten[(nr, pid)] = art
            r = rows.setdefault((nr, pid), [spiel, nr, pid, level, json.dumps(moves), gauge, who, []])
            if where and where not in r[7]:
                r[7].append(where)
        liste = [x for x in ((de or {}).get(spiel) or []) if isinstance(x, dict)]
        for k, r in rows.items():
            treffer = next((x for x in liste if x.get("art") == arten[k] and x.get("level") == r[3]), None)
            if treffer:
                liste.remove(treffer)
                r[6] = str(treffer.get("trainer") or r[6])[:120]
                r[7] = [str(o)[:120] for o in treffer.get("orte") or []] or r[7]
        con.executemany("INSERT INTO crypto VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        [(*r[:7], json.dumps(r[7], ensure_ascii=False)) for r in rows.values()])
        n += len(rows)
    con.execute("CREATE INDEX crypto_form ON crypto(form)")
    return n


def _derive_fundort(con, pkhex):
    """pkhex: {Spielkennung: {"begegnungen": Bytes, "orte": Text, "fest": Quelltext der festen Begegnungen}}. Art und Formnummer im Spiel werden über
    pokemon_forms (form_order) zur Form der PokéAPI; ohne Treffer zählt die Standardform der Art."""
    con.execute("CREATE TABLE fundort (spiel TEXT, form INTEGER, gebiet TEXT, gebiet_nr INTEGER, stellen TEXT, art INTEGER, "
                "min INTEGER, max INTEGER, alpha INTEGER, quelle TEXT)")
    con.execute("CREATE TABLE fundort_edition (edition TEXT, art INTEGER, PRIMARY KEY (edition, art))")
    by_form, by_art = _form_maps(con)
    editionsfunde = set()
    n = 0
    for spiel, src in (pkhex or {}).items():
        if spiel.startswith("_"):           # _items: Itemlisten, keine Begegnungen
            continue
        names, names3 = pkhex_names(src.get("orte")), pkhex_names(src.get("orte3"))

        def name(i):
            lst, k = (names3, i - 30000) if i >= 30000 else (names, i)
            return lst[k] if 0 <= k < len(lst) and lst[k].strip() else f"Ort {i}"
        rows, seen = [], set()
        # zwei Dateien bei Editionen mit eigenen Begegnungen (Strahlender Diamant, Leuchtende Perle); Doppeltes einmal
        paar = PKHEX_EDITIONEN.get(spiel)
        for i, data in enumerate((src.get("begegnungen") or b"", src.get("begegnungen2") or b"")):
            edition = paar[i] if paar and data.startswith(b"bs") else None
            for locs, kind, slots in pkhex_areas(data):
                if not locs:
                    continue
                gebiet = name(locs[0])
                stellen = json.dumps([name(x) for x in locs[1:] if name(x) != gebiet], ensure_ascii=False)
                for nr, form, lo, hi, alpha in slots:
                    pid = by_form.get((nr, form)) or by_art.get(nr)
                    row = (spiel, pid, gebiet, locs[0], stellen, kind, lo, hi, alpha, "PKHeX")
                    if pid and row not in seen:
                        seen.add(row)
                        rows.append(row)
                    if edition and pid and kind in PKHEX_EDITIONSFANG and 1 <= lo <= hi:
                        editionsfunde.add((edition, nr))
        for nr, form, level, loc in pkhex_static(src.get("fest")):
            pid = by_form.get((nr, form)) or by_art.get(nr)
            if pid:
                rows.append((spiel, pid, name(loc), loc, "[]", FEST, level, level, 0, "PKHeX"))
        for sp in (spiel, *PKHEX_SHARE.get(spiel, ())):
            con.executemany("INSERT INTO fundort VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [(sp, *r[1:]) for r in rows])
            n += len(rows)
    con.execute("CREATE INDEX fundort_form ON fundort(form, spiel)")
    con.executemany("INSERT INTO fundort_edition VALUES (?, ?)", sorted(editionsfunde))
    return n


TASCHEN = {1: "Items", 2: "Medizin", 3: "Bälle", 4: "Maschinen", 5: "Beeren", 6: "Briefe", 7: "Kampf-Items", 8: "Basis-Items"}
UNUSED_CATEGORY = 23
# Gleichnamige Items unterscheiden: Kennung → Zusatz zum Namen
ITEM_SUFFIX = ((re.compile(r"^la[a-z]+-ball$"), "Hisui"), (re.compile(r"--letsgo$"), "Let’s Go"), (re.compile(r"--galar$"), "Galar"),
               (re.compile(r"--pikachu$"), "Pikachu"), (re.compile(r"--eevee$"), "Evoli"))


# Art eines Items: Kategorie der PokéAPI auf Deutsch
ITEM_ART = {1: "Kampf-Verstärker", 2: "FP senken", 3: "Medizin", 4: "Sonstige Beere", 5: "Beere für die Not", 6: "Heilbeere mit Geschmack",
            7: "Beere gegen Typ", 8: "Backzutat", 9: "Sammelstück", 10: "Entwicklung", 11: "Erkundung", 12: "Getragenes Item",
            13: "Wahl-Item", 14: "FP-Training", 15: "Getragenes Item mit Nachteil", 16: "Training", 17: "Tafel", 18: "Nur für eine Art",
            19: "Typ-Verstärker", 20: "Ereignis", 21: "Spielablauf", 22: "Handlung", 24: "Wertsache", 25: "Brief", 26: "Nährstoff",
            27: "Heilung", 28: "AP-Heilung", 29: "Beleber", 30: "Statusheilung", 32: "Mulch", 33: "Spezialball", 34: "Standardball",
            35: "Pokédex", 36: "Schal", 37: "Maschine", 38: "Flöte", 39: "Aprikoko-Ball", 40: "Aprikoko", 41: "Datenkarte",
            42: "Juwel", 43: "Wundereinsatz", 44: "Mega-Stein", 45: "Erinnerung", 46: "Z-Kristall", 47: "Bonbon für eine Art",
            48: "Fangbonus", 49: "Dyna-Kristall", 50: "Minze", 51: "Curry-Zutat", 52: "Tera-Stück", 53: "Sandwich-Zutat",
            54: "TM-Material", 55: "Picknick"}
ODD_TEXT = "[VAR"           # Platzhalter aus den Spieltexten: unfertiger Eintrag
_CURE = (("poison", "Gift"), ("burn", "Verbrennung"), ("freez", "Einfrieren"), ("sleep", "Schlaf"), ("paralysis", "Paralyse"),
         ("confusion", "Verwirrung"), ("infatuation", "Anziehung"))


def item_effect(eff):
    """Kurz-Wirkung eines Items aus dem englischen Kurztext der PokéAPI: (Text, Zahl zum Sortieren). Nur, was sich sicher
    lesen lässt (Heilung, AP, Beleben, Statusheilung, Fangfaktor); sonst ("", None)."""
    e = " ".join(str(eff or "").split())
    parts, val = [], None
    if m := re.search(r"Restores (\d+) HP", e):
        val = int(m.group(1))
        parts.append(f"KP +{val}")
    elif m := re.search(r"Restores (\d+)% (?:of )?(?:max )?HP|Restores 1/(\d+) (?:of )?(?:max )?HP", e):
        pct = int(m.group(1)) if m.group(1) else round(100 / int(m.group(2)))
        parts.append(f"KP +{pct} %")
    elif re.search(r"Restores HP to full|Fully restores HP", e):
        val = 999
        parts.append("KP voll")
    if m := re.search(r"Restores (\d+) PP for (one|each) move", e):
        val = int(m.group(1))
        parts.append(f"AP +{val} ({'eine Attacke' if m.group(2) == 'one' else 'alle Attacken'})")
    elif m := re.search(r"Restores PP to full for (one|each) move", e):
        val = 99
        parts.append(f"AP voll ({'eine Attacke' if m.group(1) == 'one' else 'alle Attacken'})")
    if m := re.search(r"Revives with (half|full) HP", e):
        val = 50 if m.group(1) == "half" else 100
        parts.append("belebt mit halben KP" if m.group(1) == "half" else "belebt mit vollen KP")
    if re.search(r"[Cc]ures any (major )?status ailment", e):
        parts.append("heilt alle Statusprobleme" + (" und Verwirrung" if "confusion" in e else ""))
    elif m := re.search(r"[Cc]ures ([a-z ,]+?)(?:\.|,? but|$)", e):
        names = [de for en, de in _CURE if en in m.group(1)]
        if names:
            parts.append("heilt " + ", ".join(names))
    if m := re.search(r"Success rate is (\d+(?:\.\d+)?)×", e):
        val = float(m.group(1))
        parts.append("Fangfaktor ×" + m.group(1).replace(".", ","))
    elif e.startswith("Catches a wild Pokémon every time"):
        val = 255.0
        parts.append("fängt immer")
    elif e.rstrip(".") == "Tries to catch a wild Pokémon":
        val = 1.0
        parts.append("Fangfaktor ×1")
    if parts and "lowers happiness" in e:
        parts.append("senkt die Freundschaft")
    return ", ".join(parts), val


def item_name(ident, name):
    for rx, suffix in ITEM_SUFFIX:
        if rx.search(ident or ""):
            return f"{name} ({suffix})"
    return name


# Itemlisten von PKHeX (PKHeX.Core/Items/ItemStorage<Datei>.cs) für Spiele, zu denen die PokéAPI keine Liste hat
ITEM_LISTS = {"8LA": ("legends-arceus",), "8BDSP": ("brilliant-diamond-shining-pearl",),
              "8SWSH": ("the-isle-of-armor", "the-crown-tundra"),
              "9SV": ("scarlet-violet", "the-teal-mask", "the-indigo-disk"), "9ZA": ("legends-za", "mega-dimension")}
SPAN_POCKET = {"Medicine": "Medizin", "Balls": "Bälle", "Battle": "Kampf-Items", "Berry": "Beeren", "Machine": "Maschinen",
               "MachineRecord": "Maschinen", "TM": "Maschinen", "Key": "Basis-Items", "Event": "Basis-Items"}
PKHEX_ITEM = 100000         # eigene Nummern für Items, die die PokéAPI nicht kennt: 100000 + Nummer im Spiel
_SPAN = re.compile(r"public static ReadOnlySpan<ushort> (\w+) =>[^\[\n]*(?://[^\n]*)?\s*\[([^\]]*)\]")


def pkhex_spans(text):
    """{Name: [Itemnummern]} aus einer ItemStorage-Datei; nur ausgeschriebene Listen, ohne Unveröffentlichtes."""
    out = {}
    for m in _SPAN.finditer(text or ""):
        name = m.group(1)
        if name.startswith(("Unreleased", "Disallow")):
            continue
        out[name] = [int(x) for x in re.findall(r"\b\d+\b", re.sub(r"//[^\n]*", "", m.group(2)))]
    return out


def item_texts(text):
    """Zeilen einer Textdatei von PKHeX (eine Zeile je Itemnummer)."""
    return [x.strip() for x in (text or "").lstrip("\ufeff").split("\n")]


def en_key(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower().replace("é", "e"))


def item_en_de(pkx):
    """{englischer Name (vereinfacht): deutscher Name} aus den Spieltexten (PKHeX)."""
    de, en = item_texts((pkx or {}).get("de")), item_texts((pkx or {}).get("en"))
    out = {}
    for e, d in zip(en, de):
        if e and d and en_key(e) not in out:
            out[en_key(e)] = d
    return out


def _base(name):
    return re.sub(r"\s*\([^)]*\)$", "", name or "")


def _pkhex_items(con, pkx, rows):
    """Itemlisten aus PKHeX zu den Zeilen der PokéAPI legen: bekannte Items bekommen das Spiel dazu, unbekannte
    eine eigene Zeile mit deutschem Namen. Zuordnung über den Spielindex der PokéAPI (gleiche Generation), sonst über den
    englischen Namen. Gleichnamige Einträge desselben Spiels (etwa Rezept-Fassungen) bleiben weg."""
    de, en = item_texts(pkx.get("de")), item_texts(pkx.get("en"))
    if not de:
        return 0
    vg_of = {k: (i, g) for i, k, g in con.execute("SELECT id, kennung, gen FROM spiel")}
    by_index = {}
    if _has(con, "item_game_indices"):
        for iid, g, idx in con.execute("SELECT item_id, generation_id, game_index FROM item_game_indices"):
            by_index.setdefault(g, {})[idx] = iid
    en_names = {}
    if _has(con, "item_names"):
        en_names = {en_key(n): i for i, n in con.execute("SELECT item_id, name FROM item_names WHERE local_language_id = ?", (EN,))}
    by_id = {r[0]: r for r in rows}
    extra = {}                  # id → [Spiele], [Generationen]
    new = {}
    for key, games in ITEM_LISTS.items():
        spans = pkhex_spans(pkx.get(key))
        gs = [vg_of[k] for k in games if k in vg_of]
        if not spans or not gs:
            continue
        gen = int(key[0])
        vgs = [i for i, _ in gs]
        listed = set()
        for span, ids in spans.items():
            for idx in ids:
                name = de[idx] if idx < len(de) else ""
                if not name or name.startswith("???") or idx == 0:
                    continue
                iid = by_index.get(gen, {}).get(idx)
                if iid is None and idx < len(en):
                    iid = en_names.get(en_key(en[idx]))
                if iid in by_id:
                    e = extra.setdefault(iid, [set(), set()])
                    e[0].update(vgs)
                    e[1].add(gen)
                    listed.add(_base(by_id[iid][2]))
                    continue
                if _base(name) in listed:
                    continue
                listed.add(_base(name))
                e = new.setdefault(idx, {"name": name, "tasche": SPAN_POCKET.get(span, "Items"), "vgs": set(), "gens": set()})
                e["vgs"].update(vgs)
                e["gens"].add(gen)
    for iid, (vgs, gens) in extra.items():
        r = by_id[iid]
        con.execute("UPDATE item SET spiele = ?, gens = ? WHERE id = ?",
                    (json.dumps(sorted(set(json.loads(r[8])) | vgs)), json.dumps(sorted(set(json.loads(r[7])) | gens)), iid))
    con.executemany("INSERT INTO item VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [(PKHEX_ITEM + idx, f"pkhex-{idx}", e["name"], e["tasche"], "", "de", 0, json.dumps(sorted(e["gens"])),
                      json.dumps(sorted(e["vgs"])), "", "", None, 0, en[idx] if idx < len(en) else "") for idx, e in sorted(new.items())])
    return len(new)


def _derive_item(con, pkx=None):
    """Items: deutscher Name, Tasche, Beschreibung (deutsch aus dem neuesten Spiel mit deutschem Text, sonst englisch),
    die Spiele mit Beschreibung (genau: dort gibt es das Item) und die Generationen laut Spielindex der PokéAPI (grob).
    pkx: Itemlisten und -namen von PKHeX ({"de", "en", Dateikürzel aus ITEM_LISTS: Text}) für Spiele ohne eigene Liste.
    Ohne items.csv bleibt die Tabelle leer."""
    con.execute("CREATE TABLE item (id INTEGER PRIMARY KEY, kennung TEXT, name TEXT, tasche TEXT, text TEXT, sprache TEXT, "
                "preis INTEGER, gens TEXT, spiele TEXT, art TEXT, wirkung TEXT, wert REAL, unfertig INTEGER, en TEXT)")
    if not _has(con, "items"):
        return 0
    names = _names(con, "item_names", "item_id")
    en_names = dict(con.execute("SELECT item_id, name FROM item_names WHERE local_language_id = ?", (EN,))) if _has(con, "item_names") else {}
    pockets = {}
    if _has(con, "item_categories"):
        pockets = {c: TASCHEN.get(p, "") for c, p in con.execute("SELECT id, pocket_id FROM item_categories")}
    order = {r[0]: r[1] for r in con.execute("SELECT id, reihenfolge FROM spiel")}
    texts, games = {}, {}
    if _has(con, "item_flavor_text"):
        for iid, vg, lang, txt in con.execute("SELECT item_id, version_group_id, language_id, flavor_text FROM item_flavor_text "
                                              "WHERE language_id IN (6, 9)"):
            games.setdefault(iid, set()).add(vg)
            key = (lang == 6, order.get(vg, vg or 0))
            if txt and (iid not in texts or key > texts[iid][0]):
                texts[iid] = (key, " ".join(txt.split()), "de" if lang == 6 else "en")
    effects = {}
    if _has(con, "item_prose"):
        for iid, eff in con.execute("SELECT item_id, short_effect FROM item_prose WHERE local_language_id = 9"):
            effects[iid] = item_effect(eff)
            if eff and iid not in texts:
                texts[iid] = (None, " ".join(eff.split()), "en")
    gens = {}
    if _has(con, "item_game_indices"):
        for iid, g in con.execute("SELECT item_id, generation_id FROM item_game_indices"):
            gens.setdefault(iid, set()).add(g)
    rows = []
    for iid, ident, cat, cost in con.execute("SELECT id, identifier, category_id, cost FROM items"):
        if cat == UNUSED_CATEGORY or not names.get(iid):
            continue
        t = texts.get(iid)
        eff = effects.get(iid, ("", None))
        rows.append((iid, ident, item_name(ident, names[iid]), pockets.get(cat, ""), t[1] if t else "", t[2] if t else "", cost or 0,
                     json.dumps(sorted(gens.get(iid, ()))), json.dumps(sorted(games.get(iid, ()))), ITEM_ART.get(cat, ""),
                     eff[0], eff[1], int(ODD_TEXT in (t[1] if t else "")), en_names.get(iid, "")))
    con.executemany("INSERT INTO item VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    return len(rows) + (_pkhex_items(con, pkx, rows) if pkx else 0)


def _derive_karte(con, alt, en_de):
    """Kartensymbole und Sammelobjekte (Altissimo): Tabelle kartenobjekt mit Spielkoordinaten wie spawnpunkt und den
    Items samt Anteil auf Deutsch (unbekannte Namen bleiben englisch)."""
    con.execute("CREATE TABLE kartenobjekt (spiel TEXT, karte TEXT, gebiet TEXT, art TEXT, nr INTEGER, x REAL, z REAL, "
                "menge TEXT, items TEXT)")
    n = 0
    for spiel, src in (alt or {}).items():
        for kind, parse in (("symbole", altissimo.landmarks), ("sammeln", altissimo.collectibles)):
            for karte, text in (src.get(kind) or {}).items():
                fit = altissimo.VILLAGE_FIT if karte == altissimo.VILLAGE else altissimo.FIT.get(karte)
                if not fit:
                    continue
                try:
                    objs = parse(text, fit)
                except ValueError as ex:
                    fehler.melden(ex, "Kartenobjekte lesen", "abgleich")
                    continue
                gebiet = altissimo.GEBIETE.get(karte, karte)
                con.executemany("INSERT INTO kartenobjekt VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                [(spiel, karte, gebiet, o["art"], o.get("nr"), o["x"], o["z"], o["menge"],
                                  json.dumps([[en_de.get(en_key(i), i), p] for i, p in o["items"]], ensure_ascii=False)) for o in objs])
                n += len(objs)
    return n


# Arten der Kartensymbole: Altissimo und dazu die Ebenen aus der Karte des PokéWiki (Schlüssel → Name, Mehrzahl)
KARTE_ARTEN = {**altissimo.ARTEN, **companion.NAMEN, "kristall": ("Kristallbrocken", "Kristallbrocken"),
               "verzerrung": ("Raum-Zeit-Verzerrung", "Raum-Zeit-Verzerrungen"), "massen": ("Massenauftreten", "Massenauftreten"),
               "baumpkmn": ("Pokémon im Baum", "Pokémon in Bäumen"), "alpha": ("festes Alpha-Pokémon", "feste Alphas"),
               "boden": ("Fundstelle", "Items am Boden")}
NEAR = 2.0                  # so nah (Spieleinheiten) gilt ein Item als dasselbe Symbol wie bei Altissimo
DIG_ITEMS, DIG_NEAR = 5, 16.0   # Stelle mit so vielen Items = Grabstelle; so weit darf die Grabstelle bei Altissimo weg sein


def _wiki_forms(con, spiel):
    """Name im PokéWiki („Fukano“, „Hisui-Baldorfish“, „Burmy (Pflanzenumhang)“, „Icognito E“) → Form. Ohne Zusatz gilt
    die Form, die laut PKHeX im Spiel vorkommt (in Legenden: Arceus oft die Hisui-Form), sonst die Standardform."""
    species = {n: k for k, n in _names(con, "pokemon_species_names", "pokemon_species_id").items()}
    by_art, hisui = {}, {}
    for pid, ident, art, default in con.execute('SELECT id, identifier, species_id, is_default FROM pokemon'):
        if default:
            by_art[art] = pid
        if str(ident).endswith("-hisui"):
            hisui[art] = pid
    in_game = {}
    if _has(con, "fundort"):
        for art, pid in con.execute("SELECT DISTINCT p.species_id, f.form FROM fundort f JOIN pokemon p ON p.id = f.form "
                                    "WHERE f.spiel = ?", (spiel,)):
            in_game.setdefault(art, set()).add(pid)

    def form(name):
        base = re.sub(r"\s*\(.*\)\s*$", "", str(name)).strip()
        base = re.sub(r"^(Icognito) \S$", r"\1", base)
        h = base.startswith("Hisui-")
        art = species.get(base[6:] if h else base)
        if not art:
            return None
        if h and art in hisui:
            return hisui[art]
        seen = in_game.get(art, set())
        return next(iter(seen)) if len(seen) == 1 else by_art.get(art)
    return form


def _derive_wiki_karte(con, wiki):
    """Karte des PokéWiki (pokewiki.map_*): Kristallbrocken, Raum-Zeit-Verzerrungen, Massenauftreten, Pokémon in Bäumen
    und feste Alphas mit Pokémon und Level, dazu Items am Boden mit Anteil (ohne die Stellen, die Altissimo schon als
    Baum, Erzbrocken, Kiste oder Sammelobjekt führt). Welche Datei zu welcher Karte gehört: die Karte, deren Spawnpunkte
    (JS-Finder) die meisten Punkte der Datei genau treffen. Gibt die Zahl der Symbole zurück."""
    maps = ((wiki or {}).get("karte") or {})
    if not maps or not _has(con, "spawnpunkt"):
        return 0
    n = 0
    names = {pokewiki.item_key(x): x for (x,) in con.execute("SELECT name FROM item")} if _has(con, "item") else {}
    for spiel, areas in maps.items():
        pts = {}
        for karte, x, z in con.execute("SELECT karte, x, z FROM spawnpunkt WHERE spiel = ?", (spiel,)):
            pts.setdefault(karte, set()).add((round(x, 1), round(z, 1)))
        if not pts:
            continue
        form = _wiki_forms(con, spiel)
        for area, src in sorted(areas.items()):
            try:
                mons = pokewiki.map_pokemon(src.get("pokemon"))
                items = pokewiki.map_items(src.get("items"))
            except (ValueError, TypeError, AttributeError) as ex:
                fehler.melden(ex, f"Karte aus dem PokéWiki: {area}", "abgleich")
                continue
            own = {(round(m["x"], 1), round(m["z"], 1)) for m in mons if m["typ"] == "default"}
            karte, hit = max(((k, len(own & v)) for k, v in pts.items()), key=lambda kv: kv[1], default=(None, 0))
            if not karte or hit < 5:
                continue
            gebiet = altissimo.GEBIETE.get(karte, karte)
            groups = {}
            for m in mons:
                art = pokewiki.MAP_TYPES.get(m["typ"])
                if not art:
                    continue
                if art == "alpha":
                    text = f"Alpha, Lv {_lv(m['alv'])}" if m["alv"] else "Alpha"
                else:
                    text = (f"Lv {_lv(m['lv'])}" if m["lv"] else "") + (f", {m['max']:g} %".replace(".", ",") if m["max"] and m["max"] < 99 else "")
                fid = form(m["name"])
                groups.setdefault((art, m["x"], m["z"]), []).append([m["name"], text, fid])
            old = con.execute("SELECT rowid, art, x, z FROM kartenobjekt WHERE spiel = ? AND karte = ?", (spiel, karte)).fetchall()
            verse = any(r[1] == "vers" for r in old)
            for it in items:
                if any(abs(it["x"] - x) <= NEAR and abs(it["z"] - z) <= NEAR for _, _, x, z in old):
                    continue
                name = names.get(pokewiki.item_key(it["name"]), it["name"].replace("-", ""))
                if verse and name.startswith("Altes Gedicht"):        # Gedichte führt Altissimo schon (etwas andere Lage)
                    continue
                groups.setdefault(("boden", round(it["x"], 1), round(it["z"], 1)), []).append(
                    [name, f"{it['anteil']} %" if it["anteil"] else ""])
            # Stellen mit vielen Items sind Grabstellen (Ursaluna): Items zur nächsten Grabstelle von Altissimo legen
            digs = [r for r in old if r[1] == "graben"]
            for key in [k for k, v in groups.items() if k[0] == "boden" and len(v) >= DIG_ITEMS]:
                near = min(digs, key=lambda r: (r[2] - key[1]) ** 2 + (r[3] - key[2]) ** 2, default=None)
                v = sorted(groups.pop(key), key=lambda e: e[0])
                if near and (near[2] - key[1]) ** 2 + (near[3] - key[2]) ** 2 <= DIG_NEAR ** 2:
                    con.execute("UPDATE kartenobjekt SET items = ? WHERE rowid = ?", (json.dumps(v, ensure_ascii=False), near[0]))
                    digs.remove(near)
                else:
                    groups[("graben", key[1], key[2])] = v
            rows = [(spiel, karte, gebiet, art, None, x, z, "", json.dumps(sorted(v, key=lambda e: e[0]), ensure_ascii=False))
                    for (art, x, z), v in groups.items()]
            con.executemany("INSERT INTO kartenobjekt VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
            n += len(rows)
    return n


def _derive_companion(con, alt):
    """Schnellreise und Lager aus dem PLA Companion (alt[Spiel]["companion"] = {Karte: Text}), in Spielkoordinaten
    ausgerichtet an den Geisterlichtern und Icognito von Altissimo (companion.places). Gibt die Zahl der Orte zurück."""
    n = 0
    for spiel, src in (alt or {}).items():
        for karte, text in sorted((src.get("companion") or {}).items()):
            anchors = {}
            for a, x, z in con.execute("SELECT art, x, z FROM kartenobjekt WHERE spiel = ? AND karte = ? AND art IN ('irrlicht', 'icognito')",
                                       (spiel, karte)):
                anchors.setdefault(a, []).append((x, z))
            try:
                ps = companion.places(text, anchors)
            except (ValueError, TypeError, AttributeError) as ex:
                fehler.melden(ex, "Orte des Companion lesen", "abgleich")
                continue
            con.executemany("INSERT INTO kartenobjekt VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            [(spiel, karte, altissimo.GEBIETE.get(karte, karte), p["art"], None, p["x"], p["z"], "",
                              json.dumps([[p["name"], ""]], ensure_ascii=False)) for p in ps])
            n += len(ps)
    return n


def _lv(r):
    return f"{r[0]}" if r[0] == r[1] else f"{r[0]}–{r[1]}"


def _derive_rezept(con, alt, en_de):
    """Rezepte zum Herstellen (Altissimo): Tabelle rezept mit Zutaten [Anzahl, Name, Item] und Tabelle zutat mit den
    Fundorten der Zutaten (englisch; _rezepte_deutsch übersetzt nach den BisaFans-Daten). Items werden über den deutschen Namen unter den Items des Spiels gesucht."""
    con.execute("CREATE TABLE rezept (spiel TEXT, item_id INTEGER, item TEXT, zutaten TEXT, ort TEXT, hinweis TEXT)")
    con.execute("CREATE TABLE zutat (spiel TEXT, item_id INTEGER, item TEXT, fundorte TEXT)")
    n = 0
    for spiel, src in (alt or {}).items():
        try:
            recs, mats = altissimo.recipes(src.get("rezepte") or "")
        except Exception as e:
            fehler.melden(e, f"Rezepte {spiel}", "abgleich")
            continue
        g = con.execute("SELECT id FROM spiel WHERE kennung = ?", (spiel,)).fetchone()
        ids = {}
        for iid, name, spiele in con.execute("SELECT id, name, spiele FROM item"):
            if g and g[0] in json.loads(spiele or "[]"):
                ids.setdefault(_base(name), iid)
        de = lambda en: en_de.get(en_key(en), en)
        find = lambda en: ids.get(_base(de(en)))
        for r in recs:
            con.execute("INSERT INTO rezept VALUES (?, ?, ?, ?, ?, ?)",
                        (spiel, find(r["item"]), de(r["item"]),
                         json.dumps([[k, de(z), find(z)] for k, z in r["zutaten"]], ensure_ascii=False),
                         altissimo.place(r["ort"].split(" - ")[0]) + (" – " + r["ort"].split(" - ", 1)[1] if " - " in r["ort"] else ""),
                         r["hinweis"]))
            n += 1
        con.executemany("INSERT INTO zutat VALUES (?, ?, ?, ?)",
                        [(spiel, find(m), de(m), json.dumps(where, ensure_ascii=False)) for m, where in mats.items()])
    return n


def load_extra(folder):
    """Gepflegte Ergänzungen: jede JSON-Datei in extra/ als {Name: Inhalt}. Kaputte Dateien brechen ab."""
    out = {}
    if not os.path.isdir(folder):
        return out
    for fn in sorted(os.listdir(folder)):
        if fn.endswith(".json"):
            with open(os.path.join(folder, fn), encoding="utf-8") as f:
                out[fn[:-5]] = json.load(f)
    return out


def check(con):
    """Selbstprüfung: Gründe, warum die neue Datenbank nicht gilt, sonst leere Liste."""
    why = []
    n_sp = con.execute("SELECT COUNT(DISTINCT art) FROM form").fetchone()[0]
    n_mv = con.execute("SELECT COUNT(*) FROM attacke").fetchone()[0]
    n_vg = con.execute("SELECT COUNT(*) FROM spiel").fetchone()[0]
    n_ty = con.execute("SELECT COUNT(*) FROM types WHERE id <= 18").fetchone()[0]
    if n_sp < MIN_SPECIES:
        why.append(f"nur {n_sp} Arten (erwartet mindestens {MIN_SPECIES})")
    if n_mv < MIN_MOVES:
        why.append(f"nur {n_mv} Attacken (erwartet mindestens {MIN_MOVES})")
    if n_vg < MIN_GAMES:
        why.append(f"nur {n_vg} Spiele (erwartet mindestens {MIN_GAMES})")
    if n_ty != 18:
        why.append(f"{n_ty} statt 18 Typen")
    return why


def _sd_key(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def _item_ids(con, spiel):
    """Deutscher Item-Name (pokewiki.item_key) → ID. Gibt es einen Namen mehrfach (etwa aus PKHeX und der PokéAPI), gilt
    das Item im Spiel, dann das der PokéAPI (kleinere ID, hat ein Bild)."""
    try:
        gid = (con.execute("SELECT id FROM spiel WHERE kennung = ?", (spiel,)).fetchone() or [None])[0]
        rows = con.execute("SELECT id, name, spiele FROM item").fetchall()
    except sqlite3.Error:
        rows, gid = [(i, n, "[]") for i, n in con.execute("SELECT id, name FROM item")], None
    best = {}
    for i, n, sp in rows:
        try:
            inside = gid is not None and gid in json.loads(sp or "[]")
        except (TypeError, ValueError):
            inside = False
        k = pokewiki.item_key(n or "")
        rank = (not inside, i)
        if k and (k not in best or rank < best[k][0]):
            best[k] = (rank, i)
    return {k: v[1] for k, v in best.items()}


def _derive_wiki(con, wiki):
    """Aus dem PokéWiki (abruf._pokewiki): Attackenwerte je Spiel (attacke_spiel) und getragene Items wilder Pokémon
    (getragen). Namen werden über die deutschen Namen der Datenbank zugeordnet; Unbekanntes bleibt weg.
    Gibt (Attacken, Items) zurück."""
    con.execute("CREATE TABLE attacke_spiel (spiel TEXT, attacke INTEGER, staerke INTEGER, kraft INTEGER, tempo INTEGER, "
                "genauigkeit INTEGER, ap INTEGER, abklingzeit INTEGER, typ INTEGER, merkmale TEXT, selbst TEXT, kurz TEXT, geaendert INTEGER, "
                "PRIMARY KEY (spiel, attacke))")
    con.execute("CREATE TABLE getragen (spiel TEXT, art INTEGER, item TEXT, item_id INTEGER, prozent TEXT, elite INTEGER)")
    wiki = wiki or {}
    moves = {n: i for i, n in con.execute("SELECT id, name FROM attacke")}
    n_moves = 0
    for spiel, vals in (wiki.get("attacken") or {}).items():
        for name, v in vals.items():
            mid = moves.get(name)
            if mid and isinstance(v, dict):
                con.execute("INSERT OR REPLACE INTO attacke_spiel (spiel, attacke, staerke, kraft, tempo, genauigkeit, ap) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (spiel, mid, v.get("staerke"), v.get("kraft"), v.get("tempo"), v.get("genauigkeit"), v.get("ap")))
                n_moves += 1
    species = {n: k for k, n in _names(con, "pokemon_species_names", "pokemon_species_id").items()}
    n_items = 0
    for spiel, per in (wiki.get("items") or {}).items():
        items = _item_ids(con, spiel)
        for name, xs in per.items():
            art = species.get(name)
            if not art:
                continue
            for x in xs:
                con.execute("INSERT INTO getragen VALUES (?, ?, ?, ?, ?, ?)",
                            (spiel, art, pokewiki.plain(x["item"]), items.get(pokewiki.item_key(pokewiki.plain(x["item"]))), x.get("prozent", ""),
                             int(bool(x.get("elite")))))
                n_items += 1
    return n_moves, n_items


def _derive_texts(con, wiki):
    """Deutsche Texte je Spiel (spieltext) und Forschungsaufgaben in Legenden: Arceus (forschung). Zuerst die PokéAPI
    (Pokédex-Einträge je Edition, Attacken- und Fähigkeitstexte je Spiel), wo sie nichts hat, das PokéWiki
    (abruf._wiki_texts, Kürzel → Spiele in pokewiki.per_game). Gibt ({Art: Zeilen}, Aufgaben, unbekannte Kürzel) zurück."""
    con.execute("CREATE TABLE spieltext (art TEXT, id INTEGER, spiel TEXT, edition TEXT, text TEXT, quelle TEXT)")
    con.execute("CREATE TABLE forschung (art INTEGER, nr INTEGER, aufgabe TEXT, stufen TEXT, doppelt INTEGER)")
    vg = dict(con.execute("SELECT id, identifier FROM version_groups")) if _has(con, "version_groups") else {}
    rows, have = [], set()

    def add(kind, oid, spiel, ed, txt, src):
        txt = " ".join(str(txt or "").split())
        if oid is None or not spiel or not txt:
            return
        rows.append((kind, oid, spiel, ed, txt, src))
        if src == "PokéAPI":
            have.add((kind, oid, spiel))

    if _has(con, "pokemon_species_flavor_text") and _has(con, "versions"):
        ver = {i: (vg.get(g), i) for i, g in con.execute("SELECT id, version_group_id FROM versions")}
        vname = _names(con, "version_names", "version_id")
        for sid, vid, txt in con.execute("SELECT species_id, version_id, flavor_text FROM pokemon_species_flavor_text "
                                         "WHERE language_id = ? ORDER BY version_id", (DE,)):
            g = ver.get(vid, (None,))[0]
            add("pokemon", sid, g, vname.get(vid, ""), txt, "PokéAPI")
    for kind, table, key in (("attacken", "move_flavor_text", "move_id"), ("faehigkeiten", "ability_flavor_text", "ability_id")):
        if _has(con, table):
            for oid, g, txt in con.execute(f"SELECT {key}, version_group_id, flavor_text FROM {table} WHERE language_id = ? "
                                           "ORDER BY version_group_id", (DE,)):
                add(kind, oid, vg.get(g), "", txt, "PokéAPI")
    # Gleicher Text beider Editionen eines Spiels (PokéAPI) nur einmal, mit beiden Namen
    merged = {}
    for r in rows:
        k = (r[0], r[1], r[2], r[4])
        if k in merged:
            m = merged[k]
            merged[k] = (m[0], m[1], m[2], " / ".join(x for x in (m[3], r[3]) if x) if m[3] and r[3] else "", m[4], m[5])
        else:
            merged[k] = r
    rows = list(merged.values())

    texts = (wiki or {}).get("texte") or {}
    ids = {"pokemon": {n: i for i, n in con.execute("SELECT pokemon_species_id, name FROM pokemon_species_names "
                                                    "WHERE local_language_id = ?", (DE,)) if n},
           "attacken": {n: i for i, n in con.execute("SELECT id, name FROM attacke")} if _has(con, "attacke") else {},
           "faehigkeiten": {n: i for i, n in con.execute("SELECT ability_id, name FROM ability_names WHERE local_language_id = ? "
                                                         "AND ability_id < 10000", (DE,)) if n} if _has(con, "ability_names") else {}}
    unknown, n_tasks = {}, 0
    for kind in ("pokemon", "attacken", "faehigkeiten"):
        for name, v in (texts.get(kind) or {}).items():
            oid = ids[kind].get(name)
            if oid is None or not isinstance(v, dict):
                continue
            tx = v.get("texte") or {}
            for k in pokewiki.unknown_keys(kind, tx):
                unknown.setdefault(kind, set()).add(k)
            for spiel, xs in pokewiki.per_game(kind, tx).items():
                if (kind, oid, spiel) in have:
                    continue
                for ed, txt in xs:
                    add(kind, oid, spiel, ed, txt, "PokéWiki")
            if kind == "pokemon":
                for nr, a in enumerate(v.get("aufgaben") or []):
                    con.execute("INSERT INTO forschung VALUES (?, ?, ?, ?, ?)",
                                (oid, nr, a.get("aufgabe", ""), json.dumps(a.get("stufen") or [], ensure_ascii=False),
                                 int(bool(a.get("doppelt")))))
                    n_tasks += 1
    con.executemany("INSERT INTO spieltext VALUES (?, ?, ?, ?, ?, ?)", rows)
    con.execute("CREATE INDEX spieltext_id ON spieltext(art, id)")
    counts = {}
    for r in rows:
        counts.setdefault(r[0], set()).add(r[1])
    return {k: len(v) for k, v in counts.items()}, n_tasks, {k: sorted(v) for k, v in unknown.items()}


QUESTS = {"legends-arceus": ("la_auftraege", "la_missionen"), "legends-za": ("za_auftraege", "za_missionen")}


def _derive_auftrag(con, bisa):
    """Aufträge (Nebenmissionen) in Legenden: Arceus und Z-A (BisaFans, abruf._bisafans) in die Tabelle auftrag. arten:
    die Arten aus dem Pokédex des Spiels, deren deutscher Name in Aufgabe, Beschreibung oder Lösung steht. Gibt die Zahl
    der Aufträge zurück."""
    con.execute("CREATE TABLE auftrag (spiel TEXT, nr INTEGER, name TEXT, beschreibung TEXT, aufgabe TEXT, ort TEXT, "
                "loesung TEXT, belohnung TEXT, arten TEXT, PRIMARY KEY (spiel, nr))")
    return sum(_derive_auftrag_spiel(con, spiel, (bisa or {}).get(k[0]) or []) for spiel, k in QUESTS.items())


def _derive_auftrag_spiel(con, spiel, rows):
    if not rows:
        return 0
    names = {}
    if _has(con, "spiel_form") and _has(con, "pokemon_species_names"):
        for art, n in con.execute(
                "SELECT DISTINCT f.art, n.name FROM spiel_form sf JOIN spiel s ON s.id = sf.spiel JOIN form f ON f.id = sf.form "
                "JOIN pokemon_species_names n ON n.pokemon_species_id = f.art AND n.local_language_id = ? "
                "WHERE s.kennung = ?", (DE, spiel)):
            if n:
                names[n] = art
    pat = re.compile(r"(?<![\wÄÖÜäöüß-])(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")(?![\wÄÖÜäöüß])") if names else None
    for r in rows:
        found = []
        if pat:
            for part in ("aufgabe", "beschreibung", "loesung"):
                for n in pat.findall(r.get(part) or ""):
                    if names[n] not in found:
                        found.append(names[n])
        con.execute("INSERT OR REPLACE INTO auftrag VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (spiel, r["nr"], r.get("name", ""), r.get("beschreibung", ""), r.get("aufgabe", ""), r.get("ort", ""),
                     r.get("loesung", ""), r.get("belohnung", ""), json.dumps(found)))
    return len(rows)


def _derive_blaubeer(con, bisa):
    """Blaubeer-Missionen (Indigoblaue Scheibe, PokéWiki) in die Tabelle blaubeer. Gibt die Zahl zurück."""
    con.execute("CREATE TABLE blaubeer (nr INTEGER PRIMARY KEY, bereich TEXT, art TEXT, text TEXT, bp INTEGER)")
    rows = (bisa or {}).get("blaubeer") or []
    for i, r in enumerate(rows, 1):
        con.execute("INSERT INTO blaubeer VALUES (?, ?, ?, ?, ?)", (i, r.get("bereich", ""), r.get("art", ""), r.get("text", ""), r.get("bp")))
    return len(rows)


def _derive_trainer(con, teams):
    """Teams der wichtigen Trainer (PokéWiki) in die Tabelle trainer: je Spiel und Kampf eine Zeile, team als JSON mit
    der Nummer im Nationaldex. Gibt die Zahl der Zeilen zurück."""
    con.execute("CREATE TABLE trainer (id INTEGER PRIMARY KEY, spiel TEXT, name TEXT, seite TEXT, rolle TEXT, titel TEXT, "
                "hinweis TEXT, rueckkampf INTEGER, level INTEGER, team TEXT)")
    n = 0
    for t in teams or []:
        lv = max([m.get("lvl") or 0 for m in t.get("team") or []] or [0])
        for spiel in t.get("spiele") or []:
            n += 1
            con.execute("INSERT INTO trainer VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (n, spiel, t.get("name", ""), t.get("seite", ""), t.get("rolle", ""), t.get("titel", ""), t.get("hinweis", ""),
                         1 if t.get("rueckkampf") else 0, lv, json.dumps(t.get("team") or [], ensure_ascii=False)))
    return n


def _rezepte_deutsch(con):
    """0.99.59: Hinweise der Rezepte (wie man sie bekommt) und Fundorte der Zutaten (Altissimo) auf Deutsch,
    so weit altissimo.deutsch Muster kennt; Aufträge und Missionen mit ihrem deutschen Namen. Gibt die Zahl der übersetzten
    Texte zurück."""
    n = 0
    for (spiel,) in con.execute("SELECT DISTINCT spiel FROM rezept").fetchall():
        auf = dict(con.execute("SELECT nr, name FROM auftrag WHERE spiel = ?", (spiel,)))
        mis = dict(con.execute("SELECT nr, name FROM mission WHERE spiel = ?", (spiel,)))
        de = lambda t: altissimo.deutsch(t, auf, mis)
        for rid, hinweis in con.execute("SELECT rowid, hinweis FROM rezept WHERE spiel = ?", (spiel,)).fetchall():
            h, ok = de(hinweis)
            con.execute("UPDATE rezept SET hinweis = ? WHERE rowid = ?", (h, rid))
            n += ok
        for rid, fo in con.execute("SELECT rowid, fundorte FROM zutat WHERE spiel = ?", (spiel,)).fetchall():
            xs = [de(x) for x in json.loads(fo or "[]")]
            con.execute("UPDATE zutat SET fundorte = ? WHERE rowid = ?", (json.dumps([x for x, _ in xs], ensure_ascii=False), rid))
            n += sum(ok for _, ok in xs)
    return n


def _derive_mission(con, bisa):
    """Hauptmissionen in Legenden: Arceus (BisaFans, Komplettlösung) und Z-A (PokéWiki; Dimensions-Missionen als 101 …)
    in die Tabelle mission. Gibt die Zahl zurück."""
    con.execute("CREATE TABLE mission (spiel TEXT, nr INTEGER, name TEXT, kapitel INTEGER, text TEXT, PRIMARY KEY (spiel, nr))")
    n = 0
    for spiel, (_, key) in QUESTS.items():
        for r in (bisa or {}).get(key) or []:
            con.execute("INSERT OR REPLACE INTO mission VALUES (?, ?, ?, ?, ?)",
                        (spiel, r["nr"], r.get("name", ""), r.get("kapitel"), r.get("text", "")))
            n += 1
    return n


def _derive_serebii(con, ser, de=None):
    """Aus Serebii (abruf._serebii): Abklingzeiten in Legenden: Z-A (attacke_spiel.abklingzeit) und die Pokémon in Pokopia
    (Tabelle pokopia, dazu spiel_form für den Haupt-Pokédex). ser = {"za": {Schlüssel: {...}}, "pokopia": {Dex: [...]}}.
    de: Pokopia-Items auf Deutsch aus dem PokéWiki ({Seitentitel: {"de", "en", "text"}}, 0.99.42), zugeordnet über den
    englischen Namen (pokewiki.en_schluessel). Gibt (Attacken, Pokopia-Einträge) zurück."""
    ser = ser or {}
    con.execute("CREATE TABLE pokopia (dex TEXT, nr INTEGER, art INTEGER, form INTEGER, name TEXT, spezial TEXT)")
    # 0.99.41: Items von Pokopia (Serebii), Reihenfolge der Seite; gruppen und herkunft als JSON-Listen
    # 0.99.42: name_de, text_de und orte_de aus dem PokéWiki, leer, wo es kein Gegenstück gibt
    con.execute("CREATE TABLE pokopia_item (id TEXT PRIMARY KEY, nr INTEGER, name TEXT, gruppe TEXT, gruppen TEXT, text TEXT, "
                "schlagwort TEXT, herkunft TEXT, name_de TEXT, text_de TEXT, orte_de TEXT)")
    # Mehrere Seiten mit demselben englischen Namen (Boden und „Boden (Tapete)“, „Ast (Magnetflug)“): die Seite ohne Zusatz
    # in Klammern gewinnt, dann „(Item)“, dann die erste
    deutsch = {}
    for titel, v in sorted((de or {}).items(), key=lambda kv: (0 if " (" not in kv[0] else 1 if kv[0].endswith("(Item)") else 2, kv[0])):
        if isinstance(v, dict) and v.get("en") and v.get("de"):
            deutsch.setdefault(pokewiki.en_schluessel(v["en"]), v)
    for n, it in enumerate(ser.get("pokopia_items") or []):
        if it.get("id") and it.get("gruppe") in serebii.POKOPIA_GRUPPEN:
            d = deutsch.get(pokewiki.en_schluessel(it.get("name"))) or {}
            con.execute("INSERT OR IGNORE INTO pokopia_item VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (str(it["id"])[:80], n, str(it.get("name") or "")[:120], it["gruppe"], json.dumps(it.get("gruppen") or [it["gruppe"]]),
                         str(it.get("text") or "")[:600], str(it.get("schlagwort") or "")[:40], json.dumps(it.get("herkunft") or [], ensure_ascii=False),
                         str(d.get("de") or "")[:120], str(d.get("text") or "")[:600], str(d.get("orte") or "")[:600]))
    # 0.99.56: Rezepte von Pokopia (PokéWiki, {{Pokopia Herstellung}} auf den Itemseiten), Namen deutsch wie im PokéWiki;
    # dasselbe Rezept auf mehreren Seiten zählt einmal. zutaten als JSON-Liste [{name, n}]
    con.execute("CREATE TABLE pokopia_rezept (reihe INTEGER PRIMARY KEY, ergebnis TEXT, n INTEGER, art TEXT, talent TEXT, "
                "zutaten TEXT, kommentar TEXT)")
    seen = set()
    for titel in sorted(de or {}):
        v = (de or {})[titel]
        for r in (v.get("rezepte") or []) if isinstance(v, dict) else []:
            zut = json.dumps([{"name": str(z.get("name") or "")[:120], "n": int(z.get("n") or 1)} for z in r.get("zutaten") or []], ensure_ascii=False)
            key = (r.get("ergebnis"), r.get("art"), r.get("talent"), zut)
            if not r.get("ergebnis") or key in seen:
                continue
            seen.add(key)
            con.execute("INSERT INTO pokopia_rezept (ergebnis, n, art, talent, zutaten, kommentar) VALUES (?, ?, ?, ?, ?, ?)",
                        (str(r["ergebnis"])[:120], int(r.get("n") or 1), str(r.get("art") or "")[:80], str(r.get("talent") or "")[:40],
                         zut, str(r.get("kommentar") or "")[:300]))
    moves = {k.replace("-", ""): i for i, k in con.execute("SELECT id, kennung FROM attacke")}
    n_moves = 0
    for k, v in (ser.get("za") or {}).items():
        mid = moves.get(serebii.key(k)) or moves.get(serebii.key(v.get("name")))
        if mid and isinstance(v.get("abkling"), int):
            con.execute("INSERT OR IGNORE INTO attacke_spiel (spiel, attacke) VALUES ('legends-za', ?)", (mid,))
            con.execute("UPDATE attacke_spiel SET abklingzeit = ? WHERE spiel = 'legends-za' AND attacke = ?", (v["abkling"], mid))
            n_moves += 1
    pk = con.execute("SELECT id FROM spiel WHERE kennung = 'pokopia'").fetchone()
    std = dict(con.execute("SELECT art, id FROM form WHERE standard = 1"))
    kinds = {}
    for fid, art, kennung in con.execute("SELECT id, art, kennung FROM form"):
        kinds[(art, kennung.split("-", 1)[1] if "-" in kennung else "")] = fid
    n_pk = 0
    for dex, rows in (ser.get("pokopia") or {}).items():
        for r in rows:
            art = r.get("national")
            if art not in std:
                continue
            suf = str(r.get("form") or "")
            fid = kinds.get((art, suf)) or std[art]
            con.execute("INSERT INTO pokopia VALUES (?, ?, ?, ?, ?, ?)",
                        (dex, r.get("nr"), art, fid, str(r.get("name") or "")[:80], json.dumps(r.get("spezial") or [])))
            if dex == "haupt" and pk:
                con.execute("INSERT OR IGNORE INTO spiel_form VALUES (?, ?, ?, 0, '')", (pk[0], fid, r.get("nr")))
            n_pk += 1
    return n_moves, n_pk


def _derive_habitate(con, habs):
    """0.99.43: Habitate von Pokopia aus dem PokéWiki (abruf._pokopia_habitate): pokopia_habitat (id „<dex>-<nr>“, Aufbau als
    JSON [{name, n}]) und pokopia_habitat_pkmn (je Pokémon und Habitat; form wie in der Tabelle pokopia, sonst die
    Standardform; Sonderformen über den deutschen Namen vor der Klammer, der Zusatz steht in zusatz). Gibt die Zahl der
    Habitate zurück."""
    con.execute("CREATE TABLE pokopia_habitat (id TEXT PRIMARY KEY, dex TEXT, nr INTEGER, reihe INTEGER, name TEXT, text TEXT, aufbau TEXT)")
    con.execute("CREATE TABLE pokopia_habitat_pkmn (habitat TEXT, reihe INTEGER, art INTEGER, form INTEGER, zusatz TEXT, rate TEXT, "
                "zeiten TEXT, wetter TEXT, gebiete TEXT)")
    std = dict(con.execute("SELECT art, id FROM form WHERE standard = 1"))
    try:
        im_spiel = dict(con.execute("SELECT art, MIN(form) FROM pokopia WHERE dex = 'haupt' GROUP BY art"))
    except sqlite3.Error as err:
        fehler.melden(err)
        im_spiel = {}
    namen = {}
    try:
        namen = {n: a for a, n in con.execute("SELECT pokemon_species_id, name FROM pokemon_species_names WHERE local_language_id = ?", (DE,))}
    except sqlite3.Error as err:
        fehler.melden(err)
    n = 0
    for reihe, h in enumerate(habs or []):
        if not isinstance(h, dict) or h.get("dex") not in ("haupt", "events", "becken") or not isinstance(h.get("nr"), int):
            continue
        hid = f"{h['dex']}-{h['nr']}"
        try:
            con.execute("INSERT INTO pokopia_habitat VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (hid, h["dex"], h["nr"], reihe, str(h.get("name") or "")[:120], str(h.get("text") or "")[:600],
                         json.dumps(h.get("aufbau") or [], ensure_ascii=False)))
        except sqlite3.IntegrityError:
            continue                    # dieselbe Nummer zweimal im selben Dex: die erste gilt
        n += 1
        for i, x in enumerate(h.get("pokemon") or []):
            art, zusatz = x.get("national"), ""
            if not art and x.get("spezial"):
                art, zusatz = pokewiki.pokopia_art(namen, x["spezial"])      # 0.99.58: auch EF-eM und Sonderbewohner
            if art not in std:
                continue
            fid = std[art] if zusatz else im_spiel.get(art) or std[art]
            con.execute("INSERT INTO pokopia_habitat_pkmn VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (hid, i, art, fid, zusatz[:60], str(x.get("rate") or "")[:30], json.dumps(x.get("zeiten") or []),
                         json.dumps(x.get("wetter") or [], ensure_ascii=False), json.dumps(x.get("gebiete") or [], ensure_ascii=False)))
    return n


def _derive_bewohner(con, seiten):
    """0.99.45: Bewohner von Pokopia aus den Pokémon-Seiten des PokéWiki (pokewiki.pokopia_bewohner, gespeichert bei den
    Texten unter „pokopia“): pokopia_bewohner je Art und Variante mit Pokopia-Nummer, Habitaten, Talenten, Umgebung,
    Lieblingsdingen, Zeiten, Wetter und Gebieten (Listen als JSON). Die Art kommt über den deutschen Seitentitel; Varianten
    (Zusatz) stehen bei der Standardform. Gibt die Zahl der Zeilen zurück."""
    con.execute("CREATE TABLE pokopia_bewohner (art INTEGER, form INTEGER, zusatz TEXT, reihe INTEGER, nr INTEGER, habitate TEXT, "
                "talente TEXT, umgebung TEXT, lieblinge TEXT, zeiten TEXT, wetter TEXT, gebiete TEXT)")
    std = dict(con.execute("SELECT art, id FROM form WHERE standard = 1"))
    try:
        im_spiel = dict(con.execute("SELECT art, MIN(form) FROM pokopia WHERE dex = 'haupt' GROUP BY art"))
    except sqlite3.Error as err:
        fehler.melden(err)
        im_spiel = {}
    namen = {n: a for a, n in con.execute("SELECT pokemon_species_id, name FROM pokemon_species_names WHERE local_language_id = ?", (DE,))}
    n = 0
    for titel, v in (seiten or {}).items():
        art, sonder = pokewiki.pokopia_art(namen, titel)        # 0.99.58: Sonderbewohner (Schlappchu …) mit eigener Seite
        if art not in std or not isinstance(v, dict):
            continue
        for reihe, b in enumerate(v.get("pokopia") or []):
            if not isinstance(b, dict):
                continue
            zusatz = str(sonder or b.get("zusatz") or "")[:60]
            fid = std[art] if zusatz else im_spiel.get(art) or std[art]
            js = [json.dumps(b.get(k) or [], ensure_ascii=False) for k in ("habitate", "talente")]
            con.execute("INSERT INTO pokopia_bewohner VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (art, fid, zusatz, reihe, b.get("nr") if isinstance(b.get("nr"), int) else None, *js,
                         str(b.get("umgebung") or "")[:40],
                         *[json.dumps(b.get(k) or [], ensure_ascii=False) for k in ("lieblinge", "zeiten", "wetter", "gebiete")]))
            n += 1
    return n


def _derive_challenges(con, chs):
    """0.99.48: PokéLife-Challenges von Pokopia (abruf._pokopia_challenges) in pokopia_challenge (reihe, Titel, Aufgabe,
    Belohnung, Umgebungslevel, Text, täglich). Gibt die Zahl der Zeilen zurück."""
    con.execute("CREATE TABLE pokopia_challenge (reihe INTEGER, titel TEXT PRIMARY KEY, aufgabe TEXT, belohnung TEXT, level INTEGER, "
                "text TEXT, taeglich INTEGER)")
    n = 0
    for reihe, c in enumerate(chs or []):
        if not isinstance(c, dict) or not str(c.get("titel") or "").strip():
            continue
        try:
            con.execute("INSERT INTO pokopia_challenge VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (reihe, str(c["titel"])[:120], str(c.get("aufgabe") or "")[:300], str(c.get("belohnung") or "")[:120],
                         c.get("level") if isinstance(c.get("level"), int) else None, str(c.get("text") or "")[:400],
                         int(bool(c.get("taeglich")))))
        except sqlite3.IntegrityError:
            continue                    # derselbe Titel zweimal: der erste gilt
        n += 1
    return n


def _derive_wuensche(con, text):
    """0.99.52: Wünsche der Pokémon in Pokopia aus Bulbapedia (bulbapedia.pokopia_wuensche) in pokopia_wunsch (reihe,
    schluessel = „Titel · Von“ für die Marke, Gebiet deutsch, Typ, Titel, Von englisch und deutsch, Art und ihre Standardform,
    Aufgabe, Rezept).
    Ein englischer Artname im Feld Von wird zum deutschen (Wort für Wort, längster Name zuerst). Gibt die Zahl der Zeilen zurück."""
    con.execute("CREATE TABLE pokopia_wunsch (reihe INTEGER, schluessel TEXT PRIMARY KEY, gebiet TEXT, typ TEXT, titel TEXT, "
                "von TEXT, von_de TEXT, art INTEGER, form INTEGER, aufgabe TEXT, rezept TEXT)")
    if not text:
        return 0
    en = {n: a for a, n in con.execute("SELECT pokemon_species_id, name FROM pokemon_species_names WHERE local_language_id = ?", (EN,))}
    de = {a: n for a, n in con.execute("SELECT pokemon_species_id, name FROM pokemon_species_names WHERE local_language_id = ?", (DE,))}
    std = dict(con.execute("SELECT art, id FROM form WHERE standard = 1")) if _has(con, "form") else {}
    rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(n) for n in sorted(en, key=len, reverse=True)) + r")(?![\w-])") if en else None
    n = 0
    for reihe, w in enumerate(bulbapedia.pokopia_wuensche(text)):
        arten = []

        def deutsch(m):
            a = en[m.group(1)]
            arten.append(a)
            return de.get(a, m.group(1))
        von_de = rx.sub(deutsch, w["von"]) if rx else w["von"]
        try:
            con.execute("INSERT INTO pokopia_wunsch VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (reihe, f"{w['titel']} · {w['von']}"[:300], bulbapedia.GEBIET_DE.get(w["gebiet"], w["gebiet"]), w["art"],
                         w["titel"], w["von"], von_de, arten[0] if arten else None, std.get(arten[0]) if arten else None,
                         w["aufgabe"], w["rezept"]))
        except sqlite3.IntegrityError:
            continue
        n += 1
    return n


def go_faehigkeit_name(con, go_id, name):
    """Name einer GO-Attacke, die in den Hauptspielen eine Fähigkeit ist (pokemongo.FAEHIGKEIT): „Würggeschoss
    (Pfeilhechti)“ aus den deutschen Namen der Fähigkeit und der Art; sonst name."""
    fa, art = pokemongo.FAEHIGKEIT.get(go_id, (None, None))
    if not fa or not _has(con, "ability_names") or not _has(con, "pokemon_species_names"):
        return name
    f = con.execute("SELECT n.name FROM ability_names n JOIN abilities a ON a.id = n.ability_id WHERE a.identifier = ? "
                    "AND n.local_language_id = ?", (fa, DE)).fetchone()
    a = con.execute("SELECT name FROM pokemon_species_names WHERE pokemon_species_id = ? AND local_language_id = ?", (art, DE)).fetchone()
    return f"{f[0]} ({a[0]})" if f and a else name


def _derive_go(con, go):
    """Pokémon GO: go = {"formen": pokemongo.formen, "attacken": pokemongo.attacken}. Tabelle go_form (GO-Werte, Typen,
    Attacken je Form), der Pokédex des Spiels pokemon-go in spiel_form (Nummer = Nationaldex) und go_attacke (Werte im
    Kampf gegen Trainer, dazu die Attacke der PokéAPI für den deutschen Namen). Eine Kennung, die keine Form der PokéAPI
    ist, fällt auf die Grundform der Art zurück, wenn die noch frei ist (Kostüme, Burmy-Umhänge). Gibt die Zahl der
    Formen zurück."""
    go = go or {}
    con.execute("CREATE TABLE go_attacke (id TEXT PRIMARY KEY, attacke INTEGER, name TEXT, typ INTEGER, staerke REAL, "
                "energie INTEGER, gewinn INTEGER, runden INTEGER, schnell INTEGER, effekt TEXT, mega INTEGER)")
    kennungen = {k: i for i, k in con.execute("SELECT id, kennung FROM attacke")}
    fname = lambda go_id, name: go_faehigkeit_name(con, go_id, name)
    for m in go.get("attacken") or ():
        aid = next((kennungen[k] for k in pokemongo.attacke_kennung(m["id"]) if k in kennungen), None)
        con.execute("INSERT OR IGNORE INTO go_attacke VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (m["id"], aid, fname(m["id"], m["name"]), m["typ"], m["staerke"], m["energie"], m["gewinn"], m["runden"],
                     int(bool(m["schnell"])), json.dumps(m["effekt"]) if m.get("effekt") else None, int(bool(m.get("mega")))))
    # 0.99.91: Mega-Attacken „+“ (zusätzliche Lade-Attacken der Mega-Entwicklung) je Form in der Spalte mega; andere
    # zusätzliche Attacken (Schalellos' Würggeschoss) bleiben wie bisher draußen
    mega = {m["id"] for m in go.get("attacken") or () if m.get("mega")}
    con.execute("CREATE TABLE go_form (form INTEGER PRIMARY KEY, pvpoke TEXT, ang INTEGER, vert INTEGER, ausd INTEGER, "
                "typen TEXT, schnell TEXT, lade TEXT, top TEXT, kumpel REAL, dritte INTEGER, marken TEXT, crypto INTEGER, mega TEXT)")
    spiel = con.execute("SELECT id FROM spiel WHERE kennung = 'pokemon-go'").fetchone()
    formen = {k: (i, a) for i, a, k in con.execute("SELECT id, art, kennung FROM form")}
    std = {a: (i, k) for i, a, k in con.execute("SELECT id, art, kennung FROM form WHERE standard = 1")}
    belegt = {}
    genau = [f for f in go.get("formen") or () if f.get("kennung") in formen]
    rest = [f for f in go.get("formen") or () if f.get("kennung") not in formen]
    for f in genau + rest:
        if f["kennung"] in formen:
            fid, art = formen[f["kennung"]]
        elif f["art"] in std and f["id"].split("_")[0] == std[f["art"]][1].split("-")[0]:
            fid, art = std[f["art"]][0], f["art"]
        else:
            continue
        if fid in belegt or art != f["art"]:
            continue
        belegt[fid] = f
        con.execute("INSERT INTO go_form VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (fid, f["id"], f["ang"], f["vert"], f["ausd"], json.dumps(f.get("typen") or []),
                     json.dumps(f.get("schnell") or []), json.dumps(f.get("lade") or []), json.dumps(f.get("top") or []),
                     f.get("kumpel"), f.get("dritte"), json.dumps(f.get("marken") or []), int(bool(f.get("crypto"))),
                     json.dumps([m for m in f.get("extra") or () if m in mega])))
        if spiel:
            con.execute("INSERT OR IGNORE INTO spiel_form VALUES (?, ?, ?, 0, '')", (spiel[0], fid, art))
    return len(belegt)


def _derive_moveset(con, sets):
    """Bewährte Sets (Showdown, Random Battle) je Generation: sets = {Generation: {Showdown-Kennung: {"sets": [{"role",
    "movepool", "abilities", "teraTypes"}], "level"}}}; Generation 1 hat {"moves": [...]} ohne Rolle.
    Attacken und Pokémon als Showdown-Kennung (klein, nur Buchstaben und Ziffern)."""
    con.execute("CREATE TABLE moveset (gen INTEGER, pokemon TEXT, rolle TEXT, attacken TEXT, faehigkeiten TEXT, tera TEXT, "
                "level INTEGER)")
    rows = []
    for gen, data in (sets or {}).items():
        for mon, entry in data.items():
            if not isinstance(entry, dict):
                continue
            variants = entry.get("sets") or ([{"role": "", "movepool": entry["moves"]}] if entry.get("moves") else [])
            for v in variants:
                moves = [_sd_key(m) for m in v.get("movepool") or []]
                if moves:
                    rows.append((int(gen), _sd_key(mon), v.get("role") or "", json.dumps(moves), json.dumps(v.get("abilities") or []),
                                 json.dumps(v.get("teraTypes") or []), entry.get("level")))
    con.executemany("INSERT INTO moveset VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    con.execute("CREATE INDEX moveset_pokemon ON moveset(pokemon, gen)")
    return len(rows)


def build(path, csvs, sd_texts=None, extra=None, strict=True, pkhex=None, spawns=None, sets=None, wiki=None, alt=None, go=None,
          fortschritt=None):
    """Baut die Datenbank unter path (wird überschrieben). csvs: {Name: Text}; sd_texts: {"pokedex": Text,
    "moves": Text}; extra: {Name: Inhalt} aus extra/; pkhex: Begegnungen je Spiel (siehe _derive_fundort);
    spawns: Spawnpunkte je Spiel und Karte (siehe _derive_spawn); pkhex["_items"]: Itemlisten (siehe _derive_item);
    alt: Altissimo je Spiel {"symbole": {Karte: Text}, "sammeln": {Karte: Text}, "rezepte": HTML}; go: Formen und
    Attacken aus pokemongo (Spiel „Pokémon GO“, siehe _derive_go).
    Gibt Zahlen zurück; mit strict wirft die Selbstprüfung. fortschritt: wird mit dem Namen jedes Teilschritts aufgerufen,
    bevor er beginnt (0.99.50, Anzeige und Dauer im Abgleich)."""
    schritt = fortschritt or (lambda name: None)
    missing = [n for n in REQUIRED if n not in csvs]
    if missing:
        raise ValueError("Es fehlen Dateien: " + ", ".join(missing))
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    try:
        rows = 0
        schritt("Tabellen der PokéAPI")
        for name in sorted(csvs):
            rows += import_csv(con, name, csvs[name])
        schritt("Showdown lesen")
        sd_texts = sd_texts or {}
        sd_dex = showdown.pokedex(sd_texts.get("pokedex", ""))
        sd_moves = showdown.moves(sd_texts.get("moves", ""))
        schritt("Spiele, Formen und Attacken")
        _derive_spiel(con)
        n_lernen = _derive_lernen(con, pkhex) if _has(con, "pokemon_moves") else 0
        _derive_form(con)
        n_mod, mod_offen = _derive_mod_lernen(con, sd_dex, sd_texts)
        _derive_spiel_form(con, n_mod)
        _derive_attacke(con, sd_moves, (extra or {}).get("attacken_kurz"))
        _sd_tables(con, sd_dex, sd_moves)
        n_alt = _derive_werte_alt(con, {n: showdown.mod_stats(sd_texts.get(f"gen{n}", "")) for n in showdown.MOD_GENS})
        schritt("Abgleich mit Showdown")
        n_check = _derive_pruefung(con, sd_dex, sd_moves) if sd_dex or sd_moves else 0
        schritt("Fundorte (PKHeX)")
        n_fund = _derive_fundort(con, pkhex)
        schritt("Raids, Crypto und Fangraten (PKHeX)")
        n_raid = _derive_raid(con, pkhex)
        n_crypto = _derive_crypto(con, pkhex, (wiki or {}).get("crypto"))
        n_fangrate = _derive_fangrate(con, pkhex)
        schritt("Spawnpunkte")
        n_spawn = _derive_spawn(con, spawns)
        schritt("Items")
        pkx = (pkhex or {}).get("_items")
        n_item = _derive_item(con, pkx)
        n_mod_items = _derive_mod_items(con, sd_texts)
        en_de = item_en_de(pkx)
        schritt("Kartensymbole und Rezepte (Altissimo)")
        n_obj = _derive_karte(con, alt, en_de)
        n_rez = _derive_rezept(con, alt, en_de)
        schritt("Sets")
        n_sets = _derive_moveset(con, sets)
        schritt("PokéWiki: Attacken und Items")
        n_wiki_moves, n_wiki_items = _derive_wiki(con, wiki)
        regeln = (extra or {}).get("champions_regeln")
        n_mod_moves = _derive_mod_attacken(con, sd_texts, regeln)
        regeln_offen = _mod_regeln_offen(con, sd_texts, regeln)
        _namen_ergaenzen(con, regeln)
        schritt("PokéWiki: Texte")
        n_texte, n_forschung, unbekannt = _derive_texts(con, wiki)
        schritt("Shiny-Sperren")
        n_shiny = _derive_shiny(con, wiki)
        schritt("BisaFans: Aufträge und Missionen")
        n_auftrag = _derive_auftrag(con, (wiki or {}).get("bisafans"))
        n_mission = _derive_mission(con, (wiki or {}).get("bisafans"))
        n_blaubeer = _derive_blaubeer(con, (wiki or {}).get("bisafans"))
        _rezepte_deutsch(con)
        schritt("Trainer")
        n_trainer = _derive_trainer(con, (wiki or {}).get("trainer"))
        schritt("Serebii: Z-A und Pokopia")
        n_abkling, n_pokopia = _derive_serebii(con, (wiki or {}).get("serebii"), (wiki or {}).get("pokopia_items"))
        schritt("Pokopia: Habitate")
        n_habitate = _derive_habitate(con, (wiki or {}).get("pokopia_habitate"))
        schritt("Pokopia: Bewohner")
        n_bewohner = _derive_bewohner(con, ((wiki or {}).get("texte") or {}).get("pokemon"))
        schritt("Pokopia: Challenges")
        n_challenges = _derive_challenges(con, (wiki or {}).get("pokopia_challenges"))
        schritt("Pokopia: Wünsche")
        n_wuensche = _derive_wuensche(con, (wiki or {}).get("wuensche"))
        schritt("PokéWiki: Karte")
        n_wiki_karte = _derive_wiki_karte(con, wiki)
        schritt("PLA Companion")
        n_orte = _derive_companion(con, alt)
        schritt("Pokémon GO")
        n_go = _derive_go(con, go)
        schritt("Ergänzungen und Indizes")
        con.execute("CREATE TABLE extra (name TEXT PRIMARY KEY, inhalt TEXT)")
        con.executemany("INSERT INTO extra VALUES (?, ?)", [(k, json.dumps(v, ensure_ascii=False)) for k, v in {**(extra or {}), "mod_regeln_offen": regeln_offen}.items()])
        for sql in ("CREATE INDEX pm_pokemon ON pokemon_moves(pokemon_id, version_group_id)",
                    "CREATE INDEX pm_move ON pokemon_moves(move_id, version_group_id)"):
            con.execute(sql)
        if _has(con, "encounters"):
            con.execute("CREATE INDEX enc_pokemon ON encounters(pokemon_id)")
        schritt("Selbstprüfung")
        why = check(con)
        if why and strict:
            raise ValueError("Selbstprüfung: " + "; ".join(why))
        con.commit()
        schritt("Zahlen")
        stats = {"tables": len(csvs), "rows": rows,
                 "forms": con.execute("SELECT COUNT(*) FROM form WHERE relevant = 1").fetchone()[0],
                 "species": con.execute("SELECT COUNT(DISTINCT art) FROM form").fetchone()[0],
                 "moves": con.execute("SELECT COUNT(*) FROM attacke").fetchone()[0],
                 "games": con.execute("SELECT COUNT(*) FROM spiel").fetchone()[0],
                 "sd_pokemon": len(sd_dex), "sd_moves": len(sd_moves), "diff": n_check, "fundorte": n_fund, "raids": n_raid, "crypto": n_crypto, "fangraten": n_fangrate, "spawns": n_spawn, "items": n_item, "sets": n_sets, "werte_alt": n_alt, "mod_formen": n_mod, "mod_attacken": n_mod_moves, "mod_items": n_mod_items, "mod_offen": mod_offen, "mod_regeln_offen": regeln_offen, "wiki_attacken": n_wiki_moves, "wiki_items": n_wiki_items,
                 "kartenobjekte": n_obj, "lernen": n_lernen, "abklingzeiten": n_abkling, "pokopia": n_pokopia, "wiki_karte": n_wiki_karte, "orte": n_orte, "rezepte": n_rez, "go": n_go,
                 "texte": n_texte, "shinysperren": n_shiny, "forschung": n_forschung, "auftraege": n_auftrag, "missionen": n_mission, "blaubeer": n_blaubeer, "habitate": n_habitate, "bewohner": n_bewohner, "challenges": n_challenges, "wuensche": n_wuensche, "trainer": n_trainer, "kuerzel_unbekannt": unbekannt, "check": why}
    finally:
        con.close()
    return stats
