"""Pokopia (0.99.40): Attacken, die Ditto (die Spielfigur) von Pokémon lernt, für den Reiter Attacken.

Teil des Pakets app.abfragen; alle Namen sind auch dort erreichbar. Die Liste ist gepflegt (extra/pokopia_ditto.json, mit
Quellen) und wird direkt gelesen; die Marke „gelernt“ liegt wie die Haken der Aufträge in user.db (gefunden, Karte „ditto“).
"""
import json
import os

from .. import fehler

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
