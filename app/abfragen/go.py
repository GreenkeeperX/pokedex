"""Pokémon GO: GO-Werte, WP und Attacken einer Form für die Detailseite; Reiter „Aktuell“ (Raids, Eier, Feldforschung,
Events von Leek Duck über ScrapedDuck). Die Werte stehen in der Datenbank (go_form, go_attacke aus importer._derive_go),
was gerade läuft im Datenordner (pokemongo.DATEI, je Abgleich neu).

Teil des Pakets app.abfragen; alle Namen sind auch dort erreichbar.
"""
import json
import re
from datetime import datetime, timezone

from .. import db, fehler, pokemongo, store

from .basis import data

# Fangen in Raids und Forschung: Level 20 (mit Wetterbonus 25) und Werte ab 10 (docs/formeln.md, „Pokémon GO“)
FANG_LEVEL = ((20, "Raid und Forschung"), (25, "mit Wetterbonus"))
FANG_IV = (10, 10, 10)


def _attacken(con, ids, top):
    """GO-Attacken mit deutschem Namen (über die Attacke der PokéAPI), Typ und Werten im Kampf gegen Trainer."""
    if not ids:
        return []
    rows = {r["id"]: dict(r) for r in con.execute(
        "SELECT g.*, a.name AS name_de FROM go_attacke g LEFT JOIN attacke a ON a.id = g.attacke "
        f"WHERE g.id IN ({','.join('?' * len(ids))})", ids)}
    out = []
    for i in ids:
        r = rows.get(i)
        if not r:
            out.append({"id": i, "name": i.replace("_", " ").title(), "typ": None, "top": i in top})
            continue
        out.append({"id": i, "attacke": r["attacke"], "name": r["name_de"] or r["name"], "typ": r["typ"], "staerke": r["staerke"],
                    "energie": r["energie"], "gewinn": r["gewinn"], "runden": r["runden"], "top": i in top,
                    "effekt": json.loads(r["effekt"]) if r["effekt"] else None})
    return out


def go_form(con, fid):
    """GO-Daten einer Form oder None: Werte (Angriff, Verteidigung, Ausdauer), WP auf den Leveln von pokemongo.LEVEL mit
    besten Werten, WP beim Fang aus Raids und Forschung, Attacken, Kumpel-Distanz, Kosten der zweiten Lade-Attacke, Marken."""
    try:
        r = con.execute("SELECT * FROM go_form WHERE form = ?", (fid,)).fetchone()
    except Exception as err:
        fehler.melden(err)
        return None
    if not r:
        return None
    w = (r["ang"], r["vert"], r["ausd"])
    top = set(json.loads(r["top"] or "[]"))
    return {"ang": w[0], "vert": w[1], "ausd": w[2], "typen": json.loads(r["typen"] or "[]"),
            "wp": [{"level": lv, "wp": pokemongo.wp(*w, lv)} for lv in pokemongo.LEVEL],
            "fang": [{"level": lv, "text": t, "von": pokemongo.wp(*w, lv, FANG_IV), "bis": pokemongo.wp(*w, lv)} for lv, t in FANG_LEVEL],
            "schnell": _attacken(con, json.loads(r["schnell"] or "[]"), top),
            "lade": _attacken(con, json.loads(r["lade"] or "[]"), top),
            "kumpel": r["kumpel"], "dritte": r["dritte"], "marken": json.loads(r["marken"] or "[]"), "crypto": bool(r["crypto"]),
            "pvp": go_ligen(con, r),
            "aktuell": [e for e in _aktuell_roh()["liste"] if e["art"] == _art_of(fid)]}


_RANG = [None]


def _raenge():
    """Ranglisten aus dem Datenordner, je Liga {Kennung: (Rang, Eintrag)}; einmal je Stand gelesen."""
    daten = store.load_json(pokemongo.DATEI, {}) or {}
    stand = daten.get("rang_stand", "")
    if _RANG[0] is None or _RANG[0][0] != stand:
        _RANG[0] = (stand, {g: {e["id"]: (i + 1, e) for i, e in enumerate(liste)} for g, liste in (daten.get("rang") or {}).items()})
    return _RANG[0][1], stand


def _pvpoke_formen(con):
    """Kennung bei PvPoke → (Form, Name); Crypto-Einträge (_shadow) zeigen auf die Form ohne Endung."""
    D = data()
    return {k: (fid, D.forms[fid]["name"] if D and fid in D.forms else k)
            for fid, k in con.execute("SELECT form, pvpoke FROM go_form")}


def _gegner(liste, formen):
    out = []
    for k, wertung in liste:
        crypto = k.endswith("_shadow")
        fid, name = formen.get(k[:-7] if crypto else k, (None, k.replace("_", " ").title()))
        out.append({"id": fid, "name": name, "crypto": crypto, "wertung": wertung})
    return out


def go_ligen(con, r):
    """0.99.26: Je Liga WP-Grenze, Level und Werte mit 15/15/15, die Werte mit dem höchsten Wertprodukt (pokemongo.liga)
    und der Eintrag der Rangliste von PvPoke (Rang, Wertung, Rollen, Moveset, Paarungen, Konter), auch für die Crypto-Form."""
    raenge, stand = _raenge()
    formen = _pvpoke_formen(con) if raenge else {}
    namen = {}
    out = []
    for grenze, name in pokemongo.LIGEN:
        werte = pokemongo.liga(r["ang"], r["vert"], r["ausd"], grenze)
        eintraege = []
        for k, crypto in ((r["pvpoke"], False), (r["pvpoke"] + "_shadow", True)):
            treffer = raenge.get(str(grenze), {}).get(k)
            if not treffer:
                continue
            rang, e = treffer
            ids = [m for m in e["moveset"] if m not in namen]
            if ids:
                namen.update({m["id"]: m["name"] for m in _attacken(con, ids, set())})
            eintraege.append({"crypto": crypto, "rang": rang, "von": len(raenge[str(grenze)]), "wertung": e["wertung"],
                              "rollen": [{"name": n, "wertung": w} for n, w in zip(pokemongo.ROLLEN, e["teile"] or [])],
                              "moveset": [{"id": m, "name": namen.get(m, m)} for m in e["moveset"]],
                              "paarungen": _gegner(e["paarungen"], formen), "konter": _gegner(e["konter"], formen)})
        out.append({"grenze": grenze, "name": name, "werte": werte, "rang": eintraege})
    return {"ligen": out, "stand": stand, "hoechstlevel": pokemongo.HOECHSTLEVEL}


def _art_of(fid):
    D = data()
    f = D.forms.get(fid) if D else None
    return f["art"] if f else None


def _aktuell_roh():
    daten = store.load_json(pokemongo.DATEI, {}) or {}
    return {"liste": daten.get("liste") or [], "events": daten.get("events") or [], "stand": daten.get("aktuell_stand", "")}


def gruppe_de(name):
    """Raid-Stufen von Leek Duck auf Deutsch (5-Star Raids → 5-Sterne-Raids); Ei-Distanzen und Aufgaben bleiben."""
    t = re.fullmatch(r"(\d+)-Star Raids", name or "")
    if t:
        return f"{t.group(1)}-{'Stern' if t.group(1) == '1' else 'Sterne'}-Raids"
    return {"Mega Raids": "Mega-Raids", "Shadow Raids": "Crypto-Raids", "Elite Raids": "Elite-Raids"}.get(name, name or "")


def _form_zu(D, art, zusatz):
    """Form zu Art und Formzusatz von Leek Duck (alola → raichu-alola); ohne Treffer die Grundform."""
    std = next((f for f in D.forms.values() if f["art"] == art and f["standard"]), None)
    if not std:
        return None
    if zusatz:
        formen = {x["kennung"]: x for x in D.forms.values() if x["art"] == art}
        basis = std["kennung"].split("-")[0]
        return formen.get(f"{basis}-{zusatz}") or formen.get(f"{std['kennung']}-{zusatz}") or std
    return std


def go_kennzahlen(staerke, energie, gewinn, runden, schnell):
    """Kennzahlen im Kampf gegen Trainer (docs/formeln.md, „Pokémon GO“): Sofort-Attacken Schaden je Runde (dpt = Stärke /
    Runden) und Energie je Runde (ept = Energie / Runden), Lade-Attacken Schaden je Energie (dpe = Stärke / Energie).
    Ohne Eigentyp und Typwirkung; gerundet auf zwei Stellen."""
    if schnell:
        return {"dpt": round(staerke / runden, 2) if runden else None, "ept": round(gewinn / runden, 2) if runden else None, "dpe": None}
    return {"dpt": None, "ept": None, "dpe": round(staerke / energie, 2) if energie else None}


def go_attacken(p=None):
    """Reiter „Attacken“ in Pokémon GO (0.99.25): alle Attacken im Kampf gegen Trainer mit deutschem Namen, Werten und
    Kennzahlen (go_kennzahlen), dazu die Formen, die sie lernen (formen), und davon die, bei denen sie Top-TM ist (top)."""
    con = db.game()
    if con is None:
        return {"attacken": [], "quelle": pokemongo.PROJEKT}
    try:
        lernen, elite = {}, {}
        for fid, schnell, lade, top in con.execute("SELECT form, schnell, lade, top FROM go_form ORDER BY form"):
            obere = set(json.loads(top or "[]"))
            for mid in json.loads(schnell or "[]") + json.loads(lade or "[]"):
                lernen.setdefault(mid, []).append(fid)
                if mid in obere:
                    elite.setdefault(mid, []).append(fid)
        out = []
        for r in con.execute("SELECT g.*, a.name AS name_de FROM go_attacke g LEFT JOIN attacke a ON a.id = g.attacke"):
            schnell = bool(r["schnell"])
            # Durengard lädt in der Schildform mit eigenen Fassungen (ohne Schaden); sie hießen sonst wie die Attacke selbst
            name = (r["name_de"] or r["name"]) + (" (Durengard, Schildform)" if r["id"].startswith("AEGISLASH_CHARGE_") else "")
            out.append({"id": r["id"], "attacke": r["attacke"], "name": name, "typ": r["typ"], "schnell": schnell,
                        "staerke": r["staerke"], "energie": r["energie"], "gewinn": r["gewinn"], "runden": r["runden"],
                        **go_kennzahlen(r["staerke"], r["energie"], r["gewinn"], r["runden"], schnell),
                        "effekt": json.loads(r["effekt"]) if r["effekt"] else None,
                        "formen": lernen.get(r["id"], []), "top": elite.get(r["id"], [])})
    except Exception as err:
        fehler.melden(err)
        return {"attacken": [], "quelle": pokemongo.PROJEKT}
    finally:
        con.close()
    out.sort(key=lambda m: (not m["schnell"], m["name"].lower()))
    return {"attacken": out, "quelle": pokemongo.PROJEKT}


def go_aktuell(p, jetzt=None):
    """Reiter „Aktuell“: Raids nach Stufe, Eier nach Distanz, Feldforschung nach Aufgabe (je mit Form, deutschem Namen, WP
    und ob Shiny möglich), dazu laufende und kommende Events. Abgelaufene Events (Ende vor jetzt) fallen weg."""
    D = data()
    if not D:
        return {}
    roh = _aktuell_roh()
    gruppen = {}
    for e in roh["liste"]:
        f = _form_zu(D, e["art"], e.get("form"))
        if not f:
            continue
        liste = gruppen.setdefault(e["teil"], {}).setdefault(gruppe_de(e.get("gruppe")), [])
        if any(x["id"] == f["id"] and x["wp"] == e.get("wp") for x in liste):
            continue                    # dieselbe Form zweimal (Kostüme heißen bei Leek Duck gleich)
        liste.append({"id": f["id"], "art": e["art"], "name": f["name"], "typen": f["typen"], "shiny": e.get("shiny"), "wp": e.get("wp")})
    jetzt = jetzt or datetime.now(timezone.utc)
    events = []
    for ev in roh["events"]:
        try:
            bis = datetime.fromisoformat(ev["bis"].replace("Z", "+00:00")) if ev.get("bis") else None
        except ValueError:
            bis = None
        if bis and bis.tzinfo is None:
            bis = bis.replace(tzinfo=timezone.utc)
        if bis and bis < jetzt:
            continue
        events.append(ev)
    events.sort(key=lambda ev: (ev.get("ab") or "9999", ev["name"]))
    return {"stand": roh["stand"], "quelle": pokemongo.AKTUELL_PROJEKT,
            "teile": [{"teil": t, "name": n, "gruppen": [{"name": k, "pokemon": v} for k, v in gruppen.get(t, {}).items()]}
                      for t, n in (("raids", "Raids"), ("eggs", "Eier"), ("research", "Feldforschung"))],
            "events": events}
