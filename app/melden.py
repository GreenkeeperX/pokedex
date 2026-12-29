"""Störungen des Pokédex an einen eigenen ntfy-Server melden (Entscheidung 28.12.2026). Versand: app/ntfy.py.

- Gemeldet wird nur, was man sonst verpassen würde oder was sich nicht von selbst erledigt; darum sind die Schwellen strenger als in
  der Statuskarte. Jede Störung einmal; ist sie vorbei und kommt wieder, meldet sie sich neu.
- Welche Art sich meldet, ist einstellbar (ARTEN, ein Haken je Art).
- Was nicht ankommt, gilt nicht als gemeldet und geht in der nächsten Runde wieder hinaus. Ein gescheiterter Versand steht in den
  Einstellungen, nicht im Fehlerregister: Sonst meldete die Meldung sich selbst.
- Alles steht in melden.json im Datenordner, auch das Token; es ist weder in der Sicherung noch in den Spieldaten zum Herunterladen.
- Ist der Ordner der gemeinsamen Geräteliste eingehängt, gelten Adresse und Token für alle Tools (0.99.116, `ntfy.zugang_lesen`); melden.json
  hält dann nur die Kopie für den Fall, dass der Ordner fehlt. Mit „eigen“ nimmt der Pokédex seine eigenen. Den gemeinsamen Zugang ändert
  nur ein freigeschaltetes Gerät, auch bei ausgeschaltetem Gast-Modus: Wer die Adresse ändert, bekommt die Nachrichten aller Tools.
"""
import os
import sys
import threading
import zoneinfo
from datetime import datetime, timedelta, timezone

from . import abruf, db, fehler, ntfy, sources, statuskarte, store, wiederherstellung, zugang

DATEI = "melden.json"
ERST_S = 600                # nach dem Start: erst nach der täglichen Sicherung und dem Beginn eines fälligen Abgleichs (abruf.BOOT_WAIT_S) das erste Mal nachsehen
RUNDE_S = 1800              # Sekunden zwischen zwei Runden; so sammeln sich Störungen in einer Nachricht
NACHT = (22, 8)             # Uhrzeiten in der Zeitzone des Users, dazwischen bleibt es still
SICHERUNG_ALT = timedelta(days=3)     # ein, zwei verpasste Tage können am ausgeschalteten Server liegen
PLATZ = 1024 ** 3           # Bytes: Darunter bleibt noch Zeit, bevor etwas ausfällt (abruf.FREI_KNAPP: nur ein Hinweis in der Oberfläche)
WIEDERHOLT = timedelta(days=1)        # ein eigener Fehler zählt, wenn er nach so langer Zeit noch einmal auftrat
ZEILEN = 10                 # so viele Störungen nennt eine Nachricht einzeln
ARTEN = ("sicherung", "speicher", "abgleich", "quellen", "fehler")      # je Art ein Haken; „fehler“: Fehler des Pokédex selbst
SCHALTER = {"an": False, **dict.fromkeys(ARTEN, True), "nacht": True}
INTERN = {"abfrage": "Anzeige", "server": "Server", "karte": "Karten", "abgleich": "Abgleich"}   # Register: alles andere ist eine Quelle

_lock = threading.Lock()    # melden.json lesen, ändern, schreiben
_runde = threading.Lock()   # nie zwei Runden zugleich
_nur_hier = {}              # Stand, der sich nicht speichern ließ: Bei voller Platte käme dieselbe Meldung sonst jede Runde wieder


def _lesen():
    d = store.load_json(DATEI, {})
    s = {**SCHALTER, "server": "", "kanal": "", "token": "", "adresse": "", "zone": "", "gemeldet": [], "letzte": None, "eigen": False, **d, **_nur_hier}
    da = ntfy.zugang_lesen(_ordner()) if _ordner() and not s["eigen"] else None
    if da and "eigen" not in d and s["server"] and any(s[k] != da[k] for k in da):
        s["eigen"] = True                               # hier eingetragen, bevor es den gemeinsamen gab: Nichts Funktionierendes springt um
    elif da:
        s.update(da)
    return s


def _ordner():
    """Ordner der gemeinsamen Geräteliste oder "" (app/zugang.py liegt unverändert in mehreren Tools, deshalb der Griff hinein)."""
    return zugang._gem["ordner"]


def beim_start():
    """Nach `zugang.verbinden`: die eigene Kopie auffrischen. Fehlt der gemeinsame Zugang, kommt der eigene hinein, aber nur bei
    eingeschaltetem Gast-Modus; sonst könnte ihn jeder im Heimnetz eingetragen haben. Dann teilt ihn das nächste Speichern an einem
    freigeschalteten Gerät."""
    s = _lesen()
    if not _ordner() or s["eigen"]:
        return
    try:
        if ntfy.zugang_lesen(_ordner()):
            _merken(eigen=False, server=s["server"], token=s["token"])
        elif s["server"] and zugang.wer("").an:
            ntfy.zugang_schreiben(_ordner(), s["server"], s["token"])
            _merken(eigen=False)
    except (OSError, ValueError) as e:
        print(f"Benachrichtigung: Zugang zu ntfy nicht abgeglichen ({e})", file=sys.stderr, flush=True)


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
    return {**{k: s[k] for k in (*SCHALTER, "server", "kanal", "adresse", "letzte", "eigen")}, "token": bool(s["token"]), "gemeinsam": bool(_ordner())}


def _zone(name):
    try:
        zoneinfo.ZoneInfo(str(name))
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
        raise ValueError("Zeitzone unbekannt") from None
    return str(name)


def einstellen(body, geraet=False):
    """Schalter (SCHALTER), server, kanal, token (leer: bleibt), token_weg, adresse (des Pokédex, zum Antippen), zone (des Browsers),
    eigen (Adresse und Token nicht mit den anderen Tools teilen). geraet: Fragt ein freigeschaltetes Gerät?"""
    alt, neu, ordner = _lesen(), {}, _ordner()
    eigen = body.get("eigen", alt["eigen"])
    if not isinstance(eigen, bool):
        raise ValueError("eigen: ja oder nein")
    da = ntfy.zugang_lesen(ordner) if ordner and not eigen else None
    if da and alt["eigen"]:                             # zurück zum gemeinsamen Zugang: Was im Formular steht, war der eigene
        body = {k: v for k, v in body.items() if k not in ("server", "token", "token_weg")}
        alt.update(da)
        neu.update(da)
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
    elif alt["token"] and neu.get("server") and neu["server"] != alt["server"]:
        raise ValueError("Neue Adresse von ntfy: bitte auch das Token neu eintragen")     # sonst ginge das gespeicherte an eine fremde Adresse
    if da and not neu.get("server", da["server"]):
        raise ValueError("Die Adresse gilt für alle Tools. Zum Abschalten hier den Haken „Benachrichtigungen einschalten“ entfernen")
    if neu.get("an", alt["an"]) and not all(neu.get(k, alt[k]) for k in ("server", "kanal")):
        raise ValueError("Zum Einschalten fehlen Server oder Kanal")
    if neu.get("an", alt["an"]) and not any(neu.get(k, alt[k]) for k in ARTEN):
        raise ValueError("Nichts zum Melden ausgewählt")
    if ordner:
        soll = {k: neu.get(k, alt[k]) for k in ("server", "token")}
        teilen = not eigen and bool(soll["server"]) and soll != da
        if teilen and geraet:
            try:
                ntfy.zugang_schreiben(ordner, soll["server"], soll["token"])
            except OSError as e:
                raise ValueError(f"Der gemeinsame Ordner ist nicht beschreibbar ({e.strerror})") from None
        elif teilen and (alt["eigen"] or any(soll[k] != alt[k] for k in soll)):
            raise ValueError("Adresse und Token gelten für alle Tools; ändern lassen sie sich nur an einem freigeschalteten Gerät (Kasten „Gast-Modus“). "
                             "Oder setze den Haken „Eigene Adresse und eigenes Token“")
        if eigen or soll["server"] and (geraet or not teilen):      # sonst bleibt offen, ob ein eigener Zugang geteilt wird (_lesen)
            neu.update(soll, eigen=eigen)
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


def _lage(at, bekannt):
    """Alle Störungen: {Schlüssel: (Art, Text)}. bekannt: schon gemeldete Schlüssel. Ist der Speicher gemeldet, gilt er erst ab FREI_KNAPP
    wieder als frei, damit er an der Grenze nicht hin und her meldet."""
    out = {}
    frei = statuskarte.speicher()["frei"]
    if frei is not None and frei < (abruf.FREI_KNAPP if "speicher" in bekannt else PLATZ):
        out["speicher"] = ("speicher", f"Speicher: nur noch {frei // 1024 ** 2} MB frei")
    if os.path.isfile(db.user_path()):
        letzte = statuskarte.sicherung()["letzte"]
        if not letzte or at - datetime.fromisoformat(letzte["zeit"]) > SICHERUNG_ALT:
            out["sicherung"] = ("sicherung", "Sicherung: die letzte ist älter als drei Tage" if letzte else "Sicherung: Es gibt noch keine")
    if (wiederherstellung.letzter() or {}).get("ok") is False:
        out["test"] = ("sicherung", "Sicherung: Der letzte Wiederherstellungstest ist gescheitert")
    if abruf.steht(at):
        out["abgleich"] = ("abgleich", "Abgleich: seit zwei Tagen kein gelungener, obwohl einer fällig ist")
    for k in abruf.verstummt(at):
        out["quelle|" + k] = ("quellen", f"{abruf.NAMES.get(k, k)}: liefert seit einer Woche nichts mehr")
    for e in fehler.liste():
        # „HTTP 404“ oder „keine Verbindung“ einer Quelle ist kein Fehler des Pokédex; scheitert ein Leser, steht dort eine Ausnahme
        eigen = e["quelle"] in INTERN or e["art"].isidentifier()
        if eigen and datetime.fromisoformat(e["zuletzt"]) - datetime.fromisoformat(e["erst"]) >= WIEDERHOLT:
            wer = INTERN.get(e["quelle"]) or abruf.NAMES.get(e["quelle"], e["quelle"])
            out[f"register|{e['quelle']}|{e['wo']}|{e['art']}"] = ("fehler", f"{wer}: {e['art']} ({e['wo']})")
    return out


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
        jetzt = _lage(at, s["gemeldet"])
        bekannt = {n for n in s["gemeldet"] if n in jetzt}                     # was vorbei ist, darf sich wieder melden
        neu = [n for n, (art, _) in jetzt.items() if s[art] and n not in bekannt]
        if neu:
            zeilen = [jetzt[n][1] for n in neu[:ZEILEN]] + ([f"und {len(neu) - ZEILEN} weitere"] if len(neu) > ZEILEN else [])
            try:
                _senden(s, "Pokédex: Störung", "\n".join(zeilen), prio=4, zeichen=("warning",))
            except ntfy.Fehler as e:                    # steht in den Einstellungen; die nächste Runde versucht es wieder
                print(f"Benachrichtigung: {e}", flush=True)
                neu = []
            bekannt |= set(neu)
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
