"""Sicherungen der Konten (Stände mit Namen, app/bereich.py): täglich eine Kopie je Konto, dazu eine vor dem Löschen und vor
dem Zurückholen. Stände von Gästen ohne Konto sind nicht dabei, sie verfallen ohnehin.

- Die Kopien liegen in sicherung/konten/ als <Kennung>-JJJJMMTT.db, sofort gemachte als <Kennung>-JJJJMMTT-HHMMSS.db. Die Namen
  stehen daneben in namen.json und nicht nur in gaeste.json: Geht die verloren, findet der Admin die Konten hier wieder.
- Je Konto bleiben die letzten TAGE täglichen und SOFORT sofort gemachten. Lässt sich ein Konto nicht mehr lesen, kommt keine
  neue Kopie dazu, und die guten bleiben. Die Kopien eines gelöschten Kontos verschwinden nach TAGE Tagen.
- Wer zurückholt, prüft zuerst die Kopie und zieht sie wie nach einem Update nach (db.migrate).
"""
import os
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone

from . import db, fehler, store

TAGE = db.BACKUP_KEEP
SOFORT = 3
ORDNER = os.path.join("sicherung", "konten")
NAMEN = os.path.join(ORDNER, "namen.json")            # {Kennung: Name}
MUSTER = re.compile(r"([0-9a-f]{8})-(\d{8}(?:-\d{6})?)\.db")


def _pfad(sid, kopie):
    return os.path.join(store.DATA_DIR, ORDNER, f"{sid}-{kopie}.db")


def _kopien():
    """{Kennung: [Kopien, neueste zuerst]}"""
    out = {}
    try:
        namen = os.listdir(os.path.join(store.DATA_DIR, ORDNER))
    except FileNotFoundError:
        return out
    for n in namen:
        if m := MUSTER.fullmatch(n):
            out.setdefault(m.group(1), []).append(m.group(2))
    return {sid: sorted(xs, reverse=True) for sid, xs in out.items()}


def _weg(pfad):
    try:
        os.remove(pfad)
    except FileNotFoundError:
        pass


def kopieren(sid, name, quelle, kopie):
    """Eine Kopie anlegen. Sie entsteht unter anderem Namen, eine abgebrochene gilt also nie als fertig."""
    ziel = _pfad(sid, kopie)
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    with db.sicherung_lock:
        _weg(ziel + ".tmp")
        with closing(sqlite3.connect(f"file:{quelle}?mode=ro", uri=True, timeout=10)) as src, closing(sqlite3.connect(ziel + ".tmp")) as dst:
            src.backup(dst)
        os.replace(ziel + ".tmp", ziel)
    namen = store.load_json(NAMEN, {})
    if namen.get(sid) != name:
        store.save_json(NAMEN, dict(namen, **{sid: name}))


def versuchen(sid, name, quelle, kopie):
    """kopieren; scheitert es (Konto beschädigt, Platte voll), steht es im Fehlerregister, und alles andere geht weiter."""
    try:
        kopieren(sid, name, quelle, kopie)
        return True
    except (sqlite3.Error, OSError) as e:
        fehler.melden(e, "Konto sichern", "abgleich", immer=True)
        return False


def sofort(sid, name, quelle, jetzt):
    """Eine Kopie jetzt, vor dem Löschen oder Zurückholen. jetzt: Sekunden wie time.time()."""
    da = _kopien().get(sid, [])
    while (kopie := datetime.fromtimestamp(jetzt, timezone.utc).strftime("%Y%m%d-%H%M%S")) in da:
        jetzt += 1                                      # zweimal in derselben Sekunde: die erste nicht überschreiben
    return versuchen(sid, name, quelle, kopie)


def taeglich(konten, heute):
    """Einmal am Tag: jedes Konto sichern, Überzähliges löschen. konten: {Kennung: (Name, Pfad)}; heute: JJJJ-MM-TT."""
    tag = heute.replace("-", "")
    da = _kopien()
    for sid, (name, pfad) in konten.items():
        if tag not in da.get(sid, []) and versuchen(sid, name, pfad, tag):
            da[sid] = sorted([tag] + da.get(sid, []), reverse=True)
    grenze = (date.fromisoformat(heute) - timedelta(days=TAGE)).strftime("%Y%m%d")
    for sid, kopien in da.items():
        if sid in konten:
            weg = [k for k in kopien if len(k) == 8][TAGE:] + [k for k in kopien if len(k) > 8][SOFORT:]
        else:
            weg = [k for k in kopien if k[:8] < grenze]
        for k in weg:
            _weg(_pfad(sid, k))
    namen, bleibt = store.load_json(NAMEN, {}), _kopien()
    if set(namen) - set(bleibt):
        store.save_json(NAMEN, {sid: n for sid, n in namen.items() if sid in bleibt})


def _zeit(sid, kopie):
    """Wann die Kopie entstand; None, wenn sie gerade eben gelöscht wurde."""
    try:
        return datetime.fromtimestamp(os.path.getmtime(_pfad(sid, kopie)), timezone.utc).isoformat(timespec="seconds")
    except FileNotFoundError:
        return None


def uebersicht():
    """[{id, name, kopien: [{kopie, zeit}]}], nach Namen; kopien neueste zuerst, zeit: wann sie entstand."""
    namen, out = store.load_json(NAMEN, {}), []
    for sid, kopien in _kopien().items():
        zeiten = [{"kopie": k, "zeit": z} for k in kopien if (z := _zeit(sid, k))]
        if zeiten:
            out.append({"id": sid, "name": str(namen.get(sid) or f"Konto {sid[:4]}"), "kopien": zeiten})
    return sorted(out, key=lambda x: x["name"].casefold())


def juengste():
    """[(Name, Pfad der jüngsten Kopie)] für den Wiederherstellungstest."""
    return [(x["name"], _pfad(x["id"], x["kopien"][0]["kopie"])) for x in uebersicht()]


def zurueckholen(sid, kopie, ziel):
    """Den Inhalt einer Kopie nach ziel schreiben (die Datei des Kontos, vorhanden oder nicht). ValueError, wenn es sie nicht
    gibt oder sie beschädigt ist; dann bleibt ziel, wie es ist."""
    if kopie not in _kopien().get(sid, []):
        raise ValueError("Diese Sicherung gibt es nicht mehr.")
    with db.sicherung_lock, closing(sqlite3.connect(f"file:{_pfad(sid, kopie)}?mode=ro", uri=True)) as src:
        try:
            heil = [r[0] for r in src.execute("PRAGMA integrity_check")] == ["ok"]
        except sqlite3.DatabaseError:
            heil = False
        if not heil:
            raise ValueError("Diese Sicherung ist beschädigt. Bitte eine andere nehmen.")
        os.makedirs(os.path.dirname(ziel), exist_ok=True)
        try:                                            # über SQLite, damit eine laufende Anfrage des Kontos nichts zerreißt
            with closing(sqlite3.connect(ziel, timeout=10)) as dst:
                src.backup(dst)
        except sqlite3.OperationalError:
            raise
        except sqlite3.DatabaseError:                   # die vorhandene Datei ist keine Datenbank mehr: ersetzen
            _weg(ziel)
            _weg(ziel + "-journal")
            with closing(sqlite3.connect(ziel, timeout=10)) as dst:
                src.backup(dst)
    db.migrate(ziel)
