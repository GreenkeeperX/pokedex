"""Eigene Stände für Gäste (Gast-Modus, app/zugang.py): Jeder Browser eines Gastes kann einen eigenen Pokédex führen.

- Zuerst sieht ein Gast den Stand des Admins (user.db), nur zum Ansehen. Die erste Änderung lehnt der Server ab, die Oberfläche
  fragt nach (js/bereich.js), und erst „Eigenen anfangen“ legt einen leeren Stand an. Umschalten zeigt wieder den fremden.
- Ein Stand ist eine Datei derselben Form wie user.db in gaeste/; der Server wählt sie je Anfrage (db.waehle). Welche es
  ist, sagt eine zufällige Kennung im Cookie; hier steht nur ihre Prüfsumme.
- Nichts sammelt sich an: TAGE ohne Besuch, dann löscht der Server den Stand, mit höchstens WENIG Einträgen schon nach
  TAGE_WENIG. Höchstens so viele Stände, wie die Einstellung „gaststaende“ erlaubt (0: keine neuen, vorhandene ruhen bis zu ihrem
  Verfall); wird es mehr, fällt der am längsten unbenutzte weg, aber keiner, der am selben Tag benutzt wurde. Je Stand höchstens 1 MB
  (db.BEREICH_SEITEN).
- Ein Konto (0.99.75) ist ein Stand mit Namen. Nur der Admin legt eines an, neu oder aus dem Stand eines Gastes („behalten“). Es
  verfällt nicht, zählt nicht zur Obergrenze und gilt auf bis zu GERAETE_MAX Browsern. Ein weiterer kommt mit einem Code
  dazu (EINLADUNG_S lang gültig, einmal; als Link oder QR-Code), vom Admin oder von einem Gerät des Kontos selbst.
- Jeder Browser merkt sich für sich, ob er den eigenen oder den fremden Stand ansieht.
- Konten sichert der Server täglich (seit 0.99.77, app/kontensicherung.py), der Admin holt sie zurück. Stände von Gästen ohne
  Konto stehen in keiner Sicherung; mitnehmen kann seinen Stand jeder selbst (Export, Einlesen), und der Admin kann jeden herunterladen.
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

from . import db, fehler, kontensicherung, store, zugang

# {"staende": [{"id", "name" (nur Konten), "seit", "zuletzt", "geraete": [{"summe", "sicht", "zuletzt"}]}]}; Tage als JJJJ-MM-TT
DATEI = "gaeste.json"
ORDNER = "gaeste"
COOKIE = "pokedex_stand"
VORGABE, GRENZE = 10, 100             # Einstellung „gaststaende“: Vorgabe und größter Wert
TAGE, TAGE_WENIG, WENIG = 30, 1, 3
GERAETE_MAX = 10                      # Browser je Konto; ein weiterer verdrängt den am längsten unbenutzten
EINLADUNG_S, EINLADUNGEN = 86400, 50  # so lange gilt ein Code, so viele zugleich
EIGEN, FREMD = "eigen", "fremd"

# sicht: was dieser Browser gerade ansieht, den eigenen oder den fremden Stand; summe: Prüfsumme seiner Kennung; name: "" ohne Konto
Stand = namedtuple("Stand", "id pfad sicht summe name")

_lock = threading.RLock()
_geraeumt = {"tag": "", "dir": ""}
_einladung = {}                       # {Code: (Stand, gültig bis)}; nur im Speicher, nach einem Neustart gilt keiner mehr


def _jetzt():
    return time.time()


def _heute():
    return datetime.fromtimestamp(_jetzt(), timezone.utc).date().isoformat()


def _summe(kennung):
    return hashlib.sha256(kennung.encode("utf-8")).hexdigest()


def _pfad(sid):
    return os.path.join(store.DATA_DIR, ORDNER, f"{sid}.db")


def _lesen():
    out = []
    for x in store.load_json(DATEI, {}).get("staende") or []:
        if isinstance(x, dict) and re.fullmatch(r"[0-9a-f]{8}", str(x.get("id"))):
            if x.get("summe"):                          # 0.99.74: ein Browser je Stand, seine Angaben standen am Stand
                x["geraete"] = [{"summe": x.pop("summe"), "sicht": x.pop("sicht", EIGEN), "zuletzt": x["zuletzt"]}]
            x["geraete"] = [g for g in x.get("geraete") or [] if g.get("summe")]
            out.append(x)
    return out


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
    """Der letzte Tag, an dem es den Stand ohne weiteren Besuch noch gibt; "" bei einem Konto, das bleibt. n: eintraege; nicht
    lesbar (None) zählt nicht als fast leer, sonst ginge ein Stand wegen einer Störung früher verloren."""
    if x.get("name"):
        return ""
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
        bleibt = [x for x in xs if os.path.isfile(_pfad(x["id"])) and (x.get("name") or _bis(x, eintraege(x["id"])) >= heute)]
        if len(bleibt) != len(xs):
            _schreiben(bleibt)
        ordner = os.path.join(store.DATA_DIR, ORDNER)
        gelten = {x["id"] for x in bleibt}
        weg = {f.split(".")[0] for f in (os.listdir(ordner) if os.path.isdir(ordner) else []) if re.fullmatch(r"[0-9a-f]{8}\.db(-journal)?", f)} - gelten
        for sid in weg:
            _loeschen(sid)
        return len(weg)


def taeglich():
    """Konten sichern und aufraeumen, aber höchstens einmal am Tag (der Zeitplan fragt jede Minute)."""
    stand = {"tag": _heute(), "dir": store.DATA_DIR}
    if _geraeumt != stand:
        with _lock:
            kontensicherung.taeglich({x["id"]: (x["name"], _pfad(x["id"])) for x in _lesen() if x.get("name")}, stand["tag"])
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


def _setzen(kennung, dauer=TAGE * 86400):
    return f"{COOKIE}={kennung}; Path=/; Max-Age={dauer}; HttpOnly; SameSite=Strict"


def _eintrag(xs, kennung):
    """(Stand, Gerät) zu dieser Kennung oder (None, None)."""
    summe = _summe(kennung) if kennung else ""
    return next(((x, g) for x in xs for g in x["geraete"] if hmac.compare_digest(str(g["summe"]), summe)), (None, None))


def _stand(x, g):
    return Stand(x["id"], _pfad(x["id"]), EIGEN if g.get("sicht") != FREMD else FREMD, g["summe"], x.get("name") or "")


def _koppeln(x):
    """Diesen Browser an den Stand x hängen: (Stand, Set-Cookie). Die Kennung geht nur als Cookie hinaus."""
    kennung = secrets.token_urlsafe(32)
    g = {"summe": _summe(kennung), "sicht": EIGEN, "zuletzt": _heute()}
    x["geraete"] = sorted(x["geraete"], key=lambda g: g["zuletzt"])[-(GERAETE_MAX - 1):] + [g]
    x["zuletzt"] = _heute()
    return _stand(x, g), _setzen(kennung, zugang.JAHR_S if x.get("name") else TAGE * 86400)


def finde(cookie_kopf):
    """Der Stand dieses Browsers: (Stand oder None, Set-Cookie oder None). Der erste Besuch eines Tages verlängert."""
    kennung = _kennung(cookie_kopf)
    x, g = _eintrag(_lesen(), kennung) if kennung else (None, None)
    if not x or not (x.get("name") or hoechstens()) or not os.path.isfile(_pfad(x["id"])):
        return None, None
    if g.get("zuletzt") == _heute():
        return _stand(x, g), None
    with _lock:
        xs = _lesen()
        x, g = _eintrag(xs, kennung)
        if not x:                                       # gerade eben weggefallen
            return None, None
        x["zuletzt"] = g["zuletzt"] = _heute()
        try:
            _schreiben(xs)
        except OSError as e:                            # Platte voll: ansehen geht trotzdem
            fehler.melden(e, "Besuch eines Gastes merken", "server")
    return _stand(x, g), _setzen(kennung, zugang.JAHR_S if x.get("name") else TAGE * 86400)


def sicht(b):
    """Für die Oberfläche eines Gastes: ob es eigene Stände gibt, ob er einen hat, was er ansieht und bis wann der seine bleibt."""
    out = {"moeglich": hoechstens() > 0, "eigen": bool(b), "sicht": b.sicht if b else FREMD}
    x = next((x for x in _lesen() if b and x["id"] == b.id), None)
    if x:
        n = eintraege(b.id)
        out.update(name=b.name, seit=x["seit"], bis=_bis(x, n), eintraege=n or 0, geraete=len(x["geraete"]), tage=TAGE, wenig=WENIG)
    return out


def uebersicht():
    """Für die Einstellungen des Admins: alle Konten nach Namen, dann die Stände der Gäste, zuletzt besuchte zuerst.
    eintraege None: nicht lesbar."""
    xs = [x for x in _lesen() if os.path.isfile(_pfad(x["id"]))]
    xs = sorted((x for x in xs if x.get("name")), key=lambda x: x["name"].casefold()) + sorted(
        (x for x in xs if not x.get("name")), key=lambda x: x["zuletzt"], reverse=True)
    zeilen = []
    for x in xs:
        n = eintraege(x["id"])
        zeilen.append({"id": x["id"], "name": x.get("name") or "", "seit": x["seit"], "zuletzt": x["zuletzt"], "bis": _bis(x, n), "eintraege": n,
                       "bytes": os.path.getsize(_pfad(x["id"])), "geraete": len(x["geraete"])})
    gibt = {x["id"] for x in xs}
    return {"hoechstens": hoechstens(), "grenze": GRENZE, "tage": TAGE, "staende": zeilen,
            "sicherungen": [dict(s, geloescht=s["id"] not in gibt) for s in kontensicherung.uebersicht()]}


def pfad(sid):
    """Die Datei eines Stands, für den Admin zum Herunterladen; None, wenn es ihn nicht gibt."""
    return next((_pfad(x["id"]) for x in _lesen() if x["id"] == sid and os.path.isfile(_pfad(sid))), None)


def _anlegen(name=""):
    x = {"id": secrets.token_hex(4), "seit": _heute(), "zuletzt": _heute(), "geraete": []}
    if name:
        x["name"] = name
    os.makedirs(os.path.join(store.DATA_DIR, ORDNER), exist_ok=True)
    db.migrate(_pfad(x["id"]))
    return x


def _anfangen():
    """Einen leeren Stand anlegen; ist kein Platz, geht der am längsten unbenutzte."""
    n, heute = hoechstens(), _heute()
    if not n:
        raise ValueError("Eigene Stände sind hier ausgeschaltet.")
    aufraeumen()
    xs = _lesen()
    while len(gaeste := [x for x in xs if not x.get("name")]) >= n:
        alt = min(gaeste, key=lambda x: x["zuletzt"])
        if alt["zuletzt"] >= heute:
            raise ValueError(f"Zurzeit sind alle {n} Plätze für eigene Stände belegt. Morgen lohnt sich ein neuer Versuch.")
        xs.remove(alt)
        _loeschen(alt["id"])
    x = _anlegen()
    b, kopf = _koppeln(x)
    _schreiben(xs + [x])
    return b, kopf


def _einladen(sid):
    """Ein Code, mit dem ein weiterer Browser diesen Stand bekommt."""
    t = _jetzt()
    for c in [c for c, (_, bis) in _einladung.items() if bis < t] + list(_einladung)[:max(0, len(_einladung) - EINLADUNGEN + 1)]:
        _einladung.pop(c, None)
    code = zugang.code_neu()
    _einladung[code] = (sid, t + EINLADUNG_S)
    return {"code": zugang.lesbar(code), "stunden": EINLADUNG_S // 3600}


def _nehmen(code):
    sid, bis = _einladung.pop(code, ("", 0))
    return sid if bis >= _jetzt() and pfad(sid) else None


def _einloesen(code, b, adresse):
    """Der Browser bekommt den Stand der Einladung. Hatte er schon einen, hängt er danach nicht mehr daran; der alte bleibt bis zu
    seinem Verfall liegen, falls es ein Versehen war."""
    sid = zugang.pruefen(code, adresse, _nehmen)
    xs = _lesen()
    for x in xs:
        x["geraete"] = [g for g in x["geraete"] if not (b and g["summe"] == b.summe)]
    neu, kopf = _koppeln(next(x for x in xs if x["id"] == sid))
    _schreiben(xs)
    return neu, kopf


def _zurueckholen(xs, x, sid, kopie):
    """Ein Konto auf den Inhalt einer Sicherung setzen; ein gelöschtes entsteht neu, seine Geräte brauchen dann eine Einladung.
    Was jetzt darin steht, wird vorher selbst gesichert."""
    s = next((s for s in kontensicherung.uebersicht() if s["id"] == sid), None)
    if not s:
        raise ValueError("Diese Sicherung gibt es nicht mehr.")
    if x and os.path.isfile(_pfad(sid)):
        kontensicherung.sofort(sid, x["name"], _pfad(sid), _jetzt())
    if not x and any(y.get("name", "").casefold() == s["name"].casefold() for y in xs):
        raise ValueError(f"Ein Konto „{s['name']}“ gibt es schon. Benenne es zuerst um.")
    kontensicherung.zurueckholen(sid, kopie, _pfad(sid))
    if not x:
        _schreiben(xs + [{"id": sid, "name": s["name"], "seit": _heute(), "zuletzt": _heute(), "geraete": []}])


def verwalten(body):
    """POST /api/bereich an einem freigeschalteten Gerät: die Liste wie uebersicht, bei einer Einladung dazu code und stunden.
    aktion: anlegen (name), behalten (id, name; auch umbenennen), code (id), loeschen (id), zurueckholen (id, kopie)."""
    was, name = body.get("aktion"), " ".join(str(body.get("name") or "").split())[:40]
    with _lock:
        xs = _lesen()
        x = next((x for x in xs if x["id"] == body.get("id")), None)
        if was in ("anlegen", "behalten"):
            if not name:
                raise ValueError("Ein Konto braucht einen Namen.")
            if any(y.get("name", "").casefold() == name.casefold() for y in xs if y is not x):
                raise ValueError(f"Ein Konto „{name}“ gibt es schon.")
        elif was not in ("code", "loeschen", "zurueckholen"):
            raise ValueError("Unbekannte Aktion.")
        neu = was == "anlegen" or was == "zurueckholen" and not x       # ohne Geräte: gleich eine Einladung dazu
        if was == "zurueckholen":
            sid = str(body.get("id") or "")
            _zurueckholen(xs, x, sid, str(body.get("kopie") or ""))
            return {**uebersicht(), **(_einladen(sid) if neu else {})}
        if was == "anlegen":
            x = _anlegen(name)
            _schreiben(xs + [x])
        elif not x:
            raise ValueError("Diesen Stand gibt es nicht mehr.")
        elif was == "behalten":
            x["name"] = name
            _schreiben(xs)
        elif was == "loeschen":
            if x.get("name"):
                kontensicherung.sofort(x["id"], x["name"], _pfad(x["id"]), _jetzt())
            _schreiben([y for y in xs if y is not x])
            _loeschen(x["id"])
        return {**uebersicht(), **(_einladen(x["id"]) if neu or was == "code" else {})}


def anfrage(body, b, adresse=""):
    """POST /api/bereich eines Gastes: (Antwort wie sicht, Set-Cookie oder None). aktion: anfangen, zeigen (sicht: eigen oder
    fremd), loeschen (nur ohne Konto), einloesen (code), mit Konto auch code und abmelden. b: sein Stand (finde) oder None."""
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
                for g in x["geraete"]:
                    if g["summe"] == b.summe:
                        g["sicht"] = neu
            _schreiben(xs)
            return sicht(b._replace(sicht=neu)), None
        if was == "einloesen":
            b, kopf = _einloesen(body.get("code"), b, adresse)
            return sicht(b), kopf
        if was == "code" and b and b.name:
            return {**sicht(b), **_einladen(b.id)}, None
        if was == "loeschen" and b and b.name:
            raise ValueError("Ein Konto löscht nur ein freigeschaltetes Gerät. Hier geht „abmelden“.")
        if was == "loeschen" and b:
            _schreiben([x for x in _lesen() if x["id"] != b.id])
            _loeschen(b.id)
            return sicht(None), _setzen("", 0)
        if was == "abmelden" and b and b.name:
            xs = _lesen()
            for x in xs:
                x["geraete"] = [g for g in x["geraete"] if g["summe"] != b.summe]
            _schreiben(xs)
            return sicht(None), _setzen("", 0)
    if was in ("code", "abmelden"):
        raise ValueError("Das geht nur mit einem Konto.")
    if was in ("zeigen", "loeschen"):
        raise ValueError("Du hast hier noch keinen eigenen Stand.")
    raise ValueError("Unbekannte Aktion.")
