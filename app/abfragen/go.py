"""Pokémon GO: GO-Werte, WP und Attacken einer Form für die Detailseite; Reiter „Aktuell“ (Raids, Eier, Feldforschung,
Events von Leek Duck über ScrapedDuck). Die Werte stehen in der Datenbank (go_form, go_attacke aus importer._derive_go),
was gerade läuft im Datenordner (pokemongo.DATEI, je Abgleich neu).

Teil des Pakets app.abfragen; alle Namen sind auch dort erreichbar.
"""
import json
import re
from datetime import datetime, timezone

from .. import db, fehler, pokemongo, store

from .. import typen
from .basis import chart_of, data

# Fangen in Raids und Forschung: Level 20 (mit Wetterbonus 25) und Werte ab 10 (docs/formeln.md, „Pokémon GO“)
FANG_LEVEL = ((20, "Raid und Forschung"), (25, "mit Wetterbonus"))
FANG_IV = (10, 10, 10)


def _mega(r):
    """Mega-Attacke „+“ (0.99.91)? Eine Datenbank von vor 0.99.91 hat die Spalte noch nicht."""
    return "mega" in r.keys() and bool(r["mega"])


def go_name(r):
    """Anzeigename einer GO-Attacke: deutscher Name der Attacke aus der PokéAPI, sonst der englische von PvPoke. Eine
    Mega-Attacke trägt das „+“ wie im Spiel (Ladungsstoß+), damit sie sich von der gleichnamigen Attacke unterscheidet."""
    name = r["name_de"] or r["name"]
    return name + "+" if _mega(r) and not name.endswith("+") else name


def _attacken(con, ids, top, mega=()):
    """GO-Attacken mit deutschem Namen (über die Attacke der PokéAPI), Typ und Werten im Kampf gegen Trainer; mega: die
    Mega-Attacken „+“ der Form (nur in der Mega-Entwicklung, 0.99.91)."""
    if not ids:
        return []
    rows = {r["id"]: dict(r) for r in con.execute(
        "SELECT g.*, a.name AS name_de FROM go_attacke g LEFT JOIN attacke a ON a.id = g.attacke "
        f"WHERE g.id IN ({','.join('?' * len(ids))})", ids)}
    out = []
    for i in ids:
        r = rows.get(i)
        if not r:
            out.append({"id": i, "name": i.replace("_", " ").title(), "typ": None, "top": i in top, "mega": i in mega})
            continue
        out.append({"id": i, "attacke": r["attacke"], "name": go_name(r), "typ": r["typ"], "staerke": r["staerke"],
                    "energie": r["energie"], "gewinn": r["gewinn"], "runden": r["runden"], "top": i in top, "mega": i in mega,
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
            "lade": _attacken(con, json.loads(r["lade"] or "[]") + _form_mega(r), top, set(_form_mega(r))),
            "kumpel": r["kumpel"], "dritte": r["dritte"], "marken": json.loads(r["marken"] or "[]"), "crypto": bool(r["crypto"]),
            "pvp": go_ligen(con, r),
            "aktuell": [e for e in _aktuell_roh()["liste"] if e["art"] == _art_of(fid)]}


def _form_mega(r):
    """Mega-Attacken „+“ einer Form aus go_form (leer bei einer Datenbank von vor 0.99.91)."""
    return json.loads(r["mega"] or "[]") if "mega" in r.keys() else []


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


GO_TEAM = 3              # Plätze im Team für eine Liga
GO_KANDIDATEN = 150      # so viele der Rangliste kommen als Vorschlag in Frage


def go_team(p):
    """0.99.27: Team für eine Liga im Kampf gegen Trainer. p: liga (WP-Grenze aus pokemongo.LIGEN), m (bis zu drei
    Mitglieder, „184“ oder „184c“ für die Crypto-Form). Je Mitglied der Eintrag der Rangliste (Platz, Rollen, Moveset,
    Konter) und die Werte für die Liga; dazu gemeinsame Schwächen (zwei oder mehr Mitglieder anfällig, keines
    widersteht), Lücken (Konter eines Mitglieds, gegen den keine empfohlene Attacke des Teams sehr effektiv ist) und
    Vorschläge für einen freien Platz (wer die meisten Lücken schließt, bei Gleichstand der bessere Platz).
    Die Kandidaten für die Suche sind die Rangliste der Liga."""
    D = data()
    grenzen = dict(pokemongo.LIGEN)
    try:
        grenze = int(p.get("liga") or 1500)
    except ValueError:
        grenze = 1500
    if grenze not in grenzen:
        grenze = 1500
    leer = {"liga": {"grenze": grenze, "name": grenzen[grenze]}, "ligen": [{"grenze": g, "name": n} for g, n in pokemongo.LIGEN],
            "mitglieder": [], "schwaechen": [], "luecken": [], "vorschlaege": [], "kandidaten": [], "stand": "", "plaetze": GO_TEAM}
    con = db.game()
    if not D or con is None:
        return leer
    try:
        raenge, stand = _raenge()
        liste = raenge.get(str(grenze), {})
        formen = {}
        for r in con.execute("SELECT form, pvpoke, ang, vert, ausd, typen FROM go_form"):
            formen[r["pvpoke"]] = dict(r, typen=json.loads(r["typen"] or "[]"))
        nach_form = {f["form"]: k for k, f in formen.items()}
        go = D.game_by.get("pokemon-go")
        chart = chart_of(D, go, 9) if go else {}
        typ_von = {r["id"]: r["typ"] for r in con.execute("SELECT id, typ FROM go_attacke")}

        def kennung(fid, crypto):
            k = nach_form.get(fid)
            return (k + "_shadow" if crypto else k) if k else None

        def eintrag(k):
            """Rangliste einer Kennung → (Platz, Eintrag) oder None; Form über die Kennung ohne _shadow."""
            return liste.get(k) if k else None

        def name(fid, crypto=False):
            f = D.forms.get(fid)
            return (f["name"] if f else f"#{fid}") + (" (Crypto)" if crypto else "")

        def typen_von(k):
            f = formen.get(k[:-7] if k.endswith("_shadow") else k)
            return f["typen"] if f else []

        def attackentypen(e):
            return {typ_von.get(m) for m in (e["moveset"] if e else []) if typ_von.get(m)}

        mitglieder = []
        for teil in str(p.get("m") or "").split(",")[:GO_TEAM]:
            teil = teil.strip()
            crypto = teil.endswith("c")
            try:
                fid = int(teil[:-1] if crypto else teil)
            except ValueError:
                continue
            k = kennung(fid, crypto)
            f = formen.get(nach_form.get(fid))
            if not f:
                continue
            treffer = eintrag(k)
            r = {"id": fid, "crypto": crypto, "name": name(fid, crypto), "typen": f["typen"],
                 "werte": pokemongo.liga(f["ang"], f["vert"], f["ausd"], grenze), "rang": None}
            if treffer:
                platz, e = treffer
                namen = {m["id"]: m["name"] for m in _attacken(con, e["moveset"], set())}
                r["rang"] = {"rang": platz, "von": len(liste), "wertung": e["wertung"],
                             "rollen": [{"name": n, "wertung": w} for n, w in zip(pokemongo.ROLLEN, e["teile"] or [])],
                             "moveset": [{"id": m, "name": namen.get(m, m), "typ": typ_von.get(m)} for m in e["moveset"]],
                             "konter": _gegner(e["konter"], {kk: (ff["form"], name(ff["form"])) for kk, ff in formen.items()})}
                r["_typen"] = attackentypen(e)
                r["_konter"] = [kk for kk, _ in e["konter"]]
            mitglieder.append(r)
        sehr = lambda atk, defs: typen.product(chart, atk, defs) >= 1.6
        # Gemeinsame Schwächen: Angriffstypen, gegen die zwei oder mehr anfällig sind und keines widersteht
        schwaechen = []
        for atk in sorted(chart):
            anfaellig = [m["name"] for m in mitglieder if typen.product(chart, atk, m["typen"]) >= 1.6]
            widersteht = [m["name"] for m in mitglieder if typen.product(chart, atk, m["typen"]) <= 0.625]
            if len(anfaellig) >= 2 and not widersteht:
                schwaechen.append({"typ": atk, "mitglieder": anfaellig})
        team_typen = set().union(*(m.get("_typen", set()) for m in mitglieder)) if mitglieder else set()
        offen = {}
        for m in mitglieder:
            for k in m.get("_konter", []):
                if not any(sehr(t, typen_von(k)) for t in team_typen):
                    offen.setdefault(k, []).append(m["name"])
        luecken = []
        for k, wer in offen.items():
            crypto = k.endswith("_shadow")
            f = formen.get(k[:-7] if crypto else k)
            luecken.append({"id": f["form"] if f else None, "crypto": crypto,
                            "name": name(f["form"], crypto) if f else k, "gegen": wer})
        drin = {(m["id"], m["crypto"]) for m in mitglieder}
        kandidaten, vorschlaege = [], []
        for k, (platz, e) in sorted(liste.items(), key=lambda x: x[1][0]):
            crypto = k.endswith("_shadow")
            f = formen.get(k[:-7] if crypto else k)
            if not f:
                continue
            kandidaten.append({"id": f["form"], "crypto": crypto, "name": name(f["form"], crypto), "rang": platz,
                               "wertung": e["wertung"], "typen": f["typen"]})
            if platz <= GO_KANDIDATEN and (f["form"], crypto) not in drin and len(mitglieder) < GO_TEAM:
                deckt = [k2 for k2 in offen if any(sehr(t, typen_von(k2)) for t in attackentypen(e))]
                vorschlaege.append({"id": f["form"], "crypto": crypto, "name": name(f["form"], crypto), "rang": platz,
                                    "wertung": e["wertung"], "deckt": len(deckt)})
        vorschlaege.sort(key=lambda v: (-v["deckt"], v["rang"]))
    except Exception as err:
        fehler.melden(err)
        return leer
    finally:
        con.close()
    for m in mitglieder:
        m.pop("_typen", None)
        m.pop("_konter", None)
    return dict(leer, mitglieder=mitglieder, schwaechen=schwaechen, luecken=luecken, vorschlaege=vorschlaege[:5],
                kandidaten=kandidaten, stand=stand)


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


# 0.99.61: Feldforschung und Event-Arten von Leek Duck auf Deutsch. Eigene Übersetzung nach den Begriffen des Spiels
# (Wurfbewertungen Nett, Großartig, Fabelhaft; PokéStops oder Arenen; Kumpel); ein Satz ohne Muster bleibt englisch.
TYP_EN = {"Normal": "Normal", "Fire": "Feuer", "Water": "Wasser", "Grass": "Pflanze", "Electric": "Elektro", "Ice": "Eis",
          "Fighting": "Kampf", "Poison": "Gift", "Ground": "Boden", "Flying": "Flug", "Psychic": "Psycho", "Bug": "Käfer",
          "Rock": "Gestein", "Ghost": "Geist", "Dragon": "Drache", "Dark": "Unlicht", "Steel": "Stahl", "Fairy": "Fee"}
WURF = {"Nice": "nette", "Great": "großartige", "Excellent": "fabelhafte"}
EVENT_ART = {"Community Day": "Community Day", "Event": "Event", "GO Battle League": "GO Kampfliga", "GO Pass": "GO Pass",
             "Max Battles": "Dyna-Kämpfe", "Max Mondays": "Dyna-Montag", "Pokémon GO Tour": "Pokémon GO Tour",
             "Pokémon Spotlight Hour": "Rampenlicht-Stunde", "Raid Battles": "Raids", "Raid Day": "Raid-Tag", "Raid Hour": "Raid-Stunde",
             "Research": "Forschung", "Season": "Saison", "Timed Research": "Befristete Forschung", "Choose Your Path": "Wähle deinen Weg",
             "Research Breakthrough": "Forschungsdurchbruch", "Special Research": "Spezialforschung", "Go Rocket Takeover": "Team GO Rocket"}


def aufgabe_de(text):
    """Aufgabe der Feldforschung auf Deutsch (Muster für die häufigen Aufgaben), sonst wie bei Leek Duck."""
    t = " ".join((text or "").split())
    m = re.fullmatch(r"Catch (a|an|\d+) (?:(\w+)-(?:type)? ?(?:or (\w+)-type )?)?Pokémon( with Weather Boost)?", t)
    if m and all(x is None or x in TYP_EN for x in (m.group(2), m.group(3))):
        typ = "/".join(TYP_EN[x] for x in (m.group(2), m.group(3)) if x)
        was = (f"Pokémon vom Typ {typ}" if typ else "Pokémon") + (" mit Wetterboost" if m.group(4) else "")
        return f"Fange {'ein' if m.group(1) in ('a', 'an') else m.group(1)} {was}"
    m = re.fullmatch(r"Catch (\d+) different species of Pokémon", t)
    if m:
        return f"Fange {m.group(1)} verschiedene Pokémon-Arten"
    m = re.fullmatch(r"Make (a|an|\d+) (Nice |Great |Excellent )?(Curveball )?Throws?( in a row)?", t)
    if m:
        wurf = WURF.get((m.group(2) or "").strip(), "")
        kurve = "Curveball-" if m.group(3) else ""
        n = "einen" if m.group(1) in ("a", "an") else m.group(1)
        art = f"{wurf} {kurve}Würfe".strip() if n != "einen" else f"{wurf + 'n' if wurf else ''} {kurve}Wurf".strip()
        return f"Mach {n} {art}" + (" hintereinander" if m.group(4) else "")
    m = re.fullmatch(r"Spin (\d+) PokéStops or Gyms", t)
    if m:
        return f"Drehe an {m.group(1)} PokéStops oder Arenen"
    m = re.fullmatch(r"Hatch (an|\d+) Eggs?", t)
    if m:
        return "Brüte ein Ei aus" if m.group(1) == "an" else f"Brüte {m.group(1)} Eier aus"
    m = re.fullmatch(r"Power up Pokémon (\d+) times", t)
    if m:
        return f"Power-up bei Pokémon {m.group(1)}-mal"
    m = re.fullmatch(r"Win (a|\d+) raids?", t)
    if m:
        return "Gewinne einen Raid" if m.group(1) == "a" else f"Gewinne {m.group(1)} Raids"
    m = re.fullmatch(r"Earn (\d+) Candies walking with your buddy", t)
    if m:
        return f"Verdiene {m.group(1)} Bonbons beim Laufen mit deinem Kumpel"
    m = re.fullmatch(r"Explore (\d+) km", t)
    if m:
        return f"Lege {m.group(1)} km zurück"
    m = re.fullmatch(r"Send (\d+) Gifts and add a sticker to each", t)
    if m:
        return f"Verschicke {m.group(1)} Geschenke mit je einem Sticker"
    return {"Evolve a Pokémon": "Entwickle ein Pokémon", "Trade a Pokémon": "Tausche ein Pokémon",
            "Defeat a Team GO Rocket Grunt": "Besiege einen Rüpel von Team GO Rocket",
            "Take a snapshot of a wild Pokémon": "Mach einen Schnappschuss von einem wilden Pokémon",
            "Win a three-star raid or higher": "Gewinne einen Raid ab drei Sternen"}.get(t, t)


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
        for r in con.execute("SELECT * FROM go_form ORDER BY form"):
            fid, obere = r["form"], set(json.loads(r["top"] or "[]"))
            for mid in json.loads(r["schnell"] or "[]") + json.loads(r["lade"] or "[]") + _form_mega(r):
                lernen.setdefault(mid, []).append(fid)
                if mid in obere:
                    elite.setdefault(mid, []).append(fid)
        out = []
        for r in con.execute("SELECT g.*, a.name AS name_de FROM go_attacke g LEFT JOIN attacke a ON a.id = g.attacke"):
            schnell = bool(r["schnell"])
            # Durengard lädt in der Schildform mit eigenen Fassungen (ohne Schaden); sie hießen sonst wie die Attacke selbst
            name = go_name(r) + (" (Durengard, Schildform)" if r["id"].startswith("AEGISLASH_CHARGE_") else "")
            out.append({"id": r["id"], "attacke": r["attacke"], "name": name, "typ": r["typ"], "schnell": schnell,
                        "staerke": r["staerke"], "energie": r["energie"], "gewinn": r["gewinn"], "runden": r["runden"],
                        **go_kennzahlen(r["staerke"], r["energie"], r["gewinn"], r["runden"], schnell),
                        "effekt": json.loads(r["effekt"]) if r["effekt"] else None, "mega": _mega(r),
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
        gruppe = aufgabe_de(e.get("gruppe")) if e["teil"] == "research" else gruppe_de(e.get("gruppe"))
        liste = gruppen.setdefault(e["teil"], {}).setdefault(gruppe, [])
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
        events.append(dict(ev, art=EVENT_ART.get(ev.get("art"), ev.get("art") or "")))
    events.sort(key=lambda ev: (ev.get("ab") or "9999", ev["name"]))
    return {"stand": roh["stand"], "quelle": pokemongo.AKTUELL_PROJEKT,
            "teile": [{"teil": t, "name": n, "gruppen": [{"name": k, "pokemon": v} for k, v in gruppen.get(t, {}).items()]}
                      for t, n in (("raids", "Raids"), ("eggs", "Eier"), ("research", "Feldforschung"))],
            "events": events}
