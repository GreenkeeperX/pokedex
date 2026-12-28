"""Spielprofile: was in welchem Spiel gilt, an einer Stelle (ohne Datenbank, ohne Netz).

Je Spiel ein Eintrag in `SPIELE`. Dort steht nur, was vom Üblichen abweicht: Das Übliche folgt aus der Generation
(`grund`), bei einer Erweiterung aus ihrem Hauptspiel. `profil(kennung)` gibt das fertige Profil mit allen Feldern aus
`FELDER`; Server und Oberfläche fragen nur noch dieses Profil, nicht mehr die Kennung des Spiels.

Ein neues Spiel: ein Eintrag in `SPIELE` (mindestens die Generation), dazu nur, was es wirklich Neues kann. Führt die
PokéAPI das Spiel nicht, legt `eigen` (Name) es beim nächsten Bau der Datenbank an. Ein Spiel der Datenbank ohne Eintrag
gilt als Hauptspiel seiner Generation und steht im Fehlerregister, bis der Eintrag da ist. Beschreibung der Felder,
wer sie liest und was offen ist: docs/spiele.md.

Was hier nicht steht: Regeln, die nur an der Generation hängen (Formel des Schadens je Generation, Typtabelle,
physisch oder speziell nach Typ), bleiben bei der Rechnung (`schaden.py`, `typen.py`); welche Seite einer Quelle zu
welchem Spiel gehört, bleibt bei der Quelle.
"""
from types import MappingProxyType

HOME = "pokemon-home"       # kein Spiel der PokéAPI: alle Pokémon mit den neuesten Werten, eigene Sammlung
# Boxen in Pokémon HOME (0.75.0; Quellen und Offenes: docs/formeln.md, „HOME-Boxen“): Plätze je Box, Plätze im Basis- und im
# Premium-Plan. Gelagert wird keine Kampfform (Mega, Proto, Gigadynamax, Zen-Modus usw.: `kampfform` der Datenbank) und keine
# der Formen in HOME_NICHT_LAGERBAR (sie brauchen ein getragenes Item oder sind verschmolzen; in HOME liegt die Grundform).
# HOME_FRAGLICH (Muster auf die Kennung): Formen, bei denen nicht belegt ist, ob HOME sie als eigene Form lagert (Herrscher,
# Partner aus Let's Go, verschmolzene Formen, Masken, Minior-Kerne, Varianten nur mit anderer Fähigkeit); die Boxen zeigen sie
# getrennt und zählen sie nicht.
HOME_BOX = 30
HOME_PLAETZE = {"basis": 30, "premium": 9000}
HOME_NICHT_LAGERBAR = ("giratina-origin", "dialga-origin", "palkia-origin", "kyurem-black", "kyurem-white")
# Arten, die zwischen HOME und einem Spiel nicht wechseln, obwohl sie dort vorkommen (Bulbapedia, „Pokémon HOME“: Pandir und
# Strahlender Diamant/Leuchtende Perle)
HOME_GESPERRT = {"brilliant-diamond-shining-pearl": (327,)}
# Weg nach HOME je Wert von „home“ (Text in den HOME-Boxen hinter dem Spiel); ohne Eintrag: direkt
HOME_UEBER = {"bank": "über Pokémon Bank", "transporter": "über Poké Transporter und Pokémon Bank",
              "kette": "über Poké Transfer, Poké Transporter und Pokémon Bank", "vc": "nur aus der Virtual Console, über Pokémon Bank"}
HOME_FRAGLICH = (r"-totem|-eternamax$|-starter$|^necrozma-(dusk|dawn)$|^calyrex-(ice|shadow)$|^ogerpon-.+-mask$"
                 r"|^minior-(red|orange|yellow|green|blue|indigo|violet)$|-power-construct$|-battle-bond$|-own-tempo$")

# Feld → erlaubte Werte (Menge), bool oder str (eine Kennung oder leer). Die Reihenfolge ist die der Beschreibung.
FELDER = {
    "gen": int,                 # Generation: Typtabelle, Basiswerte, Formel des Schadens, Fangformel der Hauptreihe
    "hauptspiel": str,          # Erweiterung oder Schwester-Edition: Texte und Trainer kommen vom Hauptspiel; leer sonst
    "lernliste": {"eigene", "hauptspiel"},      # wessen Lernliste gilt
    "boost_attacken": bool,   # Aufwertung einer Attacke beim Levelaufstieg heißt „Boost-Attacke“
    "schaden": {"hauptreihe", "lgpe", "la"},    # Schadensformel: die der Generation, Let's Go (AV), Legenden: Arceus
    "typfaktoren": {"hauptreihe", "la", "go"},  # Wirkung der Typen: ×2 und ×0,5; ×2,5 und ×0,4 (Eigentyp ×1,25); GO ×1,6 und ×0,625
    "fangformel": {"genau", "gen12", "letsgo", "legenden", "hisui", "keine"},
    "baelle": {"standard", "hisui"},            # Balltabelle
    "werte": {"dv", "ev", "av", "el", "sp", "ohne"},  # Statuswerte: DV und Stat Exp, DV und EV, DV und AV, Effort Levels, Statuspunkte, nicht gerechnet
    "faehigkeiten": bool,
    "zucht": bool,              # Eier und Pension: „Zucht“ als Weg, Ei-Gruppen und Ei-Zyklen
    "eiattacken": {"zucht", "spiegelkraut"},    # Weitergabe von Ei-Attacken: nur beim Züchten (Vater, Ei-Gruppe) oder auch per Spiegelkraut
    "tera": bool,               # Tera-Typ je Team-Platz
    "raids": str,               # Spiel, unter dem die Tera-Raids liegen (Reiter Raids); leer ohne
    "auftraege": str,           # Schlüssel, unter dem Aufträge und ihre Haken liegen (Reiter Aufträge); leer ohne
    "blaubeer": bool,           # die Aufträge sind die Blaubeer-Missionen
    "forschung": bool,          # Forschungsaufgaben (Legenden: Arceus)
    "crypto": bool,             # Crypto-Pokémon (Colosseum, XD)
    "kampf": bool,              # Kampfspiel: Kader statt Sammlung, Reiter Kampf statt Karte, Level 50 fest, Doppelkampf
    "go": bool,                 # Pokémon GO: GO-Werte und WP auf der Detailseite, Reiter Aktuell statt Karte
    "ligen": bool,              # Team für die Ligen im Kampf gegen Trainer: drei Plätze, Liga mit WP-Grenze, Rangliste (0.99.27)
    "spawnkarten": bool,        # Einzelkarten mit Spawnpunkten, Tageszeit und Wetter
    "eigene_dexe": bool,        # eigene Pokédexe aus der Tabelle pokopia
    # Verbindung mit Pokémon HOME (0.99.33; Belege in docs/spiele.md): beide Richtungen; nur hinein (empfängt aus HOME);
    # nur nach HOME; über Pokémon Bank (3DS); über Poké Transporter und Bank (Gen 5); über Pal Park oder Poké Transfer, Transporter
    # und Bank (Gen 3 und 4); nur aus der Virtual Console über Bank (Gen 1 und 2); gar nicht. Die HOME-Boxen eines Spiels nennen
    # nur Spiele, aus denen ein Pokémon dorthin kommt.
    "home": {"beide", "rein", "hin", "bank", "transporter", "kette", "vc", "nein"},
    "home_nach": tuple,         # wohin Pokémon dieses Spiels über HOME weiter dürfen (Spiele); leer: in jedes Spiel, das empfängt
    "ableger": bool,            # kein Hauptspiel: eigene Gruppe „Ableger“ in der Spielauswahl (Entscheidung 08.12.2026)
    "team": bool,               # Team und Favoriten (Kader) ergeben Sinn; nein: Spiel ohne Kämpfe, Reiter Team ausgegraut (0.99.35)
    "erschienen": str,          # Erscheinungstag (JJJJ-MM-TT), ordnet die Gruppe „Ableger“ (neueste oben; 0.99.37); leer sonst
    "fundorte": bool,           # Fundorte je Gebiet (Liste „Gebiete“); nein: Spiel ohne wilde Begegnungen in den Daten (0.99.30)
    "sammlung": bool,           # Sammlung (HOME): Detailseite zeigt Erhaltswege aller Editionen statt Fundorte (0.99.7)
    "kaempfe": bool,            # Kämpfe mit Typwirkung und Basiswerten; nein: Filter dafür entfallen (Pokopia, 0.99.39)
    "shiny": bool,              # schillernde Pokémon gibt es im Spiel; nein: keine Marke „schillernd“, keine Shiny-Filter (0.99.39)
    "spezialitaeten": bool,     # Spezialitäten je Pokémon (Pokopia, Serebii): Filter und Anzeige in der Liste (0.99.39)
    "ditto": bool,              # Reiter Attacken zeigt die Attacken, die Ditto (Spielfigur) von Pokémon lernt (Pokopia, 0.99.40)
    "dorf": bool,               # Reiter Team zeigt das Dorf: Habitate mit Marke „gebaut“ und ihre Pokémon (Pokopia, 0.99.43)
    "eigene_items": bool,       # eigene Items statt der Hauptreihe (Pokopia: Tabelle pokopia_item von Serebii, 0.99.41)
}
# Was die Oberfläche braucht: diese Felder gibt der Server je Spiel in /api/meta mit (basis.js: PROFIL())
OBERFLAECHE = ("fangformel", "baelle", "werte", "faehigkeiten", "tera", "raids", "auftraege", "forschung", "kampf", "spawnkarten",
               "go", "ligen", "ableger", "fundorte", "sammlung", "home", "team", "erschienen",
               "kaempfe", "shiny", "spezialitaeten", "ditto", "dorf")
# Fangformel: bei diesen Werten zeigt die Tabelle nur eine Richtung (das Spiel rechnet anders als die Formel ab Generation 3)
FANG_GROB = ("gen12", "letsgo", "legenden")


def grund(gen):
    """Das Übliche einer Generation: ein Hauptspiel ohne Besonderheiten."""
    return {"gen": gen, "hauptspiel": "", "lernliste": "eigene", "boost_attacken": False,
            "schaden": "hauptreihe", "typfaktoren": "hauptreihe",
            "fangformel": "gen12" if gen <= 2 else "genau", "baelle": "standard", "werte": "dv" if gen <= 2 else "ev",
            "faehigkeiten": gen >= 3, "zucht": gen >= 2, "eiattacken": "zucht", "tera": False, "raids": "", "auftraege": "", "blaubeer": False,
            "forschung": False, "crypto": False, "kampf": False, "go": False, "ligen": False, "spawnkarten": False, "eigene_dexe": False,
            "home": "beide" if gen >= 8 else "bank" if gen >= 6 else "transporter" if gen == 5 else "kette" if gen >= 3 else "vc",
            "home_nach": (), "team": True, "erschienen": "", "ableger": False, "fundorte": True, "sammlung": False,
            "kaempfe": True, "shiny": True, "spezialitaeten": False, "ditto": False, "dorf": False,
            "eigene_items": False}


_ORRE = {"zucht": False, "crypto": True}
_ERWEITERUNG_SWSH = {"hauptspiel": "sword-shield", "lernliste": "hauptspiel"}
_ERWEITERUNG_KAPU = {"hauptspiel": "scarlet-violet", "lernliste": "hauptspiel"}

# Je Basisgruppe: Erweiterungspaket und je Teil seine Versionsgruppe und sein Dex. Belege: docs/livingdex.md.
# Hauptspiel allein genügt als Kriterium nicht: Japan-Editionen haben ebenfalls ein Hauptspiel im Profil.
PLANER_DLC = {
    "sword-shield": ("schwert-schild-pass", "Erweiterungspass",
                     (("the-isle-of-armor", "isle-of-armor"), ("the-crown-tundra", "crown-tundra"))),
    "scarlet-violet": ("der-schatz-von-zone-null", "Der Schatz von Zone Null",
                       (("the-teal-mask", "kitakami"), ("the-indigo-disk", "blueberry"))),
    "legends-za": ("mega-dimension", "Mega-Dimension", (("mega-dimension", "hyperspace"),)),
}
PLANER_OHNE_EDITIONEN = {"champions", "pokopia"} | {teil for _, _, teile in PLANER_DLC.values() for teil, _ in teile}
PLANER_EDITIONSZUSATZ = {"red-green-japan": " (Japan)", "blue-japan": " (Japan)"}
PLANER_COVERREIHE = {
    "red-blue": "Kanto", "yellow": "Kanto",
    "red-green-japan": "Kanto · Japanische Ausgaben", "blue-japan": "Kanto · Japanische Ausgaben",
    "gold-silver": "Johto und Kanto", "crystal": "Johto und Kanto",
    "ruby-sapphire": "Hoenn", "emerald": "Hoenn", "firered-leafgreen": "Kanto",
    "colosseum": "Orre · GameCube", "xd": "Orre · GameCube",
    "diamond-pearl": "Sinnoh", "platinum": "Sinnoh", "heartgold-soulsilver": "Johto und Kanto",
    "black-white": "Einall", "black-2-white-2": "Einall",
    "x-y": "Kalos", "omega-ruby-alpha-sapphire": "Hoenn", "sun-moon": "Alola",
    "ultra-sun-ultra-moon": "Alola · Ultrasonne und Ultramond", "lets-go-pikachu-lets-go-eevee": "Kanto · Let’s Go",
    "sword-shield": "Galar", "brilliant-diamond-shining-pearl": "Sinnoh", "legends-arceus": "Hisui",
    "scarlet-violet": "Paldea", "legends-za": "Kalos",
}
# Die japanischen Ausgaben haben dieselben einfachen Levelregeln (Gegenprüfung in docs/livingdex-quellen.md).
PLANER_LEVELREFERENZ = {"red-green-japan": "red-blue", "blue-japan": "red-blue"}
# Level-Entwicklungen, die nur in bestimmten Editionen eintreten. Die PokéAPI bindet sie an keine Edition:
# Cosmovum wird in Sonne und Ultrasonne zu Solgaleo, in Mond und Ultramond zu Lunala.
PLANER_LEVEL_EDITIONEN = {791: ("sun", "ultra-sun"), 792: ("moon", "ultra-moon")}
# Gebiete, deren Pokémon nur nach einer Verteilung erscheinen. Die PokéAPI führt sie ohne Bedingung.
# Veränderungshöhle in Feuerrot/Blattgrün: nur Gebiet a (Zubat) ist ohne Mystery Gift erreichbar.
PLANER_EVENTGEBIETE = {"kanto-altering-cave": ("b", "c", "d", "e", "f", "g", "h", "i")}
# Diese PKHeX-Basisdateien stammen jeweils aus genau einem Spiel.
PLANER_EINZELSPIEL_FUNDORTE = {"legends-arceus", "legends-za"}

# Je Spiel: die Generation und was abweicht. Eine Erweiterung (hauptspiel) übernimmt zuerst, was bei ihrem Hauptspiel steht.
# „eigen“: Name eines Spiels, das die PokéAPI nicht führt (der Importer legt es an).
SPIELE = {
    "red-green-japan": {"gen": 1, "hauptspiel": "red-blue"},
    "blue-japan": {"gen": 1, "hauptspiel": "red-blue"},
    "red-blue": {"gen": 1},
    "yellow": {"gen": 1},
    "gold-silver": {"gen": 2},
    "crystal": {"gen": 2},
    "ruby-sapphire": {"gen": 3},
    "emerald": {"gen": 3},
    "colosseum": {"gen": 3, **_ORRE},
    "xd": {"gen": 3, **_ORRE},
    "firered-leafgreen": {"gen": 3},
    "diamond-pearl": {"gen": 4},
    "platinum": {"gen": 4},
    "heartgold-soulsilver": {"gen": 4},
    "black-white": {"gen": 5},
    "black-2-white-2": {"gen": 5},
    "x-y": {"gen": 6},
    "omega-ruby-alpha-sapphire": {"gen": 6},
    "sun-moon": {"gen": 7},
    "ultra-sun-ultra-moon": {"gen": 7},
    "lets-go-pikachu-lets-go-eevee": {"gen": 7, "schaden": "lgpe", "fangformel": "letsgo", "werte": "av",
                                      "faehigkeiten": False, "zucht": False, "home": "hin"},
    "sword-shield": {"gen": 8},
    "the-isle-of-armor": {"gen": 8, **_ERWEITERUNG_SWSH},
    "the-crown-tundra": {"gen": 8, **_ERWEITERUNG_SWSH},
    "brilliant-diamond-shining-pearl": {"gen": 8},
    "legends-arceus": {"gen": 8, "schaden": "la", "typfaktoren": "la", "fangformel": "hisui", "baelle": "hisui", "werte": "el",
                       "faehigkeiten": False, "zucht": False, "auftraege": "legends-arceus", "forschung": True,
                       "spawnkarten": True},
    "scarlet-violet": {"gen": 9, "tera": True, "raids": "scarlet-violet", "auftraege": "the-indigo-disk", "blaubeer": True,
                       "eiattacken": "spiegelkraut"},
    "the-teal-mask": {"gen": 9, **_ERWEITERUNG_KAPU},
    "the-indigo-disk": {"gen": 9, **_ERWEITERUNG_KAPU},
    "legends-za": {"gen": 9, "fangformel": "legenden", "zucht": False, "auftraege": "legends-za", "boost_attacken": True,
                   "home_nach": ("legends-za", "champions")},
    "mega-dimension": {"gen": 9, "hauptspiel": "legends-za"},
    "champions": {"gen": 9, "fangformel": "keine", "werte": "sp", "zucht": False, "kampf": True, "ableger": True, "fundorte": False,
                  "home": "rein", "erschienen": "2026-04-08"},
    "pokopia": {"gen": 9, "eigen": "Pokopia", "werte": "ohne", "eigene_dexe": True, "ableger": True, "fundorte": False,
                "home": "nein", "team": False, "erschienen": "2026-03-05", "kaempfe": False, "shiny": False, "spezialitaeten": True,
                "ditto": True, "eigene_items": True, "dorf": True, "zucht": False},
    # Entscheidung 07.12.2026: GO als Spiel in der Auswahl mit eigenen Reitern (Pokédex und Werte von PvPoke)
    "pokemon-go": {"gen": 9, "eigen": "Pokémon GO", "werte": "ohne", "faehigkeiten": False, "zucht": False, "fangformel": "keine",
                   "typfaktoren": "go", "go": True, "ligen": True, "ableger": True, "fundorte": False,
                   "home": "hin", "erschienen": "2016-07-06"},
}
NEUESTE = max(e["gen"] for e in SPIELE.values())
# Spiele, die die PokéAPI (noch) nicht führt: (Kennung, Name, Generation); der Importer legt sie an
EIGENE = tuple((k, e["eigen"], e["gen"]) for k, e in SPIELE.items() if e.get("eigen"))
_fertig = {}


def bekannt(kennung):
    return kennung in SPIELE or kennung == HOME


def profil(kennung, gen=None):
    """Das Profil eines Spiels mit allen Feldern aus FELDER (nur lesen). gen: die Generation aus der Datenbank; ohne
    Angabe die des Eintrags. Ein Spiel ohne Eintrag ist ein Hauptspiel seiner Generation (ohne Angabe: der neuesten)."""
    key = (kennung, gen)
    if key not in _fertig:
        eintrag = SPIELE.get(kennung or "", {})
        p = grund(gen or eintrag.get("gen") or NEUESTE)
        haupt = SPIELE.get(eintrag.get("hauptspiel", ""), {})
        for quelle in (haupt, eintrag):
            p.update({k: v for k, v in quelle.items() if k not in ("gen", "eigen", "hauptspiel", "lernliste")})
        p.update({k: eintrag[k] for k in ("hauptspiel", "lernliste") if k in eintrag})
        p["sammlung"] = kennung == HOME     # HOME ist kein Spiel der Liste SPIELE, sondern die Sammlung über alle Spiele
        _fertig[key] = MappingProxyType(p)
    return _fertig[key]


def fuer_oberflaeche(p):
    """Der Teil eines Profils, den die Oberfläche liest."""
    return {k: p[k] for k in OBERFLAECHE}


def basis(kennung):
    """Das Spiel, dessen Texte und Trainer gelten: das Hauptspiel einer Erweiterung, sonst das Spiel selbst."""
    return SPIELE.get(kennung or "", {}).get("hauptspiel") or kennung


def home_weg(von, nach, art=None):
    """Kommt ein Pokémon aus Spiel von (oder HOME) über HOME nach Spiel nach (oder HOME)? art: nationale Nummer für
    HOME_GESPERRT. Regeln und Belege: docs/spiele.md, „Verbindung mit HOME“."""
    if von == nach:
        return False
    if nach != HOME:
        ziel = profil(nach)
        if ziel["home"] not in ("beide", "rein") or art in HOME_GESPERRT.get(basis(nach), ()):
            return False
    if von == HOME:
        return True
    quelle = profil(von)
    if quelle["home"] in ("rein", "nein") or (art is not None and art in HOME_GESPERRT.get(basis(von), ())):
        return False
    return nach == HOME or not quelle["home_nach"] or basis(nach) in quelle["home_nach"]


def pruefe():
    """Fehler in SPIELE als Liste von Texten (leer: in Ordnung): unbekannte Felder und Werte, Hauptspiel ohne Eintrag,
    Erweiterung einer Erweiterung, andere Generation als das Hauptspiel."""
    out = []
    for kennung, eintrag in SPIELE.items():
        for k, v in eintrag.items():
            art = str if k == "eigen" else FELDER.get(k)
            if art is None:
                out.append(f"{kennung}: unbekanntes Feld {k}")
            elif isinstance(art, set):
                if v not in art:
                    out.append(f"{kennung}: {k} = {v!r} ist keiner von {sorted(art)}")
            elif type(v) is not art:
                out.append(f"{kennung}: {k} = {v!r} ist kein {art.__name__}")
        if not isinstance(eintrag.get("gen"), int) or eintrag["gen"] < 1:
            out.append(f"{kennung}: ohne Generation")
        haupt = eintrag.get("hauptspiel")
        if haupt is not None:
            if haupt not in SPIELE or haupt == kennung:
                out.append(f"{kennung}: Hauptspiel {haupt!r} hat keinen Eintrag")
            elif SPIELE[haupt].get("hauptspiel"):
                out.append(f"{kennung}: Hauptspiel {haupt} ist selbst eine Erweiterung")
            elif SPIELE[haupt].get("gen") != eintrag.get("gen"):
                out.append(f"{kennung}: andere Generation als das Hauptspiel {haupt}")
        elif eintrag.get("lernliste") == "hauptspiel":
            out.append(f"{kennung}: Lernliste vom Hauptspiel, aber kein Hauptspiel")
        p = profil(kennung)
        if set(p) != set(FELDER):
            out.append(f"{kennung}: Profil mit anderen Feldern als FELDER")
        if p["blaubeer"] and not p["auftraege"]:
            out.append(f"{kennung}: Blaubeer-Missionen ohne Schlüssel in auftraege")
    return out
