"""Pokopia (0.99.40): Attacken, die Ditto (die Spielfigur) von Pokémon lernt, für den Reiter Attacken; Habitate für den
Reiter Team (0.99.43, Dorf).

Teil des Pakets app.abfragen; alle Namen sind auch dort erreichbar. Die Liste ist gepflegt (extra/pokopia_ditto.json, mit
Quellen) und wird direkt gelesen; die Marke „gelernt“ liegt wie die Haken der Aufträge in user.db (gefunden, Karte „ditto“).
"""
import json
import os

from .. import db, fehler

from .basis import data, game_of, profil

DITTO_DATEI = os.path.join(os.path.dirname(__file__), "..", "..", "extra", "pokopia_ditto.json")
_DITTO_CACHE = {}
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
    return {"spiel": g["kennung"], "attacken": out, "quellen": d.get("quellen") or []}


HABITAT_DEXE = (("haupt", "Habitatdex"), ("events", "Events"), ("becken", "Blubbmeeria"))


def pokopia_habitate(p):
    """0.99.43: Habitate für den Reiter Team (Dorf): {spiel, dexe: [{id, name}], habitate: [{id, dex, nr, name, text,
    aufbau: [{name, n, item, bild, text, orte}], pokemon: [{form, art, name, zusatz, rate, zeiten, wetter, gebiete}]}]}. item:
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
    except Exception as err:
        fehler.melden(err)
        return leer
    finally:
        con.close()
    folder = os.path.join(db.data_dir(), "pokopiaitem")
    have = {os.path.splitext(x)[0] for x in os.listdir(folder)} if os.path.isdir(folder) else set()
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
            it = items.get(a.get("name")) or {}
            aufbau.append({"name": a.get("name", ""), "n": a.get("n", 1), "item": it.get("id"), "bild": it.get("id") in have,
                           "text": it.get("text", ""), "orte": it.get("orte", "")})
        out.append({"id": h["id"], "dex": h["dex"], "nr": h["nr"], "name": h["name"], "text": h["text"], "aufbau": aufbau,
                    "pokemon": je.get(h["id"], [])})
    dexe = [{"id": k, "name": n} for k, n in HABITAT_DEXE if any(h["dex"] == k for h in out)]
    return {"spiel": g["kennung"], "dexe": dexe, "habitate": out}
