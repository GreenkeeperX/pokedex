"""Baustein „Zugang“, Stand 10 (23.12.2026): Gast-Modus. Wer im Heimnetz darf ändern, wer nur ansehen?

Dieselbe Datei liegt im Pokédex, im eShopKompass und im VR-Navigator (Gegenstücke: static/js/zugang.js und anmelden.html). Wer sie ändert,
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
- Gast-Ansicht (seit Stand 9): Ein freigeschaltetes Gerät sieht das Tool auf Wunsch wie ein Gast. Ein zweiter Cookie des Browsers (je Tool,
  bis er geschlossen wird) sagt das an; `wer` antwortet dann wie bei einem Gast, der Server schickt und erlaubt also wirklich nur das. Nur
  das Beenden (Aktion `ansicht`) und die Reihe durch die Tools (`anmelden`) gehen weiter. An der Liste der Geräte ändert sich nichts.

Gemeinsame Geräteliste (Stand 4, freiwillig): Ist in den Containern derselbe Ordner unter /geraete eingehängt, führen alle Tools
darin eine Liste, `geraete.json`. Geräte und Kurzcodes gelten dann überall; die eigene zugang.json ist nur noch eine
Kopie für den Fall, dass der Ordner wegfällt. Ohne den Ordner ist alles wie in Stand 3.
- An und Aus gelten je Tool (Stand 5, `tools`: wahr, falsch oder null = dort noch nie geschaltet). Wer noch nie geschaltet hat, geht mit
  an, sobald der Gast-Modus irgendwo angeht: im Zweifel geschützt. Ein freigeschaltetes Gerät schaltet auch die anderen Tools. Das
  Feld `an` sagt nur noch „irgendwo an“; danach richtet sich ein Tool mit Stand 4.
- Ein Browser schickt einen Cookie nur an den Namen, von dem er kommt. Deshalb hat ein Gerät je Name (auch je IP-Adresse) einen
  eigenen Schlüssel (`weitere`). Die Seite /anmelden führt den Browser dafür einmal der Reihe nach durch die Tools. Mit geht eine
  Karte: zufällig, KARTE_S lang gültig, je Adresse einmal, hinter # in der Adresse.
- Als Ziel gilt nur eine Adresse, unter der ein freigeschaltetes Gerät schon war (`adressen`). Eine neue Adresse trägt sich als Bitte ein;
  ein schon freigeschalteter Browser bestätigt sie von Hand.
- Ob unter einer Adresse gerade jemand antwortet, fragt der Browser selbst. Von einer https-Seite aus darf er http-Adressen nicht
  fragen (IP-Adressen am Reverse-Proxy vorbei); das übernimmt dann der Dienst (Stand 7), nur für Adressen aus der Liste.
- Karten, Bitten und Kurzcodes stehen in `karten.json`, nur als Prüfsummen. Geschrieben wird unter einer Sperre über alle Container.
"""
try:
    import fcntl
except ImportError:                   # Windows (nur Entwicklung): dort gibt es keinen gemeinsamen Ordner
    fcntl = None
import hashlib
import hmac
import http.client
import os
import re
import secrets
import sys
import threading
import time
from collections import namedtuple
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import urlsplit

from . import store

DATEI = "zugang.json"                 # {"an": bool, "geraete": [{"id", "name", "summe", "seit", "zuletzt"}]}
ZEICHEN = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"        # ohne I, O, 0 und 1: am anderen Gerät abzutippen
LANG = 8                              # Zeichen je Code: 32^8, rund eine Billion Möglichkeiten
KURZ_S = 600
JAHR_S = 365 * 86400
VERSUCHE, SPERRE_S = 5, 600           # so viele falsche Codes je Adresse, dann so lange Pause
GERAETE_MAX = 20
ORDNER = "/geraete"                   # gemeinsame Geräteliste: hier eingehängt (GERAETE_DIR setzt einen anderen Ort)
LISTE, KARTEN = "geraete.json", "karten.json"
GEMEINSAM = "tools_geraet"            # Name des Cookies mit gemeinsamer Liste: unter einer IP-Adresse gilt er für alle Tools
KARTE_S, BITTE_S = 180, 300
WACH_S = 3                            # so lange darf eine Adresse auf sich warten lassen
BITTEN_MAX = 20
ADRESSE_S = 400 * 86400               # so lange nicht mehr besucht: die Adresse fällt weg

Wer = namedtuple("Wer", "an admin geraet kopf summe probe", defaults=("", ""))
# an: Gast-Modus eingeschaltet; admin: darf alles; geraet: Kennung des freigeschalteten Geräts oder ""; kopf: Set-Cookie oder None;
# summe: Prüfsumme des Schlüssels, mit dem dieses Gerät fragt; probe: Kennung des Geräts, das gerade die Gast-Ansicht nutzt (admin ist
# dann falsch und geraet leer, wie bei einem Gast)

_lock = threading.RLock()
_app = {"name": "", "cookie": ""}
_start = {"code": ""}
_kurz = {}                            # {Code: gültig bis}
_falsch = {}                          # {Adresse: [Zeiten falscher Codes]}
_gem = {"ordner": "", "fehler": "", "tief": 0, "kopie": None}        # gemeinsame Geräteliste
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


@contextmanager
def _sperre():
    """Lesen, ändern, speichern am Stück: in diesem Dienst und, mit gemeinsamer Liste, über alle Container."""
    with _lock:
        if not _gem["ordner"] or _gem["tief"]:
            yield
            return
        with open(os.path.join(_gem["ordner"], "geraete.lock"), "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)               # endet mit dem Schließen, auch wenn der Dienst abstürzt
            _gem["tief"] = 1
            try:
                yield
            finally:
                _gem["tief"] = 0


def _pfad(name=LISTE):
    """Name für store: ein ganzer Pfad geht dort am Datenordner vorbei."""
    return os.path.join(_gem["ordner"], name) if _gem["ordner"] else DATEI


def _spur(pfad):
    """Gab es die Liste der Geräte schon? Eine beschädigte legt store daneben ab (….kaputt-…)."""
    ordner, name = os.path.split(os.path.join(store.DATA_DIR, pfad))
    try:
        return any(n.startswith(name) and not n.endswith(".tmp") for n in os.listdir(ordner))
    except FileNotFoundError:
        return False


def _heil(pfad):
    d = store.load_json(pfad, {})
    if not isinstance(d.get("an"), bool) and _spur(pfad):
        d = {"an": True, "geraete": []}
        try:
            store.save_json(pfad, d)
            print("Gast-Modus: Liste der Geräte beschädigt, deshalb gesperrt; wieder hinein geht es mit dem Startcode", file=sys.stderr, flush=True)
        except OSError:                                 # Platte voll: gesperrt bleibt es trotzdem, _spur findet die alte Datei
            pass
    return d


def _lesen():
    with _lock:                                         # sonst sähe ein zweiter Leser kurz gar keine Datei, also „aus“
        d = store.load_json(_pfad(), {})
        if not isinstance(d.get("an"), bool):
            with _sperre():
                d = _heil(_pfad())
        out = {"an": bool(d.get("an")), "geraete": [g for g in d.get("geraete") or [] if isinstance(g, dict) and g.get("summe")]}
        if _gem["ordner"]:
            out["adressen"] = [a for a in d.get("adressen") or [] if isinstance(a, dict) and a.get("url")]
            out["tools"] = {n: v for n, v in (d.get("tools") or {}).items() if v is None or isinstance(v, bool)}
            _kopie(out)
        return out


def _an(d):
    """Ist der Gast-Modus in diesem Tool an? Ohne eigenen Eintrag (Liste von Stand 4 geschrieben) zählt das gemeinsame Feld."""
    return bool(d.get("tools", {}).get(_app["name"], d["an"]))


def _schalte(d, an, app=""):
    """An oder aus für ein Tool (Vorgabe: dieses). Wo noch nie geschaltet wurde, geht er mit an, aber nie mit aus."""
    if not _gem["ordner"]:
        d["an"] = an
        return
    tools = d["tools"]
    for n in {a["app"] for a in d["adressen"]} | set(tools):
        if tools.get(n) is None:
            tools[n] = True if an or d["an"] else None
    tools[app or _app["name"]] = an
    d["an"] = any(tools.values())


def _kopie(d):
    """Die eigene zugang.json folgt der gemeinsamen Liste: Fällt der Ordner weg, gelten dieselben Geräte weiter."""
    stand = [_an(d), [[k["summe"] for k in _schluessel(g)] for g in d["geraete"]]]
    if stand != _gem["kopie"]:
        try:
            store.save_json(DATEI, {"an": _an(d), "geraete": d["geraete"], "kopie": True})
            _gem["kopie"] = stand
        except OSError as e:
            print(f"Gast-Modus: Kopie der Geräteliste nicht gespeichert ({e})", file=sys.stderr, flush=True)


def _speichern(d):
    store.save_json(_pfad(), d)
    if _gem["ordner"]:
        _kopie(d)


def verbinden():
    """Beim Start des Dienstes: Ist der gemeinsame Ordner eingehängt, kommen die eigenen Geräte in seine Liste."""
    ordner = os.environ.get("GERAETE_DIR") or (ORDNER if os.path.ismount(ORDNER) else "")
    with _lock:
        _gem.update(ordner="", fehler="", kopie=None)
        if not ordner or not fcntl:
            return
        eigen = _heil(DATEI)
        try:
            with open(os.path.join(ordner, "geraete.lock"), "a"):
                pass
        except OSError as e:
            _gem["fehler"] = f"Der gemeinsame Ordner für die Geräteliste ist nicht beschreibbar ({e.strerror}). Es gilt die eigene Liste dieses Tools."
            print("Gast-Modus: " + _gem["fehler"], file=sys.stderr, flush=True)
            return
        _gem["ordner"] = ordner
        with _sperre():
            neu = not _spur(_pfad())
            d = {"an": False, "geraete": [], "adressen": [], "tools": {}} if neu else _lesen()
            if neu or not eigen.get("kopie"):           # eine Kopie bringt nichts Neues, außer der Ordner ist leer
                da = {k["summe"] for g in d["geraete"] for k in _schluessel(g)}
                d["geraete"] += [g for g in eigen.get("geraete") or [] if isinstance(g, dict) and g.get("summe") and g["summe"] not in da]
                if isinstance(eigen.get("an"), bool):       # hier wurde schon einmal geschaltet: Das bleibt so
                    _schalte(d, eigen["an"])
            d["tools"].setdefault(_app["name"], d["an"] or None)
            _speichern(d)
            print(f"Gast-Modus: gemeinsame Geräteliste in {ordner}, hier {'an' if _an(d) else 'aus'}, Geräte: {len(d['geraete'])}", flush=True)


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
    """Die Zeile für das Protokoll des Containers, beim Start des Dienstes."""
    verbinden()
    return f"Gast-Modus: Startcode {startcode()} (gilt einmal, bis zum nächsten Start; Einstellungen, Kasten „Gast-Modus“)"


def _alle_cookies(kopf):
    return dict(reversed([(n, w.strip()) for n, _, w in (t.strip().partition("=") for t in (kopf or "").split(";"))]))


def _cookies(kopf):
    """Die Schlüssel dieses Browsers: der gemeinsame und der eigene des Tools (aus der Zeit vor der gemeinsamen Liste)."""
    alle = _alle_cookies(kopf)
    return [alle[n] for n in (GEMEINSAM, _app["cookie"]) if alle.get(n)]


def _ansicht():
    """Name des Cookies der Gast-Ansicht: je Tool, denn unter einer IP-Adresse teilen sich alle Tools ihre Cookies."""
    return _app["cookie"] + "_ansicht"


def _setzen(kennung, dauer=JAHR_S):
    return f"{GEMEINSAM if _gem['ordner'] else _app['cookie']}={kennung}; Path=/; Max-Age={dauer}; HttpOnly; SameSite=Strict"


def intern_kopf():
    """Kopfzeile, mit der sich der Dienst selbst fragt (über 127.0.0.1)."""
    return {"Cookie": f"{_app['cookie']}={_intern}"}


def _schluessel(g):
    """Alle Schlüssel eines Geräts: der erste steht am Gerät selbst, je weiterer Adresse einer in `weitere`."""
    return [g] + [k for k in g.get("weitere") or [] if isinstance(k, dict) and k.get("summe")]


def _geraet(d, kennungen):
    """(Gerät, Schlüssel, Kennung) zum ersten Cookie, den die Liste kennt."""
    for kennung in kennungen:
        summe = _summe(kennung)
        for g in d["geraete"]:
            for k in _schluessel(g):
                if hmac.compare_digest(str(k["summe"]), summe):
                    return g, k, kennung
    return None, None, ""


def _tag(g, k):
    return str(k.get("tag") or ("" if g.get("weitere") else g.get("zuletzt")))[:10]


def wer(cookie_kopf):
    """Wer fragt? Der erste Besuch eines Tages merkt sich die Zeit und verlängert den Cookie (kopf)."""
    kennungen = _cookies(cookie_kopf)
    if any(hmac.compare_digest(k.encode("utf-8"), _intern.encode("utf-8")) for k in kennungen):
        return Wer(_an(_lesen()), True, "", None)
    d = _lesen()
    g, k, kennung = _geraet(d, kennungen)
    if not g:
        return Wer(_an(d), not _an(d), "", None)
    if _an(d) and _alle_cookies(cookie_kopf).get(_ansicht()) == "gast":
        return Wer(True, False, "", None, k["summe"], g["id"])
    kopf, heute = None, _iso(_jetzt())
    if _tag(g, k) != heute[:10]:
        try:
            with _sperre():
                d = _lesen()
                g, k, kennung = _geraet(d, kennungen)
                if not g:                               # gerade eben entfernt
                    return Wer(_an(d), not _an(d), "", None)
                g["zuletzt"], k["tag"] = heute, heute[:10]
                _speichern(d)
        except OSError as e:                            # Platte voll: das Gerät bleibt freigeschaltet, nur der Tag fehlt
            print(f"Gast-Modus: letzter Besuch nicht gespeichert ({e})", file=sys.stderr, flush=True)
        kopf = _setzen(kennung)
    return Wer(_an(d), True, g["id"], kopf, k["summe"])


def kurz(w):
    """Der Stand für die Oberfläche in jeder ersten Antwort."""
    out = {"an": w.an, "admin": w.admin}
    if w.probe:
        out["probe"] = True                             # Gast-Ansicht eines freigeschalteten Geräts
    if _gem["ordner"]:
        out["gemeinsam"] = bool(w.geraet)               # vorhanden: gemeinsame Liste; wahr: dieses Gerät steht darin
    return out


def sicht(w):
    """Der Stand für den Kasten „Gast-Modus“. Die Liste der Geräte sieht nur ein freigeschaltetes Gerät."""
    out = {**kurz(w), "app": _app["name"], "geraet": w.geraet}
    if w.geraet:
        d = _lesen()
        out["geraete"] = [{k: g.get(k, "") for k in ("id", "name", "seit", "zuletzt")} for g in d["geraete"]]
        if _gem["ordner"]:
            g = next((g for g in d["geraete"] if g["id"] == w.geraet), {"summe": ""})
            hosts = {k.get("host") for k in _schluessel(g)}
            out["tools"] = [{"app": n, "an": bool(v)} for n, v in sorted(d["tools"].items(), key=lambda x: x[0].lower())]
            out["adressen"] = [{"app": a["app"], "url": a["url"], "da": _host(a["url"]) in hosts} for a in d["adressen"]]
    if _gem["fehler"] and w.admin:
        out["fehler"] = _gem["fehler"]
    return out


def _host(url):
    return urlsplit(url).hostname or ""


def _adresse(body, host):
    """Unter welcher Adresse der Browser das Tool gerade sieht. Sie muss zur Anfrage selbst passen (Kopfzeile Host)."""
    url = str(body.get("adresse") or "").lower()
    if not re.fullmatch(r"https?://([a-z0-9._-]+|\[[0-9a-f:.]+\])(:[0-9]{1,5})?", url) or urlsplit(url).netloc != (host or "").lower():
        raise ValueError("Die Adresse dieses Tools passt nicht zur Anfrage.")
    if _host(url) == "localhost" or _host(url).startswith("127.") or _host(url) == "::1":
        raise ValueError("Unter localhost geht das nicht: Öffne das Tool unter seinem Namen oder seiner IP-Adresse.")
    return url


def _merke_adresse(d, app, url):
    """Eine Adresse, unter der ein freigeschaltetes Gerät war. Je Tool und Name eine; wahr, wenn sich etwas geändert hat."""
    t = _jetzt()
    alt = next((a for a in d["adressen"] if a["url"] == url and a["app"] == app), None)
    if alt and t - alt.get("zuletzt", 0) < 86400:
        return False
    d["adressen"] = [a for a in d["adressen"] if t - a.get("zuletzt", 0) < ADRESSE_S and a["url"] != url and (a["app"], _host(a["url"])) != (app, _host(url))]
    d["adressen"] = sorted(d["adressen"] + [{"app": app, "url": url, "zuletzt": int(t)}], key=lambda a: (a["app"].lower(), a["url"]))
    return True


def _karten():
    k, t = store.load_json(_pfad(KARTEN), {}), _jetzt()
    return {art: [x for x in k.get(art) or [] if isinstance(x, dict) and x.get("bis", 0) >= t] for art in ("codes", "reihen", "bitten")}


def _finde(liste, wert):
    summe = _summe(str(wert or ""))
    return next((x for x in liste if hmac.compare_digest(str(x["summe"]), summe)), None)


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
    if _kurz.pop(code, 0) >= _jetzt():
        return "kurz"
    if _gem["ordner"]:                                  # von einem anderen Tool ausgestellt
        k = _karten()
        x = _finde(k["codes"], code)
        if x:
            k["codes"].remove(x)
            store.save_json(_pfad(KARTEN), k)
            return "kurz"
    return None


def _neu(d, name, host=""):
    """Dieses Gerät eintragen; die Kennung geht nur als Cookie hinaus."""
    if len(d["geraete"]) >= GERAETE_MAX:
        raise ValueError(f"Höchstens {GERAETE_MAX} Geräte. Bitte zuerst eines entfernen.")
    kennung, t = secrets.token_urlsafe(32), _iso(_jetzt())
    g = {"id": secrets.token_hex(4), "name": " ".join(str(name or "").split())[:40] or "Gerät", "summe": _summe(kennung), "seit": t, "zuletzt": t}
    if _gem["ordner"]:
        g.update(tag=t[:10], host=host)
    d["geraete"].append(g)
    return g["id"], _setzen(kennung)


def _anmelden(d, body, w, url):
    """Ein Schritt der Reihe: Die Karte gibt dem Browser hier einen Schlüssel für dasselbe Gerät und sagt, wohin es weitergeht."""
    k = _karten()
    x = _finde(k["reihen"], body.get("karte"))
    g = x and next((g for g in d["geraete"] if g["id"] == x["geraet"]), None)
    if not g or url not in x["ziele"]:
        raise ValueError("Die Anmeldung ist abgelaufen. Bitte noch einmal anfangen.")
    x["ziele"].remove(url)
    if not x["ziele"]:
        k["reihen"].remove(x)
    store.save_json(_pfad(KARTEN), k)
    alte = _schluessel(g)
    if w.geraet and w.geraet != g["id"]:                # derselbe Browser stand hier schon als eigenes Gerät in der Liste
        doppelt = next(y for y in d["geraete"] if y["id"] == w.geraet)
        d["geraete"].remove(doppelt)
        alte += _schluessel(doppelt)
        g["seit"] = min(str(g["seit"]), str(doppelt["seit"]))
    host, kennung, t = _host(url), secrets.token_urlsafe(32), _iso(_jetzt())
    # je Name ein Schlüssel; der, mit dem der Browser hier gerade fragte, ist ersetzt
    bleibt = [{"summe": y["summe"], "tag": _tag(g, y), "host": y.get("host", "")} for y in alte if y.get("host") != host and y["summe"] != w.summe]
    bleibt.append({"summe": _summe(kennung), "tag": t[:10], "host": host})
    g.update(bleibt[0], weitere=bleibt[1:], zuletzt=t)
    _merke_adresse(d, _app["name"], url)
    _speichern(d)
    weiter = x["ziele"][0] if x["ziele"] else x["ende"] if x["ende"] != url else ""
    return {"weiter": weiter, "fertig": not x["ziele"]}, _setzen(kennung)


def _wach(url):
    """Antwortet unter dieser http-Adresse ein Tool?"""
    c = http.client.HTTPConnection(urlsplit(url).netloc, timeout=WACH_S)
    try:
        c.request("GET", "/healthz")
        return c.getresponse().status == 200
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        c.close()


def _gemeinsam(was, d, body, w, host):
    """Was es nur mit gemeinsamer Geräteliste gibt; aufgerufen von der Seite /anmelden, „hier“ von zugang.js."""
    url = _adresse(body, host)
    if was == "anmelden":
        return _anmelden(d, body, w, url)
    k = _karten()
    if was == "bitte":                                  # noch Gast: Ein anderes Tool, in dem der Browser freigeschaltet ist, soll ihn anmelden
        n, k["bitten"] = secrets.token_urlsafe(16), k["bitten"][1 - BITTEN_MAX:]
        k["bitten"].append({"summe": _summe(n), "bis": _jetzt() + BITTE_S, "app": _app["name"], "url": url})
        store.save_json(_pfad(KARTEN), k)
        return {"bitte": n, "ueber": [{"app": a["app"], "url": a["url"]} for a in d["adressen"] if _host(a["url"]) != _host(url)]}, None
    if not w.geraet:
        raise ValueError("Das geht nur an einem freigeschalteten Gerät.")
    if was == "hier":
        s = next(s for g in d["geraete"] for s in _schluessel(g) if s["summe"] == w.summe)
        neu = _merke_adresse(d, _app["name"], url)
        if neu or s.get("host") != _host(url):
            s["host"] = _host(url)
            _speichern(d)
        return sicht(w), None
    bitte = _finde(k["bitten"], body.get("bitte")) if body.get("bitte") else None
    if body.get("bitte") and not bitte:
        raise ValueError("Die Anfrage ist abgelaufen. Bitte dort noch einmal anfangen.")
    if was == "wer_bittet" and bitte:
        return {"app": bitte["app"], "url": bitte["url"]}, None
    if was == "reihe":
        ziele, bekannt = body.get("ziele"), {a["url"] for a in d["adressen"]}
        ziele = [bitte["url"]] if bitte else [z for z in ziele if z in bekannt and z != url] if isinstance(ziele, list) else []
        if not ziele:
            raise ValueError("Dieses Gerät ist schon überall angemeldet.")
        if bitte:
            k["bitten"].remove(bitte)
        karte = secrets.token_urlsafe(32)
        k["reihen"] = k["reihen"][-9:] + [{"summe": _summe(karte), "bis": _jetzt() + KARTE_S, "geraet": w.geraet, "ziele": ziele,
                                          "ende": bitte["url"] if bitte else url}]
        store.save_json(_pfad(KARTEN), k)
        return {"karte": karte, "weiter": ziele[0]}, None
    raise ValueError("Unbekannte Aktion.")


def _welches(d, body, w):
    """Für welches Tool geschaltet wird: Ein freigeschaltetes Gerät darf ein anderes aus der gemeinsamen Liste nennen."""
    app = body.get("app") or ""
    if app and (not w.geraet or app not in d.get("tools", {})):
        raise ValueError("Dieses Tool steht nicht in der gemeinsamen Liste.")
    return app


def anfrage(body, w, adresse, host=""):
    """Der eine schreibende Weg (POST /api/zugang): (Antwort, Set-Cookie oder None). Er prüft selbst, wer darf; ein Gast
    kann nur mit Code etwas erreichen. adresse: woher die Anfrage kommt, host: ihre Kopfzeile Host. Falsches: ValueError mit
    Text für die Oberfläche."""
    was = body.get("aktion")
    if was == "ansicht":
        an = body.get("an") is True
        if an and not (w.an and (w.geraet or w.probe)):
            raise ValueError("Die Gast-Ansicht gibt es nur an einem freigeschalteten Gerät, solange der Gast-Modus an ist.")
        return {"ansicht": an}, f"{_ansicht()}={'gast' if an else ''}; Path=/; {'' if an else 'Max-Age=0; '}HttpOnly; SameSite=Strict"
    if w.probe:
        if was != "anmelden":
            raise ValueError("Du siehst das Tool gerade wie ein Gast. Beende zuerst die Gast-Ansicht: ein Klick auf „Gast“ in der Kopfzeile.")
        w = w._replace(admin=True, geraet=w.probe, probe="")
    if was == "wach" and _gem["ordner"]:                # ohne die Sperre: Netz kann dauern
        url = str(body.get("ziel") or "")
        if not w.geraet or not url.startswith("http://") or url not in [a["url"] for a in _lesen()["adressen"]]:
            raise ValueError("Diese Adresse steht nicht in der gemeinsamen Liste.")
        return {"da": _wach(url)}, None
    with _sperre():
        d = _lesen()
        if _gem["ordner"] and was in ("anmelden", "bitte", "hier", "wer_bittet", "reihe"):
            return _gemeinsam(was, d, body, w, host)
        if was in ("einschalten", "freischalten"):
            if was == "freischalten" and not _an(d):
                raise ValueError("Der Gast-Modus ist aus, jedes Gerät darf ändern.")
            geraet, kopf = w.geraet, None
            if not geraet:
                if len(d["geraete"]) >= GERAETE_MAX:    # vor dem Prüfen: sonst wäre der Code verbraucht
                    raise ValueError(f"Höchstens {GERAETE_MAX} Geräte. Bitte zuerst eines entfernen.")
                pruefen(body.get("code"), adresse, _nehmen)
                geraet, kopf = _neu(d, body.get("name"), _host("//" + host.lower()))
            _schalte(d, True, _welches(d, body, w))
            _speichern(d)
            return sicht(Wer(_an(d), True, geraet, None)), kopf
        if not w.geraet:
            raise ValueError("Das geht nur an einem freigeschalteten Gerät.")
        if was == "code":
            t, code = _jetzt(), code_neu()
            if _gem["ordner"]:
                k = _karten()
                k["codes"] = k["codes"][-4:] + [{"summe": _summe(code), "bis": t + KURZ_S}]
                store.save_json(_pfad(KARTEN), k)
                return {"code": lesbar(code), "minuten": KURZ_S // 60}, None
            for c in [c for c, bis in _kurz.items() if bis < t]:
                del _kurz[c]
            while len(_kurz) >= 5:                      # ältester zuerst
                del _kurz[next(iter(_kurz))]
            _kurz[code] = t + KURZ_S
            return {"code": lesbar(code), "minuten": KURZ_S // 60}, None
        if was == "ausschalten":
            _schalte(d, False, _welches(d, body, w))
            if not d["an"]:                             # nirgends mehr an: offene Codes und Karten verfallen
                _kurz.clear()
                if _gem["ordner"]:
                    store.save_json(_pfad(KARTEN), {})
            _speichern(d)
            return sicht(Wer(_an(d), True, w.geraet, None)), None
        if was == "entfernen":
            weg = str(body.get("id") or "")
            if weg not in [g["id"] for g in d["geraete"]]:
                raise ValueError("Dieses Gerät gibt es nicht mehr.")
            d["geraete"] = [g for g in d["geraete"] if g["id"] != weg]
            _speichern(d)
            if weg == w.geraet:
                return sicht(Wer(_an(d), not _an(d), "", None)), _setzen("", 0)
            return sicht(w), None
    raise ValueError("Unbekannte Aktion.")


with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "anmelden.html"), "rb") as _f:
    SEITE = _f.read()                 # GET /anmelden: führt den Browser durch die Tools (nur mit gemeinsamer Geräteliste nötig)
