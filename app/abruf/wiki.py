"""PokéWiki: Attacken und Pokémon in Legenden: Arceus, deutsche Texte.

Teil des Pakets app.abruf; alle Namen sind auch dort erreichbar.
"""
from datetime import timedelta

from .. import db, fehler, pokewiki, store

from .grundlage import (REST_H, STATE, WIKI_GAMES, WIKI_PAUSE, WIKI_TEXT_BATCH, WIKI_TEXT_TAGE, _Source, _ago, _iso,
    _resting, now)


def wiki_titles(con, spiel):
    """Deutsche Namen der Attacken, die im Spiel jemand lernt, und der Arten im Spiel (Seitentitel im PokéWiki)."""
    g = con.execute("SELECT id FROM spiel WHERE kennung = ?", (spiel,)).fetchone()
    if not g:
        return [], []
    moves = [r[0] for r in con.execute("SELECT DISTINCT a.name FROM pokemon_moves pm JOIN attacke a ON a.id = pm.move_id "
                                       "WHERE pm.version_group_id = ? ORDER BY a.name", (g[0],)) if r[0]]
    species = [r[0] for r in con.execute(
        "SELECT DISTINCT n.name FROM spiel_form sf JOIN form f ON f.id = sf.form JOIN pokemon_species_names n "
        "ON n.pokemon_species_id = f.art AND n.local_language_id = 6 WHERE sf.spiel = ? ORDER BY n.name", (g[0],)) if r[0]]
    return moves, species


def _pokewiki(st, log, at):
    """Werte aus dem PokéWiki, die sonst fehlen: {"attacken": {Spiel: {Name: Werte}}, "items": {Spiel: {Art: [Items]}}}.
    Die Namen kommen aus der bisherigen Datenbank (ohne sie gibt es noch nichts zu fragen). Bei Sperre oder Fehlern gilt
    das Ergebnis des letzten Laufs (pokewiki.json im Datenordner)."""
    old = store.load_json("pokewiki.json", {})
    old_texts = store.load_json("pokewiki_texte.json", {})
    if old_texts:
        old["texte"] = old_texts            # liegen in einer eigenen Datei, siehe _wiki_texts
    old_pk = store.load_json("pokewiki_pokopia.json", {})
    if old_pk.get("items"):
        old["pokopia_items"] = old_pk["items"]       # ebenso, siehe _pokopia_items_de
    old_hab = store.load_json("pokewiki_habitate.json", [])
    if old_hab:
        old["pokopia_habitate"] = old_hab           # ebenso, siehe _pokopia_habitate
    old_ch = store.load_json("pokewiki_challenges.json", [])
    if old_ch:
        old["pokopia_challenges"] = old_ch          # ebenso, siehe _pokopia_challenges
    old_cr = store.load_json("pokewiki_crypto.json", {})
    if old_cr:
        old["crypto"] = old_cr                      # ebenso, siehe _crypto_listen
    if _resting(st, "pokewiki", at):
        log(f"PokéWiki ruht bis {st['rest']['pokewiki'][:16].replace('T', ' ')} UTC")
        return old
    con = db.game()
    if con is None:
        return old
    try:
        titles = {sp: wiki_titles(con, sp) for sp in WIKI_GAMES}
    except Exception as e:
        log(f"PokéWiki: Namen nicht lesbar ({e})")
        fehler.melden(e, "Namen", "pokewiki")
        return old
    finally:
        con.close()
    src = _Source("pokewiki", log, pause=WIKI_PAUSE)
    out = {"attacken": {}, "items": {}}
    for sp, (moves, species) in titles.items():
        for kind, names, section0 in (("attacken", moves, True), ("items", species, False)):
            got = {}
            for i in range(0, len(names), pokewiki.BATCH):
                STATE.update(step=f"PokéWiki: {'Attacken' if kind == 'attacken' else 'Pokémon'}", done=i, total=len(names))
                t = src.get(pokewiki.batch_url(names[i:i + pokewiki.BATCH], section0))
                if src.stopped:
                    break
                try:
                    for name, wt in pokewiki.pages(t or "{}").items():
                        v = pokewiki.la_move(wt) if kind == "attacken" else [x for x in pokewiki.held_items(wt) if x["spiel"] == sp]
                        if v:
                            got[name] = v
                except ValueError as e:
                    log(f"PokéWiki: Antwort nicht lesbar ({e})")
            out[kind][sp] = got
        if src.stopped:
            break
    # Karte von Legenden: Arceus (Kristalle, Verzerrungen, Massenauftreten, Bäume, Alphas, Items am Boden)
    karte = {}
    for i, area in enumerate(pokewiki.MAP_AREAS if not src.stopped else ()):
        STATE.update(step="PokéWiki: Karte", done=i, total=len(pokewiki.MAP_AREAS))
        got = {kind: src.get(pokewiki.map_url(kind, area)) for kind in pokewiki.MAP_KINDS}
        if src.stopped:
            break
        if got.get("pokemon"):
            karte[area] = {k: v for k, v in got.items() if v}
    out["karte"] = {"legends-arceus": karte} if karte else old.get("karte", {})
    texte = _wiki_texts(src, log, at)
    if texte:
        out["texte"] = texte
    pk = _pokopia_items_de(src, log, at)
    if pk:
        out["pokopia_items"] = pk
    habs = _pokopia_habitate(src, log)
    if habs:
        out["pokopia_habitate"] = habs
    chs = _pokopia_challenges(src, log)
    if chs:
        out["pokopia_challenges"] = chs
    cr = _crypto_listen(src, log)
    if cr:
        out["crypto"] = cr
    st["sources"]["pokewiki"] = src.result(seiten=sum(len(v) for k in ("attacken", "items") for v in out[k].values()),
                                           karten=len(karte), texte=sum(len(texte.get(k) or {}) for k in WIKI_TEXT_KINDS),
                                           pokopia_items=len(pk or {}), habitate=len(habs or []),
                                           challenges=len(chs or []), crypto=sum(len(v) for v in (cr or {}).values()))
    if src.blocked:
        st["rest"]["pokewiki"] = _iso(now() + timedelta(hours=REST_H))
    if src.stopped or not any(out["attacken"].values()):
        return dict(old, **{k: v for k, v in (("texte", texte), ("pokopia_items", pk), ("pokopia_habitate", habs),
                                              ("pokopia_challenges", chs), ("crypto", cr)) if v})
    store.save_json("pokewiki.json", {k: v for k, v in out.items() if k not in ("texte", "pokopia_items", "pokopia_habitate",
                                                                                 "pokopia_challenges", "crypto")})
    return out


WIKI_TEXT_KINDS = ("pokemon", "attacken", "faehigkeiten")
WIKI_TEXT_FORMAT = 2            # 0.99.45: Pokémon-Seiten tragen auch Pokopia (Bewohner); ein anderes Format holt alles neu
_WIKI_SUFFIX = {"attacken": " (Attacke)", "faehigkeiten": " (Fähigkeit)"}


def wiki_text_titles(con):
    """Deutsche Namen aller Arten, Attacken und Fähigkeiten: {Art der Seite: [Titel]}. Bei den Arten auch die Seiten der
    Sonderbewohner von Pokopia (pokewiki.SONDERBEWOHNER, 0.99.58)."""
    def names(sql):
        return sorted({r[0] for r in con.execute(sql) if r[0]})
    return {"pokemon": sorted(set(names("SELECT name FROM pokemon_species_names WHERE local_language_id = 6")) | set(pokewiki.SONDERBEWOHNER)),
            "attacken": names("SELECT name FROM attacke"),
            "faehigkeiten": names("SELECT name FROM ability_names WHERE local_language_id = 6 AND ability_id < 10000")}


def _wiki_page(kind, wt, titel=""):
    """Was aus einer Seite übernommen wird, oder None, wenn sie nichts davon trägt (etwa eine Begriffsklärung)."""
    if kind == "pokemon":
        v = {"texte": pokewiki.dex_texts(wt), "aufgaben": pokewiki.research_tasks(wt), "pokopia": pokewiki.pokopia_bewohner(wt, titel)}
        return v if v["texte"] or v["aufgaben"] or v["pokopia"] else None
    v = pokewiki.move_texts(wt) if kind == "attacken" else pokewiki.ability_texts(wt)
    return {"texte": v} if v else None


def _wiki_texts(src, log, at):
    """Deutsche Texte je Spiel aus dem PokéWiki (pokewiki_texte.json): {"stand", Art: {Name: {"texte": {Kürzel: Text},
    "aufgaben": […]}}}. Alle WIKI_TEXT_TAGE Tage alles neu, sonst nur Namen, die noch fehlen. Seiten, die die API in
    einer Antwort nicht mehr unterbringt, kommen in einer zweiten Runde; tragen Attacken oder Fähigkeiten nichts, wird
    „Name (Attacke)“ bzw. „Name (Fähigkeit)“ versucht."""
    old = store.load_json("pokewiki_texte.json", {})
    con = db.game()
    if con is None or src.stopped:
        return old
    try:
        titles = wiki_text_titles(con)
    except Exception as e:
        log(f"PokéWiki: Namen für Texte nicht lesbar ({e})")
        fehler.melden(e, "Namen für Texte", "pokewiki")
        return old
    finally:
        con.close()
    age = _ago(old.get("stand"), at)
    full = age is None or age >= timedelta(days=WIKI_TEXT_TAGE) or old.get("format") != WIKI_TEXT_FORMAT
    out = {"stand": old.get("stand"), "format": old.get("format"), "gefragt": dict(old.get("gefragt") or {})}
    asked = 0
    labels = {"pokemon": "Pokédex-Einträge", "attacken": "Attackentexte", "faehigkeiten": "Fähigkeitstexte"}

    def ask(kind, names, have):
        """Seiten holen; gibt (fehlt in der Antwort, ohne Texte) zurück. names: {Seitentitel: Name}."""
        nonlocal asked
        absent, empty, todo = [], [], list(names)
        for i in range(0, len(todo), WIKI_TEXT_BATCH):
            part = todo[i:i + WIKI_TEXT_BATCH]
            STATE.update(step=f"PokéWiki: {labels[kind]}", done=i, total=len(todo))
            t = src.get(pokewiki.batch_url(part))
            asked += 1
            if src.stopped:
                break
            try:
                got = pokewiki.pages(t or "{}")
            except ValueError as e:
                log(f"PokéWiki: Antwort nicht lesbar ({e})")
                got = {}
            for title in part:
                v = _wiki_page(kind, got[title], title) if title in got else None
                if v:
                    have[names[title]] = v
                else:
                    (absent if title not in got else empty).append(names[title])
        return absent, empty

    for kind in WIKI_TEXT_KINDS:
        have = dict(old.get(kind) or {})
        done = set() if full else set(out["gefragt"].get(kind) or ())
        todo = [t for t in titles[kind] if full or (t not in have and t not in done)]
        absent, empty = ask(kind, {t: t for t in todo}, have) if todo else ([], [])
        if absent and not src.stopped:              # fehlt in der Antwort: Antwort war voll, oder es gibt die Seite nicht
            a2, e2 = ask(kind, {t: t for t in absent}, have)
            empty += a2 + e2
        if empty and kind in _WIKI_SUFFIX and not src.stopped:
            ask(kind, {t + _WIKI_SUFFIX[kind]: t for t in empty}, have)
        out[kind] = have
        if todo and not src.stopped:
            out["gefragt"][kind] = sorted(set(titles[kind]) - set(have))      # ohne Texte: erst beim nächsten vollen Lauf
    if full and not src.stopped:
        out["stand"], out["format"] = _iso(at), WIKI_TEXT_FORMAT
    if asked:
        n = {k: len(out.get(k) or {}) for k in WIKI_TEXT_KINDS}
        log(f"PokéWiki: Texte für {n['pokemon']} Pokémon, {n['attacken']} Attacken und {n['faehigkeiten']} Fähigkeiten"
            + (" (unvollständig, Rest beim nächsten Abgleich)" if src.stopped else ""))
        store.save_json("pokewiki_texte.json", out)
    return out


POKOPIA_ITEM_FORMAT = 2       # 0.99.56: Itemseiten mit Rezepten; ein älterer Stand holt einmal alle Seiten neu


def _pokopia_items_de(src, log, at):
    """0.99.42: Pokopia-Items auf Deutsch aus dem PokéWiki (pokewiki_pokopia.json): {"stand", "items": {Seitentitel:
    {"de", "en", "text"}}, "ohne": [Titel ohne Infobox]}. Die Item-Liste kommt jedes Mal (eine Anfrage), die Itemseiten
    alle WIKI_TEXT_TAGE Tage ganz, sonst nur neue Titel. Gibt {Titel: {...}} zurück; bei Sperre gilt der letzte Lauf."""
    old = store.load_json("pokewiki_pokopia.json", {})
    have = dict(old.get("items") or {})
    if src.stopped:
        return have
    STATE.update(step="PokéWiki: Item-Liste von Pokopia")
    t = src.get(pokewiki.batch_url([pokewiki.POKOPIA_ITEMLISTE]), absent=(404,))
    if src.stopped or not t:
        return have
    try:
        titles = pokewiki.pokopia_itemliste(pokewiki.pages(t).get(pokewiki.POKOPIA_ITEMLISTE, ""))
    except ValueError as e:
        log(f"PokéWiki: Item-Liste von Pokopia nicht lesbar ({e})")
        fehler.melden(e, "Item-Liste Pokopia", "pokewiki")
        return have
    if not titles:
        log("PokéWiki: Item-Liste von Pokopia ohne Items, es gilt der letzte Lauf")
        return have
    age = _ago(old.get("stand"), at)
    full = age is None or age >= timedelta(days=WIKI_TEXT_TAGE) or old.get("format") != POKOPIA_ITEM_FORMAT
    ohne = set(old.get("ohne") or ()) if not full else set()
    todo = [x for x in titles if full or (x not in have and x not in ohne)]
    got = {} if full else {k: v for k, v in have.items() if k in titles}
    for i in range(0, len(todo), pokewiki.BATCH):
        STATE.update(step="PokéWiki: Items von Pokopia", done=i, total=len(todo))
        part = todo[i:i + pokewiki.BATCH]
        t = src.get(pokewiki.batch_url(part))
        if src.stopped:
            break
        try:
            seiten = pokewiki.pages(t or "{}")
        except ValueError as e:
            log(f"PokéWiki: Antwort nicht lesbar ({e})")
            seiten = {}
        for title in part:
            v = pokewiki.pokopia_item(seiten.get(title, ""))
            if v:
                got[title] = v
            else:
                ohne.add(title)
    if src.stopped:                     # unvollständig: Bisheriges behalten, Neues dazu
        got = dict(have, **got)
    fertig = full and not src.stopped
    out = {"stand": _iso(at) if fertig else old.get("stand"), "format": POKOPIA_ITEM_FORMAT if fertig else old.get("format"),
           "items": got, "ohne": sorted(ohne - set(got))}
    if todo:
        store.save_json("pokewiki_pokopia.json", out)
        log(f"PokéWiki: {len(got)} Items von Pokopia auf Deutsch, {sum(len(v.get('rezepte') or []) for v in got.values())} Rezepte" + (" (unvollständig, Rest beim nächsten Abgleich)" if src.stopped else ""))
    return got


def _pokopia_habitate(src, log):
    """0.99.43: Habitate von Pokopia aus dem PokéWiki, eine Seite (pokewiki.POKOPIA_HABITATE), gelesen mit
    pokewiki.pokopia_habitate; Ergebnis in pokewiki_habitate.json. Bei Sperre, Fehler oder leerer Seite gilt der letzte Lauf."""
    old = store.load_json("pokewiki_habitate.json", [])
    if src.stopped:
        return old
    STATE.update(step="PokéWiki: Habitate von Pokopia")
    t = src.get(pokewiki.batch_url([pokewiki.POKOPIA_HABITATE]), absent=(404,))
    if src.stopped or not t:
        return old
    try:
        habs = pokewiki.pokopia_habitate(pokewiki.pages(t).get(pokewiki.POKOPIA_HABITATE, ""))
    except ValueError as e:
        log(f"PokéWiki: Habitate von Pokopia nicht lesbar ({e})")
        fehler.melden(e, "Habitate Pokopia", "pokewiki")
        return old
    if not habs:
        log("PokéWiki: Habitate von Pokopia ohne Treffer, es gilt der letzte Lauf")
        return old
    store.save_json("pokewiki_habitate.json", habs)
    log(f"PokéWiki: {len(habs)} Habitate von Pokopia mit {sum(len(h['pokemon']) for h in habs)} Pokémon")
    return habs


def _crypto_listen(src, log):
    """0.99.62: Crypto-Pokémon in Colosseum und XD mit deutschen Trainern und Orten (pokewiki.CRYPTO_LISTEN, eine Anfrage
    für beide Seiten), gelesen mit pokewiki.crypto_liste; Ergebnis {Spiel: [...]} in pokewiki_crypto.json. Bei Sperre,
    Fehler oder leeren Tabellen gilt der letzte Lauf."""
    old = store.load_json("pokewiki_crypto.json", {})
    if src.stopped:
        return old
    STATE.update(step="PokéWiki: Crypto-Pokémon")
    t = src.get(pokewiki.batch_url(list(pokewiki.CRYPTO_LISTEN.values())), absent=(404,))
    if src.stopped or not t:
        return old
    try:
        seiten = pokewiki.pages(t)
        out = {sp: pokewiki.crypto_liste(seiten.get(titel, "")) for sp, titel in pokewiki.CRYPTO_LISTEN.items()}
    except ValueError as e:
        log(f"PokéWiki: Crypto-Listen nicht lesbar ({e})")
        fehler.melden(e, "Crypto-Listen", "pokewiki")
        return old
    out = {sp: rows for sp, rows in out.items() if rows} or {}
    if not out:
        log("PokéWiki: Crypto-Listen ohne Zeilen, es gilt der letzte Lauf")
        return old
    out = dict(old, **out)
    store.save_json("pokewiki_crypto.json", out)
    log("PokéWiki: Crypto-Pokémon " + ", ".join(f"{sp} {len(rows)}" for sp, rows in sorted(out.items())))
    return out


def _pokopia_challenges(src, log):
    """0.99.48: PokéLife-Challenges von Pokopia aus dem Artikel „Pokémon Pokopia“ (eine Anfrage je Lauf), gelesen mit
    pokewiki.pokopia_challenges; Ergebnis in pokewiki_challenges.json. Bei Sperre, Fehler oder leerer Tabelle gilt der letzte Lauf."""
    old = store.load_json("pokewiki_challenges.json", [])
    if src.stopped:
        return old
    STATE.update(step="PokéWiki: Challenges von Pokopia")
    t = src.get(pokewiki.batch_url([pokewiki.POKOPIA_SPIEL]), absent=(404,))
    if src.stopped or not t:
        return old
    try:
        chs = pokewiki.pokopia_challenges(pokewiki.pages(t).get(pokewiki.POKOPIA_SPIEL, ""))
    except ValueError as e:
        log(f"PokéWiki: Challenges von Pokopia nicht lesbar ({e})")
        fehler.melden(e, "Challenges Pokopia", "pokewiki")
        return old
    if not chs:
        log("PokéWiki: Challenges von Pokopia ohne Treffer, es gilt der letzte Lauf")
        return old
    store.save_json("pokewiki_challenges.json", chs)
    log(f"PokéWiki: {len(chs)} Challenges von Pokopia")
    return chs
