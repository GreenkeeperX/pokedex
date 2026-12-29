"""Tests ohne Netz: Rechenlogik, Leser, Abgleich mit Attrappe, Server über HTTP, und mit Spieldaten aus der Mini-Datenbank
(tests/mit_daten.py, am Ende dieser Datei geladen). Start: python3 -m unittest tests.test_all

Wo was läuft, steht in docs/tests.md: in der CI alles außer der Klasse MitDatenbank (sie braucht eine echte Datenbank)."""
import contextlib
import gzip
import http.client
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import threading
import types
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from app import abfragen, abruf, attacken, aufgaben, db, fehler, importer, server, showdown, sources, spiele, statuskarte, store, team, typen, wiederherstellung
from app import altissimo, bereich, jagd, kontensicherung, leistung, livingformdex, melden, ntfy, pokemongo, regelwerk, waechter, zugang
from app.typen import BODEN, DRACHE, EIS, ELEKTRO, FEE, FEUER, FLUG, GEIST, KAMPF, NORMAL, PFLANZE, PSYCHO, STAHL, UNLICHT, WASSER
from tests.basis import HttpMitDaten, HttpTest, TempData, app_quellen, im_paket, oberflaeche_js
from tests import minidb

# Kleine Typtabelle: alle 18 Typen, dazu die Werte, die die Tests brauchen
EFF = [(a, d, 100) for a in range(1, 19) for d in range(1, 19)]
SPECIAL = {(FEUER, PFLANZE): 200, (WASSER, FEUER): 200, (FEUER, WASSER): 50, (PFLANZE, WASSER): 200, (ELEKTRO, WASSER): 200,
           (BODEN, ELEKTRO): 200, (ELEKTRO, BODEN): 0, (EIS, DRACHE): 200, (EIS, FLUG): 200, (EIS, BODEN): 200, (NORMAL, GEIST): 0,
           (GEIST, NORMAL): 0, (KAMPF, GEIST): 0, (GEIST, STAHL): 100, (UNLICHT, STAHL): 100, (DRACHE, FEE): 0, (BODEN, FLUG): 0}
EFF = [(a, d, SPECIAL.get((a, d), f)) for a, d, f in EFF]
PAST = [(GEIST, STAHL, 50, 5), (UNLICHT, STAHL, 50, 5)]
TYPE_GEN = {t: 1 for t in range(1, 19)} | {STAHL: 2, UNLICHT: 2, FEE: 6}


def ch(gen=9):
    return typen.chart(EFF, PAST, TYPE_GEN, gen)


class PokeDBPruefung(unittest.TestCase):
    def test_editionsgetrennter_pruefbericht(self):
        def begegnung(form, versionen, gebiet, methode, **bedingungen):
            return dict(pokemon_form_identifier=form, version_identifiers=versionen, location_area_identifier=gebiet,
                        encounter_method_identifier=methode, **bedingungen)

        tabellen = {
            "versions.json": [{"identifier": v} for v in ("scarlet", "violet", "scarlet-violet", "sword")],
            "pokemon_forms.json": [{"identifier": "larvitar-default", "ndex_id": 246},
                                   {"identifier": "bagon-default", "ndex_id": 371}],
            "location_areas.json": [{"identifier": ort + "-gebiet", "location_identifier": ort}
                                    for ort in ("ort-a", "ort-b", "ort-c")],
            "locations.json": [{"identifier": ort, "region_area_identifier": region} for ort, region in
                               (("ort-a", "paldea"), ("ort-b", "kitakami"), ("ort-c", "blueberry-academy"))],
            "encounters.json": [
                begegnung("larvitar-default", ["scarlet"], "ort-a-gebiet", "symbol-encounter"),
                begegnung("bagon-default", ["violet"], "ort-b-gebiet", "tera-raid-battle", note_markup="Bedingung"),
                begegnung("andere-form", ["scarlet", "violet"], "ort-c-gebiet", "trade", trade_for="gegenprobe"),
                begegnung("bagon-default", ["scarlet-violet"], "ort-a-gebiet", "symbol-encounter"),
                begegnung("larvitar-default", ["sword"], "ort-a-gebiet", "symbol-encounter"),
                begegnung("bagon-default", ["violet-dlc"], "ort-a-gebiet", "symbol-encounter"),
                begegnung("bagon-default", "violet", "ort-a-gebiet", "symbol-encounter"),
            ],
        }
        werkzeug = Path(__file__).resolve().parents[1] / "tools" / "pokedb_pruefen.py"
        with tempfile.TemporaryDirectory() as temp:
            ordner = Path(temp)
            for name, zeilen in tabellen.items():
                (ordner / name).write_text(json.dumps(zeilen), encoding="utf-8")
            vorher = {p.name: p.read_bytes() for p in ordner.iterdir()}
            befehl = [sys.executable, str(werkzeug), temp]
            lauf = subprocess.run(befehl, capture_output=True, encoding="utf-8", check=True)
            self.assertEqual(vorher, {p.name: p.read_bytes() for p in ordner.iterdir()})
            self.assertIn("scarlet · 1 zugeordnete Arten\n  blueberry-academy / trade: 1\n  paldea", lauf.stdout)
            self.assertIn("violet · 1 zugeordnete Arten\n  blueberry-academy / trade: 1\n  kitakami", lauf.stdout)
            self.assertIn("#0246 Larvitar: 1 / 0", lauf.stdout)
            self.assertIn("#0371 Kindwurm: 0 / 1", lauf.stdout)
            for hinweis in ("Sammelkennung scarlet-violet", "ohne zuordenbare Nationaldexnummer", "mit trade_for",
                            "mit note_markup", "ungültige Editionsliste", "versions.json: violet-dlc"):
                self.assertIn(hinweis + ": 1", lauf.stdout)

            (ordner / "encounters.json").write_text("{}", encoding="utf-8")
            fehler = subprocess.run(befehl, capture_output=True, encoding="utf-8")
            self.assertEqual(fehler.returncode, 1)
            self.assertIn("encounters.json: erwartet wird eine JSON-Liste", fehler.stderr)


class Typen(unittest.TestCase):
    def test_generationen(self):
        self.assertNotIn(FEE, ch(5))
        self.assertNotIn(STAHL, ch(1))
        self.assertEqual(ch(5)[GEIST][STAHL], 0.5)      # bis Gen 5 resistiert Stahl gegen Geist
        self.assertEqual(ch(6)[GEIST][STAHL], 1.0)

    def test_doppeltyp_und_faehigkeit(self):
        d = typen.defense([DRACHE, FLUG], ch())
        self.assertEqual(d[EIS], 4.0)
        self.assertEqual(d[BODEN], 0.0)
        self.assertEqual(typen.defense([ELEKTRO], ch(), "levitate")[BODEN], 0.0)
        self.assertEqual(typen.defense([WASSER], ch(), "dry-skin")[FEUER], 0.625)

    def test_wirkung(self):
        self.assertEqual(typen.attack(EIS, [DRACHE, FLUG], ch()), 4.0)
        self.assertEqual(typen.super_effective(ELEKTRO, ch()), {WASSER})
        self.assertEqual(typen.label(0.25), "¼")


class Attacken(unittest.TestCase):
    MON = {"typen": [FEUER], "ang": 60, "spang": 120}

    def test_wertung(self):
        s, why = attacken.score({"staerke": 90, "genauigkeit": 100, "klasse": attacken.SPEZ, "typ": FEUER}, self.MON)
        self.assertEqual(s, 135.0)
        self.assertIn("Eigentyp-Bonus", why)
        s, why = attacken.score({"staerke": 90, "genauigkeit": 100, "klasse": attacken.PHYS, "typ": FEUER}, self.MON)
        self.assertEqual(s, 67.5)                        # nutzt den halb so hohen Angriff
        s, _ = attacken.score({"staerke": 150, "genauigkeit": 90, "klasse": attacken.SPEZ, "typ": NORMAL, "merkmale": ["recharge"]}, self.MON)
        self.assertEqual(s, 81.0)
        self.assertEqual(attacken.score({"staerke": None, "klasse": attacken.STATUS}, self.MON)[0], 0)
        s, why = attacken.score({"staerke": 250, "genauigkeit": 100, "klasse": attacken.SPEZ, "typ": NORMAL, "kennung": "explosion"}, self.MON)
        self.assertEqual(s, 75.0)
        self.assertIn("Anwender wird danach kampfunfähig", why)

    def test_anpassung_und_mehrfach(self):
        s, _ = attacken.score({"staerke": 25, "genauigkeit": 100, "klasse": attacken.SPEZ, "typ": FEUER, "mehrfach": [2, 5]},
                              dict(self.MON, faehigkeit="adaptability"))
        self.assertAlmostEqual(s, 25 * 3.1 * 2, places=1)

    def test_werte_im_spiel(self):
        move = {"typ": FEE, "staerke": 95, "ap": 15, "genauigkeit": 100, "prio": 0}
        # Eintrag: bis Spiel Nr. 10 (vor der Änderung) war die Attacke Normal mit 80 Stärke
        changes = [(10, NORMAL, 80, None, None, None)]
        self.assertEqual(attacken.in_game(move, changes, 5)["typ"], NORMAL)
        self.assertEqual(attacken.in_game(move, changes, 5)["staerke"], 80)
        self.assertEqual(attacken.in_game(move, changes, 12)["staerke"], 95)

    def test_moveset_mit_abdeckung(self):
        ranked = [(100, {"typ": FEUER, "n": 1}), (95, {"typ": FEUER, "n": 2}), (80, {"typ": ELEKTRO, "n": 3}), (70, {"typ": EIS, "n": 4})]
        got = [m["n"] for m, _ in attacken.moveset(ranked, {}, ch())]
        self.assertEqual(got[:3], [1, 4, 3])             # die zweite Feuer-Attacke rutscht nach hinten


def mon(i, name, types, werte=(80, 100, 80, 60, 80, 95), art=None):
    return {"id": i, "art": art or i, "name": name, "typen": types, "werte": list(werte), "summe": sum(werte)}


class Team(unittest.TestCase):
    def test_offene_schwaeche(self):
        ctx = team.Ctx(ch())
        ev = team.evaluate([mon(1, "A", [PFLANZE]), mon(2, "B", [PFLANZE])], ctx)
        self.assertIn(FEUER, ev["offen"])
        ev2 = team.evaluate([mon(1, "A", [PFLANZE]), mon(3, "C", [WASSER])], ctx)
        self.assertNotIn(FEUER, ev2["offen"])

    def test_vorschlag_und_suche(self):
        ctx = team.Ctx(ch())
        pool = [mon(i, f"P{i}", [t]) for i, t in enumerate(range(1, 19), start=1)]
        rows = team.suggest([pool[PFLANZE - 1]], pool, ctx, n=3)
        self.assertEqual(len(rows), 3)
        self.assertNotIn(PFLANZE, [r["id"] for r in rows])
        best = team.optimize(pool, ctx, fixed=[pool[0]], beam=5)
        self.assertTrue(best and len(best[0][1]) == 6)
        self.assertEqual(best[0][1][0]["id"], 1)
        self.assertEqual(len({m["art"] for m in best[0][1]}), 6)

    def test_gegner(self):
        ctx = team.Ctx(ch())
        rows = team.matchup([mon(1, "W", [WASSER]), mon(2, "P", [PFLANZE])], {"typen": [FEUER], "init": 200}, ctx)
        self.assertEqual(rows[0]["name"] if "name" in rows[0] else rows[0]["id"], 1)
        self.assertEqual(rows[0]["urteil"], "schicken")
        self.assertEqual(rows[1]["urteil"], "schonen")


class Version(unittest.TestCase):
    def test_neuigkeiten(self):
        from app import sources
        self.assertEqual(sources.NEUIGKEITEN[0][0], sources.VERSION)
        for v, datum, punkte in sources.NEUIGKEITEN:
            self.assertRegex(v, r"^\d+\.\d+\.\d+$")
            self.assertRegex(datum, r"^\d\d\.\d\d\.\d{4}$")
            self.assertTrue(punkte)


class TeamPlaetze(unittest.TestCase):
    def test_details_je_platz(self):
        from app import abfragen
        self.assertEqual(abfragen.slot_details({"25": {"level": 9}}, [25, 25, 6]), [{"level": 9}, {"level": 9}, {}])
        self.assertEqual(abfragen.slot_details([{"level": 9}], [25, 6]), [{"level": 9}, {}])
        self.assertEqual(abfragen.slot_details(None, [1]), [{}])

    def test_showdown_text(self):
        from app import paste
        txt = ("Flitzer (Garchomp) (F) @ Choice Scarf\r\nAbility: Rough Skin\nLevel: 50\nShiny: Yes\nTera Type: Fire\n"
               "EVs: 252 Atk / 4 SpD / 252 Spe\nJolly Nature\nIVs: 0 SpA\n- Earthquake\n- Outrage\n\n\n"
               "=== [gen9] Team ===\n\nPikachu\n- Thunderbolt\n- Quick Attack\n- Iron Tail\n- Volt Tackle\n- Surf\n")
        a, b = paste.parse(txt)
        self.assertEqual((a["spitzname"], a["name"], a["geschlecht"], a["item"]), ("Flitzer", "Garchomp", "F", "Choice Scarf"))
        self.assertEqual((a["faehigkeit"], a["level"], a["schillernd"], a["tera"], a["wesen"]), ("Rough Skin", 50, True, "Fire", "Jolly"))
        self.assertEqual(a["evs"], [0, 252, 0, 0, 4, 252])
        self.assertEqual(a["ivs"], [31, 31, 31, 0, 31, 31])
        self.assertEqual(len(b["attacken"]), 4)                  # höchstens vier Attacken
        self.assertEqual(paste.parse(paste.dump([a, b])), [a, b])  # Hin und zurück ohne Verlust
        self.assertEqual(paste.parse("Mr. Mime (M)\n- Psychic")[0]["name"], "Mr. Mime")
        self.assertEqual(paste.parse(""), [])

    def test_doppelkampf(self):
        from app import doppel
        ch = {"boden": {"feuer": 2.0, "flug": 0.0}}
        mv = lambda k, n, typ="normal", ziel=10, schaden=True: {"kennung": k, "name": n, "typ": typ, "ziel": ziel, "schaden": schaden}
        ms = [{"name": "A", "typen": ["drache"], "init": 102, "faehigkeit": None,
               "attacken": [mv("earthquake", "Erdbeben", "boden", 9), mv("protect", "Schutzschild", schaden=False)], "lernbar": {}},
              {"name": "B", "typen": ["feuer"], "init": 60, "faehigkeit": "intimidate", "faehigkeit_name": "Bedroher",
               "attacken": [mv("fake-out", "Mogelhieb")], "lernbar": {"helping-hand": "Rechte Hand"}},
              {"name": "C", "typen": ["wasser"], "init": 86, "faehigkeit": "levitate", "attacken": [], "lernbar": {}},
              {"name": "D", "typen": ["flug"], "init": 30, "faehigkeit": None, "attacken": [], "lernbar": {}}]
        r = doppel.evaluate(ms, ch, {"boden": "ground"})
        roles = {x["key"]: x for x in r["rollen"]}
        self.assertEqual(roles["schutz"]["wer"], [["A", "Schutzschild"]])
        self.assertEqual(roles["stoerer"]["wer"], [["B", "Mogelhieb, Bedroher"]])
        self.assertEqual(roles["hilfe"]["kann"], [["B", "Rechte Hand"]])
        self.assertEqual(r["flaeche"], [["A", "Erdbeben", True]])
        p = r["partner"][0]
        self.assertEqual(p["trifft"], [["B", 2.0]])
        self.assertEqual(sorted(n for n, _ in p["immun"]), ["C", "D"])       # Schwebe und Flug
        self.assertEqual(r["tempo"]["langsam"], ["B", "D"])
        self.assertTrue(0 < r["wertung"] <= 100)

    def test_einzelkampf(self):
        from app import einzel
        mv = lambda k, n, klasse=2, schaden=True: {"kennung": k, "name": n, "typ": "normal", "ziel": 10, "klasse": klasse, "schaden": schaden}
        ms = [{"name": "A", "typen": ["drache"], "init": 102, "faehigkeit": None, "lernbar": {"stealth-rock": "Tarnsteine"},
               "attacken": [mv("swords-dance", "Schwerttanz", 1, False), mv("earthquake", "Erdbeben")]},
              {"name": "B", "typen": ["wasser"], "init": 35, "faehigkeit": "regenerator", "faehigkeit_name": "Belebekraft", "lernbar": {},
               "attacken": [mv("scald", "Siedewasser", 3), mv("follow-me", "Spotlight", 1, False)]}]
        r = einzel.evaluate(ms)
        rollen = {x["key"]: x for x in r["rollen"]}
        self.assertEqual((rollen["fallen"]["wer"], rollen["fallen"]["kann"]), ([], [["A", "Tarnsteine"]]))
        self.assertEqual((rollen["aufbau"]["wer"], rollen["erholung"]["wer"]), ([["A", "Schwerttanz"]], [["B", "Belebekraft"]]))
        self.assertFalse({"umlenken", "schutz", "hilfe"} & set(rollen))
        self.assertEqual(r["angriff"], {"physisch": ["A"], "speziell": ["B"]})       # Status-Attacken zählen nicht
        self.assertEqual((r["tempo"]["schnell"], r["tempo"]["langsam"], r["tempo"]["rat"]), (["A"], ["B"], ""))
        self.assertEqual(r["wertung"], round((2 / 6 * 70 + 15 + 15) * 2 / 4))        # zwei von vier Mitgliedern
        # niemand schnell, kein Erstschlag: Hinweis; mit Erstschlag oder Bizarroraum nicht
        lahm = lambda *a: einzel.evaluate([dict(ms[1], attacken=list(a))])["tempo"]["rat"]
        self.assertIn("Erstschlag", lahm(mv("scald", "Siedewasser", 3)))
        self.assertEqual([lahm(mv("aqua-jet", "Wasserdüse")), lahm(mv("trick-room", "Bizarroraum", 1, False))], ["", ""])
        self.assertEqual((einzel.evaluate([])["wertung"], einzel.evaluate([])["tempo"]["rat"]), (0, ""))

    def test_team_details_extras(self):
        d = server._details([{"level": 50, "attacken": [1], "item": 264, "wesen": 16, "evs": [0, 252, 0, 0, 4, 252],
                              "ivs": [31] * 5, "geschlecht": "X", "spitzname": "  A   B ", "schillernd": "ja", "fremd": 1}], [445])
        self.assertEqual(d, [{"level": 50, "attacken": [1], "item": 264, "wesen": 16, "evs": [0, 252, 0, 0, 4, 252], "spitzname": "A B"}])

    def test_stark_gegen(self):
        from app import abfragen
        ch = {10: {12: 2, 11: 0.5}, 11: {10: 2, 12: 0.5}, 12: {11: 2, 10: 0.5}}     # Feuer, Wasser, Pflanze
        self.assertTrue(abfragen.strong_against([10], 12, ch))      # Feuer gegen Pflanze
        self.assertFalse(abfragen.strong_against([10], 11, ch))     # Feuer gegen Wasser
        self.assertFalse(abfragen.strong_against([12], 12, ch))

    def test_duell_doppeltyp(self):
        from app import abfragen
        # Wasser (11) / Gift (4) gegen Feuer (10) und Pflanze (12)
        ch = {10: {12: 2, 11: 0.5, 4: 1}, 11: {10: 2, 12: 0.5, 4: 1}, 12: {11: 2, 10: 0.5, 4: 0.5}, 4: {12: 2, 4: 0.5}}
        self.assertEqual(abfragen.duel([11, 4], 10, ch), (2, 0.5, 2))      # klar stark
        self.assertEqual(abfragen.duel([11, 4], 12, ch), (2, 1.0, 1))      # stark: Pflanze trifft ×2 · ×½
        self.assertTrue(abfragen.strong_against([11, 4], 12, ch))
        self.assertFalse(abfragen.strong_against([11, 4], 12, ch, clear=True))
        self.assertEqual(abfragen.duel([12], 10, ch)[2], -1)               # Pflanze gegen Feuer: schwer


class Leser(unittest.TestCase):
    def test_pkhex_begegnungen(self):
        import struct
        # ein Gebiet: Ort 4, Art 0, zwei Plätze (Bidiza Lv 2–4, Alpha-Bidiza Lv 17–19)
        area = bytes([1, 4, 0, 2]) + struct.pack("<HBBBBBB", 399, 0, 0, 2, 4, 0, 0) + struct.pack("<HBBBBBB", 399, 0, 1, 17, 19, 0, 3)
        data = b"la" + struct.pack("<H", 1) + struct.pack("<II", 12, 12 + len(area)) + area
        self.assertEqual(abruf.pkhex_areas(data), [([4], 0, [(399, 0, 2, 4, 0), (399, 0, 17, 19, 1)])])

    def test_pkhex_begegnungen_sv_za(self):
        import sqlite3
        import struct
        # Karmesin/Purpur: Ort 5 mit Pamo Lv 2–8; Ort 6 mit Herkunft 5 (Doppel aus dem Nachbargebiet) fällt weg
        own = bytes([5, 0, 0, 0]) + struct.pack("<HBBBBBB", 921, 0, 0, 2, 8, 0xF, 0xF)
        cross = bytes([6, 0, 5, 0]) + struct.pack("<HBBBBBB", 921, 0, 0, 2, 8, 0xF, 0xF)
        sv = b"sv" + struct.pack("<H", 2) + struct.pack("<III", 16, 16 + len(own), 16 + len(own) + len(cross)) + own + cross
        self.assertEqual(importer.pkhex_areas(sv), [([5], 0, [(921, 0, 2, 8, 0)])])
        # Legenden: Z-A (BinLinker16): Ort 300 mit Flabébé Lv 5–8 und Alpha Lv 15–16
        area = struct.pack("<HH", 300, 0) + struct.pack("<HBBBBBB", 669, 0, 0, 5, 8, 0, 0) + struct.pack("<HBBBBBB", 669, 0, 0, 15, 16, 1, 0)
        za = b"za" + struct.pack("<H", 1) + struct.pack("<HH", 8, 8 + len(area)) + area
        self.assertEqual(importer.pkhex_areas(za), [([300], 0, [(669, 0, 5, 8, 0), (669, 0, 15, 16, 2)])])
        self.assertEqual(importer.pkhex_areas(b""), [])
        # Erweiterungen bekommen die Fundorte des Hauptspiels; Orte ab 30000 aus der zweiten Namensliste
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE pokemon (id INTEGER, species_id INTEGER, is_default INTEGER)")
        con.executemany("INSERT INTO pokemon VALUES (?, ?, 1)", [(921, 921), (669, 669)])
        orte = "\n".join(["Ort"] * 5 + ["Zone A"])
        n = importer._derive_fundort(con, {"scarlet-violet": {"begegnungen": sv, "orte": orte,
                                                              "fest": "new(SV) { Species = 0921, Level = 05, Location = 30002 },"},
                                           "legends-za": {"begegnungen": za, "orte": "", "orte3": "\n\nStadt B",
                                                          "fest": "new(0669,0,05,128) { Location = 30002 },"}})
        self.assertEqual(n, 2 * 3 + 3 * 2)
        rows = con.execute("SELECT spiel, gebiet, art FROM fundort WHERE form = 921 ORDER BY spiel, art").fetchall()
        self.assertEqual(rows, [("scarlet-violet", "Zone A", 0), ("scarlet-violet", "Ort 30002", importer.FEST),
                                ("the-indigo-disk", "Zone A", 0), ("the-indigo-disk", "Ort 30002", importer.FEST),
                                ("the-teal-mask", "Zone A", 0), ("the-teal-mask", "Ort 30002", importer.FEST)])
        self.assertEqual(con.execute("SELECT DISTINCT gebiet, spiel FROM fundort WHERE form = 669 ORDER BY spiel, art").fetchall(),
                         [("Ort 300", "legends-za"), ("Stadt B", "legends-za"), ("Ort 300", "mega-dimension"), ("Stadt B", "mega-dimension")])
        con.close()

    def test_pkhex_feste_begegnungen(self):
        src = """
        new(722,000,05,M,M) { Location = 006, FixedBall = Ball.LAPoke }, // erfunden
        new(SV) { Species = 0978, Level = 45, Location = 040, Form = 2, IVs = new(30,30,30,30,30,30) },
        new(SV) { Species = 0001, Level = 5 },
        """
        self.assertEqual(importer.pkhex_static(src), [(722, 0, 5, 6), (978, 2, 45, 40)])

    def test_spawnpunkte(self):
        import sqlite3
        from app import abfragen
        cells = importer.spawn_cells({"Any Time/All Weather": {"Bidoof": 3, "AlphaBidoof": 1, " None": 5}})
        self.assertEqual(len(cells), 36)
        self.assertEqual(cells[("Night", "Rain")], {"Bidoof": 75.0, "AlphaBidoof": 25.0})
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE pokemon (id INTEGER, species_id INTEGER, is_default INTEGER)")
        con.executemany("INSERT INTO pokemon VALUES (?, ?, 1)", [(399, 399), (58, 58), (10229, 58)])
        con.execute("CREATE TABLE pokemon_forms (pokemon_id INTEGER, form_order INTEGER)")
        con.executemany("INSERT INTO pokemon_forms VALUES (?, ?)", [(399, 1), (58, 1), (10229, 2)])
        con.execute("CREATE TABLE pokemon_species (id INTEGER, identifier TEXT)")
        con.executemany("INSERT INTO pokemon_species VALUES (?, ?)", [(399, "bidoof"), (58, "growlithe")])
        punkte = json.dumps({"0": {"coords": [100.0, 5.0, 200.0], "icon": "x/alpha.png", "name": "a"},
                             "1": {"coords": [300.0, 5.0, 400.0], "icon": "x/pokeball.png", "name": "b"}})
        plaetze = json.dumps({"a": {"Night/All Weather": {"Growlithe-1": 1}},
                              "b": {"Any Time/All Weather": {"Bidoof": 1, "AlphaBidoof": 0}}})
        n = importer._derive_spawn(con, {"legends-arceus": {"karte": {"gebiet": "Gebiet A", "punkte": punkte, "plaetze": plaetze}}})
        self.assertEqual(n, 2)
        self.assertEqual(len(abruf.map_tiles()), 5 * (4 + 16 + 64))
        self.assertEqual(con.execute("SELECT COUNT(*) FROM spawnpunkt WHERE alpha = 1").fetchone()[0], 1)
        s = abfragen.spawn_summary(con, "legends-arceus", 10229)["Gebiet A"]
        self.assertEqual((s["zeit"], s["wetter"], s["punkte"], s["karte"]), ("Nacht 100 %", "jedes", 1, "karte"))
        self.assertEqual(abfragen.spawn_summary(con, "legends-arceus", 399)["Gebiet A"]["zeit"], "immer")
        self.assertEqual(abfragen._cond_text({"Dawn": 20, "Day": 20, "Dusk": 20, "Night": 80}, importer.ZEITEN, abfragen.ZEIT_DE, "immer"),
                         "Nacht 80 %, sonst 20 %")

    def test_pkhex_fundorte(self):
        import sqlite3
        import struct
        from app import abfragen
        # Gebiet 7 mit Stellen 8 und 9: Bidiza Lv 2–4 (Alpha 17–19), Fukano Form 1 (Hisui) Lv 5–6
        slots = [(399, 0, 0, 2, 4), (399, 0, 1, 17, 19), (58, 1, 0, 5, 6)]
        area = bytes([3, 7, 8, 9, 0, len(slots)]) + b"".join(struct.pack("<HBBBBBB", s, f, a, lo, hi, 0, 0) for s, f, a, lo, hi in slots)
        data = b"la" + struct.pack("<H", 1) + struct.pack("<II", 12, 12 + len(area)) + area
        orte = "\n".join(["", "", "", "", "", "", "", "Gebiet A", "Stelle B", "Stelle C"])
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE pokemon (id INTEGER, species_id INTEGER, is_default INTEGER)")
        con.executemany("INSERT INTO pokemon VALUES (?, ?, 1)", [(399, 399), (58, 58), (10229, 58)])
        con.execute("CREATE TABLE pokemon_forms (pokemon_id INTEGER, form_order INTEGER)")
        con.executemany("INSERT INTO pokemon_forms VALUES (?, ?)", [(399, 1), (58, 1), (10229, 2)])
        self.assertEqual(importer._derive_fundort(con, {"legends-arceus": {"begegnungen": data, "orte": orte}}), 3)
        self.assertEqual([r[0] for r in con.execute("SELECT DISTINCT form FROM fundort ORDER BY form")], [399, 10229])
        g = {"kennung": "legends-arceus"}
        e = abfragen._enc_pkhex(con, g, 399)
        self.assertEqual(len(e), 1)
        self.assertEqual((e[0]["ort"], e[0]["methode"], e[0]["level"], e[0]["alpha"]), ("Gebiet A", "frei", "2–4", "17–19"))
        self.assertEqual([x["name"] for x in e[0]["stellen"]], ["Stelle B", "Stelle C"])
        self.assertEqual(abfragen._enc_pkhex(con, g, 25), [])                 # Spiel mit Daten, Pokémon ohne Fundort
        self.assertIsNone(abfragen._enc_pkhex(con, {"kennung": "x"}, 399))    # Spiel ohne Daten: PokéAPI

    def test_fangchance(self):
        from app import abfragen
        self.assertLess(abfragen.catch_chance(255, gen=9), 100.0)             # volle KP: a = 85, kein sicherer Fang
        self.assertEqual(abfragen.catch_chance(255, hp_share=0, gen=9), 100.0)  # 1 KP: a = 255
        self.assertEqual(abfragen.catch_chance(3, gen=2), round(100 * 1 / 255, 1))   # bis Generation 2 Richtwert a/255
        low = abfragen.catch_chance(3, gen=9)
        self.assertTrue(1 < low < 2)                                          # Rüttelproben: gut 1,5 %, nicht 0,4 %
        self.assertGreater(abfragen.catch_chance(45, 2, gen=9), abfragen.catch_chance(45, 1, gen=9))
        # 0.57.0: Generation 5 hat drei Proben mit dem Exponenten 0,25, ab Generation 6 vier mit 0,1875: beide (a/255)^0,75.
        # Vorher stand hier „Generation 5 liegt über Generation 6“ und hielt den Fehler fest (20,3 % statt 11,9 %).
        self.assertEqual(abfragen.catch_chance(45, gen=5), 11.9)
        self.assertEqual(abfragen.catch_steps(45, gen=5)[2:], (int(65536 * (15 / 255) ** 0.25), 3))
        self.assertEqual(abfragen.catch_steps(45, gen=6)[2:], (int(65536 * (15 / 255) ** 0.1875), 4))
        # Referenzwerte Generation 5: (Fangrate, Ball, KP-Anteil, Status) → %; von Hand aus b = ⌊65536 · (a/255)^0,25⌋, (b/65536)³
        for (rate, ball, hp, st), want in {(3, 1, 1.0, 1.0): 1.6, (45, 1, 1.0, 1.0): 11.9, (45, 1, 0, 1.0): 27.2, (45, 1.5, 0, 2.5): 73.4,
                                           (45, 2, 0, 1.5): 62.1, (120, 1, 1.0, 1.0): 24.9, (190, 1, 1.0, 1.5): 47.7, (255, 1, 1.0, 1.0): 43.9,
                                           (255, 1, 0.5, 1.0): 73.8, (75, 2, 0.5, 2.5): 98.5, (3, 2, 0, 2.5): 11.9, (25, 1, 0, 2.5): 34.8}.items():
            a = (3 - 2 * hp) / 3 * rate * ball * st
            self.assertEqual(want, round(100 * (int(65536 * (a / 255) ** 0.25) / 65536) ** 3, 1), (rate, ball, hp, st))
            self.assertEqual(abfragen.catch_chance(rate, ball, hp, st, gen=5), want, (rate, ball, hp, st))
            self.assertAlmostEqual(want, 100 * (a / 255) ** 0.75, delta=0.06)      # insgesamt (a/255)^0,75
            self.assertEqual(abfragen.catch_chance(rate, ball, hp, st, gen=6), abfragen.catch_chance(rate, ball, hp, st, gen=9))
            self.assertAlmostEqual(abfragen.catch_chance(rate, ball, hp, st, gen=6), want, delta=0.06)
        # Generation 3 und 4: ganzzahlige Wurzeln wie im Spiel. a = 1: 16711680 → 4088 → 63, b = 16643; a = 15: b = 32767
        self.assertEqual((abfragen.catch_b_gen34(1), abfragen.catch_b_gen34(15), abfragen.catch_b_gen34(254)), (16643, 32767, 65535))
        self.assertEqual((abfragen.catch_chance(3, gen=4), abfragen.catch_chance(45, gen=3), abfragen.catch_chance(45, gen=4)), (0.4, 6.2, 6.2))
        self.assertEqual(abfragen.catch_table(45, 4)[0]["b"]["voll"], 32767)
        self.assertEqual(abfragen.catch_table(45, 2)[0]["b"]["voll"], None)           # Richtwert ohne Probe
        t = abfragen.catch_table(45, 9)
        self.assertEqual([x["ball"] for x in t], ["Pokéball", "Superball", "Hyperball"])
        self.assertEqual([x["faktor"] for x in t], [1, 1.5, 2])                    # für den Rechenweg im Tooltip
        self.assertEqual(t[1]["schlaf"], 73.4)                                   # Fangrate 45, Superball, 1 KP, Schlaf: b = 60654, vier Proben
        self.assertTrue(all(x["voll"] <= x["rot"] <= x["status"] <= x["schlaf"] for x in t))
        # 0.48.9: weitere Bälle je Spiel (erfundenes Pokémon: Wasser, Initiative 110, 250 kg)
        mon = {"art": 9999, "typen": [11], "werte": [50, 50, 50, 50, 50, 110]}
        rows = {n: (f, plus) for n, f, plus in abfragen.ball_rows(9, {"Netzball", "Turboball", "Schwerball", "Flottball", "Mondball"}, mon, 250)}
        self.assertEqual(rows["Netzball (Wasser oder Käfer)"], (3.5, 0))
        self.assertEqual(rows["Turboball (Initiative ab 100)"], (4, 0))
        self.assertEqual(rows["Schwerball (250 kg: Fangrate +20)"], (1, 20))
        self.assertNotIn("Mondball (entwickelt sich mit Mondstein)", rows)
        self.assertEqual(abfragen.ball_rows(4, {"Flottball", "Netzball"}, {"typen": [10], "werte": [0] * 6}), [("Flottball (erste Runde)", 4, 0)])
        t = abfragen.catch_table(45, 9, extra=[("Schwerball", 1, 20)])
        self.assertEqual(t[-1]["voll"], abfragen.catch_chance(65, 1, gen=9))
        # 0.57.0: eine einzige Tabelle für die Bälle aus Hisui, der Server liefert sie (meta: hisui_baelle)
        self.assertFalse(hasattr(abfragen, "BALLS_HISUI"))
        h = {b[0]: b for b in abfragen.HISUI_BALLS}
        self.assertEqual((h["Hyperball"][1], h["Tonnenball"][2], h["Düsenball"][2], h["Zentnerball"][1], h["Urball"][1]), (2.25, 2.75, 2.75, 1.75, 0))
        self.assertTrue(all(len(b) == 5 for b in abfragen.HISUI_BALLS))
        js = oberflaeche_js()
        self.assertNotIn("BALL_HISUI", js)                                       # keine eigene Tabelle in der Oberfläche
        self.assertIn("hisui_baelle", js)
        for name in ("Zentnerball", "Tonnenball", "Flügelball", "Düsenball", "Federball"):
            self.assertNotRegex(js, r'"%s": ?\[' % name)
        self.assertEqual((abfragen.sleep_factor(4), abfragen.sleep_factor(5)), (2, 2.5))

    def test_0_56_2_trainer_ohne_kategorien_neu(self):
        """Eine Trainerdatei von vor 0.48.6 nennt ihre Kategorien nicht: Sie gilt nicht als aktuell, der Abgleich fragt neu
        (sonst fehlten die Trainer aus Hisui bis zu sieben Tage)."""
        from app import abruf, pokewiki
        team = [{"name": "Rocko", "spiele": ["red-blue"], "team": [{"nr": 74}]}]
        for extra, calls_expected in (({}, True), ({"kategorien": sorted(pokewiki.TRAINER_CATS)}, False)):
            old = dict({"am": abruf._iso(abruf.now()), "teams": team}, **extra)
            calls = []

            def fake(self_, u, raw=False, absent=(), data=None):
                calls.append(u)
                return None
            with mock.patch.object(abruf.store, "load_json", lambda *a, **k: old), mock.patch.object(abruf.store, "save_json", lambda *a, **k: None), \
                    mock.patch.object(abruf._Source, "get", fake):
                got = abruf._trainer({"sources": {}, "rest": {}}, lambda *a: None, abruf.now())
            self.assertEqual(bool(calls), calls_expected)
            self.assertEqual(got["teams"], team)     # ohne Antwort gilt der letzte Lauf

    def test_0_56_1_keine_unendlichen_zahlen(self):
        self.assertRaises(ValueError, json.loads, '{"gewichte": {"tempo": Infinity}}', parse_constant=server._no_constant)
        self.assertRaises(ValueError, json.loads, '{"x": NaN}', parse_constant=server._no_constant)
        self.assertEqual(json.loads('{"x": 1.5}', parse_constant=server._no_constant), {"x": 1.5})

    def test_0_56_alola_inseln(self):
        """Alola: je Insel eine Bildkarte in der Vorlage (erfundene Flächen); Pfeile zur Nachbarinsel fallen weg, der
        Punkt liegt im Schwerpunkt der Fläche bzw. bei Knick an der nächsten Ecke."""
        from app import pokearth
        wt = """{| class="x"
| {{#tag:imagemap|{{Fileexist|USUM-Map Mele-Mele {{PAGENAME}}.png|Datei:USUM-Map Mele-Mele {{PAGENAME}}.png|Datei:USUM-Map Mele-Mele.png}}
poly 10 10 30 10 30 30 10 30 [[Hauholi City]]
poly 0 0 100 0 100 10 10 10 10 100 0 100 [[Route 1 (Alola)]]
rect 200 200 220 220 [[Akala]]
desc none
}}
| {{#tag:imagemap|Datei:USUM-Global-Map Mele-Mele.png{{!}}270px
rect 1 1 5 5 [[Mele-Mele]]
}}
| {{#tag:imagemap|{{Fileexist|USUM-Map Akala {{PAGENAME}}.png|Datei:USUM-Map Akala {{PAGENAME}}.png|Datei:USUM-Map Akala.png}}
rect 50 60 70 80 [[Konikoni City]]
}}"""
        maps = pokearth.pw_imagemaps(wt)
        self.assertEqual(sorted(maps), ["USUM-Global-Map Mele-Mele.png", "USUM-Map Akala.png", "USUM-Map Mele-Mele.png"])
        isl = pokearth.pw_islands(wt, "alola")
        self.assertEqual([(k, [o["name"] for o in orte]) for k, _, _, orte in isl],
                         [("mele-mele", ["Hauholi City", "Route 1"]), ("akala", ["Konikoni City"])])
        city, route = isl[0][3]
        self.assertEqual((city["cx"], city["cy"]), (20, 20))
        self.assertTrue(route["cx"] in (0, 10, 100) and route["cy"] in (0, 10, 100))    # Winkel: Ecke statt Mitte im Leeren
        m = pokearth.parse(pokearth.pw_map(isl[0][3], ("https://www.pokewiki.de/images/a/b/USUM-Map_Mele-Mele.png", 270, 270)),
                           "alola", ("mele-mele", "Mele-Mele"))
        self.assertEqual((m["slug"], m["titel"], m["bilder"][0][5]), ("se-alola-mele-mele", "Alola: Mele-Mele (PokéWiki)", "se/alola-mele-mele.png"))

    def test_0_55_sammelobjekte(self):
        """Sammelobjekte: Gruppe „Sammelobjekte“ und Icognito zählen, Haken wie auf der Karte (Map Genie mg:Id, Spieldaten Art:x:z)."""
        from app import abfragen
        karte = {"gruppen": [{"titel": "Sammelobjekte", "kategorien": [{"id": 7, "titel": "Geisterlichter", "en": "Wisp"}]},
                             {"titel": "Besondere Pokémon", "kategorien": [{"id": "o:icognito", "titel": "Icognito", "en": ""},
                                                                           {"id": 9, "titel": "Alpha-Pokémon", "en": "Alpha Pokemon"}]},
                             {"titel": "Orte", "kategorien": [{"id": 1, "titel": "Lager", "en": "Camp"}]}],
                 "punkte": [{"c": 7, "id": 101}, {"c": 7, "id": 102, "o": {"k": "welt", "art": "irrlicht", "x": 2.5, "z": -3.5}},
                            {"c": 7, "id": 103}, {"c": "o:icognito", "o": {"k": "welt", "art": "icognito", "x": 10.4, "z": 20.6}},
                            {"c": 9, "id": 104}, {"c": 1, "id": 105}]}
        self.assertEqual(abfragen.point_key(karte["punkte"][3], "la"), ("welt", "icognito:10:21"))
        self.assertEqual(abfragen.point_key({"o": {"k": "w", "art": "a", "x": 2.5, "z": -3.5}}, "la"), ("w", "a:3:-3"))   # wie Math.round
        got = {"mg-la": ["mg:101"], "welt": ["irrlicht:3:-3", "icognito:10:21"]}
        r = abfragen.collectibles({"spiel": "legends-arceus", "karten": [{"slug": "la", "titel": "Hisui"}]}, lambda m: karte, got)
        self.assertEqual([(x["titel"], x["gefunden"], x["n"]) for x in r["sachen"]], [("Geisterlichter", 2, 3), ("Icognito", 1, 1)])
        self.assertEqual(r["sachen"][0]["karten"], [{"slug": "la", "karte": "Hisui", "kat": 7, "n": 3, "gefunden": 2}])

    def test_0_54_begegnungsarten(self):
        from app import abfragen
        self.assertIn("Geschenk", abfragen.FIXED_METHODS)
        self.assertNotIn("Inselscan", abfragen.FIXED_METHODS)
        self.assertEqual(abfragen.WAYS[0], "jetzt")
        self.assertTrue(set(abfragen.WAYS) >= {"wild", "edition", "zucht", "unklar"})

    def test_0_53_kartencache_und_tms(self):
        import tempfile
        from unittest import mock
        from app import abfragen, server
        calls = []
        def fake(m, spiel, am):
            calls.append(m["slug"])
            return {"punkte": [{"name": "TM27 Rückkehr", "id": 5}, {"name": "Beere"}]}
        with tempfile.TemporaryDirectory() as tmp, im_paket(abfragen, "mg_map", fake), \
                mock.patch.object(server.db, "data_dir", lambda: tmp):
            m = {"slug": "welt", "id": 1, "titel": "Welt"}
            b1 = server._map_body(m, "x-y", "2026-11-12")
            server._MAPBODY.clear()
            b2 = server._map_body(m, "x-y", "2026-11-12")                 # aus der Datei, ohne neu zu rechnen
            self.assertEqual((b1, calls), (b2, ["welt"]))
            server._MAPBODY.clear()
            server._map_body(m, "x-y", "2026-11-13")                      # neuer Stand: neu rechnen
            self.assertEqual(calls, ["welt", "welt"])
            places = abfragen.tm_places({"spiel": "x-y", "am": "a", "karten": [m]}, lambda k: json.loads(server._map_body(k, "x-y", "a")))
            self.assertEqual(places, {"TM27": [{"karte": "welt", "titel": "Welt", "id": 5, "name": "TM27 Rückkehr"}]})
        server._MAPBODY.clear()

    def test_0_51_shiny_sperren(self):
        from app import shiny
        text = """===Intentionally unobtainable Shiny Pokémon===
{| class="roundy"
|-
! Pokémon
|- style="background:#fff"
| {{MSP/HOME|0144 s|Articuno}}
| {{p|Articuno}}
| {{yes}}<br>{{gameabbrev1|RGBY}} || ~ || {{yes}}<br>{{gameabbrev4|Pt}} || ~ || ~ || ~ || {{yes}}<br>{{gameabbrev8|CT}} || {{no}}
|- style="background:#fff"
| {{MSP/HOME|0144G s|Articuno}}
| {{p|Articuno}}<br><small>Galarian Form</small>
| colspan=6 style="background:#999" |  || ~ || {{no}}
|}"""
        rows = shiny.parse(text)
        self.assertEqual([(r["name"], r["form"]) for r in rows], [("Articuno", ""), ("Articuno", "galarian form")])
        forms = {"articuno": (144, "articuno", 1), "articuno-galar": (10169, "articuno", 0)}
        games = {"red-blue": 1, "gold-silver": 2, "platinum": 4, "diamond-pearl": 4, "sword-shield": 8, "the-crown-tundra": 8,
                 "scarlet-violet": 9}
        lk = shiny.locks(rows, forms, games)
        self.assertEqual(lk[("red-blue", 144)], "tausch")          # Generation I: erst in Gen. II sichtbar
        self.assertEqual(lk[("gold-silver", 144)], "tausch")      # dort nicht zu fangen, nur aus Rot/Blau/Gelb
        self.assertNotIn(("platinum", 144), lk)
        self.assertEqual(lk[("diamond-pearl", 144)], "tausch")     # Generation genannt, Spiel nicht
        self.assertEqual((lk[("sword-shield", 144)], lk[("scarlet-violet", 144)]), ("tausch", "nie"))
        self.assertNotIn(("the-crown-tundra", 144), lk)
        self.assertEqual((lk[("sword-shield", 10169)], lk[("scarlet-violet", 10169)]), ("tausch", "nie"))

    def test_0_50_fangen_legenden_arceus(self):
        from app import abfragen, importer
        # a = 0,75 × 255 + 30 × (0 + 1/3 × 0,75 × 2) = 206,25; b = 65535 × (1 − √(1 − a/255)); zwei Proben
        a = 0.75 * 255 + 30 * (1 / 3 * 0.75 * 2)
        b = 65535 * (1 - (1 - a / 255) ** 0.5)
        self.assertEqual(abfragen.catch_chance_la(255), round(100 * (1 - (1 - b / 65536) ** 2), 1))
        self.assertEqual(abfragen.catch_chance_la(3, rank=-5), 0.0)                     # a unter 0: kein Fang
        self.assertGreater(abfragen.catch_chance_la(45, 2.75, back=1.75), abfragen.catch_chance_la(45, 2.75))
        self.assertEqual((abfragen.rank_la(5), abfragen.rank_la(65, player=3), abfragen.rank_la(65, True, 3)), (0, -3, -5))
        e = bytearray(importer.LA_PERSONAL_SIZE * 3)                                     # erfundene Einträge
        e[importer.LA_PERSONAL_SIZE + 8], e[importer.LA_PERSONAL_SIZE + 0x21] = 190, 0x40
        e[2 * importer.LA_PERSONAL_SIZE + 8] = 45                                         # nicht im Spiel
        self.assertEqual(importer.pkhex_catch_la(bytes(e)), {1: 190})

    def test_tm_und_extras(self):
        from app import abfragen
        self.assertEqual(abfragen.machine_label("tm12"), "TM12")
        self.assertEqual(abfragen.machine_label("tm68", 3), "TM068")
        self.assertEqual(abfragen.machine_label("hm03"), "VM03")
        self.assertEqual(abfragen.machine_label("tr05"), "TP05")
        self.assertEqual(abfragen.machine_label("potion"), "")
        self.assertEqual(abruf.file_kind(b"\x89PNG\r\n\x1a\nxx"), ".png")
        self.assertEqual(abruf.file_kind(b"GIF89a"), ".gif")
        self.assertEqual(abruf.file_kind(b"\xff\xfb\x90"), ".mp3")     # die Rufe der PokéAPI heißen .ogg, sind aber MP3
        self.assertEqual(abruf.file_kind(b"OggS\x00"), ".ogg")
        self.assertIsNone(abruf.file_kind(b"<html>"))

    def test_items(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        csvs = {
            "items": "id,identifier,category_id,cost,fling_power,fling_effect_id\n1,master-ball,34,0,,\n4,poke-ball,34,200,,\n"
                     "2220,lapoke-ball,34,0,,\n9,old-thing,23,0,,\n",
            "item_names": "item_id,local_language_id,name\n1,6,Meisterball\n4,6,Pokéball\n4,9,Poké Ball\n2220,6,Pokéball\n9,9,Old\n",
            "item_categories": "id,pocket_id,identifier\n34,3,standard-balls\n23,8,unused\n",
            "item_flavor_text": "item_id,version_group_id,language_id,flavor_text\n1,1,9,The best\n1,2,6,Der beste\n1,3,9,Best ever\n",
            "item_prose": "item_id,local_language_id,short_effect,effect\n4,9,Catches.,Catches a lot.\n",
            "item_game_indices": "item_id,generation_id,game_index\n1,1,1\n1,9,1\n4,1,4\n2220,8,1\n",
            "version_groups": "id,identifier,generation_id,order\n1,a,1,1\n2,b,1,2\n3,c,2,3\n",
        }
        for n, t in csvs.items():
            importer.import_csv(con, n, t)
        con.execute("CREATE TABLE spiel (id INTEGER, kennung TEXT, name TEXT, gen INTEGER, reihenfolge INTEGER)")
        con.executemany("INSERT INTO spiel VALUES (?, ?, ?, ?, ?)", [(1, "a", "A", 1, 1), (2, "b", "B", 1, 2), (3, "c", "C", 2, 3)])
        self.assertEqual(importer._derive_item(con), 3)                       # ohne das ungenutzte Item
        rows = {r[0]: r for r in con.execute("SELECT kennung, name, tasche, text, sprache, gens, spiele FROM item")}
        self.assertEqual(rows["master-ball"][1:5], ("Meisterball", "Bälle", "Der beste", "de"))   # Deutsch vor neuerem Englisch
        self.assertEqual(json.loads(rows["master-ball"][6]), [1, 2, 3])
        self.assertEqual(rows["poke-ball"][3:5], ("Catches.", "en"))
        self.assertEqual(rows["lapoke-ball"][1], "Pokéball (Hisui)")

    def test_pokewiki(self):
        from app import pokewiki
        wt_move = ("{{Infobox Attacke\n|Typ=Normal\n|Stärke=40 (ab Gen. 7)\n|Bildunterschrift=[[Krokel]] setzt [[Tackle|es]] ein.\n"
                   "|PLStärke=40\n|PLStärkeKraft=50\n|PLStärkeTempo=30\n|PLGenauigkeit=100&nbsp;%\n|PLAP=30\n}}\nText")
        wt_mon = ("{{Getragene Items\n|Spiele1={{sk|PLA}}\n|Item1={{item|Sinelbeere|sp=PLA}}<br />{{item|Meistersamen|sp=PLA}}"
                  "{{Anmerkung|Nur Elite-Pokémon}}\n|Prozent1=35&nbsp;%<br />10&nbsp;%{{Anmerkung|Nur Elite-Pokémon}}\n"
                  "|Spiele2={{sk|SW|SH}}\n|Item2={{item|Tsitrubeere}}\n|Prozent2=5&nbsp;%\n}}")
        answer = json.dumps({"batchcomplete": True, "query": {
            "normalized": [{"from": "tackle", "to": "Tackle"}], "redirects": [{"from": "Bidiza (Pokémon)", "to": "Bidiza"}],
            "pages": [{"title": "Tackle", "revisions": [{"slots": {"main": {"content": wt_move}}}]},
                      {"title": "Bidiza", "revisions": [{"slots": {"main": {"content": wt_mon}}}]},
                      {"title": "Fehlt", "missing": True}]}})
        got = pokewiki.pages(answer)
        self.assertEqual(sorted(got), ["Bidiza (Pokémon)", "tackle"])
        self.assertEqual(pokewiki.la_move(got["tackle"]), {"staerke": 40, "kraft": 50, "tempo": 30, "genauigkeit": 100, "ap": 30})
        self.assertIsNone(pokewiki.la_move("{{Infobox Attacke\n|Stärke=40\n}}"))
        self.assertEqual(pokewiki.held_items(got["Bidiza (Pokémon)"]), [
            {"spiel": "legends-arceus", "item": "Sinelbeere", "prozent": "35 %", "elite": False},
            {"spiel": "legends-arceus", "item": "Meistersamen", "prozent": "10 %", "elite": True}])
        with self.assertRaises(ValueError):
            pokewiki.pages(json.dumps({"error": {"code": "x", "info": "kaputt"}}))
        self.assertIn("titles=Tackle%7CDonnerblitz", pokewiki.batch_url(["Tackle", "Donnerblitz"], True))

    def test_pokopia_items_de_abruf(self):
        """0.99.42: Item-Liste je Lauf, Itemseiten nur neue (voll nach WIKI_TEXT_TAGE); Sperre: der letzte Stand gilt."""
        from datetime import datetime, timezone
        from app import pokewiki, store

        def seite(de, en):
            return {"title": de, "revisions": [{"slots": {"main": {"content": f"{{{{Item Infobox\n|Name_de={de}\n|Name_en={en}\n}}}}"}}}]}

        class Quelle:
            stopped = False

            def __init__(self, liste):
                self.urls, self.liste = [], liste

            def get(self, url, absent=()):
                self.urls.append(url)
                if "Item-Liste" in url:
                    return json.dumps({"query": {"pages": [{"title": pokewiki.POKOPIA_ITEMLISTE, "revisions": [{"slots": {"main": {
                        "content": "".join(f"{{{{Gallery/Box|x.png|[[{t}]]}}}}" for t in self.liste)}}}]}]}})
                return json.dumps({"query": {"pages": [seite("Lagerkiste", "Storage box"), seite("Honig", "Honey"),
                                                       {"title": "Apfelkuchen", "revisions": [{"slots": {"main": {"content": "{{Item Infobox\n|Name_de=Apfelkuchen\n}}"}}}]}]}})

        gespeichert = {}
        at = datetime(2026, 12, 8, tzinfo=timezone.utc)
        with mock.patch.object(store, "load_json", lambda name, default=None: gespeichert.get(name, default)), \
             mock.patch.object(store, "save_json", lambda name, v: gespeichert.__setitem__(name, json.loads(json.dumps(v)))):
            q = Quelle(["Lagerkiste", "Honig", "Apfelkuchen"])
            got = abruf._pokopia_items_de(q, lambda s: None, at)
            self.assertEqual(sorted(got), ["Honig", "Lagerkiste"])
            self.assertEqual(gespeichert["pokewiki_pokopia.json"]["ohne"], ["Apfelkuchen"])
            self.assertEqual(len(q.urls), 2)
            q = Quelle(["Lagerkiste", "Honig", "Apfelkuchen"])         # nichts Neues: nur die Liste
            self.assertEqual(sorted(abruf._pokopia_items_de(q, lambda s: None, at)), ["Honig", "Lagerkiste"])
            self.assertEqual(len(q.urls), 1)
            q = Quelle(["Lagerkiste", "Honig", "Apfelkuchen"])
            q.stopped = True                                            # Sperre: der letzte Stand
            self.assertEqual(sorted(abruf._pokopia_items_de(q, lambda s: None, at)), ["Honig", "Lagerkiste"])
            self.assertEqual(q.urls, [])

    def test_pokewiki_in_der_datenbank(self):
        import sqlite3
        from types import SimpleNamespace
        from app import abfragen
        con = sqlite3.connect(":memory:")
        importer.import_csv(con, "pokemon_species_names", "pokemon_species_id,local_language_id,name\n399,6,Bidiza\n399,9,Bidoof\n")
        con.execute("CREATE TABLE attacke (id INTEGER, name TEXT)")
        con.execute("INSERT INTO attacke VALUES (33, 'Tackle')")
        con.execute("CREATE TABLE item (id INTEGER, name TEXT)")
        con.execute("INSERT INTO item VALUES (155, 'Sinelbeere')")
        wiki = {"attacken": {"legends-arceus": {"Tackle": {"staerke": 40, "kraft": 50, "tempo": 30, "genauigkeit": 100, "ap": 30},
                                                "Gibtsnicht": {"staerke": 1}}},
                "items": {"legends-arceus": {"Bidiza": [{"item": "Sinelbeere", "prozent": "35 %", "elite": False},
                                                        {"item": "Meistersamen", "prozent": "10 %", "elite": True}]}}}
        self.assertEqual(importer._derive_wiki(con, wiki), (1, 2))
        self.assertEqual(con.execute("SELECT item_id, elite FROM getragen ORDER BY item").fetchall(), [(None, 1), (155, 0)])
        D = SimpleNamespace(changes={}, game_moves={("legends-arceus", 33): {"staerke": 40, "kraft": 50, "tempo": 30,
                                                                              "genauigkeit": 100, "ap": 30}})
        m = {"id": 33, "typ": 1, "staerke": 40, "genauigkeit": 100, "ap": 35, "prio": 0}
        v = abfragen.move_view(D, m, {"kennung": "legends-arceus", "reihenfolge": 20})
        self.assertEqual((v["ap"], v["kraft"], v["tempo"], v["geaendert"]), (30, 50, 30, True))
        self.assertNotIn("kraft", abfragen.move_view(D, m, {"kennung": "scarlet-violet", "reihenfolge": 21}))
        con.close()

    def test_0_36_0_texte_je_spiel(self):
        from app import pokewiki
        wt = ("{{Pokédex-Einträge\n|typ1=Normal\n|diamond=Text D mit [[Link|Wort]].\n|pearl=Text P.\n|platinum=Text Pt.\n"
              "|sw=Text SW.\n|SW=Text Schwert.\n|SH=Text Schwert.\n|pla=Text LA{{Anmerkung|x}}.\n|neu=Unbekannt.\n}}\n"
              "{{Pokédex-Einträge/Spin-offs\n|go=Spin-off.\n}}\n"
              "{{Pokédex-Aufgaben\n|Exemplare gefangen/1/3/6/12/25|double1=1\n|Registrierte Formen/2/0/0/0/0\n}}")
        tx = pokewiki.dex_texts(wt)
        self.assertNotIn("typ1", tx)
        self.assertNotIn("go", tx)
        self.assertEqual(tx["diamond"], "Text D mit Wort.")
        self.assertEqual(tx["pla"], "Text LA.")
        per = pokewiki.per_game("pokemon", tx)
        self.assertEqual(per["diamond-pearl"], [("Diamant", "Text D mit Wort."), ("Perl", "Text P.")])
        self.assertEqual(per["black-white"], [("", "Text SW.")])                 # „sw“ ist Schwarz/Weiß, „SW“ Schwert
        self.assertEqual(per["sword-shield"], [("Schwert / Schild", "Text Schwert.")])     # gleicher Text zusammengefasst
        self.assertEqual(pokewiki.unknown_keys("pokemon", tx), ["neu"])
        self.assertEqual(pokewiki.research_tasks(wt), [
            {"aufgabe": "Exemplare gefangen", "stufen": ["1", "3", "6", "12", "25"], "doppelt": True},
            {"aufgabe": "Registrierte Formen", "stufen": ["2", "0", "0", "0", "0"], "doppelt": False}])
        # Attacken: das genaueste Kürzel gewinnt (gen3 gilt für alle Spiele der Generation, frbg nur für Feuerrot/Blattgrün)
        mv = pokewiki.move_texts("{{Atk-Beschreibung\n|gen3=Alt.\n|frbg=FRBG.\n|pmd=Dungeon.\n|kapu=KP.\n|go=GO.\n}}")
        per = pokewiki.per_game("attacken", mv)
        self.assertEqual(per["emerald"], [("", "Alt.")])
        self.assertEqual(per["firered-leafgreen"], [("", "FRBG.")])
        self.assertEqual(per["scarlet-violet"], [("", "KP.")])
        self.assertEqual(per["pokemon-go"], [("", "GO.")])                     # 0.99.58: Kürzel „go“ meldete sich als unbekannt
        self.assertEqual(pokewiki.unknown_keys("attacken", mv), [])             # Spin-offs fallen still weg
        ab = pokewiki.ability_texts("{{Fähigkeit/Infobox\n|Name_en=Static\n|Gen3=Drei.\n|Gen9=Neun.\n}}")
        self.assertEqual(ab, {"gen3": "Drei.", "gen9": "Neun."})
        self.assertEqual(pokewiki.per_game("faehigkeiten", ab)["legends-za"], [("", "Neun.")])
        self.assertEqual(pokewiki.clean("A{{tt|B|Hinweis}}<br />C<ref>Fuß</ref>"), "AB C")

    def test_0_36_0_texte_in_der_datenbank(self):
        import sqlite3
        from types import SimpleNamespace
        from app import abfragen
        con = sqlite3.connect(":memory:")
        csvs = {"pokemon_species_names": "pokemon_species_id,local_language_id,name\n399,6,Bidiza\n",
                "version_groups": "id,identifier,generation_id,order\n8,diamond-pearl,4,8\n15,x-y,6,15\n",
                "versions": "id,version_group_id,identifier\n12,8,diamond\n13,8,pearl\n23,15,x\n24,15,y\n",
                "version_names": "version_id,local_language_id,name\n23,6,X\n24,6,Y\n",
                "pokemon_species_flavor_text": "species_id,version_id,language_id,flavor_text\n399,23,6,Gleich.\n399,24,6,Gleich.\n",
                "ability_names": "ability_id,local_language_id,name\n9,6,Statik\n"}
        for n, t in csvs.items():
            importer.import_csv(con, n, t)
        con.execute("CREATE TABLE attacke (id INTEGER, name TEXT)")
        con.execute("INSERT INTO attacke VALUES (33, 'Tackle')")
        wiki = {"texte": {"pokemon": {"Bidiza": {"texte": {"diamond": "D.", "pearl": "P.", "x": "Wiki X."},
                                                 "aufgaben": [{"aufgabe": "Exemplare gefangen", "stufen": ["1", "3"], "doppelt": True}]},
                                      "Gibtsnicht": {"texte": {"x": "?"}}},
                          "attacken": {"Tackle": {"texte": {"gen4": "Vier.", "neu": "?"}}},
                          "faehigkeiten": {"Statik": {"texte": {"gen3": "Drei."}}}}}
        n, tasks, unknown = importer._derive_texts(con, wiki)
        self.assertEqual((n, tasks, unknown), ({"pokemon": 1, "attacken": 1, "faehigkeiten": 1}, 1, {"attacken": ["neu"]}))
        rows = con.execute("SELECT spiel, edition, text, quelle FROM spieltext WHERE art = 'pokemon' ORDER BY spiel, edition").fetchall()
        # PokéAPI vor PokéWiki (X/Y), gleicher Text beider Editionen einmal
        self.assertEqual(rows, [("diamond-pearl", "Diamant", "D.", "PokéWiki"), ("diamond-pearl", "Perl", "P.", "PokéWiki"),
                                ("x-y", "X / Y", "Gleich.", "PokéAPI")])
        games = [{"kennung": k, "name": k.upper(), "reihenfolge": i} for i, k in enumerate(
            ("red-blue", "diamond-pearl", "platinum", "x-y", "the-crown-tundra", "sword-shield"))]
        D = SimpleNamespace(games=games)
        per = abfragen.text_rows(con, "pokemon", 399)
        t = abfragen.pick_text(D, per, games[2])                              # Platin ohne Text: das Spiel davor
        self.assertEqual((t["aus"], abfragen.joined(t)), ("DIAMOND-PEARL", "Diamant: D. · Perl: P."))
        self.assertEqual(abfragen.pick_text(D, per, games[0])["aus"], "DIAMOND-PEARL")     # nichts davor: das erste
        self.assertEqual(abfragen.pick_text(D, per, games[3])["aus"], "")
        self.assertEqual(abfragen.pick_text(D, {"sword-shield": [("", "S.", "PokéAPI")]}, games[4])["aus"], "")  # Erweiterung
        self.assertEqual(abfragen._research(con, 399, {}), [{"nr": 0, "aufgabe": "Exemplare gefangen", "stufen": ["1", "3"], "doppelt": True, "erreicht": 0}])
        self.assertEqual(abfragen._research(con, 399, {(399, 0): 5})[0]["erreicht"], 2)     # 0.49: nie mehr Stufen als vorhanden
        con.close()

    def test_0_38_0_png(self):
        import struct
        import zlib
        from app import png
        w, h = 5, 3
        rgba = b"".join(bytes([x * 40, y * 80, (x + y) * 20, 255 if x % 2 else 128]) for y in range(h) for x in range(w))
        self.assertEqual(png.decode(png.encode(w, h, rgba)), (w, h, rgba))

        def chunk(k, b):
            return struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b))

        def make(ctype, depth, rows, pal=b"", trns=b""):
            body = png.SIG + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, depth, ctype, 0, 0, 0))
            if pal:
                body += chunk(b"PLTE", pal)
            if trns:
                body += chunk(b"tRNS", trns)
            return body + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")
        # RGB mit allen Filtern: Zeile 0 Sub, Zeile 1 Up, Zeile 2 Paeth (Durchschnitt in einer eigenen Zeile unten)
        rgb = [bytes([x * 40, y * 80, (x + y) * 20]) for y in range(h) for x in range(w)]
        line = lambda y: b"".join(rgb[y * w:(y + 1) * w])

        def sub(cur):
            return bytes([cur[i] if i < 3 else (cur[i] - cur[i - 3]) & 255 for i in range(len(cur))])

        def up(cur, prev):
            return bytes([(a - b) & 255 for a, b in zip(cur, prev)])

        def paeth(cur, prev):
            out = []
            for i in range(len(cur)):
                a = cur[i - 3] if i >= 3 else 0
                b = prev[i]
                c = prev[i - 3] if i >= 3 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                out.append((cur[i] - (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255)
            return bytes(out)

        def avg(cur, prev):
            return bytes([(cur[i] - (((cur[i - 3] if i >= 3 else 0) + prev[i]) >> 1)) & 255 for i in range(len(cur))])
        rows = [b"\1" + sub(line(0)), b"\2" + up(line(1), line(0)), b"\4" + paeth(line(2), line(1))]
        want = b"".join(px + b"\xff" for px in rgb)
        self.assertEqual(png.decode(make(2, 8, rows))[2], want)
        rows = [b"\0" + line(0), b"\3" + avg(line(1), line(0)), b"\0" + line(2)]
        self.assertEqual(png.decode(make(2, 8, rows))[2], want)
        # Palette mit 4 Bit und Transparenz: Index = x
        pal = b"".join(bytes([i * 10, i * 20, i * 30]) for i in range(5))
        rows = [b"\0" + bytes([0x01, 0x23, 0x40]) for _ in range(h)]
        out = png.decode(make(3, 4, rows, pal, b"\0"))[2]
        self.assertEqual(out[:8], bytes([0, 0, 0, 0, 10, 20, 30, 255]))
        self.assertEqual(out[16:20], bytes([40, 80, 120, 255]))
        with self.assertRaises(png.PNGError):
            png.decode(b"kein Bild")

    def test_0_38_0_dittobase(self):
        import base64
        from app import dittobase, mapgenie as _mg
        mon = {"species": "ONIX", "slug": "onix", "name": "Onix", "level": 11, "moves": [{"name": "Tackle"}]}
        props = {"data": {"overworld": {"width": 128, "height": 64}, "maps": {
            "Stadt": {"name": "Erfundenstadt", "width": 2, "height": 1, "overworld": {"x": 0, "y": 0}},
            "Weg": {"name": "Erfundenweg", "width": 2, "height": 2, "overworld": {"x": 64, "y": 0}},
            "Hoehle": {"name": "Erfundenhöhle", "width": 2, "height": 2, "overworld": None},
            "Tief": {"name": "Erfundenhöhle UG", "width": 2, "height": 2, "overworld": None}},
            "markers": {"Stadt": [{"kind": "item", "x": 1, "y": 0, "name": "Potion"},
                                  {"kind": "door", "x": 2, "y": 1, "name": "Höhle", "door": {"to": "Hoehle"}},
                                  {"kind": "sign", "x": 0, "y": 0, "name": "Sign"}],
                        "Hoehle": [{"kind": "door", "x": 0, "y": 0, "name": "zurück", "door": {"to": "Stadt"}},
                                   {"kind": "door", "x": 1, "y": 1, "name": "tiefer", "door": {"to": "Tief"}},
                                   {"kind": "trainer", "x": 1, "y": 1, "name": "Wanderer Erfunden",
                                    "trainer": {"team": [mon, mon], "prize": 352}}],
                        "Tief": [{"kind": "hidden-item", "x": 0, "y": 0, "name": "Ether"}],
                        "Weg": [{"kind": "npc", "x": 0, "y": 0, "name": "Fruit Tree"}]}},
            "pixi": {"tilesets": {"satz": {"image": "https://assets.dittobase.com/game-maps/crystal-maps/pixi/tilesets/satz.png",
                                           "columns": 2}},
                     "maps": {"Stadt": {"tileset": "satz", "blocks": base64.b64encode(bytes([0, 1])).decode()},
                              "Weg": {"tileset": "satz", "blocks": base64.b64encode(bytes([1, 0, 0, 1])).decode()}}},
            "wild": {"Weg": [{"name": "Rattata", "method": "grass", "times": ["night"], "minLevel": 4, "maxLevel": 6, "chance": 40}]}}
        row = json.dumps(["$", "$L24", None, props])
        chunk = json.dumps([1, "1:\"$Sreact.fragment\"\n14:" + row + "\n"])
        page = f"<html><script>self.__next_f.push({chunk})</script></html>"
        d = dittobase.extract(page)
        self.assertEqual(sorted(d), ["data", "pixi", "wild"])
        self.assertEqual(dittobase.anchors(d["data"])["Tief"][2], ("Erfundenhöhle", "Erfundenhöhle UG"))
        m, draw = dittobase.parse(d, "crystal")
        self.assertEqual((m["slug"], m["quelle"], m["min_zoom"], m["max_zoom"]), ("db-crystal", "dittobase", -5, 1))
        names = {o[4]: o for o in m["orte"]}
        self.assertEqual(sorted(names), ["Beerenbaum", "Erfundenweg", "Ether", "Potion", "Wanderer Erfunden"])
        x, y = _mg.project(names["Potion"][2], names["Potion"][3], 0)
        self.assertAlmostEqual(x, 16 + 8, places=2)                      # Schritt 1 = 16 Pixel, Mitte des Felds
        self.assertAlmostEqual(y, 8, places=2)
        self.assertIn("In: Erfundenhöhle\n2× «Onix» Lv. 11 (Tackle)\nPreisgeld 352", names["Wanderer Erfunden"][5])
        self.assertIn("In: Erfundenhöhle → Erfundenhöhle UG", names["Ether"][5])
        self.assertIn("«Rattata» Lv. 4–6, Gras (nachts), 40 %", names["Erfundenweg"][5])
        x, y = _mg.project(names["Ether"][2], names["Ether"][3], 0)
        self.assertLess(abs(x - 40) + abs(y - 24), 30)                   # am Eingang der Höhle (Tür bei 2, 1)
        self.assertEqual([g[0] for g in m["gebiete"]], ["Erfundenstadt", "Erfundenweg"])
        self.assertEqual(len(draw["karten"]), 2)
        self.assertTrue(dittobase.tileset_ok(draw["saetze"]["satz"]["bild"]))
        self.assertFalse(dittobase.tileset_ok("https://example.com/satz.png"))
        # Zeichnen: Kachelsatz 64 × 32 (Block 0 rot, Block 1 blau)
        red, blue = bytes([255, 0, 0, 255]), bytes([0, 0, 255, 255])
        rgba = b"".join((red * 32 + blue * 32) for _ in range(32))
        got = {}
        n = dittobase.render_tiles(draw, {"satz": (64, 32, rgba)}, lambda z, x, y, b: got.__setitem__((z, x, y), b))
        self.assertEqual(n, len(dittobase.tile_list(m)))
        t0 = got[(0, 0, 0)]                                             # volle Auflösung, eine Kachel
        px = lambda t, x, y: t[(y * 256 + x) * 4:(y * 256 + x) * 4 + 4]
        self.assertEqual((px(t0, 5, 5), px(t0, 40, 5), px(t0, 70, 40), px(t0, 100, 40), px(t0, 5, 40)),
                         (red, blue, red, blue, bytes(4)))
        t1 = got[(1, 0, 0)]                                              # doppelt so groß
        self.assertEqual((px(t1, 70, 10), px(t1, 130, 70), px(t1, 200, 70)), (blue, red, blue))
        self.assertEqual(px(got[(-1, 0, 0)], 20, 5), blue)              # halb so groß
        self.assertEqual(dittobase.tile(m, 0, 0, 0), ("db/crystal/0/0-0.png", None))
        self.assertIsNone(dittobase.tile(m, 0, 1, 0))
        self.assertEqual(dittobase.parse(None, "crystal"), (None, None))
        # Texte: Pokémon-Namen werden in der Datenbank übersetzt
        r = _mg.merge(m, None, {"Onix": "Onix", "Rattata": "Rattfratz", "Potion": "Trank"})
        texts = {p["name"]: p for p in r["punkte"]}
        self.assertIn("Rattfratz Lv. 4–6", texts["Erfundenweg"]["text"])
        self.assertEqual((texts["Trank"]["q"], texts["Trank"].get("en")), (["DittoBase"], "Potion"))

    def test_0_38_0_ign_abfrage(self):
        from app import ign as _ign
        nd = {"props": {"pageProps": {"page": {"map": {
            "width": 0.5, "height": 1, "minZoom": 2, "maxZoom": 3, "mapName": "Erfunden", "mapSlug": "karte", "objectSlug": "spiel",
            "tilesets": ["https://oyster.ignimgs.com/ignmedia/wikimaps/spiel/karte/{z}/{x}-{y}.jpg"],
            "types": [{"typeSlug": "location", "typeName": "Location", "markers": [
                {"id": 1, "lat": -0.25, "lng": 0.25, "markerName": "Erfundenstadt"}]},
                {"typeSlug": "technical-machine", "typeName": "TM", "markers": []}]}}}}}
        page = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(nd)}</script></html>'
        g = _ign.parse(page, "galar")
        q = _ign.query(g)
        self.assertEqual(q["variables"], {"objectSlug": "spiel", "mapSlug": "karte", "typeSlugs": ["location", "technical-machine"]})
        self.assertIn("markersMultiple(objectSlug: $objectSlug", q["query"])
        answer = json.dumps({"data": {"markersMultiple": [
            {"id": 1, "lat": -0.25, "lng": 0.25, "markerName": "Erfundenstadt", "typeSlug": "location"},
            {"id": 2, "lat": -0.5, "lng": 0.1, "markerName": "TM01", "typeSlug": "technical-machine"},
            {"id": 3, "lat": None, "lng": 0.1, "markerName": "kaputt", "typeSlug": "technical-machine"}]}})
        more = _ign.markers(answer)
        self.assertEqual(len(more), 2)
        g2 = _ign.parse(page, "galar", more)
        self.assertEqual(sorted(o[4] for o in g2["orte"]), ["Erfundenstadt", "TM01"])      # gleiche id nur einmal
        self.assertIn("TMs", [c["titel"] for x in g2["gruppen"] for c in x["kategorien"]])
        self.assertEqual(_ign.markers("kein JSON"), [])
        self.assertIsNone(_ign.query(None))

    def test_0_37_1_kachelmuster_schnell(self):
        import time
        from app import abruf
        page = ("A" * 200_000 + " ") * 30 + 'x "https://a.example/tiles/{z}/{x}/{y}.png" ' + "B" * 100_000
        t = time.monotonic()
        self.assertEqual(abruf.tile_patterns(page), ["https://a.example/tiles/{z}/{x}/{y}.png"])
        self.assertLess(time.monotonic() - t, 1)          # das alte Muster brauchte für so eine Seite Stunden
        self.assertEqual(abruf.tile_patterns("nichts"), [])

    def test_0_37_0_auftraege(self):
        import sqlite3
        from app import bisafans
        page = ("<ul><li><a href='#n1'>Nebenmission 1: Ein Testauftrag</a></li></ul>"
                "<h3>Nebenmission 1: Ein Testauftrag</h3><ul><li><b>Beschreibung:</b> Jemand will ein <a>Bidiza</a> sehen.</li>"
                "<li><b>Aufgabe:</b> Ein Bidiza zeigen</li><li><b>Wo:</b> <a>Jubeldorf</a></li>"
                "<li><b>Lösung:</b> Bidiza lebt im Grasland, Bidifas auch.</li><li><b>Belohnung:</b> 3x Trank</li></ul><hr>"
                "<h3>Nebenmission 2 – Zweiter Auftrag</h3><table><tr><td>Aufgabe</td><td>Etwas tun</td></tr>"
                "<tr><td>Belohnung</td><td>10x Pokéball</td></tr><tr><td>2x Trank</td></tr></table>"
                "<footer>Impressum &amp; mehr</footer>")
        rows = bisafans.la_requests(page)
        self.assertEqual([r["nr"] for r in rows], [1, 2])
        self.assertEqual(rows[0], {"nr": 1, "name": "Ein Testauftrag", "beschreibung": "Jemand will ein Bidiza sehen.",
                                   "aufgabe": "Ein Bidiza zeigen", "ort": "Jubeldorf",
                                   "loesung": "Bidiza lebt im Grasland, Bidifas auch.", "belohnung": "3x Trank"})
        self.assertEqual(rows[1]["belohnung"], "10x Pokéball 2x Trank")            # Fußzeile gehört nicht dazu
        self.assertEqual(bisafans.la_requests(""), [])
        con = sqlite3.connect(":memory:")
        importer.import_csv(con, "pokemon_species_names",
                            "pokemon_species_id,local_language_id,name\n399,6,Bidiza\n400,6,Bidifas\n25,6,Pikachu\n")
        con.execute("CREATE TABLE spiel (id INTEGER, kennung TEXT)")
        con.execute("INSERT INTO spiel VALUES (24, 'legends-arceus')")
        con.execute("CREATE TABLE form (id INTEGER, art INTEGER)")
        con.executemany("INSERT INTO form VALUES (?, ?)", [(399, 399), (400, 400), (25, 25)])
        con.execute("CREATE TABLE spiel_form (spiel INTEGER, form INTEGER, nr INTEGER)")
        con.executemany("INSERT INTO spiel_form VALUES (24, ?, 1)", [(399,), (400,)])
        self.assertEqual(importer._derive_auftrag(con, {"la_auftraege": rows}), 2)
        arten = con.execute("SELECT arten FROM auftrag WHERE nr = 1").fetchone()[0]
        self.assertEqual(json.loads(arten), [399, 400])                          # Aufgabe zuerst, dann Lösung
        self.assertEqual(importer._derive_auftrag(sqlite3.connect(":memory:"), None), 0)
        con.close()

    def test_pokewiki_karte(self):
        from app import pokewiki
        mons = json.dumps({"Fukano": {"10.5,20.25": {"t": "default", "LvlMin": "3", "LvlMax": "5", "ALvlMin": "18", "ALvlMax": "20",
                                                     "0": [{"d": 12.5, "a": 1}], "1": [{"d": 40, "a": 2}]}},
                           "Hisui-Fukano": {"100,200": {"t": "alpha", "ALvlMin": "30", "ALvlMax": "30"}},
                           "Kaputt": {"x,y": {"t": "crystal"}}, "Liste": []})
        got = pokewiki.map_pokemon(mons)
        self.assertEqual(got, [{"name": "Fukano", "x": 10.5, "z": 20.25, "typ": "default", "lv": (3, 5), "alv": (18, 20), "max": 40},
                               {"name": "Hisui-Fukano", "x": 100.0, "z": 200.0, "typ": "alpha", "lv": None, "alv": (30, 30), "max": None}])
        items = pokewiki.map_items(json.dumps({"Apri-ko-ko": [{"p": "1,2", "c": "30", "u": 1}, {"p": "kaputt"}], "Nichts": "x"}))
        self.assertEqual(items, [{"name": "Apri-ko-ko", "x": 1.0, "z": 2.0, "anteil": "30"}])
        self.assertEqual(pokewiki.item_key("Apri-ko-ko"), pokewiki.item_key("Aprikoko"))
        self.assertTrue(pokewiki.map_url("pokemon", "ha_area01").endswith("/pokemon/ha_area01.json"))

    def test_pokewiki_karte_in_der_datenbank(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        importer.import_csv(con, "pokemon_species_names", "pokemon_species_id,local_language_id,name\n58,6,Fukano\n41,6,Zubat\n")
        con.execute("CREATE TABLE pokemon (id INTEGER, identifier TEXT, species_id INTEGER, is_default INTEGER)")
        con.executemany("INSERT INTO pokemon VALUES (?, ?, ?, ?)", [(58, "growlithe", 58, 1), (10229, "growlithe-hisui", 58, 0), (41, "zubat", 41, 1)])
        con.execute("CREATE TABLE spawnpunkt (spiel TEXT, karte TEXT, gebiet TEXT, nr INTEGER, name TEXT, x REAL, z REAL, alpha INTEGER)")
        con.executemany("INSERT INTO spawnpunkt VALUES ('legends-arceus', 'obsidianfieldlands', 'Obsidian-Grasland', ?, '', ?, ?, 0)",
                        [(i, 10.0 * i, 20.0 * i) for i in range(6)])
        con.execute("CREATE TABLE kartenobjekt (spiel TEXT, karte TEXT, gebiet TEXT, art TEXT, nr INTEGER, x REAL, z REAL, menge TEXT, items TEXT)")
        con.execute("INSERT INTO kartenobjekt VALUES ('legends-arceus', 'obsidianfieldlands', 'Obsidian-Grasland', 'baum', NULL, 300, 300, '', '[]')")
        con.execute("INSERT INTO kartenobjekt VALUES ('legends-arceus', 'obsidianfieldlands', 'Obsidian-Grasland', 'graben', NULL, 500, 500, '', '[]')")
        con.execute("CREATE TABLE item (id INTEGER, name TEXT)")
        con.execute("INSERT INTO item VALUES (1, 'Aprikoko')")
        mons = {"Zubat": {f"{10 * i},{20 * i}": {"t": "default", "LvlMin": "1", "LvlMax": "2", "0": [{"d": 100}]} for i in range(6)}}
        mons["Hisui-Fukano"] = {"400,400": {"t": "alpha", "ALvlMin": "30", "ALvlMax": "31"}}
        mons["Zubat"]["700,700"] = {"t": "crystal", "LvlMin": "5", "LvlMax": "5", "0": [{"d": 25.5}]}
        dig = {f"Erfunden {k}": [{"p": "505,505", "c": "10"}] for k in range(5)}
        items = {"Apri-ko-ko": [{"p": "300.5,300.5", "c": "50"}, {"p": "800,800", "c": "20"}], **dig}
        wiki = {"karte": {"legends-arceus": {"ha_area01": {"pokemon": json.dumps(mons), "items": json.dumps(items)},
                                             "ha_area09": {"pokemon": json.dumps({"Zubat": {"1,1": {"t": "default"}}}), "items": "{}"}}}}
        self.assertEqual(importer._derive_wiki_karte(con, wiki), 3)
        rows = {r[0]: (r[1], r[2], json.loads(r[3])) for r in con.execute(
            "SELECT art, x, z, items FROM kartenobjekt WHERE art NOT IN ('baum') ORDER BY art")}
        self.assertEqual(rows["alpha"][2], [["Hisui-Fukano", "Alpha, Lv 30–31", 10229]])
        self.assertEqual(rows["kristall"][2], [["Zubat", "Lv 5, 25,5 %", 41]])
        self.assertEqual(rows["boden"], (800.0, 800.0, [["Aprikoko", "20 %"]]))       # die Stelle am Baum fällt weg
        self.assertEqual(len(rows["graben"][2]), 5)                                    # an die Grabstelle von Altissimo gelegt
        con.close()

    def test_companion(self):
        from app import companion
        # erfundene Karte: Companion-Koordinaten = (Spiel − 100) / 0,5 in x, z gespiegelt
        game = [(120.0, 300.0), (400.0, 80.0), (650.0, 520.0), (900.0, 910.0), (210.0, 760.0)]
        to_c = lambda x, z: ((x - 100) / 0.5, (1000 - z) / 0.5)
        es = [{"t": "wisp", "n": "", "x": to_c(*g)[0], "y": to_c(*g)[1]} for g in game]
        es += [{"t": "fast-travel", "n": "Erfundener Hof", "x": to_c(500, 500)[0], "y": to_c(500, 500)[1]},
               {"t": "base-camp", "n": "Lager Eins", "x": to_c(300, 200)[0], "y": to_c(300, 200)[1]},
               {"t": "request", "n": "Auftrag", "x": 0, "y": 0}, {"t": "unown", "n": "A", "x": "kaputt"}]
        text = json.dumps({"entries": es})
        self.assertEqual(len(companion.entries(text)), 7)            # ohne Lage und kaputt fallen weg
        self.assertEqual(companion.art("highland-camp"), "lager")
        ps = companion.places(text, {"irrlicht": game[::-1]})
        self.assertEqual(sorted((p["art"], p["name"], p["x"], p["z"]) for p in ps),
                         [("lager", "Lager Eins", 300.0, 200.0), ("reise", "Erfundener Hof", 500.0, 500.0)])
        self.assertEqual(companion.places(text, {"irrlicht": game[:1]}), [])      # zu wenig gemeinsame Punkte
        self.assertTrue(companion.url("obsidianfieldlands").endswith("/obsidian-fieldlands/data?lang=de"))
        import sqlite3
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE kartenobjekt (spiel TEXT, karte TEXT, gebiet TEXT, art TEXT, nr INTEGER, x REAL, z REAL, menge TEXT, items TEXT)")
        con.executemany("INSERT INTO kartenobjekt VALUES ('legends-arceus', 'obsidianfieldlands', 'Obsidian-Grasland', 'irrlicht', NULL, ?, ?, '', '[]')", game)
        self.assertEqual(importer._derive_companion(con, {"legends-arceus": {"companion": {"obsidianfieldlands": text, "crimsonmirelands": "kaputt"}}}), 2)
        self.assertEqual(json.loads(con.execute("SELECT items FROM kartenobjekt WHERE art = 'reise'").fetchone()[0]), [["Erfundener Hof", ""]])
        con.close()

    def test_lernlisten_za(self):
        import struct
        import sqlite3
        # erfundene Daten: 4 Einträge (0 leer, Art 1, Art 2 mit zwei Formen; die zweite Form liegt bei Index 3)
        size = importer.PERSONAL_SIZE
        per = bytearray(size * 4)

        def entry(i, fsi=0, fc=1, tms=()):
            o = i * size
            per[o + 0x1C] = 1
            struct.pack_into("<H", per, o + 0x18, fsi)
            per[o + 0x1A] = fc
            for b in tms:
                per[o + importer.PERSONAL_TM + (b >> 3)] |= 1 << (b & 7)
        entry(1, tms=(0, importer.ZA_TM_BASE))
        entry(2, fsi=3, fc=2)
        entry(3, fsi=3, fc=2, tms=(2,))

        def learn(moves):
            b = b"".join(struct.pack("<H", m) for m, _ in moves) + bytes(lv for _, lv in moves)
            return b + (b"\0" if len(b) % 2 else b"")
        sets = [b"", learn([(33, 1), (22, 7)]), learn([(10, 1)]), learn([(52, 0), (53, 30)])]
        offs, pos = [], 4 + 2 * (len(sets) + 1)
        for x in sets:
            offs.append(pos)
            pos += len(x)
        lvl = b"za" + struct.pack("<H", len(sets)) + b"".join(struct.pack("<H", o) for o in offs + [pos]) + b"".join(sets)
        got = importer.pkhex_learnsets(lvl, bytes(per))
        self.assertEqual(got[(1, 0)], ([(33, 1), (22, 7)], [0, importer.ZA_TM_BASE]))
        self.assertEqual(got[(2, 1)], ([(52, 0), (53, 30)], [2]))
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE version_groups (id INTEGER, identifier TEXT)")
        con.executemany("INSERT INTO version_groups VALUES (?, ?)", [(30, "legends-za"), (31, "mega-dimension")])
        con.execute("CREATE TABLE pokemon (id INTEGER, species_id INTEGER, is_default INTEGER)")
        con.executemany("INSERT INTO pokemon VALUES (?, ?, ?)", [(1, 1, 1), (2, 2, 1), (10002, 2, 0)])
        con.execute("CREATE TABLE pokemon_forms (pokemon_id INTEGER, form_order INTEGER)")
        con.executemany("INSERT INTO pokemon_forms VALUES (?, ?)", [(1, 1), (2, 1), (10002, 2)])
        pkhex = {"_lernen_za": {"lvl": lvl, "personal": bytes(per)}}
        for spalte in ("", "mastery", "enhancement_level"):
            with self.subTest(csv_spalte=spalte):
                zusatz = f",{spalte}" if spalte else ""
                importer.import_csv(con, "pokemon_moves",
                                    f"pokemon_id,version_group_id,move_id,pokemon_move_method_id,level,order{zusatz}\n"
                                    f"1,1,33,1,5,1{',12' if spalte else ''}\n")
                self.assertEqual(importer._derive_lernen(con, pkhex), 7 + 8)
                za = sorted(con.execute(
                    "SELECT pokemon_id, move_id, pokemon_move_method_id, level FROM pokemon_moves WHERE version_group_id = 30"))
                self.assertEqual(za, [(1, 22, 1, 7), (1, 29, 4, 0), (1, 33, 1, 1), (2, 10, 1, 1),
                                      (10002, 52, 1, 0), (10002, 53, 1, 30), (10002, importer.ZA_TM[2], 4, 0)])
                self.assertIn((1, importer.ZA_TM[importer.ZA_TM_BASE]), list(con.execute(
                    "SELECT pokemon_id, move_id FROM pokemon_moves WHERE version_group_id = 31")))
                self.assertEqual(con.execute("SELECT mastery FROM pokemon_moves WHERE version_group_id = 1").fetchone(),
                                 (12 if spalte else None,))
                self.assertEqual(importer._derive_lernen(con, pkhex), 0)  # vorhandene Lernlisten behalten
        d = types.SimpleNamespace(method_key={1: "level-up"}, games=[
            {"id": 24, "kennung": "legends-arceus", "gen": 8},
            {"id": 30, "kennung": "legends-za", "gen": 9},
            {"id": 31, "kennung": "mega-dimension", "gen": 9},
        ])
        self.assertEqual(abfragen.how(d, 1, 5, 12, vg=24), "Level 5, Beherrschung ab 12")
        for vg in (30, 31):
            self.assertEqual(abfragen.how(d, 1, 5, 12, vg=vg), "Level 5, Boost-Attacke ab 12")
        con.close()

    def test_formen_zum_ansehen(self):
        import sqlite3
        from app import abfragen
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE pokemon_forms (id INTEGER, form_identifier TEXT, pokemon_id INTEGER, is_default INTEGER, form_order INTEGER)")
        con.executemany("INSERT INTO pokemon_forms VALUES (?, ?, ?, ?, ?)", [(412, "plant", 412, 1, 1), (10034, "sandy", 412, 0, 2), (25, "", 25, 1, 1)])
        con.execute("CREATE TABLE pokemon_form_names (pokemon_form_id INTEGER, local_language_id INTEGER, form_name TEXT)")
        con.execute("INSERT INTO pokemon_form_names VALUES (10034, 6, 'Sandumhang')")
        got = abfragen._optik(con, {"id": 412})
        self.assertEqual([(x["id"], x["name"]) for x in got], [(None, "Plant"), (10034, "Sandumhang")])
        self.assertEqual(abfragen._optik(con, {"id": 25}), [])             # nur eine Form: nichts zu zeigen
        from app import store                                              # 0.48.2: Bild gibt es bei der Quelle nicht
        with mock.patch.object(store, "load_json", lambda name, default: {"10034": "2026-01-01"} if name == "formen_fehlen.json" else default):
            self.assertEqual(abfragen._optik(con, {"id": 412}), [])
        con.close()

    def test_bdsp_fundorte(self):
        import struct
        import sqlite3

        def area(loc, kind, slots):
            return struct.pack("<HBB", loc, kind, 0) + b"".join(struct.pack("<HBB", sp | form << 11, lo, hi) for sp, form, lo, hi in slots)
        # erfundene Gebiete: Ort 1 Gras (Art 25, Form 0, Art 412 Form 1), Ort 2 Surfer; leere Gebiete fallen weg
        entries = [area(1, 1, [(25, 0, 3, 5), (412, 1, 4, 4)]), area(2, 2, [(72, 0, 20, 30)]), area(3, 1, [])]

        def datei(gebiete):
            offs, pos = [], 4 + 4 * (len(gebiete) + 1)
            for gebiet in gebiete:
                offs.append(pos)
                pos += len(gebiet)
            return (b"bs" + struct.pack("<H", len(gebiete))
                    + b"".join(struct.pack("<I", o) for o in offs + [pos]) + b"".join(gebiete))

        data = datei(entries)
        got = importer.pkhex_areas(data)
        self.assertEqual(got, [([1], 101, [(25, 0, 3, 5, 0), (412, 1, 4, 4, 0)]), ([2], 102, [(72, 0, 20, 30, 0)])])
        self.assertEqual(importer.PKHEX_ART[102], "Surfer")
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE pokemon (id INTEGER, species_id INTEGER, is_default INTEGER)")
        con.executemany("INSERT INTO pokemon VALUES (?, ?, ?)", [(25, 25, 1), (72, 72, 1), (412, 412, 1)])
        orte = "Nirgends\nErfundener Wald\nErfundener See\n"
        n = importer._derive_fundort(con, {"brilliant-diamond-shining-pearl": {"begegnungen": data,
                                                                             "begegnungen2": datei(entries[:1]), "orte": orte}})
        self.assertEqual(n, 3)
        self.assertEqual(sorted(r[0] for r in con.execute("SELECT gebiet FROM fundort")), ["Erfundener See", "Erfundener Wald", "Erfundener Wald"])
        self.assertEqual(con.execute("SELECT edition, art FROM fundort_edition ORDER BY edition, art").fetchall(),
                         [("brilliant-diamond", 25), ("brilliant-diamond", 72), ("brilliant-diamond", 412),
                          ("shining-pearl", 25), ("shining-pearl", 412)])
        con.close()

    def test_mapgenie_lesen(self):
        from app import mapgenie
        md = {"map": {"id": 7, "title": "Erfundene Region", "slug": "erfundene-region"},
              "mapConfig": {"tile_sets": [{"pattern": "spiel/erfundene-region/v1/{z}/{x}/{y}.png", "extension": "png", "min_zoom": 9,
                                           "max_zoom": 14, "tiles_max_zoom": 13, "order": 0}]},
              "groups": [{"id": 1, "title": "Sammeln", "color": "89418F", "order": 2, "categories": [
                  {"id": 10, "title": "Licht", "icon": "wisp", "order": 1}, {"id": 11, "title": "Leer", "order": 2}]},
                         {"id": 2, "title": "Orte", "color": "3F7791", "order": 1, "categories": [{"id": 20, "title": "Lager", "order": 1}]}]}
        page = ('<a href="/spiel/maps/erfundene-region">x</a><a href="\\/spiel\\/maps\\/zweite">y</a>'
                '<script>window.mapData = ' + json.dumps(md) + ';window.user = null;</script>')
        regions = [{"title": "Nordwald", "order": 1, "features": [{"geometry": {"type": "Polygon", "coordinates": [[[-1, 0.5], [-0.5, 0.5], [-0.5, 1], [-1, 1]]]}}]}]
        data = json.dumps({"regions": regions, "locations": [
            {"id": 1, "category_id": 10, "latitude": "0.5", "longitude": "-0.25", "title": "Licht 1", "description": "<p>Am <b>Felsen</b></p><p>oben</p>"},
            {"id": 2, "category_id": 20, "latitude": "0.75", "longitude": "-1", "title": "Lager"},
            {"id": 3, "category_id": 10, "latitude": "kaputt", "longitude": "0"}],
            "styles": {"mapStyle": {"bounds": [-1.4, 0, 0, 1.4]}}})
        self.assertEqual(mapgenie.map_slugs(page, "spiel"), ["erfundene-region", "zweite"])
        m = mapgenie.parse(page, data)
        self.assertEqual((m["id"], m["titel"], m["max_zoom"], m["bounds"]), (7, "Erfundene Region", 13, [-1.4, 0, 0, 1.4]))
        self.assertEqual([g["titel"] for g in m["gruppen"]], ["Orte", "Sammeln"])            # nach Reihenfolge, leere Kategorien fallen weg
        self.assertEqual(m["gruppen"][1]["kategorien"], [{"id": 10, "titel": "Licht", "icon": "wisp", "n": 1}])
        self.assertEqual(m["orte"][0], [1, 10, 0.5, -0.25, "Licht 1", "Am Felsen\noben"])
        self.assertEqual(m["gebiete"], [["Nordwald", -1, 0.5, -0.5, 1]])
        self.assertEqual(len(m["orte"]), 2)
        self.assertEqual(mapgenie.tile_ok(m["kacheln"], 10, 508, 509), "spiel/erfundene-region/v1/10/508/509.png")
        self.assertIsNone(mapgenie.tile_ok("../x/{z}/{x}/{y}.png", 1, 1, 1))
        self.assertIsNone(mapgenie.parse("<html></html>", data))

    def test_mapgenie_ausrichten(self):
        import random
        from app import mapgenie
        rnd = random.Random(7)
        game = [(rnd.uniform(0, 1000), rnd.uniform(0, 1000)) for _ in range(20)]
        # erfundene Karte: Maßstab 2,03 und 1,97, verschoben, Symbole von Hand gesetzt (±8 Pixel), dazu fremde Punkte
        mg = [(2.03 * x + 5000 + rnd.uniform(-8, 8), 1.97 * z + 9000 + rnd.uniform(-8, 8)) for x, z in game]
        mg += [(rnd.uniform(0, 12000), rnd.uniform(0, 12000)) for _ in range(60)]
        ax, bx, az, bz = mapgenie.align(game, mg)
        self.assertAlmostEqual(ax, 2.03, delta=0.03)
        self.assertAlmostEqual(az, 1.97, delta=0.03)
        self.assertAlmostEqual(bx, 5000, delta=25)
        self.assertIsNone(mapgenie.align(game[:3], mg))
        # Kacheln innerhalb der Karte wie bei Map Genie (Zoom 11: x und y 1016–1023)
        self.assertEqual(mapgenie.tile_range([-1.4, 0, 0, 1.4], 11), (1016, 1023, 1016, 1023))
        self.assertIsNone(mapgenie.tile_range(None, 11))
        from app import abruf
        self.assertEqual(abruf.serebii_key("King’s Leaf"), "king'sleaf")              # Item-Bilder bei Serebii
        self.assertEqual(abruf.serebii_key("Twice-Spiced Radish"), "twice-spicedradish")
        lat, lng = mapgenie.unproject(*mapgenie.project(0.75, -0.5))
        self.assertAlmostEqual(lat, 0.75, places=6)
        self.assertAlmostEqual(lng, -0.5, places=6)

    def test_mapgenie_eine_datenbank(self):
        from app import mapgenie
        # erfundene Karte: ein Geisterlicht, ein Beerenbaum, ein Erzbrocken und ein Ort ohne Gegenstück
        m = {"gruppen": [{"id": 1, "titel": "Collectibles", "farbe": "#aa0000", "kategorien": [{"id": 10, "titel": "Wisp", "n": 1}]},
                         {"id": 2, "titel": "Materials", "farbe": "#00aa00", "kategorien": [{"id": 20, "titel": "Oran Berry", "n": 1},
                                                                                             {"id": 21, "titel": "Tumblestone", "n": 1}]},
                         {"id": 3, "titel": "Locations", "farbe": "#0000aa", "kategorien": [{"id": 30, "titel": "Cave", "n": 1}]}],
                "orte": [[1, 10, 0.5, 0.5, "Wisp #1", "Text"], [2, 20, 0.6, 0.6, "Oran Berry Tree", ""],
                         [3, 21, 0.7, 0.7, "Tumblestone", ""], [4, 30, 0.8, 0.8, "Höhle X", ""]]}
        de = {"Oran Berry": "Sinelbeere", "Tumblestone": "Glanzstein"}
        near = lambda la, lo, d=0.00005: (la + d, lo + d)
        ob = lambda art, la, lo, items: dict(zip(("la", "lo"), near(la, lo)), art=art, nr=None, menge="", items=items, k="gebiet", x=1.0, z=2.0)
        own = {"gebiete": {"gebiet": "Gebiet"}, "arten": {"irrlicht": ("Geisterlicht", "Geisterlichter"), "kristall": ("Kristallbrocken", "Kristallbrocken"),
                                                          "erz": ("Erzbrocken", "Erzbrocken"), "beere": ("Beerenbaum", "Beerenbäume")},
               "objekte": [ob("irrlicht", 0.5, 0.5, []), ob("beere", 0.6, 0.6, [["Sinelbeere", "100%"]]),
                           ob("erz", 0.7, 0.7, [["Glanzstein", "50%"]]), ob("kristall", 0.7, 0.7, [["Georok", "100%", 74]]),
                           ob("irrlicht", -0.5, -0.5, []), ob("erz", -0.6, -0.6, [["Seltenstein", "5%"]])],
               "punkte": [{"la": 0.1, "lo": 0.1, "alpha": False, "mons": [{"name": "Bidiza"}], "k": "gebiet"}]}
        r = mapgenie.merge(m, own, de)
        by = {p.get("id"): p for p in r["punkte"] if p.get("id")}
        self.assertEqual(by[1]["o"]["art"], "irrlicht")                       # gleiche Stelle: ein Punkt mit beidem
        self.assertEqual(by[1]["q"], ["Map Genie", "Spieldaten"])
        self.assertEqual(by[2]["o"]["items"][0][0], "Sinelbeere")            # Beere über ihr Item zugeordnet
        self.assertEqual(by[2]["name"], "Beerenbaum (Sinelbeere)")
        self.assertEqual(by[3]["drin"][0]["items"][0][0], "Georok")          # Pokémon im Erzbrocken an dieselbe Stelle
        self.assertNotIn("o", by[4])
        rest = [p for p in r["punkte"] if not p.get("id")]
        self.assertIn(10, [p["c"] for p in rest])                            # weiteres Geisterlicht: in die Ebene von Map Genie
        self.assertIn("o:erz", [p["c"] for p in rest])                       # Erz ohne Gegenstück: eigene Ebene
        self.assertIn("sp", [p["c"] for p in rest])
        titel = {g["titel"]: [c["titel"] for c in g["kategorien"]] for g in r["gruppen"]}
        self.assertEqual(titel["Sammelobjekte"], ["Geisterlichter"])
        self.assertIn("Sinelbeere", titel["Materialien und Fundstellen"])
        self.assertEqual(titel["Pokémon"], ["Spawnpunkte"])
        self.assertEqual(r["gebiete_eigen"], {"gebiet": "Gebiet"})
        self.assertEqual(sum(c["n"] for g in r["gruppen"] for c in g["kategorien"]), len(r["punkte"]))
        # ohne eigene Daten: nur übersetzt
        r = mapgenie.merge(m, None, de)
        self.assertEqual(len(r["punkte"]), 4)
        self.assertEqual(mapgenie.name_de("Wisp #12", {}), "Geisterlicht #12")
        self.assertEqual(mapgenie.name_de("Unbekannt", {}), "Unbekannt")

    def test_matchup_eigentyp(self):
        # mit gewählten Attacken zählt der Eigentyp-Bonus: Feuer-Attacke eines Wasser-Pokémon trifft Pflanze schwächer
        ctx = team.Ctx(ch())
        mk = lambda ts, at: {"id": 1, "name": "x", "typen": ts, "werte": [80] * 6, "angriffstypen": at}
        foe = {"typen": [PFLANZE]}
        a = team.matchup([mk([FEUER], [FEUER])], foe, ctx)[0]
        b = team.matchup([mk([WASSER], [FEUER])], foe, ctx)[0]
        self.assertGreater(a["austeilen"], b["austeilen"])
        self.assertTrue(any("ohne Eigentyp-Bonus" in g for g in b["gruende"]))

    def test_effort_levels(self):
        from app import effort
        # Knakrack (108/130/95/80/85/102) auf Level 100: KP 316 + Bonus 144 bei Stufe 10, Angriff 260 + 154
        self.assertEqual(effort.stat(108, 100, 10, 0), 460)
        self.assertEqual(effort.stat(130, 100, 10, 1), 414)
        self.assertEqual(effort.stat(130, 100, 0, 1), 260 + 40)
        self.assertEqual(effort.stat(130, 100, 0, 1, 1.1), 286 + 40)
        # Bestandteile für das Diagramm ergeben zusammen den Wert; Wesen − zieht ab
        for i, nat in ((0, 1.0), (1, 0.9), (3, 1.1)):
            t = effort.parts(80, 37, 6, i, nat)
            self.assertEqual(sum(t.values()), effort.stat(80, 37, 6, i, nat))
        self.assertLess(effort.parts(80, 50, 0, 1, 0.9)["wesen"], 0)
        self.assertEqual(effort.parts(80, 50, 0, 2)["el"], 0)
        self.assertEqual(effort.cost(0, 10), [3, 3, 3, 1])
        self.assertEqual(effort.cost(3, 7), [0, 3, 1, 0])
        self.assertEqual(effort.cost(5, 5), [0, 0, 0, 0])
        self.assertEqual([effort.start_level(v) for v in (31, 28, 20, 19)], [3, 2, 1, 0])
        v = effort.view([108, 130, 95, 80, 85, 102], 50, [0, 3, 0, 0, 0, 0], [10] * 6, (1, 3))
        self.assertEqual(v["bonbons"], [15, 18, 18, 6])
        self.assertEqual((v["rows"][1]["wesen"], v["rows"][3]["wesen"]), (1.1, 0.9))
        self.assertEqual(effort.view([50] * 6, 50, [5] * 6, [2] * 6)["rows"][0]["ziel"], 5)      # Ziel nie unter der Stufe
        from app import server
        d = server._details([{"el": [0, 1, 2, 3, 4, 10], "el_ziel": [0, 1, 2, 3, 4, 11]}], [445])
        self.assertEqual(d[0]["el"], [0, 1, 2, 3, 4, 10])
        self.assertNotIn("el_ziel", d[0])                                        # Stufe 11 gibt es nicht

    def test_spielwissen(self):
        import json
        from app import abfragen
        with open(abfragen.WISSEN, encoding="utf-8") as fh:
            w = json.load(fh)
        lg = w["lets-go-pikachu-lets-go-eevee"]
        self.assertEqual(len(lg["kombo"]["schillernd_kopf"]), len(lg["kombo"]["schillernd"][0]))
        self.assertIn("pika-papow", lg["partner"]["10158"])
        self.assertTrue(all(len(t) == 3 for t in lg["techniken"]["liste"]))
        self.assertTrue(all(u.startswith("https://") for _, u in lg["quellen"]))

    def test_lernliste_erweiterung(self):
        from app import abfragen
        D = type("D", (), {})()
        D.games = [{"id": 20, "kennung": "sword-shield"}, {"id": 21, "kennung": "the-isle-of-armor"}, {"id": 32, "kennung": "champions"}]
        self.assertEqual(abfragen.learn_game(D, D.games[1])["id"], 20)        # nicht die Liste des neuesten Spiels
        self.assertEqual(abfragen.learn_game(D, D.games[2])["id"], 32)
        self.assertIsNone(abfragen.learn_game(D, None))

    def test_gebiet_namen(self):
        from app import abfragen
        self.assertEqual(abfragen._place("Dunkelhöhle", "Dunkelhöhle (Viola City Eingang)"), "Dunkelhöhle (Viola City Eingang)")
        self.assertEqual(abfragen._place("Eispfad", "1.UG"), "Eispfad (1.UG)")
        self.assertEqual(abfragen._place("Route 1", ""), "Route 1")

    def test_getragen_item_im_spiel(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE spiel (id INTEGER, kennung TEXT)")
        con.execute("INSERT INTO spiel VALUES (24, 'legends-arceus')")
        con.execute("CREATE TABLE item (id INTEGER, name TEXT, spiele TEXT)")
        con.executemany("INSERT INTO item VALUES (?, ?, ?)", [(5, "Erfundsamen", "[1]"), (100002, "Erfundsamen", "[24]"), (7, "Apri-ko-ko", "[24]")])
        ids = importer._item_ids(con, "legends-arceus")
        self.assertEqual(ids["erfundsamen"], 100002)                 # das Item im Spiel gewinnt
        self.assertEqual(ids["aprikoko"], 7)
        con.close()

    def test_altissimo(self):
        import json as js
        from app import altissimo
        lm = js.dumps([
            {"tag": "0", "full": [{"itemName": ["Apricorn"], "spawn": ["100%"]}],
             "groups": [{"conditions": ["apricorn", "tree"], "display": ["Items: 5", "Apricorn: 100%"], "iconLeft": "10%", "iconTop": "20%"}]},
            {"tag": "1", "full": [{"itemName": ["Oran Berry", "Sitrus Berry"], "spawn": ["70%", "30%"]}],
             "groups": [{"conditions": ["oran-berry", "sitrus-berry", "tree"], "display": ["Items: 2-4"], "iconLeft": "50%", "iconTop": "50%"}]},
            {"tag": "2", "full": [{"itemName": ["Iron Chunk"], "spawn": ["100%"]}],
             "groups": [{"conditions": ["iron-chunk", "ore"], "display": [], "iconLeft": "x", "iconTop": "1%"}]},
            {"tag": "3", "full": [{"itemName": ["Nugget"], "spawn": ["1%"]}],
             "groups": [{"conditions": ["nugget", "chest"], "display": ["Items: 3"], "iconLeft": "90%", "iconTop": "5%"}]}])
        objs = altissimo.landmarks(lm, (0.1, 0.0, 0.1, 0.0))
        self.assertEqual([(o["art"], o["x"], o["z"], o["menge"]) for o in objs],
                         [("aprikoko", 100.0, 200.0, "5"), ("beere", 500.0, 500.0, "2-4"), ("truhe", 900.0, 50.0, "3")])
        self.assertEqual(objs[1]["items"], [["Oran Berry", "70%"], ["Sitrus Berry", "30%"]])
        col = js.dumps([{"type": "wisp", "iconLeft": "50%", "iconTop": "25%"}, {"type": "wisp", "iconLeft": "1%", "iconTop": "1%"},
                        {"type": "unown", "iconLeft": "2%", "iconTop": "2%"}, {"type": "unbekannt", "iconLeft": "3%", "iconTop": "3%"}])
        got = altissimo.collectibles(col, altissimo.VILLAGE_FIT)
        self.assertEqual([(o["art"], o["nr"]) for o in got], [("irrlicht", 1), ("irrlicht", 2), ("icognito", 1)])
        self.assertEqual((got[0]["x"], got[0]["z"]), (512.0, 256.0))
        page = """<table><thead><tr><th>Item</th><th>Materials</th><th>Location</th><th>Notes</th></tr></thead><tbody>
          <tr><td>Poké Ball</td><td>1x Apricorn<br>2x Tumblestone</td><td><a href="#">Jubilife Village</a></td><td>Rank 1</td></tr>
          <tr><td>Leer</td><td></td><td></td><td></td></tr></tbody></table>
          <table><thead><tr><th>Material</th><th>Used in</th><th>Locations</th></tr></thead><tbody>
          <tr><td>Apricorn</td><td>Poké Ball recipe</td><td>On trees<br>Sold at the shop</td></tr></tbody></table>"""
        recs, mats = altissimo.recipes(page)
        self.assertEqual(recs, [{"item": "Poké Ball", "zutaten": [[1, "Apricorn"], [2, "Tumblestone"]], "ort": "Jubilife Village", "hinweis": "Rank 1"}])
        self.assertEqual(mats, {"Apricorn": ["On trees", "Sold at the shop"]})
        self.assertEqual(altissimo.place("Jubilife Village"), "Jubeldorf")

    def test_itemlisten_und_rezepte(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE spiel (id INTEGER, kennung TEXT, gen INTEGER, reihenfolge INTEGER)")
        con.execute("INSERT INTO spiel VALUES (24, 'legends-arceus', 8, 24)")
        importer.import_csv(con, "items", "id,identifier,category_id,cost,fling_power,fling_effect_id\n"
                                          "17,potion,27,200,30,\n1,fake,23,0,,\n")
        importer.import_csv(con, "item_names", "item_id,local_language_id,name\n17,6,Trank\n17,9,Potion\n")
        importer.import_csv(con, "item_game_indices", "item_id,generation_id,game_index\n17,8,17\n")
        con.execute("CREATE TABLE item_categories (id INTEGER, pocket_id INTEGER)")
        con.execute("INSERT INTO item_categories VALUES (27, 2)")
        de = "\n".join(["???"] * 17 + ["Trank"] + ["???"] * 82 + ["Aprikoko", "Glanzstein", "Pokéball", "Trank"])
        en = "\n".join(["???"] * 17 + ["Potion"] + ["???"] * 82 + ["Apricorn", "Tumblestone", "Poké Ball", "Potion"])
        storage = """public static ReadOnlySpan<ushort> General =>
        [
            017, 100, 101, // Zutaten
        ];
        public static ReadOnlySpan<ushort> Recipe => [ 102, 103 ];
        private static ReadOnlySpan<ushort> Unreleased => [ 999 ];"""
        self.assertEqual(importer.pkhex_spans(storage), {"General": [17, 100, 101], "Recipe": [102, 103]})
        pkx = {"de": "\ufeff" + de, "en": en, "8LA": storage}
        self.assertEqual(importer._derive_item(con, pkx), 4)       # Trank aus der PokéAPI, dazu drei neue (Trank doppelt fällt weg)
        rows = {r[0]: r for r in con.execute("SELECT id, name, tasche, spiele FROM item")}
        self.assertEqual(rows[17][3], "[24]")
        self.assertEqual(rows[importer.PKHEX_ITEM + 100][1:], ("Aprikoko", "Items", "[24]"))
        self.assertNotIn(importer.PKHEX_ITEM + 103, rows)
        page = """<table><tr><th>Item</th><th>Materials</th><th>Location</th><th>Notes</th></tr>
          <tr><td>Poké Ball</td><td>1x Apricorn<br>1x Tumblestone</td><td>Jubilife Village - Craftworks</td><td>Rank 1</td></tr></table>"""
        alt = {"legends-arceus": {"rezepte": page, "symbole": {"obsidianfieldlands": "[]"},
                                  "sammeln": {"jubilifevillage": '[{"type": "wisp", "iconLeft": "10%", "iconTop": "10%"}]'}}}
        en_de = importer.item_en_de(pkx)
        self.assertEqual(importer._derive_rezept(con, alt, en_de), 1)
        r = con.execute("SELECT item_id, item, zutaten, ort FROM rezept").fetchone()
        self.assertEqual(r, (importer.PKHEX_ITEM + 102, "Pokéball",
                             '[[1, "Aprikoko", %d], [1, "Glanzstein", %d]]' % (importer.PKHEX_ITEM + 100, importer.PKHEX_ITEM + 101),
                             "Jubeldorf – Craftworks"))
        self.assertEqual(importer._derive_karte(con, alt, en_de), 1)
        self.assertEqual(con.execute("SELECT karte, gebiet, art, nr FROM kartenobjekt").fetchone(),
                         ("jubilifevillage", "Jubeldorf", "irrlicht", 1))
        # 0.99.59: Hinweise auf Deutsch, Aufträge und Missionen mit Namen; ein Satz ohne Muster bleibt englisch
        con.execute("CREATE TABLE auftrag (spiel TEXT, nr INTEGER, name TEXT)")
        con.execute("INSERT INTO auftrag VALUES ('legends-arceus', 18, 'Eine Puppe, bitte')")
        con.execute("CREATE TABLE mission (spiel TEXT, nr INTEGER, name TEXT)")
        con.execute("UPDATE rezept SET hinweis = 'Obtained from Anvin as part of Request 18: Please! Make Me a Doll!'")
        con.execute("INSERT INTO zutat VALUES ('legends-arceus', 1, 'Aprikoko', ?)",
                    ('["In trees in Crimson Mirelands, Cobalt Coastlands, and Coronet Highlands", "Sold at Tuli\'s shop"]',))
        self.assertEqual(importer._rezepte_deutsch(con), 2)
        self.assertEqual(con.execute("SELECT hinweis FROM rezept").fetchone(), ("Von Anvin bei Auftrag 18 „Eine Puppe, bitte“",))
        self.assertEqual(json.loads(con.execute("SELECT fundorte FROM zutat").fetchone()[0]),
                         ["Bäume: Rotes Sumpfland, Kobalt-Küstenland und Kraterberg-Hochland", "Sold at Tuli's shop"])
        de = lambda t: altissimo.deutsch(t, {100: "Hundert"}, {7: "Sieben"})
        self.assertEqual(de("Reward for requests 95, 97, and 100 (all in the Daybreak update)"),
                         ("Belohnung für die Aufträge 95, 97 und 100 (seit Version 1.1)", True))
        self.assertEqual(de("Obtained during Request 100 and as a reward for Request 101 (both in the Daybreak update)"),
                         ("Während Auftrag 100 „Hundert“, Belohnung für Auftrag 101 (seit Version 1.1)", True))
        self.assertEqual(de("Obtained from Irida in Obsidian Fieldlands during Mission 7: The Frenzy"), ("Von Iria (Obsidian-Grasland) während Mission 7 „Sieben“", True))
        self.assertEqual(de("Obtained from Cyllene after attaining Survey Corps Rank 3"), ("Von Zelestis ab Rang 3 (Sterne) der Galaktik-Expedition", True))
        self.assertEqual(de("In the overworld, ores, and Ursaluna dig spots in all wilderness areas"),
                         ("frei in der Landschaft, Erzbrocken und Grabstellen von Ursaluna: alle Gebiete", True))
        self.assertEqual(de("In the Berry harvest on Jubilife farm"), ("Ernte auf den Feldern von Jubeldorf (Beeren)", True))
        self.assertEqual(de("Obtained from Mai in Obsidian Fieldlands during Mission 5: X"), ("Obtained from Mai in Obsidian Fieldlands during Mission 5: X", False))
        self.assertEqual(de("In trees in Unknown Place"), ("In trees in Unknown Place", False))
        self.assertEqual(de("N/A"), ("–", True))
        con.close()

    def test_bewaehrte_sets(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        sets = {9: {"pikachu": {"level": 93, "sets": [{"role": "Fast Attacker", "movepool": ["Fake Out", "Volt Tackle"],
                                                        "abilities": ["Lightning Rod"], "teraTypes": ["Water"]}]},
                    "kaputt": "kein Eintrag"},
                1: {"pikachu": {"level": 91, "moves": ["surf", "thunderbolt"]}}}
        self.assertEqual(importer._derive_moveset(con, sets), 2)
        rows = {r[0]: r for r in con.execute("SELECT gen, pokemon, rolle, attacken, faehigkeiten, level FROM moveset")}
        self.assertEqual(rows[9][1:], ("pikachu", "Fast Attacker", '["fakeout", "volttackle"]', '["Lightning Rod"]', 93))
        self.assertEqual(rows[1][2:4], ("", '["surf", "thunderbolt"]'))
        self.assertTrue(abruf.sets_url(1).endswith("random-battles/gen1/data.json"))
        self.assertTrue(abruf.sets_url(9).endswith("random-battles/gen9/sets.json"))

    def test_attacken_kurz_und_text(self):
        import sqlite3
        f = importer.move_short
        self.assertEqual(f(2, 0, 0, 0, [(2, 2)], 0, 0, 7, True), "Angriff +2 (selbst)")                 # Schwerttanz
        self.assertEqual(f(2, 0, 0, 0, [(2, -1)], 0, 0, 11, True), "Angriff −1 (Gegner)")              # Heuler
        self.assertEqual(f(6, 0, 0, 10, [(5, -1)], 0, 0, 10, False), "Sp.-Verteidigung −1 (Gegner, 10 %)")
        self.assertEqual(f(4, 4, 10, 0, None, 0, 0, 10, False), "verbrennt (10 %)")
        self.assertEqual(f(5, 6, 0, 0, [(2, 2)], 0, 0, 10, True), "verwirrt · Angriff +2 (Gegner)")     # Angeberei
        self.assertEqual(f(3, 0, 0, 0, None, 50, 0, 7, True), "heilt 50 % der KP")
        self.assertEqual(f(0, 0, 0, 0, None, 0, 0, 10, False), "")
        self.assertEqual(f(0, 0, 0, 0, None, 0, 0, 10, False, 30), "Gegner schreckt zurück (30 %)")    # Eisenschädel
        self.assertEqual(f(4, 4, 10, 0, None, 0, 0, 10, False, 10), "verbrennt (10 %) · Gegner schreckt zurück (10 %)")
        # Beschreibung: der neueste Text, aber nicht „kann nicht eingesetzt werden“, wenn es einen älteren gibt
        con = sqlite3.connect(":memory:")
        importer.import_csv(con, "moves", "id,identifier,generation_id,type_id,power,pp,accuracy,priority,target_id,damage_class_id,effect_id\n"
                                          "1,pound,1,1,40,35,100,0,10,2,1\n2,cut-move,1,1,50,30,100,0,10,2,1\n")
        importer.import_csv(con, "move_names", "move_id,local_language_id,name\n1,6,Klaps\n2,6,Alt\n")
        importer.import_csv(con, "move_flavor_text", "move_id,version_group_id,language_id,flavor_text\n1,18,6,Alter Text\n1,20,6,Neuer Text\n"
                                                     "2,18,6,Ein Hieb\n2,20,6,Diese Attacke kann nicht eingesetzt werden.\n")
        importer._derive_attacke(con, {})
        self.assertEqual(dict(con.execute("SELECT id, text FROM attacke")), {1: "Neuer Text", 2: "Ein Hieb"})

    def test_item_wirkung(self):
        f = importer.item_effect
        self.assertEqual(f("Restores 20 HP."), ("KP +20", 20))
        self.assertEqual(f("Restores HP to full and cures any status ailment and confusion."),
                         ("KP voll, heilt alle Statusprobleme und Verwirrung", 999))
        self.assertEqual(f("Revives with half HP, but lowers happiness."), ("belebt mit halben KP, senkt die Freundschaft", 50))
        self.assertEqual(f("Restores 10 PP for each move."), ("AP +10 (alle Attacken)", 10))
        self.assertEqual(f("Cures paralysis."), ("heilt Paralyse", None))
        self.assertEqual(f("Tries to catch a wild Pokémon.  Success rate is 1.5×."), ("Fangfaktor ×1,5", 1.5))
        self.assertEqual(f("Held: boosts Fire moves."), ("", None))

    def test_attacken_kurz_extra(self):
        """extra/attacken_kurz.json: Kennung → kurzer Text; gilt nur, wo die Metadaten nichts hergeben."""
        import sqlite3
        extra = importer.load_extra(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extra"))
        kurz = extra["attacken_kurz"]
        self.assertGreater(len(kurz), 100)
        for k, v in kurz.items():
            self.assertRegex(k, r"^[a-z0-9-]+$")
            self.assertTrue(isinstance(v, str) and 3 < len(v) < 110, k)
        con = sqlite3.connect(":memory:")
        importer.import_csv(con, "moves", "id,identifier,generation_id,type_id,power,pp,accuracy,priority,target_id,damage_class_id,effect_id\n"
                                          "1,protect,2,1,,10,,4,7,1,112\n2,swords-dance,1,1,,20,,0,7,1,51\n")
        importer.import_csv(con, "move_names", "move_id,local_language_id,name\n1,6,Schutzschild\n2,6,Schwerttanz\n")
        importer.import_csv(con, "move_meta", "move_id,meta_category_id,meta_ailment_id,min_hits,max_hits,min_turns,max_turns,drain,healing,"
                                              "crit_rate,ailment_chance,flinch_chance,stat_chance\n1,13,0,,,,,0,0,0,0,0,0\n2,2,0,,,,,0,0,0,0,0,0\n")
        importer.import_csv(con, "move_meta_stat_changes", "move_id,stat_id,change\n2,2,2\n")
        importer._derive_attacke(con, {}, {"protect": "schützt", "swords-dance": "gepflegt, gilt nicht"})
        self.assertEqual(dict(con.execute("SELECT id, kurz FROM attacke")), {1: "schützt", 2: "Angriff +2 (selbst)"})

    def test_auftrag(self):
        rows = [{"key": "attacke:1:AP", "name": "Klaps", "feld": "AP", "pokeapi": "35", "showdown": "40", "entscheidung": ""},
                {"key": "attacke:2:AP", "name": "Hieb", "feld": "AP", "pokeapi": "1", "showdown": "2", "entscheidung": ""},
                {"key": "attacke:3:AP", "name": "Alt", "feld": "AP", "pokeapi": "1", "showdown": "2", "entscheidung": "egal"}]
        t = aufgaben.task(rows)
        self.assertEqual((t["offen"], t["im_auftrag"]), (2, 2))
        self.assertIn("Kennung attacke:1:AP | Klaps | AP | PokéAPI: 35 | Showdown: 40", t["text"])
        self.assertNotIn("attacke:3:AP", t["text"])
        self.assertEqual(aufgaben.task(rows[2:])["text"], "")
        ans = 'Gern:\n```json\n{"pokedex-aufgaben": 1, "antworten": [{"key": "attacke:1:AP", "wert": "Showdown", "grund": "g"}, ' \
              '{"key": "attacke:2:AP", "wert": "unklar"}, {"key": "attacke:3:AP", "wert": "pokeapi"}, {"key": "x", "wert": "egal"}]}\n```'
        res = aufgaben.parse(ans, rows)
        self.assertEqual([(r["key"], r["wert"]) for r in res["uebernehmen"]], [("attacke:1:AP", "showdown")])
        self.assertEqual([r["warum"] for r in res["liegen"]], ["unklar", "schon entschieden", "unbekannte Kennung"])
        with self.assertRaises(ValueError):
            aufgaben.parse('{"antworten": []}', rows)

    def test_showdown_mod_champions(self):
        """0.99.103: Leser der Mod-Dateien von Champions (erfundene Ausschnitte)."""
        ls = showdown.learnsets("\tkeimling: {\n\t\tlearnset: {\n\t\t\trempler: [\"9M\"],\n\t\t\thieb: [\"9M\", \"9L1\"],\n\t\t},\n\t},\n"
                                "\tleer: {\n\t\teventOnly: true,\n\t},\n")
        self.assertEqual(ls, {"keimling": ["rempler", "hieb"]})
        fd = ("\ta: {\n\t\ttier: \"OU\",\n\t},\n\tb: {\n\t\tisNonstandard: \"Past\",\n\t\ttier: \"Illegal\",\n\t},\n"
              "\tc: {\n\t\ttier: \"Illegal\",\n\t},\n\td: {\n\t},\n")
        self.assertEqual(showdown.erlaubte_formen(fd), {"a", "d"})
        basis = "\ta: {\n\t\tnum: 1,\n\t},\n\tb: {\n\t\tisNonstandard: \"Past\",\n\t},\n\tc: {\n\t\tisNonstandard: \"CAP\",\n\t},\n"
        mod = "\ta: {\n\t\tinherit: true,\n\t\tisNonstandard: \"Past\",\n\t},\n\tb: {\n\t\tinherit: true,\n\t\tisNonstandard: null,\n\t},\n"
        self.assertEqual(showdown.erlaubte_items(basis, mod), {"b"})
        self.assertEqual([showdown.champions_ap(x) for x in (5, 10, 15, 20, 40)], [8, 12, 16, 20, 20])
        self.assertEqual(showdown.champions_ap(1, True), 1)
        kurz = "vergiftet · Initiative −1 (Gegner)"
        self.assertEqual(importer.mod_kurz(kurz, {"boosts": {"spe": -2}}, {"boosts": {"spe": -1}}), "vergiftet · Initiative −2 (Gegner)")
        self.assertEqual(importer.mod_kurz("friert ein (10 %)", {"chance": 0}, {"chance": 10}), "")
        self.assertEqual(importer.mod_kurz(kurz, {"chance": 20}, {}), kurz)          # nichts Eindeutiges: bleibt

    def test_champions_regeln(self):
        """0.99.106: Regeln, die bei Showdown als Programmtext stehen: Prüfsumme, gepflegter Text, Hinweis bei Änderungen."""
        eintrag = "\ta: {\n\t\tinherit: true,\n\t\tonHit() {\n\t\t\treturn %s;%s\n\t\t},\n\t},\n\tb: {\n\t\tbasePower: 50,\n\t},\n"
        a = showdown.programm(eintrag % ("1", ""))
        self.assertEqual(list(a), ["a"])                                              # nur Zahlen: kein Programmtext
        self.assertEqual(a, showdown.programm(eintrag % ("1", " // Kommentar")))
        self.assertNotEqual(a, showdown.programm(eintrag % ("2", "")))
        con = sqlite3.connect(":memory:")
        texte = {"champions/conditions": eintrag % ("1", "")}
        regeln = lambda summe: {"champions": {"status": {"a": {"programm": summe}}}}
        self.assertEqual(importer._mod_regeln_offen(con, texte, regeln(a["a"])), [])
        self.assertEqual(importer._mod_regeln_offen(con, texte, regeln("alt")), ["champions/conditions/a"])
        self.assertEqual(importer._mod_regeln_offen(con, texte, None), ["champions/conditions/a"])
        hinweis = dict(waechter.vergleichen({}, {"mod_regeln": ["champions/conditions/a"]}))
        self.assertIn("1 Regel bei Showdown neu oder geändert", hinweis["modregel:champions/conditions/a"])
        # die gepflegte Datei: jeder Eintrag mit Text, Kennungen mit Bindestrich wie in der PokéAPI
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extra", "champions_regeln.json"), encoding="utf-8") as f:
            r = json.load(f)["champions"]
        for teil in ("attacken", "faehigkeiten"):
            for k, v in r[teil].items():
                self.assertRegex(k, r"^[a-z0-9-]+$")
                self.assertTrue(v["text"].strip(), k)
        self.assertEqual(set(r["status"]), {"par", "slp", "frz"})
        self.assertIn("1/16", r["attacken"]["salt-cure"]["text"])
        self.assertEqual([importer.mega_name("Raichu", "raichu-mega-x"), importer.mega_name("Meganie", "meganium-mega"),
                          importer.mega_name("Psiaugon", "meowstic-male-mega", "Männlich")], ["Mega-Raichu X", "Mega-Meganie", "Mega-Psiaugon (Männlich)"])
        # neue Fähigkeit ohne deutschen Namen: der gepflegte, ein vorhandener bleibt
        con.executescript("CREATE TABLE abilities (id, identifier); CREATE TABLE ability_names (ability_id, local_language_id, name);"
                          "INSERT INTO abilities VALUES (1, 'neu'), (2, 'alt'); INSERT INTO ability_names VALUES (2, 6, 'Bleibt');")
        importer._namen_ergaenzen(con, {"champions": {"faehigkeiten": {"neu": {"name": "Neu"}, "alt": {"name": "Anders"}}}})
        self.assertEqual(con.execute("SELECT * FROM ability_names ORDER BY 1").fetchall(), [(1, 6, "Neu"), (2, 6, "Bleibt")])
        # Detailseite: Regel des Spiels neben dem Text der Hauptspiele, Beschreibung neuer Fähigkeiten in jedem Spiel
        from app.abfragen import detailseite
        con.execute("CREATE TABLE extra (name, inhalt)")
        self.assertEqual(detailseite._faehigkeit_regel(con, {"kennung": "champions"}, "healer"), ("", ""))
        con.execute("INSERT INTO extra VALUES ('champions_regeln', ?)", (json.dumps({"champions": r}),))
        self.assertIn("50 %", detailseite._faehigkeit_regel(con, {"kennung": "champions"}, "healer")[0])
        self.assertEqual(detailseite._faehigkeit_regel(con, {"kennung": "scarlet-violet"}, "healer"), ("", ""))
        self.assertEqual([detailseite._faehigkeit_regel(con, g, "dragonize")[1][:12] for g in ({"kennung": "champions"}, None)], ["Attacken vom"] * 2)

    def test_showdown(self):
        text = ("export const Moves = {\n\thyperbeam: {\n\t\tnum: 63,\n\t\taccuracy: 90,\n\t\tbasePower: 150,\n\t\tcategory: \"Special\",\n"
                "\t\tname: \"Hyper Beam\",\n\t\tpp: 5,\n\t\tpriority: 0,\n\t\tflags: {recharge: 1, protect: 1},\n\t\ttype: \"Normal\",\n\t},\n"
                "\tswift: {\n\t\tnum: 129,\n\t\taccuracy: true,\n\t\tbasePower: 60,\n\t\tcategory: \"Special\",\n\t\tname: \"Swift\",\n"
                "\t\tpp: 20,\n\t\tpriority: 0,\n\t\tflags: {},\n\t\ttype: \"Normal\",\n\t},\n};\n")
        mv = showdown.moves(text)
        self.assertEqual(mv["hyperbeam"]["basePower"], 150)
        self.assertIn("recharge", mv["hyperbeam"]["flags"])
        self.assertIs(mv["swift"]["accuracy"], True)
        self.assertEqual(showdown.sd_id("raichu-alola"), "raichualola")

    def test_spielname(self):
        self.assertEqual(importer.game_name(["Schwert: Die Insel der Rüstung", "Schild: Die Insel der Rüstung"]),
                         "Schwert / Schild: Die Insel der Rüstung")
        self.assertEqual(importer.game_name(["Rot", "Blau"]), "Rot / Blau")

    def test_csv_typen(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        importer.import_csv(con, "types", "id,identifier,generation_id,damage_class_id\n1,normal,1,2\n10002,shadow,3,\n")
        rows = con.execute("SELECT id, identifier, damage_class_id FROM types ORDER BY id").fetchall()
        self.assertEqual(rows, [(1, "normal", 2), (10002, "shadow", None)])

    def test_0_47_0_inhalt_der_raid_nester(self):
        """Raid-Nester: Pokémon je Nest aus RaidTables.cs (erfundene Tabelle), als Bilder im Kartenpunkt."""
        from app import abfragen, raidnester
        cs = """        public readonly RaidTemplateTable[] SwordNests = {
new RaidTemplateTable(0x1, 1, new []{
new RaidTemplate(25, new[]{35u, 20u, 0u, 0u, 0u}, 1, 0, 3, 0, false, 0),
new RaidTemplate(77, new[]{0u, 0u, 0u, 0u, 10u}, 4, 1, 4, 0, 25, true, 0),
}),
new RaidTemplateTable(0x2, 1, new []{
new RaidTemplate(26, new[]{0u, 0u, 5u, 0u, 0u}, 3, 0, 3, 0, false, 0),
}),
 };
        public readonly RaidTemplateTable[] ShieldNests = {
new RaidTemplateTable(0x1, 2, new []{
new RaidTemplate(25, new[]{35u, 20u, 0u, 0u, 0u}, 1, 0, 3, 0, false, 0),
new RaidTemplate(77, new[]{0u, 0u, 0u, 0u, 10u}, 4, 1, 4, 0, 25, true, 0),
}),
new RaidTemplateTable(0x2, 2, new []{
new RaidTemplate(25, new[]{0u, 0u, 5u, 0u, 0u}, 3, 0, 3, 0, false, 0),
}),
 };
        public readonly RaidTemplateTable[] SwordNestsEvent =
        {
new RaidTemplateTable(0x1, 1, new []{
new RaidTemplate(150, new[]{0u, 0u, 0u, 0u, 1u}, 5, 0, 3, 0, false, 0),
}),
 };"""
        t = raidnester.tables(cs)
        self.assertEqual(t["sw"][1], [(25, 0, 1, 2, False), (77, 1, 5, 5, True)])
        self.assertNotIn(150, [r[0] for v in t["sw"].values() for r in v])          # Event-Tabellen zählen nicht
        names = {25: "Pikachu", 26: "Raichu", 77: "Ponita"}
        txt = raidnester.den_text(t, 1, 2, names)
        self.assertEqual(txt.split("\n"), ["**Schwert und Schild:**", "Pikachu (1–2★), Ponita (Galar-Form, 5★, Gigadynamax)",
                                           "**Schwert, seltener Strahl:**", "Raichu (3★)", "**Schild, seltener Strahl:**", "Pikachu (3★)"])
        r = raidnester.parse([("wa", 10, 20, "Erfundenes Feld", 1, 2)], "wa", 458, 1064, tabs=t, names=names)
        self.assertIn("Ponita (Galar-Form", r["orte"][0][5])
        mons = {v: k for k, v in names.items()}
        pk, _, rest = abfragen.point_pics(r["orte"][0][5], "", mons, abfragen.names_rx(mons, True), {}, None)
        self.assertEqual(pk[1], [77, "Ponita", "Schwert und Schild", "Galar-Form, 5★, Gigadynamax"])
        self.assertEqual(rest, "**Ort:** Erfundenes Feld")


class Abgleich(TempData):
    def test_faellig(self):
        self.assertTrue(abruf.due())                     # ohne Datenbank immer
        open(db.pokeapi_path(), "w").close()
        at = datetime(2026, 11, 9, tzinfo=timezone.utc)
        store.save_json("sync.json", {"started": (at - timedelta(days=2)).isoformat(), "ok": True})
        self.assertFalse(abruf.due(at=at))
        self.assertTrue(abruf.due(at=at + timedelta(days=6)))
        abruf.save_settings({"auto": False})
        self.assertFalse(abruf.due(at=at + timedelta(days=30)))
        with self.assertRaises(ValueError):
            abruf.save_settings({"tage": "x"})

    def test_dateiliste_ohne_github(self):
        def fake(url, timeout=40, headers=None, raw=False):
            raise sources.FetchError(url, 403)
        log = []
        with mock.patch.object(sources, "fetch", fake), im_paket(abruf, "sleep", lambda s: None):
            src = abruf._Source("pokeapi", log.append)
            names, sha = abruf.csv_list(src, log.append)
        self.assertEqual(names, list(importer.NEEDED))
        self.assertEqual(sha, "")
        self.assertFalse(src.blocked)                    # 403 der GitHub-API heißt nur: keine Liste

    def test_sperre(self):
        def fake(url, timeout=40, headers=None, raw=False):
            raise sources.FetchError(url, 429)
        log = []
        with mock.patch.object(sources, "fetch", fake), im_paket(abruf, "sleep", lambda s: None):
            src = abruf._Source("showdown", log.append)
            self.assertIsNone(src.get("https://example.org/a"))
            self.assertIsNone(src.get("https://example.org/b"))
        self.assertTrue(src.blocked)
        self.assertEqual(src.n, 1)                       # nach der Sperre keine weitere Anfrage

    def test_verbindungstest_parallel(self):
        # alle Server gleichzeitig, jeder für sich nacheinander; Zeilen in der Reihenfolge der Abfragen, Fortschritt zählt mit
        seen = []
        def fake(url, timeout=40, encoding="", headers=None, raw=False, limit=None, data=None):
            self.assertTrue(limit)                          # jede Abfrage hat eine Gesamtzeit
            seen.append(url)
            return {"error": "", "status": 404, "server": "x", "text": "nicht da", "body": b""}
        stand, proben = {}, {}
        with mock.patch.object(sources, "request", fake), im_paket(abruf, "sleep", lambda s: None):
            lines = abruf.diagnose(proben, stand)
        self.assertEqual(stand["fertig"], stand["gesamt"])
        self.assertEqual(stand["laeuft"], [])
        self.assertEqual(len(seen), stand["gesamt"])
        self.assertGreater(stand["gesamt"], 100)
        heute = lines.index("== Heutige Quellen")
        self.assertTrue(lines[heute + 1].startswith("GitHub-API, Dateiliste PokéAPI: HTTP 404"))
        self.assertFalse(any(x.endswith(": keine Antwort") for x in lines))

    def test_verbindungstest_endet_trotz_haenger(self):
        stop = threading.Event()
        def fake(url, timeout=40, encoding="", headers=None, raw=False, limit=None):
            if "types.csv" in url:
                stop.wait(30)                               # hängt, bis der Test fertig ist
            return {"error": "", "status": 404, "server": "x", "text": "", "body": b""}
        try:
            with mock.patch.object(sources, "request", fake), im_paket(abruf, "sleep", lambda s: None), \
                 im_paket(abruf, "DIAG_HANG", 0.3):
                lines = abruf.diagnose({}, {})
        finally:
            stop.set()
        self.assertTrue(any(x.startswith("PokéAPI, types.csv") and "hängt" in x for x in lines))
        self.assertTrue(lines[-1].startswith("Abgebrochen:"))

    def test_verbindungstest_solo_quellen(self):
        katalog = ('<h3><span>Encounters</span></h3><h3>Evolutions</h3><h3>Versions</h3>'
                   '<a href="/export/encounters.json">JSON</a>'
                   '<a href="https://example.org/export/encounters.csv">Fremder Link</a>'
                   '<script>"<h3>Pokemon Forms</h3>"</script>')
        info = abruf.pokedb_export_info(katalog)
        self.assertIn("Encounters, Evolutions, Versions", info)
        self.assertIn("https://pokedb.org/export/encounters.json", info)
        self.assertIn("Download und Inhalt nicht geprüft", info)
        self.assertNotIn("example.org", info)
        self.assertNotIn("Pokemon Forms", info)
        self.assertIn("keine direkten CSV-/JSON-Links", abruf.pokedb_export_info("<h2>Encounters</h2>"))
        self.assertIn("keine passenden Exporttabellen", abruf.pokedb_export_info("<h1>Data Export</h1>"))

        seen = []

        def fake(url, **kw):
            seen.append(url)
            if url == abruf.POKEAPI_LARVITAR:
                status, t = 200, json.dumps([{"version_details": [
                    {"version": {"name": "shield"}, "encounter_details": [{"max_level": 30}]},
                ]}])
            else:
                status, t = (429 if url in (abruf.POKEDB_EXPORT, abruf.CSV_RAW + "types.csv") else 404), ""
            return {"error": "", "status": status, "server": "x", "text": t, "body": b""}

        with mock.patch.object(sources, "request", fake), im_paket(abruf, "sleep", lambda s: None):
            vorher = abruf.diagnose()
            nachher = abruf.diagnose()
        self.assertTrue(any("PokeDB, Exportkatalog: HTTP 429" in x for x in vorher))
        self.assertTrue(any("shield: belegt" in x and "violet: kein Eintrag in dieser Probe" in x for x in vorher))
        self.assertTrue(any("PokeDB, Exportkatalog: nicht gefragt, pokedb.org ruht" in x for x in nachher))
        self.assertTrue(any("PokéAPI, items.csv: nicht gefragt, raw.githubusercontent.com ruht" in x for x in vorher))
        self.assertEqual(seen.count(abruf.POKEDB_EXPORT), 1)
        self.assertNotIn(abruf.POKEDB_SCHEMA, seen)
        self.assertNotIn(abruf.CSV_RAW + "items.csv", seen)

    def test_verbindungstest_neue_solo_quellen_prueft_den_inhalt(self):
        def fang(version, **bedingungen):
            return {"versions": [version], "method": "Wild", "dlc": None, "needs_other_game": False,
                    "ended": False, "unverified": False} | bedingungen

        export = {"groups": [{"id": "SV", "versions": [{"code": "SL"}, {"code": "VL"}]}], "rows": [
            {"dex": 246, "cells": {"SV": [fang("SL"), fang("VL", ended=True)]}},
            {"dex": 371, "cells": {"SV": [fang("VL"), fang("SL", dlc="Erfunden", needs_other_game=True)]}},
        ]}
        antworten = (
            '{"data":[{"title":"Walking Wake","kindTxt":"Tera Raid Battles","stAt":"1","link":"page/1.html"}]}',
            gzip.compress(json.dumps(export).encode()),
            '{"games":["colosseum","xd","scarlet","violet"],"species":[246]}',
            '{"id":246,"forms":{"0":{"rows":[{"k":"wild","g":[2]},{"k":"outbreak","g":[3]}]}}}',
            '<div>野生での出現（赤）</div><div>野生での出現（青）</div><li>No.132 メタモン LV18</li>',
            'IF DEF(_BLUE)\n\tdb 18, DITTO\nELSE\n\tdb 30, DITTO\nENDC',
            'export const encounters_by_pokemon = {"Pikachu":[{version: "Red"},{version: "Blue"}]}',
            'IF DEF(_BLUE)\n\tdb 16, VULPIX\nENDC',
            'RockTunnelB1FWildMons:\n def_grass_wildmons 15\n db 18, DITTO\n end_grass_wildmons',
        )
        je_url = {probe[1]: antwort for probe, antwort in zip(abruf.SOLO_QUELLPROBEN, antworten, strict=True)}

        def fake(url, raw=False, **kw):
            antwort = je_url.get(url)
            return {"error": "", "status": 404 if antwort is None else 200, "server": "x",
                    "text": "" if raw else antwort or "", "body": antwort if raw and antwort else b""}

        with mock.patch.object(sources, "request", fake), im_paket(abruf, "sleep", lambda s: None):
            zeilen = abruf.diagnose()
        for titel, befund in zip((p[0] for p in abruf.SOLO_QUELLPROBEN), (
                "1 veröffentlichte Raid-Meldungen für Windewoge oder Eisenblatt",
                "(1 DLC, 1 mit Fremdspiel/Mehrspieler); Wildfänge im Basisspiel: Larvitar SL, Kindwurm VL",
                "colosseum (Index 0), xd (Index 1), scarlet (Index 2), violet (Index 3)",
                "Wildfänge bei Spielindizes 2",
                "Ditto: Blau",
                "DITTO: Level 18",
                "Rot 1, Blau 1",
                "VULPIX: Level 16",
                "Japanische Grastabelle; Ditto: Level 18",
        ), strict=True):
            zeile = next(z for z in zeilen if z.startswith(titel + ":"))
            self.assertTrue(zeile.endswith(befund), zeile)

        export["rows"][0]["cells"]["SV"].append(fang("scarlet-violet"))
        with self.assertRaisesRegex(ValueError, "unbekannter Edition"):
            abruf.living_form_dex_info(gzip.compress(json.dumps(export).encode()))

    def test_platzbedarf_formen_geschlechter_und_alter_export(self):
        raten = {25: 4, 128: 0, 215: 4}
        namen = {"25": ["Male", "Female", "Alola"], "128": ["", "Paldea Combat", "Paldea Aqua"],
                 "215": ["Male", "Female", "Hisui, Male", "Hisui, Female"]}
        self.assertEqual(livingformdex.platzbedarf(raten, namen),
                         {"arten": 3, "regional": 6, "sichtbar": 9, "geschlechter": 9, "katalog": 10})
        self.assertEqual(livingformdex.platzbedarf(raten, {}), {"arten": 3})

    def test_eventraid_abgleich_liest_offizielle_fenster_und_behaelt_daten(self):
        from app import eventraids
        from app.abruf import quellen

        at = datetime.fromisoformat("2026-12-04T12:00:00+00:00")
        index = json.dumps({"data": [
            {"title": "Challenge Walking Wake and Iron Leaves Now!", "kindTxt": "Tera Raid Battles",
             "stAt": "1796342400", "link": "page/491.html"},
            {"title": "A later Iron Leaves announcement", "kindTxt": "Tera Raid Battles",
             "stAt": "1896342400", "link": "page/492.html"},
        ]})
        meldung = """<h1>Event Schedule</h1>
          Friday, December 4, 2026, at 00:00 UTC to Thursday, January 7, 2027, at 23:59 UTC
          <h1>Featured Pokémon</h1>
          <h2>Pokémon Scarlet</h2>5-star Tera Raid Battles: Walking Wake
          <h2>Pokémon Violet</h2>5-star Tera Raid Battles: Iron Leaves
          <h1>What Is a Tera Raid Battle?</h1>"""
        st = {"sources": {}, "rest": {}}
        with mock.patch.object(sources, "fetch", side_effect=[index, meldung]) as netz, im_paket(abruf, "sleep", lambda _: None):
            quellen._eventraids(st, lambda _: None, at)
        self.assertEqual(netz.call_count, 2)
        daten = store.load_json(eventraids.DATEI, {})
        self.assertEqual([(w["art"], w["editionen"]) for w in daten["wege"]], [(1009, ["scarlet"]), (1010, ["violet"])])
        self.assertEqual(daten["wege"][0]["bis"], "2027-01-08T00:00:00+00:00")
        with mock.patch.object(sources, "fetch", side_effect=[index, "Anzeige ohne Raid-Termine"]), im_paket(abruf, "sleep", lambda _: None):
            quellen._eventraids(st, lambda _: None, at)
        self.assertFalse(st["sources"]["eventraids"]["ok"])
        self.assertEqual(store.load_json(eventraids.DATEI, {}), daten)

    def test_laufende_aktionen(self):
        """0.90.0: Hinweis auf allen Seiten nur für laufende Fenster, mit Kennungen zum Abgleich mit der Auswahl."""
        from datetime import datetime, timezone
        from app import eventraids
        store.save_json(eventraids.DATEI, {"wege": [
            {"art": 1009, "editionen": ["scarlet"], "ab": "2026-12-04T00:00:00+00:00", "bis": "2027-01-08T00:00:00+00:00", "weg": "Raid. Mehr."},
            {"art": 1010, "editionen": ["violet"], "ab": "2026-12-20T00:00:00+00:00", "bis": "2027-01-08T00:00:00+00:00", "weg": "Später"},
            {"art": 1009, "editionen": ["scarlet"], "ab": "2026-11-01T00:00:00+00:00", "bis": "2026-11-08T00:00:00+00:00", "weg": "Vorbei"}]})
        laufend = abfragen.laufende_aktionen(datetime(2026, 12, 7, tzinfo=timezone.utc))
        self.assertEqual([(a["art"], a["kennungen"], a["schluessel"]) for a in laufend],
                         [(1009, ["scarlet"], "1009-2027-01-08T00:00:00+00:00")])
        self.assertEqual(abfragen.laufende_aktionen(datetime(2027, 2, 1, tzinfo=timezone.utc)), [])

    def test_pokemongo_abgleich(self):
        """0.88.0: Veröffentlichte Arten aus PvPoke (Ditto und Ninjatom ergänzt), dazu was gerade in GO läuft."""
        werte = {"atk": 100, "def": 100, "hp": 100}
        liste = ([{"dex": art, "speciesId": f"art{art}", "baseStats": werte, "released": art != 3} for art in range(1, 601)]
                 + [{"dex": 132, "speciesId": "ditto", "baseStats": werte, "released": False}])
        attacken = [{"moveId": f"ATT{i}", "type": "normal", "power": 3, "energy": 0, "energyGain": 6, "turns": 1} for i in range(200)]
        events = [{"name": "Testtag", "heading": "Event", "start": "2026-12-01T10:00:00.000", "end": None, "link": "https://example.com/x"}]
        raids = [{"name": "Alolan Diglett", "tier": "1-Star Raids", "image": "https://cdn.example/pokemon_icons/pm50.fALOLA.icon.png"}]
        eier = [{"name": "Bulbasaur", "eggType": "1 km", "image": "https://cdn.example/pm1.icon.png"}]
        forschung = [{"text": "x", "rewards": [{"name": "Tangela", "image": "https://cdn.example/pm114.icon.png"},
                                               {"name": "Stardust", "image": "https://cdn.example/stardust.png"},
                                               {"name": "Meltan", "image": "https://cdn.example/poke_capture_0808_000_mf_n_00000000_f_n.png"}]}]
        # 0.99.26: je Liga eine Rangliste (erfunden), gekürzt gespeichert
        rang = [{"speciesId": f"art{i}", "score": 100 - i / 10, "scores": [1, 2, 3, 4, 5, 6], "moveset": ["ATT1", "ATT2", "ATT3"],
                 "matchups": [{"opponent": "art2", "rating": 700}] * 6, "counters": [{"opponent": "art3_shadow", "rating": 200}],
                 "stats": {"product": 1}} for i in range(1, 121)]
        bodies = [json.dumps(x).encode() for x in (liste, attacken, rang, rang, rang, raids, eier, forschung, events)]
        at, st = abruf.now(), {"sources": {}, "rest": {}}
        with mock.patch.object(sources, "fetch", side_effect=bodies), im_paket(abruf, "sleep", lambda _: None):
            abruf._pokemongo(st, lambda _: None, at)
        self.assertTrue(st["sources"]["pokemongo"]["ok"])
        daten = store.load_json(pokemongo.DATEI, {})
        self.assertIn(132, daten["arten"])
        self.assertIn(292, daten["arten"])
        self.assertNotIn(3, daten["arten"])
        self.assertEqual(daten["aktuell"], [{"art": 50, "weg": "Raid · 1-Star Raids"}, {"art": 1, "weg": "Ei · 1 km"},
                                            {"art": 114, "weg": "Feldforschung"}, {"art": 808, "weg": "Feldforschung"}])
        # 0.98.0: Formen und Attacken für das Spiel „Pokémon GO“, Einträge und Events für den Reiter „Aktuell“
        self.assertEqual(len(daten["formen"]), 599)
        self.assertEqual(len(daten["attacken"]), 200)
        self.assertEqual(sorted(daten["rang"]), ["10000", "1500", "2500"])
        self.assertEqual(daten["rang"]["1500"][0], {"id": "art1", "wertung": 99.9, "teile": [1, 2, 3, 4, 5, 6], "moveset": ["ATT1", "ATT2", "ATT3"],
                                                    "paarungen": [["art2", 700]] * 5, "konter": [["art3_shadow", 200]]})
        self.assertEqual(daten["liste"][0], {"teil": "raids", "art": 50, "form": "alola", "name": "Alolan Diglett",
                                             "gruppe": "1-Star Raids", "shiny": False, "wp": None})
        self.assertEqual([e["gruppe"] for e in daten["liste"] if e["teil"] == "research"], ["x", "x"])
        self.assertEqual(daten["events"], [{"name": "Testtag", "art": "Event", "ab": "2026-12-01T10:00:00.000", "bis": "", "link": ""}])
        # Eine zu kurze Liste ersetzt den letzten Stand nicht.
        with mock.patch.object(sources, "fetch", side_effect=[json.dumps(liste[:10]).encode()]), im_paket(abruf, "sleep", lambda _: None):
            abruf._pokemongo(st, lambda _: None, at)
        self.assertFalse(st["sources"]["pokemongo"]["ok"])
        self.assertEqual(store.load_json(pokemongo.DATEI, {}), daten)
        self.assertRaises(ValueError, pokemongo.auswerten, json.dumps([{"dex": "1", "released": True}]))

    def test_pokemongo_ligen(self):
        """0.99.26: Wertprodukt und Ligen. Vergleichswerte aus den Ranglisten von PvPoke (08.12.2026, stats in der Superliga mit
        den Standardwerten aus pokemon.json, defaultIVs cp1500): Melmetal (226/190/264) Level 15,5 mit 4/10/14 ergibt Angriff
        120,9, Verteidigung 105,1, KP 146, Produkt 1858; Azumarill (112/152/225) Level 43 mit 4/15/13 ergibt 2400.
        Bestes Azumarill der Superliga: 0/15/15 auf Level 45,5 mit 1499 WP (die bekannte Rang-1-Wahl)."""
        w = pokemongo.werte(226, 190, 264, 15.5, (4, 10, 14))
        self.assertEqual((w["ang"], w["vert"], w["kp"], round(w["produkt"])), (120.9, 105.1, 146, 1858))
        self.assertEqual(round(pokemongo.werte(112, 152, 225, 43, (4, 15, 13))["produkt"]), 2400)
        self.assertEqual((pokemongo.wp(226, 190, 264, 15.5, (4, 10, 14)), pokemongo.wp(112, 152, 225, 43, (4, 15, 13))), (1500, 1499))
        azu = pokemongo.liga(112, 152, 225, 1500)
        self.assertEqual((azu["beste"]["iv"], azu["beste"]["level"], azu["beste"]["wp"]), ([0, 15, 15], 45.5, 1499))
        self.assertEqual((azu["voll"]["level"], azu["voll"]["wp"]), (36.0, 1497))
        mewtu = pokemongo.liga(300, 182, 214, 10000)                                     # Meisterliga: keine Grenze
        self.assertEqual((mewtu["voll"]["level"], mewtu["beste"]["iv"], mewtu["voll"]["wp"]), (50, [15, 15, 15], 4724))
        self.assertIsNone(pokemongo.liga(300, 182, 214, 10))                             # schon Level 1 zu stark
        self.assertRaises(ValueError, pokemongo.rangliste, json.dumps([{"speciesId": "x", "score": 1}] * 10))

    def test_pokemongo_kennzahlen(self):
        """0.99.25: Kennzahlen der Attacken im Kampf gegen Trainer. Vergleichswerte aus moves.json von PvPoke (08.12.2026):
        Konter 8/+6/2 Runden, Lehmschuss 3/+9/2, Zielschuss 1/+5/1; Aquahaubitze 80/40, Fauna-Statue 100/45, Spukball 90/50."""
        from app import abfragen
        k = abfragen.go_kennzahlen
        self.assertEqual(k(8, 0, 6, 2, True), {"dpt": 4.0, "ept": 3.0, "dpe": None})
        self.assertEqual(k(3, 0, 9, 2, True), {"dpt": 1.5, "ept": 4.5, "dpe": None})
        self.assertEqual(k(1, 0, 5, 1, True), {"dpt": 1.0, "ept": 5.0, "dpe": None})
        self.assertEqual([k(*w, 0, 1, False)["dpe"] for w in ((80, 40), (100, 45), (90, 50))], [2.0, 2.22, 1.8])
        self.assertEqual(k(5, 0, 0, 0, False)["dpe"], None)                                    # ohne Energie keine Teilung

    def test_pokemongo_werte(self):
        """0.98.0: WP nach der Formel von PvPoke, Kennungen von PvPoke zu Formen und Attacken der PokéAPI, Crypto-Formen."""
        # Vergleichswerte: Bisaknosp (151/143/155) hat bei PvPoke level25CP 1002 (Level 25, Werte 0/0/0);
        # Mewtu (300/182/214) mit 15/15/15: 4178 auf Level 40, 4724 auf Level 50, im Raid 2294 bis 2387 (Level 20, ab 10/10/10)
        self.assertEqual(pokemongo.wp(151, 143, 155, 25, (0, 0, 0)), 1002)
        self.assertEqual([pokemongo.wp(300, 182, 214, lv) for lv in (40, 50)], [4178, 4724])
        self.assertEqual((pokemongo.wp(300, 182, 214, 20, (10, 10, 10)), pokemongo.wp(300, 182, 214, 20)), (2294, 2387))
        self.assertEqual(pokemongo.wp(1, 1, 1, 1), 10)                                       # mindestens 10
        self.assertRaises(ValueError, pokemongo.cpm, 56)
        self.assertRaises(ValueError, pokemongo.cpm, 1.25)
        self.assertEqual([pokemongo.kennung(k) for k in ("raichu_alolan", "nidoran_female", "charizard_mega_x", "typhlosion_hisuian")],
                         ["raichu-alola", "nidoran-f", "charizard-mega-x", "typhlosion-hisui"])
        self.assertEqual(pokemongo.attacke_kennung("HIDDEN_POWER_FIRE"), ["hidden-power-fire", "hidden-power", "hidden"])
        self.assertEqual(pokemongo.attacke_kennung("LOCK_ON_FAST")[0], "lock-on")
        self.assertEqual(pokemongo.attacke_kennung("SUPER_POWER"), ["superpower"])
        werte = {"atk": 10, "def": 10, "hp": 10}
        liste = [{"dex": a, "speciesId": f"a{a}", "baseStats": werte, "released": True, "tags": ["legendary"] if a == 1 else []}
                 for a in range(1, 501)] + [{"dex": 2, "speciesId": "a2_shadow", "baseStats": werte, "released": True}]
        formen = {f["id"]: f for f in pokemongo.formen(json.dumps(liste))}
        self.assertNotIn("a2_shadow", formen)
        self.assertEqual((formen["a2"]["crypto"], formen["a3"]["crypto"], formen["a1"]["marken"]), (True, False, ["legendary"]))
        self.assertEqual((formen["a1"]["extra"], formen["a3"]["extra"]), ([], []))
        # 0.99.91: Mega-Attacken „+“ (isMegaMove) und zusätzliche Lade-Attacken der Mega-Form (extraChargedMoves), wie in PvPoke
        liste[4]["extraChargedMoves"] = ["DISCHARGE_PLUS"]
        self.assertEqual({f["id"]: f for f in pokemongo.formen(json.dumps(liste))}["a5"]["extra"], ["DISCHARGE_PLUS"])
        attacken = [{"moveId": f"ATT{i}", "type": "normal", "power": 3, "energy": 0, "energyGain": 6, "turns": 1} for i in range(199)]
        attacken.append({"moveId": "DISCHARGE_PLUS", "name": "Discharge+", "type": "electric", "power": 50, "energy": 35, "energyGain": 0,
                         "turns": 1, "isMegaMove": True})
        att = {m["id"]: m for m in pokemongo.attacken(json.dumps(attacken))}
        self.assertEqual((att["DISCHARGE_PLUS"]["mega"], att["DISCHARGE_PLUS"]["schnell"], att["ATT1"]["mega"]), (True, False, False))
        self.assertEqual(pokemongo.attacke_kennung("DISCHARGE_PLUS")[1], "discharge")       # deutscher Name der Attacke, dazu „+“
        self.assertRaises(ValueError, pokemongo.formen, json.dumps(liste[:10]))
        self.assertRaises(ValueError, pokemongo.formen, json.dumps([{"dex": 1, "speciesId": "x", "baseStats": {}, "released": True}]))

    def test_livingformdex_abgleich_nur_editionsgenaue_wege(self):
        def weg(codes, methode="Wild", **bedingungen):
            return {"versions": list(codes), "method": methode, "place": "Testort", "dlc": None, "ended": False,
                    "needs_other_game": False, "unverified": False, "note": None, "until": None} | bedingungen

        gruppen = livingformdex.EDITIONEN
        export = {"groups": [{"id": g, "versions": [{"code": c} for c in codes]} for g, codes in gruppen.items()],
                  "meta": {"rows": 3}, "rows": [
                      {"id": "0001-0", "dex": 1, "form": "", "cells": {g: [weg(codes)] for g, codes in gruppen.items()}},
                      {"id": "0002-0", "dex": 2, "form": "", "cells": {"SV": [weg(["SL"], "Raid", dlc="The Teal Mask"),
                          weg(["VL"], ended=True), weg(["VL"], unverified=True), weg(["VL"], needs_other_game=True),
                          weg(["VL"], note="Nur ein bestimmter Port"), weg(["VL"], until="2099-01-01"),
                          weg(["VL"], dlc="Unbekannter Zusatz"), weg(["VL"], "In-game trade"), weg(["VL"], "Event")],
                          "XY": [weg(["X"], "Event", ended=True), weg(["Y"], "Event", ended=True, unverified=True)],
                          "LGPE": [weg(["GP"], "Event", ended=True)],
                          "GSC": [weg(["C"], "Static", note="Virtual Console")], "SwSh": [weg(["SH"], "Raid")]}},
                      {"id": "0003-0", "dex": 3, "name": "Testart", "form": "", "cells": {
                          "SV": [weg(["VL"], "Breed", place="Testart")]}},
                  ]}
        at, st = abruf.now(), {"sources": {}, "rest": {}}
        def abrufen(body):
            with mock.patch.object(sources, "fetch", return_value=body), im_paket(abruf, "sleep", lambda _: None):
                abruf._livingformdex(st, lambda _: None, at)
        abrufen(gzip.compress(json.dumps(export).encode()))
        self.assertTrue(st["sources"]["livingformdex"]["ok"])
        vorher = store.load_json(livingformdex.DATEI, {})
        daten = {(r["edition"], r["dlc"], r["weg"]): r["arten"] for r in vorher["wege"]}
        self.assertEqual([k for k, arten in daten.items() if 2 in arten], [("scarlet", "Die Türkisgrüne Maske", "Regulärer Tera-Raid")])
        self.assertEqual([k for k, arten in daten.items() if 3 in arten], [("violet", "", "Zucht")])
        self.assertTrue(vorher["eventarchiv"])
        archiv = {e: teile["basis"]["Frühere Eventverteilung"] for e, teile in vorher["hinweise"].items()
                  if "Frühere Eventverteilung" in teile.get("basis", {})}
        self.assertEqual(archiv, {"x": [2]})
        self.assertIn(("blue", "", "Wildfang"), daten)
        self.assertNotIn(("green-japan", "", "Wildfang"), daten)
        self.assertNotIn(("diamond", "", "Wildfang"), daten)  # Slot-2-Bedingungen fehlen im Export
        for kaputt in (b"kein gzip", gzip.compress(json.dumps(dict(export, rows=export["rows"][:1])).encode())):
            abrufen(kaputt)
            self.assertFalse(st["sources"]["livingformdex"]["ok"])
            self.assertEqual(store.load_json(livingformdex.DATEI, {}), vorher)
        abruf.rest_set(abruf.server_rest(livingformdex.EXPORT))
        with mock.patch.object(sources, "fetch") as netz:
            abruf._livingformdex(st, lambda _: None, at)
            netz.assert_not_called()

    def test_lesen_wartet_nicht_auf_volle_stuecke(self):
        class R:                                        # read1 gibt, was da ist; read(n) würde warten
            def __init__(self):
                self.parts = [b"a", b"b", b""]
            def read1(self, n):
                return self.parts.pop(0)
            def read(self, n):
                raise AssertionError("read statt read1")
        self.assertEqual(sources._read(R(), None), (b"ab", True))

    def test_tropfende_antwort_bricht_ab(self):
        class Slow:                                     # sendet endlos kleine Stücke, nie einen Abschluss
            def read(self, n):
                return b"x" * 10
        with mock.patch.object(sources.time, "monotonic", side_effect=[0, 1, 2, 100]):
            self.assertEqual(sources._read(Slow(), 50), (b"x" * 40, False))     # was bis dahin kam, als Teil
        class Done:
            def __init__(self):
                self.parts = [b"ab", b"cd", b""]
            def read(self, n):
                return self.parts.pop(0)
        self.assertEqual(sources._read(Done(), None), (b"abcd", True))

    def test_lauf_ohne_quellen_behaelt_alte_daten(self):
        def fake(url, timeout=40, headers=None, raw=False):
            raise sources.FetchError(url, 404)
        with mock.patch.object(sources, "fetch", fake), im_paket(abruf, "sleep", lambda s: None):
            self.assertTrue(abruf.run())
        st = store.load_json("sync.json", {})
        self.assertFalse(st["ok"])
        self.assertFalse(db.has_data())
        self.assertTrue(any("es fehlen" in x for x in st["log"]))


    def test_neubau_bewahrt_pkhex_bei_ausfall_und_erholt_sich(self):
        from app.abruf import lauf
        csvs = minidb.csvs()
        crypto = {"_crypto": {"xd": "Shadow = [\nnew(1, 100, XD) { Species = 1, Level = 5 }, // Test\n];"}}
        eingang = {"pkhex": crypto}
        st = {"sources": {}, "rest": {}}
        def abrufe(jobs):
            return {k: eingang.get(k) for k in jobs}
        with mock.patch.object(lauf, "_parallel", abrufe), mock.patch.object(lauf, "csv_list", return_value=(list(csvs), "abc")), \
                mock.patch.object(lauf, "cached_csvs", return_value=csvs), \
                mock.patch.multiple(importer, MIN_SPECIES=len(minidb.ARTEN), MIN_MOVES=len(minidb.ATTACKEN)):
            def bauen(force=False):
                return lauf._build(st, lambda _: None, force, abruf.now())
            self.assertTrue(bauen())
            vorher = Path(db.pokeapi_path()).read_bytes()
            eingang.clear()
            self.assertFalse(bauen(True))
            self.assertEqual(Path(db.pokeapi_path()).read_bytes(), vorher)
            # Ein Containerneustart kann nach dem Austausch der DB noch eine alte sync.json sehen.
            st["stand"] = {}
            st["stats"], st["built"] = {}, ""
            eingang["pkhex"] = crypto
            self.assertTrue(bauen())
            self.assertTrue(st["built"])
            self.assertGreater(st["stats"]["species"], 0)
            self.assertTrue(st["stand"]["pkhex"])
            with contextlib.closing(db.game()) as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM crypto").fetchone()[0], 1)
            self.assertEqual(Path(db.pokeapi_path()).read_bytes(), vorher)

    def test_bauprotokoll(self):
        """0.99.50: Teilschritte des Baus stehen im Stand, lange mit Dauer im Log; ein Schritt über der Hängergrenze steht einmal
        mit dem Stapel des bauenden Fadens im Log und im Register."""
        fehler._reg.update(dir=None, liste={}, gedruckt=set())
        zeilen = []
        with mock.patch.object(abruf.lauf, "BAU_LANG_S", 0):
            bau = abruf._Bauprotokoll(zeilen.append, haenger_s=0.05, blick_s=0.02)
            bau.schritt("Erfundener Schritt")
            self.assertEqual(abruf.STATE["step"], "Datenbank bauen: Erfundener Schritt")
            time.sleep(0.3)
            bau.schritt("Zweiter")
            bau.ende()
        haenger = [z for z in zeilen if "läuft seit" in z]
        self.assertEqual(len(haenger), 1)
        self.assertIn("Erfundener Schritt", haenger[0])
        self.assertIn("test_bauprotokoll", haenger[0])               # der Stapel zeigt, wo der Faden gerade steht
        self.assertTrue(any(z.startswith("Datenbank bauen: Erfundener Schritt in ") for z in zeilen))
        self.assertTrue(zeilen[-1].startswith("Datenbank bauen: zusammen "))
        self.assertEqual([(x["wo"], x["art"]) for x in fehler.liste()], [("Datenbank bauen", "Langsamer Schritt")])
        self.assertFalse(bau.waechter.join(1) or bau.waechter.is_alive())
        fehler._reg.update(dir=None, liste={}, gedruckt=set())

    def test_csv_zwischenspeicher(self):
        self.assertEqual(abruf.cached_csvs("abc"), {})
        abruf.save_csv_cache("abc", {"types": "id\n1\n"})
        self.assertEqual(abruf.cached_csvs("abc"), {"types": "id\n1\n"})
        self.assertEqual(abruf.cached_csvs("neu"), {})

    def test_0_45_0_speicherplatz(self):
        """Speicherplatz des Datenordners: Teile nach Größe, Karten nach Quelle und Karte, Kleines als Sonstiges (erfundene Dateien)."""
        import tempfile
        with tempfile.TemporaryDirectory() as d, mock.patch.object(abruf.db, "data_dir", lambda: d):
            def put(rel, n):
                p = os.path.join(d, *rel.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(bytes(n))
            put("pokeapi.db", 2_000_000)
            put("user.db", 5000)
            put("sync.json", 100)
            put("mapgenie/test.im.json", 300)
            put("mapgenie/kacheln/im/johto/3/0-0.png", 1_500_000)
            put("mapgenie/kacheln/im/johto/3/1-0.png", 500)
            put("mapgenie/kacheln/erfundenes-spiel/a/1-1.jpg", 40)
            r = abruf.disk_usage(force=True)
            self.assertEqual(r["gesamt"], 2_000_000 + 5000 + 100 + 300 + 1_500_500 + 40)
            self.assertEqual([t["name"] for t in r["teile"]], ["pokeapi.db", "mapgenie", "user.db", "sonst"])
            mg = r["teile"][1]
            self.assertEqual((mg["bytes"], mg["dateien"]), (1_500_840, 4))
            self.assertEqual([(t["titel"], t["bytes"]) for t in mg["teile"]],
                             [("HeartGold/SoulSilver: Weltkarten (im Browser umgewandelt)", 1_500_500),
                              ("Kartendaten (Punkte, Orte)", 300), ("Map Genie: erfundenes-spiel", 40)])
            self.assertEqual(mg["teile"][0]["teile"][0]["name"], "johto")
            self.assertIs(abruf.disk_usage(), r)            # zwischengespeichert
        abruf._disk.update(at=0.0, data=None)

    def test_speicherplatz_nur_eine_zaehlung(self):
        """0.99.50: Fragen mehrere zugleich (Einstellungen laden während des Abgleichs neu), zählt nur eine; die anderen
        bekommen ihr Ergebnis. Neu zählen auf Wunsch zählt trotzdem neu."""
        import tempfile
        from app.abruf import medien
        echt, zaehlungen, tor = medien._du, [], threading.Event()

        def langsam(p):
            zaehlungen.append(p)
            tor.wait(5)
            return echt(p)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(abruf.db, "data_dir", lambda: d), \
                mock.patch.object(medien, "_du", langsam):
            with open(os.path.join(d, "user.db"), "wb") as f:
                f.write(bytes(10))
            abruf._disk.update(at=0.0, data=None)
            ergebnisse = []
            faeden = [threading.Thread(target=lambda: ergebnisse.append(abruf.disk_usage())) for _ in range(4)]
            for t in faeden:
                t.start()
            time.sleep(0.2)
            tor.set()
            for t in faeden:
                t.join(5)
            self.assertEqual(len(ergebnisse), 4)
            self.assertEqual(len(zaehlungen), 1)                # ein Eintrag im Ordner, also genau eine Zählung
            self.assertTrue(all(r is ergebnisse[0] for r in ergebnisse))
            abruf.disk_usage(force=True)
            self.assertEqual(len(zaehlungen), 2)
        abruf._disk.update(at=0.0, data=None)


class Server(TempData):
    def test_host(self):
        for h in ("127.0.0.1:8789", "server", "server:8789", "pokedex.home.arpa", "localhost", "[::1]:8789"):
            self.assertTrue(server.host_allowed(h, ""), h)
        self.assertFalse(server.host_allowed("evil.example.com", ""))
        self.assertTrue(server.host_allowed("dex.example.com", ".example.com"))

    def test_teams(self):
        db.migrate()
        with self.assertRaises(ValueError):
            server.save_team({"name": "", "mitglieder": [1]})
        r = server.save_team({"name": "  Hisui  Team ", "mitglieder": [1, 2, "3", 4, 5, 6, 7], "fest": [2, 9], "gewichte": {"tempo": 5, "x": 1}})
        t = server.teams()[0]
        self.assertEqual((t["id"], t["name"], t["mitglieder"], t["fest"], t["gewichte"]), (r["id"], "Hisui Team", [1, 2, 3, 4, 5, 6], [2], {"tempo": 5.0}))
        server.delete_team({"id": r["id"]})
        self.assertEqual(server.teams(), [])

    def test_alte_userdb_bekommt_neue_spalten(self):
        import sqlite3
        os.makedirs(self.dir, exist_ok=True)
        con = sqlite3.connect(db.user_path())
        con.execute("CREATE TABLE team (id INTEGER PRIMARY KEY, name TEXT NOT NULL, spiel TEXT, mitglieder TEXT NOT NULL, fest TEXT, gewichte TEXT, geaendert TEXT)")
        con.execute("INSERT INTO team (name, mitglieder) VALUES ('alt', '[25]')")
        con.commit()
        con.close()
        db.migrate()
        t = server.teams()[0]
        self.assertEqual((t["name"], t["mitglieder"], t["details"]), ("alt", [25], {}))

    def test_team_mit_level_und_attacken(self):
        db.migrate()
        r = server.save_team({"name": "A", "mitglieder": [1, 2], "details": {"1": {"level": "250", "attacken": [5, 6, 7, 8, 9]}, "3": {"level": 5}}})
        t = server.teams()[0]
        # alte Form {id: ...} wird zur Liste je Platz
        self.assertEqual(t["details"], [{"level": 100, "attacken": [5, 6, 7, 8]}, {"level": None, "attacken": []}])
        with self.assertRaises(ValueError):
            server.save_team({"id": r["id"], "name": "A", "mitglieder": [1], "details": {"1": {"level": "x"}}})
        # dasselbe Pokémon zweimal, mit eigenem Level je Platz
        server.save_team({"id": r["id"], "name": "A", "mitglieder": [1, 1], "details": [{"level": 5}, {"level": 50, "attacken": [3]}]})
        t = server.teams()[0]
        self.assertEqual((t["mitglieder"], [d["level"] for d in t["details"]]), ([1, 1], [5, 50]))

    def test_favoriten(self):
        db.migrate()
        server.set_favorite({"spiel": "legends-arceus", "id": 25})
        server.set_favorite({"spiel": "legends-arceus", "id": 25})
        server.set_favorite({"spiel": "red-blue", "id": 1})
        con = db.user()
        try:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM favorit").fetchone()[0], 2)
        finally:
            con.close()
        server.set_favorite({"spiel": "legends-arceus", "id": 25, "an": False})
        self.assertEqual([f["form"] for f in server.export()["favoriten"]], [1])

    def test_gefangen_und_einlesen(self):
        db.migrate()
        server.set_mark("gefangen", {"spiel": "legends-arceus", "id": [403, 404, 25]})
        server.set_mark("gefangen", {"spiel": "legends-arceus", "id": 25, "an": False})
        self.assertEqual(server.marked("gefangen", "legends-arceus"), [403, 404])
        server.save_team({"name": "Erfunden", "spiel": "legends-arceus", "mitglieder": [1, 4], "details": [{"level": 7}, {}]})
        dump = json.loads(json.dumps(server.export()))
        self.assertEqual(len(dump["gefangen"]), 2)
        server.set_mark("gefangen", {"spiel": "x", "id": 9})
        server.delete_team({"id": server.teams()[0]["id"]})
        r = server.restore(dump)
        self.assertEqual((r["teams"], r["gefangen"]), (1, 2))
        self.assertEqual(server.marked("gefangen", "x"), [])
        self.assertEqual(server.teams()[0]["details"][0]["level"], 7)
        self.assertTrue(any(f.startswith("vor-einlesen-") for f in os.listdir(os.path.join(self.dir, "sicherung"))))
        with self.assertRaises(ValueError):
            server.restore({"teams": []})

    def test_schillernd(self):
        db.migrate()
        server.set_mark("schillernd", {"spiel": "legends-arceus", "id": 25})
        self.assertEqual(server.marked("gefangen", "legends-arceus"), [25])          # schillernd heißt auch gefangen
        self.assertEqual(server.marked("schillernd", "legends-arceus"), [25])
        server.set_mark("gefangen", {"spiel": "legends-arceus", "id": 403})
        server.transfer({"von": "legends-arceus", "nach": "pokemon-home", "ids": [25, 403]})
        self.assertEqual(server.marked("schillernd", "pokemon-home"), [25])
        self.assertEqual(server.marked("schillernd", "legends-arceus"), [])
        dump = json.loads(json.dumps(server.export()))
        self.assertEqual([r["form"] for r in dump["schillernd"]], [25])
        server.set_mark("gefangen", {"spiel": "pokemon-home", "id": 25, "an": False})
        self.assertEqual(server.marked("schillernd", "pokemon-home"), [])            # nicht mehr gefangen: auch nicht schillernd
        server.restore(dump)
        self.assertEqual(server.marked("schillernd", "pokemon-home"), [25])

    def test_grosse_itembilder(self):
        import sqlite3
        con = sqlite3.connect(os.path.join(self.dir, "pokeapi.db"))
        con.execute("CREATE TABLE spiel (id INTEGER, kennung TEXT)")
        con.executemany("INSERT INTO spiel VALUES (?, ?)", [(24, "legends-arceus"), (25, "scarlet-violet"), (1, "red-blue")])
        con.execute("CREATE TABLE item (id INTEGER, en TEXT, spiele TEXT, tasche TEXT, unfertig INTEGER, kennung TEXT)")
        con.executemany("INSERT INTO item VALUES (?, ?, ?, ?, 0, ?)", [
            (1, "Poké Ball", "[1, 24, 25]", "Bälle", "poke-ball"), (2, "Gigaton Ball", "[24]", "Bälle", "pkhex-1"),
            (3, "Potion", "[1]", "Medizin", "potion"), (4, "TM01", "[25]", "Maschinen", "tm01"), (5, "", "[25]", "Medizin", "x")])
        con.commit()
        con.close()
        self.assertEqual(abruf.media_ids("itemhq"), {1: ("sv/pokeball", "legends/pokeball", "pokeball"),
                                                     2: ("legends/gigatonball", "sv/gigatonball", "gigatonball")})
        self.assertEqual(sorted(abruf.media_ids("itembild")), [1, 3, 5])           # PKHeX-Items haben kein Bild bei der PokéAPI

    def test_gefunden(self):
        db.migrate()
        server.set_found({"spiel": "legends-arceus", "karte": "erfundene-karte", "objekt": ["irrlicht:1:2", "vers:3:4"]})
        server.set_found({"spiel": "legends-arceus", "karte": "erfundene-karte", "objekt": "vers:3:4", "an": False})
        server.set_found({"spiel": "scarlet-violet", "karte": "mg-erfunden", "objekt": "mg:7"})
        self.assertEqual(server.found("legends-arceus"), {"erfundene-karte": ["irrlicht:1:2"]})
        with self.assertRaises(ValueError):
            server.set_found({"spiel": "x", "karte": "", "objekt": "a"})
        dump = json.loads(json.dumps(server.export()))
        self.assertEqual(len(dump["gefunden"]), 2)
        old = {k: v for k, v in dump.items() if k != "gefunden"}           # ältere Sicherung ohne gefundene Symbole
        server.restore(old)
        self.assertEqual(server.found("scarlet-violet", "mg-erfunden"), {"mg-erfunden": ["mg:7"]})
        server.set_found({"spiel": "x", "karte": "k", "objekt": "o"})
        server.restore(dump)
        self.assertEqual(server.found("x"), {})

    def test_werte_alt(self):
        # frühere Basiswerte aus den Showdown-Mods: Gen 1 mit Spezial, Gen 5 erbt den Wert aus Gen 5, Gen 6 ist heute
        import sqlite3
        from app import abfragen, importer, showdown
        gen1 = "export const Pokedex = {\n\terfundon: {\n\t\tinherit: true,\n\t\tbaseStats: { hp: 40, atk: 50, def: 60, spa: 70, spd: 70, spe: 80 },\n\t},\n};"
        gen5 = "export const Pokedex = {\n\terfundon: {\n\t\tinherit: true,\n\t\tbaseStats: { hp: 40, atk: 50, def: 60, spa: 65, spd: 75, spe: 80 },\n\t},\n};"
        self.assertEqual(showdown.mod_stats(gen1)["erfundon"]["spa"], 70)
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE form (id INTEGER, kennung TEXT, kp INTEGER, ang INTEGER, vert INTEGER, spang INTEGER, spvert INTEGER, init INTEGER)")
        con.execute("INSERT INTO form VALUES (1, 'erfundon', 40, 50, 60, 85, 75, 80)")
        n = importer._derive_werte_alt(con, {1: showdown.mod_stats(gen1), 2: {}, 5: showdown.mod_stats(gen5)})
        got = {g: v for _, g, *v in con.execute("SELECT * FROM werte_alt")}
        self.assertEqual(n, 5)                                   # Gen 1, 2, 3, 4, 5; Gen 6 bis 8 wie heute
        self.assertEqual(got[1], [40, 50, 60, 70, 70, 80])
        self.assertEqual(got[3], [40, 50, 60, 65, 75, 80])
        D = type("D", (), {"stats_past": {1: got}})()
        f = {"id": 1, "werte": [40, 50, 60, 85, 75, 80], "summe": 390}
        self.assertEqual(abfragen.form_stats(D, f, 1), ([40, 50, 60, 70, 70, 80], 300))     # Spezial zählt einmal
        self.assertEqual(abfragen.form_stats(D, f, 9), (f["werte"], 390))
        con.close()

    def test_mapgenie_karte(self):
        os.makedirs(os.path.join(self.dir, "mapgenie"))
        abruf.store.save_json("mapgenie/scarlet-violet.json", {"spiel": "scarlet-violet", "am": "2026-11-11", "karten": [
            {"slug": "erfunden", "titel": "Erfunden", "kacheln": "spiel/erfunden/{z}/{x}/{y}.png", "min_zoom": 9, "max_zoom": 12, "orte": []}]})
        self.assertEqual(abruf.mg_maps("the-teal-mask")["karten"][0]["slug"], "erfunden")       # Erweiterung: Karte des Hauptspiels
        self.assertIsNone(abruf.mg_maps("red-blue"))                                              # noch nicht geladen
        from app import mapgenie as _mg
        self.assertEqual(_mg.slugs("red-blue"), ("pokemon-red-blue-yellow",))
        self.assertEqual(_mg.slugs("sword-shield"), ())                                          # gibt es dort nicht
        self.assertEqual(_mg.SHARE["yellow"], "red-blue")
        # pokemoncompletion: Karte in derselben Form, Schwester-Edition sieht sie, Kacheln zu 512 auf eigener Stufe
        from app import pkcompletion as _pc
        data = {"interactiveMap": {"dim": {"w": 2048, "h": 1024}, "cropSize": 512},
                "locations": [{"name": "Erfundenstadt", "pos": [-64, 128]}],
                "categories": [{"id": "battle", "list": [{"uid": 7, "name": "Trainer Test", "location": "Route 1", "pos": [[-32, 64], [-96, 192]]}]}]}
        m = _pc.parse(json.dumps(data), "crystal")
        self.assertEqual((m["min_zoom"], m["max_zoom"], m["kachel"]), (2, 3, 512))
        self.assertEqual(sorted(o[0] for o in m["orte"]), [7000, 7001, 10_000_000])
        x, y = _mg.project(*[o for o in m["orte"] if o[0] == 7000][0][2:4], 3)
        self.assertAlmostEqual(x, 64 * 2, places=2)            # M = 1: ein Kartenpunkt sind zwei Pixel
        self.assertAlmostEqual(y, 32 * 2, places=2)
        self.assertEqual(_pc.tile(m, 3, 3, 1)[0], "pc/crystal/1_3_1.png")
        self.assertIsNone(_pc.tile(m, 3, 4, 0))
        self.assertEqual(_pc.tile(m, 2, 1, 0)[0], "pc/crystal/2_1_0.png")
        self.assertEqual(len(_pc.tile_list(m)), 8 + 2)
        abruf.store.save_json("mapgenie/crystal.json", {"spiel": "crystal", "am": "2026-11-11", "quelle": "pokemoncompletion", "karten": [m]})
        self.assertEqual(abruf.mg_maps("gold-silver")["karten"][0]["quelle"], "pokemoncompletion")
        self.assertEqual(abruf._tile_of(m, 3, 0, 0)[1], "https://pokemonmap.b-cdn.net/crystal/1_0_0.png?v=1")
        # IGN: Einheitsquadrat auf der ganzen Welt, Kacheln {z}/{x}-{y}; Punkte aus __NEXT_DATA__
        from app import ign as _ign
        nd = {"props": {"pageProps": {"page": {"map": {
            "width": 0.5, "height": 1, "minZoom": 2, "maxZoom": 3, "mapName": "Erfunden",
            "tilesets": ["https://oyster.ignimgs.com/ignmedia/wikimaps/spiel/karte/{z}/{x}-{y}.jpg"],
            "types": [{"typeSlug": "location", "typeName": "Location", "markers": [
                {"lat": -0.25, "lng": 0.25, "markerName": "Erfundenstadt"}]}, {"typeSlug": "gym", "typeName": "Gym", "markers": []}]}}}}}
        page = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(nd)}</script></html>'
        g = _ign.parse(page, "galar")
        self.assertEqual((g["slug"], g["min_zoom"], g["max_zoom"], len(g["orte"])), ("ign-galar", 2, 3, 1))
        self.assertEqual(g["gruppen"][0]["kategorien"][0]["titel"], "Orte")
        x, y = _mg.project(g["orte"][0][2], g["orte"][0][3], 2)
        self.assertAlmostEqual(x, 0.25 * 1024, places=1)
        self.assertAlmostEqual(y, 0.25 * 1024, places=1)
        self.assertEqual(_ign.tile(g, 2, 1, 3), ("ign/galar/2/1-3.jpg", "https://oyster.ignimgs.com/ignmedia/wikimaps/spiel/karte/2/1-3.jpg"))
        self.assertIsNone(_ign.tile(g, 2, 2, 0))                 # Breite 0,5: bei Stufe 2 nur zwei Kacheln quer
        self.assertEqual(len(_ign.tile_list(g)), 2 * 4 + 4 * 8)
        self.assertIsNone(_ign.parse("<html></html>", "galar"))
        # Pokopia: eigenes Spiel ohne PokéAPI-Eintrag, Karte bei Map Genie
        import sqlite3
        from app import importer as _imp
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE versions (id INTEGER, version_group_id INTEGER, identifier TEXT)")
        con.execute('CREATE TABLE version_groups (id INTEGER, identifier TEXT, generation_id INTEGER, "order" INTEGER)')
        con.execute("INSERT INTO versions VALUES (1, 1, 'red')")
        con.execute("INSERT INTO version_groups VALUES (1, 'red-blue', 1, 1)")
        _imp._derive_spiel(con)
        self.assertEqual(con.execute("SELECT id, name, reihenfolge FROM spiel WHERE kennung = 'pokopia'").fetchone(), (1000, "Pokopia", 2))
        self.assertEqual(_mg.slugs("pokopia"), ("pokopia",))
        # mehrere Quellen je Spiel: Map Genie und IGN erscheinen zusammen
        abruf._save_maps("sword-shield", "ign", [g])
        self.assertEqual([k["slug"] for k in abruf.mg_maps("sword-shield")["karten"]], ["ign-galar"])
        f = os.path.join(self.dir, "mapgenie", "kacheln", "spiel", "erfunden", "10", "1", "2.png")
        os.makedirs(os.path.dirname(f))
        open(f, "wb").write(b"\x89PNG\r\n\x1a\n")
        self.assertEqual(abruf.mg_tile("scarlet-violet", "erfunden", 10, 1, 2), f)
        self.assertIsNone(abruf.mg_tile("scarlet-violet", "erfunden", 3, 1, 2))                   # Zoom außerhalb
        self.assertIsNone(abruf.mg_tile("scarlet-violet", "andere", 10, 1, 2))
        from app import mapgenie
        # Endung getrennt angegeben; Grenzen fehlen: aus den Orten; Kachelliste weite Stufen zuerst
        self.assertEqual(mapgenie.tile_ok("spiel/k/{z}/{x}/{y}", 9, 1, 2, "webp"), "spiel/k/9/1/2.webp")
        b = mapgenie.bounds_of({"orte": [[1, 1, 0.5, -0.5, "", ""], [2, 1, 1.0, -0.2, "", ""]]})
        self.assertTrue(b[0] < -0.5 and b[1] < 0.5 and b[2] > -0.2 and b[3] > 1.0)
        ts = mapgenie.tile_list({"bounds": [-1.4, 0, 0, 1.4], "min_zoom": 9, "max_zoom": 12}, 11)
        self.assertEqual((ts[0][0], ts[-1][0], len(ts)), (9, 11, 4 + 16 + 64))
        self.assertEqual(mapgenie.tile_ok("za/lumiose/day-v2/{z}/{y}/{x}.jpg", 9, 1, 2), "za/lumiose/day-v2/9/2/1.jpg")
        # ein einzelnes 403 heißt „Kachel gibt es nicht“, erst viele nacheinander lassen Map Genie ruhen
        calls = []
        def deny(url, **kw):
            calls.append(url)
            raise abruf.sources.FetchError("verboten", 403)
        with mock.patch.object(abruf.sources, "fetch", deny), im_paket(abruf, "MG_TILE_PAUSE", 0):
            self.assertIsNone(abruf.mg_tile("scarlet-violet", "erfunden", 10, 3, 3, pause=0))
            self.assertEqual(abruf.mg_status()["ruht"], "")
            for x in range(4, 4 + abruf.MG_403_MAX):
                abruf.mg_tile("scarlet-violet", "erfunden", 10, x, 3, pause=0)
            self.assertNotEqual(abruf.mg_status()["ruht"], "")
            # 0.58.0: die Ruhe steht in ruhe.json und gilt nach einem Neustart weiter (vorher nur im Speicher)
            abruf._REST.clear()
            self.assertNotEqual(abruf.mg_status()["ruht"], "")
            n = len(calls)
            self.assertIsNone(abruf.mg_tile("scarlet-violet", "erfunden", 10, 900, 3, pause=0))
            self.assertEqual(len(calls), n)                       # ruhende Quelle wird nicht gefragt
        abruf.rest_clear()
        abruf._mg.update(n403=0, miss=set())
        # kommt eine bekannte Kachel noch, fehlen nur Kacheln am Rand: keine Pause
        def edge(url, **kw):
            if url.endswith("/ok.png"):
                return b"\x89PNG\r\n\x1a\n"
            raise abruf.sources.FetchError("verboten", 403)
        abruf._mg["ok"] = "spiel/ok.png"
        with mock.patch.object(abruf.sources, "fetch", edge):
            for x in range(20, 20 + 2 * abruf.MG_403_MAX):
                abruf.mg_tile("scarlet-violet", "erfunden", 10, x % 1024, 5, pause=0)
            self.assertEqual(abruf.mg_status()["ruht"], "")
        abruf.rest_clear()
        abruf._mg.update(n403=0, miss=set(), ok="")
        # der Vorrat holt alle Stufen: erst bis eine unter der größten, dann die größte
        abruf.store.save_json("mapgenie/scarlet-violet.json", {"spiel": "scarlet-violet", "am": "2026-11-11", "karten": [
            {"slug": "erfunden", "titel": "Erfunden", "kacheln": "spiel/erfunden/{z}/{x}/{y}.png", "min_zoom": 9, "max_zoom": 10,
             "bounds": [-1.4, 0, 0, 1.4], "orte": []}]})
        asked = []
        with im_paket(abruf, "mg_tile", lambda s, k, z, x, y, **kw: asked.append(z)), im_paket(abruf, "sleep", lambda t: None):
            abruf.mg_stock()
        self.assertEqual(max(asked), 10)
        self.assertTrue(abruf.mg_status()["vorrat"]["scarlet-violet/erfunden"]["ganz"])
        # 0.39: der Stand übersteht den Neustart; ist die Karte ganz durchgesehen, fragt die Oberfläche nicht mehr nach
        self.assertIn("scarlet-violet/erfunden", abruf.store.load_json(abruf.VORRAT_FILE, {}))
        abruf._mg["vorrat"]["scarlet-violet/erfunden"]["fertig"] = True
        with mock.patch.object(abruf.sources, "fetch", deny):
            calls.clear()
            self.assertIsNone(abruf.mg_tile("scarlet-violet", "erfunden", 10, 510, 510))
            self.assertEqual(calls, [])
        abruf._mg["vorrat"].clear()
        # fehlende Kacheln (einzelnes 403) stehen mit Datum in fehlt.json; bei einer Sperre werden sie wieder vergessen
        abruf.rest_clear()
        abruf._mg.update(n403=0, miss=set(), miss_am={}, r403=[])
        with mock.patch.object(abruf.sources, "fetch", deny):
            abruf.mg_tile("scarlet-violet", "erfunden", 10, 508, 508, pause=0)
            self.assertIn("spiel/erfunden/10/508/508.png", abruf._mg["miss_am"])
            for x in range(abruf.MG_403_MAX):
                abruf.mg_tile("scarlet-violet", "erfunden", 10, 508 + x % 4, 509 + x // 4, pause=0)
        self.assertNotEqual(abruf.mg_status()["ruht"], "")
        self.assertEqual(abruf._mg["miss_am"], {})
        abruf.rest_clear()
        abruf._mg.update(n403=0, miss=set(), miss_am={}, r403=[])

    def test_0_39_0_schwester_karten(self):
        # Gold/Silber: eigene Karte von DittoBase vorn, von Kristall nur die Karten anderer Quellen
        os.makedirs(os.path.join(self.dir, "mapgenie"), exist_ok=True)

        def save(spiel, suf, slug, quelle):
            abruf.store.save_json(f"mapgenie/{spiel}{suf}.json", {"am": "2026-11-12", "karten": [
                {"slug": slug, "titel": slug, "quelle": quelle, "orte": []}]})
        save("crystal", ".pc", "pc-crystal", "pokemoncompletion")
        save("crystal", ".db", "db-crystal", "dittobase")
        self.assertEqual([k["slug"] for k in abruf.mg_maps("gold-silver")["karten"]], ["pc-crystal", "db-crystal"])
        save("gold-silver", ".db", "db-gold-silver", "dittobase")
        d = abruf.mg_maps("gold-silver")
        self.assertEqual((d["spiel"], [k["slug"] for k in d["karten"]]), ("gold-silver", ["db-gold-silver", "pc-crystal"]))
        self.assertEqual([k["slug"] for k in abruf.mg_maps("crystal")["karten"]], ["pc-crystal", "db-crystal"])
        # Item-Namen aus dem PokéWiki ohne Vorlage, auch wenn sie groß geschrieben ist
        from app import pokewiki
        self.assertEqual(pokewiki.plain("{{Item|Sinelbeere|sp=PLA}}"), "Sinelbeere")

    def test_0_40_0_auftraege_und_karte(self):
        from app import bisafans, mapgenie, abfragen as _q
        page = """<h2>Kapitel 1</h2><ul><li>Mission 1: Erfundener Anfang</li></ul>
          <h3>Mission 1: Erfundener Anfang</h3><p>Sprich mit der erfundenen Person.</p><p>Geh nach Norden.</p>
          <h3>Mission 2: Erfundene Prüfung</h3><p>Fange drei erfundene Pokémon.</p>"""
        ms = bisafans.la_missions([page, "<h3>Mission 3: Ende</h3><p>Fertig.</p>"])
        self.assertEqual([(x["nr"], x["name"], x["kapitel"]) for x in ms], [(1, "Erfundener Anfang", 1), (2, "Erfundene Prüfung", 1), (3, "Ende", 2)])
        self.assertEqual(ms[0]["text"], "Sprich mit der erfundenen Person.\nGeh nach Norden.")
        m = {"gruppen": [{"titel": "Quests", "kategorien": [{"id": 1, "titel": "Request"}, {"id": 2, "titel": "Story Mission"}]}],
             "orte": [[11, 1, 0.1, 0.1, "#5: Made Up", ""], [12, 2, 0.2, 0.2, "#2: Story", ""], [13, 1, 0.3, 0.3, "Blackboard", ""]]}
        self.assertEqual(_q.quest_points(m), {"auftrag": {5: 11}, "mission": {2: 12}})
        # Doppeltes: gleiche Pflanze dreifach an einer Stelle wird ein Punkt, Massenauftreten legen ihre Pokémon zusammen
        pts = [{"id": i, "c": 7, "la": 0.5, "lo": 0.5, "name": "Kraut", "q": ["Map Genie"]} for i in range(3)]
        pts += [{"c": "o:massen", "la": 0.1, "lo": 0.1, "name": "Massenauftreten", "o": {"art": "massen", "items": [[n, "Lv 1", 1]]}, "q": ["Spieldaten"]}
                for n in ("A", "B")]
        pts += [{"id": 9, "c": 8, "la": 0.2, "lo": 0.2, "name": "Alpha-A", "q": ["Map Genie"]}, {"id": 10, "c": 8, "la": 0.2, "lo": 0.2, "name": "Alpha-B", "q": ["Map Genie"]}]
        out = mapgenie._dedupe(pts)
        self.assertEqual(len(out), 4)
        self.assertEqual(out[0]["mal"], 3)
        self.assertEqual([i[0] for i in out[1]["o"]["items"]], ["A", "B"])

    def test_0_41_0_missionen_za(self):
        """Z-A: Nebenmissionen von BisaFans (zwei Seiten), Missionen aus dem PokéWiki, Nummern auf der Karte (erfunden)."""
        from app import bisafans, pokewiki, abfragen as _q
        p1 = "<h3>Nebenmission 1: Erfundene Suche</h3><ul><li><b>Beschreibung:</b> Etwas fehlt.</li><li><b>Aufgabe:</b> Finde es.</li>" \
             "<li><b>Wo:</b> Erfundener Platz</li><li><b>Belohnung:</b> 1x Trank</li></ul>"
        p2 = "<h3>Nebenmission 120: Erfundene Erweiterung PLZA MD</h3><ul><li><b>Aufgabe:</b> Mehr finden.</li></ul>"
        rows = bisafans.merged_requests([p1, p2])
        self.assertEqual([(r["nr"], r["name"], r["ort"]) for r in rows], [(1, "Erfundene Suche", "Erfundener Platz"), (120, "Erfundene Erweiterung", "")])
        wt = """__TOC__
== Hauptmissionen ==
{| class="spiele__table"
! Nr. !! Name !! Inhalt
|-
| 01
| <span id="A">Erfundener Anfang</span>
| Du kommst an.<br />Dann geht es los.
|-
| 02
| Erfundene Flucht
| Weg hier.
|}
== Dimensions-Missionen ==
{| class="x"
|-
| 01
| Erfundene Dimension
| Ein Ring {{tt|leuchtet|hell}}.
|}
== Nebenmissionen ==
{| class="x"
|-
| 001
| Erfundene Suche
| Etwas fehlt.
| 400 Pokédollar<br />{{Item|Trank|sp=PLZA}}
| am Anfang
|-
| 110
| Ohne Belohnung
| Text.
| | [[Datei:Bild.png]]
| später
|}"""
        za = pokewiki.za_missions(wt)
        self.assertEqual([(x["nr"], x["name"]) for x in za["haupt"]], [(1, "Erfundener Anfang"), (2, "Erfundene Flucht")])
        self.assertEqual(za["haupt"][0]["text"], "Du kommst an.\nDann geht es los.")
        self.assertEqual(za["dimension"][0]["text"], "Ein Ring leuchtet.")
        self.assertEqual(za["neben"][0]["belohnung"], "400 Pokédollar, Trank")
        self.assertEqual(za["neben"][1]["nr"], 110)
        for name, nr in (("#5: Made Up", 5), ("Side Mission 12: Made Up", 12), ("Main Mission 3 - Made Up", 3), ("12 Made Up", None)):
            self.assertEqual(_q.quest_nr(name), nr)
        self.assertEqual((_q.quest_kind("Side Missions"), _q.quest_kind("Main Mission"), _q.quest_kind("Shop")), ("auftrag", "mission", None))

    def test_0_42_0_trainer_und_blaubeer(self):
        """PokéWiki: Trainerteams (Team/Kopf, Team/Zeile) und Blaubeer-Missionen mit rowspan (erfundene Seiten)."""
        import sqlite3
        from app import pokewiki, importer
        wt = """== In den Spielen ==
{{Team/Kopf|Überschrift={{sk|FR|BG}} [[Erfundene Arena]]}}
{{Team/Zeile|Edition=FRBG|Trainerklasse=Leiter|Trainername=Erfundo|Gewinn=1400
|id1=074|lvl1=12|atk1_1=Tackle|atk1_2=[[Steinwurf]]
|id2=095|lvl2=14|item2={{Item|Tsitrubeere|sp=FRBG}}|fähigkeit2=Steinhaupt}}
</div>
{{Team/Kopf|Überschrift={{sk|Stadium}} Arena}}
{{Team/Zeile|Edition=Sta|Trainername=Erfundo|id1=074|lvl1=50}}
{{Team/Kopf|Überschrift={{sk|HG|SS}} [[Erfundene Arena]] (Rückkampf)}}
{{Team/Zeile|Edition=HGSS|Trainerklasse=Arenaleiter|Trainername=Erfundo|Rückkampf=ja|id1=076|lvl1=60}}"""
        ts = pokewiki.trainer_teams(wt, "Erfundo", "Arenaleiter")
        self.assertEqual([(t["spiele"], t["rolle"], t["rueckkampf"]) for t in ts],
                         [(["firered-leafgreen"], "Arenaleiter", False), (["heartgold-soulsilver"], "Arenaleiter", True)])
        self.assertEqual(ts[0]["titel"], "Erfundene Arena")
        self.assertEqual(ts[0]["team"][0], {"nr": 74, "lvl": 12, "item": "", "faehigkeit": "", "attacken": ["Tackle", "Steinwurf"]})
        self.assertEqual((ts[0]["team"][1]["item"], ts[0]["team"][1]["faehigkeit"]), ("Tsitrubeere", "Steinhaupt"))
        self.assertEqual(pokewiki.ed_games("DPPt"), ["diamond-pearl", "platinum"])
        self.assertEqual(pokewiki.category_members('{"query": {"categorymembers": [{"title": "A"}]}, "continue": {"cmcontinue": "x"}}'), (["A"], "x"))
        bbq = """== Blaubeer-Missionen ==
{| class="spiele__table"
! colspan="2" | Art
! Beschreibung
! Belohnung
|-
! style="x" colspan="4" | Solo-Missionen
|-
| rowspan="2" | [[Datei:Fang.png]]
| rowspan="2" | Erfundene Fang-Mission
| Fange 1 Pokémon vom Typ Normal!
| rowspan="2" | 40 BP
|-
| Fange 1 Pokémon vom Typ Feuer!
|-
! colspan="4" | Gruppen-Missionen
|-
| [[Datei:X.png]]
| Erfundene Gruppen-Mission
| Macht etwas zusammen!
| 500 BP
|}
== Verwendungszwecke ==
"""
        xs = pokewiki.bbq_missions(bbq)
        self.assertEqual([(x["bereich"], x["art"], x["text"], x["bp"]) for x in xs],
                         [("Solo-Missionen", "Erfundene Fang-Mission", "Fange 1 Pokémon vom Typ Normal!", 40),
                          ("Solo-Missionen", "Erfundene Fang-Mission", "Fange 1 Pokémon vom Typ Feuer!", 40),
                          ("Gruppen-Missionen", "Erfundene Gruppen-Mission", "Macht etwas zusammen!", 500)])
        con = sqlite3.connect(":memory:")
        self.assertEqual(importer._derive_trainer(con, ts + [dict(ts[0], spiele=["red-blue", "yellow"])]), 4)
        self.assertEqual(con.execute("SELECT spiel, level FROM trainer ORDER BY id").fetchall(),
                         [("firered-leafgreen", 14), ("heartgold-soulsilver", 60), ("red-blue", 14), ("yellow", 14)])
        self.assertEqual(importer._derive_blaubeer(con, {"blaubeer": xs}), 3)

    def test_0_48_0_pokewiki_bildkarte(self):
        """Regionen ohne Bildkarte bei Serebii: Orte aus einer PokéWiki-Vorlage, großes Bild nur bei gleichem
        Seitenverhältnis (erfundene Vorlage und Bilder), Abgleich ohne Netz."""
        from app import pokearth
        wt = """<div>Lage der Orte:</div>{{#tag:imagemap|Datei:{{fileexist|XY-Map {{PAGENAME}}.gif|XY-Map Erfunden.png}}
rect 10 20 30 40 [[Erfundstadt]]
poly 50 50 70 50 70 60 [[Route 1 (Kalos)|Route 1 (Erfund-Weg)]]
circle 100 80 5 [[Erfundhöhle]]
rect 1 1 2 2 [[Erfundstadt]]
desc none
}}
rect 0 0 9 9 [[Außerhalb]]"""
        orte = pokearth.pw_areas(wt)
        self.assertEqual([(o["name"], o["x"], o["y"], o["w"], o["h"]) for o in orte],
                         [("Erfundstadt", 10, 20, 20, 20), ("Route 1", 50, 50, 20, 10), ("Erfundhöhle", 95, 75, 10, 10)])
        small = ("https://www.pokewiki.de/images/a/ab/XY-Map_Erfunden.png", 320, 210)
        big = ("https://archives.bulbagarden.net/media/upload/a/ab/Erfunden.png", 960, 630)
        d = pokearth.pw_map(orte, small, big)
        self.assertEqual((d["bild"], d["w"], d["orte"][0]["x"], d["orte"][0]["w"]), (big[0], 960, 30, 60))
        self.assertEqual(pokearth.pw_map(orte, small, (big[0], 960, 960))["bild"], small[0])     # anderes Seitenverhältnis
        info = json.dumps({"query": {"pages": [{"title": "Datei:X", "imageinfo": [{"url": small[0], "width": 320, "height": 210}]}]}})
        self.assertEqual(pokearth.imageinfo(info), small)
        self.assertIsNone(pokearth.imageinfo(info.replace("https://www.pokewiki.de", "https://boese.example")))
        m = pokearth.parse(d, "kalos")
        self.assertEqual((m["titel"], m["bilder"][0][3:]), ("Kalos (PokéWiki)", [960, 630, "se/kalos.png"]))
        self.assertEqual([o[1] for o in m["orte"]], [1, 2, 1])
        png = b"\x89PNG\r\n\x1a\nerfunden"
        page = json.dumps({"query": {"pages": [{"title": "Vorlage:XY-Map Kalos", "revisions": [{"slots": {"main": {"content": wt}}}]}]}})

        def fake(self_, u, raw=False, absent=(), data=None):
            if "Vorlage" in u:
                return page
            if "imageinfo" in u:
                return info if "pokewiki" in u else json.dumps({"query": {"pages": [{"imageinfo": [{"url": big[0], "width": 960, "height": 630}]}]}})
            return png if u == big[0] else None
        with mock.patch.object(abruf._Source, "get", fake):
            abruf._pokearth(lambda *a: None)
        k = next(k for k in abruf.mg_maps("x-y")["karten"] if k.get("quelle") == "pokearth")
        self.assertEqual((k["slug"], len(k["orte"])), ("se-kalos", 3))
        with open(abruf.mg_image("x-y", "se-kalos", 0), "rb") as fh:
            self.assertEqual(fh.read(), png)

    def test_0_41_0_pokearth(self):
        """Serebii PokéEarth: Bildkarte der Region → Karte mit einem Bild und einem Punkt je Ort (erfundene Seite)."""
        from app import pokearth
        page = """<img border="0" src="/pokearth/erfunden.png" usemap="#erf" width="200" height="100">
          <map name="erf"><area href="/pokearth/erf/stadt.shtml" shape="rect" coords="10, 10, 20, 20" title="Erfundene Stadt">
          <area href="/pokearth/erf/route1.shtml" shape="poly" coords="30,40,50,40,50,60" title="Route 1">
          <area href="/x" shape="circle" coords="100,50,10" title="Erfundene Höhle"></map>
          <img src="https://boese.example/x.png" usemap="#b" width="5" height="5">"""
        d = pokearth.extract(page)
        self.assertEqual(d["bild"], "https://www.serebii.net/pokearth/erfunden.png")
        self.assertEqual([(o["name"], o["x"], o["y"], o["w"]) for o in d["orte"]],
                         [("Erfundene Stadt", 10, 10, 10), ("Route 1", 30, 40, 20), ("Erfundene Höhle", 90, 40, 20)])
        m = pokearth.parse(d, "johto")
        self.assertEqual(m["bilder"], [[0, 0, 0, 200, 100, "se/johto.png"]])
        self.assertEqual([o[1] for o in m["orte"]], [1, 2, 1])
        self.assertIsNone(pokearth.extract("<img src='/pokearth/x.png' width='5' height='5'>"))
        png = b"\x89PNG\r\n\x1a\nerfunden"

        def fake(self_, u, raw=False, absent=(), data=None):
            return page if u == pokearth.page_url("johto") else png if u.endswith(".png") else None
        with mock.patch.object(abruf._Source, "get", fake):
            abruf._pokearth(lambda *a: None)
        k = next(k for k in abruf.mg_maps("heartgold-soulsilver")["karten"] if k.get("quelle") == "pokearth")
        self.assertEqual(k["slug"], "se-johto")
        with open(abruf.mg_image("heartgold-soulsilver", "se-johto", 0), "rb") as fh:
            self.assertEqual(fh.read(), png)
        self.assertIsNone(abruf._tile_of(k, 1, 0, 0)[0])
        self.assertEqual(abruf.mg_maps("the-crown-tundra"), abruf.mg_maps("sword-shield"))    # Erweiterungen zeigen Galar

    def test_0_40_0_rankedboost(self):
        """RankedBoost: Seite → JSON → Orte und Ortsbilder (erfundene Daten), Abgleich ohne Netz, Bild über den Server."""
        from app import rankedboost as rb
        spiel = "lets-go-pikachu-lets-go-eevee"
        url = rb.CDN + "/wp-content/plugins/k-Pokemon/assets/cache/megamap-lets-go-pikachu-eevee-0123abcd.json"
        self.assertEqual(rb.json_url(f'<script>var u="{url}";</script>'), url)
        self.assertIsNone(rb.image_ok("https://boese.example/x.webp"))
        self.assertEqual(rb.mon_name("/sprites/mr-erfund.png"), "Mr Erfund")
        mega = {"bounds": {"x": 100, "y": 50, "w": 2000, "h": 1000}, "maps": [
            {"slug": "route-erf", "name": "Route Erfunden", "x": 300, "y": 150, "w": 200, "h": 100, "type": "route",
             "url": "/wp-content/plugins/k-Pokemon/assets/location-maps/route-erf.webp", "minLv": 3, "maxLv": 5,
             "methods": [{"l": "Grass", "s": ["/s/erfundmon.png", "/s/zweitmon.png"]}, {"l": "Surf", "s": []}]},
            {"slug": "hoehle", "name": "Erfundene Höhle", "x": 900, "y": 600, "w": 50, "h": 50, "type": "cave",
             "url": "https://boese.example/h.webp", "methods": [{"l": "Walking", "s": ["/s/drittmon.png"]}]},
            {"name": "kaputt", "x": "a"}]}
        text = json.dumps({"megaMap": json.dumps(mega)})
        m, bilder = rb.parse(rb.extract(text), spiel)
        self.assertEqual([o[4] for o in m["orte"]], ["Route Erfunden", "Erfundene Höhle"])
        self.assertEqual(m["orte"][0][5], "Gras: «Erfundmon», «Zweitmon»\nLevel 3–5")
        self.assertEqual(len(bilder), 1)                 # nur Bilder vom CDN
        self.assertEqual(bilder[0][1:], [rb.CDN + "/wp-content/plugins/k-Pokemon/assets/location-maps/route-erf.webp", 200, 100, 200, 100])
        self.assertEqual([c["titel"] for c in m["gruppen"][0]["kategorien"]], ["Orte und Routen", "Höhlen und Gebäude"])
        self.assertIsNone(rb.extract("kein json"))
        webp = b"RIFF\x10\x00\x00\x00WEBPVP8 erfunden"
        page = f'<a href="{url}">'

        def fake(self_, u, raw=False, absent=(), data=None):
            if u == rb.page_urls(spiel)[0]:
                return page
            if u == url:
                return text
            if u.endswith(".webp"):
                return webp
            return None
        with mock.patch.object(abruf._Source, "get", fake), mock.patch.object(rb, "GAMES", {spiel: rb.GAMES[spiel]}):
            abruf._rankedboost(lambda *a: None)
        d = abruf.mg_maps(spiel)
        k = next(k for k in d["karten"] if k.get("quelle") == "rankedboost")
        self.assertEqual(k["bilder"], [[0, 200, 100, 200, 100]])
        f = abruf.mg_image(spiel, k["slug"], 0)
        with open(f, "rb") as fh:
            self.assertEqual(fh.read(), webp)
        self.assertIsNone(abruf.mg_image(spiel, k["slug"], 1))
        self.assertIsNone(abruf._tile_of(k, 3, 0, 0)[0])         # keine Kacheln

    def test_alpha(self):
        db.migrate()
        server.set_mark("alpha", {"spiel": "legends-arceus", "id": 59})
        self.assertEqual(server.marked("gefangen", "legends-arceus"), [59])          # Alpha heißt auch gefangen
        server.transfer({"von": "legends-arceus", "nach": "pokemon-home", "ids": [59]})
        self.assertEqual(server.marked("alpha", "pokemon-home"), [59])
        dump = json.loads(json.dumps(server.export()))
        self.assertEqual([r["form"] for r in dump["alpha"]], [59])
        server.set_mark("gefangen", {"spiel": "pokemon-home", "id": 59, "an": False})
        self.assertEqual(server.marked("alpha", "pokemon-home"), [])
        server.restore(dump)
        self.assertEqual(server.marked("alpha", "pokemon-home"), [59])

    def test_smogon(self):
        from app import smogon
        self.assertEqual(smogon.months('<a href="2026-09/">x</a><a href="2026-10/">x</a><a href="2026-10-DLC1/">x</a>')[0], "2026-10-DLC1")
        files = smogon.chaos_files('<a href="gen9ou-1695.json"></a><a href="gen9vgc2026regf-1500.json"></a><a href="gen9vgc2026regf-1630.json"></a>'
                                   '<a href="gen9vgc2026regg-1760.json"></a>')
        self.assertEqual(smogon.pick(files), ("gen9vgc2026regg", 1760))      # neueste Regel, dann die verfügbare Grenze
        files["gen9championsvgc"] = [0, 1500, 1630]
        self.assertEqual(smogon.pick(files), ("gen9championsvgc", 1630))     # Champions zuerst
        # 0.99.100: Namen, wie Smogon sie vergibt: nie „bo3“, VGC vor den übrigen Doppeln, sonst irgendein Champions-Format
        g = [0, 1500, 1630, 1760]
        echt = {n: g for n in ("gen9championsbssregmc", "gen9championsou", "gen9championsvgc2026regmb", "gen9championsvgc2026regmbbo3",
                               "gen9championsvgc2026regmc", "gen9championsvgc2026regmcbo3", "gen9vgc2026regi", "gen9vgc2026regibo3")}
        self.assertEqual(smogon.pick(echt), ("gen9championsvgc2026regmc", 1630))
        self.assertEqual(smogon.pick({**echt, "gen9championsdoublesou": g}), ("gen9championsvgc2026regmc", 1630))
        self.assertEqual(smogon.pick({"gen9championsdoublesou": g, "gen9championsou": g}), ("gen9championsdoublesou", 1630))
        self.assertEqual(smogon.pick({"gen9vgc2026regi": g, "gen9championsvgc2026regmcbo3": g}), ("gen9vgc2026regi", 1630))
        self.assertIsNone(smogon.pick({"gen9championsvgc2026regmcbo3": g}))
        # 0.99.101: Einzel: BSS, Champions vor der Generation 9, nie ein Format mit sechs gegen sechs
        self.assertEqual(smogon.pick({**echt, "gen9championsbssregmb": g, "gen9bssregj": g}, "einzel"), ("gen9championsbssregmc", 1630))
        self.assertEqual(smogon.pick({"gen9bssregi": g, "gen9bssregj": [0, 1500], "gen9championsou": g}, "einzel"), ("gen9bssregj", 1500))
        self.assertIsNone(smogon.pick({"gen9championsou": g, "gen9championsvgc2026regmc": g}, "einzel"))
        self.assertIsNone(smogon.pick({"gen9championsbssregmc": g}))
        chaos = {"info": {"metagame": "gen9erfunden", "number of battles": 1234},
                 "data": {"Erfundenmon": {"usage": 0.5, "Moves": {"protect": 30, "tackle": 10, "": 5}, "Items": {"leftovers": 2},
                                          "Abilities": {"intimidate": 1}, "Tera Types": {"fairy": 3}, "Teammates": {"Zweitmon": 4},
                                          "Spreads": {"Bold:32/0/32/0/2/0": 3, "Modest:0/0/0/32/0/32": 1}},
                          "Zweitmon": {"usage": 0.25}, "Kaputt": "x"}}
        d = smogon.digest(chaos, "gen9erfunden", 1630, "2026-10")
        self.assertEqual([r["name"] for r in d["pokemon"]], ["Erfundenmon", "Zweitmon"])
        self.assertEqual(d["pokemon"][0]["anteil"], 50.0)
        self.assertEqual(d["pokemon"][0]["attacken"][0], ["protect", 100.0])  # vier Plätze je Pokémon, höchstens 100 %
        self.assertEqual((d["kaempfe"], d["fassung"]), (1234, smogon.FASSUNG))
        self.assertEqual(d["pokemon"][0]["verteilungen"][0][0], "Bold:32/0/32/0/2/0")
        self.assertEqual(smogon.verteilung("Bold:32/0/32/0/2/0"), ("Bold", [32, 0, 32, 0, 2, 0]))
        for kaputt in (None, "", "Bold", "Bold:1/2/3", "Bold:32/0/32/0/2/0/1", "Bold:a/0/0/0/0/0"):
            self.assertIsNone(smogon.verteilung(kaputt), kaputt)

    def test_schaden(self):
        from app import schaden
        self.assertEqual(schaden.stat(130, 50, 31, 252), 182)                  # Angriff 130, voll investiert, Level 50
        self.assertEqual(schaden.stat(95, 50, 31, 0, hp=True), 170)            # KP 95 ohne Investition
        r = schaden.rolls(50, 100, 182, 110, spread=True, stab=1.5)
        self.assertEqual((r[0], r[-1], len(r)), (69, 82, 16))                  # Flächenattacke mit Eigentyp
        self.assertEqual(schaden.rolls(50, 100, 182, 110, eff=0), [0] * 16)
        self.assertEqual(schaden.stab_of(10, [10, 3], tera=10), 2.0)           # Tera-Typ gleich eigenem Typ
        self.assertEqual(schaden.stab_of(11, [10], tera=11), 1.5)
        self.assertEqual(schaden.stab_of(10, [10], tera=11), 1.5)
        self.assertEqual(schaden.hits(170, 69, 82), (3, 3))
        c = schaden.calc(50, 100, 2, WASSER, [80, 130, 95, 80, 85, 102], [WASSER], [95, 115, 90, 80, 90, 60], [FEUER], ch(),
                         spread=True)
        self.assertEqual((c["min"], c["max"], c["eff"]), (138, 164, 2.0))
        c2 = schaden.calc(50, 100, 2, BODEN, [80, 130, 95, 80, 85, 102], [BODEN], [95, 115, 90, 80, 90, 60], [FEUER], ch(),
                          d_tera=FLUG)
        self.assertEqual((c2["max"], c2["sicher"]), (0, None))                # Tera Flug: Boden wirkt nicht
        # Fähigkeiten, Items, Wetter (0.30.0)
        m = schaden.modifiers(2, 100, "water", 2.0, "huge-power", "life-orb", "regen")
        self.assertEqual((m["wert"], m["ende"], m["wetter"], len(m["texte"])), (2.0, 5324 / 4096, 1.5, 3))
        # 0.56.1: Leben-Orb in 4096steln wie im Spiel: 512 × 5324 / 4096 = 665,5 → 665 (mit 1,3 wären es 666)
        self.assertEqual(schaden._round(512 * m["ende"]), 665)
        self.assertEqual([schaden._round(x * m["ende"]) for x in (10, 100, 522)], [13, 130, 678])
        self.assertEqual(schaden.modifiers(3, 100, "water", 1.0, "huge-power", "expert-belt")["texte"], [])   # Kraftkoloss nur physisch, Gurt nur sehr effektiv
        self.assertEqual(schaden.modifiers(2, 60, "normal", 1.0, "technician", "silk-scarf")["staerke"], 1.5 * 1.2)
        self.assertEqual(schaden.modifiers(2, 60, "normal", 1.0, "technician", "silk-scarf", gen=3)["wert"], 1.1)  # Techniker ab Gen. 4; Typ-Item in Gen. 3 am Angriff
        self.assertEqual(schaden.modifiers(2, 90, "fire", 1.0, "adaptability")["stab"], 2.0)
        c3 = schaden.calc(50, 100, 2, WASSER, [80, 130, 95, 80, 85, 102], [WASSER], [95, 115, 90, 80, 90, 60], [FEUER], ch(),
                          spread=True, mods=schaden.modifiers(2, 100, "water", 2.0, None, "life-orb", "regen"))
        self.assertGreater(c3["min"], c["min"] * 1.9)
        self.assertEqual(schaden.calc(50, 100, 2, BODEN, [80, 130, 95, 80, 85, 102], [BODEN], [95, 115, 90, 80, 90, 60], [FEUER], ch(),
                                      d_mod=0)["max"], 0)                     # Schwebe
        # Generation 1 und 2: DV, Stat Exp (Wurzel bei 255 gekappt), Zufall 217 bis 255
        self.assertEqual((schaden.stat_old(106, 100, hp=True), schaden.stat_old(154, 100), schaden.stat_old(250, 100, hp=True)), (415, 406, 703))
        self.assertEqual(schaden.stat_old(100, 50, 0, 0), 105)
        r1 = schaden.rolls_old(1, 50, 100, 150, 100)
        self.assertEqual((len(r1), r1[-1], r1[0]), (39, 68, 57))             # (22 · 100 · 150 / 100) / 50 + 2 = 68
        self.assertEqual(schaden.rolls_old(1, 50, 100, 150, 100, stab=1.5)[-1], 102)
        self.assertEqual(schaden.rolls_old(1, 50, 100, 150, 100, crit=True)[-1], 128)   # Gen. 1: Level doppelt (42 · 100 · 150 / 100) / 50 + 2
        self.assertEqual(schaden.rolls_old(2, 50, 100, 150, 100, crit=True)[-1], 134)   # Gen. 2: Schaden doppelt (66 · 2 + 2)
        self.assertEqual(schaden.rolls_old(1, 50, 100, 600, 400)[-1], 68)    # über 255: beide geviertelt
        self.assertEqual(schaden.rolls_old(1, 50, 100, 150, 100, effs=(2.0, 0.5))[-1], 68)
        self.assertEqual(schaden.rolls_old(1, 50, 100, 150, 100, effs=(0,)), [0] * 39)
        # Werte-Diagramm: Teile ergeben den Wert, Ziel-EVs, bis Gen. 2 DVs und Stat Exp
        v = schaden.stat_view([78, 84, 78, 109, 85, 100], 50, 9, [31] * 6, [0, 0, 0, 252, 4, 252], [0, 0, 0, 252, 4, 252], (5, 1))
        self.assertEqual([x["wert"] for x in v["rows"]], [153, 93, 98, 161, 106, 167])        # Glurak, scheu
        self.assertTrue(all(sum(x["teile"].values()) == x["wert"] for x in v["rows"]))
        self.assertEqual((v["ev_summe"], v["ev_gesamt"], v["rows"][5]["max"]), (508, 510, 167))
        v = schaden.stat_view([78, 84, 78, 109, 85, 100], 50, 9, None, None, [252, 0, 0, 0, 0, 0])
        self.assertEqual((v["rows"][0]["wert"], v["rows"][0]["wert_ziel"], v["rows"][0]["ev_ziel_teil"]), (153, 185, 32))
        v = schaden.stat_view([106, 110, 90, 154, 154, 130], 100, 1, None, [65535] * 6)
        self.assertEqual((v["rows"][0]["wert"], v["rows"][3]["wert"], v["ev_gesamt"]), (415, 406, None))
        self.assertEqual((schaden.stat_lgpe(100, 50, 31, 200), schaden.stat_lgpe(100, 50, 31, 0, hp=True)), (320, 175))
        v = schaden.stat_view([35, 55, 40, 50, 50, 90], 50, 7, None, [0, 0, 0, 0, 0, 200], None, None, lgpe=True)
        self.assertEqual((v["art"], v["ev_max"], v["ev_gesamt"], v["rows"][5]["wert"], v["rows"][5]["teile"]["ev"]), ("lgpe", 200, None, 310, 200))
        self.assertTrue(all(sum(x["teile"].values()) == x["wert"] for x in v["rows"]))
        # Champions: Statuspunkte (docs/formeln.md, „Champions“): KP = Basis + Punkte + 75, sonst (Basis + Punkte + 20) × Wesen
        for b in range(2, 256):
            for p in range(schaden.SP_MAX + 1):
                self.assertEqual(schaden.stat(b, 50, 31, schaden.sp_ev(p), hp=True), b + p + 75)
                for n, z in ((0.9, 90), (1.0, 100), (1.1, 110)):
                    self.assertEqual(schaden.stat(b, 50, 31, schaden.sp_ev(p), n), (b + p + 20) * z // 100)
        self.assertEqual([schaden.sp_ev(p) for p in (0, 1, 2, 32)], [0, 4, 12, 252])
        self.assertEqual([schaden.ev_sp(e) for e in (0, 3, 4, 11, 12, 252, 255)], [0, 0, 1, 1, 2, 32, 32])
        self.assertTrue(all(schaden.stat(b, 50, 31, e) == b + schaden.ev_sp(e) + 20 for b in (5, 102, 255) for e in range(253)))
        self.assertEqual(sum(schaden.ev_sp(e) for e in (252, 252, 6, 0, 0, 0)), 65)
        self.assertEqual(schaden.stat(130, 50, 31, schaden.sp_ev(32), 1.1), 200)
        v = schaden.stat_view([108, 130, 95, 80, 85, 102], 100, 9, [0] * 6, [2, 32, 0, 0, 0, 40], [0, 0, 0, 0, 4, 0], (1, 3), sp=True)
        self.assertEqual([x["wert"] for x in v["rows"]], [185, 200, 115, 90, 105, 154])       # Level 50, IV 31, höchstens 32 Punkte
        self.assertEqual([(x["ev"], x["ziel"], x["wert_ziel"]) for x in v["rows"]][4:], [(0, 4, 109), (32, 32, 154)])
        self.assertEqual((v["art"], v["level"], v["ev_max"], v["ev_summe"], v["ev_gesamt"], v["ev_ziel_summe"]), ("sp", 50, 32, 66, 66, 70))
        self.assertTrue(all(sum(x["teile"].values()) == x["wert"] for x in v["rows"]))
        from app import attacken
        fast = attacken.score({"staerke": 80, "klasse": 2, "genauigkeit": 100, "abkling": 3, "typ": WASSER}, {"typen": [], "ang": 1, "spang": 1})
        slow = attacken.score({"staerke": 80, "klasse": 2, "genauigkeit": 100, "abkling": 14, "typ": WASSER}, {"typen": [], "ang": 1, "spang": 1})
        self.assertGreater(fast[0], slow[0])
        self.assertTrue(any("Abklingzeit 3 s" in w for w in fast[1]))
        self.assertEqual(schaden.calc(50, 100, 2, WASSER, [80, 130, 95, 80, 85, 102], [WASSER], [95, 115, 90, 80, 90, 60], [FEUER], ch(),
                                      a_stat=100, d_stats=(100, 300))["kp"], 300)
        o = schaden.calc_old(1, 50, 90, 3, PSYCHO, [106, 110, 90, 154, 154, 130], [PSYCHO], [250, 5, 5, 105, 105, 50], [NORMAL], ch())
        self.assertEqual((o["angriff"], o["verteidigung"], o["kp"]), (schaden.stat_old(154, 50), schaden.stat_old(105, 50, exp=0), schaden.stat_old(250, 50, exp=0, hp=True)))
        self.assertEqual(o["stab"], 1.5)

    def test_wiki_texte_neues_format(self):
        """0.99.45: Ein anderes Format in pokewiki_texte.json (etwa ohne Pokopia bei den Pokémon) holt alle Seiten neu, auch
        wenn der Stand frisch ist; mit dem aktuellen Format nur, was fehlt."""
        from app.abruf import wiki
        at = datetime.now(timezone.utc)

        class Quelle:
            stopped = False

            def __init__(self):
                self.urls = []

            def get(self, url):
                self.urls.append(url)
                return json.dumps({"query": {"pages": []}})
        titel = {"pokemon": ["Pikachu"], "attacken": [], "faehigkeiten": []}
        for fmt, anfragen in ((None, 2), (wiki.WIKI_TEXT_FORMAT, 0)):
            alt = {"stand": wiki._iso(at), "format": fmt, "pokemon": {"Pikachu": {"texte": {"sv": "Text"}, "aufgaben": []}}}
            src = Quelle()
            with mock.patch.object(wiki, "wiki_text_titles", return_value=titel), mock.patch.object(wiki.db, "game", return_value=mock.MagicMock()), \
                    mock.patch.object(wiki.store, "load_json", return_value=alt), mock.patch.object(wiki.store, "save_json"):
                wiki._wiki_texts(src, lambda *a: None, at)
            self.assertEqual(len(src.urls), anfragen, fmt)

    def test_serebii(self):
        import sqlite3
        from app import importer as _imp, serebii
        za = ('<table><tr><td>Name</td><td>Type</td><td>Cat</td><td>Cooldown</td><td>Base Power</td><td>Effect</td></tr>'
              '<tr><td class="fooinfo"><a href="/attackdex-sv/aquajet.shtml">Aqua Jet</a></td><td><img src="/pokedex-bw/type/water.gif"></td>'
              '<td><img src="/pokedex-bw/type/physical.png"></td><td>3</td><td>30</td><td>Hits 2 times in 10 seconds.</td></tr>'
              '<tr><td><a href="https://www.serebii.net/attackdex-sv/acidarmor.shtml">Acid Armor</a></td><td><img src="/pokedex-bw/type/poison.gif"></td>'
              '<td><img src="/pokedex-bw/type/other.png"></td><td>9</td><td>--</td><td>Raises Defense.</td></tr></table>'
              '<a href="/attackdex-sv/">Gen 9 Attackdex</a>')
        m = serebii.za_cooldowns(za)
        self.assertEqual(m["aquajet"], {"name": "Aqua Jet", "abkling": 3, "staerke": 30, "typ": "water", "klasse": "physical"})
        self.assertEqual((m["acidarmor"]["abkling"], m["acidarmor"]["staerke"]), (9, None))
        self.assertEqual(len(m), 2)
        pk = ('<style>a{color:#507C36}</style><table><tr><td>No.</td><td>Pic</td><td>Name</td><td>Specialty</td></tr>'
              '<tr><td class="cen">#001</td><td><a href="/pokemonpokopia/pokedex/bulbasaur.shtml"><img src="/pokemonpokopia/pokemon/small/001.png"></a></td>'
              '<td><a href="/pokemonpokopia/pokedex/bulbasaur.shtml">Bulbasaur</a></td><td><table><tr><td><img src="/pokemonpokopia/pokedex/specialty/grow.png"></td>'
              '<td><a href="/pokemonpokopia/pokedex/specialty/grow.shtml">Grow</a></td></tr></table></td></tr>'
              '<tr><td class="cen">#079</td><td><img src="/pokemonpokopia/pokemon/small/025-peakychu.png"></td>'
              '<td><a href="/pokemonpokopia/pokedex/peakychu.shtml">Peakychu</a></td><td><a href="/pokemonpokopia/pokedex/specialty/generate.shtml">Generate</a>'
              '<a href="/pokemonpokopia/pokedex/specialty/litter.shtml">Litter</a></td></tr></table>')
        rows = serebii.pokopia_dex(pk)
        self.assertEqual([(r["nr"], r["national"], r["form"], r["name"], r["spezial"]) for r in rows],
                         [(1, 1, "", "Bulbasaur", ["grow"]), (79, 25, "peakychu", "Peakychu", ["generate", "litter"])])
        self.assertEqual((serebii.spezial_de("grow"), serebii.spezial_de("neu-art")), ("Düngen", "Neu Art"))
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE attacke (id INTEGER, kennung TEXT)")
        con.execute("INSERT INTO attacke VALUES (453, 'aqua-jet'), (151, 'acid-armor')")
        con.execute("CREATE TABLE spiel (id INTEGER, kennung TEXT)")
        con.execute("INSERT INTO spiel VALUES (1000, 'pokopia')")
        con.execute("CREATE TABLE form (id INTEGER, art INTEGER, kennung TEXT, standard INTEGER)")
        con.execute("INSERT INTO form VALUES (1, 1, 'bulbasaur', 1), (25, 25, 'pikachu', 1)")
        con.execute("CREATE TABLE spiel_form (spiel INTEGER, form INTEGER, nr INTEGER, dex INTEGER DEFAULT 0, dexk TEXT DEFAULT '', PRIMARY KEY (spiel, form))")
        con.execute("CREATE TABLE attacke_spiel (spiel TEXT, attacke INTEGER, staerke INTEGER, kraft INTEGER, tempo INTEGER, "
                    "genauigkeit INTEGER, ap INTEGER, abklingzeit INTEGER, PRIMARY KEY (spiel, attacke))")
        self.assertEqual(_imp._derive_serebii(con, {"za": m, "pokopia": {"haupt": rows}}), (2, 2))
        self.assertEqual(con.execute("SELECT attacke, abklingzeit FROM attacke_spiel ORDER BY attacke").fetchall(), [(151, 9), (453, 3)])
        self.assertEqual(con.execute("SELECT form, nr FROM spiel_form ORDER BY nr").fetchall(), [(1, 1), (25, 79)])
        self.assertEqual(con.execute("SELECT name, spezial FROM pokopia WHERE nr = 79").fetchone(), ("Peakychu", '["generate", "litter"]'))
        # 0.99.41: Items von Pokopia (erfunden): zwei Abschnitte, ein Item steht in beiden, Navigationsanker ohne Tabelle fallen weg
        zeile = ('<tr><td><a href="items/{k}.shtml"><img src="items/{k}.png" width="64" height="64"></a></td><td>{n}</td>'
                 '<td>{t}</td><td>{s}</td><td>{h}</td></tr>')
        it = ('<a name="top"></a><table><tr><td><a href="#materials">Materials</a></td></tr></table>'
              '<a name="materials"></a><table><tr><td>Pic</td><td>Name</td><td>Description</td><td>Tag</td><td>Obtain</td></tr>'
              + zeile.format(k="twig", n="Twig", t="A small twig.", s="", h="Withered Wastelands<br />Trees")
              + zeile.format(k="oldvase", n="Old Vase", t="An old vase.", s="Decoration", h="Bleak Beach")
              + '</table><a name="lostrelics(s)"></a><table>'
              + zeile.format(k="oldvase", n="Old Vase", t="An old vase.", s="Decoration", h="Bleak Beach")
              + '</table><a name="unbekannt"></a><table>' + zeile.format(k="x", n="X", t="", s="", h="") + '</table>')
        items = serebii.pokopia_items(it)
        self.assertEqual([(x["id"], x["gruppe"], x["gruppen"], x["schlagwort"], x["herkunft"]) for x in items],
                         [("twig", "materials", ["materials"], "", ["Welkwüstia", "Trees"]),
                          ("oldvase", "materials", ["materials", "lostrelics(s)"], "Dekoration", ["Trübküstia"])])
        con.execute("DROP TABLE pokopia")
        con.execute("DROP TABLE pokopia_item")
        con.execute("DROP TABLE pokopia_rezept")
        # 0.99.42: deutsche Namen aus dem PokéWiki (Itemliste und Itemseite, erfunden), zugeordnet über den englischen Namen
        from app import pokewiki
        liste = ("== Sammlung ==\n{{Gallery|\n{{Gallery/Box|Itemsprite Alte Vase POKO.png|[[Alte Vase]]|colorlight=d5e46e}}\n"
                 "{{Gallery/Box|Itemsprite Melone POKO.png|[[Melone (Item)|Melone]]}}\n{{Gallery/Box|Itemsprite Alte Vase POKO.png|[[Alte Vase]]}}\n}}")
        self.assertEqual(pokewiki.pokopia_itemliste(liste), ["Alte Vase", "Melone (Item)"])
        seite = ("{{Item Infobox\n|Name_de=Alte Vase\n|Name_en=Old vase\n|Spiele={{sk|POKO}}\n}}\n"
                 "{{Item Tabelle|mode=Beschreibungen|color=d5e46e\n|poko=Eine '''alte''' Vase.\n}}\n"
                 "{{Item Tabelle|mode=Fundorte|color=d5e46e\n|poko=[[Trübküstia]], Begutachten einer [[Kleine Fundsache|Kleinen Fundsache]]\n}}\n"
                 "=== Herstellung ===\n{{Pokopia Herstellung\n|color=d5e46e|border=6ad51e\n|art=[[Werkbank (Item)|Werkbank]]\n|talent=Anzünden\n"
                 "|zutat1=[[Lehm]]|anzahl1=2\n|zutat2=Stein\n|ergebnis=Alte Vase|anzahl_ergebnis=3\n|kommentar=Nebenbei [[Staub]]\n}}\n"
                 "{{Pokopia Herstellung|art=Werkbank|zutat1=|ergebnis=Leer}}{{Pokopia Herstellung|art=Werkbank|zutat1=Stein}}")
        de = pokewiki.pokopia_item(seite)
        rz = [{"ergebnis": "Alte Vase", "n": 3, "art": "Werkbank", "talent": "Anzünden", "zutaten": [{"name": "Lehm", "n": 2}, {"name": "Stein", "n": 1}],
               "kommentar": "Nebenbei Staub"}]          # 0.99.56: Rezepte; ohne Zutat oder ohne Ergebnis fällt eins weg
        self.assertEqual(de, {"de": "Alte Vase", "en": "Old vase", "text": "Eine alte Vase.", "orte": "Trübküstia, Begutachten einer Kleinen Fundsache",
                              "rezepte": rz})
        self.assertIsNone(pokewiki.pokopia_item("{{Item Infobox\n|Name_de=Apfelkuchen\n}}"))        # ohne englischen Namen
        # 0.99.43: Habitate (erfunden): Abschnitt je Dex, Aufbau mit Anzahl, Zeilen mit Zeit, Wetter, Gebiet, Sonderform
        hab = ("== Liste ==\n=== Habitatdex ===\n{{Pokopia Habitat\n|nr=001|name=Grünes Gras\n|beschreibung=Vier [[Gras]]büschel.\n"
               "|aufbau=Grünes Grasbüschel × 4<br/>Beliebiger Tisch<br>Lagerfeuer [[Datei:Talent-Icon Anzünden POKO.png|15px]] × 2<br>Vogelhaus x1\n|pkmn=\n"
               "{{Pokopia Habitat/Zeile|pkmn=001|rate=Häufig|morgen=1|mittag=1|abend=1|nacht=1|sonne=1|gebiet=[[Welkwüstia]], [[Online-Insel]]}}\n"
               "{{Pokopia Habitat/Zeile|pkmn_spezial=[[Pikachu (Blass)]]|rate=Selten|nacht=1|regen=1}}\n"
               "{{Pokopia Habitat/Zeile|rate=Selten}}\n}}\n"
               "=== Habitatdex (Blubbmeeria) ===\n{{Pokopia Habitat\n|nr=002|name=Meeresgras\n|aufbau=\n|pkmn=\n}}\n"
               "=== Sonstiges ===\n{{Pokopia Habitat\n|nr=003|name=Fehlt\n|pkmn=\n}}")
        hs = pokewiki.pokopia_habitate(hab)
        self.assertEqual([(h["dex"], h["nr"], h["name"]) for h in hs], [("haupt", 1, "Grünes Gras"), ("becken", 2, "Meeresgras")])
        self.assertEqual((hs[0]["text"], hs[0]["aufbau"]), ("Vier Grasbüschel.", [{"name": "Grünes Grasbüschel", "n": 4}, {"name": "Beliebiger Tisch", "n": 1},
                                                                   {"name": "Lagerfeuer", "n": 2, "talent": "Anzünden"}, {"name": "Vogelhaus", "n": 1}]))
        self.assertEqual(pokewiki.clean("Lampe [[Datei:X.png|15px]] [[Link|Text]]"), "Lampe Text")     # 0.99.53: Bilder fallen weg
        # 0.99.58: Art zu Namen aus Pokopia: Schreibung egal (EF-eM/eF-eM), „Art (Zusatz)“, Sonderbewohner mit eigener Seite
        namen = {"eF-eM": 714, "Pikachu": 25, "Schlaraffel": 685, "Granforgita": 959}
        self.assertEqual(pokewiki.pokopia_art(namen, "EF-eM"), (714, ""))
        self.assertEqual(pokewiki.pokopia_art(namen, "Pikachu (Blass)"), (25, "Blass"))
        self.assertEqual(pokewiki.pokopia_art(namen, "Schlappchu"), (25, "Schlappchu"))
        self.assertEqual(pokewiki.pokopia_art(namen, "Chefkoch Schlaraffel"), (685, "Chefkoch"))
        self.assertEqual(pokewiki.pokopia_art(namen, "Bauleiter Granforgita"), (959, "Bauleiter"))
        self.assertEqual(pokewiki.pokopia_art(namen, "Niemand"), (None, ""))
        self.assertEqual(hs[0]["pokemon"], [
            {"national": 1, "spezial": "", "rate": "Häufig", "zeiten": ["morgen", "mittag", "abend", "nacht"], "wetter": ["sonne"],
             "gebiete": ["Welkwüstia", "Online-Insel"]},
            {"national": None, "spezial": "Pikachu (Blass)", "rate": "Selten", "zeiten": ["nacht"], "wetter": ["regen"], "gebiete": []}])
        # 0.99.45: Bewohner aus der Pokémon-Seite (erfunden): Varianten über die Zeile „;…“, Zusatz ohne Seitentitel, „ja“ in jeder
        # Schreibung, fehlende Zeit heißt nicht; Listen in Nummernfolge (Talent10 nach Talent2)
        seite = ("==== Pokémon Pokopia ====\n;Pikachu\n{{Spin-off/Pokopia\n|Nr=079\n|Habitat1=Picknicktisch\n|Gebiet=[[Welkwüstia]], [[Online-Insel]]\n"
                 "|Morgen=Ja|Mittag=ja|Abend=nein\n|Sonne=ja\n|Talent1=Elektrisieren\n|Talent10=Party\n|Talent2=Erleuchten\n|Umgebung=Hell\n"
                 "|Lieblingsding1=Etwas Elektrisches\n|Lieblingsding2=[[Etwas Rundes]]\n|Lieblingsding3=\n}}\n\n"
                 ";Pikachu (Blass)\n{{Spin-off/Pokopia\n|Nr=079\n|Habitat1=Ruhige Ecke\n|Talent1=Erleuchten\n}}\n"
                 ";Westliches Meer\n{{Spin-off/Pokopia\n|Nr=080\n}}")
        bw = pokewiki.pokopia_bewohner(seite, "Pikachu")
        self.assertEqual(bw[0], {"zusatz": "", "nr": 79, "habitate": ["Picknicktisch"], "talente": ["Elektrisieren", "Erleuchten", "Party"],
                                 "umgebung": "Hell", "lieblinge": ["Etwas Elektrisches", "Etwas Rundes"], "zeiten": ["morgen", "mittag"],
                                 "wetter": ["sonne"], "gebiete": ["Welkwüstia", "Online-Insel"]})
        self.assertEqual([(b["zusatz"], b["nr"], b["habitate"]) for b in bw], [("", 79, ["Picknicktisch"]), ("Blass", 79, ["Ruhige Ecke"]),
                                                                              ("Westliches Meer", 80, [])])
        self.assertEqual(pokewiki.pokopia_bewohner("{{Infobox Pokémon|Nr=25}}", "Pikachu"), [])
        # 0.99.48: Challenges (erfunden, Aufbau wie im Artikel): Kopf mit Kommentar, leere Zelle, Link, Titel doppelt, Tägliche ohne Level
        kopf = '{| class="t" style="x"\n! style="a" | Titel\n! style="a" | Aufgabe\n! style="a" | Belohnung\n'
        art = ("=== Habitate ===\nText\n=== Challenges ===\n" + kopf + '! style="a" | erf<!--x-->. Umgebungslevel\n! style="a" | Beschreibung\n'
               "|-\n| Neue Freundschaften (1)\n| mit 6× Pokémon anfreunden\n| 50 Münzen\n| 1\n| Baue Habitate.\n"
               "|-\n| Bauen macht Laune! (1)\n| \n| 100 Münzen\n| 2\n| \n"
               "|-\n| Neue Freundschaften (1)\n| doppelt\n| 1\n| 1\n| x\n|-\n|}\n"
               "==== Tägliche Challenges ====\n" + kopf + '! style="a" | Beschreibung\n'
               "|-\n| Kostbare Federn\n| 1× [[Buntschwinge]] sammeln\n| 300 Münzen\n| Sammle eine [[Buntschwinge]].\n|-\n|}\n"
               "== Gebiete ==\n{|\n|-\n| Fremd\n| x\n|}")
        self.assertEqual(pokewiki.pokopia_challenges(art), [
            {"titel": "Neue Freundschaften (1)", "aufgabe": "mit 6× Pokémon anfreunden", "belohnung": "50 Münzen", "level": 1, "text": "Baue Habitate.", "taeglich": False},
            {"titel": "Bauen macht Laune! (1)", "aufgabe": "", "belohnung": "100 Münzen", "level": 2, "text": "", "taeglich": False},
            {"titel": "Kostbare Federn", "aufgabe": "1× Buntschwinge sammeln", "belohnung": "300 Münzen", "level": None, "text": "Sammle eine Buntschwinge.", "taeglich": True}])
        self.assertEqual(pokewiki.pokopia_challenges("== Nichts =="), [])

        _imp._derive_serebii(con, {"pokopia_items": items + [{"id": "y", "gruppe": "unbekannt"}]},
                             {"Alte Vase (Tapete)": dict(de, text="Tapete."), "Alte Vase": de})     # die Seite ohne Zusatz gewinnt
        self.assertEqual(con.execute("SELECT id, nr, gruppen, herkunft, name_de, text_de, orte_de FROM pokopia_item ORDER BY nr").fetchall(),
                         [("twig", 0, '["materials"]', '["Welkwüstia", "Trees"]', "", "", ""),
                          ("oldvase", 1, '["materials", "lostrelics(s)"]', '["Trübküstia"]', "Alte Vase", "Eine alte Vase.",
                           "Trübküstia, Begutachten einer Kleinen Fundsache")])
        # 0.99.56: dasselbe Rezept auf zwei Seiten zählt einmal
        self.assertEqual(con.execute("SELECT ergebnis, n, art, talent, zutaten, kommentar FROM pokopia_rezept").fetchall(),
                         [("Alte Vase", 3, "Werkbank", "Anzünden", '[{"name": "Lehm", "n": 2}, {"name": "Stein", "n": 1}]', "Nebenbei Staub")])

    def test_bulbapedia_wuensche(self):
        """0.99.52: Wünsche in Pokopia (Bulbapedia, erfunden): Tabellen mit Kopf nach Namen, rowspan, Vorlagen in Zellen,
        Zeilen als Vorlagen (Positions- und benannte Parameter), leere Zellen, Abschnitte ohne Gebiet."""
        from app import bulbapedia
        wt = ("Intro {{Pokopia}}\n==List of requests==\n===Bleak Beach===\n{| class=\"roundy\"\n|- style=\"x\"\n"
              "! Type !! Request !! Requester !! Objective !! Recipe\n|-\n"
              "| [[Habitat]] || A cozy spot || {{MSP/Pokopia|001|Bulbasaur}} {{p|Bulbasaur}} || Build a [[Tall grass|grass]] habitat<ref>x</ref> || {{i|Log}} ×2<br>{{i|Stone}}\n"
              "|-\n| rowspan=\"2\" | Item\n| Shiny thing || {{p|Pikachu}} || Bring \'\'\'3\'\'\' {{tt|stones|hint}} || —\n"
              "|-\n| Another || {{p|Pikachu}} || Do it ||\n|}\n"
              "==Event only==\n{{Request row|???|Party|{{p|Eevee}}|Dance}}\n"
              "{{Request row|type=Action|request=Named|requester={{p|Ditto}}|objective=Copy}}\n{{Request/foot}}\n"
              "==References==\n<references/>\n")
        self.assertEqual([(w["gebiet"], w["art"], w["titel"], w["von"], w["aufgabe"], w["rezept"]) for w in bulbapedia.pokopia_wuensche(wt)], [
            ("Bleak Beach", "Habitat", "A cozy spot", "Bulbasaur", "Build a grass habitat", "Log ×2, Stone"),
            ("Bleak Beach", "Item", "Shiny thing", "Pikachu", "Bring 3 stones", ""),
            ("Bleak Beach", "Item", "Another", "Pikachu", "Do it", ""),
            ("Event only", "???", "Party", "Eevee", "Dance", ""),
            ("Event only", "Action", "Named", "Ditto", "Copy", "")])
        self.assertEqual(bulbapedia.pokopia_wuensche("== Nichts =="), [])
        # 0.99.63: {{color|Farbe|Text}} ergibt den Text, nicht die Farbe
        self.assertEqual(bulbapedia.clean("Use {{color|F8970C|Leppa Berry}} to revive {{color|F8970C|3}} patches"),
                         "Use Leppa Berry to revive 3 patches")
        # 0.99.66: Namen in Fließtexten (erfunden): Pokémon mit Form, Items, eigener Name schlicht, nur ganze Wörter
        from app import abfragen
        rx = abfragen._namen_rx(["Holz", "Zweig"], {"Glutli": 4})
        self.assertEqual(abfragen.namen_hervor("Glutli mag Holz, Holzkohle und Zweig.", rx, {"Glutli": 4}, "Zweig"),
                         "«P4|Glutli» mag «I|Holz», Holzkohle und Zweig.")
        # 0.99.69: Endungen gehören zur Marke; Items mit Grundform für die Hoverkarte, auch Plurale mit Umlaut
        self.assertEqual(abfragen.namen_hervor("Glutlis Wunsch", rx, {"Glutli": 4}), "«P4|Glutlis» Wunsch")      # Genitiv
        it = abfragen._umlautplurale({"Stein": "Stein", "Ast": "Ast", "Blatt": "Blatt"})
        rx = abfragen._namen_rx(it, {})
        self.assertEqual(abfragen.namen_hervor("2 Steine, 3 Äste, Blättern und Gast", rx, {}, "", it),
                         "2 «I|Stein|Steine», 3 «I|Ast|Äste», «I|Blatt|Blättern» und Gast")
        self.assertEqual(abfragen.namen_hervor("«F8970C|Stein» und Stein", rx, {}, "", it), "«F8970C|Stein» und «I|Stein»")
        # 0.99.95: nach Anfang gebündelt; der längste Name gewinnt, auch bei drei Zeichen, Sonderzeichen und gleichem Anfang
        rx = abfragen._namen_rx(["Ast", "Astgabel", "Ast (alt)", "Asche", "K.O."], {"Astra": 7})
        self.assertEqual(abfragen.namen_hervor("Ast, Astgabeln, Astra, Ast (alt) K.O. Aste Astern Asch", rx, {"Astra": 7}),
                         "«I|Ast», «I|Astgabel|Astgabeln», «P7|Astra», «I|Ast (alt)» «I|K.O.» «I|Ast|Aste» Astern Asch")
        self.assertIsNone(abfragen._namen_rx(["ab"], {}))
        rx = abfragen._namen_rx({"Twig": "Zweig"}, {})                                     # englischer Text, Karte deutsch
        self.assertEqual(abfragen.namen_hervor("Bring 2 Twigs", rx, {}, "", {"Twig": "Zweig"}), "Bring 2 «I|Zweig|Twigs»")
        # 0.99.65: mit hervor bleibt die Farbe des Spiels für die Oberfläche
        self.assertEqual(bulbapedia.clean("Use {{color|F8970C|Leppa Berry}} now", hervor=True), "Use «F8970C|Leppa Berry» now")
        self.assertEqual(bulbapedia.GEBIET_DE["Bleak Beach"], "Trübküstia")

    def test_0_43_0_karten_dex_und_routentrainer(self):
        """Kartenpunkte eindeutschen und Bilder herauslösen, Nummer je Regional-Dex, Trainer von Ortsseiten (erfunden)."""
        import sqlite3
        from app import pokewiki, mapgenie, abfragen
        de = {"Potion": "Trank", "Fakemon": "Erfundemon"}
        self.assertEqual(mapgenie.text_de("Find a Potion near [Potion](https://x.test/Potion)", de),
                         "Find a Trank near [Trank](https://x.test/Potion)")
        mons, items = {"Erfundemon": 9001, "Zweitmon": 9002}, {"Supertrank": 26}
        pk, it, rest = abfragen.point_pics("**Zu Fuß:**\nErfundemon (Lv. 5), Zweitmon\nHier liegt ein Supertrank.", "",
                                           mons, abfragen.names_rx(mons, True), items, abfragen.names_rx(items))
        self.assertEqual([(x[0], x[2], x[3]) for x in pk], [(9001, "Zu Fuß", "Lv. 5"), (9002, "Zu Fuß", "")])
        self.assertEqual((it, rest), ([[26, "Supertrank"]], "**Zu Fuß:**\nHier liegt ein Supertrank."))
        pk, it, rest = abfragen.point_pics("**Bäume:**\nErfundemon", "", mons, abfragen.names_rx(mons, True), items, None)
        self.assertEqual((len(pk), rest), (1, ""))                      # Überschrift ohne übrigen Inhalt fällt weg

        con = sqlite3.connect(":memory:")
        con.executescript("""CREATE TABLE pokemon_moves (pokemon_id INTEGER, version_group_id INTEGER);
            CREATE TABLE form (id INTEGER, art INTEGER, standard INTEGER, relevant INTEGER);
            INSERT INTO form VALUES (1, 1, 1, 1), (2, 2, 1, 1), (3, 3, 1, 1);
            CREATE TABLE spiel (id INTEGER); INSERT INTO spiel VALUES (15);
            CREATE TABLE pokedexes (id INTEGER, identifier TEXT);
            INSERT INTO pokedexes VALUES (1, 'national'), (12, 'kalos-central'), (13, 'kalos-coastal');
            CREATE TABLE pokedex_version_groups (pokedex_id INTEGER, version_group_id INTEGER);
            INSERT INTO pokedex_version_groups VALUES (1, 15), (12, 15), (13, 15);
            CREATE TABLE pokemon_dex_numbers (species_id INTEGER, pokedex_id INTEGER, pokedex_number INTEGER);
            INSERT INTO pokemon_dex_numbers VALUES (1, 1, 1), (2, 1, 2), (3, 1, 3), (1, 12, 80), (1, 13, 5), (2, 13, 7);""")
        importer._derive_spiel_form(con)
        self.assertEqual(con.execute("SELECT form, nr, dex, dexk FROM spiel_form ORDER BY form").fetchall(),
                         [(1, 80, 0, ""), (2, 7, 1, "K")])                # erst der erste Dex, sonst Kürzel; 3 fehlt im Spiel

        wt = """==== Trainer ====
{{Team/Kopf|Überschrift=Trainer}}
{{Team/Zeile|Edition=FRBG|Trainerklasse=Käfersammler|Trainername=Käfersammler|Name=Erfo|id1=010|lvl1=6|id2=013|lvl2=6}}
{{Team/Zeile|Edition=FRBG|Trainerklasse=Arenaleiter|Trainername=Arenaleiter|Name=Erfundo|id1=074|lvl1=12}}"""
        ts = pokewiki.trainer_teams(wt, "Route 99 (Erfunden)", pokewiki.ORT_ROLLE)
        self.assertEqual([(t["name"], t["rolle"], t["titel"]) for t in ts],
                         [("Käfersammler Erfo", "Trainer", "Route 99 (Erfunden)"), ("Arenaleiter Erfundo", "Arenaleiter", "Route 99 (Erfunden)")])
        own = pokewiki.trainer_teams("""{{Team/Kopf|Überschrift=Arena}}
{{Team/Zeile|Edition=FRBG|Trainerklasse=Arenaleiter|Trainername=Erfundo|id1=074|lvl1=12}}""", "Erfundo", "Arenaleiter")
        both = pokewiki.dedupe_teams(ts + own)
        self.assertEqual([t["name"] for t in both], ["Erfundo", "Käfersammler Erfo"])   # die Trainerseite gilt
        self.assertNotIn("seite_rolle", both[0])

    def test_0_44_0_ironmon_und_raidnester(self):
        """HGSS-Weltkarte (TypeScript-Punkte, WebP-Kopf, Kacheln aus dem Browser) und Raid-Nester (erfundene Daten)."""
        import base64
        from app import ironmon, raidnester
        ts = """export const trainers = [
  // Rt 30
  {
    name: "Bug Catcher Erfo",
    numPokemon: 2,
    pokemonLevels: [3, 6],
    x: 700,
    y: 400,
  },
  // {
  //   name: "Lass Alt",
  //   x: 0,
  // },
  // Erfundener Turm
  // 2F
  {
    name: "Sage Testo",
    pokemonLevels: [9],
    x: 900,
    y: 300,
    tooltipPosition: TooltipPosition.Bottom,
  },
];"""
        tr = ironmon.objects(ts)
        self.assertEqual([(t["name"], t["ort"], t["teil"], t["pokemonLevels"]) for t in tr],
                         [("Bug Catcher Erfo", "Rt 30", "", [3, 6]), ("Sage Testo", "Erfundener Turm", "2F", [9])])
        it = ironmon.objects("  // Rt 30\n  {\n    x: 710,\n    y: 410,\n    type: ItemType.Hidden,\n  },")
        self.assertEqual(it[0]["type"], "Hidden")
        self.assertEqual((ironmon.trainer_name("Bug Catcher Erfo"), ironmon.trainer_name("Unbekannt X")), ("Käfersammler Erfo", "Unbekannt X"))
        head = b"RIFF\0\0\0\0WEBPVP8X\x0a\0\0\0\0\0\0\0" + (1999).to_bytes(3, "little") + (999).to_bytes(3, "little")
        self.assertEqual(ironmon.webp_size(head), (2000, 1000))
        m = ironmon.parse("johto", 2000, 1000, tr, it)
        self.assertEqual((m["bild_z"], m["min_zoom"], m["max_zoom"]), (3, 0, 3))
        self.assertEqual(sorted(o[4] for o in m["orte"] if o[1] == 1), ["Erfundener Turm", "Route 30"])
        self.assertIn("**Pokémon:** 2, Level 3, 6", next(o[5] for o in m["orte"] if o[4] == "Käfersammler Erfo"))
        self.assertEqual((ironmon.tile_range(m, 3), ironmon.tile_range(m, 1), ironmon.tile_range(m, 4)), ((8, 4), (2, 1), None))
        self.assertEqual(ironmon.tile(m, 3, 7, 3), ("im/johto/3/7-3.png", None))
        self.assertIsNone(ironmon.tile(m, 3, 8, 0))
        with im_paket(abruf, "_mg_map", lambda s, k: m if k == "im-johto" else None):
            png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + bytes(20)).decode()
            self.assertEqual(abruf.tile_upload({"spiel": "x", "karte": "im-johto", "kacheln": [[3, 0, 0, png]]}), {"gespeichert": 1})
            f = abruf.mg_dir("kacheln", "im", "johto", "3", "0-0.png")
            self.assertTrue(os.path.isfile(f))
            os.remove(f)
            for bad in ([[3, 9, 0, png]], [[3, 0, 0, base64.b64encode(b"GIF89a").decode()]], [["3", 0, 0, png]]):
                with self.assertRaises(ValueError):
                    abruf.tile_upload({"spiel": "x", "karte": "im-johto", "kacheln": bad})
            with self.assertRaises(ValueError):
                abruf.tile_upload({"spiel": "x", "karte": "rn-ct", "kacheln": []})
            st = abruf.tile_convert_state("x", "im-johto")
            self.assertEqual((st["fertig"], st["fehlen"], st["bild"]), (False, 32 + 8 + 2 + 1, False))

        cs = """        private static readonly string[] LocationNames =
        [
            "Erfundenes Feld",
        ];"""
        names = raidnester.location_names(cs)
        self.assertEqual(names, ["Erfundenes Feld"])
        ns = raidnester.nests("""            new NestHashDetail(0x1, 0x2, 0, 185, 977), //16 52
//            new NestHashDetail(0x1, 0x2, 0, 1, 1),
            new NestHashDetail(0x3, 0x4, 33, 500, 800),""", names)
        self.assertEqual(ns, [("wa", 185, 977, "Erfundenes Feld", 1, 2), ("ct", 500, 800, "", 3, 4)])
        self.assertEqual((raidnester.area_of(16), raidnester.area_of(17), raidnester.area_of(43)), ("wa", "ioa", "ct"))
        r = raidnester.parse(ns, "wa", 458, 1064)
        self.assertEqual((r["slug"], len(r["orte"]), r["bilder"][0][5]), ("rn-wa", 2, "rn/wa.png"))
        self.assertTrue(r["gruppen"][0]["titel"].startswith("Orte"))
        self.assertEqual(raidnester.png_size(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + (458).to_bytes(4, "big") + (1064).to_bytes(4, "big")), (458, 1064))

    def test_raids_und_crypto_lesen(self):
        rec = (25).to_bytes(2, "little") + bytes([0, 0, 1, 2, 0, 35]) + b"".join(m.to_bytes(2, "little") for m in (85, 609, 0, 0)) \
            + bytes([12, 0, 3, 100]) + bytes(4)
        self.assertEqual(len(rec), 0x18)
        self.assertEqual(importer.pkhex_raids(rec + bytes(0x18), 0x18), [(25, 0, 35, 3, 11, [85, 609], 100, 2)])  # Tera 12 → Wasser (11)
        text = """internal static readonly EncounterShadow3Colo[] Shadow =
    [
        new(01, 03000, Erfunden) { Species = 296, Level = 30, Moves = new(193,116,233,238), Location = 005 }, // Erfundenmon: Peon Erfunden @ Testdorf
        new(02, 04000, First)    { Species = 153, Level = 30, Location = 003 }, // Zweitmon: Peon Zwei @ Testburg -- Hinweis
    ];"""
        self.assertEqual(importer.pkhex_shadow(text), [(1, 296, 30, [193, 116, 233, 238], 3000, "Peon Erfunden", "Testdorf"),
                                                      (2, 153, 30, [], 4000, "Peon Zwei", "Testburg")])
        # 0.99.62: deutsche Trainer und Orte aus der Liste des PokéWiki (erfunden), über Art und Level; ohne Treffer bleibt PKHeX
        from app import pokewiki
        liste = ("Intro\n{| class=\"pwtable1\"\n! Sprite\n! Pokémon\n! Level\n! Fangort\n! Trainer\n|-\n"
                 "| {{Sprite|296|col}} || [[Makuhita]] || 30 || [[Testort]] / [[Zweitort]] (Geschenk) || [[Peon]] [[Erfunda]]\n|-\n"
                 "| {{Sprite|025|col}} || [[Pikachu]] || 10 || [[Ort]] || Niemand\n|-\n| ohne Nummer || x || 1 || y || z\n|}\n[[Kategorie:Liste]]")
        rows = pokewiki.crypto_liste(liste)
        self.assertEqual(rows, [{"art": 296, "level": 30, "orte": ["Testort", "Zweitort (Geschenk)"], "trainer": "Peon Erfunda"},
                                {"art": 25, "level": 10, "orte": ["Ort"], "trainer": "Niemand"}])
        import sqlite3
        con = sqlite3.connect(":memory:")
        with mock.patch.object(importer, "_form_maps", return_value=({}, {296: 2960, 153: 1530})):
            self.assertEqual(importer._derive_crypto(con, {"_crypto": {"colosseum": text}}, {"colosseum": rows}), 2)
        self.assertEqual(con.execute("SELECT nr, trainer, orte FROM crypto ORDER BY nr").fetchall(),
                         [(1, "Peon Erfunda", '["Testort", "Zweitort (Geschenk)"]'), (2, "Peon Zwei", '["Testburg"]')])

    def test_kampftagebuch(self):
        db.migrate()
        server.add_battle({"spiel": "champions", "ergebnis": "niederlage", "team": [1, 2], "gegner": [3, 4], "notiz": " erfunden "})
        server.add_battle({"spiel": "champions", "ergebnis": "sieg", "team": [1, 2], "gegner": [3]})
        server.add_battle({"spiel": "anderes", "ergebnis": "sieg", "gegner": [9]})
        with self.assertRaises(ValueError):
            server.add_battle({"spiel": "champions", "ergebnis": "unentschieden"})
        log = server.battle_log("champions")
        self.assertEqual((log["kaempfe"], log["siege"]), (2, 1))
        self.assertEqual(log["gegner"][0], {"id": 3, "kaempfe": 2, "siege": 1})
        self.assertEqual(log["rows"][-1]["notiz"], "erfunden")
        dump = json.loads(json.dumps(server.export()))
        self.assertEqual(len(dump["kampftagebuch"]), 3)
        server.delete_battle({"id": log["rows"][0]["id"]})
        self.assertEqual(server.battle_log("champions")["kaempfe"], 1)
        server.restore(dump)
        self.assertEqual(server.battle_log("champions")["kaempfe"], 2)
        del dump["kampftagebuch"]                       # ältere Sicherung ohne Tagebuch lässt es stehen
        server.restore(dump)
        self.assertEqual(server.battle_log("champions")["kaempfe"], 2)

    def test_kampftagebuch_je_kampfart_und_saison(self):
        """0.99.108: Kampfart und eingesetzte Pokémon je Kampf; die Saison folgt aus dem Zeitpunkt."""
        import sqlite3
        con = sqlite3.connect(db.user_path())            # user.db von vor 0.99.108
        con.execute("CREATE TABLE kampf (id INTEGER PRIMARY KEY, spiel TEXT, at TEXT, ergebnis TEXT, team TEXT, gegner TEXT, notiz TEXT)")
        con.execute("INSERT INTO kampf (spiel, at, ergebnis, team, gegner, notiz) VALUES ('champions', '2026-10-01T10:00:00+00:00', 'sieg', '[1, 2]', '[9]', '')")
        con.commit()
        con.close()
        db.migrate()
        def kampf(at, ergebnis, art, *eingesetzt):
            with mock.patch.object(server, "_now", lambda: at):
                server.add_battle({"spiel": "champions", "ergebnis": ergebnis, "team": [1, 2, 3, 4], "gegner": [9], "kampfart": art, "eingesetzt": list(eingesetzt)})
        kampf("2026-12-02T01:30:00+00:00", "sieg", "einzel", 3, 1, 2)
        kampf("2026-12-02T02:30:00+00:00", "sieg", "einzel", 1, 2, 3)
        kampf("2026-12-03T02:30:00+00:00", "niederlage", "einzel", 2, 1, 3)
        kampf("2026-12-04T02:30:00+00:00", "niederlage", "doppel", 1, 2, 3, 4, 77)        # 77 ist nicht im Team
        log = server.battle_log("champions")
        self.assertEqual((log["kaempfe"], log["ohne_kampfart"], log["saisons"]), (5, 1, ["M-9", "M-8", "M-6"]))
        self.assertEqual([(r["saison"], r["kampfart"], r["eingesetzt"]) for r in log["rows"]][-2:], [("M-8", "einzel", [3, 1, 2]), ("M-6", "", [])])
        self.assertEqual(log["rows"][0]["eingesetzt"], [1, 2, 3, 4])
        ein = server.battle_log("champions", "einzel")
        self.assertEqual((ein["kaempfe"], ein["siege"], ein["auswahl"]), (3, 2, [{"ids": [1, 2, 3], "kaempfe": 3, "siege": 2}]))      # Reihenfolge egal
        neun = server.battle_log("champions", "einzel", "M-9")
        self.assertEqual((neun["kaempfe"], neun["siege"], neun["eigene"][0]["kaempfe"], neun["saisons"]), (2, 1, 2, ["M-9", "M-8", "M-6"]))
        self.assertEqual(server.battle_log("champions", None, "M-1")["rows"], [])
        dump = json.loads(json.dumps(server.export()))
        server.restore(dump)
        self.assertEqual([{k: v for k, v in r.items() if k != "id"} for r in server.battle_log("champions")["rows"]],
                         [{k: v for k, v in r.items() if k != "id"} for r in log["rows"]])
        for r in dump["kampftagebuch"]:                  # Sicherung von vor 0.99.108
            del r["kampfart"], r["eingesetzt"]
        server.restore(dump)
        self.assertEqual(server.battle_log("champions")["ohne_kampfart"], 5)

    def test_alte_generationen(self):
        from app import abfragen
        self.assertTrue(abfragen.no_abilities({"kennung": "crystal", "gen": 2}))
        self.assertTrue(abfragen.no_abilities({"kennung": "lets-go-pikachu-lets-go-eevee", "gen": 7}))
        self.assertFalse(abfragen.no_abilities({"kennung": "emerald", "gen": 3}))
        self.assertEqual(abfragen.old_class({"klasse": 3, "typ": 1}, 3)["klasse"], 2)    # Normal ist bis Gen 3 physisch
        self.assertEqual(abfragen.old_class({"klasse": 2, "typ": 10}, 1)["klasse"], 3)   # Feuer speziell
        self.assertEqual(abfragen.old_class({"klasse": 2, "typ": 10}, 4)["klasse"], 2)   # ab Gen 4 je Attacke
        self.assertEqual(abfragen.old_class({"klasse": 1, "typ": 1}, 1)["klasse"], 1)    # Status bleibt

    def test_abgleich_parallel(self):
        from app import abruf, sources
        # Ergebnisse und Fehler je Aufgabe
        r = abruf._parallel({"a": lambda: 1, "b": lambda: 1 / 0})
        self.assertEqual(r["a"], 1)
        self.assertIsInstance(r["b"], ZeroDivisionError)
        # zwei Quellen am selben Server: Abrufe nie gleichzeitig, die Pause gilt für beide zusammen
        busy, over = [0], []
        def fake(url, timeout=40, headers=None, raw=False):
            busy[0] += 1
            over.append(busy[0])
            time.sleep(0.01)
            busy[0] -= 1
            return "x"
        old = sources.fetch
        sources.fetch = fake
        try:
            a, b = abruf._Source("pkhex", lambda m: None, pause=0), abruf._Source("spawns", lambda m: None, pause=0)
            abruf._parallel({"a": lambda: [a.get("https://erfunden.example/1") for _ in range(5)],
                             "b": lambda: [b.get("https://erfunden.example/2") for _ in range(5)]})
        finally:
            sources.fetch = old
        self.assertEqual(max(over), 1)
        self.assertEqual(a.n + b.n, 10)

    def test_potential_weiteste_form(self):
        from app import abfragen
        D = type("D", (), {})()
        D.forms = {1: {"art": 1}, 2: {"art": 2}, 3: {"art": 3}, 10: {"art": 10}, 11: {"art": 11}}
        stages = {1: 0, 2: 1, 3: 2, 10: 0, 11: 1}
        with im_paket(abfragen, "_stage", lambda D, arten: {a: stages[a] for a in arten}):
            pot = [{"id": 1, "plus": 9.0, "wird": {"id": 3}}, {"id": 2, "plus": 8.0, "wird": {"id": 3}}, {"id": 10, "plus": 5.0, "wird": {"id": 11}}]
            got = abfragen._furthest(pot, D, set())
            self.assertEqual(sorted(r["id"] for r in got), [2, 10])       # je Endstufe nur die weiteste gefangene Stufe
            self.assertEqual([r["id"] for r in abfragen._furthest(pot, D, {11})], [2])   # Endstufe schon gefangen oder vorgeschlagen
            # gleiche Stufe: das Mitglied im Team geht dem gefangenen vor
            pot2 = [{"id": 2, "plus": 9.0, "wird": {"id": 3}}, {"id": 2, "plus": 4.0, "wird": {"id": 3}, "im_team": True}]
            self.assertTrue(abfragen._furthest(pot2, D, set())[0].get("im_team"))

    def test_uebertragen(self):
        db.migrate()
        server.set_mark("gefangen", {"spiel": "legends-arceus", "id": [403, 404, 25]})
        for von, nach in (("pokopia", "pokemon-home"), ("pokemon-home", "pokopia")):      # 0.99.35: Pokopia ohne Verbindung
            with self.assertRaises(ValueError):
                server.transfer({"von": von, "nach": nach, "ids": [25]})
        server.transfer({"von": "pokopia", "nach": "freilassen", "ids": [25]})          # freilassen geht
        server.transfer({"von": "legends-arceus", "nach": "pokemon-home", "ids": [403, 404]})
        self.assertEqual(server.marked("gefangen", "legends-arceus"), [25])
        self.assertEqual(sorted(server.marked("gefangen", "pokemon-home")), [403, 404])
        server.transfer({"von": "legends-arceus", "nach": "pokemon-home", "ids": [25], "behalten": True})
        self.assertEqual(server.marked("gefangen", "legends-arceus"), [25])
        server.transfer({"von": "pokemon-home", "nach": "freilassen", "ids": [403], "behalten": True})
        self.assertEqual(sorted(server.marked("gefangen", "pokemon-home")), [25, 404])
        with self.assertRaises(ValueError):
            server.transfer({"von": "pokemon-home", "nach": "pokemon-home", "ids": [25]})

    def test_entscheidung(self):
        db.migrate()
        server.decide({"art": "pruefung", "schluessel": "form:25:KP", "wert": "showdown"})
        con = db.user()
        self.assertEqual(con.execute("SELECT wert FROM entscheidung").fetchone()[0], "showdown")
        con.close()
        with self.assertRaises(ValueError):
            server.decide({"art": "anders", "schluessel": "x", "wert": "pokeapi"})

    def test_sicherung(self):
        db.migrate()
        for d in range(20):
            db.backup(datetime(2026, 1, 1).date() + timedelta(days=d))
        self.assertEqual(len(os.listdir(os.path.join(self.dir, "sicherung"))), db.BACKUP_KEEP)


class Betrieb(TempData):
    """0.58.0: Der Abgleich übersteht einen Neustart, der Zeitplan hat eine feste Uhrzeit, der Stand ist schlank."""

    def setUp(self):
        super().setUp()
        abruf._REST.clear()

    def tearDown(self):
        abruf._REST.clear()
        super().tearDown()

    def test_zeitplan_feste_uhrzeit(self):
        open(db.pokeapi_path(), "w").close()
        utc = lambda *a: datetime(*a, tzinfo=timezone.utc)
        self.assertEqual(abruf.load_settings()["uhr"], "02:30")
        # von Hand am Nachmittag gestartet: Der nächste Lauf hängt nicht an dieser Uhrzeit, sondern am festen Termin
        store.save_json("sync.json", {"started": utc(2026, 11, 1, 15, 0).isoformat(), "finished": utc(2026, 11, 1, 15, 9).isoformat(), "ok": True})
        self.assertFalse(abruf.due(at=utc(2026, 11, 7, 23, 0)))
        self.assertFalse(abruf.due(at=utc(2026, 11, 8, 2, 29)))
        self.assertTrue(abruf.due(at=utc(2026, 11, 8, 2, 30)))
        self.assertTrue(abruf.due(at=utc(2026, 11, 8, 15, 0)))          # verpasst (Server war aus): am selben Tag nachholen
        self.assertEqual(abruf.next_run(at=utc(2026, 11, 2, 0, 0)), "2026-11-08T02:30:00+00:00")
        self.assertEqual(abruf.next_run(at=utc(2026, 11, 20, 12, 0)), "2026-11-21T02:30:00+00:00")
        # andere Uhrzeit, jeden Tag
        self.assertEqual(abruf.save_settings({"uhr": "23:15", "tage": 1})["uhr"], "23:15")
        store.save_json("sync.json", {"started": utc(2026, 11, 5, 23, 15).isoformat(), "finished": "x", "ok": True})
        self.assertFalse(abruf.due(at=utc(2026, 11, 6, 23, 14)))
        self.assertTrue(abruf.due(at=utc(2026, 11, 6, 23, 15)))
        # ein Lauf kurz vor dem Termin desselben Tages zählt für diesen Tag
        store.save_json("sync.json", {"started": utc(2026, 11, 6, 22, 0).isoformat(), "finished": "x", "ok": True})
        self.assertFalse(abruf.due(at=utc(2026, 11, 6, 23, 30)))
        self.assertTrue(abruf.due(at=utc(2026, 11, 7, 23, 30)))
        for bad in ("24:00", "7:5", "", None, "02:30:00"):
            with self.assertRaises(ValueError):
                abruf.save_settings({"uhr": bad})
        # kaputte Einstellung von Hand: Vorgabe statt Absturz des Zeitplans
        store.save_json("settings.json", {"auto": True, "tage": 7, "sprites": True, "uhr": "abends"})
        self.assertEqual(abruf.load_settings()["uhr"], "02:30")
        abruf.save_settings({"auto": False})
        self.assertEqual(abruf.next_run(), "")
        self.assertFalse(abruf.due(at=utc(2027, 1, 1, 3, 0)))

    def test_sperre_uebersteht_neustart(self):
        def fake(url, timeout=40, headers=None, raw=False):
            raise sources.FetchError(url, 429)
        log = []
        with mock.patch.object(sources, "fetch", fake), im_paket(abruf, "sleep", lambda s: None):
            src = abruf._Source("smogon", log.append, pause=0)
            self.assertIsNone(src.get("https://beispiel.invalid/a"))
            self.assertIsNone(src.get("https://beispiel.invalid/b"))
        self.assertEqual((src.n, src.blocked), (1, True))                # nach der Sperre keine zweite Anfrage
        at = abruf.now()
        until = abruf.rest_until("smogon")
        self.assertTrue(abruf._iso(at + timedelta(hours=23)) < until <= abruf._iso(at + timedelta(hours=24, minutes=1)))
        # die Quelle ruht und, für den Verbindungstest, der Server, der gesperrt hat
        self.assertEqual(store.load_json(abruf.REST_FILE, {}), {"smogon": until, "server:beispiel.invalid": until})
        abruf._REST.clear()                                              # Neustart: nichts mehr im Speicher
        self.assertEqual(abruf._resting({}, "smogon", at), until)
        self.assertEqual(abruf._resting({}, "pokeapi", at), "")
        self.assertEqual(abruf.status()["rest"]["smogon"], until)
        # eine kürzere Ruhe verkürzt eine längere nicht; abgelaufene fallen weg
        self.assertEqual(abruf.rest_set("smogon", hours=1), until)
        abruf.rest_set("alt", hours=1, at=at - timedelta(hours=3))
        abruf.rest_set("neu", hours=1)
        self.assertEqual(sorted(store.load_json(abruf.REST_FILE, {})), ["neu", "server:beispiel.invalid", "smogon"])
        # große Item-Bilder (Serebii) lassen die Extras von GitHub nicht mitruhen
        with mock.patch.object(sources, "fetch", fake), im_paket(abruf, "sleep", lambda s: None):
            abruf._Source("extras", log.append, pause=0, ruhe="itemhq").get("https://beispiel.invalid/c")
        self.assertTrue(abruf.rest_until("itemhq"))
        self.assertEqual(abruf.rest_until("extras"), "")

    def test_verbindungstest_fragt_ruhende_server_nicht(self):
        host = "raw.githubusercontent.com"
        until = abruf.rest_set("server:" + host)
        seen = []
        def fake(url, timeout=40, encoding="", headers=None, raw=False, limit=None, data=None):
            seen.append(url)
            return {"error": "", "status": 404, "server": "x", "text": "nicht da", "body": b""}
        abruf._HOST_LAST.pop("www.serebii.net", None)
        with mock.patch.object(sources, "request", fake), im_paket(abruf, "sleep", lambda s: None):
            lines = abruf.diagnose({}, {})
        self.assertTrue(seen and not any(host in u for u in seen))
        ruht = [x for x in lines if "nicht gefragt" in x]
        self.assertTrue(ruht and all(f"{host} ruht nach einer Sperre bis {until[:16].replace('T', ' ')} UTC" in x for x in ruht))
        self.assertTrue(any(x.startswith("PokéAPI, types.csv: nicht gefragt") for x in ruht))
        self.assertFalse(any(x.endswith(": keine Antwort") for x in lines))
        # der Test führt dieselbe Uhr je Server wie der Abgleich (gemeinsame Pause)
        self.assertIn("www.serebii.net", abruf._HOST_LAST)

    def _lauf(self, *patches):
        def fake(url, timeout=40, headers=None, raw=False):
            raise sources.FetchError(url, 404)
        with mock.patch.object(sources, "fetch", fake), im_paket(abruf, "sleep", lambda s: None), \
                im_paket(abruf, "start_stock", lambda: None):
            with contextlib.ExitStack() as stapel:
                for ziel, name, neu in patches:
                    stapel.enter_context(im_paket(ziel, name, neu))              # auch in den Modulen des Pakets
                return abruf.run()

    def test_smogon_holt_doppel_und_einzel(self):
        """0.99.101: je Kampfart eine Datei; Übersicht und Ordner nur einmal, bei gleichem Stand keine große Datei."""
        from app import smogon
        gerufen, formate = [], ["gen9championsvgc2026regmc", "gen9championsvgc2026regmcbo3", "gen9championsbssregmc"]
        chaos = lambda url: json.dumps({"info": {"number of battles": 7}, "data": {("Einzelmon" if "bss" in url else "Doppelmon"): {"usage": 0.5}}})
        def fake(url, timeout=40, headers=None, raw=False):
            gerufen.append(url.replace("https://www.smogon.com/stats/", ""))
            if url.endswith("/stats/"):
                return '<a href="2026-11/">x</a><a href="2026-12/">x</a>'
            if url.endswith("/chaos/"):
                return "" if "2026-12" in url else "".join(f'<a href="{f}-1630.json"></a>' for f in formate)
            return "kaputt" if kaputt and "vgc" in url else chaos(url)
        def lauf():
            gerufen.clear()
            st, log = {"sources": {}, "rest": {}}, []
            with mock.patch.object(sources, "fetch", fake), im_paket(abruf, "sleep", lambda s: None):
                abruf._smogon(st, log.append, abruf.now())
            self.assertIn("smogon", st["sources"])
            return log
        mon = lambda datei: [p["name"] for p in store.load_json(datei, {}).get("pokemon", [])]
        kaputt = True                                   # eine unlesbare Datei hält die andere Kampfart nicht auf
        self.assertTrue(any("nicht lesbar" in x for x in lauf()))
        self.assertEqual((mon("smogon.json"), mon("smogon_einzel.json")), ([], ["Einzelmon"]))
        kaputt = False
        lauf()
        self.assertEqual(gerufen, ["", "2026-12/chaos/", "2026-11/chaos/", "2026-11/chaos/gen9championsvgc2026regmc-1630.json"])
        self.assertEqual((mon("smogon.json"), mon("smogon_einzel.json")), (["Doppelmon"], ["Einzelmon"]))
        lauf()
        self.assertEqual(len(gerufen), 3)
        # 0.99.107: eine Kurzfassung mit altem Aufbau (ohne Verteilungen) holt der nächste Lauf neu, obwohl der Monat gleich ist
        alt = store.load_json("smogon_einzel.json", {})
        store.save_json("smogon_einzel.json", {k: v for k, v in alt.items() if k != "fassung"})
        lauf()
        self.assertEqual((gerufen[-1], len(gerufen)), ("2026-11/chaos/gen9championsbssregmc-1630.json", 4))
        self.assertEqual(store.load_json("smogon_einzel.json", {})["fassung"], smogon.FASSUNG)

    def test_stand_nach_jeder_quelle(self):
        snaps = []
        def smogon(st, log, at):
            snaps.append(store.load_json("sync.json", {}))               # was stünde nach einem Neustart genau jetzt da?
            st["sources"]["smogon"] = {"ok": True, "requests": 0}
            snaps.append(store.load_json("sync.json", {}))
            st["rest"]["smogon"] = "2099-01-01T00:00:00+00:00"
            snaps.append(store.load_json("sync.json", {}))
        self.assertTrue(self._lauf((abruf, "_smogon", smogon)))
        a, b, c = snaps
        self.assertTrue(a["laeuft"] and "finished" not in a)
        self.assertTrue(any("Abgleich gestartet" in x for x in a["log"]))
        self.assertIn("pokeapi", a["sources"])                           # die fertige Quelle steht schon auf der Platte
        self.assertNotIn("smogon", a["sources"])
        self.assertEqual(b["sources"]["smogon"], {"ok": True, "requests": 0})
        self.assertEqual(c["rest"]["smogon"], "2099-01-01T00:00:00+00:00")
        end = store.load_json("sync.json", {})
        self.assertTrue(end["finished"] and "laeuft" not in end and end["versuch"] == 1)
        self.assertFalse(abruf.status()["unterbrochen"])
        self.assertFalse(abruf._running.locked())

    def test_unterbrochener_lauf_wird_fortgesetzt(self):
        open(db.pokeapi_path(), "w").close()
        abruf.save_settings({"auto": False})
        at = abruf.now()
        halb = {"started": abruf._iso(at - timedelta(minutes=3)), "ok": False, "laeuft": True, "versuch": 1,
                "log": ["02:30:00 Abgleich gestartet (Zeitplan)", "02:31:10 PokéAPI: 204 Dateien"],
                "sources": {"pokeapi": {"ok": True}}, "rest": {"showdown": "2099-01-01T00:00:00+00:00"}}
        store.save_json("sync.json", halb)
        self.assertTrue(abruf.status()["unterbrochen"])
        self.assertTrue(abruf.brief()["unterbrochen"])
        self.assertTrue(abruf.due(at=at))                                # auch ohne Zeitplan: ein begonnener Lauf wird beendet
        os.remove(db.pokeapi_path())
        self.assertTrue(self._lauf())
        end = store.load_json("sync.json", {})
        self.assertEqual(end["log"][:2], halb["log"])                    # das Protokoll des unterbrochenen Laufs bleibt
        self.assertTrue(any("unterbrochen" in x and "Versuch 2" in x for x in end["log"]))
        self.assertEqual((end["versuch"], "laeuft" in end), (2, False))
        self.assertEqual("offen_seit" in end, not end["ok"])             # 0.99.105: bis ein Lauf gelingt, zählt der erste Anlauf (abruf.steht)
        self.assertEqual(end["rest"]["showdown"], "2099-01-01T00:00:00+00:00")     # Ruhezeiten übernommen
        # stürzt der Lauf jedes Mal mit ab, wird er nicht endlos sofort wiederholt
        open(db.pokeapi_path(), "w").close()
        store.save_json("sync.json", dict(halb, versuch=abruf.RESUME_MAX + 1))
        self.assertFalse(abruf.due(at=at))
        self.assertTrue(abruf.due(at=at + timedelta(hours=1)) is False)  # Zeitplan aus: dann gar nicht von selbst
        abruf.save_settings({"auto": True})
        self.assertTrue(abruf.due(at=at + timedelta(hours=1)))           # mit Zeitplan wie nach einem Fehlschlag: nach einer Stunde

    def test_prozess_mitten_im_lauf_beendet(self):
        """Wie ein Neustart des Containers: ein eigener Prozess beginnt den Abgleich und wird hart beendet (SIGKILL),
        während die erste Quelle noch antwortet. Der Stand auf der Platte reicht, um den Lauf fortzusetzen."""
        import subprocess
        import sys
        code = ("import time\nfrom app import abruf, sources\nfrom tests.basis import im_paket\n"
                "sources.fetch = lambda url, **kw: time.sleep(60)\n"
                "with im_paket(abruf, 'start_stock', lambda: None):\n    abruf.run()\n")
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        child = subprocess.Popen([sys.executable, "-c", code], cwd=root, env=dict(os.environ, DATA_DIR=self.dir),
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if store.load_json("sync.json", {}).get("laeuft"):
                    break
                time.sleep(0.1)
        finally:
            child.kill()
            child.wait(10)
        halb = store.load_json("sync.json", {})
        self.assertTrue(halb.get("laeuft") and "finished" not in halb)
        self.assertTrue(any("Abgleich gestartet" in x for x in halb["log"]))
        self.assertTrue(abruf.status()["unterbrochen"])
        self.assertTrue(abruf.due())
        self.assertTrue(self._lauf())
        end = store.load_json("sync.json", {})
        self.assertEqual(end["log"][0], halb["log"][0])
        self.assertTrue(any("unterbrochen" in x for x in end["log"]))
        self.assertTrue(end["finished"] and "laeuft" not in end)

    def test_knapper_platz_laesst_bilder_warten(self):
        """0.99.78: Unter FREI_KNAPP holt der Lauf keine Bilder und Karten; am Ende zählt er den Datenordner für die Statuskarte."""
        def nie(*a, **k):
            raise AssertionError("Bilder trotz knappem Platz")
        self.assertTrue(self._lauf((abruf, "platz_knapp", lambda: 900 * 1024 ** 2), (abruf, "_media", nie), (abruf, "_media_tiles", nie),
                                   (abruf, "_media_mg", nie), (abruf, "_media_itemhq", nie)))
        end = store.load_json("sync.json", {})
        self.assertTrue(any("Bilder und Karten warten: auf dem Laufwerk sind nur noch 900 MB frei" in x for x in end["log"]), end["log"])
        self.assertFalse(any("abgebrochen" in x for x in end["log"]), end["log"])
        self.assertGreater(end["datenordner"], 0)

    def test_fehler_ausserhalb_der_quellen(self):
        def kaputt():
            raise RuntimeError("Platte weg")
        self.assertTrue(self._lauf((db, "backup", kaputt)))
        end = store.load_json("sync.json", {})
        self.assertTrue(end["finished"] and "laeuft" not in end)
        self.assertIs(end["ok"], False)
        self.assertTrue(any("Abgebrochen: RuntimeError: Platte weg" in x for x in end["log"]))
        self.assertIn(("abgleich", "Lauf", "RuntimeError"), {(x["quelle"], x["wo"], x["art"]) for x in fehler.liste()})    # 0.58.1
        self.assertFalse(abruf._running.locked())
        # lässt sich der Stand nicht schreiben, läuft der Abgleich trotzdem zu Ende
        def voll(name, obj):
            raise OSError("kein Platz")
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertTrue(self._lauf((store, "save_json", voll)))
        self.assertIn("Stand des Abgleichs speichern: kein Platz", err.getvalue())
        self.assertFalse(abruf._running.locked())


class Fehler(TempData):
    """0.58.1: Fehler werden gezählt statt verschluckt; eine fehlende Tabelle (ältere Datenbank) ist kein Fehler."""

    def setUp(self):
        super().setUp()
        fehler._reg.update(dir=None, liste={}, gedruckt=set())

    def tearDown(self):
        fehler._reg.update(dir=None, liste={}, gedruckt=set())
        super().tearDown()

    def test_abgebrochene_verbindung_ist_kein_fehler(self):
        """0.99.50: Schließt der Browser die Verbindung, bevor die Antwort fertig ist, landet nichts im Register und der
        Dienst schickt keine 500 hinterher; ein echter Fehler zählt weiter."""
        from app import server
        h = server.Handler.__new__(server.Handler)
        h.command, h.close_connection = "GET", False
        h._send = mock.Mock()
        for e in (BrokenPipeError(32, "Broken pipe"), ConnectionResetError()):
            h._fail("/api/speicher", e)
        h._send.assert_not_called()
        self.assertTrue(h.close_connection)
        self.assertEqual(fehler.liste(), [])
        h._fail("/api/speicher", KeyError("x"))
        self.assertEqual([(x["wo"], x["art"]) for x in fehler.liste()], [("/api/speicher", "KeyError")])
        self.assertEqual(h._send.call_args[0][0], 500)

    def test_register_zaehlt_und_begrenzt(self):
        for _ in range(3):
            fehler.notiere("serebii", "www.beispiel.invalid", "HTTP 404", "www.beispiel.invalid/a   b\n" + "x" * 400)
        (e,) = fehler.liste()
        self.assertEqual((e["quelle"], e["wo"], e["art"], e["anzahl"]), ("serebii", "www.beispiel.invalid", "HTTP 404", 3))
        self.assertLessEqual(e["erst"], e["zuletzt"])
        self.assertEqual(len(e["text"]), fehler.TEXT)
        self.assertTrue(e["text"].startswith("www.beispiel.invalid/a b x"))        # Leerraum zusammengezogen
        # andere Art, andere Stelle: eigene Einträge; höchstens MAX, die am längsten nicht aufgetretenen fallen weg
        for i in range(fehler.MAX + 4):
            fehler.notiere("abfrage", f"stelle{i}", "ValueError")
        alle = fehler.liste()
        self.assertEqual(len(alle), fehler.MAX)
        self.assertEqual(alle[0]["wo"], f"stelle{fehler.MAX + 3}")
        self.assertNotIn("serebii", {x["quelle"] for x in alle})
        self.assertNotIn("stelle0", {x["wo"] for x in alle})
        # wer wieder auftritt, bleibt
        fehler.notiere("abfrage", "stelle10", "ValueError")
        for i in range(5):
            fehler.notiere("abfrage", f"neu{i}", "ValueError")
        self.assertEqual([x["anzahl"] for x in fehler.liste() if x["wo"] == "stelle10"], [2])
        self.assertEqual(fehler.leeren(), {"ok": True})
        self.assertEqual(fehler.liste(), [])

    def test_fehlende_tabelle_ist_kein_fehler(self):
        import sqlite3
        self.assertFalse(fehler.melden(sqlite3.OperationalError("no such table: forschung")))
        self.assertFalse(fehler.melden(sqlite3.OperationalError("no such column: dex")))
        # noch keine Datenbank: db.game() gibt None, die Abfrage scheitert an der fehlenden Verbindung
        try:
            db.game().execute("SELECT 1")
        except AttributeError as e:
            self.assertFalse(fehler.melden(e))
        self.assertEqual(fehler.liste(), [])
        # mit Datenbank ist derselbe Fehler einer, eine kaputte Datei auch
        open(db.pokeapi_path(), "w").close()
        try:
            None.execute("SELECT 1")
        except AttributeError as e:
            self.assertTrue(fehler.melden(e))
        self.assertTrue(fehler.melden(sqlite3.DatabaseError("database disk image is malformed")))
        self.assertTrue(fehler.melden(sqlite3.OperationalError("disk I/O error")))
        self.assertEqual(sorted((x["wo"], x["art"]) for x in fehler.liste()),
                         [("Fehler.test_fehlende_tabelle_ist_kein_fehler", "AttributeError"),
                          ("Fehler.test_fehlende_tabelle_ist_kein_fehler", "DatabaseError"),
                          ("Fehler.test_fehlende_tabelle_ist_kein_fehler", "OperationalError")])

    def test_register_uebersteht_neustart(self):
        fehler.notiere("pokewiki", "www.beispiel.invalid", "HTTP 500", "www.beispiel.invalid/api.php")
        fehler.notiere("pokewiki", "www.beispiel.invalid", "HTTP 500", "www.beispiel.invalid/api.php")
        fehler.sichern()
        self.assertTrue(os.path.isfile(os.path.join(self.dir, fehler.FILE)))
        fehler._reg.update(dir=None, liste={}, gedruckt=set())          # neuer Start
        (e,) = fehler.liste()
        self.assertEqual((e["quelle"], e["art"], e["anzahl"]), ("pokewiki", "HTTP 500", 2))
        fehler.notiere("pokewiki", "www.beispiel.invalid", "HTTP 500")
        self.assertEqual(fehler.liste()[0]["anzahl"], 3)
        # das Protokoll des Containers bekommt die Einzelheiten einmal je Fehler und Start
        import contextlib
        import io
        err = io.StringIO()
        fehler.STUMM = False
        try:
            with contextlib.redirect_stderr(err):
                for _ in range(3):
                    try:
                        raise KeyError("sterne")
                    except KeyError as e:
                        fehler.melden(e, "probe")
        finally:
            fehler.STUMM = True
        self.assertEqual(err.getvalue().count("Fehler (abfrage, probe): KeyError"), 1)
        self.assertEqual(err.getvalue().count("Traceback"), 1)

    def test_abfrage_meldet_statt_zu_schweigen(self):
        import sqlite3

        class Kaputt:
            def __init__(self, e):
                self.e = e

            def execute(self, *a):
                raise self.e
        open(db.pokeapi_path(), "w").close()
        # ältere Datenbank ohne die Tabelle: leer, kein Eintrag
        self.assertEqual(abfragen._blaubeer(Kaputt(sqlite3.OperationalError("no such table: blaubeer"))), [])
        self.assertEqual(fehler.liste(), [])
        # die Tabelle gibt es, sie lässt sich nicht lesen: weiter mit leerer Liste, aber gezählt
        fehler.beginne()
        self.assertEqual(abfragen._blaubeer(Kaputt(sqlite3.DatabaseError("database disk image is malformed"))), [])
        self.assertEqual(abfragen._missions(Kaputt(sqlite3.DatabaseError("database disk image is malformed"))), [])
        self.assertEqual(abfragen._blaubeer(Kaputt(sqlite3.DatabaseError("database disk image is malformed"))), [])
        got = fehler.ende()
        self.assertEqual([(g["quelle"], g["wo"], g["art"]) for g in got],
                         [("abfrage", "_blaubeer", "DatabaseError"), ("abfrage", "_missions", "DatabaseError"), ("abfrage", "_blaubeer", "DatabaseError")])
        self.assertEqual({(x["wo"], x["anzahl"]) for x in fehler.liste()}, {("_blaubeer", 2), ("_missions", 1)})
        self.assertEqual(fehler.ende(), [])                 # außerhalb einer Anfrage wird nichts gesammelt
        fehler.notiere("abfrage", "x", "y")
        self.assertEqual(fehler.ende(), [])

    def test_quelle_des_abgleichs(self):
        zeilen = []

        def fetch(url, **kw):
            raise sources.FetchError(url, 404 if url.endswith("/fehlt") else 429)
        with mock.patch.object(sources, "fetch", fetch), im_paket(abruf, "sleep", lambda s: None):
            src = abruf._Source("serebii", zeilen.append, pause=0)
            self.assertIsNone(src.get("https://www.beispiel.invalid/fehlt"))
            self.assertIsNone(src.get("https://www.beispiel.invalid/fehlt"))
            self.assertEqual(src.get("https://www.beispiel.invalid/fehlt", absent=(404,)), "")      # „gibt es nicht“ ist kein Fehler
            self.assertIsNone(src.get("https://www.beispiel.invalid/voll"))
        abruf._REST.clear()
        self.assertEqual(sorted((x["quelle"], x["wo"], x["art"], x["anzahl"], x["text"]) for x in fehler.liste()),
                         [("serebii", "www.beispiel.invalid", "HTTP 404", 2, "www.beispiel.invalid/fehlt"),
                          ("serebii", "www.beispiel.invalid", "gesperrt (HTTP 429)", 1, "www.beispiel.invalid/voll")])

    def test_keine_stillen_ersatzwerte(self):
        """Jedes „except Exception“ meldet an das Fehlerregister oder steht hier mit Grund; ebenso „.catch(() => …)“ in
        der Oberfläche. Eine neue stille Stelle lässt den Test scheitern."""
        erlaubt = {
            ("abruf/grundlage.py", "out[k] = e"): "der Aufrufer (_run) meldet",
            ("abruf/verbindungstest.py", 'lines[slot] = f"{head}, nicht auswertbar ({type(e).__name__}: {e})"'): "steht im Ergebnis des Verbindungstests",
            ("abruf/verbindungstest.py", 'lines[slot] = f"{name}: Fehler im Test ({type(e).__name__}: {e})"'): "steht im Ergebnis des Verbindungstests",
            ("abruf/verbindungstest.py", 'lines.append(f"{label}: nicht in der Datenbank ({e})")'): "steht im Ergebnis des Verbindungstests",
            ("server.py", "self._fail(path, e)"): "_fail meldet",
            ("sources.py", "if whole:"): "unvollständige Antwort (Zeit abgelaufen): der Anfang wird ausgepackt",
            ("sources.py", 'out["error"] = str(e)[:160]'): "der Fehler geht an den Aufrufer zurück",
        }
        still, benutzt = [], set()
        for name, text in app_quellen().items():                   # auch in Paketen (app/abfragen/)
            zeilen = text.split("\n")
            for i, z in enumerate(zeilen):
                if not re.match(r"\s*except Exception\b", z):
                    continue
                tief = len(z) - len(z.lstrip())
                block = []
                for w in zeilen[i + 1:]:
                    if w.strip() and len(w) - len(w.lstrip()) <= tief:
                        break
                    block.append(w.strip())
                if any(b.startswith(("fehler.melden(", "fehler.notiere(")) for b in block):
                    continue
                key = (name, next(b for b in block if b))
                benutzt.add(key)
                if key not in erlaubt:
                    still.append(f"{name}:{i + 1}: {key[1]}")
        self.assertEqual(still, [])
        self.assertEqual(set(erlaubt) - benutzt, set())            # die Liste der Ausnahmen bleibt aktuell
        js = oberflaeche_js()
        ok = ('r.json().catch(() => null)',                                 # api(): eine nicht lesbare Antwort wird zum Fehler
              'play().catch(() => { rb.textContent = "Ruf fehlt"; })',       # steht auf dem Knopf
              'api("/api/diag").catch(() => null)')                          # Verbindungstest fragt weiter nach
        rest = [z.strip()[:120] for z in js.split("\n") if ".catch(() =>" in z and not any(o in z for o in ok)]
        self.assertEqual(rest, [])
        self.assertNotIn("console.warn(\"", js)
        self.assertIn('id="hinweise"', open(os.path.join(server.STATIC, "index.html"), encoding="utf-8").read())


class Heimnetz(unittest.TestCase):
    """0.59.0: `sources.blocked_target` lässt nur das öffentliche Internet zu. Der Dienst steht im Heimnetz; kein Abruf, auch
    keine Weiterleitung einer Quelle, darf ein Gerät dort ansprechen. Adressen stehen hier in Teilen, damit der Test
    `Oeffentlich` (keine privaten Adressen im Repository) diese Datei nicht meldet."""
    IP = staticmethod(lambda *teile: ".".join(str(t) for t in teile))

    def privat(self):
        ip = self.IP
        return [ip(192, 168, 1, 1), ip(192, 168, 178, 20), ip(10, 0, 0, 5), ip(10, 255, 255, 254), ip(172, 16, 0, 1), ip(172, 31, 9, 9),
                ip(127, 0, 0, 1), ip(127, 9, 9, 9), ip(0, 0, 0, 0), ip(169, 254, 169, 254), ip(100, 64, 0, 1), ip(224, 0, 0, 1),
                ip(239, 255, 255, 250), ip(255, 255, 255, 255), ip(240, 0, 0, 1),
                "[::1]", "[::]", "[fe80::1]", "[fd00::1]", "[fc00::abcd]", "[ff02::1]", f"[::ffff:{ip(192, 168, 1, 1)}]",
                f"[::ffff:{ip(127, 0, 0, 1)}]", "[64:ff9b::c0a8:101]", "[64:ff9b::7f00:1]"]

    def test_adressen_im_heimnetz(self):
        for host in self.privat():
            for url in (f"http://{host}/", f"https://{host}:8443/pfad?x=1", f"http://{host}:8789/api/export"):
                self.assertEqual(sources.blocked_target(url), "Adresse nicht öffentlich", url)
        # andere Schreibweisen derselben Adressen, die der Resolver annimmt: dezimal, hexadezimal, verkürzt
        for host in ("2130706433", "0x7f000001", "127.1", "0177.0.0.1", "3232235777"):
            self.assertEqual(sources.blocked_target(f"http://{host}/"), "Adresse nicht öffentlich", host)

    def test_oeffentliche_adressen(self):
        """Öffentliche Adressen gehen durch, auch als IPv6 und in IPv6 verpackt. `public_ip` entscheidet ohne `is_global`
        für verpackte Adressen, damit das Ergebnis nicht von der Python-Version abhängt (CI und Image unterscheiden sich)."""
        import ipaddress
        oeffentlich = self.IP(93, 184, 215, 14)
        for host in (oeffentlich, "[2606:2800:21f:cb07:6820:80da:af6b:8b2c]", f"[::ffff:{oeffentlich}]", "[64:ff9b::5db8:d70e]"):
            self.assertEqual(sources.blocked_target(f"https://{host}/"), "", host)
        self.assertTrue(sources.public_ip(ipaddress.ip_address(oeffentlich)))
        for a in (self.IP(224, 0, 0, 251), "ff05::2", "64:ff9b::a00:1", f"::ffff:{self.IP(10, 0, 0, 1)}", self.IP(100, 64, 0, 1)):
            self.assertFalse(sources.public_ip(ipaddress.ip_address(a)), a)

    def test_nur_http_ohne_zugangsdaten(self):
        for url in ("file:///etc/passwd", "ftp://example.org/x", "gopher://example.org/", "javascript:alert(1)", "", None, "example.org/x"):
            self.assertEqual(sources.blocked_target(url), "nur http und https", url)
        with mock.patch.object(sources.socket, "getaddrinfo") as dns:
            self.assertEqual(sources.blocked_target("https://benutzer:geheim@example.org/"), "Adresse mit Zugangsdaten")
            self.assertEqual(sources.blocked_target("https://benutzer@example.org/"), "Adresse mit Zugangsdaten")
            dns.assert_not_called()

    def test_namen(self):
        """Namen zählen nach den Adressen, auf die sie zeigen: eine einzige nicht öffentliche genügt."""
        oeffentlich, privat = self.IP(93, 184, 215, 14), self.IP(192, 168, 1, 1)
        antwort = lambda *ips: [(2, 1, 6, "", (ip, 443)) if ":" not in ip else (10, 1, 6, "", (ip, 443, 0, 0)) for ip in ips]
        with mock.patch.object(sources.socket, "getaddrinfo", return_value=antwort(oeffentlich)) as dns:
            self.assertEqual(sources.blocked_target("https://quelle.example.org/daten.csv"), "")
            self.assertEqual(dns.call_args[0][:2], ("quelle.example.org", 443))
            self.assertEqual(sources.blocked_target("http://quelle.example.org:8080/"), "")
            self.assertEqual(dns.call_args[0][:2], ("quelle.example.org", 8080))
        for ips in ((privat,), (oeffentlich, privat), (oeffentlich, "fe80::1%eth0"), ("::1",), (self.IP(127, 0, 0, 1),)):
            with mock.patch.object(sources.socket, "getaddrinfo", return_value=antwort(*ips)):
                for name in ("router.example.org", "fritz.box", "nas", "localhost"):
                    self.assertEqual(sources.blocked_target(f"https://{name}/"), "Adresse nicht öffentlich", (name, ips))
        # lässt sich der Name nicht auflösen, gibt es kein Ziel: Der Abruf scheitert danach von selbst
        with mock.patch.object(sources.socket, "getaddrinfo", side_effect=OSError("kein DNS")):
            self.assertEqual(sources.blocked_target("https://gibt-es-nicht.example.org/"), "")

    def test_abruf_fragt_nicht_an(self):
        """`request` und `fetch` öffnen bei einem Ziel im Heimnetz keine Verbindung."""
        url = f"http://{self.IP(192, 168, 1, 1)}/geheim"
        with mock.patch.object(sources._opener, "open") as offen:
            r = sources.request(url)
            self.assertEqual((r["status"], r["error"], r["text"]), (0, "Adresse nicht öffentlich", ""))
            with self.assertRaises(sources.FetchError) as e:
                sources.fetch(url)
            self.assertEqual(e.exception.status, 0)
            self.assertEqual(sources.request("file:///etc/hostname")["error"], "nur http und https")
            offen.assert_not_called()

    def test_weiterleitung_ins_heimnetz(self):
        """Eine öffentliche Quelle, die ins Heimnetz weiterleitet, wird nicht verfolgt (echter Server auf 127.0.0.1 als Ziel)."""
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        gesehen = []

        class Ziel(BaseHTTPRequestHandler):
            def do_GET(self):
                gesehen.append(self.path)
                if self.path == "/weiter":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{self.server.server_address[1]}/intern")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.send_header("Content-Length", "6")
                    self.end_headers()
                    self.wfile.write(b"intern")

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Ziel)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/weiter"
            self.assertEqual(sources.request(url)["error"], "Adresse nicht öffentlich")       # schon der erste Schritt
            self.assertEqual(gesehen, [])
            # die erste Adresse gilt als öffentlich (als wäre sie eine Quelle im Internet): Die Weiterleitung wird trotzdem geprüft
            echt = sources.blocked_target
            with mock.patch.object(sources, "blocked_target", lambda u: "" if u == url else echt(u)):
                r = sources.request(url, timeout=5)
            self.assertIn("Weiterleitung abgelehnt: Adresse nicht öffentlich", r["error"])
            self.assertEqual((r["status"], r["text"], gesehen), (0, "", ["/weiter"]))
        finally:
            srv.shutdown()
            srv.server_close()


class Http(HttpTest):
    """0.58.0: der Server über HTTP auf einem freien Port, ohne Spieldaten und ohne Netz."""

    def test_stand_ist_schlank(self):
        code, h, body = self.get("/api/stand")
        self.assertEqual(code, 200)
        d = json.loads(body)
        self.assertEqual(sorted(d), ["abgleich", "has_data", "version"])
        self.assertEqual(d["version"], sources.VERSION)
        self.assertEqual(sorted(d["abgleich"]), ["built", "done", "finished", "ok", "running", "started", "step", "total", "unterbrochen"])
        self.assertLess(len(body), 400)
        self.assertEqual(h["Cache-Control"], "no-store")
        # der Stand folgt dem Lauf: läuft, dann zuverlässig zu Ende
        self.assertFalse(d["abgleich"]["running"])
        with abruf._running:
            abruf.STATE.update(started="2026-11-14T02:30:00+00:00", step="PokéAPI: types.csv", done=3, total=9)
            a = json.loads(self.get("/api/stand")[2])["abgleich"]
            self.assertEqual((a["running"], a["step"], a["done"], a["total"]), (True, "PokéAPI: types.csv", 3, 9))
        abruf.STATE.update(started="", step="", done=0, total=0)
        self.assertFalse(json.loads(self.get("/api/stand")[2])["abgleich"]["running"])

    def test_neuigkeiten_nur_auf_abruf(self):
        self.assertNotIn("neu", server.meta.__code__.co_names)
        code, h, body = self.get("/api/neuigkeiten")
        alle = json.loads(body)
        self.assertEqual((code, len(alle), alle[0][0]), (200, len(sources.NEUIGKEITEN), sources.VERSION))
        eine = json.loads(self.get("/api/neuigkeiten?version=" + sources.VERSION)[2])
        self.assertEqual((len(eine), eine[0][0]), (1, sources.VERSION))
        self.assertEqual(json.loads(self.get("/api/neuigkeiten?version=0.0.0")[2]), [])
        # unverändert: 304 ohne Inhalt
        code, h2, body = self.get("/api/neuigkeiten", **{"If-None-Match": h["ETag"]})
        self.assertEqual((code, body, h2["ETag"]), (304, b"", h["ETag"]))
        self.assertNotEqual(self.get("/api/neuigkeiten?version=" + sources.VERSION)[1]["ETag"], h["ETag"])

    def test_dateien_der_oberflaeche(self):
        code, h, page = self.get("/")
        self.assertEqual((code, h["Cache-Control"]), (200, "no-cache"))
        adressen = re.findall(r'<script src="(js/[a-z-]+\.js\?v=[^"]+)"></script>', page.decode("utf-8"))
        self.assertEqual([a.split("?")[0] for a in adressen], server.skripte())        # jedes Skript mit Kennung
        self.assertGreater(len(adressen), 1)
        for a in adressen:
            self.assertRegex(a.split("=")[1], r"^[0-9a-f]{12}$")                      # 0.99.95 ohne Version
        self.assertEqual(len({a.split("=")[1] for a in adressen}), len(adressen))      # Kennung je Inhalt
        self.assertRegex(page.decode("utf-8"), r'href="style\.css\?v=[0-9a-f]{12}"')
        with mock.patch.object(sources, "VERSION", "9.9.9"):                            # neue Version, gleicher Inhalt: gleiche Adressen
            self.assertEqual(self.get("/")[2], page)
        self.assertEqual(self.get("/", **{"If-None-Match": h["ETag"]})[0], 304)
        # mit der Kennung des Inhalts in der Adresse: unbegrenzt haltbar, gepackt, ETag
        import gzip as _gzip
        for a in adressen:
            code, h, body = self.get("/" + a, **{"Accept-Encoding": "gzip"})
            with open(os.path.join(server.STATIC, a.split("?")[0]), "rb") as f:
                roh = f.read()
            gepackt = len(roh) > server.PACKEN_AB                                                 # kleine Dateien ungepackt (_send)
            self.assertEqual((code, h["Cache-Control"], h.get("Content-Encoding")), (200, server.IMMUTABLE, "gzip" if gepackt else None), a)
            self.assertEqual(_gzip.decompress(body) if gepackt else body, roh)
            self.assertEqual(self.get("/" + a, **{"If-None-Match": h["ETag"]})[:1], (304,))
        erstes = server.skripte()[0]
        # ohne oder mit alter Kennung: der Browser fragt jedes Mal nach
        for path in ("/" + erstes, "/" + erstes + "?v=0.1.0-0000000000", "/style.css", "/icon.svg"):
            code, h, body = self.get(path)
            self.assertEqual((code, h["Cache-Control"], bool(h["ETag"])), (200, "no-cache", True), path)
        self.assertEqual(self.get("/" + erstes, **{"If-None-Match": '"anders"'})[0], 200)
        self.assertEqual(self.get("/js/app.js")[0], 404)                                # 0.61.0 aufgeteilt
        # einmal gelesen und gepackt, nicht bei jedem Abruf
        hit = server._STATIC[erstes]
        self.get("/" + erstes)
        self.assertIs(server._STATIC[erstes], hit)

    def test_skripte_der_oberflaeche(self):
        """0.61.0: Die Oberfläche besteht aus mehreren Skripten, die sich die globalen Namen teilen. index.html lädt jedes
        genau einmal, jedes beginnt mit "use strict", und gestartet (refreshMeta) wird nur im letzten. Dass beim Laden nichts
        aus einem späteren Teil fehlt, zeigt der Selbsttest im Browser (docs/oberflaeche.md)."""
        teile = server.skripte()
        auf_platte = sorted("js/" + n for n in os.listdir(os.path.join(server.STATIC, "js")) if n.endswith(".js"))
        self.assertEqual(sorted(teile), auf_platte)
        self.assertEqual(len(teile), len(set(teile)))
        self.assertEqual(teile[0], "js/basis.js")
        self.assertEqual(teile[-1], "js/start.js")
        for rel in teile:
            with open(os.path.join(server.STATIC, rel), encoding="utf-8") as f:
                text = f.read()
            self.assertIn('"use strict";', text.split("\n")[:6], rel)                   # gilt je Datei
            gestartet = [z for z in text.split("\n") if z.startswith("refreshMeta(")]
            self.assertEqual(bool(gestartet), rel == teile[-1], rel)

    def test_bilder_mit_etag(self):
        os.makedirs(os.path.join(self.dir, "sprites"))
        with open(os.path.join(self.dir, "sprites", "25.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"0" * 50)
        code, h, body = self.get("/sprites/25.png")
        self.assertEqual((code, len(body), h["Cache-Control"]), (200, 58, "max-age=604800"))
        code, h2, body = self.get("/sprites/25.png", **{"If-None-Match": h["ETag"]})
        self.assertEqual((code, body), (304, b""))
        with open(os.path.join(self.dir, "sprites", "25.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"1" * 70)
        self.assertEqual(self.get("/sprites/25.png", **{"If-None-Match": h["ETag"]})[0], 200)
        self.assertEqual(self.get("/sprites/26.png")[0], 404)

    def test_antwort_nennt_fehler(self):
        """0.58.1: Scheitert beim Rechnen einer Antwort ein Teil, kommt sie trotzdem, sagt es aber in der Kopfzeile."""
        fehler._reg.update(dir=None, liste={}, gedruckt=set())

        def halb():
            fehler.notiere("abfrage", "Fundorte für Größe", "DatabaseError", "kaputt")
            return {"version": sources.VERSION}
        with mock.patch.object(server, "stand", halb):
            code, h, body = self.get("/api/stand")
        self.assertEqual((code, json.loads(body)), (200, {"version": sources.VERSION}))
        self.assertEqual(json.loads(h[server.FEHLER_KOPF]), [["Fundorte für Größe", "DatabaseError"]])
        self.assertTrue(h[server.FEHLER_KOPF].isascii())
        self.assertEqual(h["Cache-Control"], "no-store")
        # die nächste Antwort ohne Fehler trägt die Kopfzeile nicht (auch auf derselben Verbindung)
        self.assertNotIn(server.FEHLER_KOPF, self.get("/api/stand")[1])
        # eine Antwort mit Fehlern bekommt keine Kennung, die der Browser später bestätigen ließe
        def neu(version=None):
            fehler.notiere("abfrage", "probe", "KeyError")
            return []
        with mock.patch.object(server, "neuigkeiten", neu):
            self.assertNotIn("ETag", self.get("/api/neuigkeiten")[1])
        self.assertIn("ETag", self.get("/api/neuigkeiten")[1])
        # ein Fehler, der die Anfrage abbricht: 500 mit Art, gezählt unter der Adresse ohne Nummern
        def kaputt(nr, q):
            raise KeyError("sterne")
        with im_paket(abfragen, "detail", kaputt):
            code, h, body = self.get("/api/pokemon/25")
            self.get("/api/pokemon/133")
        self.assertEqual(code, 500)
        # bricht eine fehlende Tabelle die ganze Anfrage ab (kein Ersatzwert), zählt auch sie
        def alt(q):
            import sqlite3
            raise sqlite3.OperationalError("no such table: attacke")
        with im_paket(abfragen, "move_list", alt):
            self.assertEqual(self.get("/api/attacken")[0], 500)
        self.assertIn("KeyError", json.loads(body)["error"])
        code, h, body = self.get("/api/fehler")
        d = json.loads(body)
        self.assertEqual((code, d["max"]), (200, fehler.MAX))
        self.assertEqual([(x["quelle"], x["wo"], x["art"], x["anzahl"]) for x in d["fehler"] if x["quelle"] == "server"],
                         [("server", "/api/attacken", "OperationalError", 1), ("server", "/api/pokemon/N", "KeyError", 2)])
        self.assertEqual(len(d["fehler"]), 4)
        fehler._reg.update(dir=None, liste={}, gedruckt=set())

    def test_karten_nach_bedarf(self):
        """0.58.1: Vorbereitet werden die Karten des Spiels, das zuletzt Karten geöffnet hat, nicht mehr fest ein Spiel."""
        server._NEED.clear()
        self.assertNotIn("WARM_GAMES", dir(server))
        rufe = []

        def karten(spiel):
            rufe.append(spiel)
            return {"spiel": spiel, "am": "2026-11-16", "karten": []} if spiel in ("emerald", "platinum") else None
        with im_paket(abruf, "mg_maps", karten), mock.patch.object(server, "_prewarm", lambda d: rufe.append(("bereit", d["spiel"]))):
            self.assertEqual(server._warm_once(), "")              # ohne Bedarf wird nichts vorbereitet
            self.assertEqual(rufe, [])
            def warte(n):                                          # der Server merkt den Bedarf nach dem Senden der Antwort
                for _ in range(200):
                    if len(rufe) >= n:
                        return
                    time.sleep(0.01)
            self.assertEqual(self.get("/api/mapgenie?spiel=emerald")[0], 200)
            warte(2)
            self.assertEqual(rufe, ["emerald", ("bereit", "emerald")])
            self.assertEqual(store.load_json(server.NEED_FILE, {}), {"karten": "emerald"})
            self.get("/api/mapgenie?spiel=gibt-es-nicht")          # ein Spiel ohne Karten ändert den Bedarf nicht
            warte(3)
            self.assertEqual(server.map_need(), "emerald")
            server._NEED.clear()                                   # Neustart: der Bedarf steht auf der Platte
            del rufe[:]
            self.assertEqual(server._warm_once(), "emerald")
            self.assertEqual(rufe, ["emerald", ("bereit", "emerald")])
            del rufe[:]
            self.get("/api/mapgenie?spiel=platinum")
            warte(2)
            self.assertEqual(server._warm_once(), "platinum")
        # eine Datei mit anderem Inhalt gilt als „kein Bedarf“
        store.save_json(server.NEED_FILE, {"karten": "../etc"})
        server._NEED.clear()
        self.assertEqual(server.map_need(), "")
        server._NEED.clear()

    def test_fremde_adresse(self):
        self.assertEqual(self.get("/api/stand", Host="pokedex.beispiel.invalid")[0], 421)

    def test_antwort_ohne_wartezeit(self):
        """0.59.0: Kopfzeilen und Inhalt einer Antwort sind zwei Pakete. Ohne TCP_NODELAY hält der Kern das zweite zurück, bis
        der Browser das erste bestätigt hat (rund 40 ms je Antwort, gemessen im Selbsttest)."""
        import socket
        gesehen = []
        echt = server.Handler.handle_one_request

        def schauen(h):
            gesehen.append(h.connection.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))
            return echt(h)
        with mock.patch.object(server.Handler, "handle_one_request", schauen):
            self.assertEqual(self.get("/api/stand")[0], 200)
        self.assertTrue(gesehen and all(gesehen))


@unittest.skipUnless(os.environ.get("POKEAPI_DB"), "POKEAPI_DB: Pfad zu einer gebauten pokeapi.db")
class MitDatenbank(TempData):
    """Gegen eine echte Datenbank (lokal, nicht in CI): POKEAPI_DB=/pfad/pokeapi.db python -m unittest tests.test_all"""

    def setUp(self):
        super().setUp()
        os.symlink(os.environ["POKEAPI_DB"], db.pokeapi_path())
        db.migrate()

    def test_livingdex_editionen_und_dlc(self):
        from app import abfragen
        d = abfragen.livingdex_katalog()
        e = {x["id"]: x for x in d["editionen"]}
        self.assertIn(906, e["scarlet"]["dex"])       # Felori im Paldea-Dex
        self.assertIn(891, e["sword"]["dlc"]["dex"])  # Dakuma auf der Rüstungsinsel
        self.assertNotIn(891, e["sword"]["dex"])
        self.assertEqual(e["sword"]["dex"], e["shield"]["dex"])
        self.assertEqual(e["scarlet"]["dlc"]["dex"], e["violet"]["dlc"]["dex"])
        self.assertTrue(set(e["scarlet"]["dlc"]["dex"]) - set(e["scarlet"]["dex"]))
        self.assertIn(906, {x["art"] for x in d["arten"]})
        self.assertIn(874, e["sword"]["fang"])            # Humanolith ist für Schwert belegt
        self.assertIn(875, e["shield"]["fang"])           # Kubuin ist für Schild belegt
        self.assertNotIn(874, e["shield"]["fang"])
        self.assertNotIn(875, e["sword"]["fang"])
        self.assertTrue(set(e["sword"]["dlc"]["fang"]) - set(e["sword"]["fang"]))

        def offiziell(edition, art):
            return next((b for b in e[edition]["belege"] if art in b["arten"]), None)

        for id in ("red", "blue"):
            schlurp = offiziell(id, 108)
            self.assertEqual(schlurp["von"], 80)  # Lahmus gegen Schlurp im Durchgangshaus.
            self.assertIn("Route 18", schlurp["weg"])
        self.assertNotIn(151, {art for b in e["yellow"]["belege"] if "Spielfigur" in b["weg"] for art in b["arten"]})
        self.assertEqual(offiziell("blue-japan", 94)["von"], 67)  # Maschock gegen ein sich entwickelndes Alpollo.
        self.assertEqual(offiziell("black-2", 526)["von"], 587)  # Emolga gegen Brockoloss.
        self.assertEqual(offiziell("white-2", 65)["braucht"], [530])
        self.assertEqual(offiziell("ultra-moon", 709)["von"], 708)
        self.assertEqual(offiziell("platinum", 93)["von"], 308)
        self.assertIsNone(offiziell("platinum", 94))
        self.assertEqual(offiziell("violet", 94)["von"], 871)
        self.assertIn("pokemon.com", offiziell("scarlet", 246)["url"])  # Larvitar
        self.assertIn("pokemon.com", offiziell("violet", 371)["url"])   # Kindwurm
        self.assertIsNone(offiziell("violet", 246))  # Ohne positiven Beleg bleibt Erhalt ungeklärt.
        self.assertEqual({art for b in e["scarlet"]["belege"] if b["weg"] == "Starterwahl" for art in b["arten"]}, {906, 909, 912})
        self.assertEqual({art for b in e["violet"]["belege"] if b["weg"] == "Starterwahl" for art in b["arten"]}, {906, 909, 912})
        self.assertIn({"art": 907, "von": 906, "level": 16}, e["scarlet"]["levelwege"])
        self.assertIn({"art": 908, "von": 907, "level": 36}, e["scarlet"]["levelwege"])
        self.assertIn(65, e["brilliant-diamond"]["dex"])
        self.assertFalse(any(w["art"] == 65 for w in e["brilliant-diamond"]["levelwege"]))  # Simsala braucht Tausch
        self.assertIn(848, e["sword"]["geschenke"])        # Toxel
        self.assertIn(891, e["sword"]["dlc"]["geschenke"]) # Dakuma erst im DLC
        self.assertNotIn(891, e["sword"]["geschenke"])
        self.assertIn("Hamanasu", offiziell("brilliant-diamond", 243)["umfang"])  # Raikou
        self.assertIn("Hamanasu", offiziell("shining-pearl", 144)["umfang"])      # Arktos

    def test_livingdex_eventarchiv_ohne_export_und_mit_altem_cache(self):
        for alt in ({}, {"hinweise": {"red": {"basis": {"Zeitgebundener Weg": [151]}}}}):
            store.save_json(livingformdex.DATEI, alt)
            d = abfragen.livingdex_katalog()
            self.assertIn("mitgelieferter Stand", d["eventarchiv"]["quelle"])
            e = {x["id"]: x for x in d["editionen"]}
            for edition in ("red", "blue", "yellow", "red-japan", "green-japan", "blue-japan"):
                self.assertIn(151, e[edition]["hinweise"]["basis"][livingformdex.EVENTBELEG])
            self.assertNotIn(livingformdex.EVENTBELEG, e["scarlet"]["hinweise"].get("basis", {}))
            self.assertIn(494, e["black"]["hinweise"]["basis"][livingformdex.EVENTBELEG])
        store.save_json(livingformdex.DATEI, {"eventarchiv": True, "stand": "2026-12-04T20:00:00+00:00",
            "hinweise": {"black": {"basis": {livingformdex.EVENTBELEG: [494]}}}})
        d = abfragen.livingdex_katalog()
        self.assertIn("Abgleich", d["eventarchiv"]["quelle"])
        self.assertEqual(next(e for e in d["editionen"] if e["id"] == "black")["hinweise"]["basis"][livingformdex.EVENTBELEG], [494])

    def test_livingdex_geschichte_und_dlc_belege(self):
        katalog = abfragen.livingdex_katalog()
        editionen = {e["id"]: e for e in katalog["editionen"]}
        def arten(edition, dlc=False):
            teil = editionen[edition]["dlc"] if dlc else editionen[edition]
            return {art for weg in teil["belege"] for art in weg["arten"]}
        self.assertIn(888, arten("sword"))
        self.assertNotIn(888, arten("shield"))
        self.assertIn(889, arten("shield"))
        self.assertFalse({649, 808, 809} & arten("legends-za"))
        self.assertTrue({649, 808, 809} <= arten("legends-za", True))
        self.assertIn(490, arten("legends-arceus"))
        self.assertNotIn(491, arten("legends-arceus"))

    def test_livingdex_monetigo_bleibt_an_vorstufe_gebunden(self):
        katalog = abfragen.livingdex_katalog()
        entwicklungen = {e["id"]: b for e in katalog["editionen"] for b in e["belege"] if b.get("von") == 999}
        self.assertEqual(set(entwicklungen), {"scarlet", "violet"})
        for e in katalog["editionen"]:
            if e["id"] in entwicklungen:
                self.assertIn("999 Gierspenst-Münzen", entwicklungen[e["id"]]["weg"])
                self.assertEqual(entwicklungen[e["id"]]["arten"], [1000])
                self.assertTrue(any(999 in b["arten"] and b["weg"] == "Fang der Truhenform" for b in e["belege"]))

    def test_livingdex_review_2026_12_07(self):
        """0.85.2: Gallopa und Igelavar über Level, Solgaleo nur in Sonne, Veränderungshöhle nur Gebiet a."""
        e = {x["id"]: x for x in abfragen.livingdex_katalog()["editionen"]}
        self.assertIn({"von": 77, "art": 78, "level": 40}, e["red"]["levelwege"])
        self.assertIn({"von": 155, "art": 156, "level": 14}, e["gold"]["levelwege"])
        self.assertEqual({w["art"] for w in e["sun"]["levelwege"]} & {791, 792}, {791})
        self.assertEqual({w["art"] for w in e["moon"]["levelwege"]} & {791, 792}, {792})
        self.assertNotIn(179, e["firered"]["fang"])  # Voltilamm nur nach Mystery Gift
        self.assertIn(41, e["firered"]["fang"])

    def test_livingdex_alte_editionen_aus_living_form_dex(self):
        """0.86.0: Mit dem Export zählen feste Begegnungen, Geschenke und Entwicklungen auch vor Paldea."""
        pfad = os.environ.get("LIVINGFORMDEX_GZ")
        if not pfad:
            self.skipTest("LIVINGFORMDEX_GZ: Pfad zu dex.json.gz von Living Form Dex")
        with open(pfad, "rb") as f:
            wege, hinweise, varianten = livingformdex.auswerten(f.read())
        store.save_json(livingformdex.DATEI, {"stand": "2026-12-07T00:00:00+00:00", "hash": "test", "wege": wege,
                                              "hinweise": hinweise, "varianten": varianten, "eventarchiv": True})
        e = {x["id"]: x for x in abfragen.livingdex_katalog()["editionen"]}
        def direkt(edition):
            return {art for b in e[edition]["belege"] if b.get("von") is None for art in b["arten"]}
        def entwickelt(edition):
            return {art: b["von"] for b in e[edition]["belege"] if b.get("von") is not None for art in b["arten"]}
        self.assertTrue({131, 133, 143, 144, 145, 146} <= direkt("red"))   # Lapras, Evoli, Relaxo, Vögel
        self.assertEqual(entwickelt("red").get(59), 58)                     # Arkani aus Fukano
        self.assertNotIn(65, entwickelt("red"))                             # Simsala nur per Tausch
        self.assertNotIn(145, direkt("sword"))                              # Galar-Zapdos erst mit DLC
        self.assertIn(133, direkt("diamond"))                               # Evoli von Bebe
        self.assertNotIn(37, direkt("diamond"))                             # Vulpix nur mit Feuerrot im Schacht
        # 0.87.0: Tauschentwicklungen mit Item kommen als Eigentauschweg der Edition, die gepflegten Wege bleiben vorn.
        k = abfragen.livingdex_katalog()["regeln"]["eigentausch"]
        self.assertIn({"von": 95, "art": 208, "edition": "gold"}, k["wege"])   # Stahlos aus Onix mit Metallmantel
        self.assertEqual([w for w in k["wege"] if w["art"] == 589], [{"von": 588, "art": 589, "partner": 616}])
        self.assertIn(["diamond", "pearl", "platinum", "heartgold", "soulsilver"], k["tauschgruppen"])

    def test_livingdex_sondereditionen_und_raidbedingungen(self):
        e = {x["id"]: x for x in abfragen.livingdex_katalog()["editionen"]}
        def arten(edition, weg):
            return {art for b in e[edition]["belege"] if b["weg"] == weg for art in b["arten"]}
        for edition in ("red-japan", "green-japan", "blue-japan"):
            self.assertIn({"von": 1, "art": 2, "level": 16}, e[edition]["levelwege"])
        self.assertIn(108, arten("blue-japan", "Wildfang"))    # Schlurp in der Safari-Zone
        self.assertNotIn(37, arten("blue-japan", "Wildfang"))
        self.assertIn(148, arten("blue-japan", "Spielhallenpreis"))
        self.assertNotIn(148, arten("green-japan", "Spielhallenpreis"))
        self.assertIn(249, arten("xd", "Crypto-Pokémon"))      # Lugia, nicht die laufende Crypto-Nummer
        self.assertFalse({175, 179, 212} & (set(e["colosseum"]["fang"]) | arten("colosseum", "Crypto-Pokémon")))
        self.assertIn(874, e["sword"]["nester"])
        self.assertNotIn(874, e["shield"]["nester"])
        self.assertNotIn(486, e["sword"]["dlc"]["nester"])    # erfordert beide Wahl-Regis
        self.assertFalse(any(w["art"] == 195 for w in e["scarlet"]["levelwege"]))  # Felinos Form fehlt im Artbeleg

    def test_livingdex_galar_nester_vollstaendig(self):
        """0.99.24: Abgleich 08.12.2026 mit dem PKHeX Raid Plugin (RaidTables.cs): 346 Arten in den Nestern der Naturzone
        je Edition. Rotomurf, Stalobor, Frubberl und Knapfel stehen auch in DLC-Nestern, zählen aber schon im Grundspiel."""
        e = {x["id"]: x for x in abfragen.livingdex_katalog()["editionen"]}
        for edition in ("sword", "shield"):
            grund, dlc = set(e[edition]["nester"]), set(e[edition]["dlc"]["nester"])
            self.assertEqual(len(grund), 346, edition)
            self.assertLessEqual({529, 530, 761, 843}, grund)
            self.assertGreaterEqual(len(grund | dlc), 490, edition)

    def test_gebiete_je_spiel(self):
        """0.58.0: Die Gebiete zweier Spiele bleiben nebeneinander bereit (vorher verdrängte jedes Spiel das vorige)."""
        from app import abfragen
        abfragen._AREAS.clear()
        a = abfragen.areas({"spiel": "emerald"})
        b = abfragen.areas({"spiel": "platinum"})
        self.assertTrue(a["gebiete"] and b["gebiete"])
        self.assertIs(abfragen.areas({"spiel": "emerald"}), a)
        self.assertIs(abfragen.areas({"spiel": "platinum"}), b)
        self.assertEqual(len(abfragen._AREAS), 2)
        for g in ("ruby-sapphire", "firered-leafgreen", "diamond-pearl", "heartgold-soulsilver", "black-white", "x-y"):
            abfragen.areas({"spiel": g})
        self.assertEqual(len(abfragen._AREAS), abfragen.AREAS_MAX)
        abfragen._AREAS.clear()

    def test_eikette_ueber_mehrere_schritte(self):
        """0.72.0: bekannte Ketten aus HeartGold/SoulSilver: Garados (Drache) gibt Glurak Drachentanz; Glumanda bekommt
        Prügler über Rettan (Feld und Drache) von Hunduster; Volttackle-Pichu ist ein besonderes Ei."""
        from app import abfragen
        D, con = abfragen.data(), db.game()
        mv = lambda n: con.execute("SELECT id FROM attacke WHERE name = ?", (n,)).fetchone()[0]
        form = lambda n: next(i for i, f in D.forms.items() if f["name"] == n)
        try:
            d = abfragen.eikette({"spiel": "heartgold-soulsilver", "id": form("Glurak"), "attacke": mv("Drachentanz")})
            self.assertEqual((d["art"], d["kette"][-1]["gruppe"]), ("kette", "Drache"))
            self.assertEqual(len(d["kette"]), 2)
            d = abfragen.eikette({"spiel": "heartgold-soulsilver", "id": form("Glumanda"), "attacke": mv("Prügler")})
            self.assertEqual([x["name"] for x in d["kette"]], ["Hunduster", "Rettan", "Glumanda"])
            self.assertEqual([x["gruppe"] for x in d["kette"][1:]], ["Feld", "Drache"])
            self.assertEqual(abfragen.eikette({"spiel": "platinum", "id": form("Pichu"), "attacke": mv("Volttackle")})["art"], "besonders")
        finally:
            con.close()

    def test_showdown_import_export(self):
        from app import abfragen
        r = abfragen.paste_import({"text": "Rotom-Wash @ Sitrus Berry\nAbility: Levitate\nModest Nature\n- Hydro Pump\n\n"
                                           "Knakrack\n- Erdbeben\n\nGiratina-Origin\n\nGibtsnicht\n"})
        self.assertEqual(len(r["ids"]), 3)
        self.assertEqual(r["hinweise"], ["„Gibtsnicht“ nicht gefunden"])
        text = abfragen.paste_export({"ids": r["ids"], "details": r["details"]})["text"]
        self.assertIn("Rotom-Wash @ Sitrus Berry", text)
        self.assertIn("Modest Nature", text)
        self.assertIn("Garchomp", text)
        self.assertIn("- Earthquake", text)
        self.assertIn("Giratina-Origin", text)

    def test_hisui(self):
        from app import abfragen
        r = abfragen.search({"spiel": "legends-arceus", "limit": 3})
        self.assertGreaterEqual(r["n"], 240)
        z = abfragen.search({"spiel": "legends-arceus", "q": "Zoroark"})["rows"][0]
        self.assertEqual(z["name"], "Hisui Zoroark")
        d = abfragen.detail(z["id"], {"spiel": "legends-arceus"})
        self.assertEqual(d["faehigkeiten"], [])
        self.assertEqual(d["entwicklung"][0]["name"], "Hisui Zorua")
        self.assertEqual(len(d["attacken"]["moveset"]), 4)
        best = abfragen.team_optimize({"spiel": "legends-arceus", "filter": {"ohne_leg": 1, "endstufe": 1}})
        self.assertEqual(len(best["teams"][0]["ids"]), 6)
        both = abfragen.search({"spiel": "legends-arceus", "typen": "10,8", "modus": "und"})["rows"]
        self.assertTrue(all({10, 8} <= set(r["typen"]) for r in both))
        either = abfragen.search({"spiel": "legends-arceus", "typen": "10,8", "modus": "oder", "ohne": "3"})["rows"]
        self.assertTrue(all((10 in r["typen"] or 8 in r["typen"]) and 3 not in r["typen"] for r in either))
        moves = abfragen.move_list({"spiel": "legends-arceus"})["rows"]
        self.assertTrue(any(m["klasse"] == 1 for m in moves))
        self.assertLess(next(m for m in moves if m["name"] == "Finale")["wertung"], 100)
        mv = abfragen.moves_of(z["id"], {"spiel": "legends-arceus", "level": 30})
        ev = abfragen.team_view({"spiel": "legends-arceus", "ids": [z["id"]], "details": {str(z["id"]): {"level": 30, "attacken": [mv["moveset"][0]["id"]]}}})
        self.assertEqual(ev["verbesserungen"][0]["id"], z["id"])
        self.assertIn(str(mv["moveset"][0]["id"]), ev["attacken"])
        mu = abfragen.team_matchup({"spiel": "legends-arceus", "ids": [z["id"]], "gegner": [z["id"], 6]})
        self.assertEqual(len(mu["einzeln"]), 2)

    def test_0_3_0(self):
        from app import abfragen
        bauz = abfragen.search({"spiel": "legends-arceus", "q": "Bauz"})["rows"][0]
        self.assertEqual(bauz["nr"], 1)
        # Standard-Attacken wie im Spiel: höchstens vier, ohne Level die ersten, mit Level die letzten bis dahin
        first = abfragen.moves_of(bauz["id"], {"spiel": "legends-arceus"})["standard"]
        late = abfragen.moves_of(bauz["id"], {"spiel": "legends-arceus", "level": 50})["standard"]
        self.assertEqual(len(first), 4)
        self.assertNotEqual(first, late)
        # stark gegen Feuer: kein Feuer-schwaches Pokémon dabei
        rows = abfragen.search({"spiel": "legends-arceus", "gegen": "10", "limit": 500})["rows"]
        self.assertTrue(rows)
        D = abfragen.data()
        ch = D.chart(8)
        self.assertTrue(all(abfragen.strong_against(r["typen"], 10, ch) for r in rows))
        # dasselbe Pokémon zweimal, Level je Platz; Hinweis, wenn ein Mitglied nicht im Spiel ist
        ev = abfragen.team_view({"spiel": "legends-arceus", "ids": [bauz["id"], bauz["id"], 1],
                                 "details": [{"level": 5, "attacken": first}, {"level": 50, "attacken": late}, {}]})
        self.assertEqual([v["slot"] for v in ev["verbesserungen"]], [0, 1, 2])
        self.assertEqual(ev["nicht_im_spiel"], [2])
        sg = abfragen.team_suggest({"spiel": "legends-arceus", "ids": [bauz["id"]], "filter": {"q": "Bauz"}})
        self.assertGreaterEqual(sg["schon_im_team"], 1)

    def test_0_4_0(self):
        from app import abfragen
        db.migrate()
        alle = abfragen.search({"spiel": "legends-arceus", "gen": 4})["n"]
        nur = abfragen.search({"spiel": "legends-arceus", "gen": 4, "genmodus": "nur", "limit": 500})
        self.assertLess(nur["n"], alle)
        self.assertTrue(all(r["gen"] == 4 for r in nur["rows"]))
        klar = abfragen.search({"spiel": "legends-arceus", "gegen": "10", "klar": 1})["n"]
        self.assertLessEqual(klar, abfragen.search({"spiel": "legends-arceus", "gegen": "10"})["n"])
        # Gefangene: Filter und Empfehlungen (Staralili entwickelt sich zu Staraptor)
        star = abfragen.search({"spiel": "legends-arceus", "q": "Staralili"})["rows"][0]["id"]
        karp = abfragen.search({"spiel": "legends-arceus", "q": "Karpador"})["rows"][0]["id"]
        server.set_mark("gefangen", {"spiel": "legends-arceus", "id": [star]})
        self.assertEqual(abfragen.search({"spiel": "legends-arceus", "nur": "gef"})["n"], 1)
        r = abfragen.team_caught({"spiel": "legends-arceus", "ids": [karp, karp]})
        self.assertEqual(r["gefangen"], 1)
        self.assertTrue(r["alternativen"] or r["potential"])
        # Steht Staravia schon im Team, bringt das gefangene Staralili kein eigenes Potential mehr
        via = abfragen.search({"spiel": "legends-arceus", "q": "Staravia"})["rows"][0]["id"]
        r = abfragen.team_caught({"spiel": "legends-arceus", "ids": [karp, via]})
        self.assertFalse([x for x in r["potential"] if x["id"] == star])

    def test_0_22_0(self):
        from app import abfragen
        kn = abfragen.search({"spiel": "scarlet-violet", "q": "Knakrack"})["rows"][0]["id"]
        ga = abfragen.search({"spiel": "scarlet-violet", "q": "Garados"})["rows"][0]["id"]
        ev = abfragen.team_view({"spiel": "scarlet-violet", "ids": [kn, ga], "details": [{"tera": WASSER}, {}]})
        self.assertEqual([t["slot"] for t in ev["tera"]], [0])
        self.assertIn(EIS, ev["tera"][0]["weg"])          # Tera Wasser nimmt die 4-fache Eis-Schwäche
        self.assertIn(ELEKTRO, ev["tera"][0]["neu"])
        self.assertEqual(abfragen.team_view({"spiel": "legends-arceus", "ids": [kn], "details": [{"tera": WASSER}]})["tera"], [])
        erd = next(m["id"] for m in abfragen.move_list({"q": "Erdbeben"})["rows"] if m["name"] == "Erdbeben")
        r = abfragen.damage_view({"spiel": "champions", "ids": [kn], "details": [{"attacken": [erd]}], "slot": 0, "attacke": erd,
                                  "verteidiger": [kn, ga]})
        self.assertTrue(r["flaeche"])
        self.assertEqual(r["level"], 50)
        self.assertEqual(r["rows"][1]["max"], 0)          # Garados fliegt
        self.assertGreater(r["rows"][0]["max"], r["rows"][0]["min"])
        self.assertEqual(abfragen.damage_view({"spiel": "champions", "ids": [kn], "slot": 3, "attacke": erd})["rows"], [])
        # 0.30.0: Item des Platzes und Wetter zählen; Generation 1 rechnet mit eigener Formel
        lo = abfragen._calc_names(abfragen.data())["items"]
        orb = next(i for i, (k, _) in lo.items() if k == "life-orb")
        r2 = abfragen.damage_view({"spiel": "champions", "ids": [kn], "details": [{"attacken": [erd], "item": orb}], "slot": 0,
                                   "attacke": erd, "verteidiger": [kn]})
        self.assertGreater(r2["rows"][0]["max"], r["rows"][0]["max"])
        self.assertTrue(any("1,3" in x for x in r2["eingerechnet"]))
        bi = abfragen.search({"spiel": "red-blue", "q": "Bisaflor"})["rows"][0]["id"]
        rb = abfragen.damage_view({"spiel": "red-blue", "ids": [kn], "details": [{"attacken": [erd]}], "slot": 0, "attacke": erd,
                                   "verteidiger": [bi]})
        self.assertEqual((rb["gen"], len(rb["rows"])), (1, 1))
        self.assertGreater(rb["rows"][0]["max"], 0)
        # Items der Verteidiger (Gegner „mein Team“): Offensivweste, Fokusgurt
        weste = next(i for i, (k, _) in lo.items() if k == "assault-vest")
        sash = next(i for i, (k, _) in lo.items() if k == "focus-sash")
        rw = abfragen.damage_view({"spiel": "scarlet-violet", "ids": [kn], "details": [{"attacken": [erd]}], "slot": 0, "attacke": erd,
                                   "verteidiger": [kn], "verteidiger_details": [{"item": weste}]})
        self.assertNotIn("item_vert", rw["rows"][0])                            # Offensivweste hilft nicht gegen physische Attacken
        r3 = abfragen.damage_view({"spiel": "scarlet-violet", "ids": [kn], "details": [{"attacken": [erd]}], "slot": 0, "attacke": erd,
                                   "verteidiger": [kn, kn], "verteidiger_details": [{}, {"item": sash}], "level": 100, "level_vert": 5})
        self.assertEqual((r3["rows"][0]["sicher"], r3["rows"][1]["sicher"]), (1, 2))
        self.assertIn("Fokusgurt", r3["rows"][1]["item_vert"])
        # Legenden: Arceus rechnet mit Effort Levels, Let's Go mit AVs
        la = abfragen.damage_view({"spiel": "legends-arceus", "ids": [kn], "details": [{"attacken": [erd], "el": [0, 10, 0, 0, 0, 0]}], "slot": 0,
                                   "attacke": erd, "verteidiger": [kn]})
        la0 = abfragen.damage_view({"spiel": "legends-arceus", "ids": [kn], "details": [{"attacken": [erd]}], "slot": 0, "attacke": erd, "verteidiger": [kn]})
        self.assertEqual((la["art"], la["el"]), ("la", 10))
        self.assertGreater(la["rows"][0]["angriff"], la0["rows"][0]["angriff"])
        lg = abfragen.stats_view({"spiel": "lets-go-pikachu-lets-go-eevee", "id": bi, "level": 50, "evs": [200, 0, 0, 0, 0, 0]})
        self.assertEqual((lg["art"], lg["rows"][0]["ev"]), ("lgpe", 200))
        sv = abfragen.stats_view({"spiel": "scarlet-violet", "id": kn, "level": 100, "evs": [0, 252, 0, 0, 4, 252]})
        self.assertEqual((len(sv["rows"]), sv["gen"], sv["minzen"]), (6, 9, True))
        self.assertEqual(sv["rows"][1]["wert"], 359)                            # Knakrack, Angriff 130, 252 EVs, Level 100
        self.assertEqual(abfragen.stats_view({"spiel": "legends-arceus", "id": kn})["rows"], [])

    def test_0_33_0(self):
        from app import abfragen
        kn = abfragen.search({"spiel": "scarlet-violet", "q": "Knakrack"})["rows"][0]["id"]
        erd = next(m["id"] for m in abfragen.move_list({"q": "Erdbeben"})["rows"] if m["name"] == "Erdbeben")
        r = abfragen.damage_view({"spiel": "scarlet-violet", "ids": [kn], "details": [{"attacken": [erd]}], "slot": 0, "attacke": erd,
                                  "verteidiger": [kn]})
        x = r["rows"][0]
        self.assertEqual((x["staerke"], x["grund"]), (100, (22 * 100 * x["angriff"] // x["verteidigung"]) // 50 + 2))
        self.assertIn("Zufall", [f[0] for f in x["faktoren"]])
        self.assertIn("Basis 130", x["a_info"])
        # getragene Items aus der PokéAPI: Chaneira trägt in Feuerrot und Blattgrün zu 5 % ein Glücks-Ei
        ch = abfragen.search({"spiel": "firered-leafgreen", "q": "Chaneira"})["rows"][0]["id"]
        held = abfragen.detail(ch, {"spiel": "firered-leafgreen"})["getragen"]
        ei = next(h for h in held if h["item"] == "Glücks-Ei")
        self.assertEqual((ei["prozent"], ei["quelle"]), ("5 %", "PokéAPI"))

    def test_0_54_was_fehlt(self):
        """Was fehlt mir noch: Gold/Silber mit gefangenem Taubsi; Tauboga geht jetzt (entwickeln), Pichu per Ei,
        Ledyba gibt es wild nur in Silber."""
        from app import abfragen, server
        D = abfragen.data()
        taubsi = next(f["id"] for f in D.forms.values() if f["art"] == 16 and f["standard"])
        server.set_mark("gefangen", {"spiel": "gold-silver", "id": taubsi, "an": True})
        d = abfragen.missing({"spiel": "gold-silver", "edition": "Gold"})
        self.assertEqual((d["arten"], d["gefangen"], len(d["fehlt"])), (251, 1, 250))
        by = {x["art"]: x for x in d["fehlt"]}
        self.assertNotIn(16, by)
        self.assertEqual(by[17]["weg"], "jetzt")
        self.assertEqual(by[18]["weg"], "jetzt")                    # Tauboss: Taubsi zählt als Vorstufe der Vorstufe
        self.assertEqual(by[18]["wege"][0]["hast_name"], "Taubsi")
        self.assertEqual((len(by[17]["werte"]), by[17]["summe"]), (6, sum(by[17]["werte"])))   # 0.56.2: für die Standard-Karte
        self.assertIn("zucht", [w["art"] for w in by[172]["wege"]])   # Pichu: Ei von Pikachu, obwohl Pichu selbst nie Eier legt
        self.assertIn("edition", [w["art"] for w in by[165]["wege"]])  # Ledyba: nur Silber
        self.assertEqual(by[152]["weg"], "fest")                     # Endivie: Geschenk in Neuborkia
        la = abfragen.missing({"spiel": "legends-arceus"})
        self.assertNotIn("zucht", {w["art"] for x in la["fehlt"] for w in x["wege"]})   # keine Zucht in Legenden: Arceus



class Rechnen(unittest.TestCase):
    """0.57.0: Schadensformeln je Generation gegen Vergleichswerte (tests/schaden_referenz.json aus @smogon/calc, erzeugt
    mit tools/schaden_referenz.js) und Legenden: Arceus gegen die im Spiel gemessenen Werte. Quellen: docs/formeln.md."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(os.path.dirname(__file__), "schaden_referenz.json"), encoding="utf-8") as f:
            cls.ref = json.load(f)
        cls.key = {v: k.lower() for k, v in cls.ref["typen"].items()}
        cls.charts = {int(g): typen.Chart({int(a): {int(d): f for d, f in row.items()} for a, row in t.items()})
                      for g, t in cls.ref["tabellen"].items()}

    def rechne(self, c):
        """Ein Fall der Vergleichsdatei, so zusammengesetzt wie in abfragen.damage_view."""
        from app import schaden
        g, ch, tkey = c["gen"], self.charts[c["gen"]], self.key[c["typ"]]
        if g <= 2:
            m = schaden.modifiers(c["klasse"], c["staerke"], tkey, 1.0, None,
                                  c["item"] if g == 2 and c["item"] in schaden.TYPE_ITEMS_GEN2 else None, c["wetter"], g)
            return schaden.calc_old(g, c["level"], c["staerke"], c["klasse"], c["typ"], c["a_basis"], c["a_typen"], c["d_basis"],
                                    c["d_typen"], ch, crit=c["krit"], d_inv=(c["d_ev"][0] > 0, c["d_ev"][1] > 0),
                                    d_level=c["level_vert"], item=m["staerke"], weather=m["wetter"])
        eff = schaden.effect(ch, c["typ"], [c["tera_vert"]] if c["tera_vert"] else c["d_typen"])
        m = schaden.modifiers(c["klasse"], c["staerke"], tkey, eff, c["faehigkeit"], c["item"], c["wetter"], g)
        dm = typen.ABILITY_DEFENSE.get(c["faehigkeit_vert"], {}).get(c["typ"], 1.0)
        return schaden.calc(c["level"], c["staerke"], c["klasse"], c["typ"], c["a_basis"], c["a_typen"], c["d_basis"], c["d_typen"], ch,
                            a_tera=c["tera"], d_tera=c["tera_vert"], a_ev=c["a_ev"], a_nat=c["wesen"], d_ev=tuple(c["d_ev"]),
                            spread=c["flaeche"], crit=c["krit"], crit_mult=2.0 if g <= 5 else 1.5, d_level=c["level_vert"], mods=m,
                            d_mod=dm, gen=g, d_ability=c["faehigkeit_vert"])

    def test_vergleichswerte_je_generation(self):
        """Alle 16 (bis Generation 2: 39) Schadenswerte und die KP je Fall müssen stimmen, in jeder Generation."""
        count = {}
        for i, c in enumerate(self.ref["faelle"]):
            r = self.rechne(c)
            self.assertEqual((r["werte"], r["kp"]), (c["werte"], c["kp"]), f"Fall {i}: {c}")
            self.assertEqual((r["min"], r["max"]), (c["werte"][0], c["werte"][-1]))
            count[c["gen"]] = count.get(c["gen"], 0) + 1
        for g in (2, 3, 4):
            self.assertGreaterEqual(count[g], 20, f"Generation {g}: mindestens 20 Vergleichswerte")
        self.assertEqual(sorted(count), list(range(1, 10)))

    def rechne_mit_faehigkeit(self, c, ab, vert):
        """Ein Fall des Blocks „faehigkeiten“, zusammengesetzt wie in abfragen.damage_view."""
        from app import schaden
        g, typ, key = c["gen"], c["typ"], self.key[c["typ"]]
        haut = schaden.haut_typ(ab, c["attacke"], key, g)
        if haut:
            typ, key = self.ref["typen"][haut.capitalize()], haut
        ch = typen.fuer_attacke(self.charts[g], c["attacke"], typ)
        eff = schaden.effect(ch, typ, c["d_typen"])
        m = schaden.modifiers(c["klasse"], c["staerke"], key, eff, ab, c["item"], c["wetter"], g, haut=bool(haut), merkmale=c["merkmale"])
        ev = schaden.sp_ev if c["champions"] else int
        return schaden.calc(c["level"], c["staerke"], c["klasse"], typ, c["a_basis"], c["a_typen"], c["d_basis"], c["d_typen"], ch,
                            a_ev=ev(c["a_ev"]), a_nat=c["wesen"], d_ev=tuple(ev(x) for x in c["d_ev"]), crit=c["krit"], mods=m,
                            d_mod=schaden.vert_faktor(vert, typ, eff, g, "contact" in c["merkmale"]), gen=g, d_ability=vert)

    def test_vergleichswerte_faehigkeiten(self):
        """0.99.106: Fähigkeiten, die Typ, Stärke, Angriffswert oder Schaden ändern, dazu Gefriertrockner und Champions."""
        wirkt = set()
        for i, c in enumerate(self.ref["faehigkeiten"]):
            r = self.rechne_mit_faehigkeit(c, c["faehigkeit"], c["faehigkeit_vert"])
            self.assertEqual((r["werte"], r["kp"]), (c["werte"], c["kp"]), f"Fall {i}: {c}")
            wirkt |= {ab for ab, r2 in ((c["faehigkeit"], self.rechne_mit_faehigkeit(c, "", c["faehigkeit_vert"])),
                                        (c["faehigkeit_vert"], self.rechne_mit_faehigkeit(c, c["faehigkeit"], ""))) if r2["werte"] != r["werte"]}
        self.assertEqual({"pixilate", "aerilate", "refrigerate", "galvanize", "dragonize", "fire-mane", "mega-sol", "tough-claws", "iron-fist", "sharpness",
                          "aura-guard", "fluffy", "filter", "solid-rock", "transistor", "dragons-maw"} - wirkt, set())
        self.assertTrue(any(c["champions"] and c["attacke"] == "freeze-dry" and WASSER in c["d_typen"] for c in self.ref["faehigkeiten"]))

    def test_vergleichswerte_sets(self):
        """0.99.107: Champions mit ganzer Punkteverteilung und Wesen auf beiden Seiten, wie die Rechnung gegen häufige Sets."""
        from app import schaden
        nat = lambda w, i: 1.1 if w[0] == i else 0.9 if w[1] == i else 1.0
        wesen = set()
        for i, c in enumerate(self.ref["sets"]):
            ai, di = (1, 2) if c["klasse"] == 2 else (3, 4)
            wesen.add(nat(c["d_wesen"], di))
            r = schaden.calc(50, c["staerke"], c["klasse"], c["typ"], c["a_basis"], c["a_typen"], c["d_basis"], c["d_typen"], self.charts[9],
                             a_ev=schaden.sp_ev(c["a_sp"][ai]), a_nat=nat(c["a_wesen"], ai), d_ev=tuple(schaden.sp_ev(c["d_sp"][x]) for x in (0, di)),
                             d_nat=nat(c["d_wesen"], di), gen=9)
            self.assertEqual((r["werte"], r["kp"]), (c["werte"], c["kp"]), f"Fall {i}: {c}")
        self.assertEqual((len(self.ref["sets"]), wesen), (60, {0.9, 1.0, 1.1}))

    def test_vergleichswerte_stufen(self):
        """0.99.113: Statusstufen beider Seiten in jeder Generation, Unkenntnis, Volltreffer und Attacken, die mit anderen Werten rechnen."""
        from app import schaden
        nat = lambda w, i: 1.1 if w[0] == i else 0.9 if w[1] == i else 1.0
        gesehen, wirkt = {}, set()
        for i, c in enumerate(self.ref["stufen"]):
            g, ch = c["gen"], self.charts[c["gen"]]
            ai, di, vom_ziel = schaden.stellen(c["attacke"], c["klasse"], g)
            roh = ((c["d_stufen"] if vom_ziel else c["a_stufen"])[ai], c["d_stufen"][di])
            wirk = schaden.wirksam(*roh, crit=c["krit"], gen=g, attacke=c["attacke"], a_ability=c["faehigkeit"], d_ability=c["faehigkeit_vert"])
            kw = {"crit": c["krit"], "d_level": c["level"]}
            if g <= 2:
                rechne = lambda st: schaden.calc_old(g, c["level"], c["staerke"], c["klasse"], c["typ"], c["a_basis"], c["a_typen"], c["d_basis"], c["d_typen"], ch,
                                                     d_inv=(1, 1), stufen=st, **kw)
            else:
                ev = schaden.sp_ev if c["champions"] else int
                eff = schaden.effect(ch, c["typ"], c["d_typen"])
                m = schaden.modifiers(c["klasse"], c["staerke"], self.key[c["typ"]], eff, c["faehigkeit"], c["item"], "", g)
                an = schaden.stat(c["d_basis"][1], c["level"], 31, ev(c["d_inv"][1]), nat(c["d_wesen"], 1)) if vom_ziel else None
                rechne = lambda st: schaden.calc(c["level"], c["staerke"], c["klasse"], c["typ"], c["a_basis"], c["a_typen"], c["d_basis"], c["d_typen"], ch,
                                                 a_ev=ev(c["a_inv"][ai]), a_nat=nat(c["a_wesen"], ai), d_ev=(ev(c["d_inv"][0]), ev(c["d_inv"][di])), a_stat=an,
                                                 d_nat=nat(c["d_wesen"], di), crit_mult=2.0 if g <= 5 else 1.5, mods=m, gen=g, stufen=st, ai=ai, di=di, **kw)
            r = rechne(wirk)
            self.assertEqual((r["werte"], r["kp"]), (c["werte"], c["kp"]), f"Fall {i}: {c}")
            gesehen[g, c["champions"]] = gesehen.get((g, c["champions"]), 0) + 1
            if rechne((0, 0))["werte"] != r["werte"]:
                wirkt |= {(g, c["champions"]), c["attacke"]}
        self.assertEqual(gesehen, {**{(g, False): 30 for g in range(1, 10)}, (9, True): 60})
        self.assertEqual({*gesehen, "body-press", "foul-play", "psyshock"} - wirkt, set())

    def test_stufen_die_zaehlen(self):
        from app import schaden
        self.assertEqual([schaden.mit_stufe(100, n) for n in (-6, -2, -1, 0, 1, 2, 6)], [25, 50, 66, 100, 150, 200, 400])
        self.assertEqual([schaden.mit_stufe(300, n, 2) for n in (-6, -1, 1, 6)], [75, 198, 450, 999])
        self.assertEqual([schaden.wirksam(-1, 2, crit=k) for k in (False, True)], [(-1, 2), (0, 0)])
        self.assertEqual(schaden.wirksam(2, -1, crit=True), (2, -1))                                     # was dem Angreifer hilft, bleibt
        self.assertEqual([schaden.wirksam(a, 1, crit=True, gen=2) for a in (1, 2)], [(0, 0), (2, 1)])
        self.assertEqual(schaden.wirksam(6, -6, crit=True, gen=1), (0, 0))
        self.assertEqual((schaden.wirksam(2, 2, d_ability="unaware"), schaden.wirksam(2, 2, a_ability="unaware"), schaden.wirksam(2, 2, attacke="sacred-sword")),
                         ((0, 2), (2, 0), (2, 0)))

    def test_faehigkeiten_aendern_den_typ(self):
        from app import schaden
        self.assertEqual(schaden.haut_typ("aerilate", "return", "normal", 9), "flying")
        self.assertIsNone(schaden.haut_typ("aerilate", "return", "normal", 5))              # erst ab Generation 6
        self.assertIsNone(schaden.haut_typ("aerilate", "weather-ball", "normal", 9))        # bestimmt seinen Typ selbst
        self.assertIsNone(schaden.haut_typ("aerilate", "surf", "water", 9))
        self.assertEqual([schaden.haut_typ("pixilate", "tera-blast", "normal", 9, t) for t in (False, True)], ["fairy", None])
        self.assertEqual(schaden.modifiers(2, 100, "flying", 1.0, "aerilate", haut=True)["texte"], [("faehigkeit", "aerilate", "ändert den Typ, Stärke ×1,2")])
        self.assertEqual([schaden.vert_faktor("eelevate", t, 1.0, 9) for t in (BODEN, FLUG)], [0, 1.0])                # Emporwindung: schwebt
        self.assertEqual(schaden.modifiers(3, 90, "water", 1.0, "mega-sol", weather="regen")["wetter"], 0.5)     # die eigene Sonne geht vor

    def test_vergleichswerte_decken_die_sonderfaelle(self):
        """Die Datei muss die Fälle enthalten, um die es ging; sonst prüft der Test oben sie nicht."""
        f = self.ref["faelle"]
        has = lambda **kw: any(all(c[k] == v for k, v in kw.items()) for c in f)
        self.assertTrue(has(gen=2, item="dragon-fang") and has(gen=2, item="dragon-scale"))
        self.assertTrue(any(c["gen"] == 2 and c["krit"] and c["item"] for c in f))            # Volltreffer vor dem Item
        for g in (3, 4):
            self.assertTrue(any(c["gen"] == g and c["wetter"] for c in f) and any(c["gen"] == g and c["krit"] for c in f))
            self.assertTrue(any(c["gen"] == g and len(c["d_typen"]) == 2 for c in f))
        self.assertTrue(has(gen=3, item="choice-band") and has(gen=3, item="sea-incense") and has(gen=3, faehigkeit_vert="thick-fat"))
        self.assertTrue(has(gen=4, item="life-orb") and has(gen=4, item="expert-belt") and has(gen=4, faehigkeit="technician")
                        and has(gen=4, faehigkeit="adaptability"))
        self.assertTrue(any(c["gen"] == 9 and c["faehigkeit"] == "adaptability" and c["tera"] == c["typ"] and c["typ"] in c["a_typen"] for c in f))

    def test_generation_3_und_4_von_hand(self):
        from app import schaden
        # Generation 3, Level 100, Stärke 95, Angriff 300, Verteidigung 200: ⌊⌊42 × 95 × 300 / 200⌋ / 50⌋ = 119
        self.assertEqual(schaden.rolls_gen3(100, 95, 300, 200, phys=False)[-1], 121)                       # + 2
        self.assertEqual(schaden.rolls_gen3(100, 95, 300, 200, phys=False, weather=1.5)[-1], 180)          # ⌊119 × 1,5⌋ + 2, nicht ⌊121 × 1,5⌋
        self.assertEqual(schaden.rolls_gen3(100, 95, 300, 200, phys=False, crit=True, stab=True)[-1], 363)   # (119 + 2) × 2 × 1,5
        self.assertEqual(schaden.rolls_gen3(100, 95, 300, 200, (2.0, 0.5), phys=False)[0], 102)            # Zufall zuletzt: ⌊121 × 85 / 100⌋
        self.assertEqual(schaden.rolls_gen3(5, 10, 5, 200)[0], 2)                                          # physisch: mindestens 1, dann + 2
        # Generation 4: erst durch 50, dann durch die Verteidigung: ⌊⌊42 × 95 × 300 / 50⌋ / 200⌋ = 119
        self.assertEqual(schaden.rolls_gen4(100, 95, 300, 200)[-1], 121)
        self.assertEqual(schaden.rolls_gen4(100, 95, 300, 200, orb=True)[-1], 157)                          # ⌊121 × 1,3⌋ vor dem Zufall
        self.assertEqual(schaden.rolls_gen4(100, 95, 300, 200, orb=True)[0], 133)                           # ⌊157 × 85 / 100⌋
        self.assertEqual(schaden.rolls_gen4(100, 95, 300, 200, (2.0,), belt=True)[0], 244)                  # ⌊⌊102 × 2⌋ × 1,2⌋ nach der Wirkung
        self.assertEqual(schaden.rolls_gen4(100, 95, 300, 200, (0.5,), belt=True)[0], 51)                   # Gurt nur bei sehr effektiv
        self.assertEqual(schaden.rolls_gen4(100, 95, 300, 200, stab=2.0)[0], 204)                           # Anpassung
        # Typ-Item: Generation 3 am Angriffswert (× 1,1), Generation 4 an der Stärke (× 1,2), Generation 2 am Schaden
        self.assertEqual(schaden.type_item("charcoal", "fire", 3), 1.1)
        self.assertEqual(schaden.type_item("sea-incense", "water", 3), 1.05)
        self.assertEqual(schaden.type_item("charcoal", "fire", 4), 1.2)
        self.assertEqual(schaden.type_item("charcoal", "water", 4), 1.0)
        m3, m4 = (schaden.modifiers(3, 95, "fire", 1.0, None, "charcoal", gen=g) for g in (3, 4))
        self.assertEqual((m3["wert"], m3["staerke"], m4["wert"], m4["staerke"]), (1.1, 1.0, 1.0, 1.2))
        # Was es in der Generation noch nicht gibt, wirkt nicht: Leben-Orb und Anpassung ab 4, Wahlglas ab 4
        m = schaden.modifiers(3, 95, "fire", 2.0, "adaptability", "life-orb", gen=3)
        self.assertEqual((m["ende"], m["stab"], m["item"], m["faehigkeit"]), (1.0, None, "", ""))
        self.assertEqual(schaden.modifiers(3, 95, "fire", 1.0, None, "choice-specs", gen=3)["wert"], 1.0)

    def test_generation_2_drachenzahn_und_volltreffer(self):
        from app import schaden
        # Der Drachenzahn wirkt in Generation 2 nicht, die Drachenhaut verstärkt Drache; ab Generation 3 ist es richtig herum
        self.assertEqual(schaden.type_item("dragon-fang", "dragon", 2), 1.0)
        self.assertEqual(schaden.type_item("dragon-scale", "dragon", 2), 1.1)
        self.assertEqual(schaden.type_item("dragon-fang", "dragon", 3), 1.1)
        self.assertEqual(schaden.type_item("dragon-scale", "dragon", 3), 1.0)
        self.assertEqual(schaden.type_item("pink-bow", "normal", 2), 1.1)
        # Volltreffer vor dem Item: Grundwert 45 → × 2 = 90 → ⌊90 × 1,1⌋ = 99, + 2 = 101 (umgekehrt wären es ⌊49,5⌋ × 2 + 2 = 100)
        self.assertEqual(schaden.rolls_old(2, 50, 100, 100, 97, crit=True, item=1.1)[-1], 101)
        # Generation 2 nimmt beide Typen in einem Schritt (× 2 und × ½ = × 1), Generation 1 rundet dazwischen ab
        self.assertEqual(schaden.rolls_old(2, 50, 100, 100, 97, effs=(0.5, 2.0))[-1], 47)
        self.assertEqual(schaden.rolls_old(1, 50, 100, 100, 97, effs=(0.5, 2.0))[-1], 46)

    def test_tera_und_anpassung(self):
        from app import schaden
        F, W = typen.FEUER, typen.WASSER
        self.assertEqual(schaden.stab_of(F, [F]), 1.5)
        self.assertEqual(schaden.stab_of(F, [W]), 1.0)
        self.assertEqual(schaden.stab_of(F, [W], tera=F), 1.5)
        self.assertEqual(schaden.stab_of(F, [F], tera=F), 2.0)
        self.assertEqual(schaden.stab_of(F, [F], tera=W), 1.5)                 # der ursprüngliche Typ behält seinen Bonus
        self.assertEqual(schaden.stab_of(F, [F], adapt=True), 2.0)
        self.assertEqual(schaden.stab_of(F, [F], tera=F, adapt=True), 2.25)    # Tera-Typ = Originaltyp mit Anpassung
        self.assertEqual(schaden.stab_of(F, [W], tera=F, adapt=True), 2.0)
        self.assertEqual(schaden.stab_of(F, [F], tera=W, adapt=True), 1.5)     # Anpassung zählt nur für den Tera-Typ
        ch = self.charts[9]
        base = [100] * 6
        kw = dict(a_ev=0, gen=9)
        plain = schaden.calc(50, 80, 3, F, base, [F], base, [1], ch, a_tera=F, **kw)
        adapt = schaden.calc(50, 80, 3, F, base, [F], base, [1], ch, a_tera=F, mods=schaden.modifiers(3, 80, "fire", 1.0, "adaptability"), **kw)
        self.assertEqual((plain["stab"], adapt["stab"]), (2.0, 2.25))
        self.assertEqual(adapt["max"], schaden._mul(plain["max"] * 4096 // 8192, 9216))        # ×2,25 statt ×2 auf denselben Wurf
        # Tera-Typ: Attacken unter Stärke 60 zählen mit 60, aber erst nach Techniker (40 × 1,5 = 60 bleibt 60)
        self.assertEqual(schaden.calc(50, 40, 3, F, base, [W], base, [1], ch, a_tera=F, **kw)["staerke"], 60)
        self.assertEqual(schaden.calc(50, 40, 3, F, base, [W], base, [1], ch, a_tera=F, tera_min=False, **kw)["staerke"], 40)
        self.assertEqual(schaden.calc(50, 40, 3, F, base, [W], base, [1], ch, a_tera=F,
                                      mods=schaden.modifiers(3, 40, "fire", 1.0, "technician"), **kw)["staerke"], 60)
        self.assertEqual(schaden.calc(50, 40, 3, F, base, [W], base, [1], ch, **kw)["staerke"], 40)

    def test_wesen_ganzzahlig(self):
        from app import schaden
        for x in range(1, 800):
            self.assertEqual(schaden.nature_amp(x, 1.1), x * 110 // 100)
            self.assertEqual(schaden.nature_amp(x, 0.9), x * 90 // 100)
            self.assertEqual(schaden.nature_amp(x, 1.0), x)
        self.assertEqual(schaden.stat(100, 50, 31, 252, 1.1), 167)             # (2·100 + 31 + 63) · 50 / 100 + 5 = 152 → 167
        self.assertEqual(schaden.stat(100, 50, 31, 252, 0.9), 136)
        self.assertEqual(schaden._mul(3, 6144), 4)                             # 4,5 rundet ab
        self.assertEqual(schaden._mul(5, 6144), 7)                             # 7,5 rundet ab
        self.assertEqual(schaden._mul(100, 5324), 130)
        self.assertEqual(schaden.chain([6144, 6144]), 9216)

    def test_legenden_arceus_schaden(self):
        """Gemessen im Spiel (Smogon-Forschungsfaden, Beitrag 107): Level 70, Angriff 204, Stärke 100 mit Eigentyp gegen
        Verteidigung 44 ergibt genau diese 16 Werte. Die Rundung der Hauptreihe sagt an fünf Stellen 1 mehr voraus (306, 313, 331, 338, 342)."""
        from app import schaden
        gemessen = [305, 309, 312, 316, 320, 324, 327, 330, 334, 337, 341, 345, 349, 352, 356, 360]
        self.assertEqual(schaden.rolls_la(70, 100, 204, 44, stab=True), gemessen)
        self.assertEqual(schaden.rolls_la(70, 100, 204, 44)[-1], 288)                      # Grundschaden: 135400 / 94 / 5
        self.assertEqual(schaden.rolls_la(70, 100, 204, 44)[0], 244)
        self.assertEqual(schaden.rolls_la(70, 100, 204, 44, eff=2.5)[-1], 720)
        self.assertEqual(schaden.rolls_la(70, 100, 204, 44, eff=0.4)[-1], 115)             # ⌊288 × 0,4⌋
        self.assertEqual(schaden.rolls_la(70, 100, 204, 44, eff=0.4)[0], 97)               # ⌊244 × 0,4⌋ = ⌊97,6⌋
        self.assertEqual(schaden.rolls_la(70, 100, 204, 44, eff=2.5)[1], 617)              # ⌊247 × 2,5⌋ = ⌊617,5⌋
        self.assertEqual(schaden.rolls_la(70, 100, 204, 44, crit=True)[-1], 432)           # × 1,5 vor dem Zufall
        self.assertEqual(schaden.rolls_la(70, 100, 204, 44, eff=0), [0] * 16)
        self.assertEqual(schaden.rolls_la(1, 10, 1, 500)[0], 1)                            # mindestens 1
        # mehr Vergleichswerte von Hand: (Level, Stärke, Angriff, Verteidigung) → Grundschaden ⌊⌊(100 + A + 15 L) × S / (V + 50)⌋ / 5⌋
        for (lv, bp, a, d), want in {(50, 80, 150, 100): 106, (20, 40, 45, 40): 39, (100, 120, 400, 250): 160, (65, 90, 230, 180): 102,
                                     (35, 60, 90, 75): 68, (85, 100, 310, 120): 198, (10, 50, 30, 25): 37, (55, 75, 170, 210): 63}.items():
            self.assertEqual(want, (100 + a + 15 * lv) * bp // (d + 50) // 5)
            self.assertEqual(schaden.rolls_la(lv, bp, a, d)[-1], want, (lv, bp, a, d))
            self.assertEqual(schaden.rolls_la(lv, bp, a, d)[0], want * 85 // 100)
            hi = schaden.rolls_la(lv, bp, a, d, stab=True)[-1]
            self.assertIn(hi, (want * 5 // 4, want * 5 // 4 + 1))                           # × 1,25, über ,5 aufgerundet
            self.assertEqual(hi, (want * 5120 + 2047) // 4096)

    def test_legenden_arceus_typen(self):
        from app import abfragen, schaden
        ch = typen.Chart({a: dict(row) for a, row in self.charts[8].items()})
        la = typen.for_la(ch)
        self.assertEqual((ch.doppelt, ch.stab, la.doppelt, la.stab), (None, 1.5, (2.5, 0.4), 1.25))
        E, P, K, B, G = typen.EIS, typen.PFLANZE, typen.KAEFER, typen.BODEN, typen.GESTEIN
        F, W, FL, ST, D = typen.FEUER, typen.WASSER, typen.FLUG, typen.STAHL, typen.DRACHE
        self.assertEqual((typen.product(ch, F, [P, K]), typen.product(la, F, [P, K])), (4.0, 2.5))       # doppelt sehr effektiv
        self.assertEqual((typen.product(ch, P, [F, FL]), typen.product(la, P, [F, FL])), (0.25, 0.4))    # doppelt nicht effektiv
        self.assertEqual((typen.product(la, F, [P]), typen.product(la, F, [W]), typen.product(la, F, [P, W])), (2.0, 0.5, 1.0))
        self.assertEqual(typen.product(la, typen.ELEKTRO, [B, W]), 0.0)                                   # ohne Wirkung bleibt 0
        d_main, d_la = typen.defense([P, K], ch), typen.defense([P, K], la)
        self.assertEqual((d_main[F], d_la[F], d_main[FL], d_la[FL], d_la[B]), (4.0, 2.5, 4.0, 2.5, 0.4))
        self.assertEqual((typen.attack(E, [D, FL], la), typen.attack(E, [D, FL], ch)), (2.5, 4.0))
        self.assertEqual((typen.label(2.5), typen.label(0.4), typen.label(4), typen.label(0.25)), ("2,5", "0,4", "4", "¼"))
        self.assertEqual(schaden.effect(la, F, [P, K]), 2.5)
        # Schadensrechner: Eigentyp ×1,25 und Wirkung ×2,5 statt ×1,5 und ×4
        r = schaden.calc_la(70, 100, 2, F, [F], la, [P, K], 204, (44, 300))
        self.assertEqual((r["stab"], r["eff"], r["kp"]), (1.25, 2.5, 300))
        self.assertEqual(r["werte"], [x * 5 // 2 for x in schaden.rolls_la(70, 100, 204, 44, stab=True)])
        self.assertEqual(r["grund"], 288)
        self.assertIn("100 + Angriff + 15 × Level", r["formel"][0])
        # Teambewertung: die doppelte Schwäche zählt auch mit ×2,5 (vorher erst ab ×4)
        m = {"id": 1, "art": 1, "name": "Erfunden", "typen": [P, K], "werte": [80] * 6, "summe": 480}
        self.assertIn((F, "Erfunden"), team.evaluate([m], team.Ctx(la))["vierfach"])
        self.assertIn((F, "Erfunden"), team.evaluate([m], team.Ctx(ch))["vierfach"])
        self.assertEqual(abfragen.duel([P, K], F, la)[1], 2.5)                  # Typ-Duell: einstecken ×2,5
        self.assertEqual(abfragen.duel([P, K], F, ch)[1], 4.0)
        self.assertEqual(attacken.score({"staerke": 100, "klasse": 2, "genauigkeit": 100, "typ": F}, {"typen": [F], "ang": 100, "spang": 100}, la)[0]
                         / attacken.score({"staerke": 100, "klasse": 2, "genauigkeit": 100, "typ": F}, {"typen": [F], "ang": 100, "spang": 100}, ch)[0], 1.25 / 1.5)

    def test_legenden_arceus_werte(self):
        """Werte wie in PKHeX (PA8.cs): Grundwert abrunden, dann das Wesen ganzzahlig, dazu der Bonus der Effort Levels."""
        from app import effort
        self.assertEqual(effort.grund(100, 50, 1), 133)                        # (50/50 + 1) × 100 / 1,5 = 133,3
        self.assertEqual(effort.grund(100, 50, 0), 200)                        # (50/100 + 1) × 100 + 50
        self.assertEqual(effort.bonus(100, 50, 0), 20)                         # (0 + 50) / 2,5
        self.assertEqual(effort.bonus(100, 50, 10), 120)                       # (10 × 25 + 50) / 2,5
        self.assertEqual(effort.bonus(90, 37, 7), 68)                          # (9,4868 × 14 + 37) / 2,5 = 67,93 → 68
        self.assertEqual(effort.stat(100, 50, 10, 1), 253)
        self.assertEqual(effort.stat(100, 50, 10, 1, 1.1), 146 + 120)          # ⌊133 × 1,1⌋ = 146
        self.assertEqual(effort.stat(100, 50, 10, 1, 0.9), 119 + 120)          # ⌊133 × 0,9⌋ = 119
        self.assertEqual(effort.stat(110, 50, 0, 1, 1.1), 160 + 20)            # ⌊146,67⌋ = 146 → ⌊160,6⌋ = 160 (vorher 161)
        self.assertEqual(effort.stat(15, 55, 0, 1), 20 + 22)                   # einfache Genauigkeit: 2,1 × 15 / 1,5 knapp unter 21
        for base in (1, 15, 45, 80, 100, 130, 255):
            for lv in (1, 20, 55, 61, 100):
                for el in (0, 3, 10):
                    for i in (0, 1):
                        for nat in (1.0,) if i == 0 else (0.9, 1.0, 1.1):
                            self.assertEqual(sum(effort.parts(base, lv, el, i, nat).values()), effort.stat(base, lv, el, i, nat))
        v = effort.view([100] * 6, 50, [10] * 6, None, (1, 3))
        self.assertEqual([r["wert"] for r in v["rows"]][:4], [320, 266, 253, 239])


class Pakete(unittest.TestCase):
    """Seit 0.62.0 ist abfragen.py ein Paket (app/abfragen/), seit 0.63.0 auch abruf.py (app/abruf/). Jeder Name eines
    Moduls ist weiter unter dem Paket erreichbar, und zwar dasselbe Objekt; Importe im Paket zeigen auf app, nicht auf das
    Paket selbst; Tests ersetzen Namen mit tests.basis.im_paket."""
    PAKETE = {"abfragen": abfragen, "abruf": abruf}

    def test_alle_namen_im_paket(self):
        import ast
        import importlib
        for name, paket in self.PAKETE.items():
            fehlt, anders = [], []
            for pfad, text in app_quellen(name).items():
                modul = pfad[:-3].replace("/", ".")
                if modul.endswith("__init__"):
                    continue
                m = importlib.import_module("app." + modul)
                for st in ast.parse(text).body:
                    if isinstance(st, (ast.FunctionDef, ast.ClassDef)):
                        namen = [st.name]
                    elif isinstance(st, ast.Assign):
                        namen = [n.id for t in st.targets for n in ast.walk(t) if isinstance(n, ast.Name)]
                    else:
                        continue
                    for n in namen:
                        if not hasattr(paket, n):
                            fehlt.append(f"{modul}.{n}")
                        elif getattr(paket, n) is not getattr(m, n):
                            anders.append(f"{modul}.{n}")
            self.assertEqual((fehlt, anders), ([], []), name)
        self.assertGreater(len(dir(abfragen)), 190)
        self.assertGreater(len(dir(abruf)), 190)
        self.assertIs(abfragen.team, team)                                    # server.py: abfragen.team.CRITERIA
        self.assertIs(abruf.sources, sources)

    def test_importe_im_paket(self):
        """„from . import x“ hieße im Paket app.<paket>.x; gemeint ist app.x. Nur Module des Pakets dürfen so heißen."""
        falsch = []
        for name in self.PAKETE:
            eigene = {p.split("/")[-1][:-3] for p in app_quellen(name)}
            for pfad, text in app_quellen(name).items():
                for z in text.split("\n"):
                    m = re.match(r"\s*from \. import (.+)", z)
                    if m and not {x.strip() for x in m.group(1).split(",")} <= eigene:
                        falsch.append(f"{pfad}: {z.strip()}")
        self.assertEqual(falsch, [])

    def test_ersatz_im_paket(self):
        """Ein Ersatz nur im Paket erreicht die Funktionen der Module nicht. Deshalb ersetzen Tests mit im_paket."""
        with im_paket(abruf, "sleep", lambda s: None) as neu:
            self.assertIs(abruf.sleep, neu)
            self.assertIs(abruf.karten.sleep, neu)                         # importiert
            self.assertIs(abruf.grundlage.sleep, neu)                      # definiert
        self.assertIs(abruf.karten.sleep, time.sleep)
        selbst = os.path.join(os.path.dirname(os.path.abspath(__file__)))
        falsch = []
        for datei in sorted(os.listdir(selbst)):
            if datei.endswith(".py"):
                with open(os.path.join(selbst, datei), encoding="utf-8") as f:
                    for i, z in enumerate(f, 1):
                        if re.search(r"patch\.object\((?:(?:abruf|abfragen), |\*)|\b(?:abruf|abfragen)\.[A-Za-z_]+ = ", z):
                            falsch.append(f"{datei}:{i}")
        self.assertEqual(falsch, [])


class LivingDexRegeln(unittest.TestCase):
    """0.85.2: Fehler aus dem Review vom 07.12.2026 an einer kleinen Datenbank ohne Netz."""

    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""
            CREATE TABLE pokemon_species (id INTEGER, evolves_from_species_id INTEGER);
            CREATE TABLE version_groups (id INTEGER, "order" INTEGER);
            CREATE TABLE form (id INTEGER, art INTEGER, gen INTEGER, standard INTEGER, kampfform INTEGER);
            CREATE TABLE pokemon_evolution (id INTEGER, evolved_species_id INTEGER, evolution_trigger_id INTEGER,
                version_group_id INTEGER, is_default INTEGER, minimum_level INTEGER, time_of_day TEXT,
                required_pokemon_form_id INTEGER, evolved_pokemon_form_id INTEGER, region_id INTEGER);
            INSERT INTO version_groups VALUES (1, 1), (20, 20), (24, 24);
            INSERT INTO pokemon_species VALUES (77, NULL), (78, 77), (155, NULL), (156, 155), (790, NULL), (791, 790), (792, 790);
            -- Gallopa: Grundregel und eine Zeile nur für Galar-Gallopa; Igelavar: Hisui-Zeile mit eigenem Level.
            INSERT INTO pokemon_evolution VALUES (49, 78, 1, 1, 1, 40, NULL, NULL, NULL, NULL),
                (535, 78, 1, 20, 1, 40, NULL, 10321, 10322, NULL), (86, 156, 1, 1, 1, 14, NULL, NULL, NULL, NULL),
                (525, 156, 1, 24, 0, 17, NULL, NULL, NULL, 9), (403, 791, 1, 1, 1, 53, NULL, NULL, NULL, NULL),
                (404, 792, 1, 1, 1, 53, NULL, NULL, NULL, NULL);
        """)
        self.tabellen = {"pokemon_evolution", "pokemon_species", "version_groups", "form"}

    def test_formzeile_verwirft_die_art_nicht(self):
        wege = {w["art"]: w for _, _, w in abfragen._livingdex_levelregeln(self.con, self.tabellen)}
        self.assertEqual(wege[78], {"von": 77, "art": 78, "level": 40})   # Gallopa aus Ponyta
        self.assertEqual(wege[156]["level"], 14)                           # Igelavar, nicht die Hisui-Zeile

    def test_editionsgebundene_entwicklung_im_spielprofil(self):
        self.assertEqual(spiele.PLANER_LEVEL_EDITIONEN[791], ("sun", "ultra-sun"))
        self.assertEqual(spiele.PLANER_LEVEL_EDITIONEN[792], ("moon", "ultra-moon"))

    def test_veraenderungshoehle_nur_ohne_event(self):
        con = sqlite3.connect(":memory:")
        con.executescript("""
            CREATE TABLE versions (id INTEGER, identifier TEXT, version_group_id INTEGER);
            CREATE TABLE pokemon (id INTEGER, species_id INTEGER);
            CREATE TABLE encounter_methods (id INTEGER, identifier TEXT);
            CREATE TABLE encounter_slots (id INTEGER, version_group_id INTEGER, encounter_method_id INTEGER, rarity INTEGER);
            CREATE TABLE encounters (id INTEGER, version_id INTEGER, location_area_id INTEGER, encounter_slot_id INTEGER, pokemon_id INTEGER);
            CREATE TABLE encounter_condition_value_map (encounter_id INTEGER, encounter_condition_value_id INTEGER);
            CREATE TABLE locations (id INTEGER, identifier TEXT);
            CREATE TABLE location_areas (id INTEGER, location_id INTEGER, identifier TEXT);
            INSERT INTO versions VALUES (10, 'firered', 7);
            INSERT INTO pokemon VALUES (41, 41), (179, 179);
            INSERT INTO encounter_methods VALUES (1, 'walk');
            INSERT INTO encounter_slots VALUES (1, 7, 1, 100);
            INSERT INTO locations VALUES (1, 'kanto-altering-cave');
            INSERT INTO location_areas VALUES (1, 1, 'a'), (2, 1, 'b');
            INSERT INTO encounters VALUES (1, 10, 1, 1, 41), (2, 10, 2, 1, 179);
        """)
        tabellen = {r[0] for r in con.execute("SELECT name FROM sqlite_master")}
        self.assertEqual(abfragen._livingdex_fang(con, tabellen)["firered"], {41})   # Zubat ja, Voltilamm nur per Event


class LivingFormDexWege(unittest.TestCase):
    """0.86.0: Wege ohne Markierung zählen auch vor Paldea, der Pokéwalker nicht. 0.87.0: Tauschentwicklungen für den Eigentausch."""

    @staticmethod
    def weg(methode, ort="Testort", **mehr):
        return {"versions": ["RD"], "method": methode, "place": ort, "dlc": None, "ended": False,
                "needs_other_game": False, "unverified": False, "note": None, "until": None} | mehr

    def methode(self, gruppe, art, weg, form=""):
        return livingformdex._methode(gruppe, {"dex": art, "form": form, "name": "Test"}, weg)

    def test_methoden(self):
        self.assertEqual(self.methode("RBY", 131, self.weg("Static")), "Feste Begegnung")         # Lapras in Silph Co.
        self.assertEqual(self.methode("DPPt", 133, self.weg("Gift")), "Spielgeschenk")            # Evoli in Herzhofen
        self.assertEqual(self.methode("RBY", 59, self.weg("Evolve", "Growlithe")), livingformdex.ENTWICKLUNG)
        self.assertEqual(self.methode("GSC", 172, self.weg("Breed", "Pichu")), livingformdex.ZUCHT)
        self.assertEqual(self.methode("DPPt", 37, self.weg("Wild")), livingformdex.WILD_DPPT)
        self.assertEqual(self.methode("RBY", 65, self.weg("Evolve", "Kadabra (trade)")), livingformdex.TAUSCH)
        self.assertIsNone(self.methode("RBY", 65, self.weg("Evolve", "Kadabra (trade)", note="Ohne Item")))
        self.assertIsNone(self.methode("HGSS", 25, self.weg("Gift", "Pokéwalker")))
        self.assertIsNone(self.methode("SwSh", 145, self.weg("Static", "Rolling Fields (Wild Area)"), "Galar"))
        self.assertIsNone(self.methode("GSC", 251, self.weg("Static", note="Virtual Console")))
        self.assertIsNone(self.methode("SV", 1, self.weg("Static")))   # Paldea behält die eigene Liste

    def test_entwicklung_mit_vorstufe_und_slot2(self):
        con = sqlite3.connect(":memory:")
        con.executescript("""
            CREATE TABLE pokemon_species (id INTEGER, evolves_from_species_id INTEGER);
            CREATE TABLE versions (id INTEGER, identifier TEXT);
            CREATE TABLE pokemon (id INTEGER, species_id INTEGER);
            CREATE TABLE encounters (id INTEGER, version_id INTEGER, pokemon_id INTEGER);
            CREATE TABLE encounter_condition_values (id INTEGER, identifier TEXT);
            CREATE TABLE encounter_condition_value_map (encounter_id INTEGER, encounter_condition_value_id INTEGER);
            INSERT INTO pokemon_species VALUES (58, NULL), (59, 58), (37, NULL), (41, NULL);
            INSERT INTO versions VALUES (12, 'diamond');
            INSERT INTO pokemon VALUES (37, 37), (41, 41);
            INSERT INTO encounter_condition_values VALUES (1, 'slot2-firered'), (2, 'slot2-none');
            INSERT INTO encounters VALUES (1, 12, 37), (2, 12, 41);
            INSERT INTO encounter_condition_value_map VALUES (1, 1), (2, 2);
        """)
        tabellen = {r[0] for r in con.execute("SELECT name FROM sqlite_master")}
        export = {"wege": [{"edition": "red", "dlc": "", "weg": livingformdex.ENTWICKLUNG, "arten": [59]},
                           {"edition": "diamond", "dlc": "", "weg": livingformdex.WILD_DPPT, "arten": [37, 41, 74]},
                           {"edition": "red", "dlc": "", "weg": livingformdex.TAUSCH, "arten": [59]}]}
        belege, _, tausch = abfragen._livingdex_export(con, tabellen, {59, 37, 41, 74}, export)
        self.assertEqual(tausch, [{"von": 58, "art": 59, "edition": "red"}])
        self.assertEqual([(b["arten"], b["von"]) for b in belege[("red", False)]], [([59], 58)])
        self.assertEqual(belege[("diamond", False)][0]["arten"], [41, 74])  # Vulpix nur mit Feuerrot im zweiten Schacht

    def test_voraussetzungen_regigigas(self):
        """0.99.22: Regigigas zählt in der Krone-Schneefelder erst mit allen fünf Regis derselben Edition (die Regeln aus
        extra/livingdex_regeln.json); andere Arten im selben Beleg und andere Editionen bleiben, wie sie sind."""
        with open(os.path.join(os.path.dirname(__file__), "..", "extra", "livingdex_regeln.json"), encoding="utf-8") as f:
            regeln = json.load(f)["voraussetzungen"]
        beleg = {"titel": "Living Form Dex", "url": "u", "umfang": "DLC", "weg": "Feste Begegnung", "arten": [486, 638]}
        got = abfragen._livingdex_voraussetzung([beleg], regeln, "sword", True)
        self.assertEqual([(b["arten"], b.get("von"), b.get("braucht")) for b in got],
                         [([638], None, None), ([486], 377, [378, 379, 894, 895])])
        self.assertEqual(abfragen._livingdex_voraussetzung([beleg], regeln, "ultra-moon", False), [beleg])
        self.assertEqual(abfragen._livingdex_voraussetzung([beleg], regeln, "sword", False), [beleg])   # ohne DLC


class Spiele(unittest.TestCase):
    """0.60.0: Spielprofile (app/spiele.py): eine Beschreibung je Spiel statt verstreuter Listen in Server und Oberfläche."""

    def test_ableger_erschienen(self):
        """0.99.37: jeder Ableger hat einen Erscheinungstag (Reihenfolge in der Spielauswahl, neueste oben)."""
        abl = {k: spiele.profil(k)["erschienen"] for k in spiele.SPIELE if spiele.profil(k)["ableger"]}
        self.assertTrue(abl and all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in abl.values()), abl)
        self.assertEqual(sorted(abl, key=abl.get, reverse=True), ["champions", "pokopia", "pokemon-go"])

    def test_pokopia_ditto_liste(self):
        """0.99.40: extra/pokopia_ditto.json: 15 Attacken (BisaFans), eindeutig, alle Felder, Quellen über https."""
        from app.abfragen import pokopia
        d = pokopia._ditto_liste()
        xs = d["attacken"]
        self.assertEqual(len(xs), 15)
        self.assertEqual(len({x["id"] for x in xs}), 15)
        for x in xs:
            self.assertTrue(all(x.get(k) not in (None, "") for k in pokopia.DITTO_FELDER if k != "verstaerkbar"), x["id"])
            self.assertIsInstance(x["verstaerkbar"], bool)
        self.assertTrue(d["quellen"] and all(q["url"].startswith("https://") for q in d["quellen"]))
        self.assertEqual([x["name"] for x in xs if x["verstaerkbar"]], ["Aquaknarre", "Blattwerk", "Zertrümmerer", "Zerschneider", "Surfer"])
        self.assertEqual({k for k in spiele.SPIELE if spiele.profil(k)["ditto"]}, {"pokopia"})

    def test_ohne_kaempfe_und_shinys(self):
        """0.99.39: nur Pokopia ist ohne Kämpfe, ohne Shinys und mit Spezialitäten (Filter der Liste)."""
        for feld, erwartet in (("kaempfe", False), ("shiny", False), ("spezialitaeten", True)):
            self.assertEqual({k for k in spiele.SPIELE if spiele.profil(k)[feld] is erwartet}, {"pokopia"}, feld)
            self.assertIn(feld, spiele.OBERFLAECHE)
    ROOT = os.path.join(os.path.dirname(__file__), "..")
    # Die Listen, wie sie bis 0.59.0 in abfragen.py und app.js standen (dort entfernt). Das Profil muss dasselbe sagen.
    SV = {"scarlet-violet", "the-teal-mask", "the-indigo-disk"}
    HAUPTSPIEL = {"the-isle-of-armor": "sword-shield", "the-crown-tundra": "sword-shield", "the-teal-mask": "scarlet-violet",
                  "the-indigo-disk": "scarlet-violet", "mega-dimension": "legends-za", "red-green-japan": "red-blue",
                  "blue-japan": "red-blue"}                                                    # TEXT_BASE und TRAINER_SHARE
    LEARN_PARENT = {"the-isle-of-armor": "sword-shield", "the-crown-tundra": "sword-shield",
                    "the-teal-mask": "scarlet-violet", "the-indigo-disk": "scarlet-violet"}
    # 0.98.0: Pokémon GO kam nach den alten Listen dazu (ohne Fähigkeiten, Zucht und EVs)
    NO_ABILITIES = {"legends-arceus", "lets-go-pikachu-lets-go-eevee", "pokemon-go"}           # dazu Generation 1 und 2
    NO_BREEDING = {"red-green-japan", "blue-japan", "red-blue", "yellow", "colosseum", "xd", "lets-go-pikachu-lets-go-eevee",
                   "legends-arceus", "legends-za", "mega-dimension", "champions", "pokemon-go", "pokopia"}  # dazu Generation 1
    QUEST_GAMES = {"legends-arceus": "legends-arceus", "legends-za": "legends-za", "mega-dimension": "legends-za"}
    REQ_GAMES = {**QUEST_GAMES, "scarlet-violet": "the-indigo-disk", "the-teal-mask": "the-indigo-disk",
                 "the-indigo-disk": "the-indigo-disk"}                                         # app.js
    STATS_OTHER = {"legends-arceus", "pokopia", "pokemon-go"}                                  # Champions seit 0.99.100 mit Statuspunkten
    LGPE, LA = "lets-go-pikachu-lets-go-eevee", "legends-arceus"

    def setUp(self):
        self.p = {k: spiele.profil(k) for k in spiele.SPIELE}

    def wo(self, bedingung):
        return {k for k, p in self.p.items() if bedingung(p)}

    def test_eintraege_in_ordnung(self):
        self.assertEqual(spiele.pruefe(), [])
        self.assertTrue(all(set(p) == set(spiele.FELDER) for p in self.p.values()))
        self.assertLessEqual(set(spiele.OBERFLAECHE), set(spiele.FELDER))
        with mock.patch.dict(spiele.SPIELE, {"neu": {"gen": 9, "fangformel": "anders", "wetter": True, "hauptspiel": "mega-dimension"},
                                             "ohne": {"zucht": 1}}):
            spiele._fertig.clear()
            schlecht = " | ".join(spiele.pruefe())
        spiele._fertig.clear()
        for teil in ("neu: fangformel = 'anders'", "neu: unbekanntes Feld wetter", "mega-dimension ist selbst eine Erweiterung",
                     "ohne: zucht = 1 ist kein bool", "ohne: ohne Generation"):
            self.assertIn(teil, schlecht)

    def test_profil_sagt_dasselbe_wie_die_alten_listen(self):
        gen = {k: p["gen"] for k, p in self.p.items()}
        self.assertEqual({k: spiele.basis(k) for k in self.p if spiele.basis(k) != k}, self.HAUPTSPIEL)
        self.assertEqual({k: p["hauptspiel"] for k, p in self.p.items() if p["hauptspiel"]}, self.HAUPTSPIEL)
        self.assertEqual({k: p["hauptspiel"] for k, p in self.p.items() if p["lernliste"] == "hauptspiel"}, self.LEARN_PARENT)
        self.assertEqual(self.wo(lambda p: not p["faehigkeiten"]), self.NO_ABILITIES | {k for k in gen if gen[k] <= 2})
        self.assertEqual(self.wo(lambda p: not p["zucht"]), self.NO_BREEDING | {k for k in gen if gen[k] < 2})
        self.assertEqual({k: p["auftraege"] for k, p in self.p.items() if p["auftraege"] and not p["blaubeer"]}, self.QUEST_GAMES)
        self.assertEqual({k: p["auftraege"] for k, p in self.p.items() if p["auftraege"]}, self.REQ_GAMES)
        self.assertEqual(self.wo(lambda p: p["blaubeer"]), self.SV)
        self.assertEqual(self.wo(lambda p: p["tera"]), self.SV)
        self.assertEqual({k: p["raids"] for k, p in self.p.items() if p["raids"]}, dict.fromkeys(self.SV, "scarlet-violet"))
        self.assertEqual(self.wo(lambda p: p["werte"] in ("el", "ohne")), self.STATS_OTHER)
        self.assertEqual(self.wo(lambda p: p["werte"] == "av"), {self.LGPE})
        self.assertEqual(self.wo(lambda p: p["werte"] == "dv"), {k for k in gen if gen[k] <= 2})
        self.assertEqual(self.wo(lambda p: p["schaden"] == "lgpe"), {self.LGPE})
        for feld, wert in (("schaden", "la"), ("typfaktoren", "la"), ("fangformel", "hisui"), ("baelle", "hisui"), ("werte", "el")):
            self.assertEqual(self.wo(lambda p: p[feld] == wert), {self.LA}, feld)
        for feld, wer in (("forschung", {self.LA}), ("spawnkarten", {self.LA}), ("crypto", {"colosseum", "xd"}),
                          ("kampf", {"champions"}), ("eigene_dexe", {"pokopia"})):
            self.assertEqual(self.wo(lambda p: p[feld]), wer, feld)
        self.assertEqual(self.wo(lambda p: p["fangformel"] == "keine"), {"champions", "pokemon-go"})
        # Richtwert statt genauer Fangchance: wie bisher, dazu Mega-Dimension (erbt von Legenden: Z-A; fehlte bis 0.59.0)
        grob = {k for k in gen if gen[k] <= 2 or (k.startswith("legends-") and k != self.LA) or k.startswith("lets-go")}
        self.assertEqual(self.wo(lambda p: p["fangformel"] in spiele.FANG_GROB), grob | {"mega-dimension"})
        self.assertEqual(spiele.EIGENE, (("pokopia", "Pokopia", 9), ("pokemon-go", "Pokémon GO", 9)))
        self.assertIs(importer.EIGENE_SPIELE, spiele.EIGENE)
        self.assertEqual((abfragen.HOME, spiele.HOME), ("pokemon-home", "pokemon-home"))
        # 0.99.7: nur HOME zeigt auf der Detailseite die Erhaltswege aller Editionen statt Fundorten
        self.assertEqual(self.wo(lambda p: p["sammlung"]), set())
        self.assertTrue(spiele.profil(spiele.HOME)["sammlung"])

    def test_erweiterung_erbt_vom_hauptspiel(self):
        erbt = lambda k: {f: v for f, v in self.p[k].items() if f not in ("hauptspiel", "lernliste")}
        for k, haupt in self.HAUPTSPIEL.items():
            self.assertEqual(erbt(k), erbt(haupt), k)
        self.assertEqual(self.p["mega-dimension"]["lernliste"], "eigene")              # eigene Lernliste aus PKHeX
        self.assertEqual(self.p["scarlet-violet"]["lernliste"], "eigene")

    def test_spiel_ohne_eintrag(self):
        self.assertFalse(spiele.bekannt("neues-spiel"))
        self.assertTrue(spiele.bekannt("emerald") and spiele.bekannt(spiele.HOME))
        self.assertEqual(dict(spiele.profil("neues-spiel", 2)), spiele.grund(2))
        self.assertEqual(spiele.profil("neues-spiel")["gen"], spiele.NEUESTE)
        self.assertEqual(spiele.profil("")["gen"], spiele.NEUESTE)
        self.assertEqual((spiele.profil("emerald")["gen"], spiele.profil("emerald", 4)["gen"]), (3, 4))    # die Datenbank geht vor
        self.assertEqual((spiele.grund(1)["zucht"], spiele.grund(2)["zucht"], spiele.grund(2)["faehigkeiten"],
                          spiele.grund(3)["faehigkeiten"], spiele.grund(2)["werte"], spiele.grund(3)["werte"],
                          spiele.grund(2)["fangformel"], spiele.grund(3)["fangformel"]),
                         (False, True, False, True, "dv", "ev", "gen12", "genau"))
        with self.assertRaises(TypeError):
            spiele.profil("emerald")["zucht"] = False                                  # nur lesen
        # ohne Spiel gilt nichts Besonderes (wie bisher)
        self.assertFalse(abfragen.no_abilities(None))
        self.assertEqual(abfragen.profil(None)["schaden"], "hauptreihe")
        self.assertTrue(abfragen.no_abilities({"kennung": "gold-silver", "gen": 2}))
        self.assertTrue(abfragen.no_abilities({"kennung": "neues-spiel", "gen": 2}))
        self.assertFalse(abfragen.no_abilities({"kennung": "neues-spiel", "gen": 5}))

    def quelle(self, *teile):
        with open(os.path.join(self.ROOT, *teile), encoding="utf-8") as f:
            return f.read()

    def test_server_fragt_das_profil(self):
        """Keine Regel hängt im Server mehr an der Kennung eines Spiels. Was bleibt, steht hier mit Grund."""
        erlaubt = {
            'x["kennung"] == pr["hauptspiel"]': "learn_game sucht das Hauptspiel aus dem Profil",
            'used["kennung"] == LA': "Hinweis zu den Attackenwerten aus dem PokéWiki (Daten von Legenden: Arceus)",
            'm["kennung"] in role_moves': "Attacken, kein Spiel",
            'g["kennung"] in D.areas': "ob es Gebiete aus PKHeX gibt, sagt die Datenbank",
            'f["kennung"] in spiele.HOME_NICHT_LAGERBAR': "HOME-Boxen: Formen, kein Spiel; die Liste steht in spiele.py",
        }
        muster = re.compile(r'\w+\["kennung"\] *(?:==|!=|in\b|not in\b)')
        for datei in ("abfragen", "server.py"):
            src = "\n".join(app_quellen(datei).values()) if datei == "abfragen" else self.quelle("app", datei)
            zeilen = [z.strip() for z in src.splitlines() if muster.search(z)]
            self.assertEqual([z for z in zeilen if not any(e in z for e in erlaubt)], [], datei)
            self.assertEqual(re.findall(r'kennung\.startswith|kennung *[!=]= *"|spiel *[!=]= *"[a-z]', src), [], datei)
            for name in ("NO_ABILITIES", "TEXT_BASE", "LEARN_PARENT", "QUEST_GAMES", "BBQ_GAMES", "TERA_GAMES", "NO_BREEDING",
                         "SV_FAMILY", "TRAINER_SHARE", "STATS_OTHER", "LGPE"):
                self.assertNotIn(name, src, datei)

    def test_oberflaeche_fragt_das_profil(self):
        """Die Oberfläche vergleicht das gewählte Spiel nicht mehr mit einer Kennung und liest genau die Felder, die der Server schickt."""
        js = oberflaeche_js()
        self.assertEqual(re.findall(r'S\.game *[!=]==? *"[^"]*"|"\]\.includes\(S\.game\)|S\.game(?: \|\| "")?\)?\.startsWith', js), [])
        self.assertEqual(set(re.findall(r"PROFIL\((?:g\.kennung)?\)\.([a-z_]+)", js)), set(spiele.OBERFLAECHE))
        self.assertNotIn("REQ_GAMES", js)


class Oeffentlich(unittest.TestCase):
    """0.57.0: Das Repository ist öffentlich. Dieser Test liest die eingecheckten Dateien (git ls-files) und scheitert bei
    allem, was nach Privatem aussieht: unbekannte Dateien im Wurzelverzeichnis, Protokolle, Datenordner, Datenbanken,
    Bilder außerhalb der Oberfläche, private Adressen, Zugangsdaten. Er ersetzt nicht das Lesen des eigenen Diffs:
    einen Namen erkennt kein Muster."""
    ROOT = os.path.join(os.path.dirname(__file__), "..")
    ROOT_FILES = {".dockerignore", ".gitignore", "CLAUDE.md", "Dockerfile", "README.md", "ROADMAP.md", "docker-compose.yml"}
    ROOT_DIRS = {".github", "app", "docs", "extra", "tests", "tools"}
    BAD_NAME = re.compile(r"(^|/)(data|sicherung|backup|backups|export|exports|uploads|node_modules|__pycache__)/|"
                          r"\.(log|db|sqlite3?|bak|tmp|pem|key|p12|pfx|env|pyc|zip|tar|gz|7z|sav|pk\d|csv)$|"
                          r"(^|/)(\.env[^/]*|user\.db|settings\.json|sync\.json|id_rsa[^/]*|credentials[^/]*|secrets?[^/]*)$", re.I)
    IMAGE = re.compile(r"\.(png|jpe?g|gif|webp|bmp|ico|svg)$", re.I)
    # Muster im Inhalt; in Teilen geschrieben, damit diese Datei sich nicht selbst meldet
    BAD_TEXT = [("private IPv4-Adresse", re.compile(r"(?<![\d.])(192\.168|10\.\d{1,3}|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])")),
                ("E-Mail-Adresse", re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.)[A-Za-z0-9-]+\.(de|com|net|org|eu|at|ch)\b")),
                ("Zugangsdaten", re.compile(r"(passwor[dt]|passwd|secret|api[_-]?key|token)[\"']?\s*[:=]\s*[\"'][^\"'$ ]{8,}[\"']", re.I)),
                ("Schlüssel", re.compile("gh" + r"[pousr]_[A-Za-z0-9]{20,}|github" + r"_pat_|BEGIN [A-Z ]*PRIVATE " + "KEY|xox" + r"[bap]-[A-Za-z0-9-]{10,}")),
                ("Heimverzeichnis", re.compile(r"/home/(?!user/|runner/)[a-z][a-z0-9_-]*/|/Users/[A-Za-z]|[A-Z]:\\\\Users\\\\"))]

    def files(self):
        import subprocess
        try:
            out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=self.ROOT,
                                 capture_output=True, timeout=30, check=True).stdout.decode("utf-8")
        except Exception as e:                                  # kein Git (etwa im Image): nichts zu prüfen
            self.skipTest(f"git ls-files nicht möglich: {e}")
        return [f for f in out.split("\0") if f]

    def test_repository_ohne_privates(self):
        files = self.files()
        self.assertGreater(len(files), 30)
        bad = []
        for f in files:
            top = f.split("/")[0]
            if "/" not in f and f not in self.ROOT_FILES:
                bad.append(f"{f}: unbekannte Datei im Wurzelverzeichnis")
            elif "/" in f and top not in self.ROOT_DIRS:
                bad.append(f"{f}: unbekannter Ordner im Wurzelverzeichnis")
            if self.BAD_NAME.search(f):
                bad.append(f"{f}: Protokoll, Datenordner, Datenbank oder Zugangsdatei")
            if self.IMAGE.search(f) and not f.startswith("app/static/"):
                bad.append(f"{f}: Bild außerhalb von app/static (Bildschirmfoto?)")
        self.assertEqual(bad, [], "Vor dem Push klären:\n" + "\n".join(bad))

    def test_inhalt_ohne_adressen_und_zugangsdaten(self):
        bad = []
        for f in self.files():
            path = os.path.join(self.ROOT, f)
            if self.IMAGE.search(f) or not os.path.isfile(path) or os.path.getsize(path) > 3_000_000:
                continue
            try:
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
            except (UnicodeDecodeError, OSError):
                continue
            for name, rx in self.BAD_TEXT:
                for m in rx.finditer(text):
                    bad.append(f"{f}:{text.count(chr(10), 0, m.start()) + 1}: {name}")
        self.assertEqual(bad, [], "Vor dem Push klären:\n" + "\n".join(bad[:40]))

    def test_muster_greifen(self):
        """Die Muster müssen das finden, wofür sie da sind (sonst prüft der Test oben nichts)."""
        hit = lambda t: [n for n, rx in self.BAD_TEXT if rx.search(t)]
        self.assertEqual(hit("server = '192." + "168.1.20'"), ["private IPv4-Adresse"])
        self.assertEqual(hit("http://10." + "0.0.5:8789/"), ["private IPv4-Adresse"])
        self.assertEqual(hit("Version 110.0.0.5 und 0.10.0.5.1"), [])
        self.assertEqual(hit("jemand@" + "postfach.de"), ["E-Mail-Adresse"])
        self.assertEqual(hit("uses: actions/checkout@v5 und @smogon/calc"), [])
        self.assertEqual(hit('TOKEN = "' + "abcdefgh12345678" + '"'), ["Zugangsdaten"])
        self.assertEqual(hit("echo $GH_TOKEN | docker login"), [])
        self.assertEqual(hit("gh" + "p_" + "a" * 36), ["Schlüssel"])
        self.assertEqual(hit("/home/" + "jemand/Projekte"), ["Heimverzeichnis"])
        for f in ("srv.log", "data/user.db", "notizen.txt", "sicherung/user-1.db", ".env", "tests/__pycache__/x.pyc"):
            self.assertTrue(self.BAD_NAME.search(f) or ("/" not in f and f not in self.ROOT_FILES), f)
        for f in ("app/server.py", "tests/schaden_referenz.json", "extra/spielwissen.json", "docs/formeln.md"):
            self.assertFalse(self.BAD_NAME.search(f), f)


class Statuskarte(TempData):
    """0.66.0: Die Statuskarte in den Einstellungen nennt den Gesamtstatus und die Gründe dafür, ohne Netz und ohne den
    Datenordner zu zählen."""
    GIB = 1024 ** 3

    def setUp(self):
        super().setUp()
        abruf._REST.clear()
        fehler._reg.update(dir=None, liste={}, gedruckt=set())
        self.frei = 100 * self.GIB
        platte = mock.patch.object(statuskarte.shutil, "disk_usage",
                                   lambda p: shutil._ntuple_diskusage(500 * self.GIB, 500 * self.GIB - self.frei, self.frei))
        platte.start()
        self.addCleanup(platte.stop)
        self.at = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)

    def tearDown(self):
        abruf._REST.clear()
        fehler._reg.update(dir=None, liste={}, gedruckt=set())
        super().tearDown()

    def _alles_gut(self):
        """Daten da, mit der aktuellen Version gebaut, Abgleich ok, frische Sicherung: nichts zu melden."""
        open(db.pokeapi_path(), "w").close()
        open(db.user_path(), "w").close()
        store.save_json("sync.json", {"ok": True, "started": "2026-11-19T02:30:00+00:00", "finished": "2026-11-19T02:40:00+00:00",
                                      "stand": {"importer": importer.VERSION},
                                      "sources": {"pokeapi": {"at": "2026-11-19T02:31:00+00:00", "ok": True, "msg": "1 Datei"}}})
        ordner = os.path.join(db.data_dir(), "sicherung")
        os.makedirs(ordner)
        for tag, alter in (("20261117", 2.5), ("20261119", 0.25)):
            pfad = os.path.join(ordner, f"user-{tag}.db")
            open(pfad, "w").close()
            t = (self.at - timedelta(days=alter)).timestamp()
            os.utime(pfad, (t, t))

    def test_ohne_daten_eingeschraenkt(self):
        k = statuskarte.karte(at=self.at)
        self.assertEqual(k["gesamt"], "eingeschraenkt")
        self.assertEqual([g["text"][:22] for g in k["gruende"]], ["Noch keine Spieldaten;"])
        self.assertEqual(k["sicherung"], {"letzte": None, "anzahl": 0})
        self.assertIsNone(k["wiederherstellung"])
        self.assertEqual(k["version"]["anwendung"], sources.VERSION)
        self.assertIsNone(k["speicher"]["datenordner"])          # nicht gezählt: die Karte zählt nicht selbst
        abruf.disk_usage(force=True)
        self.assertEqual(statuskarte.karte(at=self.at)["speicher"]["datenordner"], abruf.disk_known()["gesamt"])
        self.assertEqual(k["speicher"]["frei"], self.frei)
        self.assertGreater(k["speicher"]["ram"]["spitze"], 0)

    def test_alles_in_ordnung(self):
        self._alles_gut()
        k = statuskarte.karte(at=self.at)
        self.assertEqual((k["gesamt"], k["gruende"]), ("ok", []))
        self.assertEqual(k["sicherung"]["anzahl"], 2)
        self.assertEqual(k["sicherung"]["letzte"]["name"], "user-20261119.db")
        self.assertEqual(k["quellen"], [{"quelle": "pokeapi", "zeit": "2026-11-19T02:31:00+00:00", "ok": True,
                                         "meldung": "1 Datei", "fehler": 0}])
        self.assertEqual(k["fehler"], {"anzahl": 0, "eintraege": []})

    def test_stufen(self):
        self._alles_gut()
        # Einschränkungen: Quelle ruht, Sicherung alt, Platz knapp, ältere Datenbank, Quelle mit Problem
        abruf.rest_set("smogon", at=self.at)
        os.remove(os.path.join(db.data_dir(), "sicherung", "user-20261119.db"))
        self.frei = statuskarte.FREI_KNAPP - 1
        st = store.load_json("sync.json", {})
        st["stand"]["importer"] = "0.0"
        st["sources"]["serebii"] = {"at": "2026-11-19T02:35:00+00:00", "ok": False, "msg": "HTTP 404", "errors": 3}
        store.save_json("sync.json", st)
        k = statuskarte.karte(at=self.at)
        self.assertEqual(k["gesamt"], "eingeschraenkt")
        texte = " | ".join(g["text"] for g in k["gruende"])
        for teil in ("älteren Version", "1 Quelle mit Problem beim letzten Abgleich: serebii.", "1 Quelle ruht",
                     "Platz knapp", "älter als zwei Tage"):
            self.assertIn(teil, texte)
        self.assertEqual(k["ruhe"], [{"schluessel": "smogon", "bis": "2026-11-20T12:00:00+00:00"}])
        # Fehler: Eintrag im Register, Abgleich mit Fehlern, fast kein Platz, gescheiterter Wiederherstellungstest
        fehler.notiere("serebii", "www.beispiel.invalid", "HTTP 404")
        fehler.notiere("serebii", "www.beispiel.invalid", "HTTP 404")
        st["ok"] = False
        store.save_json("sync.json", st)
        self.frei = statuskarte.FREI_FEHLER - 1
        store.save_json(wiederherstellung.DATEI, {"zeit": "2026-11-01T03:00:00+00:00", "ok": False, "text": "beschädigt"})
        k = statuskarte.karte(at=self.at)
        self.assertEqual(k["gesamt"], "fehler")
        stufen = [g["stufe"] for g in k["gruende"]]
        self.assertEqual(stufen, sorted(stufen, key=lambda s: -statuskarte._RANG[s]))      # die schlimmsten zuerst
        self.assertEqual(stufen.count("fehler"), 4)
        self.assertNotIn("Platz knapp", " ".join(g["text"] for g in k["gruende"]))     # nur die schlimmere Stufe zum Platz
        (e,) = k["fehler"]["eintraege"]
        self.assertEqual((e["quelle"], e["art"], e["anzahl"]), ("serebii", "HTTP 404", 2))
        self.assertEqual(set(e), {"zuletzt", "quelle", "art", "anzahl"})                # ohne Text und Stelle
        # unterbrochener Lauf zählt als Einschränkung, nicht als Fehler
        st.update(ok=None, laeuft=True)
        store.save_json("sync.json", st)
        self.assertIn("unterbrochen", " ".join(g["text"] for g in statuskarte.karte(at=self.at)["gruende"]))
        self.assertEqual([g for g in statuskarte.karte(at=self.at)["gruende"] if "endete mit Fehlern" in g["text"]], [])

    def test_platz_nicht_lesbar(self):
        def kaputt(p):
            raise OSError("nicht lesbar")
        with mock.patch.object(statuskarte.shutil, "disk_usage", kaputt):
            k = statuskarte.karte(at=self.at)
        self.assertIsNone(k["speicher"]["frei"])
        self.assertEqual(k["gesamt"], "fehler")                # im Fehlerregister, also sichtbar
        self.assertEqual(k["fehler"]["anzahl"], 1)


class Auswahl(unittest.TestCase):
    """0.99.109: die Faustregel der Auswahlhilfe (docs/formeln.md)."""

    def test_duell(self):
        from app import auswahl
        self.assertEqual([auswahl.treffer(p) for p in (0, 100, 99.9, 50, 17, 16.6)], [None, 1, 2, 2, 6, None])
        self.assertEqual([auswahl.duell(*x) for x in ((2, 2, 1), (1, 3, -1), (2, 2, 0), (None, None, 1), (3, 1, -1), (1, None, 1))],
                         [0.25, 0.5, 0.0, 0.0, -0.833, 0.929])
        for a in (None, 1, 2, 3, 6):                     # von der anderen Seite gesehen dreht sich nur das Vorzeichen
            for b in (None, 1, 2, 5):
                self.assertEqual(auswahl.duell(a, b, 1), -auswahl.duell(b, a, -1))

    def test_waehle(self):
        from app import auswahl
        werte = [[1, -1, -1], [-1, 1, -1], [-1, -1, 1], [0.1, 0.1, 0.1]]
        v = auswahl.waehle(werte, 3)
        self.assertEqual((v[0]["slots"], v[0]["antworten"], v[0]["offen"]), ([0, 1, 3], [0, 1, 3], []))
        self.assertEqual(auswahl.waehle(werte, 3, mega={0, 1})[0]["slots"], [0, 2, 3])                   # nur eine Mega-Entwicklung je Kampf
        self.assertEqual(len(auswahl.waehle(werte, 3, mega={0, 1, 2, 3})), 3)                            # geht es nicht anders, dann doch
        self.assertEqual(auswahl.waehle([[1.0], [1.0], [1.0]], 3)[0]["wertung"], 100)
        self.assertEqual(auswahl.waehle([[-1.0], [-1.0]], 3), [{"slots": [0, 1], "wertung": 0, "antworten": [0], "offen": [0]}])
        self.assertEqual((auswahl.waehle([], 3), auswahl.waehle([[]], 3)), ([], []))


    def test_bewerte(self):
        from app import auswahl
        werte = [[1, -1, -1], [-1, 1, -1], [-1, -1, 1], [0.1, 0.1, 0.1]]
        for v in auswahl.waehle(werte, 3, n=9):          # die eigene Wahl zählt genau wie ein Vorschlag
            self.assertEqual({k: x for k, x in auswahl.bewerte(werte, v["slots"]).items() if k != "_s"}, v)

    def test_fisher(self):
        from app import auswahl
        self.assertAlmostEqual(auswahl.fisher(3, 4, 1, 4), 17 / 70)                 # Fishers Teeprobe
        self.assertAlmostEqual(auswahl.fisher(4, 4, 0, 4), 1 / 70)
        self.assertAlmostEqual(auswahl.fisher(0, 4, 4, 4), 1.0)
        self.assertEqual((auswahl.fisher(0, 5, 0, 5), auswahl.fisher(5, 5, 0, 0)), (1.0, 1.0))

    def test_pruefe(self):
        from app import auswahl
        def urteil(oben, unten, n=15):
            return auswahl.pruefe([(70, i < oben, True) for i in range(n)] + [(50, i < unten, False) for i in range(n)])
        r = urteil(11, 6)
        self.assertEqual(r, {"kaempfe": 30, "noetig": 30, "grenze": 50, "oben": {"kaempfe": 15, "siege": 11}, "unten": {"kaempfe": 15, "siege": 6},
                             "gefolgt": {"kaempfe": 15, "siege": 11}, "anders": {"kaempfe": 15, "siege": 6}, "urteil": "hilft"})
        self.assertEqual([urteil(*x)["urteil"] for x in ((10, 7), (6, 11), (15, 0), (8, 8))], ["offen", "schadet", "hilft", "offen"])
        self.assertEqual(urteil(14, 0, 14)["urteil"], "wenig")                                          # 28 Kämpfe, noch so deutlich
        self.assertEqual(auswahl.pruefe([(60, True, True)] * 30)["urteil"], "offen")                    # immer dieselbe Wertung: kein Vergleich
        self.assertIsNone(auswahl.pruefe([]))


class Regelwerke(TempData):
    """0.99.108: Regelwerke und Saisons aus extra/regelwerke.json, mit festen Zeitpunkten statt der Uhr."""
    AT = staticmethod(lambda t: datetime.fromisoformat(t + "+00:00"))

    def test_tabelle(self):
        d = regelwerk.tabelle()
        self.assertEqual(regelwerk.pruefe(d), [])
        self.assertEqual({k for k in d if not spiele.profil(k)["kampf"]}, set())
        kaputt = json.loads(json.dumps(d))
        kaputt["champions"]["saisons"][3]["bis"] = "2026-08-04"
        kaputt["champions"]["regelwerke"][0]["bis"] = "2026-01-01"
        self.assertEqual(len(regelwerk.pruefe(kaputt)), 3)

    def test_stand(self):
        s = regelwerk.stand("champions", self.AT("2026-12-29T05:00:00"))
        self.assertEqual((s["name"], s["bis"], s["tage"], s["abgelaufen"], s["saison"]["name"], s["saison"]["bis"]), ("M-D", "2027-03-03", 63, False, "M-9", "2027-01-06"))
        wechsel = [regelwerk.stand("champions", self.AT(t))["name"] for t in ("2026-12-02T01:59:59", "2026-12-02T02:00:00")]
        self.assertEqual(wechsel, ["M-C", "M-D"])
        spaet = regelwerk.stand("champions", self.AT("2030-01-01T00:00:00"))
        self.assertEqual((spaet["abgelaufen"], spaet["tage"], spaet["saison"]["angenommen"], spaet["saison"]["bis"]), (True, 0, True, ""))
        self.assertIsNone(regelwerk.stand("emerald"))

    def test_saison_eines_kampfs(self):
        von = regelwerk.saison_von
        self.assertEqual([von("champions", t) for t in ("2026-04-08T01:59:00+00:00", "2026-04-08T04:00:00+02:00", "2027-01-06T02:00:00+00:00", "", None, "2026-12-29")],
                         ["", "M-1", "M-10", "", "", "M-9"])
        self.assertEqual(von("emerald", "2026-12-29T00:00:00+00:00"), "")

    def test_regelwerk_der_statistik(self):
        self.assertEqual([regelwerk.aus_format(f) for f in ("gen9championsbssregmc", "gen9championsvgc2026regmd", "gen9championsvgc2026regmcbo3", "gen9championsou", "gen9vgc2026regi", None)],
                         ["M-C", "M-D", "M-C", "", "", ""])

    def test_hinweise(self):
        h = lambda t, *f: [k for k, _ in regelwerk.hinweise(f, self.AT(t))]
        self.assertEqual(h("2026-12-29T00:00:00", "gen9championsbssregmc", "gen9championsvgc2026regmd", None), [])
        self.assertEqual(h("2027-01-20T00:00:00"), [])                                       # eine Saison weiter: noch angenommen
        self.assertEqual(h("2027-02-20T00:00:00"), ["saison:champions:M-10"])
        self.assertEqual(h("2027-03-03T02:00:00"), ["regelwerk:champions:M-D"])
        self.assertEqual(h("2026-12-29T00:00:00", "gen9championsbssregme"), ["regelwerk:champions:M-D"])
        store.save_json("smogon.json", {"format": "gen9championsvgc2026regme"})
        with mock.patch.object(regelwerk, "_jetzt", lambda: self.AT("2026-12-29T00:00:00")):
            self.assertEqual([x[0] for x in waechter.schnappschuss()["regelwerke"]], ["regelwerk:champions:M-D"])
        self.assertEqual(list(dict(waechter.vergleichen({}, {"regelwerke": [["a", "b"]]}))), ["a"])


class Waechter(TempData):
    """0.99.28: Der Wächter vergleicht nach jedem Abgleich, was die Quellen liefern, mit dem vorigen Stand und meldet
    nötige Anpassungen in der Statuskarte, bis sie als erledigt markiert sind."""
    ALT = {"spiele_ohne_profil": [], "arten_max": 1025, "formen": 1350, "go_attacken": ["A", "B"], "go_ohne_name": [],
           "go_arten": 900, "go_formen": 1200, "go_ligen": {"1500": 1157, "2500": 853, "10000": 410}}

    def test_vergleichen(self):
        neu = dict(self.ALT, spiele_ohne_profil=["winds-waves"], arten_max=1030, go_attacken=["A", "B", "C"],
                   go_ohne_name=["C"], go_arten=905, formen=1000, go_ligen={"1500": 1160, "2500": 853})
        hinweise = dict(waechter.vergleichen(self.ALT, neu))
        self.assertEqual(sorted(hinweise), ["arten:1030", "goarten:905", "goatt:C", "goliga:10000", "goname:C", "spiel:winds-waves",
                                            "weniger:formen:1000"])
        self.assertIn("app/spiele.py", hinweise["spiel:winds-waves"])
        self.assertIn("#1030 (vorher #1025)", hinweise["arten:1030"])
        # ohne vorigen Stand nur, was für sich gilt; gleicher Stand: nichts
        self.assertEqual([k for k, _ in waechter.vergleichen({}, neu)], ["spiel:winds-waves", "goname:C"])
        self.assertEqual(waechter.vergleichen(self.ALT, dict(self.ALT)), [])
        # ein kleiner Rückgang (unter 10 %) ist kein Befund
        self.assertEqual(waechter.vergleichen(self.ALT, dict(self.ALT, formen=1300)), [])

    def test_pruefen_und_erledigen(self):
        at = datetime(2026, 12, 8, 7, 0, tzinfo=timezone.utc)
        store.save_json(waechter.DATEI, {"stand": self.ALT})
        neu = dict(self.ALT, arten_max=1030)
        with mock.patch.object(waechter, "schnappschuss", lambda at=None: neu):
            self.assertEqual(waechter.pruefen(at), 1)
            self.assertEqual(waechter.pruefen(at), 0)                    # derselbe Befund nur einmal
        self.assertEqual([h["schluessel"] for h in waechter.offen()], ["arten:1030"])
        self.assertEqual(store.load_json(waechter.DATEI, {})["stand"], neu)
        karte = statuskarte.karte(at)
        self.assertEqual(karte["waechter"][0]["schluessel"], "arten:1030")
        self.assertTrue(any(g["text"].startswith("Anpassung nötig: 1 Hinweis") for g in karte["gruende"]))
        self.assertEqual(waechter.erledigen({"schluessel": "arten:1030"}), {"hinweise": []})
        self.assertEqual(statuskarte.karte(at)["waechter"], [])
        with mock.patch.object(waechter, "schnappschuss", lambda at=None: dict(neu, arten_max=1031)):
            waechter.pruefen(at)
        self.assertEqual(len(waechter.offen()), 1)
        self.assertEqual(waechter.erledigen({"alle": True}), {"hinweise": []})


class PokeTools(TempData):
    """0.99.29: Pokopia-Karten von PokeTools (Next.js-Seite mit Gebieten und Punkten, ein Bild je Gebiet; erfundene Daten)."""
    DATEN = {"regions": [{"slug": "erfund-strand", "title": "Erfund Strand", "w": 400, "h": 200},
                         {"slug": "böse/../x", "title": "Böse", "w": 10, "h": 10},
                         {"slug": "erfund-insel", "title": "Erfund Insel", "w": 300, "h": 300}],
             "pins": [{"id": 1, "region": "erfund-strand", "category": "Workbench", "group": "Locations", "title": "Workbench",
                       "description": "", "x": 0.5, "y": 0.5, "href": "/x"},
                      {"id": 2, "region": "erfund-strand", "category": "Pokémon Center", "group": "Locations",
                       "title": "Erfund Center", "description": "**Repair Cost:**\n- Brick x10\n\n**Time to Complete:** 1 Day",
                       "x": 0.1, "y": 0.9, "href": None},
                      {"id": 3, "region": "erfund-strand", "category": "Erfundenes", "group": "Items", "title": "Erfundenes Ding",
                       "description": "", "x": 0.2, "y": 0.2, "href": None},
                      {"id": 4, "region": "erfund-strand", "category": "Misc", "group": "Items", "title": "Außerhalb",
                       "description": "", "x": 1.5, "y": 0.2, "href": None},
                      {"id": 5, "region": "erfund-insel", "category": "Recipe", "group": "Collectibles", "title": "Erfund Rezept",
                       "description": "", "x": 0.3, "y": 0.3, "href": None}],
             "categories": []}

    def seite(self):
        flight = '1:["$","div",null,' + json.dumps(self.DATEN) + "]"
        mitte = len(flight) // 2
        push = lambda t: "<script>self.__next_f.push(" + json.dumps([1, t]) + ")</script>"
        return "<html><script>self.__next_f.push([0])</script>" + push(flight[:mitte]) + push(flight[mitte:]) + "</html>"

    @staticmethod
    def webp(w, h):
        return b"RIFF" + bytes(4) + b"WEBPVP8X" + bytes(8) + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little") + b"erfunden"

    def test_lesen(self):
        from app import poketools
        d = poketools.extract(self.seite())
        self.assertEqual(d["pins"][0]["title"], "Workbench")
        self.assertIsNone(poketools.extract("<html>keine Karte</html>"))
        self.assertEqual([r[0] for r in poketools.regions(d)], ["erfund-strand", "erfund-insel"])
        self.assertIsNone(poketools.bild_url("../x"))
        m = poketools.parse(d, "erfund-strand", 400, 200, titel="Erfund Strand")
        self.assertEqual((m["slug"], m["titel"], m["bilder"]), ("pt-erfund-strand", "Erfund Strand (PokeTools)",
                                                                [[0, 0, 0, 400, 200, "pt/erfund-strand.webp"]]))
        self.assertEqual([o[4] for o in m["orte"]], ["Workbench", "Erfund Center", "Erfundenes Ding"])    # außerhalb fällt weg
        self.assertEqual(m["orte"][1][5], "**Reparaturkosten:**\n- Brick ×10\n\n**Dauer:** 1 Tag")
        self.assertEqual([(g["titel"], [k["titel"] for k in g["kategorien"]]) for g in m["gruppen"]],
                         [("Orte", ["Werkbank", "Pokémon-Center"]), ("Items", ["Erfundenes"])])
        self.assertEqual(poketools.parse(d, "erfund-insel", 300, 300)["orte"][0][0], poketools.ID0 + 10_000)
        self.assertIsNone(poketools.parse(d, "fehlt", 300, 300))

    def test_abgleich(self):
        from app import poketools
        seite, bilder = self.seite(), {"erfund-strand": self.webp(400, 200), "erfund-insel": self.webp(300, 300)}
        abrufe = []

        def fake(self_, u, raw=False, absent=(), data=None):
            abrufe.append(u)
            if u == poketools.PAGE:
                return seite
            return next((b for s, b in bilder.items() if u == poketools.bild_url(s)), None)
        with mock.patch.object(abruf._Source, "get", fake):
            abruf._poketools(lambda *a: None)
            n = len(abrufe)
            abruf._poketools(lambda *a: None)
        self.assertEqual(len(abrufe) - n, 1)                 # beim zweiten Mal nur die Seite, die Bilder liegen schon da
        karten = abruf.mg_maps("pokopia")["karten"]
        self.assertEqual([k["slug"] for k in karten], ["pt-erfund-strand", "pt-erfund-insel"])
        with open(abruf.mg_image("pokopia", "pt-erfund-insel", 0), "rb") as fh:
            self.assertEqual(fh.read(), bilder["erfund-insel"])


class GoFaehigkeit(unittest.TestCase):
    """0.99.31: GO-Attacken, die in den Hauptspielen eine Fähigkeit sind (Würggeschoss), heißen deutsch nach der Fähigkeit
    und der Art; der Wächter meldet sie nicht mehr als Attacke ohne Namen (erfundene Namen)."""
    def test_name(self):
        from app import pokemongo
        con = sqlite3.connect(":memory:")
        con.executescript("CREATE TABLE abilities (id INTEGER, identifier TEXT); CREATE TABLE ability_names (ability_id INTEGER, "
                          "local_language_id INTEGER, name TEXT); CREATE TABLE pokemon_species_names (pokemon_species_id INTEGER, "
                          "local_language_id INTEGER, name TEXT, genus TEXT);"
                          "INSERT INTO abilities VALUES (1, 'gulp-missile'); INSERT INTO ability_names VALUES (1, 6, 'Erfundgeschoss'), (1, 9, 'Made Up');"
                          "INSERT INTO pokemon_species_names VALUES (846, 6, 'Erfundhecht', '')")
        self.assertEqual(importer.go_faehigkeit_name(con, "GULP_MISSILE_ARROKUDA", "Gulp Missile (Arrokuda)"), "Erfundgeschoss (Erfundhecht)")
        self.assertEqual(importer.go_faehigkeit_name(con, "GULP_MISSILE_PIKACHU", "Gulp Missile (Pikachu)"), "Gulp Missile (Pikachu)")
        self.assertEqual(importer.go_faehigkeit_name(con, "REMPLER_FAST", "Tackle"), "Tackle")
        self.assertIn("GULP_MISSILE_PIKACHU", pokemongo.FAEHIGKEIT)


class StatuskarteHttp(HttpTest):
    """0.66.0: /api/statuskarte antwortet auch ohne Spieldaten."""

    def test_antwort(self):
        k = self.json("/api/statuskarte")
        self.assertIn(k["gesamt"], ("ok", "eingeschraenkt", "fehler"))
        self.assertTrue(k["gruende"])
        self.assertEqual(k["version"]["anwendung"], sources.VERSION)


class Gesund(HttpTest):
    """0.99.114: /healthz (HEALTHCHECK des Containers) wird rot, wenn das Programm nicht mehr arbeitet, und nennt den Grund."""

    def dienst(self, name, laeuft=True):
        halt = threading.Event()
        t = threading.Thread(target=halt.wait, name=name, daemon=True)
        t.start()
        self.addCleanup(halt.set)
        if not laeuft:
            halt.set()
            t.join()
        return t

    def test_antwort(self):
        self.assertEqual(self.json("/healthz"), {"ok": True, "why": "", "version": sources.VERSION})
        dienste = [self.dienst("Benachrichtigungen"), self.dienst("Abgleich und Sicherung", laeuft=False)]
        with mock.patch.object(statuskarte, "dienste", dienste[:1]):
            self.assertEqual(statuskarte.gesund(), (True, ""))
        with mock.patch.object(statuskarte, "dienste", dienste):
            self.assertEqual(self.json("/healthz", status=503),
                             {"ok": False, "why": "Dienst läuft nicht mehr: Abgleich und Sicherung", "version": sources.VERSION})

    def test_datenordner(self):
        rot = (False, "Datenordner nicht beschreibbar")
        with mock.patch.object(store, "DATA_DIR", os.path.join(self.dir, "fehlt")):
            self.assertEqual(statuskarte.gesund(), rot)
        with mock.patch.object(statuskarte.os, "access", return_value=False):       # nachgestellt: root darf immer schreiben
            self.assertEqual(statuskarte.gesund(), rot)

    def test_kein_neustart_fuer_stoerungen(self):
        """Ein gescheiterter Abgleich und wenig Platz stehen auf der Statuskarte; der Container bleibt gesund."""
        store.save_json("sync.json", {"ok": False, "started": "2026-11-19T02:30:00+00:00", "finished": "2026-11-19T02:40:00+00:00"})
        with mock.patch.object(statuskarte.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(100, 99, 1)):
            self.assertEqual(self.json("/api/statuskarte")["gesamt"], "fehler")
            self.assertTrue(self.json("/healthz")["ok"])

    def test_alle_dienste_eingetragen(self):
        halt = threading.Event()
        self.addCleanup(halt.set)
        for auto, namen in (("1", ["Karten vorbereiten", "Benachrichtigungen", "Abgleich und Sicherung"]),
                            ("0", ["Karten vorbereiten", "Benachrichtigungen"])):
            with mock.patch.object(statuskarte, "dienste", []), mock.patch.dict(os.environ, AUTO_SYNC=auto), \
                    mock.patch.object(server, "_warm_loop", halt.wait), mock.patch.object(server.melden, "schleife", halt.wait), \
                    im_paket(abruf, "scheduler", halt.wait):
                server.dienste_starten()
                self.assertEqual([t.name for t in statuskarte.dienste], namen)
                self.assertEqual(statuskarte.gesund(), (True, ""))

    def test_port_an_einer_stelle(self):
        wurzel = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(wurzel, "Dockerfile"), encoding="utf-8") as f:
            docker = f.read()
        with open(os.path.join(wurzel, "docker-compose.yml"), encoding="utf-8") as f:
            stack = f.read()
        port = re.search(r"\bPORT=(\d+)", docker).group(1)
        self.assertIn('"http://127.0.0.1:${PORT}/healthz"', docker)
        self.assertEqual(re.findall(r'"(\d+):(\d+)"', stack), [(port, port)])
        self.assertNotIn("healthcheck", stack)


class NtfyAttrappe:
    """Ein nachgebautes ntfy auf 127.0.0.1: merkt sich jede Nachricht, antwortet mit `status`."""

    def __init__(self, test):
        self.post, self.status, self.ziel = [], 200, ""
        attrappe = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                rumpf = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                attrappe.post.append((dict(self.headers), rumpf))
                self.send_response(attrappe.status)
                if attrappe.ziel:
                    self.send_header("Location", attrappe.ziel)
                self.end_headers()
                self.wfile.write(json.dumps({"event": "message"}).encode())

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        test.addCleanup(srv.server_close)
        test.addCleanup(srv.shutdown)
        self.adresse = f"http://127.0.0.1:{srv.server_address[1]}"

    def texte(self):
        """Die Texte seit dem letzten Aufruf."""
        out, self.post = [r["message"] for _, r in self.post], []
        return out


SCHLUESSEL = "tk_" + "probe" * 2


class Melden(Statuskarte):
    """0.99.102: Störungen gehen einmal an ntfy, gegen ein nachgebautes ntfy geprüft. Erbt den Datenordner der Statuskarte."""

    def setUp(self):
        super().setUp()
        self._alles_gut()
        self.ntfy = NtfyAttrappe(self)
        melden.einstellen({"an": True, "server": self.ntfy.adresse + "/", "kanal": "pokedex", "token": SCHLUESSEL,
                           "adresse": "http://pokedex.example", "zone": "Europe/Berlin"})

    def _alles_gut(self):
        if not os.path.isfile(db.pokeapi_path()):           # die geerbten Tests rufen es selbst noch einmal
            super()._alles_gut()

    # die Tests der Statuskarte laufen in ihrer eigenen Klasse
    test_ohne_daten_eingeschraenkt = test_alles_in_ordnung = test_stufen = test_platz_nicht_lesbar = None

    def runde(self, **zeit):
        with contextlib.redirect_stdout(io.StringIO()):
            melden.runde(self.at + timedelta(**zeit))
        return self.ntfy.texte()

    def stand(self, **werte):
        store.save_json("sync.json", {**store.load_json("sync.json", {}), **werte})

    def eigener_fehler(self, quelle="server", wo="/api/pokemon/N", art="KeyError", tage=1):
        """Ein Fehler im Register, zuletzt vor kurzem und zuerst vor `tage` Tagen."""
        fehler.notiere(quelle, wo, art)
        e = next(v for v in fehler._reg["liste"].values() if (v["quelle"], v["wo"], v["art"]) == (quelle, wo, art))
        e["erst"] = (datetime.fromisoformat(e["zuletzt"]) - timedelta(days=tage)).isoformat()

    def iso(self, **zeit):
        return (self.at - timedelta(**zeit)).isoformat()

    def test_einmal_je_stoerung(self):
        self.assertEqual(self.runde(), [])
        self.stand(ok=False, offen_seit=self.iso(days=2))
        self.frei = melden.PLATZ - 1
        with contextlib.redirect_stdout(io.StringIO()):
            melden.runde(self.at)
        ((kopf, r),) = self.ntfy.post
        self.assertEqual((kopf["Authorization"], kopf["User-Agent"]), (f"Bearer {SCHLUESSEL}", f"Pokedex/{sources.VERSION}"))
        self.assertEqual((r["topic"], r["title"], r["priority"], r["click"]), ("pokedex", "Pokédex: Störung", 4, "http://pokedex.example/#einstellungen"))
        self.assertEqual(r["message"], "Speicher: nur noch 1023 MB frei\nAbgleich: seit zwei Tagen kein gelungener, obwohl einer fällig ist")
        self.ntfy.texte()
        self.assertEqual(self.runde(), [])                                 # steht noch an: nicht noch einmal
        self.frei = melden.PLATZ + 1                                       # an der Grenze hin und her: still
        self.assertEqual(self.runde(), [])
        self.frei = melden.PLATZ - 1
        self.assertEqual(self.runde(), [])
        self.frei = abruf.FREI_KNAPP                                       # wieder frei, dann erneut knapp
        self.assertEqual(self.runde(), [])
        self.frei = melden.PLATZ - 1
        self.assertEqual(len(self.runde()), 1)

    def test_schwellen(self):
        """0.99.105: Was die Statuskarte schon zeigt, aber noch keine Nachricht wert ist."""
        melden.einstellen({"nacht": False})
        self.frei = melden.PLATZ
        self.stand(ok=False, offen_seit=self.iso(days=1, hours=23), sources={
            "serebii": {"at": self.iso(hours=1), "ok": False, "msg": "gesperrt"}})
        fehler.notiere("server", "/api/pokemon/N", "KeyError")              # einmal: noch nichts
        self.eigener_fehler("serebii", "www.beispiel.invalid", "HTTP 404", tage=30)     # eine einzelne Seite fehlt
        self.assertEqual(statuskarte.karte(at=self.at)["gesamt"], "fehler")
        self.assertEqual(self.runde(), [])
        self.assertEqual(self.runde(days=2, hours=17), ["Abgleich: seit zwei Tagen kein gelungener, obwohl einer fällig ist"])     # Sicherung: 2 Tage 23 Stunden
        self.assertEqual(self.runde(days=2, hours=19), ["Sicherung: die letzte ist älter als drei Tage"])

    def test_abgleich_steht(self):
        abruf.save_settings({"tage": 7, "uhr": "02:30"})
        fall = lambda **zeit: abruf.steht(self.at + timedelta(**zeit))      # gelungen am 19.11. 02:30, fällig am 26.11., jetzt 19.11. 12:00
        self.assertFalse(fall(days=8, hours=14))
        self.assertTrue(fall(days=8, hours=15))                             # 28.11. 03:00: Es startete kein Lauf mehr
        self.stand(ok=None, laeuft=True, offen_seit=self.iso(days=-7))      # ein Lauf ist unterwegs, auch nach langer Pause des Servers
        self.assertFalse(fall(days=8, hours=15))
        self.assertTrue(fall(days=9))                                       # er kommt nie an
        abruf.save_settings({"auto": False})
        self.assertFalse(fall(days=9))

    def test_quelle_verstummt(self):
        """Früher geliefert, seit einer Woche nichts, bei Versuchen an mindestens zwei Tagen."""
        r = {}
        def versuch(ok, **zeit):
            r.update(serebii=abruf._verlauf(r.get("serebii"), {"at": (self.at + timedelta(**zeit)).isoformat(), "ok": ok}))
            self.stand(sources=r)
            return abruf.verstummt(self.at + timedelta(**zeit))
        self.assertEqual(versuch(False, days=0), [])
        self.assertEqual(versuch(False, days=14), [])                       # lieferte noch nie
        self.assertEqual(versuch(True, days=15), [])
        self.assertEqual(versuch(False, days=22), [])                       # der erste Fehlschlag
        self.assertEqual(versuch(False, days=22, hours=1), [])              # gleich noch einmal von Hand
        self.assertEqual(versuch(False, days=29), ["serebii"])
        self.assertEqual(self.runde(days=29)[0].split("\n")[-1], f"{abruf.NAMES['serebii']}: liefert seit einer Woche nichts mehr")
        self.assertEqual(versuch(True, days=30), [])
        # ein Eintrag von vor 0.99.105 (ohne Verlauf): Er lieferte zuletzt, als er gelang
        self.assertEqual(abruf._verlauf({"at": "a", "ok": True}, {"at": "b", "ok": False}), {"at": "b", "ok": False, "ok_at": "a", "fehl_seit": "b"})

    def test_eigene_fehler(self):
        self.eigener_fehler()
        self.eigener_fehler("pokewiki", "Challenges Pokopia", "ValueError")     # ein Leser versteht seine Seite nicht mehr
        (text,) = self.runde()
        self.assertEqual(sorted(text.split("\n")), [f"{abruf.NAMES['pokewiki']}: ValueError (Challenges Pokopia)", "Server: KeyError (/api/pokemon/N)"])
        fehler.notiere("server", "/api/pokemon/N", "KeyError")              # derselbe Fehler, nur öfter
        self.assertEqual(self.runde(), [])
        for i in range(melden.ZEILEN + 2):
            self.eigener_fehler("abfrage", f"stelle{i}")
        (text,) = self.runde()
        self.assertEqual((len(text.split("\n")), text.split("\n")[-1]), (melden.ZEILEN + 1, "und 2 weitere"))
        fehler.leeren()
        self.assertEqual(self.runde(), [])
        self.eigener_fehler()                                               # nach dem Leeren wieder neu
        self.assertEqual(self.runde(), ["Server: KeyError (/api/pokemon/N)"])

    def test_je_art_ein_haken(self):
        """0.99.104: Jede Störung hängt an genau einem Haken; wieder eingeschaltet meldet sich, was noch ansteht."""
        self.stand(ok=False, offen_seit=self.iso(days=2), sources={
            "serebii": {"at": self.iso(hours=1), "ok": False, "ok_at": self.iso(days=8), "fehl_seit": self.iso(days=3)}})
        self.frei = 0
        shutil.rmtree(os.path.join(db.data_dir(), "sicherung"))
        store.save_json(wiederherstellung.DATEI, {"zeit": "2026-11-01T03:00:00+00:00", "ok": False, "text": "beschädigt"})
        self.eigener_fehler()
        teile = {"sicherung": ("Sicherung: Es gibt", "Sicherung: Der letzte"), "speicher": ("Speicher",), "abgleich": ("Abgleich",),
                 "quellen": ("Serebii",), "fehler": ("Server: KeyError",)}
        self.assertEqual(set(teile), set(melden.ARTEN))
        for art in melden.ARTEN:                                            # nacheinander jede allein an: nur ihre Zeilen, die alten nicht noch einmal
            melden.einstellen({k: k == art for k in melden.ARTEN})
            (text,) = self.runde()
            zeilen = text.split("\n")
            self.assertEqual(len(zeilen), len(teile[art]), text)
            for anfang in teile[art]:
                self.assertTrue(any(z.startswith(anfang) for z in zeilen), text)
        melden.einstellen(dict.fromkeys(melden.ARTEN, True))
        self.assertEqual(self.runde(), [])
        with self.assertRaises(ValueError):
            melden.einstellen(dict.fromkeys(melden.ARTEN, False))

    def test_platte_voll(self):
        """0.99.104: Lässt sich der Stand nicht speichern, kommt dieselbe Meldung nicht jede Runde wieder."""
        self.addCleanup(melden._nur_hier.clear)
        self.frei = 0
        with mock.patch.object(store, "save_json", side_effect=OSError(28, "voll")), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(len(self.runde()), 1)
            self.assertEqual(self.runde(), [])
        self.assertIsNone(melden.zeigen()["letzte"]["fehler"])
        melden.einstellen({"nacht": True})                                  # wieder Platz: der Stand kommt mit auf die Platte
        self.assertEqual(melden._nur_hier, {})
        self.assertEqual(self.runde(), [])

    def test_nachtruhe(self):
        self.frei = 0
        self.assertEqual(self.runde(hours=9), [])                           # 12 + 9 Uhr UTC = 22 Uhr in Berlin (Winterzeit)
        self.assertEqual(self.runde(hours=18), [])                          # 7 Uhr
        self.assertEqual(len(self.runde(hours=19)), 1)                      # 8 Uhr
        self.frei = 100 * self.GIB
        self.runde(hours=19)
        self.frei = 0
        melden.einstellen({"nacht": False})
        self.assertEqual(len(self.runde(hours=9)), 1)

    def test_nicht_angekommen(self):
        """Gilt nicht als gemeldet, steht in den Einstellungen und nicht im Fehlerregister; das Token folgt keiner Weiterleitung."""
        self.frei = 0
        for status, teil in ((403, "Token"), (429, "bremst"), (500, "Fehler 500"), (307, "leitet weiter")):
            self.ntfy.status, self.ntfy.ziel = status, self.ntfy.adresse + "/woanders" if status == 307 else ""
            self.assertEqual(len(self.runde()), 1)                          # genau ein Versuch
            self.assertIn(teil, melden.zeigen()["letzte"]["fehler"])
        self.assertEqual(fehler.liste(), [])
        self.ntfy.status, self.ntfy.ziel = 200, ""
        self.assertEqual(len(self.runde()), 1)
        self.assertIsNone(melden.zeigen()["letzte"]["fehler"])
        self.assertEqual(self.runde(), [])

    def test_aus(self):
        melden.einstellen({"an": False})
        self.frei = 0
        self.assertEqual(self.runde(), [])


class MeldenHttp(HttpMitDaten):
    """0.99.102: Benachrichtigungen einstellen und testen; das Token verlässt den Server nicht."""

    def test_einstellen(self):
        self.assertEqual(self.json("/api/melden"), {"an": False, **dict.fromkeys(melden.ARTEN, True), "nacht": True, "server": "", "kanal": "", "adresse": "",
                                                    "letzte": None, "token": False, "eigen": False, "gemeinsam": False})
        self.json("/api/melden/test", {}, status=400)
        for falsch in ({"an": True}, {"an": 1}, {"server": "ntfy.example"}, {"server": "ftp://ntfy.example"}, {"server": "http://ich:du@ntfy.example"},
                       {"kanal": "mit Leerzeichen"}, {"token": "falsch"}, {"zone": "Nirgendwo/Ort"}, {"zone": "../../etc"}):
            self.json("/api/melden/einstellen", falsch, status=400)
        self.assertFalse(os.path.exists(os.path.join(self.dir, melden.DATEI)))
        n = NtfyAttrappe(self)
        r = self.json("/api/melden/einstellen", {"an": True, "server": n.adresse, "kanal": "pokedex", "token": SCHLUESSEL, "zone": "Europe/Berlin"})
        self.assertEqual((r["an"], r["token"]), (True, True))
        self.json("/api/melden/einstellen", {"token": "", "nacht": False})  # leeres Feld: das Token bleibt
        self.assertIsNone(self.json("/api/melden/test", {})["letzte"]["fehler"])
        self.assertEqual(n.post[0][0]["Authorization"], f"Bearer {SCHLUESSEL}")
        self.assertNotIn(SCHLUESSEL, self.get("/api/melden")[2].decode())
        with zipfile.ZipFile(io.BytesIO(self.get("/api/spieldaten")[2])) as z:
            self.assertFalse([f for f in z.namelist() if SCHLUESSEL.encode() in z.read(f)])
        self.assertNotIn(SCHLUESSEL.encode(), self.get("/api/export")[2])
        self.assertFalse(self.json("/api/melden/einstellen", {"token_weg": True})["token"])
        n.status = 403
        self.assertIn("Token", self.json("/api/melden/test", {}, status=400)["error"])


@unittest.skipUnless(zugang.fcntl, "braucht fcntl (Linux, macOS)")
class MeldenGemeinsam(HttpMitDaten):
    """0.99.116: Adresse und Token von ntfy einmal für alle Tools, im Ordner der gemeinsamen Geräteliste."""
    A, B = {"server": "http://ntfy.example", "token": "tk_a"}, {"server": "http://andere.example", "token": "tk_b"}

    def setUp(self):
        super().setUp()
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        vorher = dict(zugang._gem)
        self.addCleanup(lambda: zugang._gem.update(vorher))

    def start(self, ordner=None):
        """Neustart des Dienstes, mit oder ohne ("") eingehängten Ordner."""
        with mock.patch.dict(os.environ, {"GERAETE_DIR": self.ordner if ordner is None else ordner}), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            zugang.start_text()
            melden.beim_start()

    def gilt(self):
        s = melden._lesen()
        return {k: s[k] for k in ("server", "token")}

    def da(self):
        return ntfy.zugang_lesen(self.ordner)

    def geraet(self, ausschalten=True):
        """Ein freigeschaltetes Gerät; der Gast-Modus ist danach wieder aus."""
        def ruf(**rumpf):
            code, kopf, body = self.post("/api/zugang", rumpf, **({"Cookie": cookie} if cookie else {}))
            self.assertEqual(code, 200, body)
            return kopf.get("Set-Cookie", "").split(";")[0] or cookie
        cookie = ""
        cookie = ruf(aktion="einschalten", code=zugang.startcode(), name="PC")
        return ruf(aktion="ausschalten") if ausschalten else cookie

    def stelle(self, status, cookie="", **rumpf):
        code, _, body = self.post("/api/melden/einstellen", rumpf, **({"Cookie": cookie} if cookie else {}))
        self.assertEqual(code, status, body)
        return json.loads(body)

    def test_nur_ein_freigeschaltetes_geraet(self):
        """Auch bei ausgeschaltetem Gast-Modus ändert nicht jeder Browser im Heimnetz den Zugang aller Tools."""
        self.start()
        self.assertIn("freigeschalteten Gerät", self.stelle(400, **self.A)["error"])
        self.assertEqual((self.da(), self.gilt()["server"]), (None, ""))
        pc = self.geraet()
        r = self.stelle(200, pc, an=True, kanal="pokedex", **self.A)
        self.assertEqual((r["gemeinsam"], r["eigen"], r["token"]), (True, False, True))
        self.assertEqual(self.da(), self.A)
        self.assertEqual(os.stat(os.path.join(self.ordner, ntfy.DATEI)).st_mode & 0o777, 0o600)
        for body in (self.B, {"token": "tk_c"}, {"token_weg": True}):
            self.assertIn("freigeschalteten Gerät", self.stelle(400, **body)["error"])
        # was nur den Pokédex angeht, ändert weiter jeder; die Oberfläche schickt die Adresse immer mit
        self.assertFalse(self.stelle(200, server=self.A["server"], token="", nacht=False, eigen=False)["nacht"])
        self.assertTrue(self.stelle(200, eigen=True, **self.B)["eigen"])
        self.assertEqual((self.gilt(), self.da()), (self.B, self.A))
        self.stelle(200, server=self.B["server"], eigen=False)              # Haken weg: wieder der gemeinsame
        self.assertEqual((self.gilt(), self.da()), (self.A, self.A))
        self.stelle(200, pc, **self.B)
        self.assertEqual(self.da(), self.B)

    def test_token_nicht_mit_fremder_adresse_abgreifen(self):
        self.start()
        pc = self.geraet()
        self.stelle(200, pc, **self.A)
        for body in ({"server": "http://fremd.example"}, {"server": "http://fremd.example", "eigen": True}, {"server": ""}):
            self.stelle(400, pc, **body)
        self.assertEqual((self.da(), self.gilt()), (self.A, self.A))
        self.start("")                                                      # ebenso ohne den Ordner
        self.stelle(400, server="http://fremd.example")
        self.stelle(200, server="")
        self.stelle(400, server="http://fremd.example")

    def test_vorhandener_zugang_kommt_in_den_ordner(self):
        melden.einstellen({**self.A, "kanal": "dex", "an": True})           # eingetragen, bevor es den Ordner gab
        self.start()
        self.assertEqual((self.da(), self.gilt()), (None, self.A))          # Gast-Modus aus: Jeder könnte es gewesen sein
        self.stelle(200, server=self.A["server"], nacht=False, eigen=False)
        self.assertIsNone(self.da())
        self.geraet(ausschalten=False)
        self.start()
        self.assertEqual((self.da(), self.gilt()), (self.A, self.A))
        ntfy.zugang_schreiben(self.ordner, self.B["server"], self.B["token"])       # in einem anderen Tool geändert: gilt sofort
        self.assertEqual(self.gilt(), self.B)
        self.start()
        self.start("")                                                      # Volume fehlt: die letzte Kopie
        s = melden.zeigen()
        self.assertEqual((self.gilt(), s["eigen"], s["gemeinsam"], s["kanal"], s["an"]), (self.B, False, False, "dex", True))

    def test_in_einem_anderen_tool_eingetragen(self):
        ntfy.zugang_schreiben(self.ordner, self.A["server"], self.A["token"])
        self.start()
        self.assertEqual(self.gilt(), self.A)
        self.assertNotIn("tk_a", self.get("/api/melden")[2].decode())
        self.stelle(200, an=True, kanal="pokedex")
        self.assertEqual(self.da(), self.A)

    def test_abweichender_eigener_zugang_bleibt(self):
        for neustart in (True, False):                                      # der gemeinsame war beim Start schon da oder kam erst danach
            store.save_json(melden.DATEI, {})
            if os.path.exists(os.path.join(self.ordner, ntfy.DATEI)):
                os.remove(os.path.join(self.ordner, ntfy.DATEI))
            self.start("")
            melden.einstellen(self.B)
            self.start()
            ntfy.zugang_schreiben(self.ordner, self.A["server"], self.A["token"])
            if neustart:
                self.start()
            self.assertEqual((self.gilt(), self.da(), melden.zeigen()["eigen"]), (self.B, self.A, True))
            self.stelle(200, server=self.B["server"], eigen=True, nacht=False)
            self.assertEqual((self.gilt(), self.da()), (self.B, self.A))
            self.stelle(200, server=self.B["server"], eigen=False)
            self.assertEqual(self.gilt(), self.A)

    def test_beschaedigt_oder_nicht_beschreibbar(self):
        self.start()
        pc = self.geraet()
        self.stelle(200, pc, **self.A)
        for text in ("{kaputt", "[]", '{"server": 5}', '{"server": "http://x.example", "token": "falsch"}'):
            with open(os.path.join(self.ordner, ntfy.DATEI), "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(self.gilt(), self.A, text)                     # die eigene Kopie
        self.stelle(200, pc, server=self.A["server"])                       # das nächste Speichern am Gerät stellt ihn wieder her
        self.assertEqual(self.da(), self.A)
        with mock.patch.object(ntfy, "zugang_schreiben", side_effect=OSError(30, "nur lesbar")):
            self.assertIn("nicht beschreibbar", self.stelle(400, pc, **self.B)["error"])
        self.assertEqual((self.gilt(), self.da()), (self.A, self.A))


class Wiederherstellung(TempData):
    """0.67.0: Der monatliche Wiederherstellungstest holt die jüngste Sicherung in einen temporären Ordner zurück, prüft
    sie und lässt user.db, die Sicherungen und den Datenordner unberührt."""

    def setUp(self):
        super().setUp()
        fehler._reg.update(dir=None, liste={}, gedruckt=set())
        self.at = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)

    def tearDown(self):
        fehler._reg.update(dir=None, liste={}, gedruckt=set())
        super().tearDown()

    def _eigene_daten(self):
        """Eine user.db mit erfundenen Einträgen und ihre Sicherung."""
        db.migrate()
        con = db.user()
        con.execute("INSERT INTO team (name, spiel, mitglieder, fest, gewichte, details, geaendert) VALUES (?,?,?,?,?,?,?)",
                    ("Testteam", "emerald", "[3, 5]", "[]", "{}", "{}", "2026-11-18T10:00:00+00:00"))
        con.executemany("INSERT INTO gefangen (spiel, form, seit) VALUES (?,?,?)", [("emerald", 3, "x"), ("emerald", 5, "x")])
        con.commit()
        con.close()
        return db.backup(today=datetime(2026, 11, 19).date())

    def _stand(self):
        """Inhalt und Zeit jeder Datei im Datenordner (ohne das Ergebnis des Tests)."""
        out = {}
        for ordner, _, dateien in os.walk(db.data_dir()):
            for name in dateien:
                pfad = os.path.join(ordner, name)
                if name != wiederherstellung.DATEI:
                    with open(pfad, "rb") as f:
                        out[os.path.relpath(pfad, db.data_dir())] = (f.read(), os.stat(pfad).st_mtime_ns)
        return out

    def _tmp_reste(self):
        return {n for n in os.listdir(tempfile.gettempdir()) if n.startswith("pokedex-wiederherstellung-")}

    def test_ohne_sicherung(self):
        self.assertFalse(wiederherstellung.faellig(at=self.at))
        r = wiederherstellung.pruefen(at=self.at)
        self.assertIsNone(r["ok"])
        self.assertIsNone(wiederherstellung.letzter())          # nichts gespeichert
        self.assertIsNone(statuskarte.karte(at=self.at)["wiederherstellung"])

    def test_bestanden_und_unberuehrt(self):
        self.assertEqual(self._eigene_daten(), "user-20261119.db")
        vorher, reste = self._stand(), self._tmp_reste()
        self.assertTrue(wiederherstellung.faellig(at=self.at))
        r = wiederherstellung.pruefen(at=self.at)
        self.assertEqual((r["ok"], r["datei"], r["zeit"]), (True, "user-20261119.db", "2026-11-19T12:00:00+00:00"))
        self.assertEqual(r["text"], "Wiederhergestellt und lesbar: 1 Team, 2 Gefangene.")
        self.assertGreaterEqual(r["dauer_ms"], 0)
        self.assertEqual(self._stand(), vorher)                  # user.db und Sicherung Byte für Byte und mit Zeit gleich
        self.assertEqual(self._tmp_reste(), reste)               # der temporäre Ordner ist wieder weg
        self.assertEqual(wiederherstellung.letzter(), r)
        k = statuskarte.karte(at=self.at)
        self.assertEqual(k["wiederherstellung"], r)
        self.assertNotIn("Wiederherstellungstest", " ".join(g["text"] for g in k["gruende"]))
        # monatlich: erst nach 30 Tagen wieder fällig
        self.assertFalse(wiederherstellung.faellig(at=self.at + timedelta(days=29)))
        self.assertTrue(wiederherstellung.faellig(at=self.at + timedelta(days=30)))

    def test_alte_sicherung_laedt(self):
        """Eine Sicherung aus einer frühen Version (nur team, ohne details) lädt wie user.db nach einem Update."""
        import sqlite3
        ordner = os.path.join(db.data_dir(), "sicherung")
        os.makedirs(ordner)
        alt = os.path.join(ordner, "user-20261101.db")
        con = sqlite3.connect(alt)
        con.execute("CREATE TABLE team (id INTEGER PRIMARY KEY, name TEXT NOT NULL, spiel TEXT, mitglieder TEXT NOT NULL, "
                    "fest TEXT, gewichte TEXT, geaendert TEXT)")
        con.execute("INSERT INTO team (name, mitglieder) VALUES ('Alt', '[1]')")
        con.commit()
        con.close()
        vorher = self._stand()
        r = wiederherstellung.pruefen(at=self.at)
        self.assertTrue(r["ok"], r["text"])
        self.assertEqual(r["text"], "Wiederhergestellt und lesbar: 1 Team.")
        self.assertEqual(self._stand(), vorher)                  # die alte Sicherung bekommt keine neuen Tabellen

    def test_kaputte_sicherung(self):
        self._eigene_daten()
        ordner = os.path.join(db.data_dir(), "sicherung")
        with open(os.path.join(ordner, "user-20261120.db"), "wb") as f:      # die jüngste ist keine Datenbank
            f.write(b"kein SQLite " * 100)
        r = wiederherstellung.pruefen(at=self.at)
        self.assertEqual((r["ok"], r["datei"]), (False, "user-20261120.db"))
        self.assertTrue(r["text"].startswith("Nicht wiederherstellbar:"), r["text"])
        k = statuskarte.karte(at=self.at)
        self.assertEqual(k["gesamt"], "fehler")
        self.assertIn("Wiederherstellungstest ist gescheitert", " ".join(g["text"] for g in k["gruende"]))
        self.assertEqual(fehler.liste(), [])                     # erwartetes Scheitern: im Ergebnis, nicht im Register
        # lesbare Datenbank, aber ein Team, das die Anwendung nicht lesen könnte
        os.remove(os.path.join(ordner, "user-20261120.db"))
        con = db.user()
        con.execute("UPDATE team SET mitglieder = '[3, 5'")
        con.commit()
        con.close()
        os.remove(os.path.join(ordner, "user-20261119.db"))
        db.backup(today=datetime(2026, 11, 19).date())
        r = wiederherstellung.pruefen(at=self.at)
        self.assertFalse(r["ok"])
        self.assertIn("team Zeile 1: mitglieder", r["text"])
        # ein unerwarteter Fehler (etwa kein Platz im temporären Ordner) steht zusätzlich im Fehlerregister
        with mock.patch.object(wiederherstellung.tempfile, "TemporaryDirectory", side_effect=OSError("kein Platz")):
            r = wiederherstellung.pruefen(at=self.at)
        self.assertFalse(r["ok"])
        self.assertIn("Test nicht möglich", r["text"])
        self.assertEqual([e["quelle"] for e in fehler.liste()], ["abgleich"])
        # nach einem gescheiterten Test schon am nächsten Tag wieder, nicht erst in einem Monat
        self.assertFalse(wiederherstellung.faellig(at=self.at + timedelta(hours=23)))
        self.assertTrue(wiederherstellung.faellig(at=self.at + timedelta(days=1)))

    def test_zeitplan_prueft_monatlich(self):
        self._eigene_daten()
        aufrufe, echt = [], wiederherstellung.pruefen
        with mock.patch.object(wiederherstellung, "pruefen", lambda: aufrufe.append(echt()["ok"])), \
                im_paket(abruf, "due", lambda boot=False: False), im_paket(abruf, "BOOT_WAIT_S", 0), \
                mock.patch.object(abruf.lauf.time, "sleep", side_effect=[None, StopIteration]):
            with self.assertRaises(StopIteration):
                abruf.scheduler()
        self.assertEqual(aufrufe, [True])          # zwei Runden des Zeitplans, ein Test: der nächste erst in 30 Tagen


class WiederherstellungHttp(HttpTest):
    """0.67.0: „jetzt prüfen“ in der Statuskarte."""

    def test_jetzt_pruefen(self):
        self.assertIsNone(self.json("/api/wiederherstellung", {})["ok"])       # ohne Sicherung
        db.migrate()
        db.backup()
        r = self.json("/api/wiederherstellung", {})
        self.assertTrue(r["ok"], r["text"])
        self.assertEqual(self.json("/api/statuskarte")["wiederherstellung"]["zeit"], r["zeit"])


class Leistung(HttpMitDaten):
    """0.68.0: Der Leistungstest misst über die eigene Schnittstelle, ohne Netz, nicht während eines Abgleichs, und lässt
    user.db unberührt; das Ergebnis steht mit Version und Zeit in leistung.json."""

    def _user_db(self):
        with open(db.user_path(), "rb") as f:
            return f.read(), os.stat(db.user_path()).st_mtime_ns

    def test_messen(self):
        vorher = self._user_db()
        kein_netz = mock.Mock(side_effect=AssertionError("Netz"))
        with mock.patch.object(sources, "fetch", kein_netz), mock.patch.object(sources, "request", kein_netz):
            r = self.json("/api/leistung", {"spiel": "emerald"})
        kein_netz.assert_not_called()
        self.assertTrue(r["ok"])
        self.assertEqual((r["version"], r["daten"], r["spiel"]), (sources.VERSION, importer.VERSION, "emerald"))
        self.assertEqual([a["name"] for a in r["abrufe"]], [n for n, _ in leistung.wege("emerald", r["pokemon"])])
        for a in r["abrufe"]:
            self.assertEqual(a["status"], 200, a["weg"])
            self.assertGreater(a["erste_ms"], 0)
            self.assertGreater(a["wieder_ms"], 0)
            self.assertGreaterEqual(a["bytes"], a["gepackt"])
            self.assertGreater(a["gepackt"], 0)
        # große Antworten (ab 20 KB) kommen gepackt: „bytes“ ist die Größe ausgepackt (in der Mini-Welt ist keine so groß)
        _, status, roh, gepackt = leistung._abruf(self.port, "/style.css")
        self.assertEqual((status, roh), (200, os.path.getsize(os.path.join(server.STATIC, "style.css"))))
        self.assertLess(gepackt, roh / 2)
        self.assertEqual(r["schreiben"]["anzahl"], leistung.SCHREIBEN)
        self.assertGreaterEqual(r["cpu_s"], 0)
        self.assertGreater(r["ram"]["spitze"], 0)
        self.assertIsNotNone(r["laden"])
        self.assertEqual(self._user_db(), vorher)                      # user.db Byte für Byte und mit Zeit gleich
        self.assertEqual([n for n in os.listdir(db.data_dir()) if n.startswith(".leistung-")], [])
        self.assertEqual(leistung.letzte(), [r])
        self.assertEqual(self.json("/api/statuskarte")["leistung"], r)
        # unbekanntes Spiel: das neueste; die letzten BEHALTEN bleiben, das jüngste zuerst
        store.save_json(leistung.DATEI, [dict(r, zeit=f"alt{i}") for i in range(leistung.BEHALTEN)])
        r2 = self.json("/api/leistung", {"spiel": "gibtsnicht"})
        self.assertEqual(r2["spiel"], abfragen.data().games[-1]["kennung"])
        alle = leistung.letzte()
        self.assertEqual((len(alle), alle[0]["zeit"], alle[-1]["zeit"]), (leistung.BEHALTEN, r2["zeit"], f"alt{leistung.BEHALTEN - 2}"))

    def test_sperren(self):
        with im_paket(abruf, "brief", lambda: {"running": True}):
            self.assertIn("Abgleichs", self.json("/api/leistung", {}, status=400)["error"])
        with leistung._lock:
            self.assertIn("läuft schon", self.json("/api/leistung", {}, status=400)["error"])
        self.assertEqual(leistung.letzte(), [])                        # nichts gemessen, nichts gespeichert

    def test_gescheiterter_weg(self):
        echt = leistung._abruf

        def abruf_(port, weg):
            if "typen" in weg:
                raise TimeoutError("timed out")
            return echt(port, weg)
        mit_fehler = lambda spiel, pokemon: [("Gibt es nicht", "/api/gibtsnicht"), ("Typen", f"/api/typen?spiel={spiel}"),
                                             ("Metadaten", "/api/meta")]
        with mock.patch.object(leistung, "wege", mit_fehler), mock.patch.object(leistung, "_abruf", abruf_):
            r = self.json("/api/leistung", {"spiel": "emerald"})
        self.assertFalse(r["ok"])
        self.assertEqual([a["status"] for a in r["abrufe"]], [404, 0, 200])
        self.assertEqual(r["abrufe"][1]["meldung"], "TimeoutError: timed out")


class LeistungOhneDaten(HttpTest):
    def test_ohne_daten(self):
        self.assertIn("Noch keine Spieldaten", self.json("/api/leistung", {}, status=400)["error"])


class Gast(HttpMitDaten):
    """0.99.73: Gast-Modus (app/zugang.py): Einschalten mit Startcode, Geräte, Kurzcode, und was ein Gast darf."""

    def setUp(self):
        super().setUp()
        zugang._kurz.clear()
        zugang._falsch.clear()

    def aktion(self, status=200, cookie="", **rumpf):
        """POST /api/zugang: (Antwort, neuer Cookie oder "")"""
        code, kopf, body = self.post("/api/zugang", rumpf, **({"Cookie": cookie} if cookie else {}))
        self.assertEqual(code, status, body)
        return json.loads(body), kopf.get("Set-Cookie", "").split(";")[0]

    def einschalten(self):
        antwort, cookie = self.aktion(aktion="einschalten", code=zugang.startcode(), name="Erstes Gerät")
        self.assertTrue(antwort["an"] and antwort["admin"] and cookie)
        return cookie

    def test_aus_ist_alles_wie_vorher(self):
        self.assertEqual(self.json("/api/meta")["zugang"], {"an": False, "admin": True})
        self.json("/api/gefangen", {"spiel": "emerald", "id": 1})
        self.json("/api/einstellungen", {"tage": 9})
        self.assertEqual(self.json("/api/meta")["einstellungen"]["tage"], 9)
        self.assertEqual(self.get("/api/export")[0], 200)
        self.assertFalse(os.path.exists(os.path.join(self.dir, zugang.DATEI)))

    def test_gast_ansicht(self):
        """Der Schalter „als Gast anzeigen“: Der Server schickt und erlaubt genau das, was ein Gast bekommt, und es geht zurück."""
        admin = self.einschalten()
        _, probe = self.aktion(aktion="ansicht", an=True, cookie=admin)
        self.assertEqual(probe, "pokedex_geraet_ansicht=gast")
        beide = f"{admin}; {probe}"
        gast, m = self.json("/api/meta"), json.loads(self.get("/api/meta", Cookie=beide)[2])
        self.assertTrue(m["zugang"].pop("probe"))
        self.assertEqual({k: v for k, v in m.items() if k != "abgleich"}, {k: v for k, v in gast.items() if k != "abgleich"})
        for weg in sorted(server.EIGEN_POST | server.ADMIN_POST):
            self.assertEqual(self.post(weg, {"spiel": "emerald", "id": 6, "tage": 3}, Cookie=beide)[0], 403, weg)
        for weg in sorted(server.ADMIN_LESEN):
            self.assertEqual(self.get(weg, Cookie=beide)[0], 403, weg)
        self.aktion(400, cookie=beide, aktion="ausschalten")
        self.assertEqual(self.aktion(aktion="ansicht", an=False, cookie=beide), ({"ansicht": False}, "pokedex_geraet_ansicht="))
        self.assertTrue(json.loads(self.get("/api/meta", Cookie=admin)[2])["zugang"]["admin"])
        self.aktion(400, aktion="ansicht", an=True)             # ein Gast hat nichts umzuschalten

    def test_jeder_weg_hat_genau_eine_klasse(self):
        """Ein neuer Weg muss eingeordnet werden; ohne Eintrag wäre er für Gäste gesperrt, aber niemand hätte es entschieden."""
        with open(server.__file__, encoding="utf-8") as f:
            src = f.read()
        lesen = set(re.findall(r'path == "(/api/[^"]+)"', src))
        self.assertGreater(len(lesen), 50)
        klassen = [server.GAST_FREI, server.EIGEN_LESEN, server.ADMIN_LESEN]
        self.assertEqual(set().union(*klassen), lesen)
        self.assertEqual(sum(map(len, klassen)), len(lesen))
        self.assertLessEqual(server.IMMER_EIGEN, server.EIGEN_LESEN | server.EIGEN_POST)
        muster = re.findall(r're\.fullmatch\(r"(/api/[^"]+)", path\)', src)
        self.assertEqual(len(muster), 3)                       # karte, pokemon, pokemon/attacken: in GAST_FREI_MUSTER
        klassen = [server.GAST_FREI_POST, server.EIGEN_POST, server.ADMIN_POST]
        self.assertEqual(set().union(*klassen), set(server.Handler.POST))
        self.assertEqual(sum(map(len, klassen)), len(server.Handler.POST))

    def test_gast_sieht_und_aendert_nichts(self):
        self.json("/api/gefangen", {"spiel": "emerald", "id": 1})
        admin = self.einschalten()
        with open(os.path.join(self.dir, "user.db"), "rb") as f:
            vorher = f.read()
        dateien = sorted(os.listdir(self.dir))
        for weg in sorted(server.EIGEN_POST | server.ADMIN_POST):
            code, _, body = self.post(weg, {"spiel": "emerald", "id": 6, "tage": 3})
            self.assertEqual((code, json.loads(body)["gast"]), (403, "eigen" if weg in server.EIGEN_POST else "admin"), weg)
        for weg in sorted(server.ADMIN_LESEN):
            code, _, body = self.get(weg)
            self.assertEqual((code, set(json.loads(body))), (403, {"error", "gast"}), weg)
            self.assertEqual(self._request("HEAD", weg, None, {})[0], 403, weg)
        for weg in sorted(server.EIGEN_LESEN):
            self.assertEqual(json.loads(self.get(weg)[2])["gast"], "eigen", weg)       # ohne eigenen Stand gibt es nichts herunterzuladen
        for weg in sorted(server.GAST_FREI):
            self.assertNotEqual(self.get(weg + "?spiel=emerald")[0], 403, weg)
        for weg in sorted(server.GAST_FREI_POST - {"/api/zugang", "/api/bereich"}):
            self.assertNotEqual(self.post(weg, {"spiel": "emerald", "ids": [1]})[0], 403, weg)
        self.assertEqual(self.get("/api/pokemon/1/attacken?spiel=emerald")[0], 200)
        self.assertEqual(self.get("/healthz")[0], 200)
        self.assertEqual(self.get("/")[0], 200)
        # der Gast sieht den Stand, aber keine Einstellungen und keine Geräte
        self.assertEqual(self.json("/api/gefangen?spiel=emerald"), [1])
        m = self.json("/api/meta")
        self.assertEqual((m["zugang"], set(m["einstellungen"])), ({"an": True, "admin": False}, {"tage"}))
        self.assertEqual(self.json("/api/zugang"), {"an": True, "admin": False, "app": "Pokédex", "geraet": ""})
        with open(os.path.join(self.dir, "user.db"), "rb") as f:
            self.assertEqual(f.read(), vorher)
        self.assertEqual(sorted(os.listdir(self.dir)), dateien)     # auch keine Datei angelegt
        # das freigeschaltete Gerät darf weiter alles
        self.assertEqual(self.post("/api/gefangen", {"spiel": "emerald", "id": 6}, Cookie=admin)[0], 200)
        self.assertEqual(self.get("/api/export", Cookie=admin)[0], 200)
        self.assertEqual(set(json.loads(self.get("/api/meta", Cookie=admin)[2])["einstellungen"]), set(abruf.load_settings()))

    def test_abgelehntes_laesst_die_verbindung_heil(self):
        """Der Rumpf eines abgelehnten Speicherns ist gelesen: der Browser bekommt die Antwort, keinen Abbruch."""
        self.einschalten()
        code, _, body = self.post("/api/teams", {"name": "x" * 150_000})
        self.assertEqual((code, json.loads(body)["gast"]), (403, "eigen"))

    def test_zweites_geraet_mit_kurzcode(self):
        admin = self.einschalten()
        kurz = self.aktion(cookie=admin, aktion="code")[0]
        self.assertEqual(kurz["minuten"], 10)
        self.aktion(400, aktion="code")                        # ein Gast bekommt keinen Code
        antwort, zweites = self.aktion(aktion="freischalten", code=kurz["code"].lower().replace("-", " "), name="  Zweites   Gerät ")
        self.assertEqual([g["name"] for g in antwort["geraete"]], ["Erstes Gerät", "Zweites Gerät"])
        self.assertEqual(self.get("/api/status", Cookie=zweites)[0], 200)
        self.assertIn("stimmt nicht", self.aktion(400, aktion="freischalten", code=kurz["code"])[0]["error"])      # gilt einmal
        # entfernen: sofort wieder Gast
        self.aktion(cookie=admin, aktion="entfernen", id=antwort["geraet"])
        self.assertEqual(self.get("/api/status", Cookie=zweites)[0], 403)
        self.assertEqual(self.get("/api/status", Cookie=admin)[0], 200)
        # sich selbst entfernen löscht auch den Cookie
        ich = json.loads(self.get("/api/zugang", Cookie=admin)[2])["geraet"]
        antwort, leer = self.aktion(cookie=admin, aktion="entfernen", id=ich)
        self.assertEqual((antwort["admin"], leer), (False, "pokedex_geraet="))
        # alle Geräte verloren: ein neuer Startcode (Neustart) hilft
        self.assertTrue(self.aktion(aktion="freischalten", code=zugang.startcode())[0]["admin"])

    def test_codes_laufen_ab_und_falsche_bremsen(self):
        admin = self.einschalten()
        t = time.time()
        code = self.aktion(cookie=admin, aktion="code")[0]["code"]
        with mock.patch.object(zugang, "_jetzt", lambda: t + zugang.KURZ_S + 60):
            self.assertIn("abgelaufen", self.aktion(400, aktion="freischalten", code=code)[0]["error"])
        zugang._falsch.clear()
        self.assertIn("eingeben", self.aktion(400, aktion="freischalten", code=" - ")[0]["error"])
        for _ in range(zugang.VERSUCHE):
            self.aktion(400, aktion="freischalten", code="FALSCH22")
        code = self.aktion(cookie=admin, aktion="code")[0]["code"]
        self.assertIn("Zu viele", self.aktion(400, aktion="freischalten", code=code)[0]["error"])      # auch der richtige wartet
        self.assertEqual(self.get("/api/status", Cookie=admin)[0], 200)
        with mock.patch.object(zugang, "_jetzt", lambda: time.time() + zugang.SPERRE_S + 5):
            neu = self.aktion(cookie=admin, aktion="code")[0]["code"]
            self.assertTrue(self.aktion(aktion="freischalten", code=neu)[0]["admin"])

    def test_startcode_gilt_einmal_und_nur_der_letzte(self):
        self.assertIn("stimmt nicht", self.aktion(400, aktion="einschalten", code="")[0]["error"].replace("Bitte den Code eingeben.", "stimmt nicht"))
        alt = zugang.startcode()
        text = zugang.start_text()
        neu = re.search(r"Startcode ([A-Z2-9]{4}-[A-Z2-9]{4}) ", text).group(1)
        self.aktion(400, aktion="einschalten", code=alt)
        self.assertFalse(self.json("/api/zugang")["an"])
        self.aktion(aktion="einschalten", code=neu)
        self.aktion(400, aktion="freischalten", code=neu)

    def test_ausschalten_nur_am_freigeschalteten_geraet(self):
        admin = self.einschalten()
        self.aktion(400, aktion="ausschalten")
        self.assertEqual(self.get("/api/status")[0], 403)
        self.aktion(cookie=admin, aktion="ausschalten")
        self.assertEqual(self.get("/api/status")[0], 200)
        # ausgeschaltet: ein fremder Browser schaltet nichts um, sieht keine Geräte und entfernt keins
        self.aktion(400, aktion="einschalten", code="FALSCH22")
        self.assertNotIn("geraete", self.json("/api/zugang"))
        ich = json.loads(self.get("/api/zugang", Cookie=admin)[2])["geraet"]
        self.aktion(400, aktion="entfernen", id=ich)
        self.aktion(400, aktion="freischalten", code=zugang.startcode())
        self.assertTrue(self.aktion(cookie=admin, aktion="einschalten")[0]["an"])      # das bekannte Gerät ohne Code
        self.assertEqual(self.get("/api/status")[0], 403)

    def test_cookie_und_datei(self):
        code, kopf, _ = self.post("/api/zugang", {"aktion": "einschalten", "code": zugang.startcode()})
        setzen = kopf["Set-Cookie"]
        for teil in ("pokedex_geraet=", "HttpOnly", "SameSite=Strict", "Path=/", f"Max-Age={365 * 86400}"):
            self.assertIn(teil, setzen)
        cookie = setzen.split(";")[0]
        with open(os.path.join(self.dir, zugang.DATEI), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn(cookie.split("=")[1], text)           # nur die Prüfsumme
        self.assertNotIn("Set-Cookie", self.get("/api/meta", Cookie=cookie)[1])
        # am nächsten Tag verlängert der erste Besuch, danach keiner mehr; eine offene Verbindung nimmt den Cookie nicht mit
        morgen = time.time() + 86400
        with mock.patch.object(zugang, "_jetzt", lambda: morgen):
            self.assertIn(cookie, self.get("/api/meta", Cookie=cookie)[1]["Set-Cookie"])
            self.assertNotIn("Set-Cookie", self.get("/api/meta", Cookie=cookie)[1])
        self.assertNotIn(b"zugang", self.get("/api/export", Cookie=cookie)[2])

    def test_offene_verbindung_traegt_keinen_fremden_cookie(self):
        cookie = self.einschalten()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        self.addCleanup(c.close)
        with mock.patch.object(zugang, "_jetzt", lambda: time.time() + 86400):
            for kopf, erwartet in (({"Cookie": cookie}, True), ({}, False)):
                for weg in ("/api/meta", "/style.css") if erwartet else ("/api/meta",):
                    c.request("GET", weg, headers=kopf)
                    r = c.getresponse()
                    r.read()
                    self.assertEqual(bool(r.getheader("Set-Cookie")), erwartet and weg == "/api/meta", weg)

    def test_leistungstest_misst_auch_mit_gast_modus(self):
        admin = self.einschalten()
        code, _, body = self.post("/api/leistung", {"spiel": "emerald"}, Cookie=admin)
        r = json.loads(body)
        self.assertEqual((code, r["ok"], {a["status"] for a in r["abrufe"]}), (200, True, {200}))

    def test_beschaedigte_liste_sperrt(self):
        """Baustein Stand 3: Eine kaputte zugang.json darf den Gast-Modus nicht still ausschalten, auch nicht bei voller Platte."""
        admin = self.einschalten()
        datei = os.path.join(self.dir, zugang.DATEI)
        for inhalt, voll in (('{"an": tr', False), ("{}", False), ("[]", False), ('{"an": tr', True)):
            with open(datei, "w", encoding="utf-8") as f:
                f.write(inhalt)
            with mock.patch.object(store, "save_json", side_effect=OSError("voll")) if voll else contextlib.nullcontext(), \
                    contextlib.redirect_stderr(io.StringIO()):
                for _ in range(2):                      # die zweite Anfrage findet die kaputte Datei nicht mehr vor
                    for cookie in ("", admin):
                        w = zugang.wer(cookie)
                        self.assertEqual((w.an, w.admin), (True, False), inhalt)
        with contextlib.redirect_stderr(io.StringIO()):
            admin = self.einschalten()                  # der Startcode öffnet wieder
        self.assertTrue(zugang.wer(admin).admin)

    def test_volle_platte_sperrt_das_geraet_nicht_aus(self):
        admin = self.einschalten()
        d = store.load_json(zugang.DATEI, {})
        d["geraete"][0]["zuletzt"] = "2026-01-01T00:00:00+00:00"
        store.save_json(zugang.DATEI, d)
        with mock.patch.object(store, "save_json", side_effect=OSError("voll")), contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(zugang.wer(admin).admin)

    def test_hoechstens_so_viele_geraete(self):
        admin = self.einschalten()
        with mock.patch.object(zugang, "GERAETE_MAX", 1):
            code = self.aktion(cookie=admin, aktion="code")[0]["code"]
            self.assertIn("Höchstens", self.aktion(400, aktion="freischalten", code=code)[0]["error"])
        self.assertTrue(self.aktion(aktion="freischalten", code=code)[0]["admin"])       # der Code ist nicht verbraucht


class Bereiche(HttpMitDaten):
    """0.99.74: Konten der Gäste (app/bereich.py): anfangen, trennen, umschalten, verfallen, mitnehmen."""
    zahl = 0

    def setUp(self):
        super().setUp()
        zugang._kurz.clear()
        zugang._falsch.clear()
        self.json("/api/gefangen", {"spiel": "emerald", "id": [1, 6]})
        self.json("/api/teams", {"name": "Fremdes Team", "spiel": "emerald", "mitglieder": [1]})
        _, kopf, _ = self.post("/api/zugang", {"aktion": "einschalten", "code": zugang.startcode()})
        self.admin = kopf["Set-Cookie"].split(";")[0]

    def als(self, cookie, weg, rumpf=None, status=200):
        k = {"Cookie": cookie} if cookie else {}
        code, kopf, body = self.get(weg, **k) if rumpf is None else self.post(weg, rumpf, **k)
        self.assertEqual(code, status, body)
        self.kopf = kopf
        return json.loads(body)

    def anfangen(self, name=""):
        self.zahl += 1
        d = self.als("", "/api/bereich", {"aktion": "anfangen", "name": name or f"Gast {self.zahl}"})
        self.assertEqual((d["eigen"], d["sicht"], d["eintraege"]), (True, "eigen", 0))
        return self.kopf["Set-Cookie"].split(";")[0]

    def gefangen(self, cookie):
        return self.als(cookie, "/api/gefangen?spiel=emerald")

    def spaeter(self, tage):
        t = time.time() + tage * 86400
        return mock.patch.object(bereich, "_jetzt", lambda: t)

    def dateien(self):
        p = os.path.join(self.dir, "gaeste")
        return sorted(os.listdir(p)) if os.path.isdir(p) else []

    def test_erst_ansehen_dann_leer_anfangen(self):
        self.assertEqual(self.gefangen(""), [1, 6])
        d = self.als("", "/api/gefangen", {"spiel": "emerald", "id": 4}, 403)
        self.assertEqual((d["gast"], d["bereich"]), ("eigen", {"moeglich": True, "voll": False, "eigen": False, "sicht": "fremd"}))
        self.assertEqual(self.dateien(), [])                          # wer nur schaut oder abbricht, hinterlässt nichts
        gast = self.anfangen()
        for teil in ("HttpOnly", "SameSite=Strict", "Path=/", f"Max-Age={365 * 86400}"):
            self.assertIn(teil, self.kopf["Set-Cookie"])
        with open(os.path.join(self.dir, bereich.DATEI), encoding="utf-8") as f:
            self.assertNotIn(gast.split("=")[1], f.read())            # nur die Prüfsumme
        self.assertEqual((self.gefangen(gast), self.als(gast, "/api/teams")), ([], []))
        self.als(gast, "/api/gefangen", {"spiel": "emerald", "id": 4})
        self.assertEqual((self.gefangen(gast), self.gefangen(self.admin), self.gefangen("")), ([4], [1, 6], [1, 6]))
        # umschalten: der fremde Stand nur zum Ansehen, der eigene bleibt
        self.assertEqual(self.als(gast, "/api/bereich", {"aktion": "zeigen", "sicht": "fremd"})["sicht"], "fremd")
        self.assertEqual(self.gefangen(gast), [1, 6])
        self.assertTrue(self.als(gast, "/api/gefangen", {"spiel": "emerald", "id": 25}, 403)["bereich"]["eigen"])
        self.assertEqual([x["form"] for x in self.als(gast, "/api/export")["gefangen"]], [4])      # herunterladen meint immer den eigenen
        self.als(gast, "/api/bereich", {"aktion": "zeigen", "sicht": "eigen"})
        self.assertEqual(self.gefangen(gast), [4])
        self.als(gast, "/api/bereich", {"aktion": "zeigen", "sicht": "alles"}, 400)
        self.als("", "/api/bereich", {"aktion": "loeschen"}, 400)
        self.als(self.admin, "/api/bereich", {"aktion": "anfangen"}, 400)
        # löschen: Datei und Cookie weg, danach wieder der fremde Stand
        self.als(gast, "/api/bereich", {"aktion": "loeschen"})
        self.assertIn("Max-Age=0", self.kopf["Set-Cookie"])
        self.assertEqual((self.dateien(), self.gefangen(gast)), ([], [1, 6]))

    def test_alle_schreibenden_wege_treffen_nur_den_eigenen(self):
        """Jeder Weg der Klasse „eigen“ läuft im Stand des Gastes; user.db bleibt Byte für Byte gleich."""
        gast = self.anfangen()
        with open(db.user_path(), "rb") as f:
            vorher = f.read()
        rumpf = {"/api/teams": {"name": "Meins", "spiel": "emerald", "mitglieder": [4]}, "/api/teams/loeschen": {"id": 1},
                 "/api/gefunden": {"spiel": "emerald", "karte": "tm", "objekt": "5"},
                 "/api/kampftagebuch": {"spiel": "emerald", "ergebnis": "sieg", "team": [4], "gegner": [1]}, "/api/kampftagebuch/loeschen": {"id": 1},
                 "/api/nuzlocke": {"spiel": "emerald", "name": "Lauf"}, "/api/nuzlocke/begegnung": {"lauf": 1, "ort": "Route 1", "form": 4},
                 "/api/nuzlocke/loeschen": {"id": 1}, "/api/jagd/zaehlen": {"id": 1, "plus": 1}, "/api/jagd/loeschen": {"id": 1},
                 "/api/uebertragen": {"von": "emerald", "nach": "home", "ids": [4]},
                 "/api/restore": {"app": "pokedex", "teams": []}}
        for weg in sorted(server.EIGEN_POST):
            code, _, body = self.post(weg, rumpf.get(weg, {"spiel": "emerald", "id": 4, "form": 4}), Cookie=gast)
            self.assertIn(code, (200, 400), (weg, body))
        with open(db.user_path(), "rb") as f:
            self.assertEqual(f.read(), vorher)
        self.assertFalse(os.path.isdir(os.path.join(self.dir, "sicherung")))
        # und Verwaltung bleibt gesperrt
        for weg in sorted(server.ADMIN_POST):
            self.assertEqual(self.als(gast, weg, {"art": "pruefung"}, 403)["gast"], "admin", weg)
        for weg in sorted(server.ADMIN_LESEN):
            self.als(gast, weg, status=403)

    def test_zwei_gaeste_und_der_admin_gleichzeitig(self):
        """Drei Browser fragen und schreiben zugleich über offene Verbindungen: Nie sieht einer den Stand eines anderen."""
        eigene = {self.anfangen(): 4, self.anfangen(): 7, self.admin: 1}
        self.assertEqual(len(self.dateien()), 2)
        for c, i in eigene.items():
            self.als(c, "/api/favoriten", {"spiel": "emerald", "id": i})
        falsch = []

        def laufen(cookie, i):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
            try:
                for n in range(25):
                    for weg, rumpf in (("/api/gefangen", {"spiel": f"spiel-{i}", "id": 1000 * i + n}), (f"/api/gefangen?spiel=spiel-{i}", None),
                                       ("/api/export", None), ("/api/livingdex/sammlung", None)):
                        c.request("POST" if rumpf else "GET", weg, json.dumps(rumpf) if rumpf else None,
                                  {"Cookie": cookie, "Content-Type": "application/json"})
                        r = c.getresponse()
                        d = json.loads(r.read())
                        if r.status != 200:
                            falsch.append((i, weg, r.status, d))
                        elif weg == "/api/export":
                            spiele_ = {x["spiel"] for x in d["gefangen"]} - {"emerald"}
                            if spiele_ != {f"spiel-{i}"} or [x["form"] for x in d["favoriten"]] != [i]:
                                falsch.append((i, weg, spiele_))
                        elif rumpf is None and "sammlung" in weg and {x["spiel"] for x in d} - {"emerald", f"spiel-{i}"}:
                            falsch.append((i, weg, d))
                        elif rumpf is None and "gefangen" in weg and len(d) != n + 1:
                            falsch.append((i, weg, d))
            except Exception as e:
                falsch.append((i, repr(e)))
            finally:
                c.close()
        faeden = [threading.Thread(target=laufen, args=x) for x in eigene.items()]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()
        self.assertEqual(falsch, [])

    def test_offene_verbindung_wechselt_den_stand(self):
        """Hinter einem Zwischenserver können Anfragen verschiedener Browser über dieselbe Verbindung kommen."""
        gast = self.anfangen()
        self.als(gast, "/api/gefangen", {"spiel": "emerald", "id": 4})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        self.addCleanup(c.close)
        for cookie, soll in ((gast, [4]), (self.admin, [1, 6]), (gast, [4]), ("", [1, 6])):
            c.request("GET", "/api/gefangen?spiel=emerald", headers={"Cookie": cookie})
            self.assertEqual(json.loads(c.getresponse().read()), soll)

    def test_verfall(self):
        voll, leer = self.anfangen(), self.anfangen()
        self.als(voll, "/api/gefangen", {"spiel": "emerald", "id": [1, 4, 6, 7]})
        self.als(leer, "/api/gefangen", {"spiel": "emerald", "id": [1, 4, 6]})        # bis drei Einträge: einen Tag
        d = self.als(leer, "/api/bereich")
        self.assertEqual(datetime.fromisoformat(d["bis"]) - datetime.fromisoformat(d["seit"]), timedelta(days=1))
        self.assertEqual(self.als(voll, "/api/bereich")["bis"], "")
        with self.spaeter(1):
            self.assertEqual(bereich.aufraeumen(), 0)
        with self.spaeter(2):
            self.assertEqual(bereich.aufraeumen(), 1)
            self.assertEqual(self.gefangen(leer), [1, 6])                            # wieder der fremde Stand
        with self.spaeter(20):                                                       # ein Besuch verlängert, Datei und Cookie
            self.assertEqual(self.gefangen(voll), [1, 4, 6, 7])
            self.assertIn(voll, self.kopf["Set-Cookie"])
            self.gefangen(voll)
            self.assertNotIn("Set-Cookie", self.kopf)
        with self.spaeter(400):                                                      # mehr als drei Einträge: bleibt auch ohne Besuch
            bereich.taeglich()
        self.assertEqual(len(self.dateien()), 1)
        self.assertEqual(self.gefangen(self.admin), [1, 6])

    def test_obergrenze(self):
        """Sind alle Plätze belegt, kommt kein Konto dazu, und kein vorhandenes weicht, auch nach langer Zeit nicht."""
        self.als(self.admin, "/api/einstellungen", {"gaststaende": 2})
        a, b = self.anfangen("A"), self.anfangen("B")
        neu = {"aktion": "anfangen", "name": "C"}
        for x in (a, b):
            self.als(x, "/api/gefangen", {"spiel": "emerald", "id": [1, 4, 6, 7]})
        for tage in (0, 3, 300):
            with self.spaeter(tage):
                bereich.taeglich()
                self.assertIn("belegt", self.als("", "/api/bereich", neu, 400)["error"])
                self.assertTrue(self.als("", "/api/meta")["bereich"]["voll"])
        self.assertIn("belegt", self.als(self.admin, "/api/bereich", {"aktion": "anlegen", "name": "C"}, 400)["error"])
        self.assertEqual([self.gefangen(x) for x in (a, b)], [[1, 4, 6, 7]] * 2)
        self.assertFalse(self.als(a, "/api/meta")["bereich"]["voll"])
        # löscht der Admin eines, ist wieder Platz; ein fast leeres gibt ihn nach einem Tag selbst frei
        sid = next(x["id"] for x in self.als(self.admin, "/api/bereich")["staende"] if x["name"] == "B")
        self.als(self.admin, "/api/bereich", {"aktion": "loeschen", "id": sid})
        self.anfangen("C")
        with self.spaeter(2):
            self.anfangen("D")
        # 0: keine neuen, vorhandene ruhen; wieder an, sind sie noch da
        self.als(self.admin, "/api/einstellungen", {"gaststaende": 0})
        self.assertEqual(self.als(a, "/api/meta")["bereich"], {"moeglich": False, "voll": False, "eigen": False, "sicht": "fremd"})
        self.assertIn("ausgeschaltet", self.als("", "/api/bereich", neu, 400)["error"])
        self.als(self.admin, "/api/bereich", {"aktion": "anlegen", "name": "E"})
        self.als(self.admin, "/api/einstellungen", {"gaststaende": 10})
        self.assertEqual(self.gefangen(a), [1, 4, 6, 7])
        d = self.als(self.admin, "/api/bereich")
        self.assertEqual((d["hoechstens"], d["grenze"], d["wenig"], [x["name"] for x in d["staende"]]), (10, 100, 3, ["A", "D", "E"]))
        self.als(self.admin, "/api/einstellungen", {"gaststaende": "viele"}, 400)

    def test_ein_eintrag_mit_viel_arbeit_verfaellt_nicht(self):
        for weg, rumpf in (("/api/teams", {"name": "Meins", "spiel": "emerald", "mitglieder": [4]}), ("/api/nuzlocke", {"spiel": "emerald", "name": "Lauf"}),
                           ("/api/jagd", {"spiel": "emerald", "form": 4, "methode": "zufall"})):
            gast = self.anfangen()
            self.als(gast, weg, rumpf)
            d = self.als(gast, "/api/bereich")
            self.assertEqual((d["eintraege"], d["bis"]), (1, ""), weg)
        with self.spaeter(400):
            self.assertEqual(bereich.aufraeumen(), 0)

    def test_zurueckgenommenes_zaehlt_nicht(self):
        gast = self.anfangen()
        for weg, form in (("gefangen", 4), ("schillernd", 7), ("alpha", 1), ("favoriten", 4)):
            for an in (True, False):
                self.als(gast, f"/api/{weg}", {"spiel": "legends-arceus", "id": form, "an": an})
        self.als(gast, "/api/gefangen", {"spiel": "legends-arceus", "id": [4, 7, 1], "an": False})
        self.assertEqual(self.als(gast, "/api/bereich")["eintraege"], 0)

    def test_name_beim_anfangen(self):
        for name in (None, "", "   "):
            self.assertIn("Namen", self.als("", "/api/bereich", {"aktion": "anfangen", "name": name}, 400)["error"])
        self.anfangen("Beispiel")
        self.assertIn("gibt es schon", self.als("", "/api/bereich", {"aktion": "anfangen", "name": " beispiel "}, 400)["error"])
        self.assertEqual(len(self.dateien()), 1)

    def test_mitnehmen_und_grenze(self):
        """Herunterladen und auf einem anderen Gerät einlesen; Entscheidungen und Sicherungen des Admins bleiben unberührt."""
        gast = self.anfangen()
        self.als(gast, "/api/teams", {"name": "Meins", "spiel": "emerald", "mitglieder": [4]})
        datei = self.als(gast, "/api/export")
        zweites = self.anfangen()
        r = self.als(zweites, "/api/restore", dict(datei, entscheidungen=[{"art": "pruefung", "schluessel": "x", "wert": "egal"}]))
        self.assertEqual((r["teams"], r["entscheidungen"]), (1, 0))
        self.assertEqual([t["name"] for t in self.als(zweites, "/api/teams")], ["Meins"])
        self.assertEqual([t["name"] for t in self.als(self.admin, "/api/teams")], ["Fremdes Team"])
        self.assertFalse(os.path.isdir(os.path.join(self.dir, "sicherung")))
        # höchstens 1 MB: zu viel lehnt der Server ab, der alte Inhalt bleibt
        viele = [{"spiel": "emerald", "karte": "k", "objekt": f"{i}-" + "x" * 60} for i in range(12000)]
        self.assertIn("voll", self.als(zweites, "/api/restore", dict(datei, gefunden=viele), 400)["error"])
        self.assertEqual([t["name"] for t in self.als(zweites, "/api/teams")], ["Meins"])
        self.assertLessEqual(max(os.path.getsize(os.path.join(self.dir, "gaeste", f)) for f in self.dateien()), 1024 * 1024)
        with contextlib.suppress(OSError):                             # zu groß: 400, oder die Verbindung ist schon zu
            self.assertEqual(self.post("/api/restore", {"app": "pokedex", "teams": [], "x": "y" * 2_100_000}, Cookie=zweites)[0], 400)
        self.assertEqual([t["name"] for t in self.als(zweites, "/api/teams")], ["Meins"])

    def test_entscheidungen_gelten_fuer_alle(self):
        gast = self.anfangen()
        key = abfragen.pruefung()[0]["key"]
        self.als(self.admin, "/api/entscheidung", {"art": "pruefung", "schluessel": key, "wert": "egal"})
        db.waehle(bereich._pfad(self.dateien()[0][:-3]))
        self.addCleanup(db.waehle, None)
        self.assertTrue(db.im_bereich())
        self.assertEqual(next(r["entscheidung"] for r in abfragen.pruefung() if r["key"] == key), "egal")
        self.als(gast, "/api/pruefung", status=403)

    def test_nach_einem_update(self):
        """Der Start zieht auch die Stände der Gäste nach, räumt Reste weg und scheitert nicht an einer kaputten Datei."""
        gast, kaputt = self.anfangen(), self.anfangen()
        self.als(gast, "/api/gefangen", {"spiel": "emerald", "id": [1, 4, 6, 7]})
        ids = [x["id"] for x in bereich._lesen()]
        con = sqlite3.connect(bereich._pfad(ids[0]))
        con.execute("DROP TABLE nuzlocke")
        con.commit()
        con.close()
        with open(bereich._pfad(ids[1]), "wb") as f:
            f.write(b"kein SQLite" * 100)
        open(bereich._pfad("00000000"), "w").close()                  # Rest ohne Eintrag
        bereich.nachziehen()
        self.assertEqual(self.dateien(), sorted(f"{i}.db" for i in ids))
        self.als(gast, "/api/nuzlocke", {"spiel": "emerald", "name": "Lauf"})
        self.assertEqual(self.gefangen(gast), [1, 4, 6, 7])
        self.assertTrue(kaputt)
        with self.spaeter(5):                                          # nicht lesbar ist nicht „fast leer“: volle Frist
            self.assertEqual(bereich.aufraeumen(), 0)
        fehler.leeren()

    def test_verwaltung(self):
        """0.99.75: Der Admin sieht alle Stände, lädt einen herunter, löscht ihn; ein Gast kommt an nichts davon heran."""
        gast, zweiter = self.anfangen(), self.anfangen()
        self.als(gast, "/api/gefangen", {"spiel": "emerald", "id": [1, 4, 6, 7]})
        d = self.als(self.admin, "/api/bereich")
        x = next(x for x in d["staende"] if x["eintraege"] == 4)
        self.assertEqual((x["name"], x["gast"], x["geraete"], set(x)), ("Gast 1", True, 1, {"id", "name", "gast", "seit", "zuletzt", "bis", "eintraege", "bytes", "geraete"}))
        self.assertGreater(x["bytes"], 4096)
        self.assertNotIn(bereich._summe(gast.split("=")[1]), json.dumps(d))            # nicht einmal die Prüfsumme geht hinaus
        weg = "/api/export?stand=" + x["id"]
        self.assertEqual([y["form"] for y in self.als(self.admin, weg)["gefangen"]], [1, 4, 6, 7])
        self.assertEqual(self.gefangen(self.admin), [1, 6])
        self.assertEqual(self.als(zweiter, weg)["gefangen"], [])                       # ein Gast bekommt immer nur seinen eigenen
        self.als("", weg, status=403)
        self.als(self.admin, "/api/export?stand=../user", status=404)
        for rumpf in ({"aktion": "loeschen", "id": x["id"]}, {"aktion": "code", "id": x["id"]}, {"aktion": "umbenennen", "id": x["id"], "name": "Ich"},
                      {"aktion": "anlegen", "name": "Ich"}):
            self.assertEqual(self.post("/api/bereich", rumpf)[0], 400)               # ohne Stand
        self.als(zweiter, "/api/bereich", {"aktion": "umbenennen", "id": x["id"], "name": "Ich"}, 400)
        anderes = self.einloesen(self.als(zweiter, "/api/bereich", {"aktion": "code", "id": x["id"]})["code"])      # lädt ins eigene ein
        self.assertEqual(self.gefangen(anderes), [])
        self.als(zweiter, "/api/bereich", {"aktion": "loeschen", "id": x["id"]})        # löscht den eigenen, nicht den genannten
        self.assertEqual(self.gefangen(gast), [1, 4, 6, 7])
        d = self.als(self.admin, "/api/bereich", {"aktion": "loeschen", "id": x["id"]})
        self.assertEqual((d["staende"], self.dateien(), self.gefangen(gast)), ([], [], [1, 6]))
        self.als(self.admin, "/api/bereich", {"aktion": "loeschen", "id": x["id"]}, 400)

    def einloesen(self, code, cookie="", status=200):
        d = self.als(cookie, "/api/bereich", {"aktion": "einloesen", "code": code}, status)
        return self.kopf["Set-Cookie"].split(";")[0] if status == 200 else d["error"]

    def test_konto_auf_mehreren_geraeten(self):
        """Ein Konto hat einen Namen, gilt auf mehreren Browsern, und eines vom Admin verfällt nicht."""
        self.als(self.admin, "/api/bereich", {"aktion": "anlegen", "name": " "}, 400)
        d = self.als(self.admin, "/api/bereich", {"aktion": "anlegen", "name": "  Beispiel  Konto "})
        self.assertEqual([(x["name"], x["bis"], x["geraete"]) for x in d["staende"]], [("Beispiel Konto", "", 0)])
        self.assertIn("gibt es schon", self.als(self.admin, "/api/bereich", {"aktion": "anlegen", "name": "beispiel konto"}, 400)["error"])
        pc = self.einloesen(d["code"].lower())
        self.assertIn(f"Max-Age={365 * 86400}", self.kopf["Set-Cookie"])
        self.assertIn("stimmt nicht", self.einloesen(d["code"], status=400))              # gilt nur einmal
        self.als(pc, "/api/gefangen", {"spiel": "emerald", "id": 4})
        handy = self.einloesen(self.als(pc, "/api/bereich", {"aktion": "code"})["code"])   # ein Gerät des Kontos lädt das nächste ein
        self.assertEqual((self.gefangen(handy), self.gefangen("")), ([4], [1, 6]))
        d = self.als(handy, "/api/bereich")
        self.assertEqual((d["name"], d["geraete"], d["bis"]), ("Beispiel Konto", 2, ""))
        # was angesehen wird, gilt je Browser
        self.als(handy, "/api/bereich", {"aktion": "zeigen", "sicht": "fremd"})
        self.assertEqual((self.gefangen(handy), self.gefangen(pc)), ([1, 6], [4]))
        # keine Stände für Gäste: Das Konto bleibt, auch nach langer Zeit
        self.anfangen()
        with self.spaeter(300):
            self.assertEqual((bereich.aufraeumen(), self.gefangen(pc)), (1, [4]))
            self.assertIn(f"Max-Age={365 * 86400}", self.kopf["Set-Cookie"])
        self.als(self.admin, "/api/einstellungen", {"gaststaende": 0})
        self.assertEqual(self.gefangen(pc), [4])
        # löschen darf es nur der Admin, abmelden jedes Gerät für sich
        self.als(pc, "/api/bereich", {"aktion": "loeschen"}, 400)
        self.als(handy, "/api/bereich", {"aktion": "abmelden"})
        self.assertIn("Max-Age=0", self.kopf["Set-Cookie"])
        self.assertEqual((self.gefangen(handy), self.gefangen(pc)), ([1, 6], [4]))

    def test_gast_koppelt_meldet_ab_und_loescht(self):
        """0.99.85: Was ein Gast anfängt, ist gleich ein Konto: weitere Geräte, abmelden, selbst löschen, gesichert."""
        gast = self.anfangen("Beispiel")
        self.als(gast, "/api/gefangen", {"spiel": "emerald", "id": [1, 4, 6, 7]})
        handy = self.einloesen(self.als(gast, "/api/bereich", {"aktion": "code"})["code"])
        self.assertEqual((self.gefangen(handy), self.als(handy, "/api/bereich")["geraete"]), ([1, 4, 6, 7], 2))
        d = self.als(handy, "/api/bereich")
        self.assertEqual((d["selbst"], "gast" in d), (True, False))                       # „gast“ hieße für api(): abgelehnt
        sid = self.als(self.admin, "/api/bereich")["staende"][0]["id"]
        self.als(self.admin, "/api/bereich", {"aktion": "umbenennen", "id": sid, "name": "Umbenannt"})
        self.assertEqual(self.als(gast, "/api/meta")["bereich"]["name"], "Umbenannt")
        # ein Gast mit Konto nimmt eine Einladung an: Sein altes bleibt liegen
        anderer = self.anfangen("Anderes")
        neu = self.einloesen(self.als(self.admin, "/api/bereich", {"aktion": "code", "id": sid})["code"], anderer)
        self.assertEqual((self.gefangen(neu), self.gefangen(anderer)), ([1, 4, 6, 7], [1, 6]))
        self.assertEqual([(x["name"], x["geraete"]) for x in self.als(self.admin, "/api/bereich")["staende"]], [("Anderes", 0), ("Umbenannt", 3)])
        for _ in range(12):                                                               # der am längsten unbenutzte Browser fällt weg
            handy = self.einloesen(self.als(self.admin, "/api/bereich", {"aktion": "code", "id": sid})["code"])
        self.assertEqual(self.als(self.admin, "/api/bereich")["staende"][1]["geraete"], bereich.GERAETE_MAX)
        # löschen gilt für alle Geräte; der Admin kann es zurückholen
        self.als(handy, "/api/bereich", {"aktion": "loeschen"})
        self.assertEqual(self.gefangen(gast), [1, 6])
        neu = self.einloesen(self.als(self.admin, "/api/bereich", {"aktion": "zurueckholen", "id": sid, "kopie": self.kopien(sid)[0]})["code"])
        self.assertEqual(self.gefangen(neu), [1, 4, 6, 7])

    def konto(self, name="Beispiel", ids=(4,)):
        """Ein Konto mit einem Gerät und Einträgen: (Kennung, Cookie)"""
        d = self.als(self.admin, "/api/bereich", {"aktion": "anlegen", "name": name})
        cookie = self.einloesen(d["code"])
        self.als(cookie, "/api/gefangen", {"spiel": "emerald", "id": list(ids)})
        return next(x["id"] for x in d["staende"] if x["name"] == name), cookie

    def kopien(self, sid):
        d = self.als(self.admin, "/api/bereich")["sicherungen"]
        return next(([k["kopie"] for k in x["kopien"]] for x in d if x["id"] == sid), [])

    def test_konto_sichern_und_zurueckholen(self):
        sid, geraet = self.konto()
        gast = self.anfangen()
        bereich.taeglich()
        self.assertEqual([(x["name"], x["geloescht"], len(x["kopien"])) for x in self.als(self.admin, "/api/bereich")["sicherungen"]],
                         [("Beispiel", False, 1)])                                       # das leere eines Gastes ist nicht dabei
        self.als(geraet, "/api/gefangen", {"spiel": "emerald", "id": [7]})
        kopie = self.kopien(sid)[0]
        rumpf = {"aktion": "zurueckholen", "id": sid, "kopie": kopie}
        for cookie in ("", gast, geraet):                                               # nur der Admin
            self.als(cookie, "/api/bereich", rumpf, 400)
        self.assertEqual(self.gefangen(geraet), [4, 7])
        self.assertNotIn("code", self.als(self.admin, "/api/bereich", rumpf))
        self.assertEqual(self.gefangen(geraet), [4])                                    # das Gerät bleibt gekoppelt
        vorher = next(k for k in self.kopien(sid) if len(k) > 8)                         # der ersetzte Stand ist selbst gesichert
        self.als(self.admin, "/api/bereich", dict(rumpf, kopie=vorher))
        self.assertEqual((self.gefangen(geraet), self.gefangen(self.admin)), ([4, 7], [1, 6]))
        for falsch in ({"kopie": "20200101"}, {"kopie": "../../user"}, {"id": "00000000"}, {"id": None}):
            self.als(self.admin, "/api/bereich", dict(rumpf, **falsch), 400)

    def test_geloeschtes_konto_zurueckholen(self):
        """Auch ohne tägliche Sicherung: Vor dem Löschen entsteht eine. Nach 14 Tagen ist sie weg."""
        sid, geraet = self.konto()
        self.als(self.admin, "/api/bereich", {"aktion": "loeschen", "id": sid})
        self.assertEqual((self.dateien(), self.gefangen(geraet)), ([], [1, 6]))
        s = self.als(self.admin, "/api/bereich")["sicherungen"][0]
        self.assertEqual((s["name"], s["geloescht"]), ("Beispiel", True))
        rumpf = {"aktion": "zurueckholen", "id": sid, "kopie": s["kopien"][0]["kopie"]}
        doppelt = self.als(self.admin, "/api/bereich", {"aktion": "anlegen", "name": "beispiel"})["staende"][0]["id"]
        self.assertIn("gibt es schon", self.als(self.admin, "/api/bereich", rumpf, 400)["error"])
        self.als(self.admin, "/api/bereich", {"aktion": "umbenennen", "id": doppelt, "name": "Anderes"})
        neu = self.einloesen(self.als(self.admin, "/api/bereich", rumpf)["code"])
        self.assertEqual((self.gefangen(neu), self.gefangen(geraet)), ([4], [1, 6]))
        self.als(self.admin, "/api/bereich", {"aktion": "loeschen", "id": sid})
        with self.spaeter(14):
            bereich.taeglich()
            self.assertTrue(self.kopien(sid))
        with self.spaeter(15):
            bereich.taeglich()
        self.assertEqual(self.kopien(sid), [])
        self.assertNotIn(sid, store.load_json(kontensicherung.NAMEN, {}))

    def test_kontensicherung_bleibt_wenn_das_konto_kaputt_ist(self):
        sid, geraet = self.konto()
        for tag in range(20):
            with self.spaeter(tag):
                bereich.taeglich()
        gut = self.kopien(sid)
        self.assertEqual(len(gut), kontensicherung.TAGE)
        with open(bereich._pfad(sid), "wb") as f:
            f.write(b"kein SQLite " * 400)
        for tag in range(20, 40):                                                       # keine neuen Kopien, die guten bleiben
            with self.spaeter(tag):
                bereich.taeglich()
        self.assertEqual(self.kopien(sid), gut)
        fehler.leeren()
        with open(kontensicherung._pfad(sid, gut[0]), "wb") as f:
            f.write(b"kein SQLite " * 400)
        self.assertIn("beschädigt", self.als(self.admin, "/api/bereich", {"aktion": "zurueckholen", "id": sid, "kopie": gut[0]}, 400)["error"])
        self.als(self.admin, "/api/bereich", {"aktion": "zurueckholen", "id": sid, "kopie": gut[1]})
        self.assertEqual(self.gefangen(geraet), [4])
        fehler.leeren()

    def test_liste_der_staende_verloren(self):
        """Ist gaeste.json weg, räumt der Server die Dateien ab; die Konten kommen aus den Sicherungen zurück."""
        sid, _ = self.konto()
        bereich.taeglich()
        os.remove(os.path.join(self.dir, bereich.DATEI))
        bereich.nachziehen()
        self.assertEqual(self.dateien(), [])
        neu = self.einloesen(self.als(self.admin, "/api/bereich", {"aktion": "zurueckholen", "id": sid, "kopie": self.kopien(sid)[0]})["code"])
        self.assertEqual(self.gefangen(neu), [4])

    def test_wiederherstellungstest_prueft_konten(self):
        sid, _ = self.konto()
        db.backup()
        bereich.taeglich()
        self.assertIn("dazu 1 Konto.", wiederherstellung.pruefen()["text"])
        with open(kontensicherung._pfad(sid, self.kopien(sid)[0]), "wb") as f:
            f.write(b"kein SQLite " * 400)
        r = wiederherstellung.pruefen()
        self.assertEqual((r["ok"], "Konto „Beispiel“" in r["text"]), (False, True))

    def test_einladung_laeuft_ab_und_raten_bremst(self):
        d = self.als(self.admin, "/api/bereich", {"aktion": "anlegen", "name": "Beispiel"})
        t = time.time() + bereich.EINLADUNG_S + 5
        with mock.patch.object(bereich, "_jetzt", lambda: t):
            self.assertIn("abgelaufen", self.einloesen(d["code"], status=400))
        code = self.als(self.admin, "/api/bereich", {"aktion": "code", "id": d["staende"][0]["id"]})["code"]
        for _ in range(zugang.VERSUCHE - 1):
            self.assertIn("stimmt nicht", self.einloesen("AAAA-AAAA", status=400))
        self.assertIn("Zu viele", self.einloesen(code, status=400))                        # auch der richtige wartet jetzt
        zugang._falsch.clear()
        # eine Einladung schaltet kein Gerät frei, und ein Kurzcode öffnet kein Konto
        self.als("", "/api/zugang", {"aktion": "freischalten", "code": code}, 400)
        kurz = self.als(self.admin, "/api/zugang", {"aktion": "code"})["code"]
        self.einloesen(kurz, status=400)
        self.einloesen(code)
        code = self.als(self.admin, "/api/bereich", {"aktion": "code", "id": d["staende"][0]["id"]})["code"]
        self.als(self.admin, "/api/bereich", {"aktion": "loeschen", "id": d["staende"][0]["id"]})
        self.assertIn("abgelaufen", self.einloesen(code, status=400))                      # der Stand ist inzwischen gelöscht

    def test_datei_der_vorigen_version(self):
        """0.99.74 merkte sich genau einen Browser je Stand, bis 0.99.84 hatten Stände von Gästen keinen Namen; solche Dateien laden weiter."""
        gast = self.anfangen()
        self.als(gast, "/api/gefangen", {"spiel": "emerald", "id": 4})
        x = store.load_json(bereich.DATEI, {})["staende"][0]
        g = x.pop("geraete")[0]
        x.pop("name"), x.pop("gast")
        store.save_json(bereich.DATEI, {"staende": [dict(x, summe=g["summe"], sicht="fremd")]})
        self.assertEqual(self.gefangen(gast), [1, 6])
        self.als(gast, "/api/bereich", {"aktion": "zeigen", "sicht": "eigen"})
        self.assertEqual(self.gefangen(gast), [4])
        self.als(gast, "/api/gefangen", {"spiel": "emerald", "id": [1, 6, 7]})
        with self.spaeter(1):                                                             # der erste Besuch schreibt den Namen fest
            self.assertEqual(self.gefangen(gast), [1, 4, 6, 7])
        self.assertEqual([(y["name"], y["gast"]) for y in store.load_json(bereich.DATEI, {})["staende"]], [(f"Gast {x['id'][:4]}", True)])

    def test_ausgeschaltet_gilt_nur_user_db(self):
        gast = self.anfangen()
        self.als(self.admin, "/api/zugang", {"aktion": "ausschalten"})
        self.assertEqual(self.gefangen(gast), [1, 6])
        self.assertIsNone(self.als(gast, "/api/meta")["bereich"])


class Fortschritt(HttpMitDaten):
    """0.69.0: Fortschritt je Spiel und in HOME, nach Generation und Typ; dieselben Zahlen wie „Was fehlt mir noch“."""

    def _fangen(self, spiel, *formen):
        con = db.user()
        con.executemany("INSERT OR IGNORE INTO gefangen (spiel, form, seit) VALUES (?,?,?)", [(spiel, f, "x") for f in formen])
        con.commit()
        con.close()

    def test_zahlen_wie_was_fehlt(self):
        D = abfragen.data()
        g = D.game_by["emerald"]
        formen = sorted(abfragen.vertreter(D, g).values(), key=lambda x: x[0])
        self._fangen("emerald", formen[0][1]["id"], formen[1][1]["id"])
        self._fangen(abfragen.HOME, formen[0][1]["id"])
        d = self.json("/api/fortschritt?spiel=emerald")
        self.assertEqual((d["spiel"], d["gefangen"]), ("emerald", 2))
        self.assertEqual(d["spiele"][0]["kennung"], abfragen.HOME)
        self.assertEqual(sum(x["arten"] for x in d["generationen"]), d["arten"])
        self.assertEqual(sum(x["gefangen"] for x in d["generationen"]), 2)
        self.assertGreaterEqual(sum(x["arten"] for x in d["typen"]), d["arten"])        # zwei Typen zählen doppelt
        for x in d["spiele"]:                                                           # je Spiel wie „Was fehlt mir noch“
            f = self.json(f"/api/fehlt?spiel={x['kennung']}")
            self.assertEqual((x["arten"], x["gefangen"]), (f["arten"], f["gefangen"]), x["kennung"])
            self.assertEqual(len(f["fehlt"]), f["arten"] - f["gefangen"], x["kennung"])
        home = self.json(f"/api/fehlt?spiel={abfragen.HOME}")
        self.assertEqual({w["art"] for x in home["fehlt"] for w in x["wege"]}, {"home"})
        self.assertNotIn(formen[0][1]["art"], {x["art"] for x in home["fehlt"]})
        # jede fehlende Art trägt ihre Generation (Sprung aus dem Fortschritt: #fehlt/gen/N)
        fe = self.json("/api/fehlt?spiel=emerald")["fehlt"]
        je_gen = {x["gen"]: x["arten"] - x["gefangen"] for x in d["generationen"]}
        self.assertEqual({k: v for k, v in je_gen.items() if v}, {k: sum(1 for x in fe if x["gen"] == k) for k in {x["gen"] for x in fe}})
        # HOME gewählt; unbekanntes Spiel: das neueste
        self.assertEqual(self.json(f"/api/fortschritt?spiel={abfragen.HOME}")["gefangen"], 1)
        self.assertEqual(self.json("/api/fortschritt?spiel=gibtsnicht")["spiel"], D.games[-1]["kennung"])
        self.ohne_fehler()



class Jagd(unittest.TestCase):
    """0.70.0: Quoten der Shiny-Jagd (extra/shiny_quoten.json, app/jagd.py) gegen die Werte der Quellen (docs/formeln.md)."""

    def setUp(self):
        self.T = jagd.tabelle()

    def eins_zu(self, spiel, methode, zaehler=0, pin=False, **optionen):
        return jagd.quote(self.T, spiel, methode, zaehler, optionen, pin)["eins_zu"]

    def test_tabelle_in_ordnung(self):
        self.assertEqual(jagd.pruefe(), [])
        self.assertTrue(all(u.startswith("https://") for _, u in self.T["quellen"]))
        kaputt = {"quellen": [], "methoden": {"a": {"name": "A", "farbe": 1, "stufen": [[5, 1], [2, 2]], "quote": "1:99"}},
                  "spiele": {"gibtsnicht": {"nenner": 100, "pin": 0, "methoden": ["b"]}, "the-teal-mask": {"nenner": 4096, "pin": 2, "methoden": ["a"]}}}
        self.assertEqual(len(jagd.pruefe(kaputt)), 8, jagd.pruefe(kaputt))

    def test_bulbapedia_legenden_arceus(self):
        # Bulbapedia „Shiny Pokémon“, Tabellen zu Legenden: Arceus (Wild, Massenausbruch, Massiver Massenausbruch)
        for methode, werte in (("pla_wild", (4096, 2048.25, 1024.38, 819.6, 585.57)), ("pla_ausbruch", (158.02, 152.19, 141.72, 137.02, 128.49)),
                               ("pla_massiv", (315.54, 293.04, 256.47, 241.41, 216.05))):
            got = (self.eins_zu("legends-arceus", methode), self.eins_zu("legends-arceus", methode, forschung=1),
                   self.eins_zu("legends-arceus", methode, forschung=2), self.eins_zu("legends-arceus", methode, pin=True, forschung=1),
                   self.eins_zu("legends-arceus", methode, pin=True, forschung=2))
            for a, b in zip(got, werte):
                self.assertAlmostEqual(a, b, delta=0.01, msg=methode)

    def test_serebii_karmesin_purpur(self):
        # Serebii, Tabelle zu Karmesin und Purpur: Ausbruch 0, 30, 60 mit und ohne Schillerpin, Schillerkraft 1 und 3
        for zaehler, kraft, ohne, mit in ((0, 0, 4096, 1365.67), (30, 0, 2048.25, 1024.38), (60, 0, 1365.67, 819.6), (0, 1, 2048.25, 1024.38),
                                         (30, 1, 1365.67, 819.6), (60, 1, 1024.38, 683.08), (0, 3, 1024.38, 683.08), (30, 3, 819.6, 585.57),
                                         (60, 3, 683.08, 512.44)):
            self.assertAlmostEqual(self.eins_zu("scarlet-violet", "sv_ausbruch", zaehler, kraft=kraft), ohne, delta=0.01)
            self.assertAlmostEqual(self.eins_zu("scarlet-violet", "sv_ausbruch", zaehler, pin=True, kraft=kraft), mit, delta=0.01)
        self.assertAlmostEqual(self.eins_zu("the-teal-mask", "masuda", pin=True), 512.44, delta=0.01)     # Erweiterung wie das Hauptspiel

    def test_ketten_und_kombo(self):
        # SOS-Kette (Bulbapedia) und Fang-Kombo (dieselbe Tabelle steht in extra/spielwissen.json)
        for zaehler, ohne, mit in ((10, 4096, 1365.67), (11, 819.6, 585.57), (21, 455.56, 372.82), (31, 315.54, 273.53)):
            self.assertAlmostEqual(self.eins_zu("sun-moon", "sos", zaehler), ohne, delta=0.01)
            self.assertAlmostEqual(self.eins_zu("ultra-sun-ultra-moon", "sos", zaehler, pin=True), mit, delta=0.01)
        with open(abfragen.WISSEN, encoding="utf-8") as fh:
            tab = json.load(fh)["lets-go-pikachu-lets-go-eevee"]["kombo"]["schillernd"]
        for zeile, zaehler in zip(tab, (0, 11, 21, 31)):
            got = [self.eins_zu("lets-go-pikachu-lets-go-eevee", "kombo", zaehler, pin=pin, parfuem=lp) for pin, lp in ((0, 0), (0, 1), (1, 0), (1, 1))]
            self.assertEqual([int(x) for x in got], [int(x.split(":")[1]) for x in zeile[1:]], zeile[0])
        # Schwert/Schild, Besiegte derselben Art (Bulbapedia): 1, 50, 100, 200, 300, 500
        for zaehler, ohne, mit in ((1, 2048.25, 1024.38), (50, 1365.67, 819.6), (100, 1024.38, 683.08), (200, 819.6, 585.57),
                                   (300, 683.08, 512.44), (500, 585.57, 455.56)):
            self.assertAlmostEqual(self.eins_zu("sword-shield", "besiegt", zaehler), ohne, delta=0.01)
            self.assertAlmostEqual(self.eins_zu("the-isle-of-armor", "besiegt", zaehler, pin=True), mit, delta=0.01)

    def test_werte_der_quelle_als_bruch(self):
        # Wo die Quelle n/Nenner schreibt, rechnet der Pokédex mit n Würfen: höchstens 0,5 % Unterschied
        for spiel, methode, zaehler, bruch in (("platinum", "masuda4", 0, 8192 / 5), ("black-white", "masuda", 0, 8192 / 6),
                                               ("x-y", "masuda", 0, 4096 / 6), ("x-y", "kettenangeln", 20, 4096 / 41),
                                               ("black-2-white-2", "zufall", 0, 8192 / 3)):
            got = self.eins_zu(spiel, methode, zaehler, pin=spiel == "black-2-white-2")
            self.assertLess(abs(got / bruch - 1), 0.005, (spiel, methode))
        self.assertEqual(self.eins_zu("x-y", "kettenangeln", 20), self.eins_zu("x-y", "kettenangeln", 500))     # ab 20 gleich
        self.assertAlmostEqual(self.eins_zu("diamond-pearl", "radar4", 40), 8192 / 41, delta=0.01)
        q = jagd.quote(self.T, "diamond-pearl", "radar4", 39)
        self.assertEqual((q["eins_zu"], q["wuerfe"], len(q["hinweise"])), (8192, 1, 1))                    # vor 40: Untergrenze, gesagt
        self.assertEqual(self.eins_zu("the-crown-tundra", "dynamax", pin=True), 100)
        q = jagd.quote(self.T, "brilliant-diamond-shining-pearl", "radar_bdsp", 40, pin=True)
        self.assertEqual((q["eins_zu"], q["wuerfe"], len(q["hinweise"])), (99, None, 1))                   # Schillerpin nicht belegt
        self.assertEqual(self.eins_zu("black-white", "zufall", pin=True), 8192)                            # ohne Schillerpin im Spiel
        for spiel in ("red-blue", "colosseum", "champions", "pokopia", spiele.HOME):
            self.assertIsNone(jagd.methoden(self.T, spiel), spiel)
        with self.assertRaises(ValueError):
            jagd.quote(self.T, "emerald", "masuda", 0)

    def test_bis_jetzt(self):
        p = 1 / 4096
        self.assertAlmostEqual(jagd.schon(self.T, "x-y", "zufall", 4096), 1 - (1 - p) ** 4096, places=12)
        self.assertEqual(jagd.schon(self.T, "x-y", "zufall", 0), 0)
        # Kettenangeln: jede Begegnung mit ihrer eigenen Quote, Begegnung k beim Zählerstand k
        erwartet = 1.0
        for k in range(30):
            erwartet *= 1 - jagd.quote(self.T, "x-y", "kettenangeln", k)["p"]
        self.assertAlmostEqual(jagd.schon(self.T, "x-y", "kettenangeln", 30), 1 - erwartet, places=12)
        erwartet = 1.0
        for k in range(120):
            erwartet *= 1 - jagd.quote(self.T, "sword-shield", "besiegt", k, None, True)["p"]
        self.assertAlmostEqual(jagd.schon(self.T, "sword-shield", "besiegt", 120, None, True), 1 - erwartet, places=12)


class JagdHttp(HttpMitDaten):
    """0.70.0: Jagden über die Schnittstelle: anlegen, zählen, ändern, abschließen, sichern und zurückspielen."""

    def test_ablauf(self):
        form = next(i for i, f in abfragen.data().forms.items() if f["relevant"])
        d = self.json("/api/jagd?spiel=x-y")
        self.assertEqual((d["nenner"], d["pin"], d["jagden"], [m["id"] for m in d["methoden"]]), (4096, True, [], ["zufall", "masuda", "kettenangeln"]))
        j = self.json("/api/jagd", {"spiel": "x-y", "form": form, "methode": "kettenangeln"})
        self.assertEqual((j["zaehler"], j["eins_zu"], j["schon"], j["name"]), (0, 4096, 0, abfragen.data().forms[form]["name"]))
        for _ in range(3):
            j = self.json("/api/jagd/zaehlen", {"id": j["id"], "plus": 1})
        self.assertEqual((j["zaehler"], j["wuerfe"]), (3, 7))
        self.assertAlmostEqual(j["schon"], round(jagd.schon(jagd.tabelle(), "x-y", "kettenangeln", 3), 4))
        self.assertEqual(self.json("/api/jagd/zaehlen", {"id": j["id"], "plus": -10})["zaehler"], 0)       # nie unter 0
        j = self.json("/api/jagd/zaehlen", {"id": j["id"], "wert": 25})
        j = self.json("/api/jagd", {"id": j["id"], "pin": True, "angeheftet": True, "notiz": "  Route   8 "})
        self.assertEqual((j["wuerfe"], j["pin"], j["angeheftet"], j["notiz"], j["zaehler"]), (43, True, True, "Route 8", 25))
        self.json("/api/jagd", {"id": j["id"], "methode": "sos"}, status=400)                             # nicht in X/Y
        self.json("/api/jagd", {"spiel": "red-blue", "form": form, "methode": "zufall"}, status=400)     # Generation 1
        self.assertIn("Generation 1", self.json("/api/jagd?spiel=red-blue")["text"])
        self.json("/api/jagd/zaehlen", {"id": 9999, "plus": 1}, status=400)
        # gefunden: abgeschlossen, schillernd und gefangen gesetzt; wieder aufnehmen lässt die Marken stehen
        self.json("/api/jagd", {"id": j["id"], "gefunden": True})
        d = self.json("/api/jagd?spiel=x-y")
        self.assertEqual((len(d["jagden"]), len(d["gefunden"]), d["gefunden"][0]["zaehler"]), (0, 1, 25))
        self.assertIn(form, self.json("/api/schillernd?spiel=x-y"))
        self.assertIn(form, self.json("/api/gefangen?spiel=x-y"))
        self.json("/api/jagd", {"id": j["id"], "gefunden": False})
        self.assertEqual(len(self.json("/api/jagd?spiel=x-y")["jagden"]), 1)
        self.assertIn(form, self.json("/api/schillernd?spiel=x-y"))
        # Shiny-Sperre steht an der Jagd
        with im_paket(abfragen, "shiny_locks", return_value={"tausch": [], "nie": [form], "gen1": False}):
            self.assertEqual(self.json("/api/jagd?spiel=x-y")["jagden"][0]["sperre"], "nie")
        # Sicherung: enthalten; zurückgespielt gleich; eine ältere Sicherung ohne Jagden lässt sie stehen
        exp = self.json("/api/export")
        self.assertEqual([(x["form"], x["zaehler"], x["methode"], x["pin"]) for x in exp["jagden"]], [(form, 25, "kettenangeln", 1)])
        self.json("/api/jagd/loeschen", {"id": j["id"]})
        self.assertEqual(self.json("/api/restore", exp)["jagden"], 1)
        z = self.json("/api/jagd?spiel=x-y")["jagden"][0]
        self.assertEqual((z["zaehler"], z["notiz"], z["wuerfe"]), (25, "Route 8", 43))
        alt = {k: v for k, v in exp.items() if k != "jagden"}
        self.json("/api/restore", alt)
        self.assertEqual(len(self.json("/api/jagd?spiel=x-y")["jagden"]), 1)
        self.ohne_fehler()



class Nuzlocke(HttpMitDaten):
    """0.73.0: Nuzlocke-Lauf in Smaragd der Mini-Welt: Gebiete aus den Fundorten, erste Begegnung je Gebiet, Dupes-Klausel
    über die Entwicklungsreihe (Rankel sperrt Keimling), Levelgrenze aus den Bossen (Erfunda 14, Kieselmo 25; Rückkampf und
    Rivale zählen nicht), Friedhof, Sicherung und Rückspielen."""

    def setUp(self):
        super().setUp()
        self.form = {f["art"]: i for i, f in abfragen.data().forms.items() if f["standard"]}

    def begegnung(self, lauf, code=200, **kw):
        return self.json("/api/nuzlocke/begegnung", dict(kw, lauf=lauf), status=code)

    def test_ablauf(self):
        d = self.json("/api/nuzlocke?spiel=emerald")
        self.assertEqual((d["lauf"], d["laeufe"]), (None, []))
        self.assertEqual([r["id"] for r in d["regeln_liste"]], ["dupes", "shiny", "geschenke", "levelgrenze", "spitznamen", "niederlage", "typen"])
        L = self.json("/api/nuzlocke", {"spiel": "emerald", "name": "  Testlauf  "})["lauf"]
        orte = {g["ort"]: g for g in L["gebiete"]}
        self.assertEqual(L["name"], "Testlauf")
        self.assertEqual(sorted(m["id"] for m in orte["Nebelwiese"]["mons"]), [self.form[1], self.form[8]])
        self.assertEqual([(b["name"], b["level"]) for b in L["bosse"]], [("Erfunda", 14), ("Kieselmo", 25), ("Gipfelchamp", 60)])
        self.assertEqual((L["grenze"]["level"], L["grenze"]["boss"]["name"], L["hinweise"]), (14, "Erfunda", []))
        lid = L["id"]
        # erste Begegnung, eine zweite im selben Gebiet geht nicht
        L = self.begegnung(lid, ort="Nebelwiese", form=self.form[8], status="team", level=15, spieler=2)["lauf"]
        self.assertEqual([(b["name"], b["ort"], b["spieler"], b["partner"]) for b in L["team"]], [("Zappel", "Nebelwiese", 1, None)])
        self.assertEqual((orte["Nebelwiese"]["erste"], L["modus"]), ([None], "solo"))
        self.assertEqual([len(g["erste"]) for g in L["gebiete"] if g["ort"] == "Nebelwiese"], [1])
        self.assertIn("Ohne Spitznamen: Zappel.", L["hinweise"])
        self.assertIn("Über der Levelgrenze 14 (Erfunda): Zappel.", L["hinweise"])
        self.assertIn("schon eine erste Begegnung", self.begegnung(lid, 400, ort="Nebelwiese", form=self.form[1])["error"])
        n = L["team"][0]["n"]
        L = self.begegnung(lid, n=n, spitzname="  Funki ")["lauf"]
        self.assertEqual((L["team"][0]["spitzname"], L["team"][0]["level"]), ("Funki", 15))
        # Dupes-Klausel: ein geschenktes Rankel sperrt Keimling (dieselbe Entwicklungsreihe), bei „art“ nicht mehr
        L = self.begegnung(lid, form=self.form[2], extra="geschenk", status="box", spitzname="Ranko")["lauf"]
        self.assertEqual([b["name"] for b in L["extras"]], ["Rankel"])
        sperre = lambda L: {m["name"]: m["gesperrt"][0] for g in L["gebiete"] for m in g["mons"] if g["ort"] == "Kieselbucht" or m["name"] == "Keimling"}
        self.assertEqual(sperre(L)["Keimling"], "schon gefangen: Rankel")
        d = self.json("/api/nuzlocke", {"id": lid, "regeln": {"dupes": "art", "unbekannt": 1, "shiny": "vielleicht"}})
        regel, L = {r["id"]: r["wert"] for r in d["regeln_liste"]}, d["lauf"]
        self.assertEqual((sperre(L)["Keimling"], regel["dupes"], regel["shiny"]), ("", "art", "ja"))
        # Levelgrenze: Erfunda besiegt, dann Kieselmo; Zappel liegt darunter
        erfunda = L["bosse"][0]["id"]
        L = self.json("/api/nuzlocke", {"id": lid, "besiegt": {"trainer": erfunda, "ja": True}})["lauf"]
        self.assertEqual((L["grenze"]["level"], L["grenze"]["ueber"], L["bosse"][0]["besiegt"]), (25, [], True))
        self.assertFalse(any("Levelgrenze" in h for h in L["hinweise"]))
        # Friedhof: beide tot, dann lebt keiner mehr
        L = self.begegnung(lid, n=n, status="tot")["lauf"]
        L = self.begegnung(lid, n=L["box"][0]["n"], status="tot")["lauf"]
        self.assertEqual(([b["name"] for b in L["friedhof"]], L["team"], L["box"]), (["Zappel", "Rankel"], [], []))
        self.assertIn("Kein Pokémon lebt mehr: der Lauf ist vorbei.", L["hinweise"])
        # falsche Angaben
        self.begegnung(lid, 400, ort="Kieselbucht", form="x")
        self.begegnung(lid, 400, ort="Kieselbucht", form=self.form[6], level=101)
        self.begegnung(lid, 400, form=self.form[6])                                          # erste Begegnung ohne Gebiet
        self.begegnung(lid, 400, ort="Kieselbucht", form=self.form[6], status="verschollen")
        self.json("/api/nuzlocke?spiel=emerald&lauf=abc", status=400)
        self.json("/api/nuzlocke", {"id": lid, "status": "vielleicht"}, status=400)
        self.begegnung(9999, 400, ort="Kieselbucht", form=self.form[6])
        # Sicherung: enthalten; zurückgespielt gleich; eine ältere Sicherung ohne Läufe lässt sie stehen
        exp = self.json("/api/export")
        self.assertEqual([(x["name"], len(x["begegnungen"]), x["besiegt"]) for x in exp["nuzlocke"]], [("Testlauf", 2, [erfunda])])
        self.json("/api/nuzlocke/loeschen", {"id": lid})
        self.assertEqual(self.json("/api/nuzlocke?spiel=emerald")["laeufe"], [])
        self.assertEqual(self.json("/api/restore", exp)["nuzlocke"], 1)
        d = self.json("/api/nuzlocke?spiel=emerald")
        L = d["lauf"]
        self.assertEqual(([b["spitzname"] for b in L["friedhof"]], d["regeln_liste"][0]["wert"], L["grenze"]["level"]), (["Funki", "Ranko"], "art", 25))
        self.json("/api/restore", {k: v for k, v in exp.items() if k != "nuzlocke"})
        self.assertEqual(len(self.json("/api/nuzlocke?spiel=emerald")["laeufe"]), 1)
        kaputt = dict(exp, nuzlocke=[dict(exp["nuzlocke"][0], begegnungen=[{"ort": "X", "form": "nix"}])])
        self.json("/api/restore", kaputt, status=400)
        self.ohne_fehler()

    def test_spiel_ohne_daten(self):
        L = self.json("/api/nuzlocke", {"spiel": "red-blue"})["lauf"]
        self.assertEqual((L["gebiete"], L["bosse"], L["grenze"]), ([], [], None))
        self.assertEqual(len(L["hinweise"]), 2)                     # keine Fundorte, keine Bosse
        L = self.begegnung(L["id"], ort="Route 1 (von Hand)", form=self.form[6])["lauf"]
        self.assertEqual([g["ort"] for g in L["gebiete"]], ["Route 1 (von Hand)"])
        self.json("/api/nuzlocke", {"name": "ohne Spiel"}, status=400)
        self.json("/api/nuzlocke", {"spiel": "emerald", "modus": "trio"}, status=400)
        self.ohne_fehler()

    def test_soul_link(self):
        """0.74.0: zwei Spieler, gekoppelte erste Begegnungen je Gebiet: Tod, Team und Box gelten für beide, ein verpasster Fang
        schickt den Partner in die Box; Dupes je Spieler; Typen getrennt; Namen der Spieler in der Sicherung."""
        f = self.form
        d = self.json("/api/nuzlocke", {"spiel": "emerald", "name": "Duo", "modus": "soullink"})
        L, lid = d["lauf"], d["lauf"]["id"]
        self.assertEqual((L["modus"], L["spieler"]), ("soullink", ["Spieler 1", "Spieler 2"]))
        L = self.json("/api/nuzlocke", {"id": lid, "spieler": ["  Rot ", ""]})["lauf"]
        self.assertEqual(L["spieler"], ["Rot", "Spieler 2"])
        L = self.begegnung(lid, spieler=1, ort="Nebelwiese", form=f[8], spitzname="Funki")["lauf"]
        self.assertIn("Im Team ohne Partner im Team: Funki (Rot, Nebelwiese: Partner fehlt noch).", L["hinweise"])
        L = self.begegnung(lid, spieler=2, ort="Nebelwiese", form=f[1], spitzname="Keimi")["lauf"]
        a, b = sorted(L["team"], key=lambda x: x["spieler"])
        self.assertEqual((a["partner"], b["partner"]), (b["n"], a["n"]))
        self.assertFalse(any("ohne Partner" in h for h in L["hinweise"]))
        neb = next(g for g in L["gebiete"] if g["ort"] == "Nebelwiese")
        self.assertEqual([x["name"] for x in neb["erste"]], ["Zappel", "Keimling"])
        self.begegnung(lid, 400, spieler=2, ort="Nebelwiese", form=f[8])
        self.begegnung(lid, 400, spieler=3, ort="Kieselbucht", form=f[6])
        # Dupes je Spieler: die Fänge des anderen zählen nicht, die eigene Begegnung sperrt sich nicht selbst
        L = self.json("/api/nuzlocke", {"id": lid, "regeln": {"dupes": "art"}})["lauf"]
        self.assertEqual({m["name"]: m["gesperrt"] for m in next(g for g in L["gebiete"] if g["ort"] == "Nebelwiese")["mons"]},
                         {"Keimling": ["", ""], "Zappel": ["", ""]})
        # Kopplung: Box, Team, Tod gelten für beide
        L = self.begegnung(lid, n=a["n"], status="box")["lauf"]
        self.assertEqual(([x["name"] for x in L["box"]], L["team"]), (["Zappel", "Keimling"], []))
        L = self.begegnung(lid, n=b["n"], status="team")["lauf"]
        self.assertEqual(len(L["team"]), 2)
        L = self.begegnung(lid, n=a["n"], status="tot")["lauf"]
        self.assertEqual(([x["spitzname"] for x in L["friedhof"]], L["team"]), (["Funki", "Keimi"], []))
        self.assertIn("Rot: Kein Pokémon lebt mehr: der Lauf ist vorbei.", L["hinweise"])
        # verpasster Fang: der Partner kommt in die Box
        L = self.begegnung(lid, spieler=1, ort="Kieselbucht", form=f[6], spitzname="Tropf")["lauf"]
        n2 = self.begegnung(lid, spieler=2, ort="Kieselbucht", form=f[6], status="team")["lauf"]["team"][-1]["n"]
        L = self.begegnung(lid, n=n2, status="verpasst")["lauf"]
        self.assertEqual(([x["spitzname"] for x in L["box"]], L["team"]), (["Tropf"], []))
        # Typen getrennt: Geschenke ohne Partner, Wasser in beiden Teams
        self.begegnung(lid, spieler=1, form=f[6], extra="geschenk", spitzname="A")
        L = self.begegnung(lid, spieler=2, form=f[7], extra="geschenk", spitzname="B")["lauf"]
        self.assertFalse(any("Typen in beiden" in h or "ohne Partner" in h for h in L["hinweise"]))
        L = self.json("/api/nuzlocke", {"id": lid, "regeln": {"typen": "getrennt"}})["lauf"]
        self.assertIn("Typen in beiden Teams: Wasser.", L["hinweise"])
        # Sicherung: Modus, Spieler und Kopplung bleiben
        exp = self.json("/api/export")
        self.json("/api/nuzlocke/loeschen", {"id": lid})
        self.json("/api/restore", exp)
        L = self.json("/api/nuzlocke?spiel=emerald")["lauf"]
        self.assertEqual((L["modus"], L["spieler"], sorted(x["spitzname"] for x in L["friedhof"])), ("soullink", ["Rot", "Spieler 2"], ["Funki", "Keimi"]))
        self.ohne_fehler()


class Tausch(HttpMitDaten):
    """0.71.0: Tauschliste aus „Was fehlt mir noch“: andere Edition (mit Kette), Tausch-Entwicklung, ohne Weg; Biete."""

    def test_editionen_der_welt(self):
        # In X gibt es Keimling nur in X und Glutli nur in Y (Mini-Welt, Lichterhain)
        D = abfragen.data()
        name = {f["art"]: f["name"] for f in D.forms.values() if f["standard"]}
        d = self.json("/api/tausch?spiel=x-y&edition=X")
        gr = {g["id"]: g["rows"] for g in d["gruppen"]}
        self.assertEqual([x["name"] for x in gr["edition"]], [name[4]])
        self.assertEqual([(x["name"], x["hast"]) for x in d["biete"]], [(name[1], False)])
        self.assertIn(f"Suche, nur in Y:\n- #{gr['edition'][0]['dexk']}{gr['edition'][0]['nr']} {name[4]}", d["text"])
        self.assertIn("(noch nicht gefangen)", d["text"])
        keimling = next(i for i, f in D.forms.items() if f["art"] == 1 and f["standard"])
        self.json("/api/gefangen", {"spiel": "x-y", "id": keimling})
        self.assertEqual(self.json("/api/tausch?spiel=x-y&edition=X")["biete"][0]["hast"], True)
        y = self.json("/api/tausch?spiel=x-y&edition=Y")
        self.assertEqual([x["name"] for x in y["gruppen"][0]["rows"]], [])          # Keimling ist gefangen: fehlt nicht
        self.assertEqual([x["name"] for x in y["biete"]], [name[4]])
        # ohne Edition: Hinweis, nichts zu bieten; HOME: nur ein Hinweis; Spiel ohne Editionen in den Fundorten
        ohne = self.json("/api/tausch?spiel=x-y")
        self.assertEqual((ohne["gruppen"][0]["rows"], ohne["biete"]), ([], []))
        self.assertIn("Edition", ohne["hinweis"])
        self.assertEqual(self.json(f"/api/tausch?spiel={abfragen.HOME}")["gruppen"], [])
        self.assertIn("keine Editionen", self.json("/api/tausch?spiel=red-blue&edition=Rot")["hinweis"])
        self.ohne_fehler()

    def test_gruppen(self):
        # erfundene Antwort von „Was fehlt mir noch“: 1 nur in der anderen Edition, 2 „Ei von 3“, und 3 gibt es auch nur dort
        # (also Tausch), 4 Tausch-Entwicklung mit Vorstufe da, 5 ohne Weg, 6 wild hier und dort (kein Tausch)
        D = abfragen.data()
        f = {a: next(i for i, x in D.forms.items() if x["art"] == a and x["standard"]) for a in range(1, 8)}
        x = lambda a, weg, *wege: {"art": a, "id": f[a], "name": f"P{a}", "nr": a, "dexk": "", "typen": [], "legendaer": False,
                                   "weg": weg, "wege": list(wege)}
        fehlt = [x(1, "edition", {"art": "edition", "text": "nur in Y: tauschen"}),
                 x(2, "zucht", {"art": "zucht", "text": "Ei von P3", "von": f[3]}, {"art": "edition", "text": "nur in Y: tauschen"}),
                 x(3, "edition", {"art": "edition", "text": "nur in Y: tauschen"}),
                 x(4, "jetzt", {"art": "tausch", "text": "aus P7", "von": f[7], "hast": True}),
                 x(5, "unklar", {"art": "unklar", "text": "kein Fundort"}),
                 x(6, "wild", {"art": "wild", "text": "Wiese"}, {"art": "edition", "text": "nur in Y: tauschen"})]
        antwort = {"spiel": "x-y", "editionen": ["X", "Y"], "edition": "X", "arten": 9, "gefangen": 3, "fehlt": fehlt}
        with im_paket(abfragen, "missing", return_value=antwort):
            d = abfragen.tauschliste({"spiel": "x-y", "edition": "X"})
        gr = {g["id"]: [r["name"] for r in g["rows"]] for g in d["gruppen"]}
        self.assertEqual(gr, {"edition": ["P1", "P2", "P3"], "tausch": ["P4"], "unklar": ["P5"]})
        self.assertNotIn("P5", d["text"])                                                # „ohne Weg“ nicht zum Kopieren
        self.assertIn("Suche, entwickelt sich durch Tausch:\n- #4 P4", d["text"])



class Eikette(HttpMitDaten):
    """0.72.0: Ei-Attacken-Kette in der Mini-Welt: Zappel bekommt Kraftschub von Lohrax (Ei-Gruppe Feld), Keimling von Rankel
    aus der eigenen Familie, in Karmesin/Purpur per Spiegelkraut von jedem, der Kraftschub kann."""

    def setUp(self):
        super().setUp()
        D, con = abfragen.data(), db.game()
        self.mv = {k: i for i, k in con.execute("SELECT id, kennung FROM attacke")}
        con.close()
        self.form = {f["art"]: i for i, f in D.forms.items() if f["standard"]}
        self.name = {f["art"]: f["name"] for f in D.forms.values() if f["standard"]}

    def kette(self, spiel, art, attacke, status=200):
        return self.json(f"/api/eikette?spiel={spiel}&id={self.form[art]}&attacke={self.mv[attacke]}", status=status)

    def test_faelle(self):
        n = self.name
        d = self.kette("x-y", 8, "kraftschub")
        self.assertEqual((d["art"], d["modus"], [x["name"] for x in d["kette"]]), ("kette", "zucht", [n[5], n[8]]))
        self.assertEqual((d["kette"][0]["wie"], d["kette"][1]["wie"], d["kette"][1]["gruppe"]), ("Level 36", "Ei", "Feld"))
        self.assertIn(f"{n[5]} (♂) mit {n[8]} (♀) züchten, Ei-Gruppe Feld", d["text"])
        self.assertEqual([x["name"] for x in self.kette("emerald", 8, "kraftschub")["kette"]], [n[5], n[8]])
        k = self.kette("x-y", 1, "kraftschub")                                  # Vater aus der eigenen Familie
        self.assertEqual([x["name"] for x in k["kette"]], [n[2], n[1]])
        self.assertEqual([x["name"] for x in k["alternativen"]], [n[3]])
        sv = self.kette("scarlet-violet", 8, "kraftschub")                     # Spiegelkraut: ohne Ei-Gruppe
        self.assertEqual((sv["modus"], sv["kette"][-1]["wie"]), ("spiegelkraut", "Spiegelkraut"))
        self.assertIn(sv["kette"][0]["name"], {n[2], n[3], n[5], n[10]})
        self.assertEqual(self.kette("x-y", 5, "kraftschub")["art"], "selbst")
        self.assertEqual(self.kette("x-y", 8, "urknall")["art"], "keine_ei")
        self.assertEqual(self.kette("legends-arceus", 8, "kraftschub")["art"], "keine_ei")   # dort keine Ei-Attacken
        self.assertEqual(self.kette("x-y", 4, "nachtklaue")["art"], "keine_kette")          # nur Dornwald, andere Ei-Gruppe
        self.assertEqual(self.kette("x-y", 11, "schnellhieb")["art"], "nicht_vererbbar")   # geschlechtslos: nur mit Ditto
        self.assertEqual(self.kette("scarlet-violet", 11, "schnellhieb")["art"], "kette")   # Spiegelkraut geht trotzdem
        # gefangene zuerst: mit gefangenem Dornwald steht er am Anfang, Rankel unter den Alternativen
        self.json("/api/gefangen", {"spiel": "x-y", "id": self.form[3]})
        k = self.kette("x-y", 1, "kraftschub")
        self.assertEqual(([x["name"] for x in k["kette"]], k["kette"][0]["gefangen"]), ([n[3], n[1]], True))
        self.kette("x-y", 8, "kraftschub")
        self.json("/api/eikette?spiel=x-y&id=abc&attacke=1", status=400)
        self.json(f"/api/eikette?spiel=x-y&id=99999&attacke={self.mv['kraftschub']}", status=404)
        self.ohne_fehler()

    def test_profil(self):
        self.assertEqual(spiele.profil("the-teal-mask")["eiattacken"], "spiegelkraut")      # Erweiterung wie das Hauptspiel
        self.assertEqual(spiele.profil("sword-shield")["eiattacken"], "zucht")


class HomeBoxen(HttpMitDaten):
    """0.75.0: HOME-Boxen: Living Dex nach Nationaldex in Boxen zu 30, Lücken, woher ein fehlendes Pokémon kommt."""
    HOME = "pokemon-home"

    def _marke(self, tabelle, spiel, *formen):
        for f in formen:
            self.json(f"/api/{tabelle}", {"spiel": spiel, "id": f})

    def test_arten(self):
        self._marke("gefangen", self.HOME, 10002)                  # Hisui-Flutor: belegt den Platz der Art Flutor
        self._marke("gefangen", "emerald", 1)
        d = self.json("/api/home")
        self.assertEqual((d["modus"], d["shiny"], d["box"], d["spalten"]), ("arten", False, 30, 6))
        self.assertEqual((d["eintraege"], d["belegt"], d["fehlt"], d["boxen_noetig"]), (len(minidb.ARTEN), 1, len(minidb.ARTEN) - 1, 1))
        self.assertEqual(d["plaene"], {"basis": 30, "premium": 9000})
        self.assertEqual(d["frei"], 9000 - len(minidb.ARTEN))
        b = d["boxen"][0]
        self.assertEqual((b["nr"], b["von"], b["bis"], b["belegt"]), (1, 1, 14, 1))
        x = {p["art"]: p for p in b["plaetze"]}
        self.assertEqual((x[7]["id"], x[7]["hat"], x[7]["platz"], x[7]["reihe"], x[7]["spalte"]), (7, True, 7, 2, 1))
        smaragd = abfragen.data().game_by["emerald"]["name"]
        self.assertEqual((x[1]["hat"], x[1]["in"]), (False, [smaragd]))      # aus Smaragd übertragbar
        self.assertEqual(x[2]["in"], [])
        self.assertEqual(self.json("/api/home?modus=gibtsnicht")["modus"], "arten")

    def test_formen_und_shiny(self):
        self._marke("schillernd", self.HOME, 10002)                # setzt auch gefangen
        d = self.json("/api/home?modus=formen")
        ids = [p["id"] for b in d["boxen"] for p in b["plaetze"]]
        self.assertEqual(ids.index(10002), ids.index(7) + 1)            # die Form folgt ihrer Art
        self.assertNotIn(10001, ids)                                    # Mega: lagert HOME nicht
        self.assertNotIn(10003, ids)                                    # nur optisch anders: kennt der Pokédex nicht
        self.assertEqual((d["eintraege"], d["ausgenommen"], d["belegt"]), (len(minidb.ARTEN) + 1, 1, 1))
        s = self.json("/api/home?modus=formen&shiny=1")
        self.assertEqual((s["shiny"], s["belegt"]), (True, 1))
        self.json("/api/gefangen", {"spiel": self.HOME, "id": 3})
        self.assertEqual(self.json("/api/home?shiny=1")["belegt"], 1)    # gefangen allein ist nicht schillernd
        self.assertEqual(self.json("/api/home")["belegt"], 2)

    def test_spielbar_im_kampfspiel(self):
        """0.99.110: Punkt „spielbar in Champions“: Kader des Kampfspiels, ohne Mega, mit dem Namen der Form, die antreten kann."""
        self._marke("gefangen", self.HOME, 3, 7)
        D = abfragen.data()
        champions = D.game_by["champions"]
        plaetze = lambda d: {p["id"]: p["kampf"] for b in d["boxen"] for p in b["plaetze"] if p["kampf"]}
        d = self.json("/api/home")
        self.assertEqual(plaetze(d), {3: ["Dornwald"], 9: ["Donnrik"], 12: ["Urdrache"]})
        self.assertEqual(d["kampfspiel"], {"name": champions["name"], "spielbar": 3, "vorhanden": 1})
        self.assertEqual(self.json("/api/home?shiny=1")["kampfspiel"]["vorhanden"], 0)
        # nur die Hisui-Form einer Art im Kader: der Platz der Art nennt sie, und erst ihre eigene Marke zählt als vorhanden
        kader = {**D.in_game[champions["id"]], 10002: next(iter(D.in_game[champions["id"]].values()))}
        with mock.patch.dict(D.in_game, {champions["id"]: kader}):
            d = self.json("/api/home")
            self.assertEqual((plaetze(d)[7], d["kampfspiel"]["spielbar"], d["kampfspiel"]["vorhanden"]), (["Hisui-Flutor"], 4, 1))
            self._marke("gefangen", self.HOME, 10002)
            self.assertEqual(self.json("/api/home")["kampfspiel"]["vorhanden"], 2)
            f = self.json("/api/home?modus=formen")
            self.assertEqual((sorted(plaetze(f)), f["kampfspiel"]["vorhanden"]), ([3, 9, 12, 10002], 2))
        c = self.json("/api/home?spiel=champions")                   # im Kampfspiel selbst sagt die Marke nichts
        self.assertEqual((c["kampfspiel"], plaetze(c)), (None, {}))
        for g in D.games:                                            # Spiele ohne Weg über HOME dorthin: keine Marke
            weg = any(spiele.home_weg(g["kennung"], "champions", a) for a in (3, 7, 9, 12))
            if not weg:
                self.assertEqual(abfragen.spielbar_im_kampf(D, g["kennung"]), (None, {}), g["kennung"])

    def test_im_spiel(self):
        """0.91.0: Boxen des gewählten Spiels: sein Pokédex mit Nummer im Spiel, Marken des Spiels, anderswo auch HOME."""
        D = abfragen.data()
        g = D.game_by["emerald"]
        rep = abfragen.vertreter(D, g)
        self._marke("gefangen", "emerald", rep[min(rep, key=lambda a: rep[a][0])][1]["id"])
        zweite = sorted(rep, key=lambda a: rep[a][0])[1]
        self._marke("gefangen", self.HOME, rep[zweite][1]["id"])
        d = self.json("/api/home?spiel=emerald")
        self.assertEqual((d["spiel"], d["spiel_name"], d["in_home"]), ("emerald", g["name"], False))
        self.assertEqual((d["eintraege"], d["belegt"]), (len(rep), 1))
        plaetze = [x for b in d["boxen"] for x in b["plaetze"]]
        self.assertEqual([x["nr"] for x in plaetze], sorted(rep[a][2] for a in rep))      # Reihenfolge und Nummer des Spiels
        self.assertEqual(d["boxen"][0]["von"], plaetze[0]["nr"])
        # 0.99.33: Smaragd empfängt nichts aus HOME: kein „übertragbar“, nichts gestrichelt
        self.assertEqual((plaetze[1]["hat"], plaetze[1]["in"], d["empfaengt"], d["anderswo"]), (False, [], False, []))
        self.assertEqual((plaetze[0]["marken"], plaetze[1]["marken"]), ([plaetze[0]["id"]], []))         # 0.93.0: zum Übertragen
        # Arten: marken nennt die markierte Form, auch wenn der Platz eine andere zeigt (Hisui-Flutor auf dem Platz von Flutor)
        self._marke("gefangen", self.HOME, 10002)
        x = {p["art"]: p for b in self.json("/api/home")["boxen"] for p in b["plaetze"]}
        self.assertEqual((x[7]["id"], x[7]["marken"]), (7, [10002]))
        self.json("/api/uebertragen", {"von": self.HOME, "nach": "emerald", "ids": x[7]["marken"]})
        self.assertNotIn(10002, self.json("/api/gefangen?spiel=" + self.HOME))
        h = self.json("/api/home?spiel=pokemon-home")
        self.assertEqual((h["spiel"], h["in_home"], h["eintraege"]), (self.HOME, True, len(minidb.ARTEN)))
        self.assertEqual(self.json("/api/home?spiel=emerald&modus=formen")["spiel"], "emerald")
        self.assertIn(abfragen.data().game_by["emerald"]["name"], [u["spiel"] for u in h["ueber"]])     # nur über Transfer und Bank
        # Karmesin/Purpur empfängt aus HOME; Legenden: Z-A gibt nichts an ältere Spiele ab
        self._marke("gefangen", self.HOME, 1)
        self._marke("gefangen", "legends-za", 4)
        k = {p["art"]: p for b in self.json("/api/home?spiel=scarlet-violet")["boxen"] for p in b["plaetze"]}
        self.assertEqual(k[1]["in"], ["Pokémon HOME", g["name"]])          # aus Smaragd über Transfer und Bank
        self.assertEqual(k[4]["in"], [])

    def test_shiny_gesperrt(self):
        """0.99.34: Schillernd übertragbar nur, wo es im Spiel schillernd geben kann (Shiny-Sperre „nie“: kein Hinweis)."""
        D = abfragen.data()
        rep = abfragen.vertreter(D, D.game_by["scarlet-violet"])
        f1 = rep[1][1]["id"]
        self._marke("schillernd", self.HOME, f1)
        frei = {p["art"]: p for b in self.json("/api/home?spiel=scarlet-violet&shiny=1")["boxen"] for p in b["plaetze"]}
        self.assertEqual(frei[1]["in"], ["Pokémon HOME"])
        with im_paket(abfragen, "shiny_locks", return_value={"tausch": [], "nie": [f1], "gen1": False}):
            d = self.json("/api/home?spiel=scarlet-violet&shiny=1")
        x = {p["art"]: p for b in d["boxen"] for p in b["plaetze"]}
        self.assertEqual((x[1]["in"], f1 in d["anderswo"]), ([], False))

    def test_home_weg(self):
        """0.99.33: Wege über HOME je Spielprofil (Belege: docs/spiele.md, „Verbindung mit HOME“)."""
        w = spiele.home_weg
        self.assertTrue(w(self.HOME, "scarlet-violet"))
        self.assertTrue(w("emerald", self.HOME))                        # über Transfer, Transporter und Bank
        self.assertTrue(w("emerald", "sword-shield"))
        self.assertFalse(w(self.HOME, "emerald"))                       # nichts zurück in alte Spiele
        self.assertFalse(w(self.HOME, "lets-go-pikachu-lets-go-eevee"))
        self.assertTrue(w("lets-go-pikachu-lets-go-eevee", "sword-shield"))
        self.assertTrue(w("pokemon-go", self.HOME))
        self.assertFalse(w(self.HOME, "pokemon-go"))
        self.assertFalse(w(self.HOME, "pokopia") or w("pokopia", self.HOME))
        self.assertFalse(w("legends-za", "scarlet-violet"))
        self.assertTrue(w("mega-dimension", "champions"))               # Erweiterung folgt Z-A
        self.assertTrue(w("scarlet-violet", "legends-za"))
        self.assertFalse(w("champions", self.HOME))                     # offen: zurück aus Champions nicht belegt
        self.assertFalse(w(self.HOME, "brilliant-diamond-shining-pearl", 327))
        self.assertTrue(w(self.HOME, "brilliant-diamond-shining-pearl", 25))
        self.assertFalse(w("x-y", "x-y"))

    def test_fraglich_und_boxen(self):
        from app.abfragen import home
        with mock.patch.object(home, "_FRAGLICH", re.compile(r"^flutor-hisui$")):
            d = self.json("/api/home?modus=formen")
        self.assertEqual([x["id"] for x in d["fraglich"]], [10002])
        self.assertEqual(d["eintraege"], len(minidb.ARTEN))              # nicht gezählt
        with mock.patch.object(spiele, "HOME_BOX", 4):
            d = self.json("/api/home")
        self.assertEqual([len(b["plaetze"]) for b in d["boxen"]], [4, 4, 4, 2])
        self.assertEqual([(b["von"], b["bis"]) for b in d["boxen"]][:2], [(1, 4), (5, 8)])
        self.assertEqual(abfragen.einteilen(list(range(65)), 30)[-1], {"nr": 3, "plaetze": list(range(60, 65))})

    def test_lagerbar(self):
        def f(kennung, kampfform=0, mega=0, relevant=1):
            return abfragen.lagerbar({"kennung": kennung, "kampfform": kampfform, "mega": mega, "relevant": relevant})
        self.assertIs(f("rotom-wash"), True)
        self.assertIs(f("minior-red-meteor"), True)
        self.assertIs(f("giratina-origin"), False)                     # braucht ein getragenes Item
        self.assertIs(f("charizard-mega-x", 1, 1), False)
        self.assertIs(f("pikachu-cosplay", relevant=0), False)
        for k in ("raticate-totem-alola", "eternatus-eternamax", "pikachu-starter", "minior-red", "ogerpon-wellspring-mask"):
            self.assertIsNone(f(k), k)


# Tests mit Spieldaten (Mini-Datenbank), Vertrag zwischen Server und Oberfläche, Selbsttest im Browser: eigene Datei, hier
# geladen, damit ein Aufruf alles ausführt
from tests.gemeinsame_geraete import GemeinsameGeraete  # noqa: E402,F401
from tests.mit_daten import MiniBau, Selbsttest, ServerMitDaten, Vertrag, Welt  # noqa: E402,F401


if __name__ == "__main__":
    unittest.main()
