"""Pokémon GO aus den Spieldaten von PvPoke: veröffentlichte Arten, Formen mit GO-Werten und Attacken, WP; dazu was
gerade läuft (ScrapedDuck). Ohne Netz. Formeln und Quellen: docs/formeln.md, „Pokémon GO“."""
import json
import math
import re

PROJEKT = "https://github.com/pvpoke/pvpoke"
QUELLE = "https://raw.githubusercontent.com/pvpoke/pvpoke/master/src/data/gamemaster/pokemon.json"
ATTACKEN = "https://raw.githubusercontent.com/pvpoke/pvpoke/master/src/data/gamemaster/moves.json"
DATEI = "pokemon-go.json"
# PvPoke führt nur Arten für Kämpfe als veröffentlicht. Ditto (seit 2018) und Ninjatom (seit 2019) gibt es in GO,
# sie kämpfen dort aber nicht sinnvoll. Entscheidung 07.12.2026: von Hand ergänzt.
ERGAENZT = (132, 292)
MINDESTENS = 500       # weniger veröffentlichte Arten deuten auf eine geänderte Datei

# Typen bei PvPoke (englisch) → Typ-IDs der PokéAPI
TYPEN = {t: i for i, t in enumerate(("normal", "fighting", "flying", "poison", "ground", "rock", "bug", "ghost", "steel",
                                     "fire", "water", "grass", "electric", "psychic", "ice", "dragon", "dark", "fairy"), 1)}
# Kennung bei PvPoke → Kennung der Form, wo sich die Endung nicht einfach umschreiben lässt
KENNUNG = {"nidoran_female": "nidoran-f", "nidoran_male": "nidoran-m", "tauros_aqua": "tauros-paldea-aqua-breed",
           "tauros_blaze": "tauros-paldea-blaze-breed", "tauros_combat": "tauros-paldea-combat-breed",
           "necrozma_dawn_wings": "necrozma-dawn", "necrozma_dusk_mane": "necrozma-dusk",
           "zacian_crowned_sword": "zacian-crowned", "zamazenta_crowned_shield": "zamazenta-crowned"}
ENDUNG = {"alolan": "alola", "galarian": "galar", "hisuian": "hisui", "paldean": "paldea"}
# Marken bei PvPoke, die die Oberfläche zeigt
MARKEN = ("legendary", "mythical", "ultrabeast", "mega", "regional", "untradeable")

# WP-Multiplikator je Level 1, 1,5, 2 … 55 (Quelle: PvPoke, src/js/pokemon/Pokemon.js, cpms; docs/formeln.md)
CPM = (0.0939999967813491, 0.135137430784308, 0.166397869586944, 0.192650914456886, 0.215732470154762, 0.236572655026622,
       0.255720049142837, 0.273530381100769, 0.290249884128570, 0.306057381335773, 0.321087598800659, 0.335445032295077,
       0.349212676286697, 0.362457748778790, 0.375235587358474, 0.387592411085168, 0.399567276239395, 0.411193549517250,
       0.422500014305114, 0.432926413410414, 0.443107545375824, 0.453059953871985, 0.462798386812210, 0.472336077786704,
       0.481684952974319, 0.490855810259008, 0.499858438968658, 0.508701756943992, 0.517393946647644, 0.525942508771329,
       0.534354329109191, 0.542635762230353, 0.550792694091796, 0.558830599438087, 0.566754519939422, 0.574569148039264,
       0.582278907299041, 0.589887911977272, 0.597400009632110, 0.604823657502073, 0.612157285213470, 0.619404110566050,
       0.626567125320434, 0.633649181622743, 0.640652954578399, 0.647580963301656, 0.654435634613037, 0.661219263506722,
       0.667934000492096, 0.674581899290818, 0.681164920330047, 0.687684905887771, 0.694143652915954, 0.700542893277978,
       0.706884205341339, 0.713169102333341, 0.719399094581604, 0.725575616972598, 0.731700003147125, 0.734741011137376,
       0.737769484519958, 0.740785574597326, 0.743789434432983, 0.746781208702482, 0.749761044979095, 0.752729105305821,
       0.755685508251190, 0.758630366519684, 0.761563837528228, 0.764486065255226, 0.767397165298461, 0.770297273971590,
       0.773186504840850, 0.776064945942412, 0.778932750225067, 0.781790064808426, 0.784636974334716, 0.787473583646825,
       0.790300011634826, 0.792803950958807, 0.795300006866455, 0.797803921486970, 0.800300002098083, 0.802803892322847,
       0.805299997329711, 0.807803863460723, 0.810299992561340, 0.812803834895026, 0.815299987792968, 0.817803806620319,
       0.820299983024597, 0.822803778631297, 0.825299978256225, 0.827803750922782, 0.830299973487854, 0.832803753381377,
       0.835300028324127, 0.837803755931569, 0.840300023555755, 0.842803729034748, 0.845300018787384, 0.847803702398935,
       0.850300014019012, 0.852803676019539, 0.855300009250640, 0.857803649892077, 0.860300004482269, 0.862803624012168,
       0.865299999713897)
# Höchstes Level: ohne Kumpel-Bonus 50, mit Bester-Kumpel-Bonus 51 (docs/formeln.md)
LEVEL = (20, 25, 40, 50, 51)


def cpm(level):
    """WP-Multiplikator eines Levels (1 bis 55 in halben Schritten)."""
    i = round((level - 1) * 2)
    if not 0 <= i < len(CPM) or abs((level - 1) * 2 - i) > 1e-9:
        raise ValueError(f"Level {level} gibt es nicht")
    return CPM[i]


def wp(ang, vert, ausd, level, iv=(15, 15, 15)):
    """Wettkampfpunkte: abgerundet (Ang + IV) · √(Vert + IV) · √(Ausd + IV) · CPM² / 10, mindestens 10."""
    m = cpm(level)
    return max(10, math.floor((ang + iv[0]) * math.sqrt(vert + iv[1]) * math.sqrt(ausd + iv[2]) * m * m / 10))


# 0.99.26: Ligen im Kampf gegen Trainer (WP-Grenze, Name) und die Gesamt-Ranglisten von PvPoke dazu
LIGEN = ((1500, "Superliga"), (2500, "Hyperliga"), (10000, "Meisterliga"))
RANGLISTE = "https://raw.githubusercontent.com/pvpoke/pvpoke/master/src/data/rankings/all/overall/rankings-{}.json"
# Teilwertungen im Feld scores, in dieser Reihenfolge (geprüft am 08.12.2026 gegen die Ranglisten je Rolle)
ROLLEN = ("Lead", "Closer", "Switch", "Charger", "Attacker", "Consistency")
HOECHSTLEVEL = 50          # wie PvPoke ohne Kumpel-Bonus (docs/formeln.md)


def werte(ang, vert, ausd, level, iv=(15, 15, 15)):
    """Werte im Kampf: Angriff und Verteidigung (Basis + IV) · CPM, KP abgerundet (Ausdauer + IV) · CPM; Wertprodukt
    = Angriff · Verteidigung · KP (PvPoke, Pokemon.js; in der Rangliste stats.product in Tausend)."""
    m = cpm(level)
    a, v, kp = (ang + iv[0]) * m, (vert + iv[1]) * m, math.floor((ausd + iv[2]) * m)
    # Angriff und Verteidigung auf eine Stelle abgeschnitten wie in den Ranglisten von PvPoke (120,96 → 120,9)
    return {"ang": math.floor(a * 10) / 10, "vert": math.floor(v * 10) / 10, "kp": kp, "produkt": round(a * v * kp / 1000, 1)}


def _stufen():
    return [1 + i / 2 for i in range(int((HOECHSTLEVEL - 1) * 2) + 1)]


def hoechstes_level(ang, vert, ausd, grenze, iv=(15, 15, 15)):
    """Höchstes Level bis HOECHSTLEVEL, auf dem die WP die Grenze nicht übersteigen (WP steigt mit dem Level), sonst None."""
    stufen = _stufen()
    if wp(ang, vert, ausd, stufen[0], iv) > grenze:
        return None
    lo, hi = 0, len(stufen) - 1
    while lo < hi:
        mitte = (lo + hi + 1) // 2
        if wp(ang, vert, ausd, stufen[mitte], iv) <= grenze:
            lo = mitte
        else:
            hi = mitte - 1
    return stufen[lo]


def liga(ang, vert, ausd, grenze):
    """Je Liga: mit 15/15/15 das höchste Level unter der Grenze (Level, WP, Werte) und die Werte (IV) mit dem höchsten
    Wertprodukt unter der Grenze (bei Gleichstand der höhere Angriff, dann die kleinere Summe). None, wenn schon Level 1
    darüber liegt."""
    lv = hoechstes_level(ang, vert, ausd, grenze)
    if lv is None:
        return None
    voll = {"level": lv, "wp": wp(ang, vert, ausd, lv), **werte(ang, vert, ausd, lv)}
    if lv == HOECHSTLEVEL:                    # die Grenze bremst nicht: 15/15/15 auf dem Höchstlevel ist am besten
        return {"voll": voll, "beste": dict(voll, iv=[15, 15, 15])}
    beste, schluessel = None, None
    for a in range(16):
        for v in range(16):
            for s in range(16):
                iv = (a, v, s)
                stufe = hoechstes_level(ang, vert, ausd, grenze, iv)
                if stufe is None:
                    continue
                w = werte(ang, vert, ausd, stufe, iv)
                m = cpm(stufe)
                k = ((ang + a) * m * (vert + v) * m * math.floor((ausd + s) * m), (ang + a) * m, -(a + v + s))
                if schluessel is None or k > schluessel:
                    schluessel = k
                    beste = {"level": stufe, "wp": wp(ang, vert, ausd, stufe, iv), "iv": list(iv), **w}
    return {"voll": voll, "beste": beste}


def rangliste(body):
    """Gesamt-Rangliste einer Liga (PvPoke, rankings-<grenze>.json), gekürzt: Kennung, Wertung, sechs Teilwertungen
    (ROLLEN), empfohlenes Moveset, fünf beste Paarungen und fünf Konter (Kennung, Wertung 0 bis 1000; über 500 gewonnen)."""
    daten = json.loads(body)
    if not isinstance(daten, list):
        raise ValueError("Liste der Rangliste erwartet")
    out = []
    for r in daten:
        if not isinstance(r, dict) or not isinstance(r.get("speciesId"), str) or type(r.get("score")) not in (int, float):
            raise ValueError(f"Eintrag ohne Kennung oder Wertung: {r!r:.80}")
        teile = r.get("scores") if isinstance(r.get("scores"), list) and len(r["scores"]) == len(ROLLEN) else None
        paar = lambda xs: [[str(x["opponent"]), int(x["rating"])] for x in (xs or [])[:5]
                           if isinstance(x, dict) and isinstance(x.get("opponent"), str) and type(x.get("rating")) in (int, float)]
        out.append({"id": r["speciesId"], "wertung": r["score"], "teile": teile,
                    "moveset": [str(m) for m in (r.get("moveset") or [])][:3],
                    "paarungen": paar(r.get("matchups")), "konter": paar(r.get("counters"))})
    if len(out) < 100:
        raise ValueError(f"Nur {len(out)} Einträge in der Rangliste")
    return out


def kennung(pvpoke):
    """Kennung der Form in der PokéAPI zu einer Kennung bei PvPoke (raichu_alolan → raichu-alola)."""
    if pvpoke in KENNUNG:
        return KENNUNG[pvpoke]
    k = pvpoke.replace("_", "-")
    for alt, neu in ENDUNG.items():
        k = k.replace("-" + alt, "-" + neu)
    return k


def formen(body):
    """Veröffentlichte Formen mit GO-Werten, Typen und Attacken. Crypto-Formen (_shadow) sind keine eigene Form: sie setzen
    „crypto“ bei der Grundform. Attacken als Kennung von PvPoke (RAZOR_LEAF); top: nur über Top-TM oder Events; extra:
    zusätzliche Lade-Attacken (extraChargedMoves), etwa die Mega-Attacken „+“ der Mega-Entwicklung (0.99.91)."""
    daten = json.loads(body)
    if not isinstance(daten, list):
        raise ValueError("Liste der Pokémon erwartet")
    crypto, out = set(), []
    for e in daten:
        if not isinstance(e, dict) or not e.get("released"):
            continue
        sid = e.get("speciesId")
        w = e.get("baseStats") or {}
        if not isinstance(sid, str) or type(e.get("dex")) is not int or not all(type(w.get(k)) is int for k in ("atk", "def", "hp")):
            raise ValueError(f"Eintrag ohne Kennung, Nummer oder Werte: {sid!r}")
        if sid.endswith("_shadow"):
            crypto.add(sid[:-7])
            continue
        tags = e.get("tags") or []
        out.append({"id": sid, "art": e["dex"], "name": str(e.get("speciesName") or "")[:60], "kennung": kennung(sid),
                    "ang": w["atk"], "vert": w["def"], "ausd": w["hp"],
                    "typen": [TYPEN[t] for t in e.get("types") or () if t in TYPEN],
                    "schnell": [str(m) for m in e.get("fastMoves") or ()], "lade": [str(m) for m in e.get("chargedMoves") or ()],
                    "top": [str(m) for m in e.get("eliteMoves") or ()],
                    "extra": [str(m) for m in e.get("extraChargedMoves") or ()], "kumpel": e.get("buddyDistance"),
                    "dritte": e.get("thirdMoveCost"), "marken": [t for t in MARKEN if t in tags],
                    "crypto": "shadoweligible" in tags})
    for f in out:
        f["crypto"] = f["crypto"] or f["id"] in crypto
    if len({f["art"] for f in out}) < MINDESTENS:
        raise ValueError(f"Nur {len(out)} veröffentlichte Formen")
    return out


def auswerten(body):
    daten = json.loads(body)
    if not isinstance(daten, list):
        raise ValueError("Liste der Pokémon erwartet")
    arten = set()
    for eintrag in daten:
        art = eintrag.get("dex") if isinstance(eintrag, dict) else None
        if type(art) is not int or art <= 0 or type(eintrag.get("released", False)) is not bool:
            raise ValueError("Eintrag ohne gültige Nationaldexnummer oder Freigabe")
        if eintrag.get("released"):
            arten.add(art)
    if len(arten) < MINDESTENS:
        raise ValueError(f"Nur {len(arten)} veröffentlichte Arten")
    return sorted(arten | set(ERGAENZT))


def attacken(body):
    """Attacken in Kämpfen gegen Trainer (PvP, Werte von PvPoke): Sofort-Attacken laden Energie auf (gewinn), Lade-Attacken
    verbrauchen sie (energie); runden: Dauer in Runden zu 0,5 Sekunden. effekt: Änderung der Werte (Angriff, Verteidigung),
    an wem und mit welcher Wahrscheinlichkeit. mega: Mega-Attacke „+“ (isMegaMove, 0.99.91), eine zusätzliche Lade-Attacke
    der Mega-Entwicklung, die es neben der gleichnamigen Attacke gibt."""
    daten = json.loads(body)
    if not isinstance(daten, list):
        raise ValueError("Liste der Attacken erwartet")
    out = []
    for m in daten:
        if not isinstance(m, dict) or not isinstance(m.get("moveId"), str) or m.get("type") not in TYPEN:
            raise ValueError(f"Attacke ohne Kennung oder Typ: {m!r:.80}")
        if not all(type(m.get(k)) in (int, float) for k in ("power", "energy", "energyGain", "turns")):
            raise ValueError(f"Attacke ohne Werte: {m['moveId']}")
        eff = None
        if isinstance(m.get("buffs"), list) and len(m["buffs"]) == 2:
            eff = {"werte": m["buffs"], "ziel": str(m.get("buffTarget") or ""), "chance": m.get("buffApplyChance")}
        out.append({"id": m["moveId"], "name": str(m.get("name") or "")[:60], "typ": TYPEN[m["type"]], "staerke": m["power"],
                    "energie": m["energy"], "gewinn": m["energyGain"], "runden": m["turns"], "schnell": m["energyGain"] > 0,
                    "effekt": eff, "mega": m.get("isMegaMove") is True})
    if len(out) < 200:
        raise ValueError(f"Nur {len(out)} Attacken")
    return out


# GO-Kennung → Kennung der Attacke in der PokéAPI, wo die Kennung nicht einfach umzuschreiben ist
ATTACKE = {"SUPER_POWER": "superpower", "AEGISLASH_CHARGE_AIR_SLASH": "air-slash", "AEGISLASH_CHARGE_PSYCHO_CUT": "psycho-cut"}
# GO-Attacken, die in den Hauptspielen eine Fähigkeit sind (PvPoke: Schalellos' Würggeschoss je nach Beute): Kennung der
# Fähigkeit in der PokéAPI und Art im Namen; der deutsche Name kommt aus den Namen der Fähigkeiten (0.99.31)
FAEHIGKEIT = {"GULP_MISSILE_ARROKUDA": ("gulp-missile", 846), "GULP_MISSILE_PIKACHU": ("gulp-missile", 25)}


def attacke_kennung(go_id):
    """Mögliche Kennungen der Attacke in der PokéAPI zu einer GO-Kennung, die genaueste zuerst
    (HIDDEN_POWER_FIRE → hidden-power-fire, hidden-power; LOCK_ON_FAST → lock-on)."""
    if go_id in ATTACKE:
        return [ATTACKE[go_id]]
    teile = go_id.lower().split("_")
    if teile[-1] == "fast":
        teile = teile[:-1]
    return ["-".join(teile[:i]) for i in range(len(teile), 0, -1)]


# Was gerade läuft: ScrapedDuck liest Leek Duck aus (inoffiziell). Nur ein Hinweis, die Zählung nutzt es nicht.
AKTUELL_PROJEKT = "https://github.com/bigfoott/ScrapedDuck"
AKTUELL = {"raids": ("https://raw.githubusercontent.com/bigfoott/ScrapedDuck/data/raids.min.json", "Raid"),
           "eggs": ("https://raw.githubusercontent.com/bigfoott/ScrapedDuck/data/eggs.min.json", "Ei"),
           "research": ("https://raw.githubusercontent.com/bigfoott/ScrapedDuck/data/research.min.json", "Feldforschung")}
EVENTS = "https://raw.githubusercontent.com/bigfoott/ScrapedDuck/data/events.min.json"
_BILD = re.compile(r"/pm(\d+)\.|poke_capture_(\d{4})_")
_BILDFORM = re.compile(r"/pm\d+\.f([A-Z_]+)\.|poke_capture_\d{4}_(\d{3})_")
_TAG = re.compile(r"<[^>]+>")


def _art(bild):
    treffer = _BILD.search(bild or "")
    if not treffer:
        return None
    return int(treffer.group(1) or treffer.group(2))


def aktuell(teil, body):
    """[(Art, Weg)] aus einer Liste von ScrapedDuck; Belohnungen ohne Pokémon (Items, Sternenstaub) fallen weg."""
    daten = json.loads(body)
    if not isinstance(daten, list):
        raise ValueError(f"{teil}: Liste erwartet")
    weg = AKTUELL[teil][1]
    funde = set()
    for eintrag in daten:
        if not isinstance(eintrag, dict):
            raise ValueError(f"{teil}: Eintrag erwartet")
        if teil == "research":
            for belohnung in eintrag.get("rewards") or ():
                art = _art(belohnung.get("image"))
                if art:
                    funde.add((art, weg))
            continue
        art = _art(eintrag.get("image"))
        zusatz = eintrag.get("tier") if teil == "raids" else eintrag.get("eggType")
        if art:
            funde.add((art, f"{weg} · {zusatz}" if isinstance(zusatz, str) and zusatz else weg))
    return sorted(funde)


def _form(bild):
    """Formzusatz aus dem Bildnamen bei Leek Duck (pm50.fALOLA → alola), sonst leer."""
    t = _BILDFORM.search(bild or "")
    return (t.group(1) or "").lower() if t and t.group(1) else ""


def _wp(x):
    """WP-Spanne von Leek Duck als [min, max] (bei Raids die ohne Wetterbonus), sonst None."""
    x = (x or {}).get("normal", x) if isinstance(x, dict) else None
    return [x["min"], x["max"]] if isinstance(x, dict) and type(x.get("min")) is int and type(x.get("max")) is int else None


def liste(teil, body):
    """Einträge für den Reiter „Aktuell“: je Pokémon Art, Formzusatz, englischer Name, Gruppe (Raid-Stufe, Ei-Distanz oder
    Aufgabe), Shiny möglich, WP-Spanne. Belohnungen ohne Pokémon fallen weg."""
    daten = json.loads(body)
    if not isinstance(daten, list):
        raise ValueError(f"{teil}: Liste erwartet")
    out = []
    for e in daten:
        if not isinstance(e, dict):
            raise ValueError(f"{teil}: Eintrag erwartet")
        if teil == "research":
            aufgabe = _TAG.sub("", str(e.get("text") or "")).strip()[:160]
            kandidaten = [(b, aufgabe) for b in e.get("rewards") or () if isinstance(b, dict)]
        else:
            gruppe = e.get("tier") if teil == "raids" else e.get("eggType")
            kandidaten = [(e, gruppe if isinstance(gruppe, str) else "")]
        for b, gruppe in kandidaten:
            art = _art(b.get("image"))
            if art:
                out.append({"teil": teil, "art": art, "form": _form(b.get("image")), "name": str(b.get("name") or "")[:60],
                            "gruppe": gruppe, "shiny": b.get("canBeShiny") is True, "wp": _wp(b.get("combatPower"))})
    return out


def events(body):
    """Events von Leek Duck: Name, Art, Beginn, Ende (ISO-Text oder leer), Link. Ohne Name fällt ein Eintrag weg."""
    daten = json.loads(body)
    if not isinstance(daten, list):
        raise ValueError("events: Liste erwartet")
    out = []
    for e in daten:
        if not isinstance(e, dict):
            raise ValueError("events: Eintrag erwartet")
        if not e.get("name"):
            continue
        link = str(e.get("link") or "")
        out.append({"name": str(e["name"])[:120], "art": str(e.get("heading") or e.get("eventType") or "")[:60],
                    "ab": str(e.get("start") or ""), "bis": str(e.get("end") or ""),
                    "link": link if link.startswith("https://leekduck.com/") else ""})
    return out
