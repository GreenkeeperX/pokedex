"""Die beiden Datenbanken im Datenordner.

- pokeapi.db: Spieldaten, baut der Abgleich jedes Mal neu (importer.py); wird nur gelesen
- user.db: deine Teams, Favoriten, Gefangenen und Entscheidungen; der Abgleich berührt sie nie. Tabellen legt migrate() an,
  alte Dateien laden auch nach einem Update weiter (nur neue Tabellen und Spalten, nie löschen).

Im Gast-Modus kann ein Gast einen eigenen Stand haben (bereich.py): eine Datei derselben Form in gaeste/. Der Server wählt sie je
Anfrage (waehle); ohne Wahl gilt immer user.db, auch in Fäden, die eine Anfrage startet.
"""
import datetime
import os
import sqlite3
import threading
import urllib.parse

from . import store

BACKUP_KEEP = 14
BEREICH_SEITEN = 256                  # höchstens so viele Seiten zu 4096 Byte je Stand eines Gastes: 1 MB
_wahl = threading.local()             # der Stand eines Gastes für die laufende Anfrage (waehle)
_lock = threading.Lock()
sicherung_lock = threading.Lock()     # Schreiben einer Sicherung und ihre Prüfung (wiederherstellung.py) nie gleichzeitig

USER_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS team (id INTEGER PRIMARY KEY, name TEXT NOT NULL, spiel TEXT, mitglieder TEXT NOT NULL,
       fest TEXT, gewichte TEXT, geaendert TEXT)""",
    # Entscheidungen zu „Zu erledigen“: welcher Wert gilt (art: pruefung; schluessel: form:25:Typen …)
    """CREATE TABLE IF NOT EXISTS entscheidung (art TEXT, schluessel TEXT, wert TEXT, at TEXT, PRIMARY KEY (art, schluessel))""",
    # 0.3.0: Favoriten je Spiel, der erweiterte Kader zum schnellen Tauschen
    """CREATE TABLE IF NOT EXISTS favorit (spiel TEXT, form INTEGER, seit TEXT, PRIMARY KEY (spiel, form))""",
    # 0.4.0: gefangene Pokémon je Spiel (Pokéball), Grundlage für Empfehlungen und die Teamsuche
    """CREATE TABLE IF NOT EXISTS gefangen (spiel TEXT, form INTEGER, seit TEXT, PRIMARY KEY (spiel, form))""",
    # 0.12.0: schillernd gefangen (der Pokéball glänzt); gilt zusätzlich zu gefangen
    """CREATE TABLE IF NOT EXISTS schillernd (spiel TEXT, form INTEGER, seit TEXT, PRIMARY KEY (spiel, form))""",
    # 0.13.0: als Alpha gefangen (Legenden-Spiele); gilt zusätzlich zu gefangen
    """CREATE TABLE IF NOT EXISTS alpha (spiel TEXT, form INTEGER, seit TEXT, PRIMARY KEY (spiel, form))""",
    # 0.16.0: gefundene Kartensymbole (Geisterlichter, Icognito, Kisten …): objekt = Art:x:z (gerundet) oder Nummer der Quelle
    """CREATE TABLE IF NOT EXISTS gefunden (spiel TEXT, karte TEXT, objekt TEXT, seit TEXT, PRIMARY KEY (spiel, karte, objekt))""",
    # 0.22.0: Kampftagebuch (Champions): Ergebnis sieg|niederlage, eigenes Team und Gegner als JSON-Listen von Form-IDs
    """CREATE TABLE IF NOT EXISTS kampf (id INTEGER PRIMARY KEY, spiel TEXT, at TEXT, ergebnis TEXT, team TEXT, gegner TEXT, notiz TEXT)""",
    # 0.70.0: Shiny-Jagd (app/jagd.py): Zähler je Jagd mit Methode, Optionen (JSON), Schillerpin; gefunden: Zeitpunkt oder leer
    """CREATE TABLE IF NOT EXISTS jagd (id INTEGER PRIMARY KEY, spiel TEXT, form INTEGER, methode TEXT, optionen TEXT, pin INTEGER,
       zaehler INTEGER, angeheftet INTEGER, start TEXT, geaendert TEXT, gefunden TEXT, notiz TEXT)""",
    # 0.73.0: Nuzlocke (app/nuzlocke.py): ein Lauf je Zeile; regeln, begegnungen, besiegt und spieler als JSON
    """CREATE TABLE IF NOT EXISTS nuzlocke (id INTEGER PRIMARY KEY, spiel TEXT, name TEXT, modus TEXT, spieler TEXT, regeln TEXT,
       begegnungen TEXT, besiegt TEXT, status TEXT, start TEXT, geaendert TEXT, notiz TEXT)""",
)
# Spalten, die später dazukamen: (Tabelle, Spalte, Typ). Alte Dateien bekommen sie beim Start
USER_COLUMNS = (
    ("team", "details", "TEXT"),        # 0.2.0: Level und Attacken je Mitglied
    ("kampf", "kampfart", "TEXT"),      # 0.99.108: einzel, doppel oder leer (ältere Einträge, andere Spiele)
    ("kampf", "eingesetzt", "TEXT"),    # 0.99.108: die eingesetzten Pokémon des Teams (JSON) oder leer
    ("kampf", "vorschlag", "TEXT"),     # 0.99.112: Wertung der Teamvorschau (JSON: stand, wertung, beste, ids) oder leer
)


def data_dir():
    return store.DATA_DIR


def pokeapi_path():
    return os.path.join(data_dir(), "pokeapi.db")


def user_path():
    return os.path.join(data_dir(), "user.db")


def has_data():
    return os.path.isfile(pokeapi_path())


def migrate(pfad=None):
    """Tabellen und Spalten von user.db anlegen, die fehlen. pfad: eine andere Datei mit derselben Form (die Prüfung der
    Sicherung lädt so eine Kopie wie nach einem Update)."""
    os.makedirs(data_dir(), exist_ok=True)
    with _lock:
        con = sqlite3.connect(pfad or user_path())
        try:
            for sql in USER_SCHEMA:
                con.execute(sql)
            for table, col, typ in USER_COLUMNS:
                if col not in [r[1] for r in con.execute(f"PRAGMA table_info({table})")]:
                    con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            con.commit()
        finally:
            con.close()


def waehle(pfad=None):
    """Welchen Stand meint user() in diesem Faden? pfad: der eines Gastes; ohne: user.db. Der Server ruft das zu Beginn
    jeder Anfrage auf, denn eine offene Verbindung behält ihren Faden."""
    _wahl.pfad = pfad


def im_bereich():
    """Gilt gerade der Stand eines Gastes statt user.db?"""
    return bool(getattr(_wahl, "pfad", None))


def user(gemeinsam=False):
    """Verbindung zum gewählten Stand (schreibbar): user.db oder der eines Gastes. gemeinsam: immer user.db, für das, was für
    alle gilt (Entscheidungen zu den Spieldaten)."""
    pfad = None if gemeinsam else getattr(_wahl, "pfad", None)
    if pfad:                          # mode=rw: eine eben gelöschte Datei entsteht nicht leer neu
        con = sqlite3.connect(f"file:{urllib.parse.quote(os.path.abspath(pfad))}?mode=rw", uri=True, timeout=10)
        con.execute(f"PRAGMA max_page_count = {BEREICH_SEITEN}")
    else:
        con = sqlite3.connect(user_path(), timeout=10)
    con.row_factory = sqlite3.Row
    return con


def game():
    """Verbindung zu pokeapi.db, nur lesend. Ohne Daten: None."""
    if not has_data():
        return None
    con = sqlite3.connect(f"file:{pokeapi_path()}?mode=ro", uri=True, timeout=10, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def backup(today=None, force=False):
    """Tägliche Kopie von user.db in sicherung/, die letzten BACKUP_KEEP bleiben. Gibt den Dateinamen oder "" zurück.
    force: zusätzlich eine Kopie vor dem Einlesen einer Sicherung (vor-einlesen-…, die letzten fünf bleiben)."""
    if not os.path.isfile(user_path()):
        return ""
    with sicherung_lock:
        return _backup(today, force)


def _backup(today, force):
    day = (today or datetime.date.today()).strftime("%Y%m%d")
    folder = os.path.join(data_dir(), "sicherung")
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, f"user-{day}.db")
    if force:
        target = os.path.join(folder, "vor-einlesen-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + ".db")
        old = sorted(f for f in os.listdir(folder) if f.startswith("vor-einlesen-"))
        for f in old[:-4]:
            os.remove(os.path.join(folder, f))
    if not os.path.exists(target):
        src, dst = sqlite3.connect(user_path()), sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
    old = sorted(f for f in os.listdir(folder) if f.startswith("user-") and f.endswith(".db"))
    for f in old[:-BACKUP_KEEP]:
        os.remove(os.path.join(folder, f))
    return os.path.basename(target)
