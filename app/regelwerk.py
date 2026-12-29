"""Regelwerke und Saisons der Ranglistenkämpfe (0.99.108): welches gerade gilt, bis wann, und in welche Saison ein Kampf fällt.

Gepflegt in extra/regelwerke.json je Spiel, mit Quellen; ohne Netz und ohne Datenbank. Ein Zeitraum beginnt am Tag „von“ um die
Uhrzeit „wechsel“ (UTC) und endet am Tag „bis“ zur selben Zeit, dann gilt der nächste. Ist die letzte eingetragene Saison
vorbei, zählt die folgende Nummer als angenommen, bis sie jemand einträgt: Das Kampftagebuch leitet die Saison aus dem Zeitpunkt ab
und stimmt deshalb nach dem Nachtragen von selbst.
"""
import json
import os
import re
from datetime import datetime, timedelta, timezone

from . import fehler

DATEI = os.path.join(os.path.dirname(__file__), "..", "extra", "regelwerke.json")
SAISON_HOECHSTENS = timedelta(days=35)       # die längste Saison bisher; eine angenommene, die länger läuft, sind mehrere
_cache = {}


def tabelle():
    """Inhalt von extra/regelwerke.json (gelesen, solange sich die Datei nicht ändert). {} und ein Eintrag im Fehlerregister, wenn sie
    fehlt oder kaputt ist."""
    try:
        mt = os.path.getmtime(DATEI)
        if _cache.get("mt") != mt:
            with open(DATEI, encoding="utf-8") as fh:
                _cache.update(mt=mt, d=json.load(fh))
    except (OSError, ValueError) as err:
        fehler.melden(err)
        return {}
    return _cache["d"]


def _jetzt():
    return datetime.now(timezone.utc)


def _zeit(tag, uhr):
    return datetime.fromisoformat(f"{tag}T{uhr}:00+00:00")


def _finde(d, liste, at):
    return next((x for x in d[liste] if _zeit(x["von"], d["wechsel"]) <= at < _zeit(x["bis"], d["wechsel"])), None)


def _folgende(name):
    """„M-9“ → „M-10“."""
    kopf, _, nr = name.rpartition("-")
    return f"{kopf}-{int(nr) + 1}"


def saison(kennung, at):
    """{name, von, bis, angenommen} der Saison zum Zeitpunkt at; None vor der ersten oder ohne Eintrag für das Spiel."""
    d = tabelle().get(kennung)
    if not d:
        return None
    s, letzte = _finde(d, "saisons", at), d["saisons"][-1]
    if s:
        return {**s, "angenommen": False}
    if at >= _zeit(letzte["bis"], d["wechsel"]):
        return {"name": _folgende(letzte["name"]), "von": letzte["bis"], "bis": "", "angenommen": True}
    return None


def saison_von(kennung, text):
    """Name der Saison eines Zeitpunkts als Text (wie ihn das Kampftagebuch speichert) oder ""."""
    try:
        at = datetime.fromisoformat(str(text))
    except ValueError:
        return ""
    s = saison(kennung, at if at.tzinfo else at.replace(tzinfo=timezone.utc))
    return s["name"] if s else ""


def stand(kennung, at=None):
    """Was heute gilt: {name, von, bis, tage, abgelaufen, saison, stand}; None ohne Eintrag für das Spiel. Nach dem letzten
    eingetragenen Ende bleibt dessen Regelwerk stehen, mit abgelaufen."""
    d = tabelle().get(kennung)
    if not d:
        return None
    at = at or _jetzt()
    r = _finde(d, "regelwerke", at)
    ende = _zeit((r or d["regelwerke"][-1])["bis"], d["wechsel"])
    return {**(r or d["regelwerke"][-1]), "tage": max(0, (ende - at).days), "abgelaufen": at >= ende, "saison": saison(kennung, at),
            "stand": d["stand"]}


def aus_format(fmt):
    """Das Regelwerk im Namen eines Formats von Smogon („gen9championsbssregmc“ → „M-C“) oder ""."""
    m = re.search(r"champions.*reg([a-z])([a-z])(?:bo3)?$", str(fmt or ""))
    return f"{m.group(1)}-{m.group(2)}".upper() if m else ""


def hinweise(formate=(), at=None):
    """[(Schlüssel, Text)] für den Wächter: ein Regelwerk ist abgelaufen, die Statistik kennt ein neueres, oder die angenommene Saison
    läuft länger als jede bisherige. formate: Namen der Formate, die Smogon zuletzt lieferte."""
    at, out = at or _jetzt(), []
    for kennung, d in tabelle().items():
        namen = [r["name"] for r in d["regelwerke"]]
        s = stand(kennung, at)
        neu = sorted({n for n in map(aus_format, formate) if n and n not in namen and n > namen[-1]})
        if s["abgelaufen"] or neu:
            warum = f"Smogon führt {', '.join(neu)}" if neu else f"{s['name']} endete am {s['bis']}"
            out.append((f"regelwerk:{kennung}:{namen[-1]}", f"Neues Regelwerk in „{kennung}“: {warum}. Zeitraum und Saisons in extra/regelwerke.json eintragen."))
        elif s["saison"] and s["saison"]["angenommen"] and at - _zeit(s["saison"]["von"], d["wechsel"]) > SAISON_HOECHSTENS:
            out.append((f"saison:{kennung}:{s['saison']['name']}", f"Saisons seit {s['saison']['name']} fehlen in extra/regelwerke.json („{kennung}“); "
                        "das Kampftagebuch zählt sie bis dahin zusammen."))
    return out


def pruefe(d):
    """Fehler der gepflegten Tabelle als Liste von Texten (leer: in Ordnung): lückenlos, aufsteigend, Saisons fortlaufend."""
    out = []
    for kennung, x in d.items():
        for liste in ("regelwerke", "saisons"):
            for r in x[liste]:
                if not r["von"] < r["bis"]:
                    out.append(f"{kennung}: {r['name']} endet vor dem Beginn")
            for a, b in zip(x[liste], x[liste][1:]):
                if a["bis"] != b["von"]:
                    out.append(f"{kennung}: Lücke zwischen {a['name']} und {b['name']}")
                if liste == "saisons" and _folgende(a["name"]) != b["name"]:
                    out.append(f"{kennung}: nach {a['name']} folgt {b['name']}")
        grenzen = {s["von"] for s in x["saisons"]}
        out += [f"{kennung}: Regelwerk {r['name']} beginnt nicht mit einer Saison" for r in x["regelwerke"] if r["von"] not in grenzen]
        if not x["quellen"]:
            out.append(f"{kennung}: ohne Quelle")
    return out
