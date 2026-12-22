"""Konten der Gäste (Gast-Modus, app/zugang.py): Jeder Gast kann einen eigenen Pokédex führen.

- Zuerst sieht ein Gast den Stand des Admins (user.db), nur zum Ansehen. Die erste Änderung lehnt der Server ab, die Oberfläche
  fragt nach (js/bereich.js), und erst „Eigenen anfangen“ mit einem Namen legt ein leeres Konto an. Umschalten zeigt wieder den fremden.
- Ein Konto ist eine Datei derselben Form wie user.db in gaeste/; der Server wählt sie je Anfrage (db.waehle). Welche es
  ist, sagt eine zufällige Kennung im Cookie; hier steht nur ihre Prüfsumme.
- Ein Konto gilt auf bis zu GERAETE_MAX Browsern. Ein weiterer kommt mit einem Code dazu (EINLADUNG_S lang gültig, einmal; als Link oder
  QR-Code), vom Admin oder von einem Gerät des Kontos selbst. Jeder Browser merkt sich für sich, ob er den eigenen oder den fremden
  Stand ansieht.
- Es gibt höchstens so viele Konten, wie die Einstellung „gaststaende“ erlaubt. Ist alles belegt, kommt keines dazu, bis der Admin
  eines löscht oder mehr erlaubt. Nie verdrängt ein neues Konto ein vorhandenes (Entscheidung 22.12.2026), sonst könnte jeder fremde
  Konten hinausdrängen. Von selbst verfällt nur, was ein Gast angefangen hat (Feld „gast“) und höchstens WENIG Einträge hat, darunter
  kein Team, keine Shiny-Jagd und keinen Nuzlocke-Lauf, nach TAGE_WENIG ohne Besuch. Bei 0 fangen Gäste keine an, und ihre vorhandenen ruhen. Je Konto höchstens 1 MB (db.BEREICH_SEITEN).
- Konten sichert der Server täglich (app/kontensicherung.py), dazu vor dem Löschen; der Admin holt sie zurück. Fast leere sind nicht dabei.
- Bis 0.99.84 hatten nur vom Admin angelegte Stände einen Namen; die anderen heißen seitdem „Gast ab12“ (_lesen).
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

# {"staende": [{"id", "name", "gast" (von einem Gast angefangen), "seit", "zuletzt", "geraete": [{"summe", "sicht", "zuletzt"}]}]}; Tage als JJJJ-MM-TT
DATEI = "gaeste.json"
ORDNER = "gaeste"
COOKIE = "pokedex_stand"
VORGABE, GRENZE = 10, 100             # Einstellung „gaststaende“: Vorgabe und größter Wert
TAGE_WENIG, WENIG = 1, 3
GROSS = ("team", "jagd", "nuzlocke")   # ein Eintrag, in dem viel Arbeit stecken kann: Solche Konten verfallen nie
GERAETE_MAX = 10                      # Browser je Konto; ein weiterer verdrängt den am längsten unbenutzten
EINLADUNG_S, EINLADUNGEN = 86400, 50  # so lange gilt ein Code, so viele zugleich
EIGEN, FREMD = "eigen", "fremd"

# sicht: was dieser Browser gerade ansieht, den eigenen oder den fremden Stand; summe: Prüfsumme seiner Kennung; gast: ein Gast hat es angefangen
Stand = namedtuple("Stand", "id pfad sicht summe name gast")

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
            if not x.get("name"):                       # bis 0.99.84 ohne Namen
                x.update(name=f"Gast {x['id'][:4]}", gast=True)
            out.append(x)
    return out


def _schreiben(xs):
    store.save_json(DATEI, {"staende": xs})


def hoechstens():
    """So viele Konten gibt es höchstens; 0: Gäste haben keine."""
    n = store.load_json("settings.json", {}).get("gaststaende", VORGABE)
    return min(GRENZE, max(0, n)) if isinstance(n, int) else VORGABE


def inhalt(sid):
    """{Tabelle: Zeilen} des Kontos (Teams, Marken, Jagden …); None, wenn es sich nicht lesen lässt."""
    con = None
    try:
        con = sqlite3.connect(f"file:{_pfad(sid)}?mode=ro", uri=True, timeout=5)
        namen = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        return {n: con.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in namen}
    except sqlite3.Error as e:
        fehler.melden(e)
        return None
    finally:
        if con:
            con.close()


def _wenig(x, n):
    """Von einem Gast angefangen und fast leer, also höchstens WENIG Einträge und nichts aus GROSS? n: inhalt; nicht lesbar (None)
    zählt nicht als fast leer, sonst ginge ein Konto wegen einer Störung verloren."""
    return bool(x.get("gast")) and n is not None and sum(n.values()) <= WENIG and not any(n.get(t) for t in GROSS)


def _bis(x, n):
    """Der letzte Tag, an dem es ein fast leeres Konto ohne weiteren Besuch noch gibt; "" bei allen anderen, die bleiben."""
    return (date.fromisoformat(x["zuletzt"]) + timedelta(days=TAGE_WENIG)).isoformat() if _wenig(x, n) else ""


def _loeschen(sid):
    for ende in ("", "-journal"):
        try:
            os.remove(_pfad(sid) + ende)
        except FileNotFoundError:
            pass


def aufraeumen():
    """Verfallene Konten löschen, dazu Dateien ohne Eintrag und Einträge ohne Datei. Gibt die Zahl der gelöschten zurück."""
    with _lock:
        xs, heute = _lesen(), _heute()
        bleibt = [x for x in xs if os.path.isfile(_pfad(x["id"])) and (_bis(x, inhalt(x["id"])) or heute) >= heute]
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
            kontensicherung.taeglich({x["id"]: (x["name"], _pfad(x["id"])) for x in _lesen() if not _wenig(x, inhalt(x["id"]))}, stand["tag"])
        aufraeumen()
        _geraeumt.update(stand)


def nachziehen():
    """Beim Start: Tabellen und Spalten, die eine neue Version braucht, auch in den Konten anlegen."""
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


def _setzen(kennung, dauer=zugang.JAHR_S):
    return f"{COOKIE}={kennung}; Path=/; Max-Age={dauer}; HttpOnly; SameSite=Strict"


def _eintrag(xs, kennung):
    """(Stand, Gerät) zu dieser Kennung oder (None, None)."""
    summe = _summe(kennung) if kennung else ""
    return next(((x, g) for x in xs for g in x["geraete"] if hmac.compare_digest(str(g["summe"]), summe)), (None, None))


def _stand(x, g):
    return Stand(x["id"], _pfad(x["id"]), EIGEN if g.get("sicht") != FREMD else FREMD, g["summe"], x["name"], bool(x.get("gast")))


def _koppeln(x):
    """Diesen Browser an den Stand x hängen: (Stand, Set-Cookie). Die Kennung geht nur als Cookie hinaus."""
    kennung = secrets.token_urlsafe(32)
    g = {"summe": _summe(kennung), "sicht": EIGEN, "zuletzt": _heute()}
    x["geraete"] = sorted(x["geraete"], key=lambda g: g["zuletzt"])[-(GERAETE_MAX - 1):] + [g]
    x["zuletzt"] = _heute()
    return _stand(x, g), _setzen(kennung)


def finde(cookie_kopf):
    """Der Stand dieses Browsers: (Stand oder None, Set-Cookie oder None). Der erste Besuch eines Tages verlängert."""
    kennung = _kennung(cookie_kopf)
    x, g = _eintrag(_lesen(), kennung) if kennung else (None, None)
    if not x or (x.get("gast") and not hoechstens()) or not os.path.isfile(_pfad(x["id"])):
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
    return _stand(x, g), _setzen(kennung)


def sicht(b):
    """Für die Oberfläche eines Gastes: ob er ein Konto anfangen kann, ob alle Plätze belegt sind, ob er
    eines hat und was er ansieht. bis: nur bei einem fast leeren. selbst: Er hat es angefangen und darf es löschen
    (nicht „gast“, das heißt in Antworten: als Gast abgelehnt)."""
    n = hoechstens()
    out = {"moeglich": n > 0, "voll": not b and 0 < n <= len(_lesen()), "eigen": bool(b), "sicht": b.sicht if b else FREMD}
    x = next((x for x in _lesen() if b and x["id"] == b.id), None)
    if x:
        n = inhalt(b.id)
        out.update(name=b.name, selbst=b.gast, seit=x["seit"], bis=_bis(x, n), eintraege=sum((n or {}).values()), geraete=len(x["geraete"]), wenig=WENIG)
    return out


def uebersicht():
    """Für die Einstellungen des Admins: alle Konten nach Namen. eintraege None: nicht lesbar."""
    xs = sorted((x for x in _lesen() if os.path.isfile(_pfad(x["id"]))), key=lambda x: x["name"].casefold())
    zeilen = []
    for x in xs:
        n = inhalt(x["id"])
        zeilen.append({"id": x["id"], "name": x["name"], "gast": bool(x.get("gast")), "seit": x["seit"], "zuletzt": x["zuletzt"], "bis": _bis(x, n), "eintraege": None if n is None else sum(n.values()),
                       "bytes": os.path.getsize(_pfad(x["id"])), "geraete": len(x["geraete"])})
    gibt = {x["id"] for x in xs}
    return {"hoechstens": hoechstens(), "grenze": GRENZE, "wenig": WENIG, "staende": zeilen,
            "sicherungen": [dict(s, geloescht=s["id"] not in gibt) for s in kontensicherung.uebersicht()]}


def pfad(sid):
    """Die Datei eines Stands, für den Admin zum Herunterladen; None, wenn es ihn nicht gibt."""
    return next((_pfad(x["id"]) for x in _lesen() if x["id"] == sid and os.path.isfile(_pfad(sid))), None)


def _name(body, xs, x=None):
    """Der Name aus der Anfrage; ValueError, wenn er fehlt oder ein anderes Konto als x schon so heißt."""
    name = " ".join(str(body.get("name") or "").split())[:40]
    if not name:
        raise ValueError("Ein Konto braucht einen Namen.")
    if any(y["name"].casefold() == name.casefold() for y in xs if y is not x):
        raise ValueError(f"Ein Konto „{name}“ gibt es schon.")
    return name


def _sichern(x):
    """Eine Kopie, bevor das Konto verschwindet; ein fast leeres braucht keine."""
    if not _wenig(x, inhalt(x["id"])):
        kontensicherung.sofort(x["id"], x["name"], _pfad(x["id"]), _jetzt())


def _anlegen(name, gast=False):
    x = {"id": secrets.token_hex(4), "name": name, "seit": _heute(), "zuletzt": _heute(), "geraete": []}
    if gast:
        x["gast"] = True
    os.makedirs(os.path.join(store.DATA_DIR, ORDNER), exist_ok=True)
    db.migrate(_pfad(x["id"]))
    return x


def _anfangen(body):
    """Ein Gast fängt ein leeres Konto an."""
    if not hoechstens():
        raise ValueError("Eigene Konten sind hier ausgeschaltet.")
    aufraeumen()
    xs = _lesen()
    name = _name(body, xs)
    if len(xs) >= hoechstens():
        raise ValueError("Alle Plätze für Konten sind belegt. Wer diesen Pokédex betreibt, kann Platz schaffen.")
    x = _anlegen(name, gast=True)
    b, kopf = _koppeln(x)
    _schreiben(xs + [x])
    return b, kopf


def _einladen(sid):
    """Ein Code, mit dem ein weiterer Browser dieses Konto bekommt."""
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
    """Der Browser bekommt das Konto der Einladung. Hatte er schon eines, ist er dort danach abgemeldet; es bleibt liegen, falls es
    ein Versehen war."""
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
    if not x and any(y["name"].casefold() == s["name"].casefold() for y in xs):
        raise ValueError(f"Ein Konto „{s['name']}“ gibt es schon. Benenne es zuerst um.")
    kontensicherung.zurueckholen(sid, kopie, _pfad(sid))
    if not x:
        _schreiben(xs + [{"id": sid, "name": s["name"], "seit": _heute(), "zuletzt": _heute(), "geraete": []}])


def verwalten(body):
    """POST /api/bereich an einem freigeschalteten Gerät: die Liste wie uebersicht, bei einer Einladung dazu code und stunden.
    aktion: anlegen (name), umbenennen (id, name), code (id), loeschen (id), zurueckholen (id, kopie)."""
    was = body.get("aktion")
    with _lock:
        xs = _lesen()
        x = next((x for x in xs if x["id"] == body.get("id")), None)
        if was not in ("anlegen", "umbenennen", "code", "loeschen", "zurueckholen"):
            raise ValueError("Unbekannte Aktion.")
        neu = was == "anlegen" or was == "zurueckholen" and not x       # ohne Geräte: gleich eine Einladung dazu
        if was == "zurueckholen":
            sid = str(body.get("id") or "")
            _zurueckholen(xs, x, sid, str(body.get("kopie") or ""))
            return {**uebersicht(), **(_einladen(sid) if neu else {})}
        if was == "anlegen":
            name = _name(body, xs)
            if 0 < hoechstens() <= len(xs):             # bei 0 legt nur noch der Admin welche an, dann ohne Grenze
                raise ValueError(f"Alle {hoechstens()} Plätze sind belegt. Lösche ein Konto oder erlaube mehr.")
            x = _anlegen(name)
            _schreiben(xs + [x])
        elif not x:
            raise ValueError("Dieses Konto gibt es nicht mehr.")
        elif was == "umbenennen":
            x["name"] = _name(body, xs, x)
            _schreiben(xs)
        elif was == "loeschen":
            _sichern(x)
            _schreiben([y for y in xs if y is not x])
            _loeschen(x["id"])
        return {**uebersicht(), **(_einladen(x["id"]) if neu or was == "code" else {})}


def anfrage(body, b, adresse=""):
    """POST /api/bereich eines Gastes: (Antwort wie sicht, Set-Cookie oder None). aktion: anfangen (name; mit Konto wie
    zeigen), zeigen (sicht: eigen oder fremd), einloesen (code), code, abmelden, loeschen (nur ein selbst angefangenes). b: sein Konto
    (finde) oder None."""
    was = body.get("aktion")
    with _lock:
        if was == "anfangen" and not b:
            b, kopf = _anfangen(body)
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
        if was == "code" and b:
            return {**sicht(b), **_einladen(b.id)}, None
        if was == "loeschen" and b and not b.gast:
            raise ValueError("Dieses Konto löscht nur ein freigeschaltetes Gerät. Hier geht „abmelden“.")
        if was == "loeschen" and b:
            xs = _lesen()
            for x in xs:
                if x["id"] == b.id:
                    _sichern(x)
            _schreiben([x for x in xs if x["id"] != b.id])
            _loeschen(b.id)
            return sicht(None), _setzen("", 0)
        if was == "abmelden" and b:
            xs = _lesen()
            for x in xs:
                x["geraete"] = [g for g in x["geraete"] if g["summe"] != b.summe]
            _schreiben(xs)
            return sicht(None), _setzen("", 0)
    if was in ("zeigen", "loeschen", "code", "abmelden"):
        raise ValueError("Du hast hier noch kein Konto.")
    raise ValueError("Unbekannte Aktion.")
