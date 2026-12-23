"""Typtabelle und Items.

Teil des Pakets app.abfragen; alle Namen sind auch dort erreichbar.
"""
import json
import os
import re

from .. import db, fehler, importer, serebii

from .basis import data, game_of, profil


# ------------------------------------------------------------------ Typen und Teams

def type_chart(p):
    D = data()
    if not D:
        return {}
    g, gen, ch = game_of(D, p.get("spiel"))
    return {"gen": gen, "typen": [{"id": t, "name": D.tname(t)} for t in ch], "doppelt": list(ch.doppelt) if ch.doppelt else None,
            "tabelle": {str(a): {str(d): f for d, f in ch[a].items()} for a in ch}}


ITEMS_GENAU = 50            # ab so vielen Items mit Beschreibung im Spiel gilt dessen Liste als vollständig (item_list)


def _pokopia_items(gen):
    """0.99.41: Items von Pokopia (Serebii, Tabelle pokopia_item) in der Form von item_list: Tasche = Gruppe (deutsch),
    Art = Schlagwort, Text englisch, fundorte = Herkunft; bild_url, wo das Bild geladen ist. gruppen: alle Gruppen des Items
    (Relikte und Fossilien stehen zusätzlich in einer anderen). Name und Text deutsch aus dem PokéWiki, wo zugeordnet (0.99.42),
    name_en immer englisch; Fundorte deutsch aus dem PokéWiki, sonst die Herkunft bei Serebii."""
    con = db.game()
    try:
        rows = con.execute("SELECT * FROM pokopia_item ORDER BY nr").fetchall()
        arten = {n: f for n, f in con.execute(
            "SELECT s.name, f.id FROM pokemon_species_names s JOIN form f ON f.art = s.pokemon_species_id AND f.standard = 1 "
            "WHERE s.local_language_id = ?", (importer.DE,))}
    except Exception as err:
        fehler.melden(err)
        rows, arten = [], {}
    finally:
        con.close()
    folder = os.path.join(db.data_dir(), "pokopiaitem")
    have = {os.path.splitext(x)[0] for x in os.listdir(folder)} if os.path.isdir(folder) else set()
    rez = pokopia_rezepte({r["name_de"]: r["id"] for r in rows if "name_de" in r.keys() and r["name_de"]}, have)
    rx_items = _umlautplurale({r["name_de"]: r["name_de"] for r in rows if "name_de" in r.keys() and r["name_de"]})
    rx = _namen_rx(rx_items, arten)
    out = []
    for r in rows:
        gruppen = [serebii.POKOPIA_GRUPPEN.get(k, k) for k in json.loads(r["gruppen"] or "[]")]
        de = r["name_de"] if "name_de" in r.keys() else ""       # Datenbank vor 0.99.42: noch ohne Spalte
        text_de = r["text_de"] if "text_de" in r.keys() else ""
        orte_de = r["orte_de"] if "orte_de" in r.keys() else ""
        out.append({"id": r["id"], "name": de or r["name"], "name_en": r["name"], "tasche": serebii.POKOPIA_GRUPPEN.get(r["gruppe"], r["gruppe"]),
                    "gruppen": gruppen, "text": text_de or r["text"], "englisch": not text_de, "name_englisch": not de, "preis": None, "art": r["schlagwort"], "wirkung": "", "wert": None,
                    "unfertig": False, "bild": r["id"] in have, "bild_url": f"pokopiaitem/{r['id']}",
                    "fundorte": [orte_de] if orte_de else json.loads(r["herkunft"] or "[]"), "orte_englisch": not orte_de})
        if text_de and rx:
            out[-1]["text_hl"] = namen_hervor(text_de, rx, arten, de, rx_items)
        if de and de in rez["je"]:
            out[-1]["rezept"] = rez["je"][de]
        if de and de in rez["fuer"]:
            out[-1]["zutat_fuer"] = rez["fuer"][de]
    order = list(serebii.POKOPIA_GRUPPEN.values())
    return {"gen": gen, "items": out, "taschen": [t for t in order if any(t in x["gruppen"] for x in out)], "hinweis": "",
            "rezepte": sum(1 for x in out if "rezept" in x), "eigene": True}


def _namen_rx(items, arten):
    """0.99.66: Muster für Namen von Items und Pokémon in Fließtexten (längster zuerst, ganze Wörter)."""
    namen = sorted({n for n in [*items, *arten] if len(n) >= 3}, key=len, reverse=True)
    if not namen:
        return None
    # 0.99.95: nach den ersten drei Zeichen gebündelt. An einer Stelle passen nur Namen mit demselben Anfang, die Treffer
    # bleiben also gleich; das Muster prüft aber wenige statt aller rund 4500 Namen (Item-Liste vorher 0,7 s)
    baum = {}
    for n in namen:
        baum.setdefault(n[0], {}).setdefault(n[1:3], []).append(re.escape(n[3:]))
    muster = "|".join(re.escape(a) + "(?:" + "|".join(re.escape(b) + "(?:" + "|".join(rest) + ")" for b, rest in je.items()) + ")"
                      for a, je in baum.items())
    # 0.99.69: mit Endung für Genitiv und Plural („Nockchans Wunsch“, „2 Steine“, „Beeren“); die Endung gehört zur Marke
    return re.compile(r"(?<![\wÄÖÜäöüß-])(" + muster + r")(en|es|s|e|n)?(?![\wÄÖÜäöüß-])")


def _umlautplurale(items):
    """0.99.69: Plurale mit Umlaut (Blatt → Blätter, Ast → Äste, Holz → Hölzer) als weitere Namen auf die Grundform;
    der Umlaut kommt in die letzte Silbe des letzten Worts. Formen, die es im Text nicht gibt, stören nicht."""
    out, rx = dict(items), re.compile(r"(au|Au|a|A|o|O|u|U)([^aeiouäöü]*)$")
    for n, basis in items.items():
        m = rx.search(n)
        if not m or n[-1:] in "aeiou":
            continue
        u = n[:m.start()] + {"au": "äu", "Au": "Äu", "a": "ä", "A": "Ä", "o": "ö", "O": "Ö", "u": "ü", "U": "Ü"}[m.group(1)] + m.group(2)
        for v in (u + "e", u + "er"):
            out.setdefault(v, basis)
    return out


def namen_hervor(text, rx, arten, selbst="", items=None):
    """0.99.66: Namen in einem Fließtext markieren, damit die Oberfläche sie farbig zeigt: «P<Form>|Name» für Pokémon,
    «I|Name» für Items; der eigene Name des Items bleibt schlicht. Erst als Beispiel bei den Items von Pokopia.
    0.99.69: mit Endung «P<Form>|Nockchans» und «I|Stein|Steine» (Grundform für die Hoverkarte, dann das Wort im Text);
    arten/items dürfen einen Namen auf einen anderen abbilden (englischer Text: Wort englisch, Hoverkarte deutsch).
    Schon markierte Stellen («…», etwa Spielfarben) bleiben unberührt."""
    def mark(m):
        n, s = m.group(1), m.group(2) or ""
        if n == selbst:
            return n + s
        if n in arten:
            return f"«P{arten[n]}|{n}{s}»"
        basis = (items or {}).get(n, n)
        return f"«I|{n}»" if not s and basis == n else f"«I|{basis}|{n}{s}»"
    teile = re.split(r"(«[^«»]*»)", text)
    return "".join(t if i % 2 else rx.sub(mark, t.replace("«", "").replace("»", "")) for i, t in enumerate(teile))


def namen_markierer(con, pokopia=False, englisch=False):
    """0.99.67: Funktion Text → Text mit markierten Namen (namen_hervor) für Fließtexte: alle deutschen Itemnamen der PokéAPI
    (0.99.68: mit pokopia die Items von Pokopia) und alle Pokémon (Standardform). Ohne Tabellen bleibt der Text, wie er ist.
    0.99.69: englisch für englische Texte (Wünsche aus Bulbapedia): englische Namen, die Hoverkarte zeigt das deutsche Item;
    der Markierer nimmt als zweites Argument den eigenen Namen, der schlicht bleibt."""
    try:
        sprache = importer.EN if englisch else importer.DE
        arten = {n: f for n, f in con.execute(
            "SELECT s.name, f.id FROM pokemon_species_names s JOIN form f ON f.art = s.pokemon_species_id AND f.standard = 1 "
            "WHERE s.local_language_id = ?", (sprache,))}
        if pokopia and englisch:
            items = {n: de or n for n, de in con.execute("SELECT name, name_de FROM pokopia_item")}
        elif pokopia:
            items = {n: n for (n,) in con.execute("SELECT name_de FROM pokopia_item WHERE name_de != ''")}
        else:
            items = {n: n for (n,) in con.execute("SELECT name FROM item_names WHERE local_language_id = ?", (sprache,))}
        if not englisch:
            items = _umlautplurale(items)
    except Exception as err:
        fehler.melden(err)
        return lambda t, selbst="": t
    rx = _namen_rx(items, arten)
    return (lambda t, selbst="": namen_hervor(t, rx, arten, selbst, items) if t else t) if rx else (lambda t, selbst="": t)


def pokopia_rezepte(ids, have):
    """0.99.56: Rezepte von Pokopia (Tabelle pokopia_rezept) je Ergebnis, Namen deutsch. ids: {deutscher Name: Item-Kennung},
    have: Kennungen mit geladenem Bild. → {"je": {Ergebnis: {"n", "zutaten": [{"name", "n", "id", "bild"}], "ort" (womit,
    mit Talent), "hinweis", "oder": [weitere Rezepte in derselben Form]}}, "fuer": {Zutat: [Ergebnisse]}}. Ohne Tabelle
    (Datenbank vor 0.99.56) leer."""
    con = db.game()
    try:
        rows = con.execute("SELECT * FROM pokopia_rezept ORDER BY reihe").fetchall()
    except Exception as err:
        fehler.melden(err)
        rows = []
    finally:
        con.close()
    je, fuer = {}, {}
    for r in rows:
        zutaten = [dict(z, id=ids.get(z.get("name")), bild=ids.get(z.get("name")) in have) for z in json.loads(r["zutaten"] or "[]")]
        e = {"n": r["n"], "zutaten": zutaten, "ort": r["art"] + (f" (Talent {r['talent']})" if r["talent"] else ""), "hinweis": r["kommentar"]}
        if r["ergebnis"] in je:
            je[r["ergebnis"]].setdefault("oder", []).append(e)
        else:
            je[r["ergebnis"]] = e
        for z in zutaten:
            ls = fuer.setdefault(z["name"], [])
            if r["ergebnis"] not in ls:
                ls.append(r["ergebnis"])
    return {"je": je, "fuer": fuer}


def item_list(p):
    """Items im Spiel, sortiert nach Tasche und Name. Hat die PokéAPI Beschreibungen für das Spiel, sind das genau seine
    Items; sonst die Items der Generation laut Spielindex, mit Hinweis (zu viele, aber keins fehlt). Maschinen tragen die
    Attacke des Spiels, Items mit Bild die Marke `bild`; unfertige Einträge (Platzhalter im Text) sind markiert."""
    D = data()
    if not D:
        return {}
    g, gen, _ = game_of(D, p.get("spiel"))
    if g and profil(g)["eigene_items"]:
        return _pokopia_items(gen)
    vg = g["id"] if g else None
    con = db.game()
    try:
        try:
            rows = con.execute("SELECT * FROM item").fetchall()
        except Exception as err:
            fehler.melden(err)
            rows = []
        mark = namen_markierer(con)              # 0.99.69: Namen in Beschreibungen und Rezepthinweisen farbig
        recs, mats = {}, {}
        if g:
            try:
                for r in con.execute("SELECT item_id, item, zutaten, ort, hinweis FROM rezept WHERE spiel = ?", (g["kennung"],)):
                    if r["item_id"]:
                        recs.setdefault(r["item_id"], {"zutaten": [{"n": n, "name": z, "id": i} for n, z, i in json.loads(r["zutaten"])],
                                                       "ort": r["ort"], "hinweis": r["hinweis"]})
                for r in con.execute("SELECT item_id, fundorte FROM zutat WHERE spiel = ?", (g["kennung"],)):
                    if r["item_id"]:
                        mats[r["item_id"]] = json.loads(r["fundorte"] or "[]")
            except Exception as err:
                fehler.melden(err)
                recs, mats = {}, {}
            if recs:                             # 0.99.68: Namen in den Rezepthinweisen farbig
                for e in recs.values():
                    e["hinweis_hl"] = mark(e["hinweis"])
        tms = {}
        # 0.60.0: Eine Erweiterung führt bei der PokéAPI nur ihre neuen Maschinen; die übrigen stehen beim Hauptspiel
        haupt = D.game_by.get(profil(g)["hauptspiel"]) if g else None
        if vg:
            try:
                for v in ([haupt["id"]] if haupt else []) + [vg]:          # die eigenen zuletzt: sie gelten, wo beide eine haben
                    for r in con.execute("SELECT m.item_id, a.name, a.typ, a.klasse, a.staerke, a.genauigkeit, a.ap, a.kurz FROM machines m "
                                         "JOIN attacke a ON a.id = m.move_id WHERE m.version_group_id = ?", (v,)):
                        tms[r[0]] = {"name": r[1], "typ": r[2], "klasse": r[3], "staerke": r[4], "genauigkeit": r[5], "ap": r[6], "kurz": r[7] or ""}
            except Exception as err:
                fehler.melden(err)
                tms = {}
    finally:
        con.close()
    have = set()
    for kind in ("itembild", "itemhq"):
        folder = os.path.join(db.data_dir(), kind)
        have |= {os.path.splitext(x)[0] for x in os.listdir(folder)} if os.path.isdir(folder) else set()
    exact = bool(vg) and sum(1 for r in rows if vg in json.loads(r["spiele"] or "[]")) >= ITEMS_GENAU
    out = []
    for r in rows:
        if exact and vg not in json.loads(r["spiele"] or "[]"):
            continue
        if g and not exact and gen not in json.loads(r["gens"] or "[]"):
            continue
        if g and not exact and not tms and r["tasche"] == "Maschinen":       # Spiel ohne Maschinen (etwa Legenden: Arceus)
            continue
        keys = r.keys()
        e = {"id": r["id"], "name": r["name"], "tasche": r["tasche"], "text": r["text"], "englisch": r["sprache"] == "en",
             "preis": r["preis"], "art": r["art"] if "art" in keys else "", "wirkung": r["wirkung"] if "wirkung" in keys else "",
             "wert": r["wert"] if "wert" in keys else None, "unfertig": bool(r["unfertig"]) if "unfertig" in keys else "[VAR" in (r["text"] or ""),
             "bild": str(r["id"]) in have}
        hl = mark(r["text"], r["name"])
        if hl != r["text"] and r["sprache"] != "en":
            e["text_hl"] = hl
        if r["id"] in tms:
            e["attacke"] = tms[r["id"]]
        if r["id"] in recs:
            e["rezept"] = recs[r["id"]]
        if r["id"] in mats:
            e["fundorte"] = mats[r["id"]]
        out.append(e)
    order = list(importer.TASCHEN.values())
    out.sort(key=lambda x: (order.index(x["tasche"]) if x["tasche"] in order else 99, x["name"].lower()))
    note = "" if exact or not g else (f"Die PokéAPI hat für dieses Spiel keine eigene Item-Liste; gezeigt sind alle Items "
                                      f"der Generation {gen}, darunter auch welche, die es hier nicht gibt.")
    return {"gen": gen, "items": out, "taschen": [t for t in order if any(x["tasche"] == t for x in out)], "hinweis": note,
            "rezepte": sum(1 for x in out if "rezept" in x)}
