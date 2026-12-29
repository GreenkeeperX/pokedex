"""Einzel- und Doppelkampf (Smogon), Werte, Effort Levels und Schadensrechner.

Teil des Pakets app.abfragen; alle Namen sind auch dort erreichbar.
"""
import sqlite3

from .. import attacken, db, fehler, importer, regelwerk, schaden, smogon, store, typen

from .basis import ability_of, data, form_stats, form_types, game_of, no_abilities, profil
from .liste import _int, _ints
from .lernen import learnset, move_view, moves_of
from .teams import _paste_names, slot_details


# ------------------------------------------------------------------ Einzel- und Doppelkampf

def _mega_steine(D):
    """{(Art, Schlüssel des Mega-Steins): [Mega-Formen]} aus den Daten von Showdown."""
    if getattr(D, "mega_steine", None) is None:
        P, out = _paste_names(D), {}
        con = db.game()
        try:
            for sid, item in con.execute("SELECT id, item FROM sd_pokemon WHERE item IS NOT NULL"):
                f = D.forms.get(P["form"].get(sid))
                if f and f["mega"]:
                    out.setdefault((f["art"], importer._sd_key(item)), []).append(f["id"])
        except sqlite3.OperationalError as err:        # Datenbank vor 0.99.107, ohne Spalte item: ohne Mega-Formen bis zum nächsten Bau
            fehler.melden(err)
        finally:
            con.close()
        D.mega_steine = out
    return D.mega_steine


def _mega_form(D, fid, item):
    """Die Mega-Form von fid, wenn item (ID) ihr Mega-Stein ist, sonst fid selbst. Hat die Art mehrere mit demselben Stein, zählt die zur Form."""
    f, name = D.forms.get(fid), _paste_names(D)["item_en"].get(_int(item)) if _int(item) else None
    if not f or f["mega"] or not name:
        return fid
    megas = _mega_steine(D).get((f["art"], importer._sd_key(name)), [])
    return next((i for i in megas if D.forms[i]["kennung"].startswith(f["kennung"] + "-")), megas[0] if megas else fid)


def haeufigstes_set(D, r):
    """Das häufigste Set eines Eintrags der Nutzungsstatistik (smogon.digest): {form, wesen, sp, item, faehigkeit, attacken, anteil}. Wesen und
    Punkte gehören zusammen (häufigste Verteilung), Item und Attacken zählt Smogon einzeln. Ist das häufigste Item der passende
    Mega-Stein, ist form die Mega-Form mit ihrer Fähigkeit. None ohne Verteilung; anteil in Prozent: verteilung, item."""
    P, key = _paste_names(D), importer._sd_key
    f = D.forms.get(P["form"].get(key(r["name"])))
    v = smogon.verteilung((r.get("verteilungen") or [[None]])[0][0])
    if not f or not v or max(v[1]) > schaden.SP_MAX:
        return None
    item, i_pct = (r.get("items") or [[None, None]])[0]
    f = D.forms[_mega_form(D, f["id"], P["item"].get(key(item or "")))]
    abil = (r.get("faehigkeiten") or [[None]])[0][0]
    return {"form": f["id"], "wesen": P["nat"].get(key(v[0])), "sp": v[1], "item": P["item"].get(key(item or "")),
            "faehigkeit": next((a for a, h in f["faehigkeiten"] if not h), None) if f["mega"] else P["abil"].get(key(abil or "")),
            "attacken": [i for i in (P["move"].get(key(m)) for m, _ in r.get("attacken") or []) if i],
            "anteil": {"verteilung": r["verteilungen"][0][1], "item": i_pct}}


def _set_text(D, s):
    """„Pfiffig, 32 KP / 32 Vert / 2 SpV, Tsitrusbeere“."""
    P = _paste_names(D)
    werte = " / ".join(f"{n} {k}" for n, k in zip(s.get("sp") or [], ("KP", "Ang", "Vert", "SpA", "SpV", "Init")) if n)
    return ", ".join(x for x in (P["nat_de"].get(_int(s.get("wesen"))), werte or "ohne Punkte", P["item_de"].get(_int(s.get("item")))) if x)


def _statistik(art):
    return store.load_json(smogon.DATEIEN["einzel" if art == "einzel" else "doppel"], {})


def _als_mega(D, fid, d):
    """Angaben d eines Platzes mit der Form, in der er kämpft: mit Mega-Stein die Mega-Form und ihre Fähigkeit."""
    form = _mega_form(D, fid, d.get("item"))
    return dict(d, form=form, faehigkeit=None) if form != fid else dict(d, form=fid)


def _zeilen(D, art):
    """{Form: Eintrag} der Nutzungsstatistik einer Kampfart; bei doppelten Einträgen zählt der häufigere."""
    P, key = _paste_names(D), importer._sd_key
    return {P["form"].get(key(r["name"])): r for r in reversed(_statistik(art).get("pokemon") or [])}


def _set_von(D, fid, zeilen):
    """Das häufigste Set einer Form aus zeilen oder None. Ist sie eine Mega-Form ohne eigenen Eintrag, gilt der ihrer Art, wenn er
    ihren Mega-Stein trägt."""
    f, r = D.forms.get(fid), zeilen.get(fid)
    if r or not f or not f["mega"]:
        return haeufigstes_set(D, r) if r else None
    s = next((haeufigstes_set(D, x) for i, x in zeilen.items() if i in D.forms and D.forms[i]["art"] == f["art"]), None)
    return s if s and s["form"] == fid else None


def _mit_sets(D, body):
    """body einer Schadensrechnung mit vert "set": jeder Verteidiger bekommt in verteidiger_details sein Set: mit verteidiger_details (eigenes Team)
    das eingetragene, sonst das häufigste der Nutzungsstatistik (art: einzel, sonst doppel). Ohne Punkte oder Eintrag: nicht investiert."""
    g = game_of(D, body.get("spiel"))[0]
    if not g or profil(g)["werte"] != "sp":
        return dict(body, vert="0")
    ids = _ints(body.get("verteidiger"))
    vd = body.get("verteidiger_details") if isinstance(body.get("verteidiger_details"), list) else None
    zeilen, out = _zeilen(D, body.get("art")), []
    for k, vid in enumerate(ids):
        if vd is not None:
            d = vd[k] if k < len(vd) and isinstance(vd[k], dict) else {}
            out.append(dict({"sp": [0] * 6}, **{n: x for n, x in _als_mega(D, vid, d).items() if x}, set=_set_text(D, d)))
            continue
        s = _set_von(D, vid, zeilen)
        out.append(dict(s, set=_set_text(D, s)) if s else {"sp": [0] * 6, "set": ""})
    return dict(body, vert="einzeln", verteidiger_details=out)



def smogon_view(spiel=None, art=None):
    """Häufige Gegner aus der Nutzungsstatistik, mit IDs und deutschen Namen, soweit zuzuordnen. art: einzel oder doppel (sonst).
    regelwerk: das der Statistik („M-C“) oder leer; aktuell: das heute gültige, wenn es ein anderes ist, sonst leer."""
    d = _statistik(art)
    D = data()
    if not d.get("pokemon") or not D:
        return {"format": d.get("format", ""), "monat": d.get("monat", ""), "rows": []}
    P = _paste_names(D)
    key = importer._sd_key
    g, gen, _ = game_of(D, spiel)

    def de(kind, pairs):
        out = []
        for n, pct in pairs:
            i = P[kind].get(key(n))
            if kind == "move":
                name = D.moves[i]["name"] if i in D.moves else n
            elif kind == "typ":
                name = D.types.get(i, n)
            else:
                name = P[kind + "_de"].get(i) or n if i else n
            out.append([name, pct])
        return out
    rows = []
    for r in d["pokemon"]:
        fid = P["form"].get(key(r["name"]))
        f = D.forms.get(fid)
        s = haeufigstes_set(D, r) if g and profil(g)["werte"] == "sp" else None
        if s:
            sf = D.forms[s["form"]]
            s = {"form": s["form"], "name": sf["name"], "typen": form_types(D, sf, gen), "text": _set_text(D, s), "anteil": s["anteil"]}
        rows.append({"id": fid, "set": s, "name": f["name"] if f else r["name"], "en": r["name"], "anteil": r["anteil"],
                     "typen": form_types(D, f, gen) if f else [], "werte": f["werte"] if f else None,
                     "attacken": de("move", r.get("attacken", [])), "items": de("item", r.get("items", [])),
                     "faehigkeiten": de("abil", r.get("faehigkeiten", [])), "tera": de("typ", r.get("tera", [])),
                     "partner": [P["form"].get(key(x)) for x in r.get("partner", []) if P["form"].get(key(x))]})
    aus, heute = regelwerk.aus_format(d.get("format")), regelwerk.stand(g["kennung"]) if g else None
    return {"regelwerk": aus, "aktuell": heute["name"] if heute and aus and heute["name"] != aus else "",
            "format": d.get("format", ""), "monat": d.get("monat", ""), "grenze": d.get("grenze", 0),
            "kaempfe": d.get("kaempfe", 0), "rows": rows}


def _kampf_mitglieder(D, body, roles):
    """Mitglieder für die Bewertung (Aufbau in doppel.py): gewählte Attacken, Fähigkeit und lernbare Attacken aus roles."""
    g, gen, _ = game_of(D, body.get("spiel"))
    ids = _ints(body.get("ids"))[:6]
    per = slot_details(body.get("details"), ids)
    if getattr(D, "move_target", None) is None:
        con = db.game()
        try:
            D.move_target = dict(con.execute("SELECT id, target_id FROM moves"))
        finally:
            con.close()
    role_moves = {k for _, _, _, ks in roles for k in ks}
    con = db.game()
    try:
        ms = []
        for i, d in zip(ids, per):
            f = D.forms.get(i)
            if not f:
                continue
            aid = _int(d.get("faehigkeit"))
            if no_abilities(g):
                abil = None
            elif aid in D.abilities:
                abil = D.abilities[aid][0]
            else:
                abil = ability_of(D, f, g)
            abil_name = next((n for k, n in D.abilities.values() if k == abil), abil) if abil else None
            moves = []
            for mid in _ints(d.get("attacken")):
                m = D.moves.get(mid)
                if m:
                    v = move_view(D, m, g)
                    moves.append({"kennung": m["kennung"], "name": v["name"], "typ": v["typ"], "ziel": D.move_target.get(mid), "klasse": v["klasse"],
                                  "schaden": m["klasse"] != attacken.STATUS and bool(v["staerke"])})
            learn = {}
            for mid, _meth, _lv, _mas in learnset(con, D, f, g)[0]:
                m = D.moves.get(mid)
                if m and m["kennung"] in role_moves:
                    learn[m["kennung"]] = m["name"]
            ms.append({"name": f["name"], "typen": form_types(D, f, gen), "init": f["init"], "faehigkeit": abil,
                       "faehigkeit_name": abil_name, "attacken": moves, "lernbar": learn})
    finally:
        con.close()
    return ms


def team_doubles(body):
    """Doppelkampf-Bewertung des Teams (ids, details, spiel) mit Rollen, Flächenattacken und Tempo."""
    from .. import doppel
    D = data()
    if not D:
        return {}
    return doppel.evaluate(_kampf_mitglieder(D, body, doppel.ROLES), game_of(D, body.get("spiel"))[2], D.type_key)


def team_singles(body):
    """Einzelkampf-Bewertung des Teams (ids, details, spiel) mit Rollen, Angriffsarten und Tempo."""
    from .. import einzel
    D = data()
    if not D:
        return {}
    return einzel.evaluate(_kampf_mitglieder(D, body, einzel.ROLES))


# ------------------------------------------------------------------ Schadensrechner

def effort_view(body):
    """Effort Levels (Legenden: Arceus) einer Form: Werte je Stufe, Ziel und nötige Leistungs-Items (app/effort.py).
    body: spiel, id, level, wesen (ID), el, ziel (je sechs Stufen 0–10). Dazu die Wesen zur Auswahl."""
    from .. import effort
    D = data()
    f = D.forms.get(_int(body.get("id"))) if D else None
    if not f:
        raise ValueError("Pokémon nicht gefunden")
    _, gen, _ = game_of(D, body.get("spiel"))
    P = _paste_names(D)
    wesen = _int(body.get("wesen"))
    level = min(100, max(1, _int(body.get("level")) or 50))
    six = lambda v: [_int(x) or 0 for x in v][:6] if isinstance(v, list) and len(v) == 6 else None
    out = effort.view(form_stats(D, f, gen)[0], level, six(body.get("el")), six(body.get("ziel")), P["nat_mod"].get(wesen) if wesen else None)
    out["wesen_liste"] = sorted(({"id": i, "name": n, "mod": P["nat_mod"].get(i)} for i, n in P["nat_de"].items()), key=lambda x: x["name"])
    out["wesen"] = wesen
    return out


def stats_view(body):
    """Werte-Diagramm einer Form (Profilfeld werte: dv, ev, av oder sp): body spiel, id, level, wesen (ID), ivs, evs, ziel (je
    sechs Zahlen; bis Generation 2 DVs und Stat Exp, in Champions sind evs Statuspunkte). Dazu die Wesen zur Auswahl (ab Generation 3)."""
    D = data()
    f = D.forms.get(_int(body.get("id"))) if D else None
    if not f:
        raise ValueError("Pokémon nicht gefunden")
    g, gen, _ = game_of(D, body.get("spiel"))
    werte = profil(g)["werte"]
    if werte in ("el", "ohne"):             # eigene Formel (Effort Levels, effort.py) oder nicht gerechnet
        return {"rows": [], "hinweis": "In diesem Spiel rechnen die Werte anders."}
    P = _paste_names(D)
    wesen = _int(body.get("wesen"))
    level = min(100, max(1, _int(body.get("level")) or 50))
    six = lambda v: [_int(x) for x in v][:6] if isinstance(v, list) and len(v) == 6 else None
    out = schaden.stat_view(form_stats(D, f, gen)[0], level, gen, six(body.get("ivs")), six(body.get("evs")),
                            six(body.get("ziel")), P["nat_mod"].get(wesen) if wesen and gen >= 3 else None,
                            lgpe=werte == "av", sp=werte == "sp")
    out["wesen_liste"] = sorted(({"id": i, "name": n, "mod": P["nat_mod"].get(i)} for i, n in P["nat_de"].items()),
                                key=lambda x: x["name"]) if gen >= 3 else []
    out["wesen"] = wesen if gen >= 3 else None
    out["minzen"] = gen >= 8 and werte != "sp"
    return out


def effort_team(body):
    """Effort Levels des ganzen Teams (Legenden: Arceus): je Mitglied Stufen (None = nicht eingetragen, gerechnet mit 0),
    Werte jetzt und am Ziel, fehlende Leistungs-Items; dazu die Summe für das Team."""
    from .. import effort
    D = data()
    if not D:
        return {"mitglieder": [], "bonbons": [0] * len(effort.STEINE), "sorten": [s[0] for s in effort.STEINE]}
    _, gen, _ = game_of(D, body.get("spiel"))
    P = _paste_names(D)
    details = slot_details(body.get("details"), _ints(body.get("ids")))
    out, total = [], [0] * len(effort.STEINE)
    for i, fid in enumerate(_ints(body.get("ids"))[:6]):
        f = D.forms.get(fid)
        if not f:
            continue
        d = details[i] if i < len(details) else {}
        six = lambda v: v if isinstance(v, list) and len(v) == 6 else None
        el = six(d.get("el"))
        v = effort.view(form_stats(D, f, gen)[0], min(100, max(1, _int(d.get("level")) or 50)), el, six(d.get("el_ziel")) or el,
                        P["nat_mod"].get(_int(d.get("wesen"))) if _int(d.get("wesen")) else None)
        total = [a + b for a, b in zip(total, v["bonbons"])]
        out.append({"id": fid, "slot": i, "name": f["name"], "eingetragen": el is not None, "level": v["level"],
                    "el": [r["el"] for r in v["rows"]], "ziel": [r["ziel"] for r in v["rows"]],
                    "werte": [r["wert"] for r in v["rows"]], "werte_ziel": [r["wert_ziel"] for r in v["rows"]], "bonbons": v["bonbons"]})
    return {"mitglieder": out, "bonbons": total, "sorten": [s[0] for s in effort.STEINE]}


def damage_matrix(body):
    """Übersicht für den Schadensrechner: je Team-Platz und Gegner die stärkste der gewählten Schadens-Attacken
    {rows: [{slot, id, name, zellen: [{gegner, attacke, min_pct, max_pct, sicher, moeglich, eff} | None]}], gegner: [{id, name}]}."""
    D = data()
    if not D:
        return {}
    if body.get("vert") == "set":
        body = _mit_sets(D, body)
    ids = _ints(body.get("ids"))[:6]
    per = slot_details(body.get("details"), ids)
    vd = body.get("verteidiger_details") if isinstance(body.get("verteidiger_details"), list) else []
    pairs = [(v, vd[k] if k < len(vd) else {}) for k, v in enumerate(_ints(body.get("verteidiger"))[:30]) if v in D.forms]
    foes, body = [v for v, _ in pairs], dict(body, verteidiger_details=[x for _, x in pairs])
    out = []
    for i, fid in enumerate(ids):
        best = [None] * len(foes)
        for mid in (per[i].get("attacken") or [])[:4]:
            r = damage_view(dict(body, slot=i, attacke=mid, verteidiger=foes))
            if r.get("hinweis"):
                return {"rows": [], "gegner": [], "hinweis": r["hinweis"]}
            by = {x["id"]: x for x in r.get("rows", [])}
            for k, vid in enumerate(foes):
                x = by.get(vid)
                if x and (best[k] is None or x["max_pct"] > best[k]["max_pct"]):
                    best[k] = dict(x, attacke=r["attacke"], typ=r["typ"], level=r["level"])
        if fid in D.forms:
            out.append({"slot": i, "id": fid, "name": D.forms[fid]["name"], "zellen": best})
    return {"rows": out, "gegner": [{"id": v, "name": D.forms[v]["name"]} for v in foes]}


def damage_gegen(body):
    """Gegenrichtung der Übersicht: die Gegner (verteidiger, höchstens 30) greifen das Team (ids, details) an, jeder mit den häufigsten Attacken
    seines Sets. Gleicher Aufbau wie damage_matrix: rows sind die Mitglieder, zellen je Gegner seine stärkste Attacke gegen das Mitglied.
    Gegner ohne Set in der Nutzungsstatistik bleiben leer."""
    D = data()
    if not D:
        return {}
    g = game_of(D, body.get("spiel"))[0]
    if not g or profil(g)["werte"] != "sp":                # Spiel ohne Statuspunkte: keine Sets
        return {"rows": [], "gegner": []}
    ids = _ints(body.get("ids"))[:6]
    team = _mit_sets(D, dict(body, verteidiger=ids, verteidiger_details=slot_details(body.get("details"), ids))).get("verteidiger_details")
    foes = [v for v in _ints(body.get("verteidiger"))[:30] if v in D.forms]
    sets = _mit_sets(D, dict(body, verteidiger=foes, verteidiger_details=None))
    spalten, namen = [], []
    for vid, s in zip(foes, sets.get("verteidiger_details") or []):
        best = {}
        for mid in s.get("attacken") or []:
            r = damage_view({"spiel": body.get("spiel"), "ids": [s["form"]], "details": [s], "slot": 0, "attacke": mid, "verteidiger": ids, "vert": "einzeln",
                             "verteidiger_details": team, "krit": body.get("krit"), "flaeche": body.get("flaeche"), "wetter": body.get("wetter"), "stufen": body.get("stufen")})
            for x in r.get("rows", []):
                if x["platz"] not in best or x["max_pct"] > best[x["platz"]]["max_pct"]:
                    best[x["platz"]] = dict(x, attacke=r["attacke"], typ=r["typ"], level=r["level"])
        spalten.append(best)
        namen.append({"id": vid, "name": D.forms[s.get("form") or vid]["name"], "set": s.get("set", "")})
    return {"rows": [{"slot": i, "id": fid, "name": D.forms[fid]["name"], "zellen": [b.get(i) for b in spalten]}
                     for i, fid in enumerate(ids) if fid in D.forms], "gegner": namen}


def _kaempfer(D, g, fid, d, zeilen):
    """Angaben eines Pokémon für die Auswahlhilfe: d, wo etwas fehlt das häufigste Set und zuletzt die empfohlenen Attacken der Detailseite.
    Dazu init (mit Wahlschal) und angenommen: was nicht eingetragen war (punkte, attacken)."""
    s, d, fehlt = _set_von(D, fid, zeilen) or {}, dict(d), []
    if not d.get("sp"):
        fehlt.append("punkte")
        d.update(sp=s.get("sp") or [0] * 6, wesen=d.get("wesen") or s.get("wesen"))
    if not d.get("item") and s.get("item") and fehlt:
        d["item"] = s["item"]
    d = _als_mega(D, fid, d)
    schaden_von = lambda ids: [i for i in ids if i in D.moves and D.moves[i]["klasse"] in (2, 3)]
    if not schaden_von(d.get("attacken") or []):
        fehlt.append("attacken")
        d["attacken"] = schaden_von(s.get("attacken") or []) or [m["id"] for m in (moves_of(fid, {"spiel": g["kennung"]}) or {}).get("moveset", [])]
    P, f = _paste_names(D), D.forms[d["form"]]
    mod = P["nat_mod"].get(_int(d.get("wesen"))) if _int(d.get("wesen")) else None
    nat = 1.1 if mod and mod[0] == 5 else 0.9 if mod and mod[1] == 5 else 1.0
    init = schaden.stat(form_stats(D, f, game_of(D, g["kennung"])[1])[0][5], 50, 31, schaden.sp_ev(min(schaden.SP_MAX, d["sp"][5])), nat)
    schal = _calc_names(D)["items"].get(_int(d.get("item")), ("",))[0] == "choice-scarf"
    return dict(d, attacken=schaden_von(d["attacken"])[:smogon.KEEP], init=init * 3 // 2 if schal else init, angenommen=fehlt, set=_set_text(D, d))


def team_auswahl(body):
    """Auswahlhilfe für die Teamvorschau (app/auswahl.py): body spiel, art (einzel, doppel), ids, details, gegner (Form-IDs, höchstens sechs),
    eingesetzt (Form-IDs der eigenen Wahl; vollzählig bewertet sie eigene: {wertung, offen}, sonst None).
    {groesse, gegner: [{id, form, name, set, init, angenommen}], team: [{slot, id, name, init, angenommen, zellen: [{wert, tempo, ich, er}]}],
    eigene, vorschlaege: [{ids, namen, wertung, antworten: [Name je Gegner], offen: [Namen]}]}. ich und er: {attacke, min_pct, max_pct, treffer} der
    besten Attacke oder None. Nur in Spielen mit Statuspunkten, sonst leer."""
    from .. import auswahl
    leer = {"groesse": 0, "gegner": [], "team": [], "eigene": None, "vorschlaege": []}
    D = data()
    g = game_of(D, body.get("spiel"))[0] if D else None
    if not g or profil(g)["werte"] != "sp":
        return leer
    art = "doppel" if body.get("art") == "doppel" else "einzel"
    zeilen = _zeilen(D, art)
    ids = _ints(body.get("ids"))[:6]
    plaetze = [(n, i, d) for n, (i, d) in enumerate(zip(ids, slot_details(body.get("details"), ids))) if i in D.forms]
    team = [_kaempfer(D, g, i, d, zeilen) for _, i, d in plaetze]
    foes = [i for i in dict.fromkeys(_ints(body.get("gegner"))) if i in D.forms][:6]
    gegen = [_kaempfer(D, g, i, {}, zeilen) for i in foes]
    if not team or not gegen:
        return dict(leer, groesse=auswahl.GROESSE[art])

    def beste(seite, andere):
        """Je Kämpfer die Attacke mit dem größten durchschnittlichen Schaden gegen jeden der anderen Seite."""
        out = []
        for a in seite:
            zeile = [None] * len(andere)
            for mid in a["attacken"]:
                r = damage_view({"spiel": g["kennung"], "ids": [a["form"]], "details": [a], "slot": 0, "attacke": mid, "verteidiger": [x["form"] for x in andere],
                                 "vert": "einzeln", "verteidiger_details": andere, "flaeche": False if art == "einzel" else None})
                for x in r.get("rows", []):
                    mittel = (x["min_pct"] + x["max_pct"]) / 2
                    if mittel > 0 and (zeile[x["platz"]] is None or mittel > zeile[x["platz"]]["mittel"]):
                        zeile[x["platz"]] = {"attacke": r["attacke"], "min_pct": x["min_pct"], "max_pct": x["max_pct"], "treffer": auswahl.treffer(mittel), "mittel": mittel}
            out.append([{k: v for k, v in z.items() if k != "mittel"} if z else None for z in zeile])
        return out
    ich, er = beste(team, gegen), beste(gegen, team)
    name = lambda x: D.forms[x["form"]]["name"]
    zellen = []
    for i, m in enumerate(team):
        zellen.append([])
        for k, v in enumerate(gegen):
            a, b, tempo = ich[i][k], er[k][i], (m["init"] > v["init"]) - (m["init"] < v["init"])
            zellen[i].append({"wert": auswahl.duell(a and a["treffer"], b and b["treffer"], tempo), "tempo": tempo, "ich": a, "er": b})
    werte = [[z["wert"] for z in zeile] for zeile in zellen]
    wahl = [next((s for s, (_, i, _) in enumerate(plaetze) if i == x), None) for x in dict.fromkeys(_ints(body.get("eingesetzt")))]
    eigene = auswahl.bewerte(werte, wahl) if None not in wahl and len(wahl) == min(auswahl.GROESSE[art], len(team)) else None
    gruppen = auswahl.waehle(werte, auswahl.GROESSE[art],
                             {i for i, m in enumerate(team) if D.forms[m["form"]]["mega"]})
    return {"groesse": auswahl.GROESSE[art],
            "gegner": [{"id": i, "form": v["form"], "name": name(v), "set": v["set"], "init": v["init"], "angenommen": "attacken" in v["angenommen"] and i not in zeilen}
                       for i, v in zip(foes, gegen)],
            "team": [{"slot": n, "id": i, "name": name(m), "init": m["init"], "angenommen": m["angenommen"], "zellen": z} for (n, i, _), m, z in zip(plaetze, team, zellen)],
            "eigene": {"wertung": eigene["wertung"], "offen": [name(gegen[k]) for k in eigene["offen"]]} if eigene else None,
            "vorschlaege": [{"ids": [plaetze[s][1] for s in x["slots"]], "namen": [name(team[s]) for s in x["slots"]], "wertung": x["wertung"],
                             "antworten": [name(team[s]) for s in x["antworten"]], "offen": [name(gegen[k]) for k in x["offen"]]} for x in gruppen]}


def damage_view(body):
    """Schaden einer Attacke eines Team-Platzes (ids, details, slot, attacke) gegen Verteidiger (verteidiger: [Form-IDs]).
    Optionen: krit, flaeche (None = nach dem Ziel der Attacke, nur im Doppel), vert ("0", "kp", "kp_vert": Investition
    der Verteidiger; "set", nur Champions: je Verteidiger sein Set mit Punkten, Wesen, Item, Fähigkeit und Mega-Form, _mit_sets), tera_vert (Tera-Typ der Verteidiger), level (eigenes Level, sonst aus dem Platz oder 50),
    level_vert (Level der Verteidiger, sonst wie der Angreifer), wetter ("sonne", "regen"), stufen (Statusstufen {"a": sechs Zahlen des
    Angreifers, "v": sechs der Verteidiger}, −6 bis +6 je Wert, nicht in Legenden: Arceus). In Champions immer Level 50,
    Statuspunkte (sp) statt EVs und IVs und keine Terakristallisierung.
    Fähigkeit und Item des Platzes zählen, wenn sie ohne Bedingung wirken (schaden.MODS); bei den Verteidigern die erste
    Fähigkeit, wenn sie die Typwirkung ändert. Generation 1 und 2: eigene Formel (schaden.calc_old)."""
    from .. import doppel
    D = data()
    if not D:
        return {}
    if body.get("vert") == "set":
        body = _mit_sets(D, body)
    einzeln = body.get("vert") == "einzeln"          # je Verteidiger eigene Punkte und Wesen
    g, gen, ch = game_of(D, body.get("spiel"))
    ids = _ints(body.get("ids"))[:6]
    per = slot_details(body.get("details"), ids)
    slot = _int(body.get("slot")) or 0
    if slot >= len(ids) or ids[slot] not in D.forms or _int(body.get("attacke")) not in D.moves:
        return {"rows": []}
    f, d = D.forms[ids[slot]], per[slot]
    if profil(g)["werte"] == "sp":                   # mit Mega-Stein greift die Mega-Form an
        d = _als_mega(D, f["id"], d)
        f = D.forms[d["form"]]
    mv = move_view(D, D.moves[_int(body.get("attacke"))], g)
    kennung = D.moves[mv["id"]]["kennung"]
    pr = profil(g)
    champ = not g or pr["kampf"]             # Kampfspiel (und ohne Spiel): Level 50 fest
    level = 50 if champ else min(100, max(1, _int(body.get("level")) or _int(d.get("level")) or 50))
    d_level = level if champ else min(100, max(1, _int(body.get("level_vert")) or level))
    P = _paste_names(D) if _int(d.get("wesen")) else None
    mod = P["nat_mod"].get(_int(d["wesen"])) if P else None
    ai, di, vom_ziel = schaden.stellen(kennung, mv["klasse"], gen)
    nat = 1.1 if mod and mod[0] == ai else 0.9 if mod and mod[1] == ai else 1.0
    evs, ivs = d.get("evs"), d.get("ivs")
    a_ev = _int(evs[ai]) if isinstance(evs, list) and len(evs) == 6 else None
    a_iv = _int(ivs[ai]) if isinstance(ivs, list) and len(ivs) == 6 and ivs[ai] is not None else 31
    punkte = pr["werte"] == "sp"             # Champions: Statuspunkte, gerechnet als gleichwertige EVs mit IV 31
    a_sp = None
    if punkte:
        sps = d.get("sp")
        a_sp = min(schaden.SP_MAX, max(0, _int(sps[ai]) or 0)) if isinstance(sps, list) and len(sps) == 6 else None
        a_ev, a_iv = None if a_sp is None else schaden.sp_ev(a_sp), 31
    tera = _int(d.get("tera")) if _int(d.get("tera")) in D.types else None
    a_types = form_types(D, f, gen)
    if getattr(D, "move_target", None) is None:
        con = db.game()
        try:
            D.move_target = dict(con.execute("SELECT id, target_id FROM moves"))
        finally:
            con.close()
    doubles = pr["kampf"]                    # Doppelkampf: Flächenattacken treffen schwächer
    spread = body.get("flaeche")
    spread = (doubles and D.move_target.get(mv["id"]) in (doppel.ALL_OTHERS, doppel.ALL_FOES)) if spread is None else bool(spread)
    inv = {"0": (0, 0), "kp": (schaden.EV_MAX, 0), "kp_vert": (schaden.EV_MAX, schaden.EV_MAX)}.get(str(body.get("vert") or "0"), (0, 0))
    d_tera = _int(body.get("tera_vert")) if _int(body.get("tera_vert")) in D.types else None
    if pr["kampf"] and not pr["tera"]:
        tera = d_tera = None
    wetter = str(body.get("wetter") or "") if gen >= 2 and str(body.get("wetter") or "") in schaden.WEATHER else ""
    names = _calc_names(D)
    item_id = _int(d.get("item"))
    a_item = names["items"].get(item_id, ("", ""))[0] if item_id else ""
    abil_id = _int(d.get("faehigkeit"))
    a_abil = (D.abilities.get(abil_id, ("",))[0] if abil_id else "") or (ability_of(D, f, g) or "")
    if no_abilities(g):
        a_abil = ""
    tkey = D.type_key.get(mv["typ"], "")
    from .. import effort
    art = "" if pr["schaden"] == "hauptreihe" else pr["schaden"]       # "la" oder "lgpe": eigene Werte-Formel
    a_base, EV_ALL = form_stats(D, f, gen)[0], schaden.EV_MAX
    six = lambda v, d: [max(0, _int(x) or 0) for x in v][:6] if isinstance(v, list) and len(v) == 6 else [d] * 6
    a_el, a_av = six(d.get("el"), 0), six(d.get("avs"), 0)
    if art:
        a_item = a_abil = ""
    if art == "la":                        # kein Tera, keine Flächenregel der Doppelkämpfe; Wetter rechnen wir dort nicht ein
        tera = d_tera = None
        spread, wetter = False, ""
    haut = schaden.haut_typ(a_abil, kennung, tkey, gen, bool(tera))       # Zenithaut, Drachenschicht …: Normal wird zu einem anderen Typ
    neu_typ = next((i for i, k in D.type_key.items() if k == haut), None) if haut else None
    if neu_typ:
        mv, tkey = dict(mv, typ=neu_typ), haut
    ch = typen.fuer_attacke(ch, kennung, mv["typ"])
    kontakt = "contact" in (mv.get("merkmale") or ())
    stufen = body.get("stufen") if isinstance(body.get("stufen"), dict) and art != "la" else {}
    st_a, st_v = ([max(-6, min(6, _int(x) or 0)) for x in s] if isinstance(s, list) and len(s) == 6 else [0] * 6 for s in (stufen.get("a"), stufen.get("v")))
    rows, used = [], []
    for wann, text in ((ai == 2, "rechnet mit der eigenen Verteidigung"), (vom_ziel, "rechnet mit dem Angriff des Ziels"),
                       (mv["klasse"] == 3 and di == 2, "trifft auf die Verteidigung statt der Sp.-Verteidigung"),
                       (st_v[di] and kennung in schaden.OHNE_VERT_STUFEN, "übergeht die Statusstufen der Verteidigung")):
        if wann:
            used.append(("attacke", mv["name"], text))
    vdet = body.get("verteidiger_details") if isinstance(body.get("verteidiger_details"), list) else []
    d_level0 = d_level
    for k, vid in enumerate(_ints(body.get("verteidiger"))[:60]):
        v = D.forms.get(vid)
        vd = vdet[k] if k < len(vdet) and isinstance(vdet[k], dict) else {}
        # Level je Gegner (Trainerteams), sonst das gemeinsame
        d_level = min(100, max(1, _int(vd.get("level")))) if _int(vd.get("level")) and not champ else d_level0
        v_item = names["items"].get(_int(vd.get("item")), ("", ""))[0] if _int(vd.get("item")) and not art and gen >= 2 else ""
        if not v or mv["klasse"] not in (2, 3) or not mv["staerke"]:
            continue
        d_nat, d_ab = 1.0, ability_of(D, v, g)
        if einzeln:
            v = D.forms.get(_int(vd.get("form"))) or v
            vsp = six(vd.get("sp"), 0)
            inv = tuple(schaden.sp_ev(min(schaden.SP_MAX, vsp[i])) for i in (0, di))
            vmod = _paste_names(D)["nat_mod"].get(_int(vd.get("wesen"))) if _int(vd.get("wesen")) else None
            d_nat = 1.1 if vmod and vmod[0] == di else 0.9 if vmod and vmod[1] == di else 1.0
            d_ab = D.abilities.get(_int(vd.get("faehigkeit")), (None,))[0] or ability_of(D, v, g)
        v_types = form_types(D, v, gen)
        vb = form_stats(D, v, gen)[0]
        an, an_info = None, ""                   # Schmarotzer: der Angriffswert kommt vom Verteidiger
        if vom_ziel:
            an_ev = schaden.sp_ev(min(schaden.SP_MAX, vsp[1])) if einzeln else 0
            an_nat = (1.1 if vmod and vmod[0] == 1 else 0.9 if vmod and vmod[1] == 1 else 1.0) if einzeln else 1.0
            an = schaden.stat_lgpe(vb[1], d_level, 31, 0) if art == "lgpe" else schaden.stat(vb[1], d_level, 31, an_ev, an_nat)
            an_info = f"vom Ziel: Basis {vb[1]}, Level {d_level}, " + (f"{schaden.ev_sp(an_ev)} Punkte" if punkte else "ohne Investition")
            an_info += f", Wesen ×{an_nat:g}".replace(".", ",") if an_nat != 1.0 else ""
        roh = ((st_v if vom_ziel else st_a)[ai], st_v[di])
        wirk = schaden.wirksam(*roh, crit=bool(body.get("krit")), gen=gen, attacke=kennung, a_ability=a_abil, d_ability=d_ab or "")
        for ab, i, text in ((d_ab, 0, "Statusstufen des Angriffswerts zählen nicht"), (a_abil, 1, "Statusstufen des Ziels zählen nicht")):
            if ab == "unaware" and roh[i] and ("faehigkeit", ab, text) not in used:
                used.append(("faehigkeit", ab, text))
        if gen <= 2:
            exp = schaden.EXP_MAX                                    # bis Generation 2: volle DVs und Stat Exp
            m = schaden.modifiers(mv["klasse"], mv["staerke"], tkey, 1.0, None,
                                  a_item if gen == 2 and a_item in schaden.TYPE_ITEMS_GEN2 else None, wetter, gen)
            r = schaden.calc_old(gen, level, mv["staerke"], mv["klasse"], mv["typ"], form_stats(D, f, gen)[0], a_types,
                                 form_stats(D, v, gen)[0], v_types, ch, crit=bool(body.get("krit")),
                                 d_inv=(inv[0] > 0, inv[1] > 0), d_level=d_level, a_exp=exp, item=m["staerke"], weather=m["wetter"], stufen=wirk)
        else:
            eff = schaden.effect(ch, mv["typ"], [d_tera] if d_tera else v_types)
            m = schaden.modifiers(mv["klasse"], mv["staerke"], tkey, eff, a_abil, a_item, wetter, gen, haut=bool(neu_typ), merkmale=mv.get("merkmale"))
            if art:                            # eigene Werte-Formel: Werte vorab, Fähigkeiten und Items gibt es nicht
                if art == "la":
                    a_stat = effort.stat(a_base[ai], level, a_el[ai], ai, nat)
                    sv = (effort.stat(vb[di], d_level, 10 if inv[1] else 0, di), effort.stat(vb[0], d_level, 10 if inv[0] else 0, 0))
                else:
                    a_stat = schaden.stat_lgpe(a_base[ai], level, 31, a_av[ai], nat)
                    sv = (schaden.stat_lgpe(vb[di], d_level, 31, 200 if inv[1] else 0), schaden.stat_lgpe(vb[0], d_level, 31, 200 if inv[0] else 0, hp=True))
            dm = schaden.vert_faktor(d_ab, mv["typ"], eff, gen, kontakt)
            di_ = schaden.DEF_ITEMS.get(v_item)
            d_mult = di_[1] if di_ and di_[0] in (0, 2 if di == 2 else 3) and gen >= 4 and (v_item != "eviolite" or not v["endstufe"]) else 1.0
            if art == "la":                    # 0.57.0: eigene Schadensformel, Eigentyp ×1,25, Wirkung 2,5 und 0,4
                r = schaden.calc_la(level, mv["staerke"], mv["klasse"], mv["typ"], a_types, ch, v_types, a_stat, sv,
                                    crit=bool(body.get("krit")))
            else:
                r = schaden.calc(level, mv["staerke"], mv["klasse"], mv["typ"], a_base, a_types, form_stats(D, v, gen)[0], v_types, ch,
                                 a_tera=tera, d_tera=d_tera, a_ev=EV_ALL if art else a_ev, a_iv=a_iv, a_nat=nat, d_ev=inv, d_nat=d_nat, spread=spread,
                                 crit=bool(body.get("krit")), crit_mult=2.0 if gen <= 5 else 1.5, d_level=d_level, mods=m, d_mod=dm,
                                 d_stats=sv if art else None, a_stat=an or (a_stat if art else None), stufen=wirk, ai=ai, di=di, d_mult=d_mult, gen=gen, d_ability=d_ab,
                                 tera_min=not mv.get("mehrfach") and (mv.get("prio") or 0) <= 0)
            if d_mult != 1.0:
                r["item_vert"] = f"{names['item_de'].get(v_item, v_item)}: {di_[2]}"
            if dm != 1.0:
                r["faehigkeit_vert"] = names["abil"].get(d_ab, d_ab)
        r.update(_calc_steps(gen, art, mv, m, r, level, d_level, a_base, ai, a_iv, a_ev, a_el, a_av, nat, di, vb,
                             inv, spread, bool(body.get("krit")), schaden.WETTER_FAEHIGKEIT.get(a_abil) or wetter, r.get("item_vert"), (a_sp,) if punkte else None, d_nat, an_info, roh, wirk))
        if v_item == "focus-sash" and gen >= 4 and r.get("sicher") == 1:
            r["item_vert"], r["sicher"] = names["item_de"].get(v_item, v_item) + ": übersteht den ersten Treffer aus vollen KP mit 1 KP", 2
            r["moeglich"] = 2
        for t in m["texte"]:
            if t not in used:
                used.append(t)
        if einzeln:
            r["set"], r["form"] = vd.get("set", ""), v["id"]
        rows.append(dict(r, id=vid, platz=k, name=v["name"]))
    label = {"attacke": lambda k: k, "faehigkeit": lambda k: names["abil"].get(k, k), "item": lambda k: names["item_de"].get(k, k),
             "wetter": lambda k: {"sonne": "Sonne", "regen": "Regen"}.get(k, k)}
    return {"angreifer": f["name"], "attacke": mv["name"], "typ": mv["typ"], "klasse": mv["klasse"], "staerke": mv["staerke"],
            "stab": (schaden.LA_STAB if mv["typ"] in a_types else 1.0) if art == "la" else schaden.stab_of(mv["typ"], a_types, tera, a_abil == "adaptability" and gen >= 4) if gen >= 4 else (1.5 if mv["typ"] in a_types else 1.0), "level": level, "level_vert": d_level, "flaeche": spread, "tera": tera, "wesen": nat, "ev": None if punkte else a_ev, "sp": a_sp, "gen": gen,
            "krit": 1.5 if art == "la" else 2.0 if gen <= 5 else 1.5, "rows": rows, "wetter": wetter, "art": art,
            "angriff_aus": "ziel" if vom_ziel else "vert" if ai == 2 else "",
            "el": a_el[ai] if art == "la" else None, "av": a_av[ai] if art == "lgpe" else None,
            "eingerechnet": [f"{label[kind](k)}: {txt}" for kind, k, txt in used]}


def _calc_steps(gen, art, mv, m, r, level, d_level, a_base, ai, a_iv, a_ev, a_el, a_av, nat, di, vb, inv, spread, crit, wetter, d_item, sp=None, d_nat=1.0,
                an_info="", roh=(0, 0), wirk=(0, 0)):
    """Rechenweg einer Zeile für den Tooltip: woraus Angriff und Verteidigung bestehen, die Faktoren der Reihe nach.
    sp: in Champions (Statuspunkte des Angriffs oder None für voll investiert,), sonst None.
    an_info: Herkunft des Angriffswerts, wenn er vom Ziel kommt; roh, wirk: gewählte und zählende Statusstufen."""
    fl = lambda x: f"{x:g}".replace(".", ",")
    if gen <= 2:
        a_info, d_extra = f"Basis {a_base[ai]}, Level {level}, DV 15, volle Stat Exp", "DV 15, " + ("volle Stat Exp" if inv[1] else "ohne Stat Exp")
    elif art == "la":
        a_info, d_extra = f"Basis {a_base[ai]}, Level {level}, Effort Level {a_el[ai]}", f"Effort Level {10 if inv[1] else 0}"
    elif art == "lgpe":
        a_info, d_extra = f"Basis {a_base[ai]}, Level {level}, IV 31, {a_av[ai]} AV", f"IV 31, {200 if inv[1] else 0} AV"
    elif sp:
        a_info = f"Basis {a_base[ai]}, Level {level}, {schaden.SP_MAX if sp[0] is None else sp[0]} Punkte"
        d_extra = f"{schaden.ev_sp(inv[1])} Punkte" + (f", Wesen ×{fl(d_nat)}" if d_nat != 1.0 else "")
    else:
        a_info = f"Basis {a_base[ai]}, Level {level}, IV {a_iv}, {schaden.EV_MAX if a_ev is None else a_ev} EV"
        d_extra = f"IV 31, {inv[1]} EV"
    a_info = an_info or ("eigene Verteidigung: " if ai == 2 else "") + a_info
    if nat != 1.0 and gen >= 3 and not an_info:
        a_info += f", Wesen ×{fl(nat)}"
    if m.get("wert", 1.0) != 1.0:
        a_info += f", ×{fl(m['wert'])} durch Item oder Fähigkeit"
    def stufe(i):
        if not roh[i]:
            return ""
        txt = f", Stufe {roh[i]:+d}".replace("-", "−")
        return txt + (f" (×{schaden.mit_stufe(100, wirk[i], gen) / 100:.2f})".replace(".", ",").replace("0)", ")").replace(",0)", ")") if wirk[i] else " zählt nicht")
    a_info += stufe(0)
    d_info = f"Basis {vb[di]}, Level {d_level}, {d_extra}{stufe(1)}" + (f"; {d_item}" if d_item else "")
    fx = []
    if gen <= 2:
        if m.get("staerke", 1.0) != 1.0:
            fx.append(["Typ-Item", m["staerke"]])
        if crit:
            fx.append(["Volltreffer (Level doppelt)" if gen == 1 else "Volltreffer", 2 if gen == 2 else None])
        if m.get("wetter", 1.0) != 1.0:
            fx.append([{"sonne": "Sonne", "regen": "Regen"}.get(wetter, wetter), m["wetter"]])
        if r["stab"] > 1:
            fx.append(["Eigentyp", r["stab"]])
        fx.append(["Wirkung", r["eff"]])
        fx.append(["Zufall", "217–255 / 255"])
    elif art == "la":                      # Legenden: Arceus: eigene Reihenfolge, keine Items, kein Wetter
        if crit:
            fx.append(["Volltreffer", 1.5])
        fx.append(["Zufall", "0,85–1"])
        if r["stab"] > 1:
            fx.append(["Eigentyp", r["stab"]])
        fx.append(["Wirkung", r["eff"]])
    else:
        wname = {"sonne": "Sonne", "regen": "Regen"}.get(wetter, wetter)
        eff_typ, d_wo = r.get("eff_typ", r["eff"]), r.get("d_wo")       # Fähigkeit des Ziels: an ihrer Stelle, nicht in der Wirkung
        if d_wo in ("at", "bp"):
            fx.append(["Fähigkeit des Ziels, " + ("am Angriffswert" if d_wo == "at" else "an der Stärke"), r["d_faktor"]])
        if mv["staerke"] != r["staerke"]:
            fx.append([f"Stärke {mv['staerke']} → {r['staerke']}", None])
        if spread:
            fx.append(["Fläche", 0.5 if gen == 3 else 0.75])
        if m.get("wetter", 1.0) != 1.0:
            fx.append([wname, m["wetter"]])
        if gen <= 4:                       # bis Generation 4 kommt das „+ 2“ erst hier, nach Fläche und Wetter
            fx.append(["+ 2", None])
        if crit:
            fx.append(["Volltreffer", 2.0 if gen <= 5 else 1.5])
        if gen == 3:                       # Generation 3: Eigentyp und Wirkung vor dem Zufall
            if r["stab"] > 1:
                fx.append(["Eigentyp", r["stab"]])
            fx.append(["Wirkung", eff_typ])
            fx.append(["Zufall", "0,85–1"])
        else:
            if gen == 4 and m.get("item") == "life-orb":
                fx.append(["Leben-Orb", 1.3])
            fx.append(["Zufall", "0,85–1"])
            if r["stab"] > 1:
                fx.append(["Eigentyp", r["stab"]])
            fx.append(["Wirkung", eff_typ])
            if gen == 4 and m.get("item") == "expert-belt":
                fx.append(["Expertengurt", 1.2])
            elif gen >= 5 and m.get("ende", 1.0) != 1.0:
                fx.append(["Item", round(m["ende"], 2)])
            if d_wo == "ende":
                fx.append(["Fähigkeit des Ziels", r["d_faktor"]])
    return {"a_info": a_info, "d_info": d_info, "faktoren": fx}


def _calc_names(D):
    """Für den Schadensrechner: {"items": {ID: (Kennung, Name)}, "item_de": {Kennung: Name}, "abil": {Kennung: Name}}."""
    if getattr(D, "calc_names", None) is None:
        con = db.game()
        try:
            de = dict(con.execute("SELECT item_id, name FROM item_names WHERE local_language_id = 6"))
            items = {i: (k, de.get(i) or k) for i, k in con.execute("SELECT id, identifier FROM items")}
        except sqlite3.OperationalError:
            items = {}
        finally:
            con.close()
        D.calc_names = {"items": items, "item_de": {k: n for k, n in items.values()},
                        "abil": {k: n for k, n in D.abilities.values()}}
    return D.calc_names
