"""Eigene Stände für Gäste (Gast-Modus, app/zugang.py): Jeder Browser eines Gastes kann einen eigenen Pokédex führen.

- Zuerst sieht ein Gast den Stand des Admins (user.db), nur zum Ansehen. Die erste Änderung lehnt der Server ab, die Oberfläche
  fragt nach (js/bereich.js), und erst „Eigenen anfangen“ legt einen leeren Stand an. Umschalten zeigt wieder den fremden.
- Ein Stand ist eine Datei derselben Form wie user.db in gaeste/; der Server wählt sie je Anfrage (db.waehle). Welche es
  ist, sagt eine zufällige Kennung im Cookie; hier steht nur ihre Prüfsumme.
- Nichts sammelt sich an: TAGE ohne Besuch, dann löscht der Server den Stand, mit höchstens WENIG Einträgen schon nach
  TAGE_WENIG. Höchstens so viele Stände, wie die Einstellung „gaststaende“ erlaubt (0: keine neuen, vorhandene ruhen bis zu ihrem
  Verfall); wird es mehr, fällt der am längsten unbenutzte weg, aber keiner, der am selben Tag benutzt wurde. Je Stand höchstens 1 MB
  (db.BEREICH_SEITEN).
- Stände von Gästen stehen in keiner Sicherung des Admins; mitnehmen kann sie jeder selbst (Export, Einlesen).
"""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
from collections import namedtuple
from datetime import date, datetime, timedelta, timezone

from . import db, fehler, store

DATEI = "gaeste.json"                 # {"staende": [{"id", "summe", "seit", "zuletzt", "sicht"}]}; Tage als JJJJ-MM-TT
ORDNER = "gaeste"
COOKIE = "pokedex_stand"
VORGABE, GRENZE = 10, 100             # Einstellung „gaststaende“: Vorgabe und größter Wert
TAGE, TAGE_WENIG, WENIG = 30, 1, 3
EIGEN, FREMD = "eigen", "fremd"

Stand = namedtuple("Stand", "id pfad sicht")     # sicht: was der Gast gerade ansieht, seinen eigenen oder den fremden Stand

_lock = threading.RLock()
_geraeumt = {"tag": "", "dir": ""}


def _jetzt():
    return time.time()


def _heute():
    return datetime.fromtimestamp(_jetzt(), timezone.utc).date().isoformat()


def _summe(kennung):
    return hashlib.sha256(kennung.encode("utf-8")).hexdigest()


def _pfad(sid):
    return os.path.join(store.DATA_DIR, ORDNER, f"{sid}.db")


def _lesen():
    xs = store.load_json(DATEI, {}).get("staende") or []
    return [x for x in xs if isinstance(x, dict) and x.get("summe") and re.fullmatch(r"[0-9a-f]{8}", str(x.get("id")))]


def _schreiben(xs):
    store.save_json(DATEI, {"staende": xs})


def hoechstens():
    """So viele Stände dürfen Gäste zusammen haben; 0: keine."""
    n = store.load_json("settings.json", {}).get("gaststaende", VORGABE)
    return min(GRENZE, max(0, n)) if isinstance(n, int) else VORGABE


def eintraege(sid):
    """Zeilen in allen Tabellen des Stands (Teams, Marken, Jagden …); None, wenn er sich nicht lesen lässt."""
    con = None
    try:
        con = sqlite3.connect(f"file:{_pfad(sid)}?mode=ro", uri=True, timeout=5)
        namen = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        return sum(con.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in namen)
    except sqlite3.Error as e:
        fehler.melden(e)
        return None
    finally:
        if con:
            con.close()


def _bis(x, n):
    """Der letzte Tag, an dem es den Stand ohne weiteren Besuch noch gibt. n: eintraege; nicht lesbar (None) zählt nicht als
    fast leer, sonst ginge ein Stand wegen einer Störung früher verloren."""
    return (date.fromisoformat(x["zuletzt"]) + timedelta(days=TAGE if n is None or n > WENIG else TAGE_WENIG)).isoformat()


def _loeschen(sid):
    for ende in ("", "-journal"):
        try:
            os.remove(_pfad(sid) + ende)
        except FileNotFoundError:
            pass


def aufraeumen():
    """Verfallene Stände löschen, dazu Dateien ohne Eintrag und Einträge ohne Datei. Gibt die Zahl der gelöschten zurück."""
    with _lock:
        xs, heute = _lesen(), _heute()
        bleibt = [x for x in xs if os.path.isfile(_pfad(x["id"])) and _bis(x, eintraege(x["id"])) >= heute]
        if len(bleibt) != len(xs):
            _schreiben(bleibt)
        ordner = os.path.join(store.DATA_DIR, ORDNER)
        gelten = {x["id"] for x in bleibt}
        weg = {f.split(".")[0] for f in (os.listdir(ordner) if os.path.isdir(ordner) else []) if re.fullmatch(r"[0-9a-f]{8}\.db(-journal)?", f)} - gelten
        for sid in weg:
            _loeschen(sid)
        return len(weg)


def taeglich():
    """aufraeumen, aber höchstens einmal am Tag (der Zeitplan fragt jede Minute)."""
    stand = {"tag": _heute(), "dir": store.DATA_DIR}
    if _geraeumt != stand:
        aufraeumen()
        _geraeumt.update(stand)


def nachziehen():
    """Beim Start: Tabellen und Spalten, die eine neue Version braucht, auch in den Ständen der Gäste anlegen."""
    aufraeumen()
    for x in _lesen():
        try:
            db.migrate(_pfad(x["id"]))
        except sqlite3.Error as e:                      # ein kaputter Stand hält den Dienst nicht auf
            fehler.melden(e, "Stand eines Gastes nachziehen", "server", immer=True)


def _kennung(cookie_kopf):
    for teil in (cookie_kopf or "").split(";"):
        name, _, wert = teil.strip().partition("=")
        if name == COOKIE:
            return wert.strip()
    return ""


def _setzen(kennung, tage=TAGE):
    return f"{COOKIE}={kennung}; Path=/; Max-Age={tage * 86400}; HttpOnly; SameSite=Strict"


def _eintrag(xs, kennung):
    if not kennung:
        return None
    summe = _summe(kennung)
    return next((x for x in xs if hmac.compare_digest(str(x["summe"]), summe)), None)


def _stand(x):
    return Stand(x["id"], _pfad(x["id"]), EIGEN if x.get("sicht") != FREMD else FREMD)


def finde(cookie_kopf):
    """Der Stand dieses Browsers: (Stand oder None, Set-Cookie oder None). Der erste Besuch eines Tages verlängert."""
    kennung = _kennung(cookie_kopf)
    if not kennung or not hoechstens():
        return None, None
    x = _eintrag(_lesen(), kennung)
    if not x or not os.path.isfile(_pfad(x["id"])):
        return None, None
    if x.get("zuletzt") == _heute():
        return _stand(x), None
    with _lock:
        xs = _lesen()
        x = _eintrag(xs, kennung)
        if not x:                                       # gerade eben weggefallen
            return None, None
        x["zuletzt"] = _heute()
        _schreiben(xs)
    return _stand(x), _setzen(kennung)


def sicht(b):
    """Für die Oberfläche eines Gastes: ob es eigene Stände gibt, ob er einen hat, was er ansieht und bis wann der seine bleibt."""
    out = {"moeglich": hoechstens() > 0, "eigen": bool(b), "sicht": b.sicht if b else FREMD}
    x = next((x for x in _lesen() if b and x["id"] == b.id), None)
    if x:
        n = eintraege(b.id)
        out.update(seit=x["seit"], bis=_bis(x, n), eintraege=n or 0, tage=TAGE, wenig=WENIG)
    return out


def uebersicht():
    """Für die Einstellungen des Admins."""
    return {"hoechstens": hoechstens(), "grenze": GRENZE, "anzahl": len(_lesen()), "tage": TAGE}


def _anfangen():
    """Einen leeren Stand anlegen; ist kein Platz, geht der am längsten unbenutzte."""
    n, heute = hoechstens(), _heute()
    if not n:
        raise ValueError("Eigene Stände sind hier ausgeschaltet.")
    aufraeumen()
    xs = _lesen()
    while len(xs) >= n:
        alt = min(xs, key=lambda x: x["zuletzt"])
        if alt["zuletzt"] >= heute:
            raise ValueError(f"Zurzeit sind alle {n} Plätze für eigene Stände belegt. Morgen lohnt sich ein neuer Versuch.")
        xs.remove(alt)
        _loeschen(alt["id"])
    kennung = secrets.token_urlsafe(32)
    x = {"id": secrets.token_hex(4), "summe": _summe(kennung), "seit": heute, "zuletzt": heute, "sicht": EIGEN}
    os.makedirs(os.path.join(store.DATA_DIR, ORDNER), exist_ok=True)
    db.migrate(_pfad(x["id"]))
    _schreiben(xs + [x])
    return _stand(x), _setzen(kennung)


def anfrage(body, b):
    """POST /api/bereich eines Gastes: (Antwort wie sicht, Set-Cookie oder None). aktion: anfangen, zeigen (sicht: eigen oder
    fremd), loeschen. b: sein Stand (finde) oder None."""
    was = body.get("aktion")
    with _lock:
        if was == "anfangen" and not b:
            b, kopf = _anfangen()
            return sicht(b), kopf
        if was in ("anfangen", "zeigen") and b:
            neu = EIGEN if was == "anfangen" else body.get("sicht")
            if neu not in (EIGEN, FREMD):
                raise ValueError("sicht: eigen oder fremd")
            xs = _lesen()
            for x in xs:
                if x["id"] == b.id:
                    x["sicht"] = neu
            _schreiben(xs)
            return sicht(b._replace(sicht=neu)), None
        if was == "loeschen" and b:
            _schreiben([x for x in _lesen() if x["id"] != b.id])
            _loeschen(b.id)
            return sicht(None), _setzen("", 0)
    if was in ("zeigen", "loeschen"):
        raise ValueError("Du hast hier noch keinen eigenen Stand.")
    raise ValueError("Unbekannte Aktion.")
