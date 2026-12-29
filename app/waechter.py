"""Wächter „Neu in den Quellen“ (0.99.28): erkennt nach jedem Abgleich, ob die Quellen etwas bringen, das der Pokédex
noch nicht kennt, und meldet es in der Statuskarte als „Anpassung nötig“. Ohne Netz.

Nach jedem Abgleich nimmt `pruefen` einen Schnappschuss (Zahlen und Kennungen aus pokeapi.db und pokemon-go.json) und
vergleicht ihn mit dem vorigen. Daraus entstehen Hinweise, je mit einem festen Schlüssel, damit derselbe Befund nur
einmal erscheint. Ein Hinweis bleibt offen, bis er in den Einstellungen als erledigt markiert ist. Regeln und Grenzen
stehen in docs/abrufe.md („Wächter“).
"""
import json
from datetime import datetime, timezone

from . import db, fehler, pokemongo, regelwerk, smogon, spiele, store

DATEI = "waechter.json"      # {"stand": Schnappschuss, "hinweise": [{schluessel, text, seit, erledigt}]}
RUECKGANG = 0.9              # weniger als 90 % des vorigen Stands: die Quelle liefert deutlich weniger
HINWEISE_MAX = 100           # ältere erledigte Hinweise fallen weg


def _iso(t):
    return t.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def schnappschuss(at=None):
    """Was die Quellen gerade liefern: Spiele ohne Spielprofil, höchste Art und Zahl der Formen (PokéAPI), in GO
    veröffentlichte Arten, Formen, Attacken (Kennungen, dazu die ohne Attacke der PokéAPI) und Einträge je Rangliste."""
    snap = {}
    con = db.game()
    if con is not None:
        try:
            snap["spiele_ohne_profil"] = sorted(k for (k,) in con.execute("SELECT kennung FROM spiel") if not spiele.bekannt(k))
            snap["arten_max"], snap["formen"] = con.execute("SELECT MAX(art), COUNT(*) FROM form").fetchone()
            try:
                snap["go_attacken"] = sorted(k for (k,) in con.execute("SELECT id FROM go_attacke"))
                snap["go_ohne_name"] = sorted(k for (k,) in con.execute("SELECT id FROM go_attacke WHERE attacke IS NULL")
                                              if k not in pokemongo.FAEHIGKEIT)
            except Exception as err:        # ältere Datenbank ohne GO-Tabellen
                fehler.melden(err)
            try:
                r = con.execute("SELECT inhalt FROM extra WHERE name = 'mod_regeln_offen'").fetchone()
                snap["mod_regeln"] = json.loads(r[0]) if r else []
            except Exception as err:        # Datenbank ohne Tabelle extra
                fehler.melden(err)
        finally:
            con.close()
    go = store.load_json(pokemongo.DATEI, {}) or {}
    if go.get("arten"):
        snap["go_arten"] = len(go["arten"])
    if go.get("formen"):
        snap["go_formen"] = len(go["formen"])
    if go.get("rang"):
        snap["go_ligen"] = {g: len(v) for g, v in go["rang"].items()}
    formate = [(store.load_json(f, {}) or {}).get("format") for f in smogon.DATEIEN.values()]
    snap["regelwerke"] = regelwerk.hinweise(formate, at)
    return snap


def vergleichen(alt, neu):
    """Hinweise [(Schlüssel, Text)] aus zwei Schnappschüssen. Ohne vorigen Stand zählen nur Befunde, die für sich
    gelten (Spiel ohne Profil, GO-Attacke ohne Namen), damit der erste Lauf nicht alles als neu meldet."""
    out = []
    for k in neu.get("spiele_ohne_profil", []):
        out.append((f"spiel:{k}", f"Spiel „{k}“ in der PokéAPI ohne Spielprofil: Eintrag in app/spiele.py anlegen "
                                  "(bis dahin gilt es als Hauptspiel seiner Generation)."))
    ohne = neu.get("go_ohne_name", [])
    if ohne:
        out.append(("goname:" + ",".join(ohne), f"{len(ohne)} GO-Attacken ohne Attacke der PokéAPI (kein deutscher Name): "
                    + ", ".join(ohne[:8]) + (" …" if len(ohne) > 8 else "") + ". Zuordnung in pokemongo.ATTACKE ergänzen (eine Fähigkeit: pokemongo.FAEHIGKEIT)."))
    regeln = neu.get("mod_regeln", [])
    if regeln:
        out.append(("modregel:" + ",".join(regeln), f"{len(regeln)} {'Regel' if len(regeln) == 1 else 'Regeln'} bei Showdown neu oder geändert: "
                    + ", ".join(regeln[:8]) + (" …" if len(regeln) > 8 else "") + ". Programmtext lesen und extra/champions_regeln.json anpassen "
                    "(Text und Prüfsumme, docs/formeln.md)."))
    out += [tuple(x) for x in neu.get("regelwerke", [])]
    if not alt:
        return out
    if (neu.get("arten_max") or 0) > (alt.get("arten_max") or 0):
        out.append((f"arten:{neu['arten_max']}", f"Neue Arten in der PokéAPI bis #{neu['arten_max']} (vorher #{alt['arten_max']}): "
                    "Spielprofil, Living-Dex-Planer und HOME-Boxen prüfen."))
    neue = sorted(set(neu.get("go_attacken", [])) - set(alt.get("go_attacken", [])))
    if neue and alt.get("go_attacken"):
        out.append(("goatt:" + ",".join(neue), f"{len(neue)} neue Attacken in GO: " + ", ".join(neue[:8])
                    + (" …" if len(neue) > 8 else "") + ". Reiter Attacken und Ranglisten zeigen sie von selbst; Wirkung prüfen."))
    if (neu.get("go_arten") or 0) > (alt.get("go_arten") or 0) and alt.get("go_arten"):
        out.append((f"goarten:{neu['go_arten']}", f"In GO sind jetzt {neu['go_arten']} Arten veröffentlicht (vorher {alt['go_arten']})."))
    for g in sorted(set(alt.get("go_ligen") or {}) - set(neu.get("go_ligen") or {})):
        out.append((f"goliga:{g}", f"Die Rangliste der Liga bis {g} WP fehlt beim letzten Abgleich."))
    zahlen = [("formen", "Formen in der PokéAPI"), ("go_formen", "Formen in GO (PvPoke)"),
              ("go_arten", "veröffentlichte Arten in GO (PvPoke)")]
    zahlen += [(("go_ligen", g), f"Einträge der Rangliste bis {g} WP") for g in sorted(neu.get("go_ligen") or {})]
    lies = lambda s, k: (s.get(k[0]) or {}).get(k[1]) if isinstance(k, tuple) else s.get(k)
    for k, name in zahlen:
        vorher, jetzt = lies(alt, k), lies(neu, k)
        if vorher and jetzt is not None and jetzt < vorher * RUECKGANG:
            schluessel = "weniger:" + (":".join(k) if isinstance(k, tuple) else k) + f":{jetzt}"
            out.append((schluessel, f"Deutlich weniger {name}: {jetzt} statt {vorher}. Hat sich das Format der Quelle geändert?"))
    return out


def pruefen(at=None):
    """Nach einem Abgleich: Schnappschuss nehmen, mit dem vorigen vergleichen, neue Hinweise anfügen. Gibt die Zahl
    der neuen Hinweise zurück."""
    at = at or datetime.now(timezone.utc)
    daten = store.load_json(DATEI, {}) or {}
    neu = schnappschuss(at)
    hinweise = [h for h in daten.get("hinweise") or [] if isinstance(h, dict)]
    bekannt = {h["schluessel"] for h in hinweise}
    dazu = [{"schluessel": k, "text": t, "seit": _iso(at), "erledigt": False}
            for k, t in vergleichen(daten.get("stand") or {}, neu) if k not in bekannt]
    hinweise = dazu + hinweise
    offen = [h for h in hinweise if not h.get("erledigt")]
    hinweise = offen + [h for h in hinweise if h.get("erledigt")][:max(0, HINWEISE_MAX - len(offen))]
    store.save_json(DATEI, {"stand": neu, "hinweise": hinweise, "geprueft": _iso(at)})
    return len(dazu)


def offen():
    """Offene Hinweise, die neuesten zuerst."""
    return [h for h in (store.load_json(DATEI, {}) or {}).get("hinweise") or [] if isinstance(h, dict) and not h.get("erledigt")]


def erledigen(body):
    """Einen Hinweis (schluessel) oder alle (alle: true) als erledigt markieren. Gibt die offenen zurück."""
    daten = store.load_json(DATEI, {}) or {}
    for h in daten.get("hinweise") or []:
        if isinstance(h, dict) and (body.get("alle") or h.get("schluessel") == body.get("schluessel")):
            h["erledigt"] = True
    store.save_json(DATEI, daten)
    return {"hinweise": offen()}
