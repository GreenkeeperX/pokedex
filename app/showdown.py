"""Pokémon Showdown als zweite Quelle, ohne Netz: liest pokedex.ts und moves.ts aus dem Repository
smogon/pokemon-showdown (MIT-Lizenz).

Dazu die Mods: frühere Basiswerte (`mod_stats`) und Spiele mit eigenen Listen (`MOD_SPIELE`: Pokémon Champions).

Die Dateien sind TypeScript, aber regelmäßig aufgebaut: je Eintrag eine Zeile `\\tname: {`, darin je Feld
eine Zeile mit zwei Tabs. Gelesen werden nur einzeilige Felder; Funktionen und verschachtelte Blöcke
bleiben liegen, bis auf die Wertänderungen am Anwender (`self: { boosts: … }`).
"""
import hashlib
import json
import re

_ENTRY = re.compile(r"^\t([a-z0-9]+): \{\n(.*?)^\t\},?$", re.M | re.S)
_FIELD = re.compile(r"^\t\t([A-Za-z]+): (.+?),?$", re.M)
_SELF_BOOSTS = re.compile(r"^\t\tself: \{\n\t\t\tboosts: \{(.*?)\}", re.M | re.S)


def js_value(text):
    """Einfacher JavaScript-Wert (Zahl, Text, Liste, Objekt ohne Funktionen) als Python-Wert, sonst None."""
    t = text.strip()
    t = re.sub(r"'([^'\\]*)'", lambda m: json.dumps(m.group(1)), t)          # 'par' → "par"
    t = re.sub(r"([{,]\s*)([A-Za-z0-9_]+)\s*:", r'\1"\2":', t)              # { hp: 1 } → { "hp": 1 }
    t = re.sub(r",\s*([}\]])", r"\1", t)                                    # Komma vor Klammer zu
    try:
        return json.loads(t)
    except ValueError:
        return None


def entries(text):
    """{Kennung: {Feld: Wert}} aus einer Showdown-Datendatei."""
    out = {}
    for m in _ENTRY.finditer(text or ""):
        key, body = m.group(1), m.group(2)
        rec = {}
        for f in _FIELD.finditer(body):
            v = js_value(f.group(2))
            if v is not None:
                rec[f.group(1)] = v
        sb = _SELF_BOOSTS.search(body)
        if sb:
            rec["selfBoosts"] = js_value("{" + sb.group(1) + "}") or {}
        out[key] = rec
    return out


def pokedex(text):
    """Pokémon: Kennung → num, name, types, baseStats, abilities, forme, baseSpecies."""
    return {k: v for k, v in entries(text).items() if "num" in v and "baseStats" in v}


def mod_stats(text):
    """Basiswerte aus einem Generations-Mod (data/mods/genN/pokedex.ts): Kennung → baseStats, nur wo der Mod sie ändert.
    In Generation 1 stehen Sp.-Angriff und Sp.-Verteidigung beide für den einen Spezial-Wert."""
    return {k: v["baseStats"] for k, v in entries(text).items() if isinstance(v.get("baseStats"), dict)}


MOD_GENS = (1, 2, 4, 5, 6, 7, 8)   # Mods mit Pokédex-Datei; jeder erbt vom nächsten (gen1 → gen2 → … → gen8 → heute)


def moves(text):
    """Attacken: Kennung → num, name, type, basePower, accuracy (true = trifft immer), pp, priority, category, flags."""
    return {k: v for k, v in entries(text).items() if "num" in v and "category" in v}


# Spiele mit eigenem Mod (data/mods/<Mod>/): Lernlisten, erlaubte Formen, geänderte Attacken und Items. Der Mod nennt nur, was von
# der neuesten Generation abweicht (`inherit: true`). Spiel → Mod
MOD_SPIELE = {"champions": "champions"}
MOD_DATEIEN = ("learnsets", "formats-data", "moves", "items", "abilities", "conditions")
MOD_REGELN = ("moves", "abilities", "conditions")       # Dateien, deren Programmtext eigene Regeln enthält
# Formen, die Showdown anders schreibt als die PokéAPI: Showdown → Kennung der PokéAPI. Ohne Eintrag gilt dieselbe Schreibweise
# (sd_id) und für die Grundform die Standardform der Art („aegislash“ → „aegislash-shield“).
FORM_KENNUNG = {
    "basculegionf": "basculegion-female", "indeedeef": "indeedee-female", "meowsticf": "meowstic-female",
    "meowsticmmega": "meowstic-male-mega", "meowsticfmega": "meowstic-female-mega", "greninjabond": "greninja-battle-bond",
    "taurospaldeacombat": "tauros-paldea-combat-breed", "taurospaldeablaze": "tauros-paldea-blaze-breed",
    "taurospaldeaaqua": "tauros-paldea-aqua-breed", "squawkabillyblue": "squawkabilly-blue-plumage",
    "squawkabillyyellow": "squawkabilly-yellow-plumage", "squawkabillywhite": "squawkabilly-white-plumage"}
ITEM_KENNUNG = {"leek": "stick"}        # Lauchstange
_LEARNSET = re.compile(r"^\t\tlearnset: \{\n(.*?)^\t\t\}", re.M | re.S)
_LEARN_MOVE = re.compile(r"^\t\t\t([a-z0-9]+): \[", re.M)
_NONSTANDARD = re.compile(r"^\t\tisNonstandard: (null|\"[^\"]*\"),?$", re.M)
_SECONDARY = re.compile(r"^\t\tsecondary: (?:(undefined|null)|\{\n(.*?)^\t\t\})", re.M | re.S)
_CHANCE = re.compile(r"^\t\t\tchance: (\d+),?$", re.M)
_BOOSTS = re.compile(r"^\t\tboosts: \{\n(.*?)^\t\t\}", re.M | re.S)


def learnsets(text):
    """Lernlisten (learnsets.ts): Kennung → [Kennungen der Attacken]."""
    out = {}
    for m in _ENTRY.finditer(text or ""):
        ls = _LEARNSET.search(m.group(2))
        if ls:
            out[m.group(1)] = _LEARN_MOVE.findall(ls.group(1))
    return out


def nonstandard(text):
    """Kennung → Grund, aus dem ein Eintrag im Spiel nicht vorkommt („Past“, „CAP“ …), None für ausdrücklich erlaubt.
    Nur Einträge, die dazu etwas sagen."""
    out = {}
    for m in _ENTRY.finditer(text or ""):
        x = _NONSTANDARD.search(m.group(2))
        if x:
            out[m.group(1)] = json.loads(x.group(1))
    return out


def erlaubte_formen(text):
    """Kennungen der Formen, die laut formats-data.ts eines Mods im Spiel sind (nicht „Illegal“, nicht „Past“)."""
    return {k for k, v in entries(text).items() if v.get("tier") != "Illegal" and not v.get("isNonstandard")}


def erlaubte_items(basis, mod):
    """Kennungen der Items im Spiel: die der neuesten Generation (basis, items.ts) mit den Änderungen des Mods."""
    weg = {**nonstandard(basis), **nonstandard(mod)}
    return {k for k in entries(basis) if weg.get(k) is None}


def _zusatz(text):
    """Je Attacke, was mehrzeilig dasteht: {"chance": Prozent der Zusatzwirkung (0: der Eintrag streicht sie), "boosts": {Wert: Stufen}}."""
    out = {}
    for m in _ENTRY.finditer(text or ""):
        rec = {}
        s = _SECONDARY.search(m.group(2))
        if s:
            c = _CHANCE.search(s.group(2) or "")
            if s.group(1) or c:
                rec["chance"] = int(c.group(1)) if c else 0
        b = _BOOSTS.search(m.group(2))
        if b:
            rec["boosts"] = js_value("{" + b.group(1) + "}") or {}
        out[m.group(1)] = rec
    return out


def mod_attacken(basis, mod):
    """Attacken in einem Mod, zusammengesetzt aus moves.ts und den Änderungen: Kennung → {"pp", "fest" (AP nicht steigerbar),
    "neu": {Feld: Wert} nur mit dem, was der Mod anders macht, "vorher": dieselben Felder der neuesten Generation}."""
    heute, anders = moves(basis), entries(mod)
    zusatz, zusatz_mod = _zusatz(basis), _zusatz(mod)
    out = {}
    for k, v in heute.items():
        voll = {**v, **zusatz.get(k, {})}
        neu = {f: w for f, w in {**anders.get(k, {}), **zusatz_mod.get(k, {})}.items()
               if f in ("basePower", "accuracy", "type", "flags", "selfBoosts", "pp", "chance", "boosts") and w != voll.get(f)}
        out[k] = {"pp": neu.get("pp", v.get("pp")), "fest": bool(v.get("noPPBoosts")), "neu": neu, "vorher": {f: voll.get(f) for f in neu}}
    return out


_PROGRAMM = re.compile(r"^\t\t(?:on[A-Z]\w*|condition|target|volatileStatus)\b", re.M)


def programm(text):
    """Einträge eines Mods, deren Regel als Programmtext dasteht: Kennung → Prüfsumme des Eintrags (ohne Kommentare und Leerraum).
    Solche Regeln lassen sich nicht einlesen; extra/champions_regeln.json beschreibt sie von Hand und merkt sich die Prüfsumme."""
    out = {}
    for m in _ENTRY.finditer(text or ""):
        if _PROGRAMM.search(m.group(2)):
            rein = re.sub(r"\s+", "", re.sub(r"(?m)//.*$", "", m.group(2)))
            out[m.group(1)] = hashlib.sha256(rein.encode()).hexdigest()[:12]
    return out


def champions_ap(pp, fest=False):
    """AP einer Attacke in Champions (data/mods/champions/scripts.ts: init und calculatePP): höchstens 20, dann (AP / 5 + 1) × 4.
    Aus 5, 10, 15 und 20 werden 8, 12, 16 und 20; nicht steigerbare bleiben."""
    pp = min(20, pp)
    return pp if fest else (pp // 5 + 1) * 4


MOD_AP = {"champions": champions_ap}


def sd_id(identifier):
    """PokéAPI-Kennung in Showdown-Schreibweise: „raichu-alola“ → „raichualola“."""
    return re.sub(r"[^a-z0-9]", "", str(identifier or "").lower())
