"""Tests mit Spieldaten (seit 0.59.0): die Mini-Datenbank aus tests/minidb.py, gebaut vom echten Importer. Sie laufen
überall, auch in der CI; `tests/test_all.py` lädt die Klassen mit (ein Aufruf: python3 -m unittest tests.test_all).

Erwartet wird, was in tests/minidb.py steht: Die Tests rechnen die Antworten des Programms gegen die Angaben der Welt
nach, statt Zahlen abzuschreiben. Was die Mini-Datenbank nicht enthält (Spieldaten aus PKHeX, PokéWiki, Karten), prüfen
die Leser-Tests mit erfundenen Ausschnitten und lokal die Klasse `MitDatenbank` mit einer echten Datenbank.
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import unittest
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from app import abfragen, db, fehler, importer, server, sources, spiele, store, zugang
from tests import minidb, vertrag
from tests.basis import HttpMitDaten, MitMiniDatenbank, app_quellen, im_paket, oberflaeche_js

SPIELE = ("red-blue", "gold-silver", "emerald", "platinum", "black-white", "x-y", "sword-shield", "legends-arceus",
          "scarlet-violet", "the-teal-mask")
OHNE_DATEN = ("sun-moon", "legends-za")          # im Gerüst, aber ohne Arten: Die Abfragen antworten leer
EIGENE = ("pokopia",)                            # nicht in der PokéAPI, Arten aus eigener Quelle (minidb.POKOPIA)
TYP = minidb.TYP


def lernspiel_von(spiel):
    """Spiel, dessen Lernliste gilt: bei Erweiterungen ohne eigene Liste das Hauptspiel (Spielprofil)."""
    pr = spiele.profil(spiel)
    return pr["hauptspiel"] if pr["lernliste"] == "hauptspiel" else spiel


def erwartete_liste(spiel):
    """[(Pokémon, Nummer, Dex 0/1 …)] eines Spiels in der Reihenfolge der Liste: Dex für Dex, darin nach Nummer."""
    vg = minidb.SPIEL[spiel]
    dexe = sorted((d for d in minidb.DEXE if vg in minidb.dex_spiele(d)), key=lambda d: minidb.DEX[d])
    out, seen = [], set()
    for k, dex in enumerate(dexe):
        for n, art in enumerate(minidb.DEXE[dex]):
            if art not in seen:
                seen.add(art)
                out.append((minidb.NUR_FORM.get((spiel, art), art), n + 1, k))
    return out


class MiniBau(unittest.TestCase):
    """Der Importer baut die erfundene Welt: dieselben Schritte und dieselbe Selbstprüfung wie beim Abgleich."""

    def test_importer_baut_die_welt(self):
        z = minidb.zahlen()
        self.assertEqual(z["check"], [])
        self.assertEqual((z["species"], z["moves"], z["items"]), (len(minidb.ARTEN), len(minidb.ATTACKEN), len(minidb.ITEMS)))
        self.assertEqual(z["forms"], len(minidb.ARTEN) + 2)                 # Mega- und Hisui-Form; die blaue ist nur Optik
        self.assertEqual(z["games"], len(minidb.SPIEL) + len(importer.EIGENE_SPIELE))
        self.assertEqual((z["sd_pokemon"], z["sd_moves"]), (len(minidb.ARTEN) + len(minidb.FORMEN), len(minidb.ATTACKEN)))
        self.assertEqual(z["tables"], len(minidb.csvs()))
        self.assertEqual(z["diff"], len(minidb.SD_ANDERS_ART) + len(minidb.SD_ANDERS_ATTACKE))
        self.assertEqual(z["sets"], 1)

    def test_bau_meldet_schritte(self):
        """0.99.50: Der Bau meldet seine Teilschritte in Reihenfolge, von den PokéAPI-Tabellen bis zur Selbstprüfung."""
        schritte = []
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(importer, MIN_SPECIES=1, MIN_MOVES=1):
            importer.build(os.path.join(d, "pokeapi.db"), minidb.csvs(), minidb.sd_texts(), strict=False, fortschritt=schritte.append)
        self.assertEqual(schritte[0], "Tabellen der PokéAPI")
        self.assertEqual(schritte[-2:], ["Selbstprüfung", "Zahlen"])
        self.assertIn("Pokopia: Habitate", schritte)
        self.assertEqual(len(schritte), len(set(schritte)))

    def test_selbstpruefung_greift(self):
        """Mit den echten Mindestmengen gilt die Mini-Datenbank nicht; ohne Pflichtdatei wird gar nicht gebaut."""
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "pokeapi.db")
            with self.assertRaises(ValueError) as e:
                importer.build(p, minidb.csvs(), minidb.sd_texts())
            self.assertIn("Selbstprüfung", str(e.exception))
            self.assertIn(f"nur {len(minidb.ARTEN)} Arten", str(e.exception))
            csvs = minidb.csvs()
            del csvs["moves"]
            with self.assertRaises(ValueError) as e:
                importer.build(p, csvs)
            self.assertIn("moves", str(e.exception))
            # 17 statt 18 Typen: Die Selbstprüfung meldet es, auch wenn die Mengen stimmen
            csvs = minidb.csvs()
            csvs["types"] = "\n".join(z for z in csvs["types"].split("\n") if not z.startswith("18,")) + "\n"
            with mock.patch.multiple(importer, MIN_SPECIES=1, MIN_MOVES=1), self.assertRaises(ValueError) as e:
                importer.build(p, csvs)
            self.assertIn("17 statt 18 Typen", str(e.exception))

    def test_aufbereitete_tabellen(self):
        con = sqlite3.connect(minidb.pfad())
        try:
            form = {r[0]: r[1:] for r in con.execute("SELECT id, name, typ1, typ2, summe, gen, relevant, standard, mega, kampfform FROM form")}
            for a in minidb.ARTEN:
                t = [TYP[x] for x in a[5]] + [None]
                self.assertEqual(form[a[0]], (a[2], t[0], t[1], sum(a[6]), a[4], 1, 1, 0, 0), a[1])
            mega, hisui, blau = form[10001], form[10002], form[10003]
            self.assertEqual((mega[0], mega[4], mega[5], mega[7], mega[8]), ("Mega-Dornwald", 6, 1, 1, 1))
            self.assertEqual((hisui[0], hisui[4], hisui[5], hisui[6]), ("Hisui-Flutor", 8, 1, 0))
            self.assertEqual(blau[5], 0)                    # gleiche Werte wie Zappel: nicht relevant
            # Spiel und Form: Nummer im ersten Dex des Spiels, in dem die Art steht; zweiter Dex mit Kürzel
            for spiel in SPIELE:
                got = [tuple(r) for r in con.execute(
                    "SELECT sf.form, sf.nr, sf.dex FROM spiel_form sf JOIN spiel s ON s.id = sf.spiel WHERE s.kennung = ? "
                    "ORDER BY sf.dex, sf.nr", (spiel,))]
                self.assertEqual(got, erwartete_liste(spiel), spiel)
            self.assertEqual(con.execute("SELECT DISTINCT dexk FROM spiel_form sf JOIN spiel s ON s.id = sf.spiel "
                                         "WHERE s.kennung = 'x-y' AND sf.dex = 1").fetchall(), [("K",)])
            # Kurz-Info und Merkmale der Attacken
            att = {r[0]: r[1:] for r in con.execute("SELECT kennung, kurz, merkmale, mehrfach FROM attacke")}
            self.assertEqual(att["giftranke"][0], "vergiftet (30 %)")
            self.assertEqual(att["schattenhauch"][0], "Sp.-Verteidigung −1 (Gegner, 20 %)")
            self.assertEqual(att["kraftschub"][0], "Angriff +2 (selbst)")
            self.assertEqual(att["saugwurzel"][0], "saugt 50 % des Schadens als KP ab")
            self.assertEqual(json.loads(att["frostbiss"][1]), ["bite", "contact"])
            self.assertEqual(att["zwillingstritt"][2], "2")
            # Abweichungen zu Showdown und frühere Basiswerte
            self.assertEqual(sorted(con.execute("SELECT art, name, feld, pokeapi, showdown FROM pruefung")),
                             [("attacke", "Geröllwurf", "Stärke", "75", "80"), ("form", "Steinchen", "Initiative", "30", "35")])
            self.assertEqual(con.execute("SELECT form, gen, spang FROM werte_alt ORDER BY gen").fetchall(),
                             [(6, g, 50) for g in range(1, 6)])
            # Items: Tasche, Wirkung aus dem englischen Kurztext, Spiele mit Beschreibung
            item = {r[0]: r[1:] for r in con.execute("SELECT kennung, name, tasche, wirkung, wert, spiele, en FROM item")}
            self.assertEqual(item["net-ball"][:4], ("Netzball", "Bälle", "Fangfaktor ×3", 3.0))
            self.assertEqual(item["kraeutersaft"][:4], ("Kräutersaft", "Medizin", "KP +20", 20.0))
            self.assertEqual(item["tm03"][1], "Maschinen")
            self.assertEqual(item["blattamulett"][5], "Blattamulett")
            self.assertNotIn(minidb.SPIEL["red-blue"], json.loads(item["dusk-ball"][4]))
            self.assertEqual([i for i in item if minidb.SPIEL["legends-arceus"] in json.loads(item[i][4])],
                             ["poke-ball", "great-ball", "ultra-ball"])
        finally:
            con.close()

    def test_geruest(self):
        """Das Gerüst enthält nur die Tabellen des Werkzeugs, nur Deutsch und Englisch, und die Welt überschreibt keine davon."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("minidb_geruest", os.path.join(minidb.HIER, "..", "tools", "minidb_geruest.py"))
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        self.assertEqual(sorted(minidb.GERUEST), sorted(set(tool.GANZ) | set(tool.BIS) | set(tool.NAMEN) | {"growth_rates"}))
        for name, rows in minidb.GERUEST.items():
            if "local_language_id" in rows[0]:
                i = rows[0].index("local_language_id")
                self.assertLessEqual({r[i] for r in rows[1:]}, set(tool.SPRACHEN), name)
        self.assertEqual(set(minidb.GERUEST) & set(minidb._welt()), set())
        self.assertLessEqual(set(importer.REQUIRED), set(minidb.csvs()))
        self.assertTrue(os.path.isfile(os.path.join(minidb.HIER, "minidb_LIZENZ.txt")))


class Welt(MitMiniDatenbank):
    """Die Abfragen der Oberfläche gegen die Mini-Datenbank."""

    def test_pokopia_spezialitaeten(self):
        """0.99.39: Pokopia: Spezialitäten (aus allen Dexen) auf der Karte und als Filter; keine Shinys; anderswo nichts davon."""
        haupt = minidb.POKOPIA["haupt"]
        r = abfragen.search({"spiel": "pokopia"})
        self.assertEqual([(x["art"], x["nr"]) for x in r["rows"]], [(e["national"], e["nr"]) for e in haupt])
        self.assertEqual({x["name"]: x["spezial"] for x in r["rows"]},
                         {"Keimling": ["Düngen", "Sammeln"], "Glutli": ["Anzünden"], "Lohrax": ["Anzünden", "Bauen"]})
        self.assertEqual([x["name"] for x in abfragen.search({"spiel": "pokopia", "spezial": "burn"})["rows"]], ["Glutli", "Lohrax"])
        self.assertEqual([x["name"] for x in abfragen.search({"spiel": "pokopia", "spezial": "collect"})["rows"]], ["Keimling"])
        self.assertEqual(abfragen.search({"spiel": "pokopia", "nur": "shinyok"})["rows"], [])
        self.assertEqual([x["id"] for x in abfragen.meta()["spezial"]], ["burn", "build", "grow", "collect"])   # nach deutschem Namen
        # in anderen Spielen weder Feld noch Filter
        sv = abfragen.search({"spiel": "scarlet-violet", "spezial": "burn"})
        self.assertEqual(sv["n"], len(erwartete_liste("scarlet-violet")))
        self.assertNotIn("spezial", sv["rows"][0])

    def test_pokopia_ditto(self):
        """0.99.40: Dittos Attacken nur in Pokopia, in der Reihenfolge der Liste; Formen nur, wo die Datenbank sie kennt."""
        from app.abfragen import pokopia
        r = abfragen.ditto_attacken({"spiel": "pokopia"})
        self.assertEqual([x["id"] for x in r["attacken"]], [x["id"] for x in pokopia._ditto_liste()["attacken"]])
        self.assertEqual({x["form"] for x in r["attacken"]}, {None})      # die erfundene Welt hat keine dieser Arten
        self.assertTrue(r["quellen"])
        for spiel in SPIELE + ("", "gibt-es-nicht"):
            self.assertEqual(abfragen.ditto_attacken({"spiel": spiel})["attacken"], [], spiel)

    def test_pokopia_items(self):
        """0.99.41: Items in Pokopia aus der eigenen Tabelle, Gruppen deutsch, ein Item in mehreren Gruppen. 0.99.42: Name,
        Text und Fundorte deutsch aus dem PokéWiki, wo zugeordnet (über den englischen Namen, Groß- und Kleinschreibung egal)."""
        r = abfragen.item_list({"spiel": "pokopia"})
        self.assertTrue(r["eigene"])
        self.assertEqual([(x["id"], x["tasche"], x["gruppen"], x["art"]) for x in r["items"]],
                         [("zweig", "Materialien", ["Materialien"], ""), ("altevase", "Möbel", ["Möbel", "Aus kleinen Fundsachen"], "Dekoration")])
        self.assertEqual(r["taschen"], ["Materialien", "Möbel", "Aus kleinen Fundsachen"])
        zweig, vase = r["items"]
        self.assertEqual((zweig["name"], zweig["name_englisch"], zweig["englisch"], zweig["fundorte"], zweig["orte_englisch"]),
                         ("Twig", True, True, ["Welkwüstia"], True))
        self.assertEqual((vase["name"], vase["name_en"], vase["name_englisch"], vase["text"], vase["englisch"], vase["fundorte"]),
                         ("Alte Vase", "Old Vase", False, "Eine alte Vase.", False, ["Trübküstia, Begutachten"]))
        self.assertEqual(r["items"][0]["bild_url"], "pokopiaitem/zweig")
        # 0.99.56: Rezepte je Ergebnis (deutscher Name), Zutat ohne Item ohne Kennung; „Zutat für“ auch für Ergebnisse ohne Item
        self.assertEqual(r["rezepte"], 1)
        self.assertNotIn("rezept", zweig)
        self.assertEqual(vase["rezept"], {"n": 1, "zutaten": [{"name": "Lehm", "n": 2, "id": None, "bild": False}], "ort": "Werkbank", "hinweis": ""})
        self.assertEqual(vase["zutat_fuer"], ["Vasenregal"])
        self.assertEqual(abfragen.pokopia_rezepte({"Alte Vase": "altevase"}, {"altevase"})["je"]["Vasenregal"]["zutaten"],
                         [{"name": "Alte Vase", "n": 3, "id": "altevase", "bild": True}])
        self.assertEqual(abfragen.pokopia_rezepte({}, set())["je"]["Vasenregal"]["ort"], "Werkbank (Talent Bauen)")
        self.assertNotIn("eigene", abfragen.item_list({"spiel": "emerald"}))

    def test_pokopia_habitate(self):
        """0.99.43: Habitate nur in Pokopia; Pokémon über die nationale Nummer oder den Namen der Sonderform, Unbekanntes fällt
        weg; Aufbau mit dem Pokopia-Item gleichen Namens."""
        r = abfragen.pokopia_habitate({"spiel": "pokopia"})
        self.assertEqual([d["id"] for d in r["dexe"]], ["haupt", "becken"])
        gras, becken = r["habitate"]
        self.assertEqual((gras["id"], gras["name"], becken["id"], becken["pokemon"]), ("haupt-1", "Grünes Gras", "becken-1", []))
        self.assertEqual([(a["name"], a["n"], a["item"]) for a in gras["aufbau"]], [("Alte Vase", 1, "altevase"), ("Beliebiger Tisch", 2, None)])
        # 0.99.44: Bausteine bringen Beschreibung und Fundorte des Items für den Tooltip mit
        self.assertEqual([(a["text"], a["orte"]) for a in gras["aufbau"]], [("Eine alte Vase.", "Trübküstia, Begutachten"), ("", "")])
        # 0.99.53: „Beliebiger …“ mit Beispiel-Item (gepflegt), Talent des Bausteins, Bild des Habitats (noch keins geladen)
        self.assertEqual([(a["beispiel"], a["talent"]) for a in gras["aufbau"]], [("", "Anzünden"), ("", "")])
        self.assertFalse(gras["bild"])
        with mock.patch("app.abfragen.pokopia._beispiele", return_value={"Beliebiger Tisch": "Alte Vase"}):
            tisch = abfragen.pokopia_habitate({"spiel": "pokopia"})["habitate"][0]["aufbau"][1]
        self.assertEqual((tisch["name"], tisch["beispiel"], tisch["item"]), ("Beliebiger Tisch", "Alte Vase", "altevase"))
        self.assertEqual([(m["name"], m["zusatz"], m["rate"], m["zeiten"]) for m in gras["pokemon"]],
                         [("Keimling", "", "Häufig", ["morgen", "mittag", "abend", "nacht"]), ("Glutli", "", "Selten", ["nacht"]),
                          ("Lohrax", "Koch", "Häufig", [])])
        for spiel in SPIELE + ("", "gibt-es-nicht"):
            self.assertEqual(abfragen.pokopia_habitate({"spiel": spiel})["habitate"], [], spiel)

    def test_pokopia_challenges(self):
        """0.99.48: Challenges nur in Pokopia, in Seitenfolge, ein Titel nur einmal."""
        r = abfragen.pokopia_challenges({"spiel": "pokopia"})["challenges"]
        self.assertEqual([(c["titel"], c["level"], c["taeglich"]) for c in r], [("Neue Freundschaften (1)", 1, False), ("Kostbare Federn", None, True)])
        for spiel in SPIELE + ("", "gibt-es-nicht"):
            self.assertEqual(abfragen.pokopia_challenges({"spiel": spiel})["challenges"], [], spiel)

    def test_pokopia_wuensche(self):
        """0.99.52: Wünsche nur in Pokopia, Gebiete deutsch, Arten übersetzt mit Form, rowspan übertragen, doppelte einmal."""
        r = abfragen.pokopia_wuensche({"spiel": "pokopia"})
        self.assertEqual(r["gebiete"], ["Welkwüstia", "Alle Gebiete"])
        self.assertEqual([(w["titel"], w["typ"], w["von"], bool(w["form"]), w["rezept"]) for w in r["wuensche"]],
                         [("Cozy grass", "Habitat", "Keimling", True, "Log ×2"), ("Warm meal", "Item", "Glutli", True, ""),
                          ("The end", "Storyline", "Professor Tangrowth", False, "")])
        self.assertEqual(r["wuensche"][0]["schluessel"], "Cozy grass · Keimling")
        for spiel in SPIELE + ("", "gibt-es-nicht"):
            self.assertEqual(abfragen.pokopia_wuensche({"spiel": spiel})["wuensche"], [], spiel)

    def test_pokopia_was_fehlt(self):
        """0.99.45: Was fehlt in Pokopia: Habitate als Weg, kein Ei (keine Zucht im Spielprofil)."""
        x = {m["name"]: m for m in abfragen.missing({"spiel": "pokopia"})["fehlt"]}
        self.assertEqual((x["Keimling"]["weg"], x["Keimling"]["wege"][0]["text"]), ("habitat", "Habitat Grünes Gras"))
        self.assertFalse([w for m in x.values() for w in m["wege"] if w["art"] == "zucht"])

    def test_pokopia_bewohner(self):
        """0.99.45: Bewohner nur in Pokopia, nach Pokopia-Nummer; Varianten bei der Standardform mit Zusatz; Habitate mit der
        Kennung des Habitats gleichen Namens; Zählungen für die Filter; eine Seite ohne Art fällt weg."""
        r = abfragen.pokopia_bewohner({"spiel": "pokopia"})
        self.assertEqual([(b["name"], b["zusatz"], b["nr"]) for b in r["bewohner"]],
                         [("Keimling", "", 1), ("Glutli", "", 2), ("Lohrax", "", 3), ("Lohrax", "Koch", 3)])
        keimling, glutli = r["bewohner"][:2]
        self.assertEqual((keimling["habitate"], glutli["habitate"]), ([{"name": "Grünes Gras", "id": "haupt-1"}], [{"name": "Gibt es nicht", "id": None}]))
        self.assertEqual((keimling["talente"], keimling["umgebung"], keimling["lieblinge"], glutli["gebiete"]),
                         (["Düngen", "Sammeln"], "Hell", ["Etwas Süßes", "Erde"], ["Welkwüstia"]))
        self.assertEqual(r["lieblinge"], [{"name": "Etwas Süßes", "n": 3}, {"name": "Erde", "n": 1}])
        self.assertEqual(r["umgebungen"], [{"name": "Warm", "n": 3}, {"name": "Hell", "n": 1}])
        self.assertEqual(r["talente"][0], {"name": "Anzünden", "n": 3})
        for spiel in SPIELE + ("", "gibt-es-nicht"):
            self.assertEqual(abfragen.pokopia_bewohner({"spiel": spiel})["bewohner"], [], spiel)

    def test_liste_je_spiel(self):
        for spiel in SPIELE:
            r = abfragen.search({"spiel": spiel, "limit": 500})
            self.assertEqual([(x["id"], x["nr"], x["dex"]) for x in r["rows"]], erwartete_liste(spiel), spiel)
            self.assertEqual((r["n"], r["spiel"]), (len(erwartete_liste(spiel)), spiel))
        for spiel in OHNE_DATEN:
            self.assertEqual(abfragen.search({"spiel": spiel})["rows"], [], spiel)
        # zwei Dexe in einem Spiel: der zweite mit Kürzel vor der Nummer
        xy = {x["name"]: (x["nr"], x["dexk"]) for x in abfragen.search({"spiel": "x-y"})["rows"]}
        self.assertEqual((xy["Nebula"], xy["Tropfi"]), ((6, ""), (1, "K")))
        # Legenden: Arceus zeigt die Hisui-Form statt der Standardform, mit deren Typen
        la = {x["art"]: x for x in abfragen.search({"spiel": "legends-arceus"})["rows"]}
        self.assertEqual((la[7]["id"], la[7]["name"], la[7]["typen"]), (10002, "Hisui-Flutor", [TYP["Wasser"], TYP["Geist"]]))
        self.assertEqual(la[14]["name"], "Hisuling")
        self.ohne_fehler()

    def test_filter(self):
        sv = lambda **p: [x["name"] for x in abfragen.search({"spiel": "scarlet-violet", **p})["rows"]]
        self.assertEqual(sv(typen=f"{TYP['Pflanze']},{TYP['Gift']}", modus="und"), ["Dornwald"])
        self.assertEqual(sv(typen=f"{TYP['Pflanze']},{TYP['Feuer']}", modus="oder"), ["Keimling", "Rankel", "Dornwald", "Glutli", "Lohrax"])
        self.assertEqual(sv(typen=f"{TYP['Pflanze']},{TYP['Feuer']}", modus="oder", ohne=str(TYP["Gift"])),
                         ["Keimling", "Rankel", "Glutli", "Lohrax"])
        self.assertEqual(sv(q="Urdr"), ["Urdrache"])
        self.assertEqual(sv(gen=6, genmodus="nur"), ["Nebula"])
        stark = abfragen.search({"spiel": "scarlet-violet", "gegen": str(TYP["Wasser"])})["rows"]
        tafel = abfragen.data().chart(9)
        self.assertTrue(stark and all(abfragen.strong_against(x["typen"], TYP["Wasser"], tafel) for x in stark))
        self.assertNotIn("Glutli", [x["name"] for x in stark])
        self.assertEqual([x["name"] for x in abfragen.search({"spiel": "legends-arceus", "q": "Flutor"})["rows"]], ["Hisui-Flutor"])
        self.ohne_fehler()

    def test_detail_je_generation(self):
        # Steinchen war bis Generation 5 nur Gestein; Fee gibt es erst ab Generation 6
        alt, neu = abfragen.detail(10, {"spiel": "emerald"}), abfragen.detail(10, {"spiel": "the-teal-mask"})
        self.assertEqual((alt["typen"], neu["typen"]), ([TYP["Gestein"]], [TYP["Gestein"], TYP["Boden"]]))
        self.assertEqual((len(alt["wirkung"]), len(neu["wirkung"])), (17, 18))
        self.assertEqual((alt["wirkung"][str(TYP["Wasser"])], neu["wirkung"][str(TYP["Wasser"])]), (2.0, 4.0))
        self.assertEqual(neu["wirkung"][str(TYP["Elektro"])], 0.0)
        # Tropfi hatte bis Generation 5 Sp.-Angriff 50
        t3, t9 = abfragen.detail(6, {"spiel": "emerald"}), abfragen.detail(6, {"spiel": "scarlet-violet"})
        self.assertEqual((t3["werte"][3], t3["werte_alt"], t3["summe"]), (50, True, sum(minidb.ART[6][6]) - 10))
        self.assertEqual((t9["werte"], t9["werte_alt"]), (list(minidb.ART[6][6]), False))
        # Schwebe: Boden trifft nicht, die Detailseite nennt die Fähigkeit
        n = abfragen.detail(11, {"spiel": "x-y"})
        self.assertEqual((n["wirkung"][str(TYP["Boden"])], n["faehigkeit_wirkt"]), (0.0, "levitate"))
        self.assertEqual([(f["name"], f["versteckt"], f["wirkt"]) for f in n["faehigkeiten"]], [("Schwebe", False, True)])
        # Entwicklungen mit Bedingung, Formen, Kategorie und Text
        d = abfragen.detail(9, {"spiel": "x-y"})
        self.assertEqual({e["name"]: (e["von"], e["bedingungen"]) for e in d["entwicklung"]},
                         {"Funkel": (None, []), "Zappel": (13, ["Freundschaft ab 160"]), "Donnrik": (8, ["mit Donnerkiesel"])})
        self.assertEqual(d["kategorie"], "Gewitter-Pokémon")
        self.assertIn("Donnrik ist erfunden", d["text"])
        self.assertEqual(abfragen.detail(3, {"spiel": "x-y"})["formen"], [{"id": 10001, "name": "Mega-Dornwald", "kampf": True}])
        self.assertEqual([f["name"] for f in abfragen.detail(5, {"spiel": "x-y"})["faehigkeiten"] if f["versteckt"]], ["Anpassung"])
        # nicht im Spiel: die Seite kommt trotzdem und sagt es; Legenden: Arceus kennt keine Fähigkeiten
        self.assertFalse(abfragen.detail(14, {"spiel": "red-blue"})["im_spiel"])
        la = abfragen.detail(14, {"spiel": "legends-arceus"})
        self.assertEqual((la["im_spiel"], la["faehigkeiten"]), (True, []))
        self.assertIsNone(abfragen.detail(999, {"spiel": "x-y"}))
        self.ohne_fehler()

    def test_lernlisten(self):
        """Jede Lernliste der Welt kommt so an, wie sie in minidb.LERNEN steht: Attacken, Wege, TM-Nummer des Spiels."""
        n = 0
        for spiel in SPIELE:
            lernspiel = lernspiel_von(spiel)
            self.assertEqual(lernspiel, minidb.ERWEITERUNG.get(spiel, spiel))
            for pid, _, _ in erwartete_liste(spiel):
                soll = minidb.lernt(pid, lernspiel)
                r = abfragen.moves_of(pid, {"spiel": spiel})
                self.assertEqual(r["spiel"], lernspiel)
                got = {m["id"]: m for m in r["attacken"] + r["status"]}
                self.assertTrue(soll, (pid, spiel))
                self.assertEqual(set(got), {minidb.ATTACKE[m][0] for m, _, _ in soll}, (pid, spiel))
                for move, weg, level in soll:
                    wege = " / ".join(got[minidb.ATTACKE[move][0]]["wege"])
                    if weg == 1:
                        self.assertIn(f"Level {level}", wege, (pid, spiel, move))
                    elif weg == 4:
                        self.assertIn(f"TM{minidb.tm_nummer(move, lernspiel):02d}", wege, (pid, spiel, move))
                n += 1
        self.assertEqual(n, sum(len(erwartete_liste(s)) for s in SPIELE))
        # dieselbe TM, andere Nummer je Spiel; Feenglanz erst ab Generation 6; Beherrschung in Legenden: Arceus
        wege = lambda pid, spiel: {m["name"]: m["wege"] for m in abfragen.moves_of(pid, {"spiel": spiel})["attacken"]}
        self.assertEqual((wege(10, "emerald")["Erdstoß"], wege(10, "the-teal-mask")["Erdstoß"]), (["Level 20", "TM04"], ["Level 20", "TM02"]))
        self.assertNotIn("Feenglanz", wege(9, "emerald"))
        self.assertIn("Feenglanz", wege(9, "x-y"))
        self.assertEqual(wege(14, "legends-arceus")["Schattenhauch"], ["Level 9, Beherrschung ab 19"])
        # Urknall hatte vor Schwarz/Weiß Stärke 120
        urknall = lambda spiel: next((m["staerke"], m["geaendert"]) for m in abfragen.moves_of(3, {"spiel": spiel})["attacken"] if m["name"] == "Urknall")
        self.assertEqual((urknall("emerald"), urknall("scarlet-violet")), ((120, True), (150, False)))
        # Standard-Attacken wie im Spiel: höchstens vier, mit Level die letzten bis dahin
        ohne = abfragen.moves_of(3, {"spiel": "scarlet-violet"})["standard"]
        mit = abfragen.moves_of(3, {"spiel": "scarlet-violet", "level": 40})["standard"]
        self.assertEqual((len(ohne), len(mit)), (4, 4))
        self.assertIn(minidb.ATTACKE["urknall"][0], mit)
        self.assertNotIn(minidb.ATTACKE["urknall"][0], ohne)
        # bewährtes Set aus Showdown für Generation 9
        sets = abfragen.moves_of(3, {"spiel": "scarlet-violet"})["sets"]
        self.assertEqual([[a["name"] for a in s["attacken"]] for s in sets], [["Saugwurzel", "Giftranke", "Erdstoß", "Kraftschub"]])
        self.assertTrue(all(a["lernbar"] for a in sets[0]["attacken"]))
        self.ohne_fehler()

    def test_attackenliste(self):
        for spiel in SPIELE:
            gen = minidb.SPIEL_GEN[minidb.SPIEL[spiel]]
            lernbar = {minidb.ATTACKE[m][0] for pid in minidb.LERNEN for m, _, _ in minidb.lernt(pid, lernspiel_von(spiel))}
            rows = abfragen.move_list({"spiel": spiel})["rows"]
            self.assertTrue(all(m["gen"] <= gen for m in rows), spiel)
            self.assertLessEqual(lernbar, {m["id"] for m in rows}, spiel)
        rows = {m["name"]: m for m in abfragen.move_list({"spiel": "emerald"})["rows"]}
        self.assertNotIn("Feenglanz", rows)
        self.assertEqual((rows["Urknall"]["staerke"], rows["Urknall"]["geaendert"]), (120, True))
        self.assertEqual(rows["Giftranke"]["kurz"], "vergiftet (30 %)")
        self.assertLess(rows["Urknall"]["wertung"], rows["Flammenwand"]["wertung"])     # muss danach aussetzen
        self.ohne_fehler()

    def test_gebiete_und_fundorte(self):
        """0.59.0: Die Häufigkeit zählt jeden Platz einmal. Vorher zählte jede Zeile der PokéAPI: doppelt in Spielen mit
        zwei Editionen (Nebula stand mit 40 % statt 20 % da)."""
        abfragen._AREAS.clear()
        xy = abfragen.areas({"spiel": "x-y"})
        self.assertEqual(xy["quelle"], "PokéAPI")
        self.assertEqual([g["ort"] for g in xy["gebiete"]], ["Lichterhain"])
        mons = {m["name"]: m for m in xy["gebiete"][0]["mons"]}
        self.assertEqual({k: (m["anteil"], m["editionen"], m["level"]) for k, m in mons.items()},
                         {"Nebula": (20, [], "20–22"), "Keimling": (10, ["X"], "18–20"), "Glutli": (10, ["Y"], "18–20")})
        em = {g["ort"]: {m["name"]: (m["anteil"], m["methode"]) for m in g["mons"]} for g in abfragen.areas({"spiel": "emerald"})["gebiete"]}
        self.assertEqual(em["Nebelwiese"], {"Keimling": (20, "Im hohen Gras oder in einer Höhle laufen"),
                                            "Zappel": (10, "Im hohen Gras oder in einer Höhle laufen")})
        self.assertEqual(em["Kieselbucht"], {"Tropfi": (60, "Surfen")})
        pt = {g["ort"]: g["mons"] for g in abfragen.areas({"spiel": "platinum"})["gebiete"]}
        self.assertEqual(sorted(pt), ["Frosthang", "Frosthang (Höhle)"])
        self.assertEqual(pt["Frosthang (Höhle)"][0]["bedingungen"], ["In der Nacht"])
        # dieselben Begegnungen auf der Detailseite
        self.assertEqual(abfragen.detail(13, {"spiel": "platinum"})["fundorte"],
                         [{"ort": "Frosthang (Höhle)", "methode": "Im hohen Gras oder in einer Höhle laufen", "level": "8",
                           "bedingungen": ["In der Nacht"], "editionen": []}])
        self.assertEqual([f["editionen"] for f in abfragen.detail(4, {"spiel": "x-y"})["fundorte"]], [["Y"]])
        self.assertEqual(abfragen.detail(4, {"spiel": "emerald"})["fundorte"], [])
        self.ohne_fehler()

    def test_gebiete_je_spiel(self):
        """0.58.0: Die Gebiete zweier Spiele bleiben nebeneinander bereit; das am längsten nicht gefragte fällt weg."""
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

    def test_getragene_items(self):
        """Getragene Items wilder Pokémon (PokéAPI, pokemon_items): je Spiel, mit Edition nur, wenn sie sich unterscheiden."""
        traegt = lambda pid, spiel: [(h["item"], h["prozent"], h["quelle"], h["editionen"]) for h in abfragen.detail(pid, {"spiel": spiel})["getragen"]]
        self.assertEqual(traegt(6, "emerald"), [("Kräutersaft", "50 %", "PokéAPI", [])])
        self.assertEqual(traegt(11, "x-y"), [("Glücksfeder", "5 %", "PokéAPI", [])])            # in X und Y gleich
        self.assertEqual(traegt(1, "x-y"), [("Blattamulett", "5 %", "PokéAPI", ["X"])])
        self.assertEqual(traegt(6, "platinum"), [])
        self.ohne_fehler()
        # die Tabelle gehört zu den Dateien, die der Abgleich auch ohne die Liste der PokéAPI holt (fehlte bis 0.58.1)
        self.assertIn("pokemon_items", importer.NEEDED)

    def test_tabellen_der_abfragen_werden_geholt(self):
        """Jede Tabelle, die eine Abfrage liest, baut der Importer selbst oder steht in importer.NEEDED. Sonst fehlt sie,
        sobald der Abgleich die Liste der PokéAPI nicht bekommt, und die Abfrage antwortet still leer."""
        quelltext = app_quellen()                                   # auch in Paketen (app/abfragen/)
        alles = "".join(quelltext.values())
        gebaut = set(re.findall(r"CREATE (?:TEMP )?(?:TABLE|VIEW) (?:IF NOT EXISTS )?([a-z_0-9]+)", alles))
        gelesen = {}
        for name, text in quelltext.items():
            for m in re.finditer(r"\b(?:FROM|JOIN)\s+([a-z_][a-z0-9_]*)", text):
                gelesen.setdefault(m.group(1), set()).add(name)
        self.assertGreater(len(gelesen), 60)
        fehlt = {t: sorted(wo) for t, wo in gelesen.items() if t not in gebaut and t not in importer.NEEDED and t != "sqlite_master"}
        self.assertEqual(fehlt, {})

    def test_items(self):
        # Mit wenigen Beschreibungen je Spiel gilt die Liste als ungenau: Items der Generation, mit Hinweis
        grob = abfragen.item_list({"spiel": "emerald"})
        self.assertIn("keine eigene Item-Liste", grob["hinweis"])
        # ab ITEMS_GENAU Beschreibungen sind es genau die Items des Spiels
        with im_paket(abfragen, "ITEMS_GENAU", 3):
            for spiel in SPIELE:
                vg = minidb.SPIEL[spiel]
                r = abfragen.item_list({"spiel": spiel})
                soll = {i[2] for i in minidb.ITEMS if (i[0] <= 3 if spiel == "legends-arceus" else i[6] <= minidb.SPIEL_GEN[vg])}
                self.assertEqual({i["name"] for i in r["items"]}, soll, spiel)
                self.assertEqual(r["hinweis"], "", spiel)
                for i in r["items"]:
                    # die TM trägt die Attacke dieses Spiels; in Erweiterungen die des Hauptspiels (die PokéAPI führt die
                    # Maschinen dort; bis 0.59.0 fehlte die Attacke, in der Welt hat die Erweiterung keine eigenen)
                    if i["tasche"] == "Maschinen":
                        nr = int(i["name"][2:])
                        soll_att = next(m for m in minidb.TM if minidb.tm_nummer(m, minidb.ERWEITERUNG.get(spiel, spiel)) == nr)
                        self.assertEqual(i["attacke"]["name"], minidb.ATTACKE[soll_att][2], (spiel, i["name"]))
            em = abfragen.item_list({"spiel": "emerald"})
            self.assertEqual(em["taschen"], ["Items", "Medizin", "Bälle", "Maschinen"])
            saft = next(i for i in em["items"] if i["name"] == "Kräutersaft")
            self.assertEqual((saft["wirkung"], saft["preis"], saft["englisch"]), ("KP +20", 300, False))
        self.ohne_fehler()

    def test_fangtabelle(self):
        baelle = lambda pid, spiel: {x["ball"].split(" (")[0]: x["faktor"] for x in abfragen.detail(pid, {"spiel": spiel})["mehr"]["fangen"]}
        self.assertEqual(baelle(6, "emerald"), {"Pokéball": 1, "Superball": 1.5, "Hyperball": 2, "Netzball": 3})
        self.assertEqual(baelle(6, "scarlet-violet"), {"Pokéball": 1, "Superball": 1.5, "Hyperball": 2, "Netzball": 3.5, "Finsterball": 3})
        self.assertNotIn("Netzball", baelle(4, "scarlet-violet"))               # Glutli ist weder Wasser noch Käfer
        self.assertEqual(baelle(6, "red-blue"), {"Pokéball": 1, "Superball": 1.5, "Hyperball": 2})
        mehr = abfragen.detail(10, {"spiel": "emerald"})["mehr"]
        self.assertEqual((mehr["fangrate"], mehr["eigruppen"], mehr["fang_gen"]), (minidb.ART[10][11], ["Mineral"], 3))
        # je höher der Faktor, desto höher die Chance; mit Status höher als ohne
        f = abfragen.detail(12, {"spiel": "scarlet-violet"})["mehr"]["fangen"]
        self.assertEqual([x["voll"] for x in f[:3]], sorted(x["voll"] for x in f[:3]))
        self.assertTrue(all(x["schlaf"] >= x["voll"] for x in f))
        # Legenden: Arceus hat eigene Bälle (eine Tabelle: abfragen.HISUI_BALLS über /api/meta)
        la = abfragen.detail(14, {"spiel": "legends-arceus"})["mehr"]
        self.assertEqual([x["ball"] for x in la["fangen"]], [b[0] for b in la["fang_hisui"]])
        self.assertEqual([b[:2] for b in la["fang_hisui"]], [b[:2] for b in server.meta()["hisui_baelle"]][:len(la["fang_hisui"])])
        self.ohne_fehler()

    def test_pokemon_go(self):
        """0.98.0: Pokémon GO als Spiel: Pokédex aus PvPoke (Kennungen umgeschrieben, Rückfall auf die Grundform), GO-Werte, WP
        und Attacken auf der Detailseite, Typtabelle mit den Faktoren von GO, Reiter „Aktuell“."""
        from app import pokemongo, store, typen
        D = abfragen.data()
        go = D.game_by["pokemon-go"]
        self.assertEqual(sorted(D.in_game[go["id"]]), [1, 3, 8, 10, 10001, 10002])      # ohne Urdrache, Zappel einmal
        d = abfragen.detail(3, {"spiel": "pokemon-go"})
        g = d["go"]
        self.assertEqual((g["ang"], g["vert"], g["ausd"], g["kumpel"], g["crypto"]), (198, 189, 190, 3, False))
        self.assertEqual([w["wp"] for w in g["wp"]], [pokemongo.wp(198, 189, 190, lv) for lv in pokemongo.LEVEL])
        self.assertEqual(g["fang"][0], {"level": 20, "text": "Raid und Forschung", "von": pokemongo.wp(198, 189, 190, 20, (10, 10, 10)),
                                        "bis": pokemongo.wp(198, 189, 190, 20)})
        self.assertEqual([(m["name"], m["top"], m["typ"]) for m in g["lade"]], [("Blattschlag", True, 12)])
        self.assertEqual(g["lade"][0]["effekt"], {"werte": [1, 0], "ziel": "self", "chance": "0.5"})
        self.assertEqual([m["name"] for m in abfragen.detail(8, {"spiel": "pokemon-go"})["go"]["schnell"]], ["Funkenschlag", "Unknown Move"])
        self.assertTrue(abfragen.detail(1, {"spiel": "pokemon-go"})["go"]["crypto"])
        self.assertEqual(d["faehigkeiten"], [])
        self.assertIsNone(abfragen.detail(12, {"spiel": "pokemon-go"})["go"])           # Urdrache: (noch) nicht in GO
        self.assertIsNone(abfragen.detail(3, {"spiel": "emerald"})["go"])
        # 0.99.25: Reiter Attacken: alle Attacken mit Kennzahlen und den Formen, die sie lernen (Top-TM getrennt)
        att = {m["id"]: m for m in abfragen.go_attacken()["attacken"]}
        self.assertEqual((att["FUNKENSCHLAG_FAST"]["name"], att["FUNKENSCHLAG_FAST"]["dpt"], att["FUNKENSCHLAG_FAST"]["ept"]), ("Funkenschlag", 2.0, 2.33))
        self.assertEqual((att["BLATTSCHLAG"]["dpe"], att["BLATTSCHLAG"]["dpt"], att["BLATTSCHLAG"]["top"]), (2.0, None, [3]))
        self.assertEqual(att["REMPLER_FAST"]["formen"], [1, 3, 10, 10001, 10002])
        self.assertEqual(list(att)[:2], [m for m in att if att[m]["schnell"]][:2])              # Sofort-Attacken zuerst
        # 0.99.91: Mega-Attacke „+“: eigener Name, nur bei der Mega-Form, dort als Lade-Attacke mit Marke; andere Extras fallen weg
        self.assertEqual((att["BLATTSCHLAG_PLUS"]["name"], att["BLATTSCHLAG_PLUS"]["mega"], att["BLATTSCHLAG_PLUS"]["formen"]),
                         ("Blattschlag+", True, [10001]))
        self.assertEqual((att["BLATTSCHLAG"]["name"], att["BLATTSCHLAG"]["mega"]), ("Blattschlag", False))
        mega = abfragen.detail(10001, {"spiel": "pokemon-go"})["go"]["lade"]
        self.assertEqual([(m["name"], m["mega"]) for m in mega], [("Blattschlag", False), ("Blattschlag+", True)])
        self.assertEqual([m["mega"] for m in g["lade"]], [False])
        # 0.99.26: Ligen auf der Detailseite: WP-Grenze aus den Werten, Rang aus der Rangliste (auch Crypto), Gegner mit Namen
        eintrag = lambda k, w: {"id": k, "wertung": w, "teile": [1, 2, 3, 4, 5, 6], "moveset": ["REMPLER_FAST", "BLATTSCHLAG"],
                                "paarungen": [["zappel", 700]], "konter": [["keimling_shadow", 300], ["unbekannt", 400]]}
        store.save_json(pokemongo.DATEI, {"rang_stand": "2026-12-08T06:00:00+00:00", "rang": {
            "1500": [eintrag("zappel", 90), eintrag("dornwald", 80), eintrag("dornwald_shadow", 70)]}})
        try:
            pvp = abfragen.detail(3, {"spiel": "pokemon-go"})["go"]["pvp"]
        finally:
            store.save_json(pokemongo.DATEI, {})
        sl = pvp["ligen"][0]
        self.assertEqual((sl["name"], sl["grenze"], sl["werte"], pvp["hoechstlevel"]), ("Superliga", 1500, pokemongo.liga(198, 189, 190, 1500), 50))
        self.assertEqual([(r["crypto"], r["rang"], r["von"]) for r in sl["rang"]], [(False, 2, 3), (True, 3, 3)])
        self.assertEqual([m["name"] for m in sl["rang"][0]["moveset"]], ["Rempler", "Blattschlag"])
        self.assertEqual(sl["rang"][0]["rollen"][0], {"name": "Lead", "wertung": 1})
        self.assertEqual(sl["rang"][0]["paarungen"], [{"id": 8, "name": "Zappel", "crypto": False, "wertung": 700}])
        self.assertEqual([(g["id"], g["crypto"]) for g in sl["rang"][0]["konter"]], [(1, True), (None, False)])
        self.assertEqual(pvp["ligen"][1]["rang"], [])                                    # Hyperliga ohne Rangliste
        # 0.99.27: Team für eine Liga. Keimling und Dornwald (Pflanze) teilen Schwächen; der Konter Zappel (Elektro) ist eine
        # Lücke, weil im Team keine Attacke ihn sehr effektiv trifft. Vorschläge nach geschlossenen Lücken, dann nach Platz;
        # ein Mitglied ohne Form in GO (999) fällt weg.
        rang = lambda k, w, mv, konter: {"id": k, "wertung": w, "teile": [1, 2, 3, 4, 5, 6], "moveset": mv, "paarungen": [],
                                        "konter": [[x, 300] for x in konter]}
        store.save_json(pokemongo.DATEI, {"rang_stand": "2026-12-08T07:00:00+00:00", "rang": {"1500": [
            rang("zappel", 95, ["FUNKENSCHLAG_FAST"], []), rang("dornwald", 90, ["REMPLER_FAST", "BLATTSCHLAG"], ["zappel"]),
            rang("keimling_shadow", 85, ["REMPLER_FAST", "BLATTSCHLAG"], ["zappel"]), rang("steinchen_fest", 80, ["REMPLER_FAST"], [])]}})
        try:
            t = abfragen.go_team({"liga": "1500", "m": "3,1c,999"})
            voll = abfragen.go_team({"liga": "1500", "m": "3,1c,8"})
            fremd = abfragen.go_team({"liga": "7", "m": ""})
        finally:
            store.save_json(pokemongo.DATEI, {})
        self.assertEqual([(m["id"], m["crypto"], m["rang"]["rang"]) for m in t["mitglieder"]], [(3, False, 2), (1, True, 3)])
        self.assertEqual(t["mitglieder"][1]["name"], "Keimling (Crypto)")
        self.assertEqual(t["mitglieder"][0]["rang"]["moveset"][1], {"id": "BLATTSCHLAG", "name": "Blattschlag", "typ": 12})
        self.assertIn({"typ": 10, "mitglieder": ["Dornwald", "Keimling (Crypto)"]}, t["schwaechen"])  # Feuer trifft beide
        self.assertEqual(t["luecken"], [{"id": 8, "crypto": False, "name": "Zappel", "gegen": ["Dornwald", "Keimling (Crypto)"]}])
        self.assertEqual([(v["id"], v["deckt"]) for v in t["vorschlaege"]], [(8, 0), (10, 0)])
        self.assertEqual([k["rang"] for k in t["kandidaten"]], [1, 2, 3, 4])
        self.assertEqual((len(voll["mitglieder"]), voll["vorschlaege"]), (3, []))                     # voll: keine Vorschläge
        self.assertEqual((fremd["liga"]["grenze"], t["plaetze"]), (1500, 3))                         # unbekannte Liga → Superliga
        # Typtabelle: ×1,6, ×0,625 und ×0,390625 statt ×0; mehrere Typen als Produkt
        ch = abfragen.type_chart({"spiel": "pokemon-go"})["tabelle"]
        self.assertEqual((ch["12"]["11"], ch["12"]["10"], ch["1"]["8"]), (1.6, 0.625, 0.390625))
        self.assertEqual(typen.product(abfragen.chart_of(D, go, 9), 10, [12, 15]), 2.56)
        self.assertEqual(typen.product(abfragen.chart_of(D, go, 9), 1, [8, 6]), 0.244141)
        # Reiter „Aktuell“: deutsche Namen und Stufen, Form aus dem Bildnamen, doppelte Einträge einmal, abgelaufene Events weg
        store.save_json(pokemongo.DATEI, {"aktuell_stand": "2026-12-07T05:00:00+00:00", "liste": [
            {"teil": "raids", "art": 7, "form": "hisui", "name": "Hisuian Flutor", "gruppe": "5-Star Raids", "shiny": True, "wp": [1, 2]},
            {"teil": "raids", "art": 8, "form": "", "name": "Zappel", "gruppe": "1-Star Raids", "shiny": False, "wp": [3, 4]},
            {"teil": "raids", "art": 8, "form": "", "name": "Zappel", "gruppe": "1-Star Raids", "shiny": False, "wp": [3, 4]},
            {"teil": "eggs", "art": 1, "form": "", "name": "Keimling", "gruppe": "2 km", "shiny": False, "wp": [5, 5]},
            {"teil": "research", "art": 1, "form": "", "name": "Keimling", "gruppe": "Make 3 Great Throws in a row", "shiny": False, "wp": None},
            {"teil": "raids", "art": 999, "form": "", "name": "Unbekannt", "gruppe": "Mega Raids", "shiny": False, "wp": None}],
            "events": [{"name": "Vorbei", "art": "Event", "ab": "2026-11-01T10:00:00.000", "bis": "2026-11-02T10:00:00.000", "link": ""},
                       {"name": "Läuft", "art": "Event", "ab": "2026-12-01T10:00:00.000", "bis": "2026-12-20T10:00:00.000", "link": ""},
                       {"name": "Ohne Ende", "art": "Max Battles", "ab": "", "bis": "", "link": ""}]})
        try:
            a = abfragen.go_aktuell({}, datetime(2026, 12, 7, tzinfo=timezone.utc))
        finally:
            store.save_json(pokemongo.DATEI, {})
        raids = a["teile"][0]
        self.assertEqual([(gr["name"], [p["id"] for p in gr["pokemon"]]) for gr in raids["gruppen"]],
                         [("5-Sterne-Raids", [10002]), ("1-Stern-Raids", [8])])
        self.assertEqual(a["teile"][1]["gruppen"], [{"name": "2 km", "pokemon": [{"id": 1, "art": 1, "name": "Keimling", "typen": [12],
                                                                                    "shiny": False, "wp": [5, 5]}]}])
        self.assertEqual([e["name"] for e in a["events"]], ["Läuft", "Ohne Ende"])
        # 0.99.61: Aufgaben und Event-Arten auf Deutsch, Unbekanntes bleibt
        self.assertEqual([gr["name"] for gr in a["teile"][2]["gruppen"]], ["Mach 3 großartige Würfe hintereinander"])
        self.assertEqual([e["art"] for e in a["events"]], ["Event", "Dyna-Kämpfe"])
        de = abfragen.aufgabe_de
        self.assertEqual([de(t) for t in ("Catch 20 Grass- or Water-type Pokémon", "Catch a Dragon-type Pokémon", "Make a Great Throw",
                                          "Hatch an Egg", "Spin 3 PokéStops or Gyms", "Catch 3 Foo-type Pokémon")],
                         ["Fange 20 Pokémon vom Typ Pflanze/Wasser", "Fange ein Pokémon vom Typ Drache", "Mach einen großartigen Wurf",
                          "Brüte ein Ei aus", "Drehe an 3 PokéStops oder Arenen", "Catch 3 Foo-type Pokémon"])

    def test_spielprofil(self):
        """0.60.0: Was die Detailseite zeigt, folgt dem Spielprofil (app/spiele.py), nicht mehr der Kennung des Spiels."""
        D = abfragen.data()
        self.assertEqual(len(D.games), len(minidb.SPIEL) + len(spiele.EIGENE))
        for g in D.games:                                                       # jedes Spiel hat einen Eintrag, dieselbe Generation
            self.assertTrue(spiele.bekannt(g["kennung"]), g["kennung"])
            self.assertEqual(spiele.profil(g["kennung"])["gen"], g["gen"], g["kennung"])
        mehr = lambda spiel: abfragen.detail(1, {"spiel": spiel})["mehr"]
        hat = lambda spiel, *felder: [f in mehr(spiel) for f in felder]
        # Ei-Gruppen nur, wo es Zucht gibt; EV-Ausbeute nur, wo es EVs gibt
        self.assertEqual(hat("emerald", "eigruppen", "eizyklen", "ev"), [True, True, True])
        self.assertEqual(hat("gold-silver", "eigruppen", "ev"), [True, False])
        self.assertEqual(hat("red-blue", "eigruppen", "ev"), [False, False])
        self.assertEqual(hat("legends-za", "eigruppen", "eizyklen", "ev"), [False, False, True])
        for spiel in ("colosseum", "xd", "lets-go-pikachu-lets-go-eevee", "legends-arceus", "mega-dimension", "champions"):
            self.assertEqual(hat(spiel, "eigruppen", "eizyklen"), [False, False], spiel)
        for spiel in ("lets-go-pikachu-lets-go-eevee", "legends-arceus", "champions", "pokopia"):
            self.assertEqual(hat(spiel, "ev"), [False], spiel)
        # Fangchance: genau, als Richtwert (auch in der Erweiterung von Legenden: Z-A) oder gar nicht (Kampfspiel)
        self.assertEqual({s_: mehr(s_)["fang_grob"] for s_ in ("emerald", "scarlet-violet", "gold-silver", "legends-za", "mega-dimension",
                                                             "lets-go-pikachu-lets-go-eevee", "legends-arceus")},
                         {"emerald": False, "scarlet-violet": False, "gold-silver": True, "legends-za": True, "mega-dimension": True,
                          "lets-go-pikachu-lets-go-eevee": True, "legends-arceus": False})
        self.assertEqual(hat("champions", "fangrate", "fangen", "fang_grob", "fang_gen", "schlaf_faktor"), [True, False, False, False, False])
        self.assertEqual(hat("legends-arceus", "fangen", "fang_hisui"), [True, True])
        self.assertEqual(hat("emerald", "fangen", "fang_hisui"), [True, False])
        # die Oberfläche bekommt je Spiel genau ihre Felder, auch für Pokémon HOME
        sp = {g["kennung"]: g["profil"] for g in server.meta()["spiele"]}
        self.assertEqual(set(sp), set(minidb.SPIEL) | {"pokopia", "pokemon-go", spiele.HOME})
        for kennung, pr in sp.items():
            self.assertEqual(pr, spiele.fuer_oberflaeche(spiele.profil(kennung)), kennung)
        self.assertEqual((sp["champions"]["kampf"], sp["the-teal-mask"]["auftraege"], sp["mega-dimension"]["auftraege"],
                          sp["legends-arceus"]["werte"], sp[spiele.HOME]["werte"]), (True, "the-indigo-disk", "legends-za", "el", "ev"))
        # Aufträge: die Erweiterung fragt unter dem Schlüssel ihres Hauptspiels, Karmesin/Purpur die Blaubeer-Missionen
        self.assertEqual([abfragen.request_list({"spiel": s_}).get("spiel") for s_ in
                          ("legends-arceus", "legends-za", "mega-dimension", "the-teal-mask", "the-indigo-disk", "emerald", "")],
                         ["legends-arceus", "legends-za", "legends-za", "the-indigo-disk", "the-indigo-disk", None, "legends-arceus"])
        self.ohne_fehler()

    def test_spiel_ohne_profil_steht_im_register(self):
        """Ein Spiel der Datenbank ohne Eintrag in app/spiele.py läuft als Hauptspiel seiner Generation und wird gemeldet."""
        os.remove(db.pokeapi_path())
        shutil.copy(minidb.pfad(), db.pokeapi_path())
        con = sqlite3.connect(db.pokeapi_path())
        con.execute("INSERT INTO spiel VALUES (2000, 'legends-morgen', 'Legenden: Morgen', 2, 99)")
        con.execute("UPDATE spiel SET gen = 4 WHERE kennung = 'emerald'")
        con.commit()
        con.close()
        D = abfragen.data()
        self.assertEqual(dict(abfragen.profil(D.game_by["legends-morgen"])), spiele.grund(2))
        self.assertTrue(abfragen.no_abilities(D.game_by["legends-morgen"]))
        self.assertEqual(abfragen.profil(D.game_by["emerald"])["gen"], 4)       # wie überall sonst gilt die Generation der Datenbank
        self.assertEqual(sorted((e["wo"], e["art"], e["text"]) for e in fehler.liste()),
                         [("spiele.profil", "Generation weicht ab", "emerald: Datenbank 4, Profil 3; es gilt die der Datenbank"),
                          ("spiele.profil", "Spiel ohne Profil",
                           "legends-morgen gilt als Hauptspiel der Generation 2; Eintrag in app/spiele.py fehlt")])
        self.assertIn("legends-morgen", [g["kennung"] for g in server.meta()["spiele"]])

    def test_team(self):
        ev = abfragen.team_view({"spiel": "scarlet-violet", "ids": [3, 5, 7], "details": [{}, {}, {"tera": TYP["Elektro"]}]})
        self.assertEqual([m["name"] for m in ev["mitglieder"]], ["Dornwald", "Lohrax", "Flutor"])
        self.assertEqual([v["slot"] for v in ev["verbesserungen"]], [0, 1, 2])
        self.assertEqual(ev["nicht_im_spiel"], [])
        self.assertEqual(set(ev["abgedeckt"]) | set(ev["nicht_abgedeckt"]), set(range(1, 19)))
        self.assertEqual(ev["matrix"]["3"][str(TYP["Pflanze"])], 0.25)          # Pflanze/Gift gegen Pflanze
        self.assertEqual([t["slot"] for t in ev["tera"]], [2])
        self.assertIn(TYP["Boden"], ev["tera"][0]["neu"])                       # Tera Elektro: neu schwach gegen Boden
        # Tera gibt es nur in Karmesin/Purpur; wer nicht im Spiel ist, wird genannt
        la = abfragen.team_view({"spiel": "legends-arceus", "ids": [14, 14, 12], "details": [{"tera": TYP["Elektro"]}, {}, {}]})
        self.assertEqual((la["tera"], la["nicht_im_spiel"]), ([], [2]))
        best = abfragen.team_optimize({"spiel": "scarlet-violet", "filter": {"ohne_leg": 1, "endstufe": 1}})["teams"][0]
        self.assertEqual(len(best["ids"]), 6)
        self.assertNotIn(12, best["ids"])                                       # Urdrache ist legendär
        self.assertTrue(all(m["endstufe"] for m in best["mitglieder"]))
        vor = abfragen.team_suggest({"spiel": "scarlet-violet", "ids": [3]})["rows"]
        self.assertTrue(vor and 3 not in [r["id"] for r in vor])
        self.assertEqual([r["plus"] for r in vor], sorted((r["plus"] for r in vor), reverse=True))
        mu = abfragen.team_matchup({"spiel": "scarlet-violet", "ids": [3], "gegner": [5, 7]})
        self.assertEqual([e["gegner"]["name"] for e in mu["einzeln"]], ["Lohrax", "Flutor"])
        self.assertEqual(mu["einzeln"][1]["rows"][0]["austeilen"], 2.0)         # Pflanze trifft Wasser/Eis doppelt
        # Gefangene: Filter und Empfehlungen
        server.set_mark("gefangen", {"spiel": "scarlet-violet", "id": [1]})
        self.assertEqual([x["name"] for x in abfragen.search({"spiel": "scarlet-violet", "nur": "gef"})["rows"]], ["Keimling"])
        self.assertEqual(abfragen.search({"spiel": "scarlet-violet", "nur": "schill"})["rows"], [])     # 0.93.0: gefangen ist nicht schillernd
        server.set_mark("schillernd", {"spiel": "scarlet-violet", "id": [1]})
        self.assertEqual([x["name"] for x in abfragen.search({"spiel": "scarlet-violet", "nur": "schill"})["rows"]], ["Keimling"])
        alle = abfragen.search({"spiel": "scarlet-violet", "limit": 500})["n"]                   # 0.95.0: als Shiny erhältlich
        self.assertEqual(abfragen.search({"spiel": "scarlet-violet", "nur": "shinyok", "limit": 500})["n"], alle)
        with im_paket(abfragen, "shiny_locks", return_value={"tausch": [], "nie": [1], "gen1": False}):
            ok = abfragen.search({"spiel": "scarlet-violet", "nur": "shinyok", "limit": 500})
        self.assertEqual((ok["n"], 1 in [r["id"] for r in ok["rows"]]), (alle - 1, False))
        with im_paket(abfragen, "shiny_locks", return_value={"tausch": [1], "nie": [], "gen1": False}):    # 0.99.11: nur per Tausch zählt nicht
            self.assertEqual(abfragen.search({"spiel": "scarlet-violet", "nur": "shinyok", "limit": 500})["n"], alle - 1)
        with im_paket(abfragen, "shiny_locks", return_value={"tausch": [], "nie": [], "gen1": True}):     # 0.99.12: Generation I leer
            self.assertEqual(abfragen.search({"spiel": "scarlet-violet", "nur": "shinyok", "limit": 500})["n"], 0)
        r = abfragen.team_caught({"spiel": "scarlet-violet", "ids": [5, 7]})
        self.assertEqual(r["gefangen"], 1)
        self.assertTrue(r["alternativen"] or r["potential"])
        self.ohne_fehler()

    def test_schaden_und_werte(self):
        erd = minidb.ATTACKE["erdstoss"][0]
        r = abfragen.damage_view({"spiel": "scarlet-violet", "ids": [10], "details": [{"attacken": [erd]}], "slot": 0, "attacke": erd,
                                  "verteidiger": [5, 9, 11]})
        self.assertEqual((r["angreifer"], r["attacke"], r["staerke"], r["stab"], r["level"], r["gen"]), ("Steinchen", "Erdstoß", 100, 1.5, 50, 9))
        lohrax, donnrik, nebula = r["rows"]
        self.assertEqual(lohrax["eff"], 2.0)
        self.assertEqual(lohrax["grund"], (22 * 100 * lohrax["angriff"] // lohrax["verteidigung"]) // 50 + 2)
        self.assertEqual(len(lohrax["werte"]), 16)
        self.assertEqual((lohrax["min"], lohrax["max"]), (min(lohrax["werte"]), max(lohrax["werte"])))
        self.assertIn("Basis 80", lohrax["a_info"])
        self.assertEqual((donnrik["eff"], donnrik["max"]), (0.0, 0))            # Flug
        self.assertEqual((nebula["max"], nebula["faehigkeit_vert"]), (0, "Schwebe"))
        self.assertEqual(abfragen.damage_view({"spiel": "scarlet-violet", "ids": [10], "slot": 3, "attacke": erd})["rows"], [])
        # Generation 1 rechnet mit eigener Formel; Legenden: Arceus mit Effort Levels
        rb = abfragen.damage_view({"spiel": "red-blue", "ids": [5], "details": [{"attacken": [erd]}], "slot": 0, "attacke": erd, "verteidiger": [3]})
        self.assertEqual((rb["gen"], len(rb["rows"])), (1, 1))
        self.assertGreater(rb["rows"][0]["max"], 0)
        kw = {"spiel": "legends-arceus", "ids": [14], "slot": 0, "attacke": 1, "verteidiger": [8]}
        la0 = abfragen.damage_view({**kw, "details": [{"attacken": [1]}]})
        la10 = abfragen.damage_view({**kw, "details": [{"attacken": [1], "el": [0, 10, 0, 0, 0, 0]}]})
        self.assertEqual((la10["art"], la10["el"]), ("la", 10))
        self.assertGreater(la10["rows"][0]["angriff"], la0["rows"][0]["angriff"])
        # Statuswerte: Urdrache, Angriff 150, 252 EV, Level 100, neutrales Wesen: ⌊(2·150 + 31 + 63) · 100 / 100⌋ + 5 = 399
        sv = abfragen.stats_view({"spiel": "scarlet-violet", "id": 12, "level": 100, "evs": [0, 252, 0, 0, 4, 252]})
        self.assertEqual((len(sv["rows"]), sv["gen"], sv["rows"][1]["wert"]), (6, 9, 399))
        self.assertEqual(sv["rows"][0]["wert"], 2 * 105 + 31 + 100 + 10)        # KP ohne EV
        self.assertEqual(abfragen.stats_view({"spiel": "legends-arceus", "id": 14})["rows"], [])
        self.ohne_fehler()

    def test_schaden_mit_statusstufen(self):
        """0.99.113: Stufen je Wert und Rolle in allen drei Ansichten; Attacken, die mit anderen Werten rechnen."""
        erd, D = minidb.ATTACKE["erdstoss"][0], abfragen.data()
        kw = {"spiel": "champions", "ids": [10], "details": [{"attacken": [erd], "sp": [0, 32, 16, 0, 0, 0]}], "slot": 0, "attacke": erd, "verteidiger": [5], "flaeche": False}
        r = lambda a=(), v=(), **k: abfragen.damage_view({**kw, **k, "stufen": {"a": [0, *a] + [0] * (5 - len(a)), "v": [0, *v] + [0] * (5 - len(v))}})
        z = lambda *a, **k: r(*a, **k)["rows"][0]
        ohne = abfragen.damage_view(kw)["rows"][0]
        self.assertEqual(z(), ohne)
        self.assertEqual((z([2])["angriff"], z([-1])["angriff"], z([], [0, 1])["verteidigung"]), (ohne["angriff"] * 2, ohne["angriff"] * 2 // 3, ohne["verteidigung"] * 3 // 2))
        self.assertEqual(z([0, 0, 6, 0], [6, 0, 6, 6])["werte"], ohne["werte"])                      # andere Werte ändern nichts
        self.assertIn("Stufe +1 (×1,5)", z([1])["a_info"])
        self.assertIn("Stufe −1 (×0,66)", z([], [0, -1])["d_info"])
        krit = z([-2], krit=1)
        self.assertEqual(krit["werte"], z(krit=1)["werte"])
        self.assertIn("Stufe −2 zählt nicht", krit["a_info"])
        self.assertEqual(abfragen.damage_view({**kw, "stufen": {"a": "x", "v": [1]}})["rows"][0], ohne)     # Unsinn zählt nicht
        self.assertEqual(z([99])["angriff"], ohne["angriff"] * 4)
        # Übersicht und Gegenrichtung
        st = {"a": [0, 2, 0, 0, 0, 0], "v": [0] * 6}
        self.assertEqual(abfragen.damage_matrix({**kw, "stufen": st})["rows"][0]["zellen"][0]["werte"], z([2])["werte"])
        store.save_json("smogon_einzel.json", minidb.NUTZUNG)
        g = lambda **k: abfragen.damage_gegen({"spiel": "champions", "art": "einzel", "ids": [5], "details": [{}], "verteidiger": [3], "flaeche": False, **k})["rows"][0]["zellen"][0]
        self.assertGreater(g(stufen={"a": [0, 2, 0, 2, 0, 0], "v": [0] * 6})["max"], g()["max"])
        # Legenden: Arceus hat eigene Stufen, hier nicht eingerechnet
        la = {"spiel": "legends-arceus", "ids": [14], "slot": 0, "attacke": 1, "verteidiger": [8], "details": [{"attacken": [1]}]}
        self.assertEqual(abfragen.damage_view({**la, "stufen": st})["rows"], abfragen.damage_view(la)["rows"])
        # Body Press, Schmarotzer, Psychoschock und Sanctoklinge: dieselbe Attacke unter anderer Kennung
        als = lambda k, **m: mock.patch.dict(D.moves[erd], kennung=k, **m)
        b, form = minidb.ART[10][6], minidb.ART[5][6]
        self.assertEqual(r()["angriff_aus"], "")
        with als("body-press"):
            x = r([6, 2])
            self.assertEqual((x["angriff_aus"], x["sp"], x["rows"][0]["angriff"]), ("vert", 16, (b[2] + 36) * 2))
            self.assertTrue(x["rows"][0]["a_info"].startswith("eigene Verteidigung: "))
            self.assertIn("rechnet mit der eigenen Verteidigung", x["eingerechnet"][0])
        with als("foul-play"):
            x = r([6], [2], vert="set", verteidiger_details=[{"sp": [0, 10, 0, 0, 0, 0]}])
            self.assertEqual((x["angriff_aus"], x["rows"][0]["angriff"]), ("ziel", (form[1] + 30) * 2))
            self.assertIn("vom Ziel: ", x["rows"][0]["a_info"])
        with als("sacred-sword"):
            x = r([], [0, 6])
            self.assertEqual(x["rows"][0]["werte"], ohne["werte"])
            self.assertIn("übergeht die Statusstufen", x["eingerechnet"][0])
        self.ohne_fehler()

    def test_champions_rechnet_mit_statuspunkten(self):
        erd = minidb.ATTACKE["erdstoss"][0]
        # Werte: immer Level 50, IV 31; Urdrache mit Angriff 150 und 32 Punkten: 150 + 32 + 20
        sv = abfragen.stats_view({"spiel": "champions", "id": 12, "level": 100, "ivs": [0] * 6, "evs": [2, 32, 0, 0, 0, 32]})
        self.assertEqual((sv["art"], sv["level"], sv["ev_gesamt"], sv["minzen"]), ("sp", 50, 66, False))
        self.assertEqual([sv["rows"][i]["wert"] for i in (0, 1, 2)], [105 + 2 + 75, 202, sv["rows"][2]["basis"] + 20])
        # Schaden: Punkte zählen, EVs, IVs und Tera-Typ aus anderen Spielen nicht
        kw = {"ids": [10], "slot": 0, "attacke": erd, "verteidiger": [5]}
        ch = lambda **d: abfragen.damage_view({"spiel": "champions", **kw, "details": [dict({"attacken": [erd]}, **d)]})
        leer, voll, halb = ch(sp=[0] * 6), ch(sp=[0, 32, 0, 0, 0, 0]), ch(sp=[0, 16, 0, 0, 0, 0])
        basis = 80
        self.assertEqual([x["rows"][0]["angriff"] for x in (leer, halb, voll)], [basis + 20, basis + 36, basis + 52])
        self.assertEqual((voll["sp"], voll["ev"], ch()["sp"]), (32, None, None))
        self.assertEqual(ch()["rows"][0]["werte"], voll["rows"][0]["werte"])                   # nicht eingetragen: voll investiert
        fremd = ch(sp=[0, 32, 0, 0, 0, 0], evs=[0] * 6, ivs=[0] * 6, tera=13)
        self.assertEqual((fremd["tera"], fremd["rows"][0]["werte"]), (None, voll["rows"][0]["werte"]))
        self.assertEqual(abfragen.damage_view({"spiel": "champions", **kw, "details": [{"attacken": [erd]}], "tera_vert": 13})["rows"],
                         ch()["rows"])
        self.assertIn("32 Punkte", voll["rows"][0]["a_info"])
        self.assertIn("0 Punkte", voll["rows"][0]["d_info"])
        self.assertNotIn("EV", voll["rows"][0]["a_info"] + voll["rows"][0]["d_info"])
        self.ohne_fehler()

    def test_haeufige_gegner_je_kampfart(self):
        von = lambda name, fmt: {"format": fmt, "monat": "2026-11", "grenze": 1630, "kaempfe": 9, "pokemon": [{"name": name, "anteil": 50.0}]}
        store.save_json("smogon.json", von("Dornwald", "doppelformat"))
        self.assertEqual(abfragen.smogon_view("champions", "einzel")["rows"], [])          # nie die Statistik der anderen Kampfart
        store.save_json("smogon_einzel.json", von("Lohrax", "einzelformat"))
        self.assertEqual([(r["format"], r["rows"][0]["id"]) for r in (abfragen.smogon_view("champions", a) for a in ("einzel", "doppel", None))],
                         [("einzelformat", 5), ("doppelformat", 3), ("doppelformat", 3)])
        self.ohne_fehler()

    def test_champions_gegen_haeufige_sets(self):
        """0.99.107: Verteidiger mit Punkten, Wesen, Item und Mega-Form aus der Nutzungsstatistik."""
        store.save_json("smogon_einzel.json", minidb.NUTZUNG)
        rows = {r["id"]: r for r in abfragen.smogon_view("champions", "einzel")["rows"]}
        s = rows[3]["set"]
        self.assertEqual((s["form"], s["name"], s["typen"]), (10001, "Mega-Dornwald", [TYP["Pflanze"], TYP["Unlicht"]]))
        self.assertIn("2 KP / 32 SpA / 32 Init, Blattamulett", s["text"])
        self.assertEqual((rows[5]["set"]["form"], rows[12]["set"]), (5, None))
        self.assertIsNone(abfragen.smogon_view("scarlet-violet", "einzel")["rows"][0]["set"])                # nur, wo Punkte zählen
        erd = minidb.ATTACKE["erdstoss"][0]
        kw = {"spiel": "champions", "art": "einzel", "ids": [10], "slot": 0, "attacke": erd, "details": [{"sp": [0, 32, 0, 0, 0, 0]}], "flaeche": False}
        r = lambda ids, **k: abfragen.damage_view({**kw, "verteidiger": ids, "vert": "set", **k})["rows"]
        dorn, loh, ur = r([3, 5, 12])
        werte = {3: minidb.FORMEN[0][8], 5: minidb.ART[5][6]}
        self.assertEqual((dorn["id"], dorn["form"], dorn["name"], dorn["kp"], dorn["verteidigung"]), (3, 10001, "Mega-Dornwald", werte[3][0] + 2 + 75, werte[3][2] + 20))
        wesen = abfragen.kampf._paste_names(abfragen.data())["nat_mod"][abfragen.haeufigstes_set(abfragen.data(), store.load_json("smogon_einzel.json", {})["pokemon"][1])["wesen"]]
        self.assertEqual((loh["kp"], loh["verteidigung"]), (werte[5][0] + 32 + 75, (werte[5][2] + 32 + 20) * (11 if wesen[0] == 2 else 10) // 10))
        self.assertIn("32 Punkte", loh["d_info"])
        self.assertEqual((ur["set"], ur["id"]), ("", 12))                                                       # ohne Set: ohne Punkte
        self.assertEqual(ur["kp"], minidb.ART[12][6][0] + 75)
        self.assertEqual(r([10001])[0]["kp"], dorn["kp"])                                                        # als Mega-Form gewählt: dasselbe Set
        # das eigene Team rechnet mit seinen eingetragenen Punkten, nicht mit dem häufigsten Set
        self.assertEqual([x["kp"] for x in r([5, 5], verteidiger_details=[{"sp": [10, 0, 0, 0, 0, 0]}, {}])], [werte[5][0] + 85, werte[5][0] + 75])
        # in anderen Spielen gibt es keine Punkte: wie „nicht investiert“
        sv = lambda vert: abfragen.damage_view({**kw, "spiel": "scarlet-violet", "verteidiger": [5], "vert": vert})["rows"]
        self.assertEqual(sv("set"), sv("0"))
        self.ohne_fehler()

    def test_champions_gegner_greifen_an(self):
        """0.99.107: die Gegenrichtung nimmt je Gegner die stärkste der häufigsten Attacken seines Sets."""
        store.save_json("smogon_einzel.json", minidb.NUTZUNG)
        body = {"spiel": "champions", "art": "einzel", "ids": [5, 9], "details": [{"sp": [32, 0, 0, 0, 0, 0]}, {}], "verteidiger": [3, 5, 12], "flaeche": False}
        g = abfragen.damage_gegen(body)
        self.assertEqual([x["name"] for x in g["gegner"]], ["Mega-Dornwald", "Lohrax", "Urdrache"])
        self.assertEqual([(m["id"], [bool(z) for z in m["zellen"]]) for m in g["rows"]], [(5, [True, True, False]), (9, [True, True, False])])
        z = g["rows"][0]["zellen"][0]
        self.assertEqual((z["kp"], z["name"]), (minidb.ART[5][6][0] + 32 + 75, "Lohrax"))
        # dieselbe Zahl wie einzeln gerechnet, und keine andere Attacke des Sets trifft härter
        s = abfragen.haeufigstes_set(abfragen.data(), store.load_json("smogon_einzel.json", {})["pokemon"][0])
        einzeln = [abfragen.damage_view({"spiel": "champions", "ids": [s["form"]], "details": [s], "slot": 0, "attacke": a, "verteidiger": [5], "vert": "set",
                                         "verteidiger_details": [{"sp": [32, 0, 0, 0, 0, 0]}], "flaeche": False}).get("rows") for a in s["attacken"]]
        self.assertEqual(z["max"], max(x[0]["max"] for x in einzeln if x))
        self.assertEqual(abfragen.damage_gegen({**body, "spiel": "scarlet-violet"}), {"rows": [], "gegner": []})
        self.ohne_fehler()

    def test_champions_sammlung_in_home(self):
        """0.99.111: Im Kampfspiel zählt zur Sammlung, was in HOME gefangen und dort spielbar ist; sonst nirgends."""
        spiel = {"spiel": "champions", "filter": {"nur": "gef"}}
        self.assertEqual(abfragen.team_optimize(spiel)["pool"], 0)
        server.set_mark("gefangen", {"spiel": "pokemon-home", "id": [3, 9, 1]})            # Keimling (1) steht nicht im Kader
        server.set_mark("gefangen", {"spiel": "champions", "id": [9, 12]})
        D = abfragen.data()
        self.assertEqual(abfragen.aus_home(D, "champions"), {3})                             # Donnrik ist schon in Champions markiert
        self.assertEqual((abfragen.aus_home(D, "scarlet-violet"), abfragen.aus_home(D, "pokemon-home"), abfragen.aus_home(D, None)), (set(), set(), set()))
        r = abfragen.team_optimize(spiel)
        self.assertEqual((r["pool"], {m["id"]: m["aus_home"] for m in r["teams"][0]["mitglieder"]}), (3, {3: True, 9: False, 12: False}))
        v = abfragen.team_suggest(dict(spiel, ids=[9]))
        self.assertEqual({x["id"]: x["aus_home"] for x in v["rows"]}, {3: True, 12: False})
        c = abfragen.team_caught({"spiel": "champions", "ids": [9]})
        self.assertEqual((c["gefangen"], c["aus_home"]), (2, 1))
        self.assertTrue(all(x["aus_home"] == (x["id"] == 3) for x in c["alternativen"]))
        # schillernd: nur die schillernde Marke in HOME; der Pokémon-Reiter (Übertragen) bleibt bei der Sammlung des Spiels
        self.assertEqual(abfragen.team_optimize({"spiel": "champions", "filter": {"nur": "schill"}})["pool"], 0)
        server.set_mark("schillernd", {"spiel": "pokemon-home", "id": [3]})
        self.assertEqual(abfragen.team_optimize({"spiel": "champions", "filter": {"nur": "schill"}})["pool"], 1)
        self.assertEqual(sorted(x["id"] for x in abfragen.search({"spiel": "champions", "nur": "gef"})["rows"]), [9, 12])
        self.assertEqual(abfragen.team_optimize({"spiel": "scarlet-violet", "filter": {"nur": "gef"}})["pool"], 0)
        self.ohne_fehler()

    def test_champions_auswahlhilfe(self):
        """0.99.109: Vorschläge für die Teamvorschau aus denselben Zahlen wie der Schadensrechner."""
        store.save_json("smogon_einzel.json", minidb.NUTZUNG)
        nacht = minidb.ATTACKE["nachtklaue"][0]
        stein = minidb.ITEM["blattamulett"][0]
        body = {"spiel": "champions", "art": "einzel", "ids": [3, 5, 9, 12], "gegner": [5, 12, 5],
                "details": [{"attacken": [nacht], "sp": [0, 32, 0, 0, 0, 32], "item": stein}, {}, {}, {}]}
        r = abfragen.team_auswahl(body)
        self.assertEqual((r["groesse"], [g["id"] for g in r["gegner"]], len(r["team"])), (3, [5, 12], 4))         # doppelt gewählt zählt einmal
        self.assertEqual((r["team"][0]["name"], r["team"][0]["angenommen"], r["team"][1]["angenommen"]), ("Mega-Dornwald", [], ["punkte", "attacken"]))
        self.assertEqual([g["angenommen"] for g in r["gegner"]], [False, False])
        self.assertTrue(all(len(v["ids"]) == 3 and len(v["antworten"]) == 2 for v in r["vorschlaege"]))
        self.assertEqual(len(r["vorschlaege"]), 3)
        s = [v["wertung"] for v in r["vorschlaege"]]
        self.assertEqual(s, sorted(s, reverse=True))
        # dieselbe Zahl wie der Schadensrechner; mit Mega-Stein greift die Mega-Form an
        z = r["team"][0]["zellen"][0]
        d = abfragen.damage_view({"spiel": "champions", "art": "einzel", "ids": [3], "details": body["details"][:1], "slot": 0, "attacke": nacht, "verteidiger": [5],
                                  "vert": "set", "flaeche": False})
        self.assertEqual((z["ich"]["min_pct"], z["ich"]["max_pct"]), (d["rows"][0]["min_pct"], d["rows"][0]["max_pct"]))
        self.assertEqual(d["rows"][0]["angriff"], minidb.FORMEN[0][8][1] + 32 + 20)
        self.assertEqual(abfragen.team_auswahl({**body, "art": "doppel"})["groesse"], 4)
        self.assertEqual(abfragen.team_auswahl({**body, "gegner": []})["vorschlaege"], [])
        self.assertEqual(abfragen.team_auswahl({**body, "spiel": "scarlet-violet"})["groesse"], 0)
        # Gegner ohne Eintrag in der Statistik: ohne Punkte, mit empfohlenen Attacken, und die Antwort sagt es
        fremd = abfragen.team_auswahl({**body, "gegner": [9]})
        self.assertTrue(fremd["gegner"][0]["angenommen"])
        self.assertTrue(fremd["team"][0]["zellen"][0]["er"])
        self.ohne_fehler()

    def test_champions_tagebuch_mit_wertung(self):
        """0.99.112: Der Server rechnet die Wertung der Teamvorschau beim Eintragen und prüft sie später an den Ergebnissen."""
        store.save_json("smogon_einzel.json", minidb.NUTZUNG)
        kampf = {"spiel": "champions", "ergebnis": "sieg", "team": [3, 5, 9, 12], "gegner": [5, 12], "kampfart": "einzel"}
        soll = abfragen.team_auswahl({"spiel": "champions", "art": "einzel", "ids": kampf["team"], "gegner": [5, 12], "eingesetzt": [9, 3, 5]})
        best = soll["vorschlaege"][0]
        self.assertEqual(abfragen.team_auswahl({"spiel": "champions", "art": "einzel", "ids": kampf["team"], "gegner": [5, 12], "eingesetzt": best["ids"]})["eigene"],
                         {"wertung": best["wertung"], "offen": best["offen"]})
        server.add_battle(dict(kampf, eingesetzt=[9, 3, 5]))
        server.add_battle(dict(kampf, eingesetzt=best["ids"][::-1], ergebnis="niederlage"))
        for ohne in ({"eingesetzt": [3, 5]}, {"eingesetzt": [3, 5, 77]}, {"eingesetzt": [3, 5, 9], "kampfart": ""}, {"eingesetzt": [3, 5, 9], "gegner": []}):
            server.add_battle(dict(kampf, **ohne))                     # nicht vollzählig, ohne Kampfart oder ohne Gegner: ohne Wertung
        log = server.battle_log("champions")
        self.assertEqual([r["vorschlag"] for r in log["rows"]], [None] * 4 + [
            {"wertung": best["wertung"], "beste": best["wertung"], "gefolgt": True},
            {"wertung": soll["eigene"]["wertung"], "beste": best["wertung"], "gefolgt": set(best["ids"]) == {3, 5, 9}}])
        self.assertEqual((log["faustregel"]["kaempfe"], log["faustregel"]["urteil"]), (2, "wenig"))
        dump = json.loads(json.dumps(server.export()))
        server.restore(dump)
        self.assertEqual([r["vorschlag"] for r in server.battle_log("champions")["rows"]], [r["vorschlag"] for r in log["rows"]])
        dump["kampftagebuch"][0]["vorschlag"]["wertung"] = "viel"      # Unsinn in der Sicherung: Eintrag bleibt, Wertung fällt weg
        del dump["kampftagebuch"][1]["vorschlag"]                      # Sicherung von vor 0.99.112
        server.restore(dump)
        self.assertEqual((server.battle_log("champions")["kaempfe"], server.battle_log("champions")["faustregel"]), (6, None))
        # andere Fassung der Regel: zählt nicht mehr mit
        server.restore(json.loads(json.dumps(dict(dump, kampftagebuch=[dict(kampf, eingesetzt=[3, 5, 9], vorschlag={"stand": 0, "wertung": 60, "beste": 70, "ids": [3, 5, 9]})]))))
        self.assertIsNone(server.battle_log("champions")["rows"][0]["vorschlag"])
        self.ohne_fehler()
        # scheitert die Rechnung, steht der Kampf trotzdem da
        with im_paket(abfragen, "team_auswahl", side_effect=ZeroDivisionError("Probe")):
            server.add_battle(dict(kampf, eingesetzt=[3, 5, 9]))
        self.assertEqual(server.battle_log("champions")["kaempfe"], 2)

    def test_champions_nach_showdown(self):
        """0.99.103: Lernlisten, erlaubte Formen, geänderte Attacken und Items von Champions aus dem Mod von Showdown."""
        z = minidb.zahlen()
        self.assertEqual((z["mod_formen"], z["mod_offen"], z["mod_items"]), ({"champions": 3}, ["flutorhisui"], 2))
        # Donnrik bleibt mit der Liste der PokéAPI; Urdrache bekommt eine; Dornwald und seine Mega-Form kommen ohne Nummer dazu
        self.assertEqual(abfragen.data().in_game[minidb.SPIEL["champions"]], {9: 1, 12: 2, 3: None, 10001: None})
        self.assertEqual({r["id"] for r in abfragen.search({"spiel": "champions"})["rows"]}, {9, 12, 3})      # Mega-Formen nur mit Filter
        lernt = lambda i: {m["name"]: m for t in ("attacken", "status") for m in abfragen.moves_of(i, {"spiel": "champions"})[t]}
        for i, ident in ((3, "dornwald"), (10001, "dornwald"), (12, "urdrache")):
            self.assertEqual(set(lernt(i)), {minidb.ATTACKE[m][2] for m in minidb.CHAMPIONS_LERNEN[ident]})
        self.assertIn("Feenglanz", lernt(9))
        d = lernt(3)
        werte = lambda n, *k: tuple(d[n][x] for x in k)
        self.assertEqual(werte("Nachtklaue", "staerke", "ap", "geaendert", "wege"), (85, 20, True, ["Training"]))
        self.assertEqual(werte("Rempler", "staerke", "ap", "geaendert"), (40, 20, False))           # 35 AP: höchstens 20, keine Marke
        self.assertEqual(werte("Giftranke", "typ", "geaendert"), (TYP["Pflanze"], True))
        self.assertEqual(werte("Schlummerpollen", "genauigkeit", "ap", "geaendert"), (None, 16, True))      # trifft immer
        self.assertEqual(werte("Kraftschub", "kurz", "geaendert"), ("Angriff +1 (selbst)", True))
        self.assertEqual(lernt(12)["Schattenhauch"]["kurz"], "Sp.-Verteidigung −1 (Gegner, 10 %)")
        merkmale = lambda spiel: {m["name"]: m["merkmale"] for m in abfragen.move_list({"spiel": spiel})["rows"]}["Drachenschwinge"]
        self.assertEqual((merkmale("champions"), merkmale("scarlet-violet")), (["contact", "slicing"], ["contact"]))
        # andere Spiele rechnen weiter mit ihren Werten, der Schadensrechner in Champions mit den neuen
        self.assertEqual({m["name"]: m["staerke"] for m in abfragen.move_list({"spiel": "scarlet-violet"})["rows"]}["Nachtklaue"], 70)
        schaden = lambda spiel: abfragen.damage_view({"spiel": spiel, "ids": [3], "slot": 0, "attacke": minidb.ATTACKE["nachtklaue"][0],
                                                      "level": 50, "verteidiger": [12], "details": [{}]})["rows"][0]["max"]
        self.assertGreater(schaden("champions"), schaden("scarlet-violet"))
        with mock.patch("app.abfragen.items.ITEMS_GENAU", 2):
            r = abfragen.item_list({"spiel": "champions"})
        self.assertEqual(({x["name"] for x in r["items"]}, r["hinweis"]), ({"Kräutersaft", "Blattamulett"}, ""))
        self.ohne_fehler()

    def test_champions_text_mit_punkten(self):
        text = "Dornwald @ Blattamulett\nLevel: 50\nTera Type: Fire\nEVs: {}\nModest Nature\nIVs: 0 Atk\n- Saugwurzel\n"
        lies = lambda evs, spiel="champions": abfragen.paste_import({"spiel": spiel, "text": text.format(evs)})
        r = lies("2 HP / 32 SpA / 32 Spe")
        d = r["details"][0]
        self.assertEqual((d["sp"], r["hinweise"]), ([2, 0, 0, 32, 0, 32], []))
        self.assertEqual([k for k in ("evs", "ivs", "tera") if k in d], [])
        self.assertIn("EVs: 2 HP / 32 SpA / 32 Spe\nModest Nature", abfragen.paste_export({"spiel": "champions", "ids": r["ids"], "details": r["details"]})["text"])
        # EVs aus einem anderen Spiel: umgerechnet und gesagt; zu viele Punkte: gesagt
        r = lies("4 HP / 252 SpA / 252 Spe")
        self.assertEqual((r["details"][0]["sp"], r["hinweise"]), ([1, 0, 0, 32, 0, 32], ["Dornwald: EVs in Punkte umgerechnet"]))
        self.assertEqual(lies("32 HP / 32 SpA / 32 Spe")["hinweise"], ["Dornwald: 96 Punkte, erlaubt sind 66"])
        # andere Spiele wie bisher; der Export mischt EVs und Punkte nicht
        d = lies("4 HP / 252 SpA / 252 Spe", "scarlet-violet")["details"][0]
        self.assertEqual((d["evs"], d["ivs"][1], "sp" in d, "tera" in d), ([4, 0, 0, 252, 0, 252], 0, False, True))
        beide = {"ids": [3], "details": [dict(d, sp=[0, 0, 0, 7, 0, 0])]}
        self.assertIn("EVs: 7 SpA\n", abfragen.paste_export({**beide, "spiel": "champions"})["text"])
        self.assertNotIn("Tera", abfragen.paste_export({**beide, "spiel": "champions"})["text"])
        self.assertIn("EVs: 4 HP / 252 SpA / 252 Spe\n", abfragen.paste_export({**beide, "spiel": "scarlet-violet"})["text"])
        # gespeichert bleibt, was gültig ist
        sicher = lambda sp: server._details([{"sp": sp, "sp_ziel": [32] * 6}], [3])[0]
        self.assertEqual((sicher([0, 32, 0, 0, 2, 32])["sp"], sicher([0] * 6)["sp_ziel"]), ([0, 32, 0, 0, 2, 32], [32] * 6))
        self.assertNotIn("sp", sicher([0, 33, 0, 0, 0, 0]))
        self.ohne_fehler()

    def test_import_und_export(self):
        r = abfragen.paste_import({"text": "Dornwald @ Blattamulett\nAbility: Blattwerk\nModest Nature\n- Saugwurzel\n\n"
                                           "Lohrax\n- Erdstoß\n\nFlutor-Hisui\n- Flutwelle\n\nGibtsnicht\n"})
        self.assertEqual(r["ids"], [3, 5, 10002])
        self.assertEqual(r["hinweise"], ["„Gibtsnicht“ nicht gefunden"])
        self.assertEqual(r["details"][0]["attacken"], [minidb.ATTACKE["saugwurzel"][0]])
        self.assertEqual(r["details"][0]["item"], minidb.ITEM["blattamulett"][0])
        text = abfragen.paste_export({"ids": r["ids"], "details": r["details"]})["text"]
        self.assertIn("Dornwald @ Blattamulett\nAbility: Blattwerk\nModest Nature\n- Saugwurzel", text)
        self.assertIn("- Erdstoss", text)                   # englischer Name der Attacke
        self.assertIn("Flutor-Hisui", text)
        self.ohne_fehler()

    def test_was_fehlt(self):
        server.set_mark("gefangen", {"spiel": "emerald", "id": 1, "an": True})
        d = abfragen.missing({"spiel": "emerald"})
        arten = len(erwartete_liste("emerald"))
        self.assertEqual((d["arten"], d["gefangen"], len(d["fehlt"])), (arten, 1, arten - 1))
        by = {x["name"]: x for x in d["fehlt"]}
        self.assertNotIn("Keimling", by)
        self.assertEqual((by["Rankel"]["weg"], by["Rankel"]["wege"][0]["hast_name"]), ("jetzt", "Keimling"))
        self.assertEqual(by["Dornwald"]["weg"], "jetzt")                    # die Vorstufe der Vorstufe zählt
        self.assertEqual(by["Tropfi"]["weg"], "wild")
        self.assertIn("Kieselbucht", by["Tropfi"]["wege"][0]["text"])
        self.assertIn("zucht", [w["art"] for w in by["Funkel"]["wege"]])    # Baby: Ei von Zappel
        self.assertEqual((len(by["Rankel"]["werte"]), by["Rankel"]["summe"]), (6, sum(by["Rankel"]["werte"])))
        # Editionen: Glutli gibt es wild nur in Y
        x = {m["name"]: m for m in abfragen.missing({"spiel": "x-y", "edition": "X"})["fehlt"]}
        self.assertIn("edition", [w["art"] for w in x["Glutli"]["wege"]])
        self.assertEqual(x["Keimling"]["weg"], "wild")
        la = abfragen.missing({"spiel": "legends-arceus"})
        self.assertNotIn("zucht", {w["art"] for m in la["fehlt"] for w in m["wege"]})       # keine Zucht in Legenden: Arceus
        self.assertIsNone(abfragen.missing({"spiel": "gibt-es-nicht"}))
        self.ohne_fehler()

    def test_typtabelle_und_pruefliste(self):
        rb, xy = abfragen.type_chart({"spiel": "red-blue"}), abfragen.type_chart({"spiel": "x-y"})
        self.assertEqual((rb["gen"], len(rb["typen"]), len(xy["typen"])), (1, 15, 18))
        self.assertNotIn("Fee", [t["name"] for t in rb["typen"]])
        self.assertEqual(xy["tabelle"][str(TYP["Fee"])][str(TYP["Drache"])], 2.0)
        self.assertEqual(xy["tabelle"][str(TYP["Geist"])][str(TYP["Normal"])], 0.0)
        p = abfragen.pruefung()
        self.assertEqual([(x["name"], x["feld"], x["pokeapi"], x["showdown"], x["entscheidung"]) for x in p],
                         [("Geröllwurf", "Stärke", "75", "80", ""), ("Steinchen", "Initiative", "30", "35", "")])
        m = server.meta()
        self.assertEqual((m["has_data"], m["formen"], m["attacken"], m["max_gen"]), (True, len(minidb.ARTEN) + 2, len(minidb.ATTACKEN), 9))
        spiele = {s["kennung"]: s for s in m["spiele"]}
        self.assertEqual(spiele["x-y"]["pokemon"], len(erwartete_liste("x-y")))
        self.assertEqual(spiele["pokopia"]["pokemon"], len(minidb.POKOPIA["haupt"]))
        self.ohne_fehler()

    def test_keine_abfrage_weicht_still_aus(self):
        """Jede Abfrage für jedes Spiel und jedes Pokémon, auch für Spiele ohne Daten: nichts wirft, und das Fehlerregister
        bleibt leer. Die Abfragen fangen Ausnahmen und melden sie (seit 0.58.1); hier darf keine Meldung entstehen."""
        ids = [a[0] for a in minidb.ARTEN] + [f[0] for f in minidb.FORMEN]
        n = 0
        for spiel in SPIELE + OHNE_DATEN + EIGENE + ("", "gibt-es-nicht"):
            q = {"spiel": spiel}
            for fn in (abfragen.search, abfragen.move_list, abfragen.item_list, abfragen.type_chart, abfragen.missing, abfragen.areas,
                       abfragen.raid_list, abfragen.trainer_list, abfragen.request_list):
                fn(dict(q))
                n += 1
            for fn in (abfragen.shiny_locks, abfragen.alpha_possible, abfragen.smogon_view):
                fn(spiel)
                n += 1
            for pid in ids:
                abfragen.detail(pid, dict(q))
                abfragen.moves_of(pid, dict(q))
                n += 2
            abfragen.team_view({**q, "ids": ids[:6]})
            abfragen.team_suggest({**q, "ids": ids[:2]})
            abfragen.team_matchup({**q, "ids": ids[:3], "gegner": ids[3:6]})
            abfragen.team_doubles({**q, "ids": ids[:4]})
            abfragen.team_singles({**q, "ids": ids[:4]})
            abfragen.damage_matrix({**q, "ids": ids[:3], "details": [{"attacken": [1, 13]}] * 3, "verteidiger": ids[3:6]})
            abfragen.effort_view({**q, "id": 14})
            abfragen.stats_view({**q, "id": 3})
            n += 8
        self.assertGreater(n, 600)
        self.ohne_fehler()


class ServerMitDaten(HttpMitDaten):
    """Der Server über HTTP mit der Mini-Datenbank: derselbe Weg wie die Oberfläche."""

    def test_alle_wege_mit_daten(self):
        """Jeder lesende Weg für jedes Spiel: 200 oder ein begründetes 404, immer JSON, nie 500, kein Hinweis auf fehlende Teile."""
        wege = ["/api/meta", "/api/stand", "/api/status", "/api/neuigkeiten", "/api/teams", "/api/pruefung", "/api/aufgabe",
                "/api/export", "/api/fehler", "/api/typen", "/api/diag", "/api/speicher", "/healthz"]
        je_spiel = ("pokemon", "attacken", "items", "typen", "fehlt", "gebiete", "favoriten", "gefangen", "schillernd", "alpha",
                    "gefunden", "shinysperre", "raids", "trainer", "auftraege", "kampftagebuch", "smogon", "mapgenie", "sammeln",
                    "tmorte", "pokopia/ditto", "pokopia/habitate", "pokopia/bewohner", "pokopia/challenges", "pokopia/wuensche")
        ids = [a[0] for a in minidb.ARTEN] + [f[0] for f in minidb.FORMEN]
        for spiel in SPIELE + OHNE_DATEN + EIGENE:
            wege += [f"/api/{w}?spiel={spiel}" for w in je_spiel]
            wege += [f"/api/pokemon/{i}{x}?spiel={spiel}" for i in ids for x in ("", "/attacken")]
        codes = {}
        for weg in wege:
            code, kopf, rumpf = self.get(weg)
            self.assertIn(code, (200, 404), weg)
            self.assertNotIn(server.FEHLER_KOPF, kopf, weg)
            self.assertEqual(kopf["Content-Type"], "application/json; charset=utf-8", weg)
            self.assertEqual(kopf["X-Content-Type-Options"], "nosniff", weg)
            json.loads(rumpf)
            codes.setdefault(code, []).append(weg)
        self.assertGreater(len(codes[200]), 600)
        # 404 nur dort, wo es für das Spiel nichts gibt (kein Dex, keine Gebiete), nie für ein Pokémon der Welt
        self.assertFalse([w for w in codes.get(404, []) if not re.match(r"/api/(fehlt|gebiete)\?", w)], codes.get(404))
        self.ohne_fehler()

    def test_unbekanntes(self):
        self.assertEqual(self.json("/api/pokemon/999?spiel=x-y", status=404), {"error": "Pokémon nicht gefunden"})
        self.assertEqual(self.json("/api/pokemon/999/attacken", status=404), {"error": "Pokémon nicht gefunden"})
        self.assertEqual(self.json("/api/gibt-es-nicht", status=404), {"error": "nicht gefunden"})
        self.assertEqual(self.json("/api/gibt-es-nicht", {}, status=404), {"error": "nicht gefunden"})
        # 0.64.0 entfernt (ohne Aufrufer; die eigenen Punkte stehen in der zusammengeführten Karte von /api/mapgenie)
        self.assertEqual(self.json("/api/mapgenie/eigene?spiel=legends-arceus&karte=x", status=404), {"error": "nicht gefunden"})
        self.assertEqual(self.json("/api/fehlt?spiel=gibt-es-nicht", status=404), {"error": "kein Spiel"})
        # falsche Eingaben: 400 mit Grund, kein 500
        self.assertEqual(self.json("/api/werte", {"spiel": "scarlet-violet", "id": 999}, status=400)["error"], "Pokémon nicht gefunden")
        self.assertIn("Namen", self.json("/api/teams", {"mitglieder": [3]}, status=400)["error"])
        code, _, rumpf = self._request("POST", "/api/gefangen", b"spiel=x", {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual((code, json.loads(rumpf)), (400, {"error": "nur application/json"}))
        code, _, rumpf = self._request("POST", "/api/gefangen", b"[1]", {"Content-Type": "application/json"})
        self.assertEqual((code, json.loads(rumpf)), (400, {"error": "JSON-Objekt erwartet"}))
        # fremder Hostname (DNS-Rebinding): abgelehnt, bevor irgendetwas gelesen wird
        code, _, rumpf = self.get("/api/pokemon?spiel=x-y", Host="boese.example.org")
        self.assertEqual(code, 421)
        self.ohne_fehler()

    def test_grosse_listen_mit_etag(self):
        """0.99.95: Listen ein zweites Mal ohne Inhalt (304), je Spiel eine andere Kennung; ab 0.99.96 alle größeren."""
        for weg in ("items", "attacken", "pokemon", "typen"):
            code, kopf, rumpf = self.get(f"/api/{weg}?spiel=scarlet-violet")
            self.assertEqual((code, kopf["Cache-Control"]), (200, "no-cache"))
            self.assertTrue(json.loads(rumpf))
            code, k2, leer = self.get(f"/api/{weg}?spiel=scarlet-violet", **{"If-None-Match": kopf["ETag"]})
            self.assertEqual((code, leer, k2["ETag"]), (304, b"", kopf["ETag"]))
            self.assertEqual(self.get(f"/api/{weg}?spiel=emerald", **{"If-None-Match": kopf["ETag"]})[0], 200)
        # Eigenes ändert die Kennung sofort: gefangen gemeldet, die Liste kommt ganz
        weg = "/api/home"
        alt = self.get(weg)[1]
        self.json("/api/gefangen", {"spiel": "emerald", "id": [1]})
        code, kopf, rumpf = self.get(weg, **{"If-None-Match": alt.get("ETag", "-")})
        self.assertEqual((code, kopf.get("ETag") == alt.get("ETag")), (200, False))
        # Zugang, Stände und was nur der Admin liest, hebt der Browser nicht auf
        for weg in ("zugang", "bereich", "stand", "status", "statuskarte"):
            self.assertEqual(self.get(f"/api/{weg}")[1]["Cache-Control"], "no-store", weg)

    def test_eigene_daten_ueber_http(self):
        """Merken, Team speichern, Sicherung und Wiederherstellen über die Schnittstelle: Eigenes bleibt, was der User setzt."""
        self.assertEqual(self.json("/api/gefangen?spiel=emerald"), [])
        self.json("/api/gefangen", {"spiel": "emerald", "id": [1, 6]})
        self.json("/api/schillernd", {"spiel": "emerald", "id": 8})                # schillernd heißt auch gefangen
        self.assertEqual(sorted(self.json("/api/gefangen?spiel=emerald")), [1, 6, 8])
        self.assertEqual(self.json("/api/gefangen?spiel=platinum"), [])            # je Spiel getrennt
        fehlt = self.json("/api/fehlt?spiel=emerald")
        self.assertEqual((fehlt["gefangen"], len(fehlt["fehlt"])), (3, fehlt["arten"] - 3))
        self.json("/api/gefangen", {"spiel": "emerald", "id": 8, "an": False})    # nicht mehr gefangen nimmt schillernd mit
        self.assertEqual(self.json("/api/schillernd?spiel=emerald"), [])
        self.json("/api/favoriten", {"spiel": "x-y", "id": 11})
        self.assertEqual([f["name"] for f in self.json("/api/favoriten?spiel=x-y")], ["Nebula"])
        tid = self.json("/api/teams", {"name": "  Probe   Team ", "spiel": "scarlet-violet", "mitglieder": [3, 5, 7], "fest": [3, 99],
                                       "details": {"3": {"level": 50, "attacken": [23, 13]}}})["id"]
        team = self.json("/api/teams")[0]
        self.assertEqual((team["id"], team["name"], team["mitglieder"], team["fest"]), (tid, "Probe Team", [3, 5, 7], [3]))
        # Sicherung, alles löschen, wiederherstellen: derselbe Stand
        code, kopf, rumpf = self.get("/api/export")
        self.assertIn("attachment", kopf["Content-Disposition"])
        sicherung = json.loads(rumpf)
        self.json("/api/teams/loeschen", {"id": tid})
        self.json("/api/gefangen", {"spiel": "emerald", "id": [1, 6], "an": False})
        self.assertEqual((self.json("/api/teams"), self.json("/api/gefangen?spiel=emerald")), ([], []))
        self.json("/api/restore", sicherung)
        self.assertEqual(sorted(self.json("/api/gefangen?spiel=emerald")), [1, 6])
        self.assertEqual([t["name"] for t in self.json("/api/teams")], ["Probe Team"])
        self.assertEqual(json.loads(self.get("/api/export")[2])["teams"][0]["mitglieder"], sicherung["teams"][0]["mitglieder"])
        # die Mini-Datenbank selbst bleibt unberührt (pokeapi.db ist nur lesend)
        self.assertTrue(os.path.islink(db.pokeapi_path()))
        self.ohne_fehler()

    def test_antworten_cache(self):
        """Antworten mit Daten fragt der Browser jedes Mal nach (ab 0.99.96 mit ETag); große Antworten kommen gepackt, wenn der Browser es annimmt."""
        code, kopf, rumpf = self.get("/api/pokemon/3?spiel=x-y", **{"Accept-Encoding": "gzip"})
        self.assertEqual((code, kopf["Cache-Control"]), (200, "no-cache"))
        code, kopf, gepackt = self.get("/api/pokemon/3/attacken?spiel=scarlet-violet", **{"Accept-Encoding": "gzip"})
        if kopf.get("Content-Encoding") == "gzip":
            import gzip
            self.assertEqual(json.loads(gzip.decompress(gepackt)), self.json("/api/pokemon/3/attacken?spiel=scarlet-violet"))
        with im_paket(abfragen, "detail", side_effect=RuntimeError("Probe")):
            code, kopf, rumpf = self.get("/api/pokemon/3?spiel=x-y")
        self.assertEqual(code, 500)
        self.assertIn("RuntimeError", json.loads(rumpf)["error"])
        self.assertEqual([(e["quelle"], e["wo"]) for e in fehler.liste()], [("server", "/api/pokemon/N")])


class Vertrag(HttpMitDaten):
    """Vertrag zwischen Server und Oberfläche (0.59.0, nach dem Muster der Geschwister): Die Antworten haben die Form aus
    tests/vertrag.json, die Oberfläche kennt jedes Feld, und beide Seiten kennen dieselben Wege. Mit Absicht geändert:
    `python3 -m tests.vertrag` schreibt die Datei neu, die Änderung steht dann im Diff."""
    # Felder, die der Server liefert und die Oberfläche (noch) nicht liest. Kein Fehler, aber sichtbar: Kandidaten für das
    # Aufräumen der Abfragen. Ein Eintrag, der nicht mehr stimmt, lässt den Test scheitern.
    UNGELESEN = {"max_gen", "kampfform", "formname", "abgedeckt", "ev_summe"}
    # Wege des Servers ohne Aufruf in der Oberfläche, mit Grund
    OHNE_AUFRUFER = {"/healthz": "Lebenszeichen für Docker (HEALTHCHECK) und den Menschen",
                     "/anmelden": "Seite für die gemeinsame Geräteliste (app/anmelden.html), ein Link in zugang.js"}

    def js(self):
        return oberflaeche_js()

    def test_livingdex_lokaler_export_und_dlc(self):
        from app import livingformdex, store
        store.save_json(livingformdex.DATEI, {"stand": "2026-12-03T12:00:00+00:00", "hash": "abc", "wege": [
            {"edition": "scarlet", "dlc": "", "weg": "Wildfang", "arten": [1, 99999]},
            {"edition": "violet", "dlc": "Die Türkisgrüne Maske", "weg": "Regulärer Tera-Raid", "arten": [4]},
            {"edition": "scarlet", "dlc": "", "weg": "Zucht", "arten": [1]}]})
        d = self.json("/api/livingdex")
        self.assertEqual(d["exporthash"], "abc")
        e = {r["id"]: r for r in d["editionen"]}
        def belegt(teil):
            return [b["arten"] for b in teil["belege"] if b["titel"] == "Living Form Dex"]
        self.assertEqual(belegt(e["scarlet"]), [[1]])
        self.assertEqual(belegt(e["violet"]), [])
        self.assertEqual(belegt(e["violet"]["dlc"]), [[4]])
        self.assertEqual(belegt(e["scarlet"]["dlc"]), [])
        self.assertIn({"von": 3, "art": 1}, e["scarlet"]["zuchtwege"])
        self.assertEqual(e["violet"]["zuchtwege"], [])

    def test_livingdex_wahlen(self):
        """0.99.0: Entweder-oder-Wahlen je Edition: Starter je Region (PokéAPI) und die gepflegte, belegte Liste."""
        import json
        from app.abfragen import livingdex as ld
        orte = {"hoenn-route-101": {252, 255, 258, 152, 155}, "pallet-town": {1, 25}, "outskirt-stand": {196, 197}}
        wahlen = ld._livingdex_wahlen(orte, [], "omega-ruby", set(range(1, 1100)))
        self.assertEqual([(w["name"], w["arten"]) for w in wahlen],
                         [("Starterwahl (Johto)", [152, 155]), ("Starterwahl (Hoenn)", [252, 255, 258])])
        self.assertEqual(ld._livingdex_wahlen(orte, [], "x", {152}), [])       # nur eine Art im Ziel: keine Wahl
        gepflegt = json.loads(ld.LIVINGDEX_BELEGE.with_name("livingdex_wahlen.json").read_text(encoding="utf-8"))["wahlen"]
        sword = ld._livingdex_wahlen({}, gepflegt, "sword", set(range(1, 1100)))
        self.assertEqual([(w["arten"], w["dlc"]) for w in sword], [([894, 895], True), ([896, 897], True), ([1, 7], True),
                                                                   ([722, 725, 728, 810, 813, 816], True), ([], True)])
        # 0.99.2: Digda-Suche ersetzt die Starterwahl nur mit DLC, Wulaosu ist eine Formwahl ohne eigene Art
        self.assertEqual(sword[3]["ersetzt"], "Starterwahl (Galar)")
        self.assertEqual(sword[4]["form"], ["Fokussierter Stil", "Fließender Stil"])
        rot = ld._livingdex_wahlen({"pallet-town": {1, 4, 7}}, gepflegt, "red", set(range(1, 1100)))
        self.assertNotIn("Starterwahl (Kanto)", [w["name"] for w in rot])   # Wahl mit Entwicklungsstufen ersetzt sie
        self.assertIn([[a] for a in range(1, 10)], [w["optionen"] for w in rot])   # Gen I ohne Zucht: eine von neun
        # 0.99.3: für den Pokédex zählt die ganze Linie (registrieren statt besitzen)
        self.assertIn([[1, 2, 3], [4, 5, 6], [7, 8, 9]], [w["linien"] for w in rot])
        self.assertEqual([w["linien"] for w in sword], [[], [], [], [], []])
        # 0.99.1: Bündel ersetzen die Starterwahl (Schwarz: Starter mit Affe), gepflegte Wahlen die gleiche der PokéAPI
        schwarz = ld._livingdex_wahlen({"nuvema-town": {495, 498, 501}}, gepflegt, "black", set(range(1, 1100)))
        self.assertEqual([w["optionen"] for w in schwarz], [[[564], [566]], [[495, 515], [498, 511], [501, 513]]])
        hg = ld._livingdex_wahlen({"pallet-town": {1, 4, 7}}, gepflegt, "heartgold", set(range(1, 1100)))
        self.assertEqual([(w["arten"], w["zeit"]) for w in hg if 1 in w["arten"]], [([1, 4, 7], "liga")])
        for w in gepflegt:   # jede Wahl mit Beleg, Zeitpunkt, Namen je Option und bekannten Editionen
            self.assertTrue(w["quelle"].startswith(("https://bulbapedia.bulbagarden.net/wiki/",
                                                    "https://m.bulbapedia.bulbagarden.net/wiki/", "https://serebii.net/",
                                                    "https://www.serebii.net/")) and w["beleg"], w["name"])
            optionen = w["optionen"] if w.get("form") else (w.get("buendel") or w["arten"])
            self.assertLessEqual({a for linie in w.get("linien", ()) for a in linie}, set(w.get("arten", ())), w["name"])
            self.assertEqual(len(w["optionen"]), len(optionen), w["name"])
            self.assertGreater(len(optionen), 1, w["name"])
            self.assertIn(w["zeit"], ("start", "story", "liga"), w["name"])
            self.assertTrue(w["wann"], w["name"])
            self.assertLessEqual(set(w["editionen"]), {
                "red-japan", "green-japan", "blue-japan", "red", "blue", "yellow", "firered", "leafgreen", "ruby", "sapphire",
                "emerald", "omega-ruby", "alpha-sapphire", "black", "white", "black-2", "white-2", "x", "y", "heartgold",
                "soulsilver", "brilliant-diamond", "shining-pearl", "sword", "shield", "scarlet", "violet", "gold", "silver",
                "platinum", "xd", "legends-za"}, w["name"])
        abgabe = json.loads(ld.LIVINGDEX_BELEGE.with_name("livingdex_wahlen.json").read_text(encoding="utf-8"))["abgabe"]
        for edition, a in abgabe.items():   # ab wann sich Pokémon weitergeben lassen: mit Beleg
            self.assertTrue(a is None or (a["wann"] and a["beleg"]), edition)

    def test_livingdex_katalog_bleibt_lesend(self):
        self.json("/api/schillernd", {"spiel": "pokemon-home", "id": 8})
        vorher = self.json("/api/export")
        vorher.pop("exportiert")
        d = self.json("/api/livingdex")
        e = {x["id"]: x for x in d["editionen"]}
        self.assertEqual(e["scarlet"]["spiel"], "scarlet-violet")
        self.assertEqual(e["scarlet"]["dex"], sorted(minidb.DEXE["paldea"]))
        self.assertEqual(e["scarlet"]["dex"], e["violet"]["dex"])
        art_von = {f[0]: f[2] for f in minidb.FORMEN}

        def fang(edition):
            return sorted({art_von.get(pid, pid) for ed, _, _, _, pid, _, _, bed in minidb.BEGEGNUNGEN if ed == edition and not bed})

        self.assertEqual(e["x"]["fang"], fang("x"))
        self.assertEqual(e["y"]["fang"], fang("y"))
        self.assertNotEqual(e["x"]["fang"], e["y"]["fang"])
        einfache = [{"art": art, "von": minidb.ART[art][9], "level": level}
                    for art, ausloeser, level, item, freund in minidb.ENTWICKLUNG
                    if ausloeser == 1 and level and not item and not freund
                    and art in set(minidb.DEXE["kalos-central"]) | set(minidb.DEXE["kalos-coastal"])]
        self.assertEqual(e["x"]["levelwege"], einfache)
        self.assertEqual(e["y"]["levelwege"], einfache)
        self.assertEqual(e["platinum"]["fang"], fang("platinum"))  # Bedingung ohne auflösbaren Schlüssel bleibt offen
        self.assertEqual(e["sword"]["fang"], [])
        self.assertEqual(e["brilliant-diamond"]["fang_pkhex"], [])
        self.assertEqual(e["sword"]["dlc"]["fang"], fang("the-isle-of-armor-sword"))
        self.assertEqual(e["shield"]["dlc"]["fang"], fang("the-isle-of-armor-shield"))
        self.assertEqual(e["violet"]["dlc"]["dex"], sorted(minidb.DEXE["kitakami"]))
        self.assertTrue(e["violet"]["dlc"]["luecke"])  # Blaubeer-Dex fehlt in der Mini-Datenbank
        self.assertIsNone(e["colosseum"]["dex"])       # keine Hochrechnung aus Lernlisten
        self.assertNotIn("the-teal-mask-scarlet", e)
        self.assertNotIn("champions", e)
        self.assertNotEqual(e["red"]["name"], e["red-japan"]["name"])
        self.assertEqual([x["art"] for x in d["arten"]], sorted(minidb.ART))
        self.assertIn("Lagerbarkeit aller Formen je Spiel", d["unbekannt"])
        self.assertIn({"form": 8, "shiny": True, "spiel": "pokemon-home"}, self.json("/api/livingdex/sammlung"))
        self.assertEqual(e["scarlet"]["cover"], "")
        # 0.99.19: Der Katalog kommt einmal je Stand gepackt mit ETag; unverändert antwortet der Server mit 304
        status, kopf, _ = self.get("/api/livingdex")
        self.assertEqual((status, kopf["Cache-Control"]), (200, "no-cache"))
        katalog_tag = kopf["ETag"]
        self.assertEqual(self.get("/api/livingdex", **{"If-None-Match": katalog_tag})[:1], (304,))
        from app import png
        cover = png.encode(1, 1, bytes((50, 80, 110, 255)))
        os.mkdir(os.path.join(self.dir, "cover"))
        with open(os.path.join(self.dir, "cover", "scarlet.png"), "wb") as f:
            f.write(cover)
        url = next(x["cover"] for x in self.json("/api/livingdex")["editionen"] if x["id"] == "scarlet")
        # ein neues Cover ist ein neuer Stand: neue Kennung, volle Antwort
        status, kopf, _ = self.get("/api/livingdex", **{"If-None-Match": katalog_tag})
        self.assertEqual(status, 200)
        self.assertNotEqual(kopf["ETag"], katalog_tag)
        status, kopf, rumpf = self.get(url)
        self.assertEqual((status, kopf["Content-Type"], rumpf), (200, "image/png", cover))
        self.assertEqual(self.get(url, **{"If-None-Match": kopf["ETag"]})[0], 304)
        self.json("/api/livingdex", {"editionen": ["unbekannt"]}, status=404)
        self.json("/api/livingdex?edition=unbekannt", status=400)
        nachher = self.json("/api/export")
        nachher.pop("exportiert")
        self.assertEqual(nachher, vorher)
        self.ohne_fehler()

    def test_form_der_antworten(self):
        soll, ist = vertrag.lesen(), vertrag.messen(self)
        self.assertEqual(list(soll), list(ist), "Aufrufe in tests/vertrag.py und tests/vertrag.json gehen auseinander")
        anders = [f"{name} ({ist[name]['aufruf']}){z}" for name in soll for z in vertrag.unterschiede(soll[name]["form"], ist[name]["form"])]
        self.assertEqual(anders, [], "Antworten haben eine andere Form als vereinbart. Mit Absicht? Dann: python3 -m tests.vertrag")
        self.assertEqual({n: v["aufruf"] for n, v in soll.items()}, {n: v["aufruf"] for n, v in ist.items()})
        self.ohne_fehler()

    def test_oberflaeche_kennt_die_felder(self):
        js = self.js()
        kennt = lambda feld: re.search(r"(?<![A-Za-z0-9_])" + re.escape(feld) + r"(?![A-Za-z0-9_])", js) is not None
        alle = {f for v in vertrag.lesen().values() for f in vertrag.felder(v["form"])}
        self.assertGreater(len(alle), 250)
        self.assertEqual({f for f in alle if not kennt(f)}, self.UNGELESEN)

    def test_wege(self):
        """Jeder Weg, den die Oberfläche ruft, wird vom Server beantwortet, und jeder Weg des Servers hat einen Aufrufer."""
        with open(os.path.join(minidb.HIER, "..", "app", "server.py"), encoding="utf-8") as f:
            src = f.read()
        get = set(re.findall(r'path == "(/[^"]+)"', src))
        muster = [m for m in re.findall(r're\.fullmatch\(r"(/api/[^"]+)", path\)', src)]
        post = set(server.Handler.POST)
        ruft = set(re.findall(r'["`](/api/[A-Za-z/]+)', self.js()))
        self.assertGreater(len(ruft), 50)
        offen = []
        for weg in sorted(ruft):
            if weg in get or weg in post:
                continue
            if weg.endswith("/") and any(m.startswith(weg) for m in muster):       # zusammengesetzt: `/api/pokemon/${id}`
                continue
            offen.append(weg)
        self.assertEqual(offen, [], "Die Oberfläche ruft Wege, die der Server nicht kennt")
        ohne = {w for w in get | post if w not in ruft}
        ohne |= {m for m in muster if not any(m.startswith(w) for w in ruft if w.endswith("/"))}
        self.assertEqual(ohne, set(self.OHNE_AUFRUFER))
        # jeder Aufruf des Vertrags ist ein Weg, den die Oberfläche wirklich ruft
        for name, (weg, rumpf) in vertrag.AUFRUFE.items():
            pfad = weg.split("?")[0]
            self.assertTrue(pfad in ruft or any(pfad.startswith(w) for w in ruft if w.endswith("/")), name)
            self.assertTrue(pfad in post if rumpf is not None else pfad in get or any(re.fullmatch(m, pfad) for m in muster), name)


def browser():
    """Pfad eines Chromium oder Chrome für den Selbsttest: POKEDEX_BROWSER, sonst was im Pfad liegt; sonst None."""
    env = os.environ.get("POKEDEX_BROWSER")
    if env:
        return env if os.path.isfile(env) else shutil.which(env)
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    return None


class _SelbsttestHandler(server.Handler):
    """Der Server des Tests liefert zusätzlich die Seite des Selbsttests und seinen Plan aus und nimmt das Ergebnis an."""
    plan, ergebnis, fertig = {}, {}, threading.Event()

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/selbsttest":
            with open(os.path.join(minidb.HIER, "ui_selbsttest.html"), "rb") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
        elif path == "/selbsttest/plan":
            self._send(200, type(self).plan)
        else:
            super().do_GET()

    def do_POST(self):
        if urllib.parse.urlsplit(self.path).path == "/selbsttest/ergebnis":
            type(self).ergebnis.update(self._body(2_000_000))
            self._send(200, {"ok": True})
            type(self).fertig.set()
        else:
            super().do_POST()

    def log_message(self, *a):
        pass


class Selbsttest(HttpMitDaten):
    """0.59.0: Selbsttest der Oberfläche im Browser (tests/ui_selbsttest.html), nach dem Muster der Geschwister. Chromium
    ohne Fenster lädt die echte Oberfläche gegen den Server mit der Mini-Datenbank, bei 1366 × 768 Bildpunkten, und geht alle
    Reiter für mehrere Spiele durch. Ohne Browser wird der Test übersprungen; mit POKEDEX_SELBSTTEST=muss (so in der CI)
    scheitert er dann, damit er nicht still ausfällt."""
    HANDLER = _SelbsttestHandler
    BREITE, HOEHE = 1366, 768
    GRENZE = 15000              # so viele Millisekunden darf eine Ansicht höchstens laden
    SPIELE = ("red-blue", "emerald", "x-y", "legends-arceus", "scarlet-violet")

    def setUp(self):
        # 0.99.1: Die gepflegten Wahlen der echten Spiele (etwa die Kanto-Starter in X) gehören nicht in die erfundene Welt:
        # dort hätten Bisasam und Co. andere Nummern. Der Selbsttest rechnet die Durchgänge mit eigenen Editionen nach.
        super().setUp()
        from app.abfragen import livingdex as ld
        leer = Path(self.dir) / "wahlen.json"
        leer.write_text('{"wahlen": []}', encoding="utf-8")
        stopp = mock.patch.object(ld, "LIVINGDEX_WAHLEN", leer)
        stopp.start()
        self.addCleanup(stopp.stop)
        store.save_json("smogon_einzel.json", minidb.NUTZUNG)

    def plan(self):
        schritte = []
        for spiel in self.SPIELE:
            liste = erwartete_liste(spiel)
            name = lambda pid: next(f[5] for f in minidb.FORMEN if f[0] == pid) if pid not in minidb.ART else minidb.ART[pid][2]
            lernspiel = lernspiel_von(spiel)
            add = lambda ansicht, sieht=(), **k: schritte.append({"spiel": spiel, "ansicht": ansicht, "sieht": list(sieht), **k})
            add("#pokemon", [name(pid) for pid, _, _ in liste], sieht_nicht=["Noch keine Spieldaten"])
            for pid in (liste[0][0], liste[-1][0]):
                attacken = [minidb.ATTACKE[m][2] for m, _, _ in minidb.lernt(pid, lernspiel) if minidb.ATTACKE[m][5] != minidb.STATUS]
                add(f"#pokemon/{pid}", [name(pid)] + attacken[:3])
            add("#team", ["Team"])
            add("#attacken", ["Rempler"], sieht_nicht=["Feenglanz"] if minidb.SPIEL_GEN[minidb.SPIEL[spiel]] < 6 else [])
            add("#typen", ["Pflanze", "Wasser"], sieht_nicht=["Fee"] if minidb.SPIEL_GEN[minidb.SPIEL[spiel]] < 6 else [])
            add("#items", ["Pokéball"])
            add("#vergleich", [])
            add("#initiative", [])
            add("#fehlt", [name(liste[0][0])])
            add("#karte/gebiete", [g[3] for g in minidb.ORTE if spiel == "emerald" and g[1] == 3])
            # die Mini-Datenbank hat keine Spawnpunkte für Legenden: Arceus: die Ansicht sagt es, statt einen Fehler zu zeigen
            add("#karte", ["noch keine Kartendaten"] if spiel == "legends-arceus" else [])
            add("#sammeln", [])
            if spiel == "emerald":
                add("#home", ["HOME-Boxen", "Box 1", "Plätzen belegt"])
                add("#home/planer", ["Erhältlich", "Wähle mindestens eine Edition"], livingdex={
                    "basis": len(set(minidb.DEXE["paldea"])),
                    "dlc": len(set(minidb.DEXE["paldea"]) | set(minidb.DEXE["kitakami"])),
                    "kombiniert": len(set(minidb.DEXE["paldea"]) | set(minidb.DEXE["hoenn"])),
                    "arten": len(minidb.ART),
                    "erhalt_x": len({p for e, _, _, _, p, _, _, _ in minidb.BEGEGNUNGEN if e == "x"} | {2, 3}),
                    "erhalt_xy": len({p for e, _, _, _, p, _, _, _ in minidb.BEGEGNUNGEN if e in ("x", "y")} | {2, 3, 5}),
                    "erhalt_dlc": len({p for e, _, _, _, p, _, _, _ in minidb.BEGEGNUNGEN if e == "the-isle-of-armor-sword"}),
                })
                add("#home", ["HOME-Boxen", "Box 1", "Plätzen belegt"])
                add("#home/planer", ["Pokédex-Abdeckung"], livingdex_gespeichert=True)
            if spiel == "legends-arceus":
                add("#auftraege", [])
            if spiel == "scarlet-violet":
                add("#raids", [])
            add("#einstellungen", ["Abgleich", sources.VERSION])
        # 0.60.0: Reiter nach dem Spielprofil: Kampf statt Karte im Kampfspiel, Aufträge und Raids in der Erweiterung über das
        # Hauptspiel, Aufträge in Mega-Dimension unter Legenden: Z-A; wo das Profil sie nicht nennt, führt der Reiter zur Karte
        for spiel, ansicht, sieht, wechselt in (("the-teal-mask", "#auftraege", ["Blaubeer"], False),
                                                ("the-teal-mask", "#raids", [], False),
                                                ("mega-dimension", "#auftraege", [], False),
                                                ("champions", "#kampf", ["Schadensrechner"], False),
                                                ("champions", "#karte", ["Schadensrechner"], True),
                                                ("emerald", "#auftraege", [], True),
                                                ("emerald", "#raids", [], True)):
            schritte.append({"spiel": spiel, "ansicht": ansicht, "sieht": sieht, "wechselt": wechselt})
        # 0.99.100: Champions: Punkte statt EVs, immer Level 50
        schritte.append({"spiel": "champions", "ansicht": "#initiative", "sieht": ["Alle auf Level 50", "32 Punkte"], "sieht_nicht": ["252", "0 IV"]})
        schritte.append({"spiel": "champions", "ansicht": f"#pokemon/{erwartete_liste('scarlet-violet')[0][0]}",
                         "sieht": ["Punkte statt EVs", "Punkte am Ziel zusammen 0 von 66"], "sieht_nicht": ["Level wie unten", "252"]})
        schritte.append({"spiel": "champions", "ansicht": "#team", "sieht": ["in der Zeile „EVs:“", "was in Pokémon HOME liegt"], "sieht_nicht": ["EVs/IVs"]})
        # 0.99.101: Reiter Kampf: ohne Wahl Einzel
        # 0.99.107: häufige Gegner mit ihrem Set und der Mega-Form; der Schadensrechner nimmt das Set von selbst
        schritte.append({"spiel": "champions", "ansicht": "#kampf", "sieht": ["Einzelkampf-Bewertung", "Einzelkämpfe in Champions", "Mega-Dornwald", "32 SpA / 32 Init, Blattamulett",
                                                                              "häufigstes Set", "Gegner greifen an", "Statusstufen keine", "kein Set bekannt", "Regelwerk M-", "Eingesetzt (0 von 3)", "alle Saisons"],
                         "team": {"ids": [3, 12], "spiel": "champions", "details": [{"attacken": [minidb.ATTACKE["nachtklaue"][0]]}, {}]},
                         "klick": '[data-cv="gegen"]', "danach": ["Je Zelle die stärkste der häufigsten Attacken", "Erdstoß"],
                         "sieht_nicht": ["Doppelkampf:", "Flächenattacken"]})
        # 0.99.110: HOME-Boxen mit Punkt „spielbar in Champions“, abschaltbar
        schritte.append({"spiel": "pokemon-home", "ansicht": "#home", "sieht": ["Plätzen belegt", "spielbar in"], "klick": "[data-hkampf]", "danach": ["spielbar in"]})
        # 0.99.109: Auswahlhilfe: ein Tipp auf einen häufigen Gegner bringt Vorschlag und Duelle
        schritte.append({"spiel": "champions", "ansicht": "#kampf", "sieht": ["Teamvorschau", "Welche 3 von deinen", "oben in der Teamvorschau antippen"], "neu": True,
                         "team": {"ids": [3, 12], "spiel": "champions", "details": [{"attacken": [minidb.ATTACKE["nachtklaue"][0]]}, {}]},
                         "klick": '#vorschau [data-act="logpick"]', "danach": ["übernehmen", "Höchstens eine Mega-Entwicklung", "Gegner leeren", "Nicht alles eingetragen bei"]})
        # 0.99.103: Formen und Lernlisten nach Showdown, auch wo die PokéAPI nachhängt
        schritte.append({"spiel": "champions", "ansicht": "#pokemon", "sieht": ["Donnrik", "Urdrache", "Dornwald"], "sieht_nicht": ["Zappel"]})
        schritte.append({"spiel": "champions", "ansicht": "#pokemon/10001", "sieht": ["Nachtklaue", "Training"], "sieht_nicht": ["ohne Lernliste"]})
        # 0.99.39: Pokopia ohne Kämpfe und Shinys: keine Kampf- und Shiny-Filter, keine Basiswerte; Spezialitäten statt dessen
        schritte.append({"spiel": "pokopia", "ansicht": "#pokemon", "sieht": ["Spezialität", "Anzünden", "Glutli", "Lohrax"],
                         "sieht_nicht": ["stark gegen", "Basiswerte", "Gigadynamax", "nur schillernde", "Shiny-Jagd", "Nuzlocke"]})
        # 0.99.40: Attacken in Pokopia: was Ditto von wem lernt, statt der Kampfattacken
        schritte.append({"spiel": "pokopia", "ansicht": "#attacken", "sieht": ["Dittos Attacken", "Aquaknarre", "Schiggy", "von 15 gelernt"],
                         "sieht_nicht": ["Physisch", "Team-Attacken"]})
        # 0.99.41: Items in Pokopia: Gruppen von Serebii statt der Taschen
        schritte.append({"spiel": "pokopia", "ansicht": "#items", "sieht": ["Twig", "Alte Vase", "Eine alte Vase.", "Aus kleinen Fundsachen", "PokéWiki", "1 von 2"]})
        # 0.99.43: Team in Pokopia: das Dorf mit den Habitaten
        schritte.append({"spiel": "pokopia", "ansicht": "#team", "sieht": ["Dorf in", "Grünes Gras", "Keimling", "Nacht", "Blubbmeeria", "0/2 gebaut", "Häufig", "Pokémon gefangen"],
                         "sieht_nicht": ["Teams in"]})
        # 0.99.47: Typen in Pokopia = Talente mit ihren Pokémon, keine Typtabelle
        schritte.append({"spiel": "pokopia", "ansicht": "#typen", "sieht": ["Talente in", "Anzünden", "Glutli", "Lohrax", "Düngen", "Anzünden · Bauen"],
                         "sieht_nicht": ["Angriff ↓"]})
        # 0.99.53: Detailseite in Pokopia: Habitate und Bewohner statt „Fundorte“
        schritte.append({"spiel": "pokopia", "ansicht": "#pokemon/4", "sieht": ["Im Dorf von", "Grünes Gras", "Etwas Süßes", "Lieblingsdinge"],
                         "sieht_nicht": ["keine Fundorte"]})
        return {"breite": self.BREITE, "hoehe": self.HOEHE, "grenze": self.GRENZE, "ruhe": 60, "version": sources.VERSION,
                "schritte": schritte}

    def test_als_gast(self):
        """0.99.73: Dieselben Ansichten als Gast: keine ruft einen gesperrten Weg (sonst stünde ein Hinweis über der Ansicht),
        die Einstellungen zeigen nur die kleine Seite."""
        zugang.anfrage({"aktion": "einschalten", "code": zugang.startcode()}, zugang.wer(""), "test")
        plan = self.plan()
        plan["schritte"] = [s for s in plan["schritte"] if s["spiel"] in ("emerald", "legends-arceus", "pokopia")
                            and not s["ansicht"].startswith("#home/planer")
                            and (s["spiel"], s["ansicht"]) != ("pokopia", "#team")]        # dort hakt der Selbsttest etwas ab
        for s in plan["schritte"]:
            if s["ansicht"] == "#einstellungen":
                s.update(sieht=["Dein Pokédex", "Eigenen anfangen", "Gerät freischalten", "Was ist neu?", "PokéAPI"], sieht_nicht=["Zeitplan", "Sicherung", "Protokoll"])
        with open(os.path.join(os.path.dirname(__file__), "qr_referenz.json"), encoding="utf-8") as f:
            plan["qr"] = json.load(f)         # erzeugt mit der Python-Bibliothek qrcode; js/qr.js muss Punkt für Punkt gleich zeichnen
        plan["eigener_stand"] = True          # zuletzt fängt der Gast einen eigenen Pokédex an und schaltet um (0.99.74)
        self.lauf(plan)

    def test_oberflaeche_im_browser(self):
        self.lauf(self.plan())

    def lauf(self, plan):
        exe = browser()
        if not exe:
            grund = "kein Chromium oder Chrome gefunden (POKEDEX_BROWSER=/pfad setzt einen)"
            if os.environ.get("POKEDEX_SELBSTTEST") == "muss":
                self.fail(grund)
            self.skipTest(grund)
        h = _SelbsttestHandler
        h.plan, h.ergebnis = plan, {}
        h.fertig.clear()
        profil = tempfile.mkdtemp(prefix="pokedex-selbsttest-")
        cmd = [exe, "--headless", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--no-first-run", "--disable-extensions",
               "--disable-background-networking", "--disable-component-update", "--disable-sync", "--mute-audio",
               f"--user-data-dir={profil}", f"--window-size={self.BREITE + 60},{self.HOEHE + 400}",
               f"http://127.0.0.1:{self.port}/selbsttest"]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            fertig = h.fertig.wait(180)
        finally:
            proc.terminate()
            try:
                err = proc.communicate(timeout=10)[1]
            except subprocess.TimeoutExpired:
                proc.kill()
                err = proc.communicate()[1]
            shutil.rmtree(profil, ignore_errors=True)
        self.assertTrue(fertig, "Der Browser hat kein Ergebnis geliefert: " + err.decode("utf-8", "replace")[-600:])
        r = h.ergebnis
        self.assertEqual(r["probleme"], [], f"{len(r['probleme'])} Probleme in {len(r['schritte'])} Schritten")
        self.assertEqual(len(r["schritte"]), len(h.plan["schritte"]))
        self.assertTrue(all(s["ok"] for s in r["schritte"]))
        # Der Inhalt folgt den Kopfzeilen sofort: Bis 0.58.1 kam er bei fast jeder zweiten Antwort rund 40 ms später (Nagle)
        self.assertGreater(len(r["rumpf"]), min(100, 2 * len(r["schritte"])))
        spaet = [ms for ms in r["rumpf"] if ms > 30]
        self.assertLess(len(spaet), len(r["rumpf"]) / 10, f"Inhalt später als 30 ms nach den Kopfzeilen: {len(spaet)} von {len(r['rumpf'])}")
        self.ohne_fehler()
        type(self).letztes = r          # für den Nachweis: Dauer je Schritt
