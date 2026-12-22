"""Baustein „Zugang“, Stand 3 (22.12.2026): Gast-Modus. Wer im Heimnetz darf ändern, wer nur ansehen?

Dieselbe Datei liegt im Pokédex, im eShopKompass und im VR-Navigator (Gegenstück: static/js/zugang.js). Wer sie ändert,
erhöht den Stand und zieht die anderen nach. Sie braucht nur `store.load_json`/`store.save_json` und `einrichten`.

- Aus (Vorgabe): jeder Browser darf alles, wie vor dem Gast-Modus.
- An: ändern dürfen nur freigeschaltete Geräte (ein Browser je Eintrag). Alle anderen sind Gäste; welche Wege ihnen offen
  stehen, entscheidet der Server des Tools (was dort nicht genannt ist, ist gesperrt).
- Einschalten und das erste Gerät: mit dem Startcode, den der Dienst bei jedem Start ins Protokoll des Containers schreibt.
  Er gilt einmal, höchstens bis zum nächsten Start. Sind alle Geräte verloren, hilft ein Neustart des Containers.
- Weitere Geräte: ein freigeschaltetes Gerät zeigt einen Kurzcode (KURZ_S lang gültig, einmal), am neuen eingetippt oder seit
  Stand 2 als Link oder QR-Code geöffnet. Der Code steht im Link hinter #: Den Teil schickt der Browser nie an einen Server.
- Der Browser bekommt eine zufällige Kennung als Cookie (HttpOnly, SameSite=Strict); hier steht nur ihre Prüfsumme. Jeder
  Besuch verlängert um ein Jahr. Codes stehen nur im Speicher. Falsche Codes: nach VERSUCHE Fehlern ruht die Adresse.
- Ist die Liste der Geräte beschädigt (seit Stand 3): im Zweifel gesperrt. Der Gast-Modus ist dann an, ohne ein Gerät; hinein
  geht es wieder mit dem Startcode.
"""
import hashlib
import hmac
import os
import re
import secrets
import sys
import threading
import time
from collections import namedtuple
from datetime import datetime, timezone

from . import store

DATEI = "zugang.json"                 # {"an": bool, "geraete": [{"id", "name", "summe", "seit", "zuletzt"}]}
ZEICHEN = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"        # ohne I, O, 0 und 1: am anderen Gerät abzutippen
LANG = 8                              # Zeichen je Code: 32^8, rund eine Billion Möglichkeiten
KURZ_S = 600
JAHR_S = 365 * 86400
VERSUCHE, SPERRE_S = 5, 600           # so viele falsche Codes je Adresse, dann so lange Pause
GERAETE_MAX = 20

Wer = namedtuple("Wer", "an admin geraet kopf")
# an: Gast-Modus eingeschaltet; admin: darf alles; geraet: Kennung des freigeschalteten Geräts oder ""; kopf: Set-Cookie oder None

_lock = threading.RLock()
_app = {"name": "", "cookie": ""}
_start = {"code": ""}
_kurz = {}                            # {Code: gültig bis}
_falsch = {}                          # {Adresse: [Zeiten falscher Codes]}
_intern = secrets.token_urlsafe(32)   # der Dienst fragt sich selbst (Leistungstest); gilt nur in diesem Prozess


def einrichten(name, cookie):
    """Einmal beim Laden des Servers. Der Cookie heißt in jedem Tool anders: Cookies gelten je Hostname, nicht je Port."""
    _app.update(name=name, cookie=cookie)


def _jetzt():
    return time.time()


def _iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds")


def _summe(kennung):
    return hashlib.sha256(kennung.encode("utf-8")).hexdigest()


def _spur():
    """Gab es die Liste der Geräte schon? Eine beschädigte legt store daneben ab (….kaputt-…)."""
    try:
        return any(n.startswith(DATEI) and not n.endswith(".tmp") for n in os.listdir(store.DATA_DIR))
    except FileNotFoundError:
        return False


def _lesen():
    with _lock:                                         # sonst sähe ein zweiter Leser kurz gar keine Datei, also „aus“
        d = store.load_json(DATEI, {})
        if not isinstance(d.get("an"), bool) and _spur():
            d = {"an": True, "geraete": []}
            try:
                store.save_json(DATEI, d)
                print("Gast-Modus: Liste der Geräte beschädigt, deshalb gesperrt; wieder hinein geht es mit dem Startcode", file=sys.stderr, flush=True)
            except OSError:                             # Platte voll: gesperrt bleibt es trotzdem, _spur findet die alte Datei
                pass
    return {"an": bool(d.get("an")), "geraete": [g for g in d.get("geraete") or [] if isinstance(g, dict) and g.get("summe")]}


def code_neu():
    return "".join(secrets.choice(ZEICHEN) for _ in range(LANG))


def lesbar(code):
    return f"{code[:4]}-{code[4:]}"


def startcode():
    """Neuer Startcode für diesen Lauf des Dienstes; der alte gilt nicht mehr."""
    with _lock:
        _start["code"] = code_neu()
        return lesbar(_start["code"])


def start_text():
    """Die Zeile für das Protokoll des Containers."""
    return f"Gast-Modus: Startcode {startcode()} (gilt einmal, bis zum nächsten Start; Einstellungen, Kasten „Gast-Modus“)"


def _cookie(kopf):
    for teil in (kopf or "").split(";"):
        name, _, wert = teil.strip().partition("=")
        if name == _app["cookie"]:
            return wert.strip()
    return ""


def _setzen(kennung, dauer=JAHR_S):
    return f"{_app['cookie']}={kennung}; Path=/; Max-Age={dauer}; HttpOnly; SameSite=Strict"


def intern_kopf():
    """Kopfzeile, mit der sich der Dienst selbst fragt (über 127.0.0.1)."""
    return {"Cookie": f"{_app['cookie']}={_intern}"}


def _geraet(d, kennung):
    if not kennung:
        return None
    summe = _summe(kennung)
    return next((g for g in d["geraete"] if hmac.compare_digest(str(g["summe"]), summe)), None)


def wer(cookie_kopf):
    """Wer fragt? Der erste Besuch eines Tages merkt sich die Zeit und verlängert den Cookie (kopf)."""
    kennung = _cookie(cookie_kopf)
    if kennung and hmac.compare_digest(kennung.encode("utf-8"), _intern.encode("utf-8")):
        return Wer(_lesen()["an"], True, "", None)
    d = _lesen()
    g = _geraet(d, kennung)
    if not g:
        return Wer(d["an"], not d["an"], "", None)
    kopf, heute = None, _iso(_jetzt())
    if str(g.get("zuletzt"))[:10] != heute[:10]:
        with _lock:
            d = _lesen()
            g = _geraet(d, kennung)
            if not g:                                   # gerade eben entfernt
                return Wer(d["an"], not d["an"], "", None)
            g["zuletzt"] = heute
            try:
                store.save_json(DATEI, d)
            except OSError as e:                        # Platte voll: das Gerät bleibt freigeschaltet, nur der Tag fehlt
                print(f"Gast-Modus: letzter Besuch nicht gespeichert ({e})", file=sys.stderr, flush=True)
        kopf = _setzen(kennung)
    return Wer(d["an"], True, g["id"], kopf)


def kurz(w):
    """Der Stand für die Oberfläche in jeder ersten Antwort."""
    return {"an": w.an, "admin": w.admin}


def sicht(w):
    """Der Stand für den Kasten „Gast-Modus“. Die Liste der Geräte sieht nur ein freigeschaltetes Gerät."""
    out = {**kurz(w), "app": _app["name"], "geraet": w.geraet}
    if w.geraet:
        out["geraete"] = [{k: g.get(k, "") for k in ("id", "name", "seit", "zuletzt")} for g in _lesen()["geraete"]]
    return out


def pruefen(eingabe, adresse, nehmen):
    """Passt der Code? nehmen(code) verbraucht ihn und gibt zurück, wofür er gilt, oder None. Falsche Codes zählen je Adresse,
    auch über mehrere Arten von Codes hinweg (der Pokédex prüft hier auch seine Einladungen, app/bereich.py)."""
    code = re.sub(r"[^A-Z0-9]", "", str(eingabe or "").upper())
    if not code:
        raise ValueError("Bitte den Code eingeben.")
    with _lock:
        t = _jetzt()
        for a in [a for a, zeiten in _falsch.items() if t - zeiten[-1] > SPERRE_S]:
            del _falsch[a]
        fehler = [x for x in _falsch.get(adresse, []) if t - x <= SPERRE_S]
        if len(fehler) >= VERSUCHE:
            raise ValueError(f"Zu viele falsche Codes. In {SPERRE_S // 60} Minuten geht es wieder.")
        wofuer = nehmen(code)
        if wofuer is None:
            _falsch[adresse] = fehler + [t]
            raise ValueError("Der Code stimmt nicht oder ist abgelaufen.")
        _falsch.pop(adresse, None)
        return wofuer


def _nehmen(code):
    """Startcode oder Kurzcode: schaltet ein Gerät frei."""
    if _start["code"] and hmac.compare_digest(code, _start["code"]):
        _start["code"] = ""
        return "start"
    return "kurz" if _kurz.pop(code, 0) >= _jetzt() else None


def _neu(d, name):
    """Dieses Gerät eintragen; die Kennung geht nur als Cookie hinaus."""
    if len(d["geraete"]) >= GERAETE_MAX:
        raise ValueError(f"Höchstens {GERAETE_MAX} Geräte. Bitte zuerst eines entfernen.")
    kennung, t = secrets.token_urlsafe(32), _iso(_jetzt())
    g = {"id": secrets.token_hex(4), "name": " ".join(str(name or "").split())[:40] or "Gerät", "summe": _summe(kennung), "seit": t, "zuletzt": t}
    d["geraete"].append(g)
    return g["id"], _setzen(kennung)


def anfrage(body, w, adresse):
    """Der eine schreibende Weg (POST /api/zugang): (Antwort, Set-Cookie oder None). Er prüft selbst, wer darf; ein Gast
    kann nur mit Code etwas erreichen. Falsches: ValueError mit Text für die Oberfläche."""
    was = body.get("aktion")
    with _lock:
        d = _lesen()
        if was in ("einschalten", "freischalten"):
            if was == "freischalten" and not d["an"]:
                raise ValueError("Der Gast-Modus ist aus, jedes Gerät darf ändern.")
            geraet, kopf = w.geraet, None
            if not geraet:
                if len(d["geraete"]) >= GERAETE_MAX:    # vor dem Prüfen: sonst wäre der Code verbraucht
                    raise ValueError(f"Höchstens {GERAETE_MAX} Geräte. Bitte zuerst eines entfernen.")
                pruefen(body.get("code"), adresse, _nehmen)
                geraet, kopf = _neu(d, body.get("name"))
            d["an"] = True
            store.save_json(DATEI, d)
            return sicht(Wer(True, True, geraet, None)), kopf
        if not w.geraet:
            raise ValueError("Das geht nur an einem freigeschalteten Gerät.")
        if was == "code":
            t = _jetzt()
            for c in [c for c, bis in _kurz.items() if bis < t]:
                del _kurz[c]
            while len(_kurz) >= 5:                      # ältester zuerst
                del _kurz[next(iter(_kurz))]
            code = code_neu()
            _kurz[code] = t + KURZ_S
            return {"code": lesbar(code), "minuten": KURZ_S // 60}, None
        if was == "ausschalten":
            d["an"] = False
            _kurz.clear()
            store.save_json(DATEI, d)
            return sicht(Wer(False, True, w.geraet, None)), None
        if was == "entfernen":
            weg = str(body.get("id") or "")
            if weg not in [g["id"] for g in d["geraete"]]:
                raise ValueError("Dieses Gerät gibt es nicht mehr.")
            d["geraete"] = [g for g in d["geraete"] if g["id"] != weg]
            store.save_json(DATEI, d)
            if weg == w.geraet:
                return sicht(Wer(d["an"], not d["an"], "", None)), _setzen("", 0)
            return sicht(w), None
    raise ValueError("Unbekannte Aktion.")
