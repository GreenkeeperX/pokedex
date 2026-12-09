"""Pokopia (0.99.40): Attacken, die Ditto (die Spielfigur) von Pokémon lernt, für den Reiter Attacken; Habitate für den
Reiter Team (0.99.43, Dorf) und seine Bewohner (0.99.45), Challenges (0.99.48) und Wünsche der Pokémon (0.99.52).

Teil des Pakets app.abfragen; alle Namen sind auch dort erreichbar. Die Liste ist gepflegt (extra/pokopia_ditto.json, mit
Quellen) und wird direkt gelesen; die Marke „gelernt“ liegt wie die Haken der Aufträge in user.db (gefunden, Karte „ditto“).
"""
import json
import os

from .. import db, fehler

from .basis import data, game_of, profil
from .items import namen_markierer, pokopia_rezepte

DITTO_DATEI = os.path.join(os.path.dirname(__file__), "..", "..", "extra", "pokopia_ditto.json")
_DITTO_CACHE = {}
BEISPIEL_DATEI = os.path.join(os.path.dirname(__file__), "..", "..", "extra", "pokopia_beispiele.json")
_BEISPIEL_CACHE = {}
DITTO_FELDER = ("id", "name", "von", "kennung", "gebiet", "freischaltung", "wirkung", "groesse", "verstaerkbar")


def _ditto_liste():
    """Inhalt von extra/pokopia_ditto.json, neu gelesen, sobald sich die Datei ändert."""
    try:
        mt = os.path.getmtime(DITTO_DATEI)
        if _DITTO_CACHE.get("mt") != mt:
            with open(DITTO_DATEI, encoding="utf-8") as fh:
                _DITTO_CACHE.update(mt=mt, d=json.load(fh))
    except (OSError, ValueError) as err:
        fehler.melden(err)
        return {}
    return _DITTO_CACHE.get("d") or {}


def _beispiele():
    """0.99.53: Beispiel-Items für Bausteine ohne bestimmtes Item (extra/pokopia_beispiele.json): {Baustein: Item}."""
    try:
        mt = os.path.getmtime(BEISPIEL_DATEI)
        if _BEISPIEL_CACHE.get("mt") != mt:
            with open(BEISPIEL_DATEI, encoding="utf-8") as fh:
                _BEISPIEL_CACHE.update(mt=mt, d=json.load(fh).get("beispiele") or {})
    except (OSError, ValueError) as err:
        fehler.melden(err)
        return {}
    return _BEISPIEL_CACHE.get("d") or {}


def ditto_attacken(p):
    """{spiel, attacken: [{id, name, von, form, gebiet, freischaltung, wirkung, groesse, verstaerkbar, seit}], quellen}.
    form: Form-ID des Pokémon, von dem Ditto die Attacke lernt (None, wenn die Datenbank es nicht kennt). Nur in Spielen mit
    dem Profilfeld ditto, sonst leer."""
    D = data()
    g = game_of(D, p.get("spiel"))[0] if D else None
    if not g or not profil(g)["ditto"]:
        return {"spiel": g["kennung"] if g else "", "attacken": [], "quellen": []}
    d = _ditto_liste()
    nach_kennung = {f["kennung"]: f["id"] for f in D.forms.values()}
    out = [{**{k: a.get(k) for k in DITTO_FELDER if k != "kennung"}, "form": nach_kennung.get(a.get("kennung")),
            "seit": a.get("seit") or ""} for a in d.get("attacken") or []]
    con = db.game()
    try:
        mark = namen_markierer(con, pokopia=True)        # 0.99.68: Namen in Wirkung und Weg farbig (*_hl)
    finally:
        con.close()
    for x in out:
        x["wirkung_hl"], x["freischaltung_hl"] = mark(x.get("wirkung") or ""), mark(x.get("freischaltung") or "")
    return {"spiel": g["kennung"], "attacken": out, "quellen": d.get("quellen") or []}


HABITAT_DEXE = (("haupt", "Habitatdex"), ("events", "Events"), ("becken", "Blubbmeeria"))


def pokopia_habitate(p):
    """0.99.43: Habitate für den Reiter Team (Dorf): {spiel, dexe: [{id, name}], habitate: [{id, dex, nr, name, text,
    aufbau: [{name, n, item, bild, text, orte, beispiel, talent, rezept}], pokemon: [{form, art, name, zusatz, rate, zeiten, wetter, gebiete}]}]}. item:
    Kennung des Pokopia-Items mit demselben deutschen Namen (für Bild und Tooltip: Beschreibung, Fundorte), sonst None. Nur in Spielen mit dem Profilfeld dorf, sonst leer.
    Die Marke „gebaut“ liegt wie „gelernt“ in user.db (gefunden, Karte „habitat“)."""
    D = data()
    g = game_of(D, p.get("spiel"))[0] if D else None
    leer = {"spiel": g["kennung"] if g else "", "dexe": [], "habitate": []}
    if not g or not profil(g)["dorf"]:
        return leer
    con = db.game()
    try:
        habs = con.execute("SELECT * FROM pokopia_habitat ORDER BY reihe").fetchall()
        zeilen = con.execute("SELECT * FROM pokopia_habitat_pkmn ORDER BY habitat, reihe").fetchall()
        items = {}
        for r in con.execute("SELECT id, name_de, text, text_de, orte_de FROM pokopia_item WHERE name_de != ''"):
            items.setdefault(r["name_de"], {"id": r["id"], "text": r["text_de"] or r["text"], "orte": r["orte_de"]})
        mark = namen_markierer(con, pokopia=True)        # 0.99.68: Namen in der Beschreibung farbig
    except Exception as err:
        fehler.melden(err)
        return leer
    finally:
        con.close()
    folder = os.path.join(db.data_dir(), "pokopiaitem")
    have = {os.path.splitext(x)[0] for x in os.listdir(folder)} if os.path.isdir(folder) else set()
    hfolder = os.path.join(db.data_dir(), "pokopiahabitat")
    hbild = {os.path.splitext(x)[0] for x in os.listdir(hfolder)} if os.path.isdir(hfolder) else set()
    beispiele = _beispiele()
    rez = pokopia_rezepte({k: v["id"] for k, v in items.items()}, have)["je"]       # 0.99.56: Rezept je Baustein
    je = {}
    for z in zeilen:
        f = D.forms.get(z["form"])
        je.setdefault(z["habitat"], []).append({"form": z["form"], "art": z["art"], "name": f["name"] if f else "", "zusatz": z["zusatz"],
                                                "rate": z["rate"], "zeiten": json.loads(z["zeiten"] or "[]"),
                                                "wetter": json.loads(z["wetter"] or "[]"), "gebiete": json.loads(z["gebiete"] or "[]")})
    out = []
    for h in habs:
        aufbau = []
        for a in json.loads(h["aufbau"] or "[]"):
            name = a.get("name", "")
            it = items.get(name) or {}
            beispiel = "" if it else beispiele.get(name, "")
            if beispiel:
                it = items.get(beispiel) or {}
            aufbau.append({"name": name, "n": a.get("n", 1), "item": it.get("id"), "bild": it.get("id") in have,
                           "text": it.get("text", ""), "orte": it.get("orte", ""), "beispiel": beispiel if it else "",
                           "talent": a.get("talent", ""), "rezept": rez.get(beispiel or name) if it else None})
        out.append({"id": h["id"], "dex": h["dex"], "nr": h["nr"], "name": h["name"], "text": h["text"], "text_hl": mark(h["text"]), "aufbau": aufbau,
                    "bild": h["id"] in hbild, "pokemon": je.get(h["id"], [])})
    dexe = [{"id": k, "name": n} for k, n in HABITAT_DEXE if any(h["dex"] == k for h in out)]
    return {"spiel": g["kennung"], "dexe": dexe, "habitate": out}


def pokopia_bewohner(p):
    """0.99.45: Bewohner für den Reiter Team (Dorf, Ansicht „Bewohner“): {spiel, bewohner: [{form, art, name, zusatz, dex, nr,
    habitate: [{name, id}], talente, umgebung, lieblinge, zeiten, wetter, gebiete}], talente: [{name, n}], lieblinge: [{name, n}],
    umgebungen: [{name, n}]}. dex, nr: erster Pokédex des Spiels mit der Art (haupt, becken, event; Tabelle pokopia), sonst ""
    und die Nummer aus dem PokéWiki; danach sortiert. id: das Habitat gleichen Namens (None, wenn die Habitatliste es nicht
    kennt); n: wie viele Bewohner es nennen. Nur in Spielen mit dem Profilfeld dorf, sonst leer."""
    D = data()
    g = game_of(D, p.get("spiel"))[0] if D else None
    leer = {"spiel": g["kennung"] if g else "", "bewohner": [], "talente": [], "lieblinge": [], "umgebungen": []}
    if not g or not profil(g)["dorf"]:
        return leer
    con = db.game()
    try:
        zeilen = con.execute("SELECT * FROM pokopia_bewohner ORDER BY art, reihe").fetchall()
        dex = {}
        for art, d, nr in con.execute("SELECT art, dex, nr FROM pokopia ORDER BY CASE dex WHEN 'haupt' THEN 0 WHEN 'becken' THEN 1 ELSE 2 END, nr"):
            dex.setdefault(art, (d, nr))
        hab = {}
        for r in con.execute("SELECT id, name FROM pokopia_habitat ORDER BY reihe"):
            hab.setdefault(r["name"], r["id"])
    except Exception as err:
        fehler.melden(err)
        return leer
    finally:
        con.close()
    out, zahl = [], {"talente": {}, "lieblinge": {}, "umgebungen": {}}
    for z in zeilen:
        f = D.forms.get(z["form"])
        d, nr = dex.get(z["art"], ("", z["nr"]))
        b = {"form": z["form"], "art": z["art"], "name": f["name"] if f else "", "zusatz": z["zusatz"], "dex": d, "nr": nr,
             "habitate": [{"name": h, "id": hab.get(h)} for h in json.loads(z["habitate"] or "[]")],
             "talente": json.loads(z["talente"] or "[]"), "umgebung": z["umgebung"], "lieblinge": json.loads(z["lieblinge"] or "[]"),
             "zeiten": json.loads(z["zeiten"] or "[]"), "wetter": json.loads(z["wetter"] or "[]"), "gebiete": json.loads(z["gebiete"] or "[]")}
        out.append(b)
        for k, werte in (("talente", b["talente"]), ("lieblinge", b["lieblinge"]), ("umgebungen", [b["umgebung"]] if b["umgebung"] else [])):
            for w in werte:
                zahl[k][w] = zahl[k].get(w, 0) + 1
    reihe = {"haupt": 0, "becken": 1, "event": 2, "": 3}
    out.sort(key=lambda b: (reihe.get(b["dex"], 3), b["nr"] is None, b["nr"] or 0, b["art"]))
    return {"spiel": g["kennung"], "bewohner": out,
            **{k: [{"name": n, "n": c} for n, c in sorted(v.items(), key=lambda x: (-x[1], x[0]))] for k, v in zahl.items()}}


def pokopia_challenges(p):
    """0.99.48: PokéLife-Challenges für das Dorf (Ansicht „Challenges“): {spiel, challenges: [{titel, aufgabe, belohnung, level,
    text, taeglich}]} in Seitenfolge. Nur in Spielen mit dem Profilfeld dorf, sonst leer. Die Marke „erledigt“ liegt in user.db
    (gefunden, Karte „challenge“, Objekt = Titel)."""
    D = data()
    g = game_of(D, p.get("spiel"))[0] if D else None
    leer = {"spiel": g["kennung"] if g else "", "challenges": []}
    if not g or not profil(g)["dorf"]:
        return leer
    con = db.game()
    try:
        rows = con.execute("SELECT * FROM pokopia_challenge ORDER BY reihe").fetchall()
        mark = namen_markierer(con, pokopia=True)        # 0.99.68: Namen in Aufgabe, Belohnung und Text farbig (*_hl)
    except Exception as err:
        fehler.melden(err)
        return leer
    finally:
        con.close()
    return {"spiel": g["kennung"], "challenges": [{"titel": r["titel"], "aufgabe": r["aufgabe"], "belohnung": r["belohnung"],
                                                    "level": r["level"], "text": r["text"], "taeglich": bool(r["taeglich"]),
                                                    "aufgabe_hl": mark(r["aufgabe"]), "belohnung_hl": mark(r["belohnung"]),
                                                    "text_hl": mark(r["text"])} for r in rows]}


def pokopia_wuensche(p):
    """0.99.52: Wünsche der Pokémon in Pokopia für das Dorf (Ansicht „Wünsche“, Bulbapedia, englisch): {spiel, gebiete (in
    Seitenfolge), wuensche: [{schluessel, gebiet, typ, titel, von (deutsch, wo eine Art erkannt ist), von_en, form, aufgabe,
    rezept}]}. Nur in Spielen mit dem Profilfeld dorf, sonst leer. Die Marke „erledigt“ liegt in user.db (gefunden, Karte
    „wunsch“, Objekt = schluessel)."""
    D = data()
    g = game_of(D, p.get("spiel"))[0] if D else None
    leer = {"spiel": g["kennung"] if g else "", "gebiete": [], "wuensche": []}
    if not g or not profil(g)["dorf"]:
        return leer
    con = db.game()
    try:
        rows = con.execute("SELECT * FROM pokopia_wunsch ORDER BY reihe").fetchall()
        mark = namen_markierer(con, pokopia=True, englisch=True)   # 0.99.69: englische Namen farbig, Hoverkarte deutsch
    except Exception as err:
        fehler.melden(err)
        return leer
    finally:
        con.close()
    gebiete = list(dict.fromkeys(r["gebiet"] for r in rows))
    return {"spiel": g["kennung"], "gebiete": gebiete,
            "wuensche": [{"schluessel": r["schluessel"], "gebiet": r["gebiet"], "typ": r["typ"], "titel": r["titel"],
                          "von": r["von_de"] or r["von"], "von_en": r["von"], "form": r["form"], "aufgabe": mark(r["aufgabe"]),
                          "rezept": mark(r["rezept"])} for r in rows]}
