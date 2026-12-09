"""Seiten von Bulbapedia lesen (ohne Netz): die Wünsche der Pokémon in Pokopia („Request (Pokopia)“).

Die Seite führt die Wünsche je Gebiet in Tabellen (Abschnitte wie „Withered Wasteland“, „All Areas“, „Event only“) mit den
Spalten Type, Request, Requester, Objective und, außer in den letzten Abschnitten, Recipe. Der Wikitext ist vom Container
aus nicht lesbar (Cloudflare); der Leser nimmt deshalb beide üblichen Formen an: Wikitabellen mit Kopfzeile (Spalten nach
Namen, auch mit rowspan) und Vorlagen je Zeile (benannte oder Positionsparameter in derselben Reihenfolge).
"""
import functools
import re

PAGE = "Request_(Pokopia)"

# Spaltennamen der Seite → eigene Felder (Kopfzeile klein geschrieben; das erste passende Wort gilt)
SPALTEN = (("requester", "von"), ("request", "titel"), ("type", "art"), ("objective", "aufgabe"), ("task", "aufgabe"),
           ("recipe", "rezept"), ("reward", "rezept"), ("pokémon", "von"), ("name", "titel"))
FELDER = ("art", "titel", "von", "aufgabe", "rezept")
# Abschnitte, die keine Gebiete sind
LEER = {"—", "–", "-", "N/A", "n/a", "None", "none", "?"}      # leere Zellen der Seite
KEIN_GEBIET = {"", "list of requests", "requests", "list", "trivia", "references", "see also", "in other languages"}

# Vorlagen, deren erster Parameter der Text ist ({{p|Bulbasaur}} → Bulbasaur), und solche, die nur Bilder zeigen
_ERSTER = {"p", "i", "m", "a", "t", "tt", "pkmn", "ability", "type", "item", "move", "key", "sup", "nowrap", "s",
           "player", "rt", "gdis", "ga", "g"}
_BILD = re.compile(r"^(msp|ms|sprite|bag|ii|itemicon|menuicon|pcp|ball|typeicon|tc|cat|clear|-|!)\b", re.I)


def _teile(inhalt):
    """Parameter einer Vorlage auf oberster Ebene (Pipes in [[…]] und {{…}} zählen nicht)."""
    out, cur, tiefe_l, tiefe_v, i = [], "", 0, 0, 0
    while i < len(inhalt):
        z2 = inhalt[i:i + 2]
        if z2 in ("[[", "]]", "{{", "}}"):
            tiefe_l += {"[[": 1, "]]": -1}.get(z2, 0)
            tiefe_v += {"{{": 1, "}}": -1}.get(z2, 0)
            cur += z2
            i += 2
            continue
        if inhalt[i] == "|" and tiefe_l <= 0 and tiefe_v <= 0:
            out.append(cur)
            cur = ""
        else:
            cur += inhalt[i]
        i += 1
    out.append(cur)
    return out


def _vorlage(m, hervor=False):
    teile = _teile(m.group(1))
    name = teile[0].strip()
    pos = [t for t in teile[1:] if not re.match(r"^\s*[\w ]+\s*=", t)]
    if _BILD.match(name) or name.lower().startswith(("file", "image")):
        return ""
    if name.lower() in _ERSTER:
        return pos[0] if pos else ""
    # 0.99.63: {{color|F8970C|Text}} hat die Farbe vorn (vorher kam „F8970C“ statt des Textes heraus); 0.99.65: mit hervor
    # bleibt die Farbe als «F8970C|Text» (so hebt das Spiel Items und Mengen hervor), die Oberfläche färbt das Wort
    if hervor and name.lower() == "color" and len(pos) >= 2 and re.fullmatch(r"\s*#?[0-9A-Fa-f]{6}\s*", pos[0]):
        text = pos[-1].replace("«", "").replace("»", "").strip()
        return f"«{pos[0].strip().lstrip('#').upper()}|{text}»" if text else ""
    if name.lower() in ("dl", "color", "color2", "colorlink", "tt2"):
        return pos[-1] if pos else ""
    pos = [t for t in pos if t.strip() and not re.fullmatch(r"\s*#?[0-9A-Fa-f]{3,6}\s*|\s*\d+\s*", t)]
    return pos[-1] if pos else ""


def clean(v, hervor=False):
    """Wikitext einer Zelle als schlichter Text: ohne Fußnoten, Kommentare, Bilder und Formatierung; Vorlagen werden zu
    ihrem Text ({{p|Bulbasaur}} → Bulbasaur, {{DL|Seite|Text}} → Text), unbekannte zu ihrem letzten Textparameter."""
    v = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", v or "", flags=re.S)
    v = re.sub(r"<!--.*?-->", "", v, flags=re.S)
    v = re.sub(r"<br\s*/?>", ", ", v)
    v = re.sub(r"\[\[(?:File|Image|Datei):[^\[\]]*(?:\[\[[^\]]*\]\][^\[\]]*)*\]\]", "", v, flags=re.I)
    for _ in range(4):           # verschachtelte Vorlagen von innen nach außen
        v = re.sub(r"\{\{([^{}]*)\}\}", functools.partial(_vorlage, hervor=hervor), v)
    v = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", v)
    v = re.sub(r"\[https?://\S+\s+([^\]]+)\]", r"\1", v)
    v = re.sub(r"<[^>]+>|'''|''", "", v)
    v = " ".join(v.replace("&nbsp;", " ").replace("&amp;", "&").split())
    return re.sub(r"(,\s*)+$|^(,\s*)+", "", re.sub(r"(\s*,\s*){2,}", ", ", v)).strip()


def _zelle(c):
    """„attr | Inhalt“ → (Inhalt, rowspan); links nur Attribute (mit =) oder nichts."""
    rs = 1
    m = re.match(r"^([^|\[{]*?)\|(?!\|)(.*)$", c, re.S)
    if m and (not m.group(1).strip() or "=" in m.group(1)):
        r = re.search(r"rowspan\s*=\s*\"?(\d+)", m.group(1))
        rs = int(r.group(1)) if r else 1
        c = m.group(2)
    return c, max(1, min(rs, 200))


def _spalte(kopf):
    k = clean(kopf).lower()
    for wort, feld in SPALTEN:
        if wort in k:
            return feld
    return None


def _tabelle(tab):
    """Eine Wikitabelle → Zeilen als {Feld: Wikitext}; Spalten nach der Kopfzeile, rowspan wird übertragen."""
    kopf, zeilen, offen = [], [], {}          # offen: Spalte → [Rest, Wikitext]
    for row in re.split(r"(?m)^\|-.*$", tab):
        zellen, kopfzellen, cur = [], [], None
        for ln in row.split("\n"):
            s = ln.strip()
            if s.startswith("{|") or s.startswith("|}") or s.startswith("|+"):
                cur = None
                continue
            if s.startswith("!"):
                kopfzellen += s[1:].split("!!")
                cur = None
            elif s.startswith("|"):
                zellen += s[1:].split("||")
                cur = ("z", len(zellen) - 1)
            elif cur and s:
                zellen[cur[1]] += "\n" + s
        if kopfzellen and not zellen and not kopf:
            kopf = [_spalte(_zelle(k)[0]) for k in kopfzellen]
            continue
        if not zellen:
            continue
        if kopfzellen and kopf:         # Zeile mit Kopfzelle vorne (z. B. Typ als !): mitzählen
            zellen = kopfzellen + zellen
        voll, i = [], 0
        for spalte in range(max(len(kopf), len(zellen) + len(offen))):
            if spalte in offen:
                voll.append(offen[spalte][1])
                offen[spalte][0] -= 1
                if offen[spalte][0] <= 0:
                    del offen[spalte]
                continue
            if i >= len(zellen):
                break
            inhalt, rs = _zelle(zellen[i])
            i += 1
            if rs > 1:
                offen[spalte] = [rs - 1, inhalt]
            voll.append(inhalt)
        if not kopf:
            continue
        zeilen.append({f: voll[j] for j, f in enumerate(kopf) if f and j < len(voll) and f not in ("",)})
    return zeilen


def _vorlagen_zeilen(teil):
    """Zeilen als Vorlagen am Zeilenanfang ({{Name|Typ|Wunsch|Von|Aufgabe|Rezept}} oder mit benannten Parametern) →
    {Feld: Wikitext}. Vorlagen mit weniger als drei Parametern (Kopf, Fuß) zählen nicht."""
    out = []
    for m in re.finditer(r"(?m)^\{\{((?:[^{}]|\{\{(?:[^{}]|\{\{[^{}]*\}\})*\}\})*)\}\}", teil):
        teile = _teile(m.group(1))
        if len(teile) < 4:
            continue
        benannt, pos = {}, []
        for t in teile[1:]:
            b = re.match(r"^\s*([\w ]+?)\s*=(.*)$", t, re.S)
            if b:
                f = _spalte(b.group(1))
                if f and f not in benannt:
                    benannt[f] = b.group(2)
            else:
                pos.append(t)
        z = benannt or {f: pos[j] for j, f in enumerate(FELDER) if j < len(pos)}
        if z:
            out.append(z)
    return out


def _abschnitte(wt):
    """Wikitext je Überschrift (jede Ebene): [(Überschrift, Text)]."""
    out, head = [], ""
    for part in re.split(r"(?m)^(=+[^=].*?=+)\s*$", wt or ""):
        h = re.fullmatch(r"(=+)\s*(.*?)\s*\1", part.strip())
        if h:
            head = clean(h.group(2))
            continue
        out.append((head, part))
    return out


# Gebiete der Seite → deutsche Namen (wie serebii.POKOPIA_GEBIET; Blubbmeeria ist das Becken des Habitatdex)
GEBIET_DE = {"Withered Wasteland": "Welkwüstia", "Withered Wastelands": "Welkwüstia", "Bleak Beach": "Trübküstia",
             "Rocky Ridges": "Kargbergia", "Sparkling Skylands": "Glitzerwolkia", "Bubbly Basin": "Blubbmeeria",
             "All Areas": "Alle Gebiete", "All areas": "Alle Gebiete", "Event only": "Nur bei Events", "Event-only": "Nur bei Events"}


def pokopia_wuensche(wt):
    """0.99.52: Wünsche der Pokémon in Pokopia → [{"gebiet", "art" (Type), "titel" (Request), "von" (Requester), "aufgabe"
    (Objective), "rezept" (Recipe)}] in Seitenfolge; Zeilen ohne Titel fallen weg, derselbe Titel vom selben Pokémon zählt
    einmal."""
    out, gesehen = [], set()
    for head, teil in _abschnitte(wt):
        gebiet = "" if head.lower() in KEIN_GEBIET else head
        zeilen = [z for tab in re.findall(r"(?ms)^\{\|.*?^\|\}", teil) for z in _tabelle(tab)]
        if not zeilen:
            zeilen = _vorlagen_zeilen(teil)
        for z in zeilen:
            # 0.99.65: Aufgabe und Rezept mit den Farben des Spiels («Farbe|Wort»); Titel bleibt schlicht (Schlüssel der Marke)
            w = {f: clean(z.get(f, ""), hervor=f in ("aufgabe", "rezept"))[:300] for f in FELDER}
            w = {f: "" if v in LEER else v for f, v in w.items()}
            if not w["titel"] or (w["titel"], w["von"]) in gesehen:
                continue
            gesehen.add((w["titel"], w["von"]))
            out.append(dict(w, gebiet=gebiet[:60]))
    return out
