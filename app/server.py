"""Kleiner Webserver: liefert die Oberfläche, die Sprites und eine JSON-Schnittstelle. Wie im VR-Navigator."""
import datetime
import gzip
import hashlib
import io
import ipaddress
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import abfragen, abruf, altissimo, aufgaben, auswahl, bereich, db, fehler, jagd, leistung, livingformdex, melden, nuzlocke, regelwerk, smogon, sources, spiele, statuskarte, store, waechter, wiederherstellung, zugang

STATIC = os.path.join(os.path.dirname(__file__), "static")
LOCAL_SUFFIXES = (".home.arpa", ".local", ".lan", ".internal", ".localhost")
TYPES = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
         ".png": "image/png", ".html": "text/html; charset=utf-8", ".gif": "image/gif", ".mp3": "audio/mpeg", ".ogg": "audio/ogg",
         ".jpg": "image/jpeg", ".webp": "image/webp"}


def host_allowed(host, extra=None):
    """Schutz gegen DNS-Rebinding: angenommen werden nur IP-Adressen, localhost, Namen ohne Punkt, Namen im
    eigenen Netz (LOCAL_SUFFIXES) und, was in ALLOWED_HOSTS steht (mit Komma; „.beispiel.de“ gilt für alle darunter)."""
    if not host:
        return True
    name = host.strip().lower()
    if name.startswith("["):
        name = name[1:].split("]")[0]
    elif name.count(":") == 1:
        name = name.split(":")[0]
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        pass
    name = name.rstrip(".")
    if "." not in name or name.endswith(LOCAL_SUFFIXES):
        return True
    extra = os.environ.get("ALLOWED_HOSTS", "") if extra is None else extra
    for e in (x.strip().lower().rstrip(".") for x in extra.split(",")):
        if e and (name == e or (e.startswith(".") and name.endswith(e))):
            return True
    return False


# ------------------------------------------------------------------ Verbindungstest im Hintergrund

# Ergebnis und Probe-Seiten liegen nur im Speicher; ein neuer Test ersetzt sie (nichts sammelt sich auf der Platte)
DIAG = {"id": 0, "running": False, "lines": None, "error": "", "proben": {}, "stand": {}, "start": "", "dauer": None}
_diag_lock = threading.Lock()


def start_diag():
    with _diag_lock:
        if DIAG["running"]:
            return False
        DIAG.update(id=DIAG["id"] + 1, running=True, lines=None, error="", proben={}, stand={}, start=_now(), dauer=None)

    def run():
        proben, t0 = {}, time.monotonic()
        try:
            lines, error = abruf.diagnose(proben, DIAG["stand"]), ""
        except Exception as e:
            fehler.melden(e, "Verbindungstest", "server", immer=True)
            lines, error = None, type(e).__name__
        with _diag_lock:
            DIAG.update(running=False, lines=lines, error=error, proben=proben, dauer=round(time.monotonic() - t0))
    threading.Thread(target=run, daemon=True).start()
    return True


# ------------------------------------------------------------------ Teams und Entscheidungen (user.db)

def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _ids(v, limit=6):
    out = []
    for x in v or []:
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            raise ValueError("Mitglieder: Zahlen erwartet")
    return out[:limit]


def teams():
    con = db.user()
    try:
        rows = con.execute("SELECT * FROM team ORDER BY geaendert DESC").fetchall()
    finally:
        con.close()
    return [{"id": r["id"], "name": r["name"], "spiel": r["spiel"] or "", "mitglieder": json.loads(r["mitglieder"]),
             "fest": json.loads(r["fest"] or "[]"), "gewichte": json.loads(r["gewichte"] or "{}"),
             "details": json.loads(r["details"] or "{}"), "geaendert": r["geaendert"]}
            for r in rows]


def _details(v, members):
    """Je Platz {"level": 1–100, "attacken": bis zu 4 IDs, dazu wahlweise item, faehigkeit, wesen, tera, evs, ivs,
    geschlecht, schillernd, spitzname}, als Liste parallel zu den Mitgliedern. Ältere Oberflächen
    schicken {id: {...}}; das wird hier zur Liste."""
    out = []
    for d in abfragen.slot_details(v, members):
        lv = d.get("level")
        try:
            lv = min(100, max(1, int(lv))) if lv not in (None, "") else None
        except (TypeError, ValueError):
            raise ValueError("Level: eine Zahl von 1 bis 100")
        moves = []
        for x in (d.get("attacken") or [])[:4]:
            try:
                moves.append(int(x))
            except (TypeError, ValueError):
                raise ValueError("Attacken: Zahlen erwartet")
        e = {"level": lv, "attacken": moves}
        for k in ("item", "faehigkeit", "wesen", "tera"):        # seit 0.18.0 (Showdown-Import): IDs
            if isinstance(d.get(k), int) and 0 < d[k] < 100000:
                e[k] = d[k]
        for k in ("evs", "ivs"):
            v6 = d.get(k)
            if isinstance(v6, list) and len(v6) == 6 and all(isinstance(x, int) and 0 <= x <= 255 for x in v6):
                e[k] = v6
        for k in ("el", "el_ziel"):                               # Effort Levels (Legenden: Arceus), seit 0.25.0
            v6 = d.get(k)
            if isinstance(v6, list) and len(v6) == 6 and all(isinstance(x, int) and 0 <= x <= 10 for x in v6):
                e[k] = v6
        for k in ("sp", "sp_ziel"):                               # Statuspunkte (Champions), seit 0.99.100
            v6 = d.get(k)
            if isinstance(v6, list) and len(v6) == 6 and all(isinstance(x, int) and 0 <= x <= 32 for x in v6):
                e[k] = v6
        if d.get("geschlecht") in ("M", "F"):
            e["geschlecht"] = d["geschlecht"]
        if d.get("schillernd") is True:
            e["schillernd"] = True
        if d.get("spitzname"):
            e["spitzname"] = " ".join(str(d["spitzname"]).split())[:30]
        out.append(e)
    return out


def save_team(body):
    name = " ".join(str(body.get("name") or "").split())[:80]
    if not name:
        raise ValueError("Bitte einen Namen für das Team angeben")
    members = _ids(body.get("mitglieder"))
    fixed = [i for i in _ids(body.get("fest")) if i in members]
    weights = {k: float(v) for k, v in (body.get("gewichte") or {}).items() if k in abfragen.team.CRITERIA}
    spiel = str(body.get("spiel") or "")[:60]
    details = _details(body.get("details"), members)
    con = db.user()
    try:
        tid = body.get("id")
        args = (name, spiel, json.dumps(members), json.dumps(fixed), json.dumps(weights), json.dumps(details), _now())
        if tid:
            cur = con.execute("UPDATE team SET name=?, spiel=?, mitglieder=?, fest=?, gewichte=?, details=?, geaendert=? WHERE id=?",
                              args + (int(tid),))
            if not cur.rowcount:
                raise ValueError("Team nicht gefunden")
        else:
            tid = con.execute("INSERT INTO team (name, spiel, mitglieder, fest, gewichte, details, geaendert) VALUES (?, ?, ?, ?, ?, ?, ?)",
                              args).lastrowid
        con.commit()
    finally:
        con.close()
    return {"id": int(tid)}


MARKS = ("favorit", "gefangen", "schillernd", "alpha")      # Tabellen gleicher Form: (spiel, form, seit)
CAUGHT_EXTRA = ("schillernd", "alpha")                       # gelten zusätzlich zu gefangen


def marked(table, spiel):
    """IDs mit Marke (Favorit oder gefangen) im Spiel, in der Reihenfolge des Markierens."""
    assert table in MARKS
    con = db.user()
    try:
        return [r[0] for r in con.execute(f"SELECT form FROM {table} WHERE spiel = ? ORDER BY seit, form", (str(spiel or ""),))]
    finally:
        con.close()


def favorites(spiel):
    return abfragen.rows_of(marked("favorit", spiel), spiel)


def set_mark(table, body):
    """Marke an- oder abwählen: {spiel, id, an}; id darf auch eine Liste sein (mehrere auf einmal).
    Schillernd und Alpha setzen auch gefangen; nicht mehr gefangen nimmt beides weg."""
    assert table in MARKS
    spiel = str(body.get("spiel") or "")[:60]
    raw = body.get("id")
    try:
        ids = [int(x) for x in (raw if isinstance(raw, list) else [raw])][:2000]
    except (TypeError, ValueError):
        raise ValueError("id: eine Zahl")
    con = db.user()
    try:
        for fid in ids:
            if body.get("an", True):
                for t in (table, "gefangen") if table in CAUGHT_EXTRA else (table,):
                    con.execute(f"INSERT OR IGNORE INTO {t} (spiel, form, seit) VALUES (?, ?, ?)", (spiel, fid, _now()))
            else:
                for t in (table, *CAUGHT_EXTRA) if table == "gefangen" else (table,):
                    con.execute(f"DELETE FROM {t} WHERE spiel = ? AND form = ?", (spiel, fid))
        con.commit()
    finally:
        con.close()
    return {"ok": True}


def found(spiel, karte=None):
    """Gefundene Kartensymbole: {Karte: [Objekt]} im Spiel, mit karte nur diese."""
    con = db.user()
    try:
        sql, args = "SELECT karte, objekt FROM gefunden WHERE spiel = ?", [str(spiel or "")]
        if karte:
            sql, args = sql + " AND karte = ?", args + [str(karte)]
        out = {}
        for k, o in con.execute(sql + " ORDER BY seit", args):
            out.setdefault(k, []).append(o)
        return out
    finally:
        con.close()


def set_found(body):
    """Kartensymbol als gefunden markieren oder nicht: {spiel, karte, objekt (Text oder Liste), an}."""
    spiel, karte = str(body.get("spiel") or "")[:60], str(body.get("karte") or "")[:60]
    raw = body.get("objekt")
    objs = [str(x)[:80] for x in (raw if isinstance(raw, list) else [raw]) if x not in (None, "")][:5000]
    if not karte or not objs:
        raise ValueError("karte und objekt erwartet")
    con = db.user()
    try:
        for o in objs:
            if body.get("an", True):
                con.execute("INSERT OR IGNORE INTO gefunden (spiel, karte, objekt, seit) VALUES (?, ?, ?, ?)", (spiel, karte, o, _now()))
            else:
                con.execute("DELETE FROM gefunden WHERE spiel = ? AND karte = ? AND objekt = ?", (spiel, karte, o))
        con.commit()
    finally:
        con.close()
    return {"ok": True, "n": len(objs)}


FREE = "freilassen"         # Ziel „Freilassen“: nur aus der Sammlung nehmen


def transfer(body):
    """Sammlung übertragen (etwa nach Pokémon HOME): {von, nach, ids, behalten}. Die Pokémon gelten danach im Zielspiel
    als gefangen; ohne behalten verschwinden sie aus der Sammlung im bisherigen Spiel (wie beim Übertragen im Spiel)."""
    von, nach = str(body.get("von") or "")[:60], str(body.get("nach") or "")[:60]
    free = nach == FREE
    if not nach or nach == von or not (free or nach in {abfragen.HOME} | {g["kennung"] for g in abfragen.games()}):
        raise ValueError("nach: ein anderes Spiel")
    # 0.99.35: Spiele ohne Verbindung (Pokopia) geben nichts ab und bekommen nichts; freilassen geht
    if any(k in spiele.SPIELE and spiele.profil(k)["home"] == "nein" for k in (() if free else (von, nach))):
        raise ValueError("Spiel ohne Verbindung zu anderen Spielen (Spielprofil home)")
    try:
        ids = [int(x) for x in body.get("ids") or []][:2000]
    except (TypeError, ValueError):
        raise ValueError("ids: Zahlen")
    con = db.user()
    try:
        for fid in ids:
            extra = [t for t in CAUGHT_EXTRA if con.execute(f"SELECT 1 FROM {t} WHERE spiel = ? AND form = ?", (von, fid)).fetchone()]
            for t in ("gefangen", *extra):
                if not free:
                    con.execute(f"INSERT OR IGNORE INTO {t} (spiel, form, seit) VALUES (?, ?, ?)", (nach, fid, _now()))
                if free or not body.get("behalten"):
                    con.execute(f"DELETE FROM {t} WHERE spiel = ? AND form = ?", (von, fid))
        con.commit()
    finally:
        con.close()
    return {"ok": True, "n": len(ids)}


def set_favorite(body):
    return set_mark("favorit", body)


def export():
    """Alles Eigene als JSON (die Sicherung): Teams, Favoriten, Gefangene, Entscheidungen, Kampftagebuch, Shiny-Jagden,
    Nuzlocke-Läufe."""
    con = db.user()
    try:
        out = {t: [dict(r) for r in con.execute(f"SELECT spiel, form, seit FROM {t} ORDER BY spiel, seit, form")] for t in MARKS}
        dec = [dict(r) for r in con.execute("SELECT art, schluessel, wert, at FROM entscheidung ORDER BY art, schluessel")]
        got = [dict(r) for r in con.execute("SELECT spiel, karte, objekt, seit FROM gefunden ORDER BY spiel, karte, seit")]
        log = [dict(r, team=json.loads(r["team"] or "[]"), gegner=json.loads(r["gegner"] or "[]"), eingesetzt=json.loads(r["eingesetzt"] or "[]"),
                    kampfart=r["kampfart"] or "", vorschlag=json.loads(r["vorschlag"] or "null"))
               for r in con.execute("SELECT spiel, at, ergebnis, team, gegner, notiz, kampfart, eingesetzt, vorschlag FROM kampf ORDER BY at, id")]
        hunts = [dict(r, optionen=json.loads(r["optionen"] or "{}")) for r in con.execute(
            "SELECT spiel, form, methode, optionen, pin, zaehler, angeheftet, start, geaendert, gefunden, notiz FROM jagd ORDER BY start, id")]
        laeufe = nuzlocke.sicherung(con)
    finally:
        con.close()
    return {"app": "pokedex", "version": sources.VERSION, "exportiert": _now(), "teams": teams(), "favoriten": out["favorit"],
            "gefangen": out["gefangen"], "schillernd": out["schillernd"], "alpha": out["alpha"], "gefunden": got, "entscheidungen": dec,
            "kampftagebuch": log, "jagden": hunts, "nuzlocke": laeufe}


def restore(body):
    """Sicherung einlesen: ersetzt Teams, Favoriten, Gefangene und Entscheidungen durch den Inhalt der Datei, dazu
    Gefundenes, Kampftagebuch, Shiny-Jagden und Nuzlocke-Läufe, wenn die Datei sie enthält (ältere Sicherungen lassen sie stehen).
    Vorher legt db.backup() eine Kopie von user.db an. Liest ein Gast in seinen eigenen Stand ein (db.im_bereich), entfällt die
    Kopie, sonst verdrängte sie die des Admins; Entscheidungen gelten für alle und bleiben dabei weg."""
    if body.get("app") != "pokedex" or not isinstance(body.get("teams"), list):
        raise ValueError("Keine Sicherung des Pokédex (es fehlen app und teams)")
    rows = {"team": [], "favorit": [], "gefangen": [], "schillernd": [], "alpha": [], "gefunden": [], "entscheidung": [], "kampf": [], "jagd": [],
            "nuzlocke": nuzlocke.aus_sicherung(body.get("nuzlocke"))}
    for t in body["teams"][:500]:
        name = " ".join(str(t.get("name") or "").split())[:80] or "Team"
        members = _ids(t.get("mitglieder"))
        fixed = [i for i in _ids(t.get("fest")) if i in members]
        weights = {k: float(v) for k, v in (t.get("gewichte") or {}).items() if k in abfragen.team.CRITERIA}
        rows["team"].append((name, str(t.get("spiel") or "")[:60], json.dumps(members), json.dumps(fixed), json.dumps(weights),
                             json.dumps(_details(t.get("details"), members)), str(t.get("geaendert") or _now())[:40]))
    for table, key in (("favorit", "favoriten"), ("gefangen", "gefangen"), ("schillernd", "schillernd"), ("alpha", "alpha")):
        for r in (body.get(key) or [])[:20000]:
            try:
                rows[table].append((str(r.get("spiel") or "")[:60], int(r["form"]), str(r.get("seit") or _now())[:40]))
            except (TypeError, ValueError, KeyError, AttributeError):
                raise ValueError(f"{key}: Einträge mit spiel und form erwartet")
    for r in (body.get("gefunden") or [])[:50000]:
        if isinstance(r, dict) and r.get("karte") and r.get("objekt"):
            rows["gefunden"].append((str(r.get("spiel") or "")[:60], str(r["karte"])[:60], str(r["objekt"])[:80], str(r.get("seit") or _now())[:40]))
    for r in (body.get("entscheidungen") or [])[:20000]:
        if isinstance(r, dict) and r.get("art") == "pruefung" and r.get("wert") in ("pokeapi", "showdown", "egal"):
            rows["entscheidung"].append(("pruefung", str(r.get("schluessel") or "")[:200], r["wert"], str(r.get("at") or _now())[:40]))
    for r in (body.get("kampftagebuch") or [])[:50000]:
        if isinstance(r, dict) and r.get("ergebnis") in ("sieg", "niederlage"):
            rows["kampf"].append((str(r.get("spiel") or "")[:60], str(r.get("at") or _now())[:40], r["ergebnis"],
                                  json.dumps(_ids(r.get("team"))[:6]), json.dumps(_ids(r.get("gegner"))[:6]), str(r.get("notiz") or "")[:500],
                                  _kampfart(r), _eingesetzt(r), _vorschlag(r.get("vorschlag"))))
    for r in (body.get("jagden") or [])[:20000]:
        try:
            rows["jagd"].append((str(r.get("spiel") or "")[:60], int(r["form"]), str(r.get("methode") or "")[:40],
                                 json.dumps({str(k)[:20]: int(v) for k, v in (r.get("optionen") or {}).items()}), 1 if r.get("pin") else 0,
                                 min(max(int(r.get("zaehler") or 0), 0), jagd.ZAEHLER_MAX), 1 if r.get("angeheftet") else 0,
                                 str(r.get("start") or _now())[:40], str(r.get("geaendert") or _now())[:40],
                                 str(r["gefunden"])[:40] if r.get("gefunden") else None, str(r.get("notiz") or "")[:300]))
        except (TypeError, ValueError, KeyError, AttributeError):
            raise ValueError("jagden: Einträge mit spiel, form und zaehler erwartet")
    if db.im_bereich():
        rows["entscheidung"] = []
    else:
        db.backup(force=True)
    con = db.user()
    try:
        neu = {"kampf": "kampftagebuch", "gefunden": "gefunden", "jagd": "jagden", "nuzlocke": "nuzlocke"}     # später dazugekommen: ältere Sicherungen lassen sie stehen
        for table in rows:
            if table not in neu or neu[table] in body:
                con.execute(f"DELETE FROM {table}")
        con.executemany("INSERT INTO team (name, spiel, mitglieder, fest, gewichte, details, geaendert) VALUES (?, ?, ?, ?, ?, ?, ?)", rows["team"])
        for table in MARKS:
            con.executemany(f"INSERT OR IGNORE INTO {table} (spiel, form, seit) VALUES (?, ?, ?)", rows[table])
        con.executemany("INSERT OR REPLACE INTO entscheidung VALUES (?, ?, ?, ?)", rows["entscheidung"])
        con.executemany("INSERT OR IGNORE INTO gefunden (spiel, karte, objekt, seit) VALUES (?, ?, ?, ?)", rows["gefunden"])
        con.executemany("INSERT INTO kampf (spiel, at, ergebnis, team, gegner, notiz, kampfart, eingesetzt, vorschlag) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows["kampf"])
        con.executemany("INSERT INTO jagd (spiel, form, methode, optionen, pin, zaehler, angeheftet, start, geaendert, gefunden, notiz) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows["jagd"])
        con.executemany("INSERT INTO nuzlocke (spiel, name, modus, spieler, regeln, begegnungen, besiegt, status, start, geaendert, notiz) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows["nuzlocke"])
        con.commit()
    finally:
        con.close()
    return {"teams": len(rows["team"]), "favoriten": len(rows["favorit"]), "gefangen": len(rows["gefangen"]),
            "gefunden": len(rows["gefunden"]), "entscheidungen": len(rows["entscheidung"]), "kampftagebuch": len(rows["kampf"]),
            "jagden": len(rows["jagd"]), "nuzlocke": len(rows["nuzlocke"])}


def _kampfart(r):
    return r.get("kampfart") if r.get("kampfart") in smogon.DATEIEN else ""


def _eingesetzt(r):
    """Die eingesetzten Pokémon als JSON, nur aus dem Team des Eintrags (höchstens sechs)."""
    team = _ids(r.get("team"))[:6]
    return json.dumps([i for i in _ids(r.get("eingesetzt")) if i in team])


def _vorschlag(v):
    """Wertung der Teamvorschau zu einem Kampf als JSON (stand der Regel, wertung der eingesetzten Gruppe, beste und ids des besten Vorschlags)
    oder "", wenn etwas fehlt."""
    zahl = lambda x: isinstance(x, int) and not isinstance(x, bool)
    if not isinstance(v, dict) or not all(zahl(v.get(k)) for k in ("stand", "wertung", "beste")) or not all(0 <= v[k] <= 100 for k in ("wertung", "beste")):
        return ""
    return json.dumps({"stand": v["stand"], "wertung": v["wertung"], "beste": v["beste"], "ids": _ids(v.get("ids"))[:4]})


def _vorschlag_von(body):
    """Was die Teamvorschau zu diesem Kampf gesagt hätte, vom Server gerechnet (body wie add_battle, mit details); "" ohne vollzählige Auswahl.
    Scheitert die Rechnung, steht der Kampf trotzdem im Tagebuch."""
    if not _kampfart(body) or not body.get("eingesetzt") or not body.get("gegner"):
        return ""
    try:
        r = abfragen.team_auswahl({"spiel": body.get("spiel"), "art": body["kampfart"], "ids": body.get("team"), "details": body.get("details"),
                                   "gegner": body["gegner"], "eingesetzt": body["eingesetzt"]})
    except Exception as err:
        fehler.melden(err)
        return ""
    if not r["eigene"] or not r["vorschlaege"]:
        return ""
    best = r["vorschlaege"][0]
    return _vorschlag({"stand": auswahl.STAND, "wertung": r["eigene"]["wertung"], "beste": best["wertung"], "ids": best["ids"]})


def _bilanz(rows, was, top=12):
    """[{ids, kaempfe, siege}] je Schlüssel aus was(Eintrag), die häufigsten zuerst, bei Gleichstand die mit weniger Siegen."""
    out = {}
    for r in rows:
        for k in was(r):
            n, w = out.get(k, (0, 0))
            out[k] = (n + 1, w + (r["ergebnis"] == "sieg"))
    return sorted(((k, n, w) for k, (n, w) in out.items()), key=lambda x: (-x[1], x[2]))[:top]


def battle_log(spiel=None, kampfart=None, saison=None):
    """Kampftagebuch eines Spiels, neueste zuerst, mit Bilanz und den häufigsten Gegnern (mit Siegen gegen sie). kampfart (einzel, doppel) und
    saison schränken alles ein. Dazu eigene: eingesetzte Pokémon, auswahl: gemeinsam eingesetzte, je mit Siegen; saisons: Saisons mit
    Einträgen, neueste zuerst; ohne_kampfart: Einträge, die nur ohne Filter zählen; faustregel: ob die Wertung der Teamvorschau taugt
    (auswahl.pruefe, nur Einträge der heutigen Regel). vorschlag je Eintrag: {wertung, beste, gefolgt} oder None."""
    con = db.user()
    try:
        rows = [dict(r) for r in con.execute("SELECT id, spiel, at, ergebnis, team, gegner, notiz, kampfart, eingesetzt, vorschlag FROM kampf WHERE spiel = ? "
                                              "ORDER BY at DESC, id DESC", (str(spiel or ""),))]
    finally:
        con.close()
    for r in rows:
        r.update({k: json.loads(r[k] or "[]") for k in ("team", "gegner", "eingesetzt")}, kampfart=r["kampfart"] or "",
                 saison=regelwerk.saison_von(r["spiel"], r["at"]))
        v = json.loads(r["vorschlag"] or "null")
        r["vorschlag"] = {"wertung": v["wertung"], "beste": v["beste"], "gefolgt": set(v["ids"]) == set(r["eingesetzt"])} if v and v["stand"] == auswahl.STAND else None
    saisons = list(dict.fromkeys(r["saison"] for r in rows if r["saison"]))
    ohne = sum(not r["kampfart"] for r in rows)
    if kampfart in smogon.DATEIEN:
        rows = [r for r in rows if r["kampfart"] == kampfart]
    if saison:
        rows = [r for r in rows if r["saison"] == saison]
    je = lambda was: [{"id": k, "kaempfe": n, "siege": w} for k, n, w in _bilanz(rows, lambda r: set(r[was]))]
    return {"rows": rows, "kaempfe": len(rows), "siege": sum(r["ergebnis"] == "sieg" for r in rows), "gegner": je("gegner"), "eigene": je("eingesetzt"),
            "auswahl": [{"ids": list(k), "kaempfe": n, "siege": w}
                        for k, n, w in _bilanz(rows, lambda r: [tuple(sorted(r["eingesetzt"]))] if len(r["eingesetzt"]) > 1 else [], 6)],
            "faustregel": auswahl.pruefe([(r["vorschlag"]["wertung"], r["ergebnis"] == "sieg", r["vorschlag"]["gefolgt"]) for r in rows if r["vorschlag"]]),
            "saisons": saisons, "ohne_kampfart": ohne}


def add_battle(body):
    """Eintrag ins Kampftagebuch: spiel, ergebnis (sieg|niederlage), team und gegner (Form-IDs), notiz, kampfart (einzel|doppel) und
    eingesetzt (die Pokémon des Teams, die gekämpft haben); mit details (Angaben je Platz) dazu die Wertung der Teamvorschau."""
    if body.get("ergebnis") not in ("sieg", "niederlage"):
        raise ValueError("ergebnis: sieg oder niederlage")
    vorschlag = _vorschlag_von(body)
    con = db.user()
    try:
        cur = con.execute("INSERT INTO kampf (spiel, at, ergebnis, team, gegner, notiz, kampfart, eingesetzt, vorschlag) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                          (str(body.get("spiel") or "")[:60], _now(), body["ergebnis"], json.dumps(_ids(body.get("team"))[:6]),
                           json.dumps(_ids(body.get("gegner"))[:6]), " ".join(str(body.get("notiz") or "").split())[:500],
                           _kampfart(body), _eingesetzt(body), vorschlag))
        con.commit()
        return {"id": cur.lastrowid}
    finally:
        con.close()


def delete_battle(body):
    con = db.user()
    try:
        con.execute("DELETE FROM kampf WHERE id = ?", (int(body.get("id") or 0),))
        con.commit()
    finally:
        con.close()
    return {"ok": True}


def delete_team(body):
    con = db.user()
    try:
        con.execute("DELETE FROM team WHERE id = ?", (int(body.get("id") or 0),))
        con.commit()
    finally:
        con.close()
    return {"ok": True}


def spieldaten():
    """Alle Spieldaten als ZIP: die gebaute Datenbank, Stand und Protokoll des Abgleichs, Einstellungen und eine Liste,
    welche Bilder, Rufe und Kartenkacheln da sind und welche fehlen. Ohne die Medien selbst und ohne eigene Daten."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        if db.has_data():
            z.write(os.path.join(db.data_dir(), "pokeapi.db"), "pokeapi.db")
        export = os.path.join(db.data_dir(), livingformdex.DATEI)
        if os.path.isfile(export):
            z.write(export, livingformdex.DATEI)
        z.writestr("abgleich.json", json.dumps(store.load_json("sync.json", {}), ensure_ascii=False, indent=1))
        z.writestr("einstellungen.json", json.dumps(abruf.load_settings(), ensure_ascii=False, indent=1))
        z.writestr("medien.json", json.dumps(abruf.media_inventory(), ensure_ascii=False, indent=1))
        z.writestr("zu-erledigen.json", json.dumps(abfragen.pruefung(), ensure_ascii=False, indent=1))
        z.writestr("LIESMICH.txt", SPIELDATEN_TEXT.format(version=sources.VERSION, tag=_now()[:10]))
    return buf.getvalue()


SPIELDATEN_TEXT = """Pokédex {version}, Spieldaten vom {tag}

pokeapi.db          SQLite-Datenbank mit allen Spieldaten (PokéAPI, Showdown, PKHeX, Spawnpunkte, gepflegte Ergänzungen)
living-form-dex.json   Editionsbelege des letzten erfolgreichen Exports (falls vorhanden)
abgleich.json       Stand und Protokoll des letzten Abgleichs
einstellungen.json  Zeitplan und Bilder-Schalter
medien.json         je Bildart: erwartet, vorhanden, fehlende Nummern, bei der Quelle nicht vorhanden
zu-erledigen.json   Abweichungen zwischen PokéAPI und Showdown mit der Entscheidung dazu

Nicht enthalten: die Bilder, Rufe und Kartenkacheln selbst und eigene Daten (Teams, Favoriten, Gefangene);
die stehen in der Sicherung.
"""


def answer(body):
    """Antwort auf den Auftrag aus „Zu erledigen“: mit dry nur Vorschau, sonst Entscheidungen übernehmen."""
    res = aufgaben.parse(str(body.get("text") or ""), abfragen.pruefung())
    if not body.get("dry"):
        con = db.user()
        try:
            for r in res["uebernehmen"]:
                con.execute("INSERT OR REPLACE INTO entscheidung VALUES (?, ?, ?, ?)", ("pruefung", r["key"], r["wert"], _now()))
            con.commit()
        finally:
            con.close()
        res["gespeichert"] = len(res["uebernehmen"])
    return res


def decide(body):
    art = str(body.get("art") or "")
    key = str(body.get("schluessel") or "")[:200]
    wert = str(body.get("wert") or "")[:40]
    if art not in ("pruefung",) or not key:
        raise ValueError("Unbekannte Entscheidung")
    if wert not in ("", "pokeapi", "showdown", "egal"):
        raise ValueError("Wert: pokeapi, showdown oder egal")
    con = db.user()
    try:
        if wert:
            con.execute("INSERT OR REPLACE INTO entscheidung VALUES (?, ?, ?, ?)", (art, key, wert, _now()))
        else:
            con.execute("DELETE FROM entscheidung WHERE art = ? AND schluessel = ?", (art, key))
        con.commit()
    finally:
        con.close()
    return {"ok": True}


def meta(w=zugang.Wer(False, True, "", None), b=None):
    """Grunddaten für die Oberfläche, einmal beim Laden und nach einem Abgleich. Seit 0.58.0 ohne die Versionsgeschichte
    (vorher „neu“: rund 50 KB bei jeder Abfrage); die holt die Oberfläche bei Bedarf über /api/neuigkeiten.
    w: wer fragt (zugang.wer). Gäste bekommen von den Einstellungen nur den Abstand der Abgleiche (Kopfzeile: Stand veraltet),
    dazu ihren eigenen Stand (b, bereich.finde)."""
    einst = abruf.load_settings()
    return {"app": "pokedex", "version": sources.VERSION, "has_data": db.has_data(), **abfragen.meta(),
            "spiele": abfragen.games(), "einstellungen": einst if w.admin else {"tage": einst["tage"]}, "abgleich": abruf.brief(),
            "aktionen": abfragen.laufende_aktionen(), "zugang": zugang.kurz(w), "platz_knapp": abruf.platz_knapp() if w.admin else None,
            "bereich": None if w.admin else bereich.sicht(b)}


def stand():
    """Schlanker Stand für die regelmäßige Abfrage während eines Abgleichs (/api/stand): Version, ob es Daten gibt,
    und der Lauf in wenigen Feldern. Wenige hundert Byte statt der ganzen Grunddaten."""
    return {"version": sources.VERSION, "has_data": db.has_data(), "abgleich": abruf.brief()}


def neuigkeiten(version=None):
    """Versionsgeschichte [[Version, Datum, [Punkte]]]; mit version nur dieser Eintrag (für „Neu in Version …“)."""
    return [n for n in sources.NEUIGKEITEN if version is None or n[0] == version]


_STATIC = {}
_STATIC_LOCK = threading.Lock()


def _etag(*parts):
    h = hashlib.sha256()
    for x in parts:
        h.update(x if isinstance(x, bytes) else str(x).encode("utf-8"))
        h.update(b"\0")
    return '"' + h.hexdigest()[:20] + '"'


def static_file(rel):
    """Eine Datei der Oberfläche: (Inhalt, gepackt, ETag). Einmal gelesen und gepackt, solange die Datei sich nicht
    ändert (Änderungszeit und Größe); vorher las und packte der Server sie bei jedem Abruf neu."""
    path = os.path.join(STATIC, rel)
    stt = os.stat(path)
    key = (stt.st_mtime_ns, stt.st_size)
    hit = _STATIC.get(rel)
    if hit and hit[0] == key:
        return hit[1:]
    with _STATIC_LOCK:
        with open(path, "rb") as f:
            body = f.read()
        got = (key, body, gzip.compress(body, compresslevel=9), _etag(body))
        _STATIC[rel] = got
        return got[1:]


def static_tag(rel):
    """Kennung für die Adresse einer Datei der Oberfläche: Prüfsumme des Inhalts. Die Adresse ändert sich genau dann, wenn
    sich der Inhalt ändert; deshalb darf der Browser sie unbegrenzt behalten. Ab 0.99.95 ohne die Version: Nach einem
    Update lädt der Browser nur die geänderten Dateien neu, nicht alle."""
    return static_file(rel)[2][1:13]


def skripte(html=None):
    """Die Skripte der Oberfläche in der Reihenfolge, in der index.html sie lädt (js/<name>.js)."""
    if html is None:
        html = static_file("index.html")[0].decode("utf-8")
    return re.findall(r'<script src="(js/[a-z-]+\.js)"></script>', html)


def index_page():
    """index.html mit den Adressen von CSS und JS samt Kennung (static_tag): (Inhalt, gepackt, ETag)."""
    body, _, _ = static_file("index.html")
    text = body.decode("utf-8")
    tags = {rel: static_tag(rel) for rel in ("style.css", *skripte(text))}
    key = ("index", body, tuple(tags.values()))
    hit = _STATIC.get("/")
    if hit and hit[0] == key:
        return hit[1:]
    page = text.replace('href="style.css"', f'href="style.css?v={tags["style.css"]}"')
    for rel in tags:
        if rel.startswith("js/"):
            page = page.replace(f'src="{rel}"', f'src="{rel}?v={tags[rel]}"')
    page = page.encode("utf-8")
    got = (key, page, gzip.compress(page, compresslevel=9), _etag(page))
    _STATIC["/"] = got
    return got[1:]


IMMUTABLE = "public, max-age=31536000, immutable"


# ------------------------------------------------------------------ HTTP

_GZ = {}                    # gepackte Karten aus _map_body: {id(Inhalt): (Inhalt, gepackt)}, _send packt sie nicht neu


_WARM = set()


def _prewarm(d):
    """Die Karten eines Spiels im Hintergrund zusammenführen und packen, sobald die Oberfläche die Liste holt: der
    Wechsel zwischen ihnen wartet dann nicht mehr auf den Server."""
    key = (d["spiel"], d.get("am"), len(d["karten"]))
    if key in _WARM:
        return
    _WARM.add(key)

    def run():
        for m in d["karten"][:abfragen.MERGED_MAX - 2]:
            try:
                t0 = time.time()
                body = _map_body(m, d["spiel"], d["am"])
                print(f"Karte bereit: {d['spiel']}/{m.get('slug')} in {time.time() - t0:.1f} s, "
                      f"{len(body) // 1024} KB", file=sys.stderr, flush=True)
            except Exception as e:
                fehler.melden(e, f"Karte vorbereiten: {m.get('slug')}", "karte")
    threading.Thread(target=run, daemon=True, name="karten-vorbereiten").start()


_MAPBODY = {}
_MAPBODY_LOCK = threading.Lock()


def _map_body(m, spiel, am):
    """0.53: eine zusammengeführte Karte als JSON (und gepackt), gespeichert im Datenordner (kartencache/): die Punkte
    ändern sich nur mit einem Abgleich oder einer neuen Version, also rechnet der Server sie nur dann neu, nicht nach
    jedem Neustart. Schlüssel: Spiel, Karte, Stand der Karte, Stand von pokeapi.db, Version."""
    key = json.dumps([spiel, m.get("slug"), m.get("id"), am, abfragen._stamp(), sources.VERSION])
    hit = _MAPBODY.get(key)
    if hit:
        return hit
    with _MAPBODY_LOCK:
        hit = _MAPBODY.get(key)
        if hit:
            return hit
        folder = os.path.join(db.data_dir(), "kartencache")
        name = re.sub(r"[^a-z0-9-]+", "_", f"{spiel}__{m.get('slug') or m.get('id')}".lower())
        path = os.path.join(folder, name + ".json.gz")
        body = None
        try:
            with open(path + ".key", encoding="utf-8") as f:
                if f.read() == key:
                    with open(path, "rb") as g:
                        gz = g.read()
                    body = gzip.decompress(gz)
        except (OSError, EOFError, ValueError):
            body = None
        if body is None:
            body = json.dumps(abfragen.mg_map(m, spiel, am), ensure_ascii=False).encode("utf-8")
            gz = gzip.compress(body, compresslevel=6)
            try:
                os.makedirs(folder, exist_ok=True)
                with open(path + ".tmp", "wb") as g:
                    g.write(gz)
                os.replace(path + ".tmp", path)
                with open(path + ".key", "w", encoding="utf-8") as f:
                    f.write(key)
            except OSError as e:
                print("Kartencache:", e, file=sys.stderr)
        while len(_MAPBODY) >= 12:
            _MAPBODY.pop(next(iter(_MAPBODY)))
        _MAPBODY[key] = body
        if len(_GZ) >= 16:
            _GZ.clear()
        _GZ[id(body)] = (body, gz)
        return body


NEED_FILE = "bedarf.json"           # {"karten": Spiel}: für welches Spiel zuletzt Karten geöffnet wurden
_NEED = {}


def map_need(spiel=None):
    """0.58.1: Vorbereiten nach Bedarf. Mit spiel: merken, dass für dieses Spiel Karten geöffnet wurden (geschrieben wird
    nur, wenn es ein anderes ist als zuletzt). Ohne: das zuletzt gemerkte Spiel oder "", auch nach einem Neustart."""
    if _NEED.get("dir") != store.DATA_DIR:
        got = store.load_json(NEED_FILE, {}).get("karten")
        _NEED.update(dir=store.DATA_DIR, karten=got if isinstance(got, str) and re.fullmatch(r"[a-z0-9-]{1,40}", got) else "")
    if spiel and spiel != _NEED["karten"] and re.fullmatch(r"[a-z0-9-]{1,40}", spiel):
        _NEED["karten"] = spiel
        try:
            store.save_json(NEED_FILE, {"karten": spiel})
        except OSError as e:
            fehler.melden(e, "Bedarf merken", "server")
    return _NEED["karten"]


def _warm_once():
    """Die Karten des Spiels vorbereiten, für das zuletzt Karten geöffnet wurden. Gibt das Spiel zurück oder ""."""
    spiel = map_need()
    if not spiel:
        return ""
    try:
        d = abruf.mg_maps(spiel)
        if d:
            _prewarm(d)
            return spiel
    except Exception as e:
        fehler.melden(e, f"Karten vorbereiten: {spiel}", "karte")
    return ""


_KATALOG_ANTWORT = [None]        # (Katalog, JSON, gepackt, ETag): ein Tupel, damit kein Faden eine halbe Fassung liest


def _katalog_antwort():
    """0.99.19: Der Katalog des Living-Dex-Planers (rund 1,5 MB JSON) einmal je Stand als JSON, gepackt und mit ETag.
    Vorher schrieb und packte der Server ihn bei jedem Öffnen des Planers neu und der Browser las ihn jedes Mal ganz;
    jetzt fragt der Browser mit ETag nach und bekommt 304. None ohne Spieldaten."""
    d = abfragen.livingdex_katalog()
    if not d:
        return None
    got = _KATALOG_ANTWORT[0]
    if got is None or got[0] is not d:
        body = json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        got = (d, body, gzip.compress(body, compresslevel=6), _etag(body))
        _KATALOG_ANTWORT[0] = got
    return got[1:]


def _katalog_vorbereiten():
    """0.99.19: Den Katalog nach dem Start und nach einem Abgleich vorbereiten (im Hintergrund, über _warm_loop), damit das
    erste Öffnen des Planers nicht auf ihn wartet (auf einem kleinen Server einige Sekunden). Ändert sich nichts, kostet
    das nur einen Blick auf die Änderungszeiten der Quellen."""
    try:
        _katalog_antwort()
    except Exception as e:
        fehler.melden(e, "Planer-Katalog vorbereiten", "server")


def _warm_loop():
    """Nach dem Start und nach jedem Abgleich (neuer Stand der Karten) die Karten vorbereiten, damit das erste Öffnen
    nicht auf das Zusammenführen wartet. Seit 0.58.1 nach Bedarf: nur für das Spiel, dessen Karten zuletzt geöffnet
    wurden (map_need), statt immer für Legenden: Arceus; ohne Bedarf wird nichts vorbereitet. Prüft alle 5 Minuten;
    ist alles bereit, kostet das nichts."""
    try:
        abfragen.data()
    except Exception as e:
        fehler.melden(e, "Spieldaten laden", "server", immer=True)
    while True:
        _katalog_vorbereiten()
        _warm_once()
        time.sleep(300)


def _no_constant(name):
    """0.56.1: Infinity und NaN sind kein JSON. Python läse sie trotzdem, speicherte sie (etwa als Gewicht eines Teams)
    und schriebe sie wieder aus; der Browser kann die Antwort dann nicht mehr lesen."""
    raise ValueError(f"Zahl erwartet, nicht {name}")


# Kopfzeile einer Antwort, bei deren Berechnung etwas gescheitert ist: JSON [[Stelle, Art], …], höchstens fünf.
# Die Antwort kommt trotzdem (mit dem, was lesbar war); die Oberfläche zeigt in der Ansicht einen Hinweis
FEHLER_KOPF = "X-Pokedex-Fehler"

# Gast-Modus (app/zugang.py, 0.99.73): Was darf ein Gast? Drei Klassen, jeder Weg unter /api/ steht in genau einer (Test
# Gast). Was hier fehlt, ist für Gäste gesperrt; ohne Gast-Modus gilt keine dieser Listen.
# - frei: lesen und rechnen, ohne etwas zu speichern,
# - eigen: ändert oder sichert den Spielstand (Teams, Marken, Jagden …); ein Gast nur seinen eigenen (app/bereich.py, 0.99.74),
# - admin: Einstellungen, Abgleich, Sicherung, Protokolle, Entscheidungen.
zugang.einrichten("Pokédex", "pokedex_geraet")
GAST_FREI = frozenset("/api/" + w for w in (
    "zugang bereich meta stand neuigkeiten pokemon attacken items typen teams favoriten gefangen schillernd alpha gefunden shinysperre "
    "smogon regelwerk mapgenie fortschritt eikette home livingdex livingdex/sammlung tausch jagd nuzlocke fehlt gebiete sammeln tmorte raids "
    "go/team go/attacken go/aktuell pokopia/ditto pokopia/habitate pokopia/bewohner pokopia/challenges pokopia/wuensche trainer "
    "auftraege kampftagebuch").split())
GAST_FREI_MUSTER = re.compile(r"/api/(karte/[a-z]{4,30}|pokemon/\d{1,6}(/attacken)?)")
ADMIN_LESEN = frozenset("/api/" + w for w in (
    "spieldaten aufgabe status statuskarte diag diag/proben fehler pruefung speicher kacheln/umwandeln melden").split())
EIGEN_LESEN = frozenset({"/api/export"})
GAST_FREI_POST = frozenset("/api/" + w for w in (
    "zugang bereich team/bewerten team/vorschlag team/optimieren team/gegner team/gefangen team/import team/doppel team/einzel team/auswahl team/export "
    "schaden schaden/uebersicht schaden/gegen effort effort/team werte").split())
EIGEN_POST = frozenset("/api/" + w for w in (
    "teams teams/loeschen favoriten gefangen schillernd alpha gefunden kampftagebuch kampftagebuch/loeschen jagd jagd/zaehlen "
    "jagd/loeschen nuzlocke nuzlocke/begegnung nuzlocke/loeschen uebertragen restore").split())
ADMIN_POST = frozenset("/api/" + w for w in (
    "entscheidung antwort einstellungen abgleich diag fehler/leeren waechter/erledigt wiederherstellung leistung "
    "kacheln/umwandeln melden/einstellen melden/test").split())
# Sicherung herunterladen und einlesen meint immer den eigenen Stand, auch während der Gast den fremden ansieht
IMMER_EIGEN = frozenset(("/api/export", "/api/restore"))
GAST_RUMPF_MAX = 2_000_000           # Einlesen eines Gastes: ein voller Stand (1 MB) als JSON


def gast_darf(schreiben, path, b=None):
    """Darf ein Gast diesen Weg? Außerhalb von /api/ liegen nur die Oberfläche, Bilder und das Lebenszeichen. b: sein eigener
    Stand (bereich.finde); in den darf er schreiben, während er ihn ansieht."""
    if path in (EIGEN_POST if schreiben else EIGEN_LESEN):
        return bool(b) and (b.sicht == bereich.EIGEN or path in IMMER_EIGEN)
    if schreiben:
        return path in GAST_FREI_POST
    return not path.startswith("/api/") or path in GAST_FREI or bool(GAST_FREI_MUSTER.fullmatch(path))


PACKEN_AB = 1_400                   # Bytes: darunter passt die Antwort in ein Paket, Packen spart dann nichts
# Lesewege, deren Antwort der Browser nicht aufhebt: Zugang und Stände; dazu alles, was nur der Admin liest (steht nicht in GAST_FREI)
OHNE_ABLAGE = frozenset({"/api/zugang", "/api/bereich", "/api/stand"})


class Handler(BaseHTTPRequestHandler):
    server_version = "pokedex"
    protocol_version = "HTTP/1.1"    # Verbindungen bleiben offen: die vielen Kacheln der Karte kommen ohne neuen Aufbau
    timeout = 60                     # ungenutzte Verbindungen schließen
    # 0.59.0: Kopfzeilen und Inhalt gehen als zwei Pakete hinaus. Ohne TCP_NODELAY hielt der Kern das zweite zurück, bis der
    # Browser das erste bestätigt hatte (Nagle trifft auf verzögerte Bestätigung): jede Antwort kam rund 40 ms später an.
    disable_nagle_algorithm = True
    _cookie = None                   # Set-Cookie für die laufende Antwort (Gast-Modus)
    _bereich = None                  # der eigene Stand des Gastes, der gerade fragt (bereich.finde)

    def log_message(self, fmt, *args):
        pass

    def _not_modified(self, etag):
        """Hat der Browser genau diesen Stand schon (If-None-Match)?"""
        got = self.headers.get("If-None-Match") or ""
        return bool(etag) and etag in [x.strip().removeprefix("W/") for x in got.split(",")]

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None, gz=None):
        """Antwort senden. extra: weitere Kopfzeilen; mit „ETag“ und passender Anfrage geht 304 ohne Inhalt.
        gz: der Inhalt schon gepackt (Dateien der Oberfläche)."""
        extra = dict(extra or {})
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            weg = self.path.partition("?")[0]
            if (code == 200 and not extra and self.command == "GET" and len(body) > PACKEN_AB and weg not in OHNE_ABLAGE
                    and (weg in GAST_FREI or GAST_FREI_MUSTER.fullmatch(weg))):
                # 0.99.96 für alle Listen und Einzelheiten (0.99.95 nur Items und Attacken): ETag aus dem Inhalt. Der Browser fragt
                # weiter jedes Mal nach, bekommt aber 304, solange sich nichts geändert hat, statt alles noch einmal zu laden
                extra = {"Cache-Control": "no-cache", "ETag": _etag(body)}
        got = fehler.ende()
        if got:                           # Teile der Antwort fehlen: der Browser erfährt es und behält diese Fassung nicht
            extra.pop("ETag", None)
            extra["Cache-Control"] = "no-store"
            extra[FEHLER_KOPF] = json.dumps([[g["wo"], g["art"]] for g in got])
        if code == 200 and self._not_modified(extra.get("ETag")):
            self.send_response(304)
            self.send_header("ETag", extra["ETag"])
            self.send_header("Cache-Control", extra.get("Cache-Control", "no-cache"))
            self.send_header("Vary", "Accept-Encoding")
            if self._cookie:
                self.send_header("Set-Cookie", self._cookie)
            if self.close_connection:
                self.send_header("Connection", "close")
            self.end_headers()
            return
        packed = len(body) > PACKEN_AB and ctype.startswith(("application/json", "text/")) and "gzip" in (self.headers.get("Accept-Encoding") or "")
        if packed and gz is not None:
            body = gz
        elif packed:
            hit = _GZ.get(id(body))
            if hit and hit[0] is body:
                body = hit[1]
            else:
                body = gzip.compress(body, compresslevel=5)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if packed:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", extra.pop("Cache-Control", "no-store"))
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if self.close_connection:
            self.send_header("Connection", "close")
        for k, v in extra.items():
            self.send_header(k, v)
        if self._cookie:
            self.send_header("Set-Cookie", self._cookie)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _body(self, limit=200_000):
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise ValueError("nur application/json")
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > limit:
            raise ValueError("zu groß")
        body = json.loads(self.rfile.read(n) or b"{}", parse_constant=_no_constant)
        if not isinstance(body, dict):
            raise ValueError("JSON-Objekt erwartet")
        return body

    def _foreign(self):
        if host_allowed(self.headers.get("Host")):
            return False
        self.close_connection = True
        self._send(421, {"error": "Unbekannte Adresse. Erlaubte Namen stehen in ALLOWED_HOSTS (siehe README)."})
        return True

    def _wer(self, path):
        """Wer fragt (zugang.wer)? None: als Gast abgelehnt, die Antwort 403 ist schon hinaus. Bilder und die Dateien der
        Oberfläche stehen jedem offen, dafür liest der Server nichts nach. Wählt auch, welchen Stand db.user() meint."""
        self._cookie = self._bereich = None     # die Verbindung bleibt offen: nichts von der vorigen Anfrage
        db.waehle(None)
        if not path.startswith("/api/"):
            return zugang.Wer(False, False, "", None)
        w = zugang.wer(self.headers.get("Cookie"))
        self._cookie = w.kopf
        schreiben = self.command == "POST"
        if w.admin:
            return w
        b, self._cookie = bereich.finde(self.headers.get("Cookie"))
        self._bereich = b
        if gast_darf(schreiben, path, b):
            if b and (b.sicht == bereich.EIGEN or path in IMMER_EIGEN):
                db.waehle(b.pfad)
            return w
        n = int(self.headers.get("Content-Length") or 0)
        if schreiben and 0 < n <= 200_000:
            self.rfile.read(n)           # sonst bräche die Verbindung ab, bevor der Browser die Antwort liest
        self.close_connection = schreiben
        if path in (EIGEN_POST if schreiben else EIGEN_LESEN):      # die Oberfläche fragt dann nach einem eigenen Stand (js/bereich.js)
            self._send(403, {"error": "Du siehst einen fremden Stand. Als Gast kannst du ihn nicht ändern.", "gast": "eigen",
                             "bereich": bereich.sicht(b)})
        else:
            self._send(403, {"error": "Das geht nur an einem freigeschalteten Gerät.", "gast": "admin"})
        return None

    def _file(self, path, cache="no-cache"):
        """Eine Datei aus dem Datenordner (Bild, Kachel, Ton). ETag aus Änderungszeit und Größe: Nach Ablauf der
        Frist fragt der Browser nach und bekommt 304, ohne dass der Server die Datei liest."""
        stt = os.stat(path)
        extra = {"Cache-Control": cache, "ETag": f'"{stt.st_mtime_ns:x}-{stt.st_size:x}"'}
        ctype = TYPES.get(os.path.splitext(path)[1], "application/octet-stream")
        if self._not_modified(extra["ETag"]):
            return self._send(200, b"", ctype, extra)
        with open(path, "rb") as f:
            self._send(200, f.read(), ctype, extra)

    def _static(self, rel, q):
        """Datei der Oberfläche: einmal gelesen und gepackt. Trägt die Adresse die Kennung des jetzigen Inhalts
        (?v=…, von index.html gesetzt), darf der Browser sie unbegrenzt behalten; sonst fragt er mit ETag nach."""
        body, gz, etag = static_file(rel)
        fresh = q.get("v") == static_tag(rel)
        self._send(200, body, TYPES.get(os.path.splitext(rel)[1], "application/octet-stream"),
                   {"Cache-Control": IMMUTABLE if fresh else "no-cache", "ETag": etag}, gz=gz)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        split = urllib.parse.urlsplit(self.path)
        path = split.path
        q = {k: v[0] for k, v in urllib.parse.parse_qs(split.query).items()}
        if self._foreign():
            return
        fehler.beginne()
        try:
            w = self._wer(path)
            if not w:
                return
            if path in ("/", "/index.html"):
                # 0.48.6: CSS und JS mit der Version in der Adresse, damit der Browser nach einem Update nie alte Dateien nimmt;
                # 0.58.0: dazu die Prüfsumme des Inhalts, die Seite selbst mit ETag (304, wenn sich nichts geändert hat)
                page, gz, etag = index_page()
                self._send(200, page, "text/html; charset=utf-8", {"Cache-Control": "no-cache", "ETag": etag}, gz=gz)
            elif re.fullmatch(r"/(style\.css|icon\.svg|js/[a-z-]+\.js)", path) and os.path.isfile(os.path.join(STATIC, path[1:])):
                self._static(path[1:], q)
            elif m := re.fullmatch(r"/cover/([a-z0-9-]{1,80}\.(?:png|jpg))", path):
                f = os.path.join(db.data_dir(), "cover", m.group(1))
                if os.path.isfile(f):
                    self._file(f)
                else:
                    self._send(404, {"error": "kein Cover"})
            elif m := re.fullmatch(r"/(sprites|artwork)/(\d{1,6})\.png", path):
                # Artwork fehlt (noch nicht geladen): das kleine Sprite statt dessen
                for kind in ((m.group(1), "sprites") if m.group(1) == "artwork" else ("sprites",)):
                    f = os.path.join(db.data_dir(), kind, f"{int(m.group(2))}.png")
                    if os.path.isfile(f):
                        self._file(f, "max-age=604800")
                        break
                else:
                    self._send(404, {"error": "kein Bild"})
            elif m := re.fullmatch(r"/(shiny|shinyart|anim|rufe|itembild|formen)/(\d{1,6})", path):
                # Item-Bilder: das große von Serebii, wenn es da ist
                kinds = ("itemhq", "itembild") if m.group(1) == "itembild" else (m.group(1),)
                f = next((os.path.join(db.data_dir(), k, m.group(2) + e) for k in kinds for e in (".png", ".gif", ".mp3", ".ogg")
                          if os.path.isfile(os.path.join(db.data_dir(), k, m.group(2) + e))), None)
                if f:
                    self._file(f, "max-age=604800")
                else:
                    self._send(404, {"error": "nicht geladen"})
            elif m := re.fullmatch(r"/(pokopiaitem|pokopiahabitat)/([a-z0-9_-]{1,80})", path):       # 0.99.41: Items, 0.99.53: Habitate von Pokopia (Serebii)
                f = os.path.join(db.data_dir(), m.group(1), m.group(2) + ".png")
                if os.path.isfile(f):
                    self._file(f, "max-age=604800")
                else:
                    self._send(404, {"error": "nicht geladen"})
            elif m := re.fullmatch(r"/karten/([a-z]{4,30})/(\d)-(\d{1,2})-(\d{1,2})\.png", path):
                f = os.path.join(db.data_dir(), "karten", m.group(1), f"{m.group(2)}-{m.group(3)}-{m.group(4)}.png")
                if m.group(1) in abruf.PLA_MAPS and os.path.isfile(f):
                    self._file(f, "max-age=604800")
                else:
                    self._send(404, {"error": "keine Kachel"})
            elif path == f"/karten/{altissimo.VILLAGE}/bild.png":
                f = os.path.join(db.data_dir(), "karten", altissimo.VILLAGE, "bild.png")
                if os.path.isfile(f):
                    self._file(f, "max-age=604800")
                else:
                    self._send(404, {"error": "kein Kartenbild"})
            elif m := re.fullmatch(r"/mgkachel/([a-z0-9-]{2,60})/([a-z0-9-]{1,60})/(\d{1,2})/(\d{1,6})/(\d{1,6})", path):
                f = abruf.mg_tile(m.group(1), m.group(2), *(int(m.group(i)) for i in (3, 4, 5)))
                if f:
                    self._file(f, "max-age=2592000")
                else:                # fehlende Kacheln (Rand, Meer) fragt der Browser eine Stunde nicht wieder
                    self._send(404, {"error": "keine Kachel"}, extra={"Cache-Control": "max-age=3600"})
            elif m := re.fullmatch(r"/mgbild/([a-z0-9-]{2,60})/([a-z0-9-]{1,60})/(\d{1,5})", path):
                f = abruf.mg_image(m.group(1), m.group(2), int(m.group(3)))
                if f:
                    self._file(f, "max-age=2592000")
                else:
                    self._send(404, {"error": "kein Ortsbild"}, extra={"Cache-Control": "max-age=3600"})
            elif path == "/api/speicher":
                self._send(200, abruf.disk_usage(force=q.get("neu") == "1"))
            elif path == "/api/kacheln/umwandeln":
                d = abruf.tile_convert_state(q.get("spiel", ""), q.get("karte", ""))
                self._send(200 if d else 404, d or {"error": "keine Karte zum Umwandeln"})
            elif path == "/api/regelwerk":
                self._send(200, regelwerk.stand(q.get("spiel")) or {})
            elif path == "/api/smogon":
                self._send(200, abfragen.smogon_view(q.get("spiel"), q.get("art")))
            elif path == "/api/mapgenie":
                d = abruf.mg_maps(q.get("spiel"))
                if d and q.get("karte"):
                    m = next((m for m in d["karten"] if m["slug"] == q["karte"]), None)
                    if m:
                        # dieselbe Karte im selben Stand: 304 statt mehrerer hundert KB (Schlüssel wie der Kartencache)
                        tag = _etag("karte", d["spiel"], m.get("slug"), m.get("id"), d["am"], abfragen._stamp(), sources.VERSION)
                        if self._not_modified(tag):
                            self._send(200, b"", extra={"Cache-Control": "no-cache", "ETag": tag})
                        else:
                            self._send(200, _map_body(m, d["spiel"], d["am"]), extra={"Cache-Control": "no-cache", "ETag": tag})
                    else:
                        self._send(404, {"error": "keine Karte"})
                else:
                    self._send(200, {"karten": [{"slug": m["slug"], "titel": m["titel"], "orte": len(m["orte"])} for m in (d or {}).get("karten", [])],
                                     "kacheln": abruf.mg_status()})
                    if d and w.admin:                   # ein Gast bestimmt nicht, welches Spiel der Server vorbereitet
                        map_need(q.get("spiel"))        # der Bedarf: nach dem nächsten Start bereitet der Server diese Karten vor
                        _prewarm(d)
            elif path == "/api/fortschritt":
                d = abfragen.fortschritt(q)
                self._send(200 if d else 404, d or {"error": "keine Spieldaten"})
            elif path == "/api/eikette":
                if not all(re.fullmatch(r"\d{1,6}", q.get(k, "")) for k in ("id", "attacke")):
                    self._send(400, {"error": "id und attacke: Zahlen"})
                else:
                    d = abfragen.eikette(q)
                    self._send(200 if d else 404, d or {"error": "Pokémon, Attacke oder Spiel nicht gefunden"})
            elif path == "/api/home":
                d = abfragen.home_boxen(q)
                self._send(200 if d else 404, d or {"error": "keine Spieldaten"})
            elif path == "/api/livingdex/sammlung":
                self._send(200, abfragen.livingdex_sammlung())
            elif path == "/api/livingdex":
                if split.query:
                    self._send(400, {"error": "Der Katalog erwartet keine Auswahlparameter."})
                else:
                    got = _katalog_antwort()
                    if got:
                        self._send(200, got[0], extra={"Cache-Control": "no-cache", "ETag": got[2]}, gz=got[1])
                    else:
                        self._send(404, {"error": "keine Spieldaten"})
            elif path == "/api/tausch":
                d = abfragen.tauschliste(q)
                self._send(200 if d else 404, d or {"error": "keine Spieldaten"})
            elif path == "/api/jagd":
                self._send(200, jagd.ansicht(q))
            elif path == "/api/nuzlocke":
                if q.get("lauf") and not re.fullmatch(r"\d{1,9}", q["lauf"]):
                    self._send(400, {"error": "lauf: eine Zahl"})
                else:
                    self._send(200, nuzlocke.ansicht(q))
            elif path == "/api/fehlt":
                d = abfragen.missing(q)
                self._send(200 if d else 404, d or {"error": "kein Spiel"})
            elif path == "/api/gebiete":
                d = abfragen.areas(q)
                self._send(200 if d else 404, d or {"error": "keine Gebiete"})
            elif m := re.fullmatch(r"/api/karte/([a-z]{4,30})", path):
                d = abfragen.map_data(m.group(1), q)
                self._send(200 if d else 404, d or {"error": "keine Karte"})
            elif path == "/anmelden":
                self._send(200, zugang.SEITE, "text/html; charset=utf-8")
            elif path == "/healthz":
                ok, grund = statuskarte.gesund()
                self._send(200 if ok else 503, {"ok": ok, "why": grund, "version": sources.VERSION})
            elif path == "/api/meta":
                self._send(200, meta(w, self._bereich))
            elif path == "/api/zugang":
                self._send(200, zugang.sicht(w))
            elif path == "/api/bereich":
                self._send(200, bereich.uebersicht() if w.admin else bereich.sicht(self._bereich))
            elif path == "/api/stand":
                self._send(200, stand())
            elif path == "/api/neuigkeiten":
                # ändert sich nur mit der Version: der Browser fragt mit ETag nach und bekommt 304
                self._send(200, neuigkeiten(q.get("version")), extra={"Cache-Control": "no-cache", "ETag": _etag("neu", sources.VERSION, q.get("version"))})
            elif path == "/api/pokemon":
                self._send(200, abfragen.search(q))
            elif m := re.fullmatch(r"/api/pokemon/(\d{1,6})/attacken", path):
                d = abfragen.moves_of(int(m.group(1)), q)
                self._send(200 if d else 404, d or {"error": "Pokémon nicht gefunden"})
            elif m := re.fullmatch(r"/api/pokemon/(\d{1,6})", path):
                d = abfragen.detail(int(m.group(1)), q)
                self._send(200 if d else 404, d or {"error": "Pokémon nicht gefunden"})
            elif path == "/api/attacken":
                self._send(200, abfragen.move_list(q))
            elif path == "/api/items":
                self._send(200, abfragen.item_list(q))
            elif path == "/api/typen":
                self._send(200, abfragen.type_chart(q))
            elif path == "/api/teams":
                self._send(200, teams())
            elif path == "/api/favoriten":
                self._send(200, favorites(q.get("spiel")))
            elif path == "/api/gefangen":
                self._send(200, marked("gefangen", q.get("spiel")))
            elif path == "/api/schillernd":
                self._send(200, marked("schillernd", q.get("spiel")))
            elif path == "/api/sammeln":
                d = abruf.mg_maps(q.get("spiel"))
                self._send(200, abfragen.collectibles(d, lambda m: json.loads(_map_body(m, d["spiel"], d["am"])),
                                                      found(d["spiel"]) if d else {}))
            elif path == "/api/tmorte":
                d = abruf.mg_maps(q.get("spiel"))
                self._send(200, abfragen.tm_places(d, lambda m: json.loads(_map_body(m, d["spiel"], d["am"]))))
            elif path == "/api/shinysperre":
                self._send(200, abfragen.shiny_locks(q.get("spiel")))
            elif path == "/api/alpha":
                self._send(200, {"ids": marked("alpha", q.get("spiel")), "moeglich": abfragen.alpha_possible(q.get("spiel"))})
            elif path == "/api/gefunden":
                self._send(200, found(q.get("spiel"), q.get("karte")))
            elif path == "/api/raids":
                self._send(200, abfragen.raid_list(q))
            elif path == "/api/go/team":
                self._send(200, abfragen.go_team(q))
            elif path == "/api/go/attacken":
                self._send(200, abfragen.go_attacken(q))
            elif path == "/api/go/aktuell":
                self._send(200, abfragen.go_aktuell(q))
            elif path == "/api/pokopia/ditto":
                self._send(200, abfragen.ditto_attacken(q))
            elif path == "/api/pokopia/habitate":
                self._send(200, abfragen.pokopia_habitate(q))
            elif path == "/api/pokopia/bewohner":
                self._send(200, abfragen.pokopia_bewohner(q))
            elif path == "/api/pokopia/challenges":
                self._send(200, abfragen.pokopia_challenges(q))
            elif path == "/api/pokopia/wuensche":
                self._send(200, abfragen.pokopia_wuensche(q))
            elif path == "/api/trainer":
                self._send(200, abfragen.trainer_list(q))
            elif path == "/api/auftraege":
                self._send(200, abfragen.request_list(q))
            elif path == "/api/kampftagebuch":
                self._send(200, battle_log(q.get("spiel"), q.get("kampfart"), q.get("saison")))
            elif path == "/api/export":
                day = _now()[:10]
                if w.admin and q.get("stand"):       # der Stand eines Gastes, aus der Verwaltung (0.99.75)
                    p = bereich.pfad(q["stand"])
                    if not p:
                        self._send(404, {"error": "Diesen Stand gibt es nicht mehr."})
                        return
                    db.waehle(p)
                self._send(200, export(), extra={"Content-Disposition": f'attachment; filename="pokedex-daten-{day}.json"'})
            elif path == "/api/spieldaten":
                self._send(200, spieldaten(), "application/zip",
                           {"Content-Disposition": f'attachment; filename="pokedex-spieldaten-{_now()[:10]}.zip"'})
            elif path == "/api/aufgabe":
                self._send(200, aufgaben.task(abfragen.pruefung()))
            elif path == "/api/status":
                self._send(200, abruf.status())
            elif path == "/api/statuskarte":
                self._send(200, statuskarte.karte())
            elif path == "/api/melden":
                self._send(200, melden.zeigen())
            elif path == "/api/diag":
                with _diag_lock:
                    st = DIAG["stand"]
                    self._send(200, {k: v for k, v in DIAG.items() if k not in ("proben", "stand")} | {"proben": len(DIAG["proben"]),
                               "gesamt": st.get("gesamt", 0), "fertig": st.get("fertig", 0), "laeuft": list(st.get("laeuft", []))[:4]})
            elif path == "/api/diag/proben":
                with _diag_lock:
                    body = {"app": "pokedex", "version": sources.VERSION, "proben": dict(DIAG["proben"])}
                self._send(200, body, extra={"Content-Disposition": f'attachment; filename="pokedex-proben-{_now()[:10]}.json"'})
            elif path == "/api/fehler":
                self._send(200, {"fehler": fehler.liste(), "max": fehler.MAX})
            elif path == "/api/pruefung":
                self._send(200, abfragen.pruefung())
            else:
                self._send(404, {"error": "nicht gefunden"})
        except Exception as e:
            self._fail(path, e)

    def _zugang(self, w, body):
        antwort, self._cookie = zugang.anfrage(body, w, self.client_address[0], self.headers.get("Host") or "")
        return antwort

    def _melden(self, w, body):
        return melden.einstellen(body, geraet=bool(w.geraet))

    def _stand(self, w, body):
        if w.admin:
            return bereich.verwalten(body)
        antwort, kopf = bereich.anfrage(body, self._bereich, self.client_address[0])
        self._cookie = kopf or self._cookie
        return antwort

    POST = {
        "/api/zugang": _zugang,
        "/api/bereich": _stand,
        "/api/team/bewerten": abfragen.team_view,
        "/api/team/vorschlag": abfragen.team_suggest,
        "/api/team/optimieren": abfragen.team_optimize,
        "/api/team/gegner": abfragen.team_matchup,
        "/api/teams": save_team,
        "/api/teams/loeschen": delete_team,
        "/api/favoriten": set_favorite,
        "/api/gefangen": lambda b: set_mark("gefangen", b),
        "/api/schillernd": lambda b: set_mark("schillernd", b),
        "/api/alpha": lambda b: set_mark("alpha", b),
        "/api/gefunden": set_found,
        "/api/team/gefangen": abfragen.team_caught,
        "/api/team/import": abfragen.paste_import,
        "/api/team/doppel": abfragen.team_doubles,
        "/api/team/einzel": abfragen.team_singles,
        "/api/schaden": abfragen.damage_view,
        "/api/schaden/uebersicht": abfragen.damage_matrix,
        "/api/schaden/gegen": abfragen.damage_gegen,
        "/api/team/auswahl": abfragen.team_auswahl,
        "/api/effort": abfragen.effort_view,
        "/api/werte": abfragen.stats_view,
        "/api/effort/team": abfragen.effort_team,
        "/api/kampftagebuch": add_battle,
        "/api/kampftagebuch/loeschen": delete_battle,
        "/api/jagd": jagd.speichern,
        "/api/jagd/zaehlen": jagd.zaehlen,
        "/api/jagd/loeschen": jagd.loeschen,
        "/api/nuzlocke": nuzlocke.speichern,
        "/api/nuzlocke/begegnung": nuzlocke.eintragen,
        "/api/nuzlocke/loeschen": nuzlocke.loeschen,
        "/api/team/export": abfragen.paste_export,
        "/api/uebertragen": transfer,
        "/api/restore": restore,
        "/api/entscheidung": decide,
        "/api/antwort": answer,
        "/api/einstellungen": abruf.save_settings,
        "/api/abgleich": lambda b: {"started": abruf.start(force=bool(b.get("neu")))},
        "/api/diag": lambda b: {"started": start_diag()},
        "/api/fehler/leeren": lambda b: fehler.leeren(),
        "/api/waechter/erledigt": waechter.erledigen,
        "/api/wiederherstellung": lambda b: wiederherstellung.pruefen(),
        "/api/leistung": leistung.messen,
        "/api/melden/einstellen": _melden,
        "/api/melden/test": melden.test,
        "/api/kacheln/umwandeln": abruf.tile_upload,
    }
    # größere Rümpfe: Datensicherung, Kacheln aus dem Browser (je Anfrage einige, als Base64)
    BODY_MAX = {"/api/restore": 8_000_000, "/api/kacheln/umwandeln": 6_000_000}
    # Wege, die den Port dieses Servers brauchen (der Leistungstest fragt sich selbst über 127.0.0.1); nie aus der Anfrage
    MIT_PORT = {"/api/leistung"}
    # Wege, die die Anfrage selbst brauchen (Adresse, Cookie, wer fragt)
    MIT_ANFRAGE = {"/api/zugang", "/api/bereich", "/api/melden/einstellen"}

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        if self._foreign():
            return
        fehler.beginne()
        try:
            fn = self.POST.get(path)
            w = self._wer(path) if fn else None
            if fn and not w:
                return
            if not fn:
                self.close_connection = True      # Rumpf ungelesen: die Verbindung nicht weiter nutzen
                self._send(404, {"error": "nicht gefunden"})
                return
            body = self._body(min(self.BODY_MAX.get(path, 200_000), 8_000_000 if w.admin else GAST_RUMPF_MAX))
            if path in self.MIT_ANFRAGE:
                self._send(200, fn(self, w, body))
                return
            self._send(200, fn(self.server.server_address[1], body) if path in self.MIT_PORT else fn(body))
        except ValueError as e:
            self.close_connection = True
            self._send(400, {"error": str(e)})
        except sqlite3.OperationalError as e:
            if not (db.im_bereich() and "full" in str(e)):
                return self._fail(path, e)
            self._send(400, {"error": "Dein Stand ist voll (höchstens 1 MB). Diese Änderung ist nicht gespeichert."})
        except Exception as e:
            self._fail(path, e)

    def _fail(self, path, e):
        """Eine Anfrage ist gescheitert: ins Fehlerregister (Traceback einmal je Stelle und Start im Protokoll), Antwort 500.
        0.99.50: Hat der Browser die Verbindung schon geschlossen (Seite gewechselt, neu geladen), ist das kein Fehler des
        Dienstes: nichts ins Register, keine zweite Antwort über die geschlossene Verbindung."""
        if isinstance(e, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            self.close_connection = True
            return
        fehler.melden(e, re.sub(r"\d+", "N", path)[:80], "server", immer=True)
        if self.command == "POST":
            self.close_connection = True
        self._send(500, {"error": f"Interner Fehler ({type(e).__name__}), Einzelheiten im Protokoll des Containers"})


def dienste_starten():
    """Die Dienste im Hintergrund. Endet einer, meldet /healthz es mit seinem Namen (statuskarte.gesund). Nicht dabei ist, was von
    selbst fertig wird: das Vorladen der Spieldaten und der Kachelvorrat."""
    ziele = [(_warm_loop, "Karten vorbereiten"), (melden.schleife, "Benachrichtigungen")]
    if os.environ.get("AUTO_SYNC", "1") != "0":
        ziele.append((abruf.scheduler, "Abgleich und Sicherung"))
    statuskarte.dienste[:] = [threading.Thread(target=z, daemon=True, name=name) for z, name in ziele]
    for t in statuskarte.dienste:
        t.start()


def main():
    db.migrate()
    bereich.nachziehen()
    port = int(os.environ.get("PORT", "8789"))
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    # Spieldaten gleich in den Speicher laden, damit die erste Anfrage nach einem Update nicht wartet
    threading.Thread(target=abfragen.data, daemon=True, name="vorladen").start()
    dienste_starten()
    if os.environ.get("AUTO_SYNC", "1") != "0":
        abruf.start_stock()           # Kartenkacheln im Hintergrund vervollständigen
    print(f"Pokédex {sources.VERSION} läuft auf Port {port}", flush=True)
    print(zugang.start_text(), flush=True)
    melden.beim_start()               # erst jetzt ist der gemeinsame Ordner verbunden
    srv.serve_forever()


if __name__ == "__main__":
    main()
