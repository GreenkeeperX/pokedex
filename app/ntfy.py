"""Eine Nachricht an einen ntfy-Server schicken. Kennt nichts von der Kaufzentrale und lässt sich so in die Schwesterprojekte übernehmen.

Gesendet wird als JSON an die Wurzel des Servers (https://docs.ntfy.sh/publish/#publish-as-json), damit Umlaute im Titel ankommen.
Weiterleitungen und Proxys gelten nicht: Das Token geht nur an die eingetragene Adresse.

Zugang für alle Tools (seit 29.12.2026, freiwillig): Adresse und Token liegen im Ordner der gemeinsamen Geräteliste in ntfy.json. Schreiben darf
sie nur ein freigeschaltetes Gerät oder ein Betreiber mit Passwort, nie ein beliebiger Browser im Heimnetz, auch nicht bei ausgeschaltetem
Gast-Modus: Wer die Adresse ändert, bekommt die Nachrichten aller Tools. Kanal und Auswahl bleiben bei jedem Tool."""
import http.client
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

ZEIT = 15                             # Sekunden
TEXT_MAX = 3500                       # Bytes; ab 4096 macht ntfy aus dem Text einen Anhang


class Fehler(Exception):
    """Nicht angekommen; der Text sagt, was zu tun ist."""


class _KeineWeiterleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}), _KeineWeiterleitung)


def adresse(text):
    """Adresse eines Servers, ohne Schrägstrich am Ende. ValueError bei allem, was keine ist."""
    text = str(text or "").strip().rstrip("/")
    try:
        t = urllib.parse.urlsplit(text)
        ok = t.scheme in ("http", "https") and t.hostname and (t.port is None or t.port > 0) and not (t.username or t.password or t.query or t.fragment)
    except ValueError:
        ok = False
    if not ok or len(text) > 300 or re.search(r"[\s\x00-\x1f]", text):
        raise ValueError("Adresse mit http:// oder https:// angeben, ohne Anmeldedaten darin")
    return text


def kanal(text):
    text = str(text or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", text):
        raise ValueError("Kanal: 1 bis 64 Zeichen, nur Buchstaben ohne Umlaute, Ziffern, - und _")
    return text


def token(text):
    text = str(text or "").strip()
    if not re.fullmatch(r"tk_[A-Za-z0-9]{1,100}", text):
        raise ValueError("Das Token beginnt mit tk_")
    return text


DATEI = "ntfy.json"


def zugang_lesen(ordner):
    """{"server", "token"} aus dem gemeinsamen Ordner; None, wenn dort nichts Brauchbares steht."""
    try:
        with open(os.path.join(ordner, DATEI), encoding="utf-8") as f:
            d = json.load(f)
        return {"server": adresse(d["server"]), "token": token(d["token"]) if d.get("token") else ""}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def zugang_schreiben(ordner, server, schluessel):
    """OSError, wenn der Ordner nicht beschreibbar ist. Lesen kann die Datei nur der Benutzer der Container."""
    tmp = os.path.join(ordner, f"{DATEI}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump({"server": adresse(server), "token": token(schluessel) if schluessel else ""}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, os.path.join(ordner, DATEI))
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _kurz(text):
    roh = text.encode("utf-8")
    return text if len(roh) <= TEXT_MAX else roh[:TEXT_MAX].decode("utf-8", "ignore") + " …"


def senden(server, thema, schluessel, titel, text, klick="", prio=3, zeichen=(), kennung="ntfy"):
    """schluessel: Zugangstoken oder "". klick: Adresse, die sich beim Antippen öffnet. zeichen: Namen der ntfy-Emojis."""
    daten = {"topic": thema, "title": titel, "message": _kurz(text), "priority": prio, "tags": list(zeichen)}
    if klick:
        daten["click"] = klick
    kopf = {"Content-Type": "application/json", "User-Agent": kennung}
    if schluessel:
        kopf["Authorization"] = f"Bearer {schluessel}"
    try:
        with _oeffner.open(urllib.request.Request(server + "/", data=json.dumps(daten).encode("utf-8"), headers=kopf), timeout=ZEIT) as r:
            antwort = json.loads(r.read(100_000))
            if not isinstance(antwort, dict) or antwort.get("event") != "message":
                raise ValueError
    except urllib.error.HTTPError as e:
        e.close()
        if e.code in (401, 403):
            raise Fehler("ntfy lehnt ab: Token oder Schreibrecht für den Kanal prüfen") from None
        if 300 <= e.code < 400:
            raise Fehler("Der Server leitet weiter; bitte die endgültige Adresse eintragen (oft https:// statt http://)") from None
        raise Fehler("ntfy bremst gerade, zu viele Nachrichten" if e.code == 429 else f"Der Server antwortet mit Fehler {e.code}") from None
    except ValueError:
        raise Fehler("Unter dieser Adresse antwortet kein ntfy") from None
    except (OSError, http.client.HTTPException) as e:
        grund = getattr(e, "reason", None) or e
        raise Fehler(f"Server nicht erreichbar ({str(grund)[:120] or type(e).__name__})") from None
