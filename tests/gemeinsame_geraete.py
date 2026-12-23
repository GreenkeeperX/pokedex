"""Gemeinsame Geräteliste (app/zugang.py, Stand 11). Dieselbe Datei liegt im Pokédex, im eShopKompass und im VR-Navigator. Zwei Tools
laufen hier nebeneinander: der Baustein, zweimal geladen, jeder mit eigenem Datenordner und einem gemeinsamen Ordner."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from app import store, zugang


class Tool:
    """Ein Tool mit eigenem Baustein; `ruf` fragt wie ein Browser: `glas` hält seine Cookies je Hostname."""

    def __init__(self, name, cookie, ordner):
        spec = importlib.util.spec_from_file_location(f"app.zugang_{cookie}", zugang.__file__)
        self.z = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.z)
        self.dir, self.name = tempfile.mkdtemp(), name
        self.z.store = self
        self.z.einrichten(name, cookie)
        self.neustart(ordner)

    @property
    def DATA_DIR(self):
        return self.dir

    def load_json(self, name, default):
        with mock.patch.object(store, "DATA_DIR", self.dir):
            return store.load_json(name, default)

    def save_json(self, name, obj):
        with mock.patch.object(store, "DATA_DIR", self.dir):
            store.save_json(name, obj)

    def neustart(self, ordner):
        with mock.patch.dict(os.environ, {"GERAETE_DIR": ordner or ""}), mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            self.code = self.z.start_text().split("Startcode ")[1][:9]

    def wer(self, glas, url):
        return self.z.wer("; ".join(f"{k}={v}" for k, v in glas.get(self.z._host(url), {}).items()))

    def ruf(self, glas, url, aktion, **rumpf):
        antwort, kopf = self.z.anfrage({"aktion": aktion, "adresse": url, **rumpf}, self.wer(glas, url), "test", url.split("//")[1])
        if kopf:
            name, _, wert = kopf.split(";")[0].partition("=")
            glas.setdefault(self.z._host(url), {})[name] = wert
        return antwort


@unittest.skipUnless(zugang.fcntl, "braucht fcntl (Linux, macOS)")
class GemeinsameGeraete(unittest.TestCase):
    A, B = "http://eins.home.arpa", "http://zwei.home.arpa"
    AIP, BIP = "http://192.0.2.7:8001", "http://192.0.2.7:8002"

    def setUp(self):
        self.ordner = tempfile.mkdtemp()
        self.a, self.b = Tool("Eins", "eins_geraet", self.ordner), Tool("Zwei", "zwei_geraet", self.ordner)
        for d in (self.ordner, self.a.dir, self.b.dir):
            self.addCleanup(shutil.rmtree, d, True)

    def admin(self, tool, glas, url):
        return tool.wer(glas, url).admin

    def erstes(self):
        """Ein Gerät, in beiden Tools angemeldet: eingeschaltet in Eins, von dort durch die Reihe."""
        glas = {}
        self.a.ruf(glas, self.A, "einschalten", code=self.a.code, name="PC")
        self.a.ruf(glas, self.A, "hier")
        n = self.b.ruf(glas, self.B, "bitte")
        self.assertEqual(n["ueber"], [{"app": "Eins", "url": self.A}])
        self.assertEqual(self.a.ruf(glas, self.A, "wer_bittet", bitte=n["bitte"]), {"app": "Zwei", "url": self.B})
        r = self.a.ruf(glas, self.A, "reihe", bitte=n["bitte"])
        self.assertEqual(r["weiter"], self.B)
        self.assertEqual(self.b.ruf(glas, self.B, "anmelden", karte=r["karte"]), {"weiter": "", "fertig": True})
        return glas

    def test_wo_noch_nie_geschaltet_geht_er_mit_an(self):
        self.assertTrue(self.admin(self.b, {}, self.B))
        glas = self.erstes()
        self.assertFalse(self.admin(self.b, {}, self.B))
        self.assertTrue(self.admin(self.a, glas, self.A) and self.admin(self.b, glas, self.B))
        self.assertEqual([len(t.z.sicht(t.wer(glas, u))["geraete"]) for t, u in ((self.a, self.A), (self.b, self.B))], [1, 1])

    def an(self, glas):
        return {t["app"]: t["an"] for t in self.a.ruf(glas, self.A, "hier")["tools"]}

    def test_an_und_aus_je_tool(self):
        glas = self.erstes()
        self.assertEqual(self.an(glas), {"Eins": True, "Zwei": True})
        code = self.a.ruf(glas, self.A, "code")["code"]
        self.assertFalse(self.b.ruf(glas, self.B, "ausschalten")["an"])
        self.assertTrue(self.admin(self.b, {}, self.B))                     # hier darf jetzt jeder ändern
        self.assertFalse(self.admin(self.a, {}, self.A))                    # dort nicht
        self.assertNotIn("geraete", self.b.z.sicht(self.b.wer({}, self.B)))
        for aktion in ("einschalten", "ausschalten"):                       # und keiner kommt von hier aus an das andere Tool
            with self.assertRaises(ValueError):
                self.b.ruf({}, self.B, aktion, app="Eins")
        self.b.neustart(self.ordner)
        self.assertEqual(self.an(glas), {"Eins": True, "Zwei": False})      # der Neustart ändert nichts
        handy = {}
        self.a.ruf(handy, self.A, "freischalten", code=code, name="Handy")  # der Code galt weiter
        # beide vom ersten Tool aus schalten
        self.assertTrue(self.a.ruf(glas, self.A, "einschalten", app="Zwei")["an"])
        self.assertFalse(self.admin(self.b, {}, self.B))
        self.a.ruf(glas, self.A, "ausschalten")
        self.assertEqual(self.an(glas), {"Eins": False, "Zwei": True})
        self.a.ruf(glas, self.A, "ausschalten", app="Zwei")
        self.assertTrue(self.admin(self.b, {}, self.B))
        self.a.ruf(glas, self.A, "einschalten")                             # überall schon entschieden: nur noch hier
        self.assertEqual(self.an(glas), {"Eins": True, "Zwei": False})
        with self.assertRaisesRegex(ValueError, "nicht in der gemeinsamen Liste"):
            self.a.ruf(glas, self.A, "ausschalten", app="Drei")

    def test_gast_ansicht(self):
        """Ein freigeschaltetes Gerät sieht das Tool wie ein Gast, nur in diesem Tool, und kommt immer zurück."""
        glas = self.erstes()
        self.assertEqual(self.a.ruf(glas, self.A, "ansicht", an=True), {"ansicht": True})
        w = self.a.wer(glas, self.A)
        self.assertEqual((w.an, w.admin, w.geraet), (True, False, ""))
        self.assertEqual(self.a.z.kurz(w), {"an": True, "admin": False, "probe": True, "gemeinsam": False})
        gast = self.a.z.sicht(self.a.wer({}, self.A))
        self.assertEqual(self.a.z.sicht(w), {**gast, "probe": True})        # keine Liste der Geräte
        self.assertTrue(self.admin(self.b, glas, self.B))                   # das andere Tool bleibt, wie es ist
        for aktion in ("code", "ausschalten", "entfernen", "hier", "reihe", "wach", "freischalten"):
            with self.assertRaisesRegex(ValueError, "wie ein Gast"):
                self.a.ruf(glas, self.A, aktion, code="ABCDEFGH")
        self.assertEqual(self.a.ruf(glas, self.A, "ansicht", an=False), {"ansicht": False})
        self.assertEqual(len(self.a.ruf(glas, self.A, "hier")["geraete"]), 1)

    def test_gast_ansicht_nur_mit_geraet(self):
        glas = self.erstes()
        gast = {}
        with self.assertRaisesRegex(ValueError, "freigeschalteten"):
            self.a.ruf(gast, self.A, "ansicht", an=True)
        gast["eins.home.arpa"] = {"eins_geraet_ansicht": "gast"}            # selbst gesetzt: ein Gast wie vorher
        self.assertEqual(self.a.wer(gast, self.A), self.a.wer({}, self.A))
        self.a.ruf(glas, self.A, "ansicht", an=True)
        self.b.ruf(glas, self.B, "ausschalten", app="Eins")                 # Gast-Modus aus: nichts mehr zu zeigen
        self.assertTrue(self.admin(self.a, glas, self.A))
        with self.assertRaisesRegex(ValueError, "solange der Gast-Modus an ist"):
            self.a.ruf(glas, self.A, "ansicht", an=True)

    def test_gast_ansicht_unter_einer_ip(self):
        """Unter einer IP-Adresse teilen sich die Tools ihre Cookies: Die Gast-Ansicht gilt trotzdem nur in einem."""
        glas = {}
        self.a.ruf(glas, self.AIP, "einschalten", code=self.a.code, name="PC")
        self.a.ruf(glas, self.AIP, "ansicht", an=True)
        self.assertFalse(self.admin(self.a, glas, self.AIP))
        self.assertTrue(self.admin(self.b, glas, self.BIP))

    def test_neues_tool_und_eigene_entscheidung(self):
        """Ein neues Tool ist geschützt, sobald es irgendwo an ist; ein früher bewusst ausgeschaltetes bleibt aus."""
        glas = self.erstes()
        neu, alt = Tool("Drei", "drei_geraet", self.ordner), Tool("Vier", "vier_geraet", "")
        for t in (neu, alt):
            self.addCleanup(shutil.rmtree, t.dir, True)
        eigen = {}
        alt.ruf(eigen, "http://vier.home.arpa", "einschalten", code=alt.code)
        alt.ruf(eigen, "http://vier.home.arpa", "ausschalten")
        alt.neustart(self.ordner)
        self.assertEqual(self.an(glas), {"Eins": True, "Zwei": True, "Drei": True, "Vier": False})

    def test_liste_von_stand_4(self):
        """Ein Tool mit Stand 4 kennt `tools` nicht und lässt es beim Speichern weg: bis zum nächsten Start gilt `an`."""
        glas, pfad = self.erstes(), os.path.join(self.ordner, "geraete.json")
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
        self.assertTrue(d["an"])
        del d["tools"]
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.assertFalse(self.admin(self.a, {}, self.A) or self.admin(self.b, {}, self.B))
        self.b.ruf(glas, self.B, "ausschalten")
        self.assertFalse(self.admin(self.a, {}, self.A))                    # Eins bleibt an, obwohl sein Eintrag fehlte
        self.a.neustart(self.ordner)
        self.assertEqual(self.an(glas), {"Eins": True, "Zwei": False})

    def test_neues_geraet_mit_code_aus_dem_anderen_tool(self):
        pc, handy = self.erstes(), {}
        code = self.a.ruf(pc, self.A, "code")["code"]
        self.b.ruf(handy, self.B, "freischalten", code=code, name="Handy")
        with self.assertRaisesRegex(ValueError, "stimmt nicht"):
            self.a.ruf({}, self.A, "freischalten", code=code)               # gilt einmal, in allen Tools zusammen
        self.assertFalse(self.admin(self.a, handy, self.A))
        r = self.b.ruf(handy, self.B, "reihe", ziele=[self.A, "http://fremd.example"])
        self.assertEqual(self.a.ruf(handy, self.A, "anmelden", karte=r["karte"]), {"weiter": self.B, "fertig": True})
        self.assertTrue(self.admin(self.a, handy, self.A))
        liste = self.a.ruf(pc, self.A, "hier")["geraete"]
        self.assertEqual([g["name"] for g in liste], ["PC", "Handy"])
        # einmal entfernt, überall Gast
        self.b.ruf(pc, self.B, "entfernen", id=liste[1]["id"])
        self.assertFalse(self.admin(self.a, handy, self.A) or self.admin(self.b, handy, self.B))

    def test_ip_adresse_gilt_fuer_alle_ports(self):
        """Unter der IP-Adresse unterscheidet der Browser die Tools nicht: eine Anmeldung genügt für alle."""
        glas = self.erstes()
        self.assertFalse(self.admin(self.a, glas, self.AIP))
        n = self.a.ruf(glas, self.AIP, "bitte")["bitte"]
        self.a.ruf(glas, self.AIP, "anmelden", karte=self.b.ruf(glas, self.B, "reihe", bitte=n)["karte"])
        self.assertTrue(self.admin(self.a, glas, self.AIP) and self.admin(self.b, glas, self.BIP))
        da = self.b.ruf(glas, self.BIP, "hier")["adressen"]
        self.assertEqual([(x["url"], x["da"]) for x in da], [(self.AIP, True), (self.A, True), (self.BIP, True), (self.B, True)])

    def test_bisherige_listen_ziehen_um_und_doppelte_werden_eins(self):
        for t in (self.a, self.b):
            t.neustart("")
        shutil.rmtree(self.ordner)
        os.mkdir(self.ordner)
        glas = {}
        self.a.ruf(glas, self.A, "einschalten", code=self.a.code, name="PC")
        self.b.ruf(glas, self.B, "einschalten", code=self.b.code, name="Rechner")
        self.assertNotIn("gemeinsam", self.a.z.kurz(self.a.wer(glas, self.A)))
        for t in (self.a, self.b):
            t.neustart(self.ordner)
        self.assertTrue(self.admin(self.a, glas, self.A) and self.admin(self.b, glas, self.B))      # die alten Cookies gelten weiter
        self.b.ruf(glas, self.B, "hier")
        self.assertEqual(len(self.a.ruf(glas, self.A, "hier")["geraete"]), 2)
        r = self.a.ruf(glas, self.A, "reihe", ziele=[self.B])
        self.b.ruf(glas, self.B, "anmelden", karte=r["karte"])
        self.assertEqual([g["name"] for g in self.a.ruf(glas, self.A, "hier")["geraete"]], ["PC"])
        self.assertTrue(self.admin(self.a, glas, self.A) and self.admin(self.b, glas, self.B))

    def test_ordner_faellt_weg_und_kommt_wieder(self):
        glas = self.erstes()
        self.b.neustart("")
        self.assertTrue(self.admin(self.b, glas, self.B))                   # die Kopie kennt das Gerät
        self.assertFalse(self.admin(self.b, {}, self.B))
        self.a.ruf(glas, self.A, "entfernen", id=self.a.wer(glas, self.A).geraet)
        self.b.neustart(self.ordner)
        self.assertFalse(self.admin(self.b, glas, self.B))                  # die Kopie holt Entferntes nicht zurück

    def test_toolnamen_gleich(self):
        """Die Farben der Toolnamen stehen im Kasten und auf der Seite /anmelden, beide müssen gleich bleiben."""
        zeilen = []
        for teile in (("app", "static", "js", "zugang.js"), ("app", "anmelden.html")):
            with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *teile), encoding="utf-8") as f:
                zeilen.append([z.strip() for z in f if z.strip().startswith("const MARKEN")])
        self.assertEqual(len(zeilen[0]), 1)
        self.assertEqual(zeilen[0], zeilen[1])

    def test_server_fragt_nur_bekannte_adressen(self):
        """Von https aus fragt der Server, ob eine http-Adresse antwortet: nur für ein freigeschaltetes Gerät und nur Adressen der Liste."""
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        class Ziel(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if self.path == "/healthz" else 404)
                self.end_headers()

            def log_message(self, *a):
                pass

        ziel = HTTPServer(("127.0.0.1", 0), Ziel)
        threading.Thread(target=ziel.serve_forever, daemon=True).start()
        glas, url = self.erstes(), f"http://127.0.0.1:{ziel.server_port}"
        pfad = os.path.join(self.ordner, "geraete.json")
        with self.assertRaisesRegex(ValueError, "nicht in der gemeinsamen Liste"):
            self.a.ruf(glas, self.A, "wach", ziel=url)
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
        d["adressen"].append({"app": "Zwei", "url": url, "zuletzt": int(time.time())})
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.assertEqual(self.a.ruf(glas, self.A, "wach", ziel=url), {"da": True})
        with self.assertRaises(ValueError):
            self.a.ruf({}, self.A, "wach", ziel=url)                         # ein Gast nicht
        ziel.shutdown()
        ziel.server_close()
        self.assertEqual(self.a.ruf(glas, self.A, "wach", ziel=url), {"da": False})

    def test_karte_nur_kurz_einmal_und_am_richtigen_ort(self):
        glas = self.erstes()
        karte = self.a.ruf(glas, self.A, "reihe", ziele=[self.B])["karte"]
        for url in (self.BIP, "http://zwei.home.arpa:81"):
            with self.assertRaisesRegex(ValueError, "abgelaufen"):
                self.b.ruf({}, url, "anmelden", karte=karte)
        self.b.ruf({}, self.B, "anmelden", karte=karte)
        with self.assertRaisesRegex(ValueError, "abgelaufen"):
            self.b.ruf({}, self.B, "anmelden", karte=karte)
        karte, t = self.a.ruf(glas, self.A, "reihe", ziele=[self.B])["karte"], time.time()
        with mock.patch.object(self.b.z, "_jetzt", lambda: t + self.b.z.KARTE_S + 5), self.assertRaisesRegex(ValueError, "abgelaufen"):
            self.b.ruf({}, self.B, "anmelden", karte=karte)
        # auf der Platte steht keine Karte im Klartext
        with open(os.path.join(self.ordner, "karten.json"), encoding="utf-8") as f:
            self.assertNotIn(karte, f.read())

    def test_gast_kommt_so_nicht_hinein(self):
        pc = self.erstes()
        for aktion, rumpf in (("hier", {}), ("reihe", {"ziele": [self.B]}), ("wer_bittet", {"bitte": self.b.ruf({}, self.B, "bitte")["bitte"]}), ("code", {})):
            with self.assertRaisesRegex(ValueError, "freigeschalteten Gerät"):
                self.a.ruf({}, self.A, aktion, **rumpf)
        with self.assertRaisesRegex(ValueError, "passt nicht"):             # fremde Adresse in der Bitte
            self.a.z.anfrage({"aktion": "bitte", "adresse": "http://fremd.example"}, self.a.wer({}, self.A), "test", "eins.home.arpa")
        with self.assertRaisesRegex(ValueError, "localhost"):
            self.a.ruf(pc, "http://localhost:8001", "bitte")
        for _ in range(40):                                                 # Bitten füllen die Platte nicht
            self.a.ruf({}, self.A, "bitte")
        with open(os.path.join(self.ordner, "karten.json"), encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["bitten"]), self.a.z.BITTEN_MAX)

    def test_beschaedigte_liste_sperrt(self):
        glas = self.erstes()
        with open(os.path.join(self.ordner, "geraete.json"), "w", encoding="utf-8") as f:
            f.write("{kaputt")
        with mock.patch("sys.stderr"):
            self.assertFalse(self.admin(self.a, glas, self.A) or self.admin(self.b, {}, self.B))
        self.a.neustart(self.ordner)                                        # der Neustart zeigt einen neuen Startcode
        self.a.ruf(glas, self.A, "freischalten", code=self.a.code, name="PC")
        self.assertTrue(self.admin(self.a, glas, self.A))

    def test_ordner_nicht_beschreibbar(self):
        with mock.patch.object(self.a.z, "open", mock.Mock(side_effect=PermissionError(13, "Permission denied")), create=True):
            self.a.neustart(self.ordner)
        w = self.a.wer({}, self.A)
        self.assertNotIn("gemeinsam", self.a.z.kurz(w))
        self.assertIn("nicht beschreibbar", self.a.z.sicht(w)["fehler"])

    def test_viele_schreiben_zugleich(self):
        """Mehrere Dienste ändern dieselbe Liste: Die Sperre lässt keinen Eintrag verloren gehen."""
        import subprocess
        prog = ("import os, sys; from app import store, zugang; store.DATA_DIR = sys.argv[1]; zugang.einrichten('T' + sys.argv[2], 't' + sys.argv[2]); "
                "code = zugang.start_text().split('Startcode ')[1][:9]; "
                "zugang.anfrage({'aktion': 'einschalten', 'code': code, 'name': 'G' + sys.argv[2]}, zugang.wer(''), 'x', 'h' + sys.argv[2])")
        ps = [subprocess.Popen([sys.executable, "-c", prog, os.path.join(self.a.dir, str(i)), str(i)], stdout=subprocess.DEVNULL,
                               cwd=os.path.dirname(os.path.dirname(os.path.abspath(zugang.__file__))), env={**os.environ, "GERAETE_DIR": self.ordner}) for i in range(8)]
        self.assertEqual([p.wait(60) for p in ps], [0] * 8)
        with open(os.path.join(self.ordner, "geraete.json"), encoding="utf-8") as f:
            self.assertEqual(sorted(g["name"] for g in json.load(f)["geraete"]), [f"G{i}" for i in range(8)])


if __name__ == "__main__":
    unittest.main()
