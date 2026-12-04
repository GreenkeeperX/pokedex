"""Veröffentlichte PokéPortal-Ankündigungen für Arten mit belegtem Eventraid als Erhaltsweg."""
import json
import re
from datetime import datetime, timedelta, timezone
from html import unescape

BASIS = "https://sv-news.pokemon.co.jp/en/"
INDEX = BASIS + "json/list.json"
DATEI = "eventraids.json"

# Nur geprüfte Raids übernehmen. Andere Meldungen können z. B. Belohnungen ohne Fangmöglichkeit ankündigen.
RAIDS = (("Walking Wake", 1009, "Scarlet", "scarlet"), ("Iron Leaves", 1010, "Violet", "violet"))
MONATE = "January February March April May June July August September October November December".split()
TERMIN = re.compile(r"\b(" + "|".join(MONATE) + r") (\d{1,2}), (\d{4}),? at (\d{2}):(\d{2}) UTC\b")


def ankuendigungen(text, jetzt):
    """stAt ist der Veröffentlichungstermin der Meldung. Das Raid-Fenster steht auf der Meldungsseite."""
    eintraege = json.loads(text)["data"]
    if not eintraege or not isinstance(eintraege, list):
        raise ValueError("Keine PokéPortal-Nachrichten")
    meldungen = {}
    for e in eintraege:
        if e["kindTxt"] != "Tera Raid Battles" or int(e["stAt"]) > jetzt.timestamp():
            continue
        if not any(name in e["title"] for name, *_ in RAIDS):
            continue
        if not re.fullmatch(r"page/[0-9]+\.html", e["link"]):
            raise ValueError("Unerwarteter Pfad der Raid-Ankündigung")
        meldungen[BASIS + e["link"]] = int(e["stAt"])
    return sorted(meldungen, key=meldungen.get, reverse=True)


def raidwege(html, url):
    text = " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())
    _, rubrik, rest = text.partition("Event Schedule")
    termin, pokemon, kampf = rest.partition("Featured Pokémon")
    beschreibung, _, _ = kampf.partition("What Is a Tera Raid Battle?")
    if not rubrik or not pokemon:
        raise ValueError("Raid-Termin oder Pokémon-Abschnitt fehlt")
    zeitpunkte = [datetime(int(jahr), MONATE.index(monat) + 1, int(tag), int(stunde), int(minute), tzinfo=timezone.utc)
                   for monat, tag, jahr, stunde, minute in TERMIN.findall(termin)]
    if not zeitpunkte or len(zeitpunkte) % 2:
        raise ValueError("Raid-Zeitfenster fehlt oder Zeitformat unbekannt")
    wege = []
    for name, art, spiel, edition in RAIDS:
        if not re.search(rf"\bPokémon {spiel} 5-star Tera Raid Battles: {re.escape(name)}\b", beschreibung):
            continue
        for ab, bis in zip(zeitpunkte[::2], zeitpunkte[1::2]):
            if bis <= ab:
                raise ValueError("Raid-Ende liegt vor Raid-Beginn")
            wege.append({"art": art, "editionen": [edition], "ab": ab.isoformat(),
                          "bis": (bis + timedelta(minutes=1)).isoformat(), "quelle": url,
                          "weg": "Nach der Hauptgeschichte PokéPortal-News laden und den eigenen 5-Sterne-Eventraid gewinnen. Je Spielstand einmal fangbar."})
    if not wege:
        raise ValueError("Keine bestätigte Editionszuordnung in der Raid-Meldung")
    return wege
