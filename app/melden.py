"""Störungen des Pokédex an einen eigenen ntfy-Server melden (Entscheidung 28.12.2026). Versand: app/ntfy.py.

- Gemeldet wird, was die Statuskarte ohnehin weiß (GEMELDET), und jeder neue Eintrag im Fehlerregister; einmal je Störung.
  Ist sie vorbei und kommt wieder, meldet sie sich neu. Hinweise, um die sich der Abgleich selbst kümmert, melden sich nicht.
- Welche Art sich meldet, ist einstellbar (ARTEN, ein Haken je Art).
- Solange ein Abgleich läuft, wartet alles, was sein Ende ändern kann: So kommt danach eine Nachricht statt mehrerer.
- Was nicht ankommt, gilt nicht als gemeldet und geht in der nächsten Runde wieder hinaus. Ein gescheiterter Versand steht in den
  Einstellungen, nicht im Fehlerregister: Sonst meldete die Meldung sich selbst.
- Alles steht in melden.json im Datenordner, auch das Token; es ist weder in der Sicherung noch in den Spieldaten zum Herunterladen.
"""
import sys
import threading
import zoneinfo
from datetime import datetime, timezone

from . import abruf, fehler, ntfy, sources, statuskarte, store

DATEI = "melden.json"
ERST_S = 600                # nach dem Start: erst nach der täglichen Sicherung (abruf.BOOT_WAIT_S) das erste Mal nachsehen
RUNDE_S = 1800              # Sekunden zwischen zwei Runden; so sammeln sich Störungen in einer Nachricht
NACHT = (22, 8)             # Uhrzeiten in der Zeitzone des Users, dazwischen bleibt es still
ZEILEN = 10                 # so viele Störungen nennt eine Nachricht einzeln
ARTEN = ("sicherung", "speicher", "abgleich", "quellen", "fehler")      # je Art ein Haken; „fehler“: Fehler des Pokédex selbst
SCHALTER = {"an": False, **dict.fromkeys(ARTEN, True), "nacht": True}
GEMELDET = {"abgleich": "abgleich", "platz": "speicher", "sicherung": "sicherung", "test": "sicherung"}    # Grund der Statuskarte („art“): Haken
WARTET = ("abgleich", "sicherung")                         # davon: erst nach dem Ende eines laufenden Abgleichs
INTERN = {"abfrage": "Anzeige", "server": "Server", "karte": "Karten", "abgleich": "Abgleich"}   # Register: alles andere ist eine Quelle

_lock = threading.Lock()    # melden.json lesen, ändern, schreiben
_runde = threading.Lock()   # nie zwei Runden zugleich
_nur_hier = {}              # Stand, der sich nicht speichern ließ: Bei voller Platte käme dieselbe Meldung sonst jede Runde wieder


def _lesen():
    d = store.load_json(DATEI, {})
    return {**SCHALTER, "server": "", "kanal": "", "token": "", "adresse": "", "zone": "", "gemeldet": [], "letzte": None, **d, **_nur_hier}


def _merken(**werte):
    """Einstellungen: Ein Fehler beim Speichern geht an den Aufrufer."""
    with _lock:
        store.save_json(DATEI, {**store.load_json(DATEI, {}), **_nur_hier, **werte})
        _nur_hier.clear()


def _merken_stand(**werte):
    """Stand der Meldungen: Er gilt auch, wenn sich der Datenordner gerade nicht beschreiben lässt."""
    try:
        _merken(**werte)
    except OSError as e:
        _nur_hier.update(werte)
        print(f"Benachrichtigung: Stand nicht gespeichert ({type(e).__name__})", file=sys.stderr, flush=True)


def zeigen():
    """Für die Einstellungen; das Token verlässt den Server nicht mehr."""
    s = _lesen()
    return {**{k: s[k] for k in (*SCHALTER, "server", "kanal", "adresse", "letzte")}, "token": bool(s["token"])}


def _zone(name):
    try:
        zoneinfo.ZoneInfo(str(name))
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
        raise ValueError("Zeitzone unbekannt") from None
    return str(name)


def einstellen(body):
    """Schalter (SCHALTER), server, kanal, token (leer: bleibt), token_weg, adresse (des Pokédex, zum Antippen), zone (des Browsers)."""
    alt, neu = _lesen(), {}
    for k in SCHALTER:
        if k in body:
            if not isinstance(body[k], bool):
                raise ValueError(f"{k}: ja oder nein")
            neu[k] = body[k]
    for k, lesen in (("server", ntfy.adresse), ("kanal", ntfy.kanal), ("adresse", ntfy.adresse), ("zone", _zone)):
        if k in body:
            neu[k] = lesen(body[k]) if str(body[k] or "").strip() else ""
    if body.get("token"):
        neu["token"] = ntfy.token(body["token"])
    elif body.get("token_weg") is True:
        neu["token"] = ""
    if neu.get("an", alt["an"]) and not all(neu.get(k, alt[k]) for k in ("server", "kanal")):
        raise ValueError("Zum Einschalten fehlen Server oder Kanal")
    if neu.get("an", alt["an"]) and not any(neu.get(k, alt[k]) for k in ARTEN):
        raise ValueError("Nichts zum Melden ausgewählt")
    _merken(**neu)
    return zeigen()


def _senden(s, titel, text, **mehr):
    """Schickt und merkt sich das Ergebnis für die Einstellungen."""
    grund = None
    try:
        ntfy.senden(s["server"], s["kanal"], s["token"], titel, text, klick=s["adresse"] and s["adresse"] + "/#einstellungen",
                    kennung=f"Pokedex/{sources.VERSION}", **mehr)
    except ntfy.Fehler as e:
        grund = str(e)
    _merken_stand(letzte={"am": datetime.now(timezone.utc).isoformat(timespec="seconds"), "titel": titel, "fehler": grund})
    if grund:
        raise ntfy.Fehler(grund)


def test(body):
    s = _lesen()
    if not (s["server"] and s["kanal"]):
        raise ValueError("Erst Server und Kanal eintragen")
    try:
        _senden(s, "Pokédex: Test", "Die Benachrichtigungen kommen an.", zeichen=("white_check_mark",))
    except ntfy.Fehler as e:
        raise ValueError(str(e)) from None
    return zeigen()


def _lage(s, at):
    """(jetzt, wartet): alle Störungen {Schlüssel: Text oder None (nicht melden)} und ob ein Schlüssel auf das Ende des
    Abgleichs wartet."""
    k = statuskarte.karte(at)
    jetzt = {}
    for g in k["gruende"]:
        if g["art"] in GEMELDET:
            text = g["text"] if s[GEMELDET[g["art"]]] else None
            jetzt[g["art"]] = text
            if g["art"] == "platz" and g["stufe"] == statuskarte.FEHLER:       # von knapp zu fast voll: noch einmal, zurück: nicht
                jetzt["platz"], jetzt["platz voll"] = None, text
    quellen = set()
    for e in fehler.liste():
        name = f"register|{e['quelle']}|{e['wo']}|{e['art']}"
        intern = INTERN.get(e["quelle"])
        if not intern:
            quellen.add(name)
        jetzt[name] = f"{intern or abruf.NAMES.get(e['quelle'], e['quelle'])}: {e['art']} ({e['wo']})" if s["fehler" if intern else "quellen"] else None
    laeuft = k["abgleich"]["laeuft"] or k["abgleich"]["unterbrochen"]
    return jetzt, lambda name: laeuft and (name in WARTET or name in quellen)


def still(s, at):
    """Nachtruhe in der Zeitzone, die der Browser beim Speichern nannte (der Container läuft in UTC)."""
    stunde = at.astimezone(zoneinfo.ZoneInfo(s["zone"] or "UTC")).hour
    return s["nacht"] and (stunde >= NACHT[0] or stunde < NACHT[1])


def runde(at=None):
    """Neue Störungen in einer Nachricht melden. Nachts bleiben sie liegen und kommen am Morgen zusammen."""
    at = at or datetime.now(timezone.utc)
    with _runde:
        s = _lesen()
        if not s["an"] or still(s, at):
            return
        jetzt, wartet = _lage(s, at)
        bekannt = {n for n in s["gemeldet"] if n in jetzt or wartet(n)}        # was vorbei ist, darf sich wieder melden
        neu = [n for n, text in jetzt.items() if text and n not in bekannt and not wartet(n)]
        if neu:
            zeilen = [jetzt[n] for n in neu[:ZEILEN]] + ([f"und {len(neu) - ZEILEN} weitere"] if len(neu) > ZEILEN else [])
            try:
                _senden(s, "Pokédex: Störung", "\n".join(zeilen), prio=4, zeichen=("warning",))
            except ntfy.Fehler as e:                    # steht in den Einstellungen; die nächste Runde versucht es wieder
                print(f"Benachrichtigung: {e}", flush=True)
                neu = []
            bekannt |= set(neu)
            if "platz voll" in neu:
                bekannt.add("platz")
        if bekannt != set(s["gemeldet"]):
            _merken_stand(gemeldet=sorted(bekannt))


def schleife():
    """Hintergrund-Faden des Servers."""
    warten = threading.Event()
    warten.wait(ERST_S)
    while True:
        try:
            runde()
        except Exception as e:
            fehler.melden(e, "Benachrichtigungen", "server", immer=True)
        warten.wait(RUNDE_S)
