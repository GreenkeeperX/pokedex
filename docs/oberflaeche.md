# Oberfläche

Reines JavaScript ohne Build (`app/static/js/`). Die Ansicht steht in der Adresse: `#pokemon`, `#pokemon/<id>`
(`#pokemon/<id>/<platz>` für einen Team-Platz), `#team`, `#attacken`, `#typen`, `#items`, `#karte` (mit
`#karte/mg/<Karte>`, `#karte/gebiete/<Ort>`), `#fehlt`, `#fortschritt`, `#jagd`, `#tausch`, `#kette/<Form>/<Attacke>`, `#nuzlocke` (mit `#nuzlocke/<Lauf>`), `#sammeln`, `#vergleich/<A>/<B>`, `#initiative`, `#kampf`,
`#raids`, `#auftraege`, `#einstellungen`. Gewähltes Spiel, Filter, aufgeklappte Kästen und das aktuelle Team merkt sich
der Browser (`store`, `localStorage`); gespeicherte Teams und alle eigenen Daten liegen auf dem Server (user.db).

Aufbau: zuerst die Dateien, dann die Regeln für Gestaltung und Verhalten, die überall gelten, dann die Ansichten
je Reiter zum Nachschlagen.

## Dateien

`index.html` lädt die Teile als gewöhnliche Skripte der Reihe nach; sie teilen sich die globalen Namen.

| Datei | Inhalt |
|---|---|
| `basis.js` | Grundlagen: Zustand `S`, `store`, `api`, Hinweise (`hinweis`, `teil`, `ungespeichert`), Spielprofil (`PROFIL`), Bausteine (Karten, Netzdiagramm, Typwirkung), Tooltips, Kreuz- und sortierbare Tabellen |
| `zugang.js` | Gast-Modus (gemeinsamer Baustein mit den Geschwistern, `app/zugang.py`): Marke „Gast“, Meldung bei abgelehnten Änderungen, Kasten zum Einschalten und Freischalten |
| `qr.js` | QR-Codes als SVG (`Qr.svg`), ohne Bibliothek; gemeinsamer Baustein wie `zugang.js` |
| `bereich.js` | eigene Stände der Gäste (`app/bereich.py`): Zeile „Dein eigener Pokédex“ oder „Du siehst einen fremden Stand“, Frage bei der ersten Änderung, Kasten „Dein Pokédex“, Konten, Liste aller Stände für den Admin |
| `kopf.js` | Kopf, Reiter, Adresse (`route`), Spielwahl (`setGame`), Favoriten und Haken, `refreshMeta`, Filter |
| `liste.js` | Pokémon-Liste, Team-Leiste (`dock`), Speichern des Teams, Showdown-Export |
| `detail.js` | Detailseite (Werte, Effort Levels, Fangchance, Entwicklung, Attacken, Pokémon GO), Ei-Attacken-Kette, Raids, Aufträge, Forschung, Reiter Aktuell (GO) |
| `team.js` | Team, Gegner und Trainer, Attacken und Team für die Ligen (Pokémon GO), Nuzlocke |
| `karte.js` | Karten, Sammelobjekte, Fortschritt, Shiny-Jagd, Tauschliste, Was fehlt mir noch, Gebiete |
| `livingdex.js` | HOME-Unteransichten, Editionsauswahl und Regionaldex-Abdeckung |
| `items.js` | Items und Typtabelle |
| `kampf.js` | Vergleich, Initiative-Liste, Kampf (Champions), Schadensrechner |
| `pokopia.js` | Pokopia (Items: `items.js` mit `d.eigene`; Detailseite: `dorfDetail` in `detail.js` mit Habitaten und Bewohner-Angaben statt Fundorten, 0.99.54): Reiter Attacken mit den Attacken, die Ditto von Pokémon lernt (`dittoView`, Karten seit 0.99.53), Reiter Team als Dorf mit den Habitaten (`dorfView`) und den Bewohnern (`bewohnerView`) und den Challenges (`challengeView`, Marke Karte „challenge“) und den Wünschen (`wunschView`, Marke Karte „wunsch“; Umschalter `dorfSicht` im Speicher), Reiter Typen als Talente (`talentView`, aus `chartView`) |
| `einstellungen.js` | Einstellungen, Abgleich, Sicherung, Seite untersuchen, Verbindungstest |
| `meldeform.js` | Formular der Karte „Benachrichtigungen“ mit Maßen und Absenden; gemeinsamer Baustein aller Tools (0.99.117) |
| `melden.js` | Kasten „Benachrichtigungen“ der Einstellungen (`meldenBox`, `meldenKlicks`); was gemeldet wird |
| `start.js` | Klicks und Start (ruft als einziger Teil `refreshMeta()` beim Laden) |

Die Teile sind an Abschnittsgrenzen geschnitten; deshalb steht hier und da etwas nicht beim Reiter (die Merker der
Kreuztabellen am Ende von `team.js`, Raids und Aufträge in `detail.js`).

Regeln für die Dateien:

- Jede Datei beginnt mit `"use strict";`.
- Was beim Laden sofort läuft (nicht erst in einer Funktion), darf nur Namen aus derselben oder einer früheren Datei
  benutzen. Funktionen dürfen alles aufrufen, weil sie erst nach dem Laden laufen.
- Eine neue Datei kommt in `index.html` an ihren Platz. Der Server hängt jeder Adresse die Prüfsumme des Inhalts
  als Kennung an (`server.skripte`, `index_page`, `static_tag`; ab 0.99.95 ohne die Version, damit ein Update nur die geänderten
  Dateien neu lädt); mit dieser Adresse bleiben die Dateien unbegrenzt im Browser, der Server liest und packt jede Datei einmal. `Http.test_skripte_der_oberflaeche` prüft, dass
  jede Datei genau einmal geladen wird.
- Die Tests lesen die Teile zusammen (`tests.basis.oberflaeche_js`).

## Gestaltung

### Schriftgrößen (ab 0.99.89)

Logo 23 px, Kartenüberschriften 17 px, Grundschrift, Reiter und Suchfeld 15 px wie in VR-Navigator und eShop-Kompass. Darunter
behält der Pokédex seine eigenen, etwas größeren Verhältnisse: Zahlen in Tabellen (`td.c`) 14 px, übrige Tabellenzeilen und Typen
13,5 px, Spaltenköpfe 12,5 px. 0.99.88 hatte die halben Pixel auf ganze gezogen; das wirkte weniger stimmig und ist zurückgenommen
(Entscheidung 23.12.2026). Die Beschriftung des großen Basiswerte-Diagramms (`.radar text`, Vorschaukarte und Detailseite) bleibt
bei 11 px, die Zahlen am kleinen Diagramm der Listenkarten (`.radar text.sc`) bei 8,5 px.

### Farben

Farbtokens in `:root` (wie im VR-Navigator), dunkle Ansicht über `prefers-color-scheme` oder den Knopf oben rechts.

- Akzent: Nintendo-Rot (`--brand`).
- Knöpfe: Hell gefüllt (`button.primary`) ist nur der eine Knopf, für den ein Kasten, Formular oder Dialog da ist: „Aktualisieren“, „Speichern“,
  „Gast-Modus einschalten“, „Verstanden“. Höchstens einer je Kasten. Was dort nur selten gebraucht wird, etwa „Weiteres Gerät freischalten“, bleibt
  umrandet (Entscheidung 22.12.2026).
- Typen: feste Farbe je Typ (`.t1` bis `.t18`), Schrift weiß.
- Typwirkung: rot = schwach (dunkel bei ×4), grün = resistent (dunkel bei ×¼), dunkel = immun.
- Hinweise: blau = Info, gelb = Achtung, rot = Problem, grün = in Ordnung.
- Namen im Fließtext (0.99.66, erst bei den Beschreibungen der Pokopia-Items): Items Orange wie im Spiel (`--nm-item`, mit
  Hoverkarte), Pokémon Blauviolett (`--nm-pkmn`, Link mit Hoverkarte), vorgesehen Talente Pinkviolett (`--nm-talent`).
  Die Töne liegen zwischen den Hinweisfarben, damit ein Name nie wie ein Zustand aussieht; Kontrast mindestens 5:1.
  Der Server markiert (`abfragen.namen_hervor`: «P<Form>|Name», «I|Name»), die Oberfläche färbt. Seit 0.99.67 auch in
  Aufträgen und Missionen (`abfragen.namen_markierer`: alle deutschen Items und Pokémon; Felder `*_hl`, `namenHtml` in
  `basis.js`, Item-Hoverkarte über `data-tip-item` mit den Items des Spiels aus `/api/items`) und in den Texten der
  Kartenpunkte (Feld `th`, nur wo sich etwas ändert; `mgMd` färbt). 0.99.68: Rezepthinweise (`hinweis_hl`), Pokopia-Habitate
  und -Challenges sowie Dittos Attacken (`namen_markierer(con, pokopia=True)` mit den Items von Pokopia). 0.99.69: Endungen (Genitiv, Plural, auch mit Umlaut über
  `_umlautplurale`) gehören zur Marke, Items dann als «I|Grundform|Wort» (`NM_ITEM` in `basis.js`); alle Itembeschreibungen;
  die englischen Wünsche mit `namen_markierer(con, pokopia=True, englisch=True)` (Wort englisch, Hoverkarte deutsch) neben
  den Farben des Spiels. Schon markierte Stellen («…») bleiben unberührt.
- Basiswerte-Summe: Rot (um 200) bis Grün (um 680). Attackenwerte (Stärke, Genauigkeit, Wertung): Rot nach Grün.
  Preise farbig (`priceColor`).
- Hover-Karte und Hinweise: `--hcbg`/`--tipbg`, in der dunklen Ansicht etwas heller als die Karten. Auswahl (`--sel`)
  und Hover (`--hov`) nie dunkler als der Seitenhintergrund (Team-Plätze).
- Typ-Bubbles: gewählt = heller Rahmen mit Schein, ausgeschlossen = roter Rahmen und durchgestrichen (ohne Zeichen,
  gleiche Größe).
- Knopf „Filter“ der Pokémon-Liste (ab 0.99.86, wie in VR-Navigator und eShopKompass): Regler-Symbol, kein Pfeil (▾ hieße
  „Menü“), nie gefüllt; offen Rahmen und Symbol leicht rot (Markenfarbe). Offen stehen „Typ ist / stark gegen“, und/oder und
  Formen in der Suchzeile vor Sortierung, Knopf und „Zurücksetzen“, Typ-Bubbles darunter, dann Häkchen und Auswahlfelder in einer Zeile mit Treffern und Links (ab 0.99.87 wieder wie vor 0.99.86); zugeklappt bleiben
  Suche, Sortierung, Knopf und „Zurücksetzen“, die Trefferzeile mit ihren Links bleibt immer. Am Handy (bis 760 px) zu Beginn zu
  und Knopf und „Zurücksetzen“ vor den Feldern, am PC offen; eine abweichende Wahl merkt sich das Gerät (`px.pfold`). Die Zahl
  zählt die wirkenden Filter ohne Suche und Sortierung. Der Filter im Reiter Team bleibt ohne Knopf (er gehört zur Teamsuche).
- Knopf „Filter“ im Reiter Attacken (ab 0.99.90, gleiche Regeln): in der ersten Zeile Spiel, Suche, Knopf und „Zurücksetzen“;
  Typ-Knöpfe sowie Klasse, Häkchen und Auswahlfelder klappen weg, die Trefferzahl bleibt. Eigener Stand `px.mfold`; die Zahl
  zählt Typen, Klasse, Team, Vorrang, Kontakt, Generation, Stärke und „im Spiel erlernbar“, wenn es aus ist. Attacken in
  Pokémon GO und Dittos Attacken in Pokopia bleiben ohne Knopf (wenige Filter).
- „alle aufklappen“ und „alle zuklappen“ (ab 0.99.93, wie in VR-Navigator und eShopKompass): zwei Symbole, Pfeile auseinander
  und zueinander (`klappSymbole` in `kopf.js`, `.gfold`), keine Textlinks. `data-menge` nennt, was sie klappen (details oder
  Kästen mit `data-fold`); ein Symbol ist grau, wenn es nichts ändern würde (`klappSync`). Auf der Detailseite und im Reiter
  Team rechts in der Leiste oben für alle Kästen der Seite (`data-klapp`), im Living-Dex-Planer bei Editionen, Arten nach
  Generation und Durchgängen (eigener Klick `data-ld-alle`; „alle zuklappen“ schließt das Fach selbst, wenn darin nichts mehr
  offen ist), auf der Karte hinter „alle · keine“ für die Gruppen (`data-gfold`). Die Einstellungen behalten den Text
  „alle aufklappen · alle zuklappen“ wie die Geschwister.
- Marken: im Team grüner Rahmen (Häkchen grün nur im Team), festgesetzt (📌) grün, passt nicht zum Spiel gelb, Favorit
  gelber Stern, gefangen roter Pokéball, schillernd goldener Ball mit Glanz. Gegner: Karten mit rotem Rahmen.
- Hinterlegt (blau getönt): wo Verbesserungen vom Team abweichen; grün getönt: neu gegenüber dem Team.
- Typtabelle: festgehaltene Zeile und Spalte in Grau, dunkler als beim Hovern.
- „Spielwert“: Attackenwerte, die im gewählten Spiel anders sind als heute.

### Anordnung

- Maßstab ist ein Bildschirm mit 1366 × 768 Bildpunkten. Bis 600 px Breite einspaltig (Telefon). Keine Seite scrollt
  waagerecht, breite Tabellen scrollen in ihrem Kasten.
- Fester Tabellenkopf: Tabellen mit `thead` halten den Kopf beim senkrechten Scrollen im Scrollkasten fest.
  Auf breiten Bildschirmen bindet `.scroll.sticky` passende Tabellen unter der Kopfleiste an die Seite.
- Zentrierte Spalten mit `thc(…)` im Kopf und `td.c` in den Zellen: Zahlen, Typ und Klasse mittig, Text links.
- Klapp-Pfeile: ein CSS-Dreieck für jedes `details>summary` und `[data-fold]` (gleiche Größe und Farbe, dreht beim
  Öffnen), keine eigenen Pfeile je Kasten. Klapp-Titel einheitlich `--ink-hi`.
- Typwirkung (`defHtml`, `duelHtml`): eine Zeile je Multiplikator (`.er`), Faktor vorn, Typen dahinter; im Duell ↑ für
  austeilen und ↓ für einstecken.
- Netzdiagramm: 100 % je Wert = Höchstwert aller Pokémon und Formen ohne Mega und Gigadynamax (`meta.verteilung`);
  Ringe bei 25, 50 (gestrichelt) und 75 %, an den Ecken der Karten eine Skala von 0 bis 10.
- Marken sind SVG (`icon()`); auf den Karten der Liste stehen sie in einer Zeile unter dem Bild (`.acts`), anderswo
  hinter dem Namen (`marks`).
- PokéWiki-Links (`wikiLink`, `a.wl`): der Name selbst ist der Link, unterstrichen nur beim Hovern, kein Pfeil.

## Verhalten

### Allgemein

- Jede Karte ist ein echter Link (`#pokemon/<id>`); Mittelklick und „In neuem Tab öffnen“ gehen.
- Rückfragen nie mit `confirm()` oder `prompt()`, sondern `await ask(titel, text, knopf, gefährlich)` und
  `await askText(…)`.
- Laden: Beim Wechsel der Ansicht (`VIEW`) steht sofort „Lädt …“; dauert es länger als 120 ms, zeigt `body.busy` oben
  einen Balken. Eine überholte Ansicht schreibt nichts mehr über die neue.
- Kopfzeile (`#stick`) und Team-Leiste: nach gut 300 px abwärts gleiten sie weg (`.hid`, die Leiste klappt mit `.fold`
  auf ihre Kopfzeile zu), 40 px aufwärts holt sie zurück. Ziehen klappt die Leiste auf.
- Titel: führt zur Liste und lädt Spieldaten, Favoriten und Typtabelle neu.
- Regeln je Spiel kommen aus dem Spielprofil (`PROFIL()`, in `/api/meta` je Spiel unter `profil`; Felder in
  `docs/spiele.md`), nie aus einem Vergleich mit der Kennung (Test `Spiele`). Helfer: `GEN()`, `noAbil()`
  (`faehigkeiten`), `TERA()` (`tera`, Tera-Typ je Platz über `#terasel`), `RAIDS()` (`raids`, Reiter Raids),
  `REQ_GAME()` (`auftraege`, Reiter Aufträge), `BATTLE()` (`kampf`), `LA()` (`werte` „el“: Effort Levels),
  `STATS_OK()` (`werte` dv, ev oder av).

### Hover und Tooltips

- Karten zeigen nach kurzer Pause eine Hover-Karte neben sich (rechts, sonst links, sonst darunter), nie darüber.
  Hinweise (`data-tip`) erscheinen unter dem Ziel; ist das Ziel breiter als der Hinweis (etwa eine ganze Zeile), unter dem
  Mauszeiger (`place(…, mausX)`, seit 0.99.16).
- Hover-Karte für alles mit `data-hc="<id>"` (und `.mon`). Was nur in dieser Ansicht zählt, steht unter dem Wertediagramm:
  `data-hc-info` als Text (Zeilen mit `\n`) oder `data-hc-html` als schon maskiertes HTML. Beispiele: HOME-Boxen (Platz,
  Stand im Spiel, wo du es sonst hast, was ein Klick tut), Bilder im Living-Dex-Planer (Editionen mit Weg). Ein Element mit
  Hover-Karte trägt kein `data-tip`, sonst erscheint nur der Hinweis. Mit `data-hc-kompakt` (Planer) steht der Zusatz statt
  der Typwirkung neben dem Diagramm; dasselbe gilt, wenn eine Karte sonst nicht ins Fenster passt (sonst `#hc.eng`:
  höchstens Fensterhöhe). `data-hc-shiny` und die Shiny-Ansichten der Liste zeigen das schillernde Bild.
- Suchfelder mit eigenem × (`.sfeld` mit `.sx`), weil nicht jeder Browser eines zeigt. Seit 0.99.52 hüllt `suchX` (basis.js,
  MutationObserver) jedes `input[type="search"]` ohne Hülle selbst ein; `data-ohne-x` nimmt ein Feld aus.
- Editionen stehen als Name in ihrer Farbe (`livingDexEdName(e)`, für Spielnamen `livingDexSpielFarbig(name)`, Klasse
  `.edname`), nirgends mit Farbpunkt davor (Entscheidung 08.12.2026). Die Farbe ist mit der Textfarbe gemischt (`color-mix`,
  60 %, im immer dunklen Tooltip mit dessen Schrift), sonst wären viele Editionsfarben im dunklen Modus kaum lesbar.
  Schwestereditionen stehen als „Rot / Blau“, jede in ihrer Farbe; auf der HOME-Detailseite hat jedes Spiel eine eigene Zeile.
  Die Farben stehen in `extra/editionscover.json`; geprüft für den dunklen Modus (Kontrast ab 4,2, Editionen einer
  Generation unterscheidbar, Schwestereditionen deutlich).
- Detailseite: ein Kasten mit Klasse `links2` steht links unter der Hauptkarte (die rechte Spalte reicht über beide Reihen).
- `data-tip-type`: Typ-Hinweise rechnet die Oberfläche aus der Typtabelle des Spiels.
- Rechenwege (Schaden, Werte, Effort Levels, Fangchance) liegen als HTML in `TIPM`; das Element trägt nur
  `data-tip-calc="n"` (`tipRef(html)`), gebaut von `partsTip`, `dmgTip`, `catchTip` und `speedTip`. Lange Listen
  (Initiative) tragen statt dessen `data-tip-speed` und rechnen den Tooltip erst beim Hovern.
- Das Alter von Daten steht, wenn überhaupt, knapp am Ende eines passenden Tooltips, nicht als eigene Spalte.

### Tabellen

- Sortierbar (`table.sort`, Kopf mit `data-sort`): sortiert nach `data-s` der Zellen, sonst nach dem Text. Text erst
  aufsteigend, Zahlen erst absteigend, zweiter Klick umgekehrt, dritter Klick wieder wie geladen.
- Fadenkreuz (`crossTable(table, pin, onChange, marks)`): Tabellen mit `data-r` an Zeilen, `data-c` an Zellen und
  `data-pr`/`data-pc` an den Köpfen; Hover `.hl`, festgehalten `.fix`. Sortierbare und nicht sortierbare Köpfe bekommen
  ein kleines ▯ (`.pinc`) vor dem Titel, das die Spalte festhält, ohne zu sortieren. Zellen mit `data-pr` (etwa der Name
  in der Attacken-Liste) und Zellen ohne `data-c` (Wirkung, Beschreibung) markieren nur die Zeile. Mit `marks=false`
  ohne Markierungszeichen (Typtabellen). Genutzt von Typtabelle, Typwirkung je Mitglied, „Gegen Gegner“, Attacken und
  Items. Zeilenköpfe (`th[data-pr]`) und Spaltenköpfe mit `data-pc` bekommen ihr Zeichen von `crossTable`.

### Einklappen und Merken

- `<h2 data-fold="…">` klappt die Box zu, `<div class="fsec"><h3 data-fold="…">` nur den Abschnitt; der Zustand steht
  unter `zu:<Schlüssel>` (`applyFolds` über einen MutationObserver auf `#main`).
- Kästen, die beim Aufklappen erst laden (Speicherplatz, Werte, Effort Levels, Showdown-Text, Raids), merken ihren
  Zustand je Kasten (`diskOpen`, `stOpen`, `elOpen`, `elTeamOpen`, `sdOpen`, `raidOpen`, `combosOpen`, `ttOpen` und
  ähnliche).

### Marken und Team-Leiste

- Marken: im Team, gefangen (`/api/gefangen`), Favorit. Der Pokéball wechselt bei jedem Klick: nicht gefangen, gefangen,
  schillernd (`/api/schillernd`, `ball()`), wieder nicht gefangen. `redrawMarks()` zeichnet sie überall neu, ohne die
  Seite aufzubauen. α (`alphaBtn`, `/api/alpha`): bündig über dem Pokéball, nur für mögliche Alphas des Spiels; setzt
  auch gefangen.
- Karten der Liste: unter dem Bild eine Zeile (`acts`) mit Team-Häkchen, Stern und Pokéball; gesetzte Marken sind immer
  zu sehen, die übrigen Knöpfe beim Hovern, alles an derselben Stelle. Ins Team geht es über das Häkchen, bei vollem
  Team mit der Wahl, wen es ersetzt (`favswap`). `favStar(id)`: Stern an Team-Karten und Vorschlägen.
- Favoriten je Spiel (`/api/favoriten`): ☆ auf Karten und der Detailseite; ein Klick auf einen leeren Platz bietet sie
  zur Wahl an.
- Team-Leiste (`#dock`): Karten und Vorschläge lassen sich auf einen Platz ziehen, Plätze untereinander tauschen. Auf
  der Karte ist sie beim Betreten zugeklappt (`MAPFOLD`), die gemerkte Einstellung bleibt.

### Fehler und Hinweise

Leitsatz: lieber melden als raten. Ein Fehler darf nicht aussehen wie „keine Daten“.

- `api()` wirft bei jeder Antwort, die nicht 2xx ist, und bei einer Antwort 200, die sich nicht als JSON lesen lässt.
  Der Fehler trägt `status`; 404 heißt „gibt es hier nicht“ und ist kein Fehler.
- Darüber steht `#aktionen` (`drawAktionen`, seit 0.90.0): laufende Events aus `meta.aktionen` (Server:
  `abfragen.laufende_aktionen`, gepflegte Sonderwege und Eventraids vom PokéPortal), nur für Editionen, die im
  Living-Dex-Planer gewählt sind (`livingDexWahl`), und nur bis zum Ende. „×“ blendet ein Event aus (`aktionenWeg`, nur
  Schlüssel laufender Events); ein neues Event erscheint wieder.
- Über der Ansicht steht `#hinweise` (`hinweis`, `drawNotes`): eine Zeile je Ursache, gleiche zählen hoch, ein Wechsel
  der Ansicht räumt ab (`route`), das Kreuz blendet aus.
- Beim Laden eines Teils: `.catch(teil("Was fehlt", Ersatzwert))`. Die Ansicht zeichnet mit dem Ersatzwert weiter und
  nennt den Teil. Beim Speichern: `.catch(ungespeichert(zurück))` nimmt die Anzeige zurück und sagt es.
- Antwortet der Server, konnte aber einen Teil nicht lesen, trägt die Antwort die Kopfzeile `X-Pokedex-Fehler`
  (`[[Stelle, Art], …]`, höchstens fünf). `api()` sammelt sie in einer Zeile mit Verweis auf Einstellungen, Fehler.
- Was nirgends abgefangen wird (`unhandledrejection`), erscheint ebenfalls als Hinweis.
- Stellen, die ihren Fehler schon selbst anzeigen (Speicherplatz, Verbindungstest, Sicherung einlesen, `alert` beim
  Ziehen), bleiben, wie sie sind: kein zweiter Hinweis.

### Stand, Version und Neuigkeiten

- Während eines Abgleichs fragt die Kopfzeile alle 5 Sekunden `/api/stand` ab (`syncPoll`; Version, `has_data`, der
  Lauf in wenigen Feldern). Meldet der Server das Ende, verschwindet „Abgleich läuft“ sofort; danach lädt die Seite
  einmal `/api/meta`. Andere Zeitgeber für den Stand gibt es nicht, außer dem Protokoll in den Einstellungen.
- Die Seite merkt sich die Version beim Laden (`LOADED_VER`); meldet der Server später eine andere, lädt sie neu.
- Die Version steht rechts neben dem Ansicht-Knopf; ein Klick zeigt alle Versionen (`NEUIGKEITEN` in `app/sources.py`,
  geholt bei Bedarf über `/api/neuigkeiten`). Nach einem Update erscheint einmal ein Hinweis mit dem Eintrag der
  Version; der Browser merkt sich die gesehene Version (`px.version`). Beim ersten Besuch gibt es keinen Hinweis.

## Ansichten

### Liste

- Karten mit Bild, Mini-Netz und Marken (`monCard`, dritter Parameter `extra`: eine eigene Zeile). Hover-Karte
  (`glanceHtml`): Angriff (bester eigener Typ je Ziel), Verteidigung (beide Typen), „gut einzusetzen gegen“ (trifft ×2
  oder mehr, steckt höchstens ×½ ein); lädt fehlende Pokémon einmal nach (`HCLOAD`).
- Typ-Duell (`duel()` in JS und `abfragen.duel`): austeilen = bester eigener Typ gegen den Zieltyp, einstecken =
  Zieltyp gegen beide eigenen Typen. Klar stark: ×2 und höchstens ×½; stark: ×2 und ×1; schwer: ×2 einstecken und
  höchstens ×1 austeilen. Der Filter „stark gegen“ nutzt dieselbe Rechnung („klar“ = nur Stufe 2).
- Filter „Gebiet“ (`areaSelect`) nur bei Spielen mit Gebieten (`/api/meta`, `spiele[].gebiete`), ohne Massenauftreten.

### Detailseite

- `.dgrid` mit zwei Spalten (links Stammdaten, rechts der Rest gestapelt), am Telefon eine. Generation 1: Spezial
  statt Sp.-Angriff/Sp.-Verteidigung; `werte_alt` sagt, dass es die Werte von damals sind.
- Texte: `dexTextHtml` (Pokédex-Eintrag des Spiels, bei zwei Editionen beide), `fromHtml` (Marke „aus <Spiel>“, wenn
  der Text aus einem anderen Spiel stammt, sonst die Quelle, wenn es nicht die PokéAPI ist).
- Fundorte (`encHtml`): mit Daten aus PKHeX (`fundquelle`) Gebiet, Stellen mit Level (ab sechs Stellen gekürzt, alle
  im Hinweis), Art, Level und Alpha-Level; Spalten nur, wo ein Eintrag Daten hat; sonst die Tabelle der PokéAPI.
- Entwicklung: `evoHtml` (Raster, ein Ast je Zeile).
- Fangchance (`catchHtml`, in Legenden: Arceus `catchHtmlLA`): eigene Karte unter der Entwicklung, offen, solange das
  Pokémon nicht als gefangen markiert ist; ohne kritischen Fang und Boni, in Generation 1 und 2 und den Legenden-Spielen
  nur als Richtung (`fang_grob`). Dazu `wissenHtml` (gepflegtes Spielwissen) und `partnerHtml` (Partner-Techniken,
  Geheime Techniken in Let's Go).
- Werte `statBox` (`#stbox`, wenn `STATS_OK()`): `/api/werte`, Team-Platz `ivs`, `evs`, `ev_ziel`, `wesen` (bis
  Generation 2 `dvs`, `exp`, `exp_ziel`; Let's Go `avs`, `av_ziel`; Champions `sp`, `sp_ziel`), ohne Team `statBox.tmp`.
- Effort Levels `elBox` (`#elbox`, wenn `LA()`): `/api/effort`, Team-Platz `el`, `el_ziel`, `wesen`; ohne Team ein
  Zwischenstand nur für die Seite (`elBox.tmp`). Diagramm `elChart` (Balken und Netz aus `teile`), Rechenweg
  `elTipHtml`.
- Ei-Attacken-Kette (`chainView`, `#kette/<Form>/<Attacke>`, `/api/eikette`): „Ei ›“ in der Spalte „Weg“ der
  Attacken öffnet sie. Antworttext als Hinweis, darunter die Kette als Karten (`.kette`, `.kglied`, Pfeil `.kpfeil` mit
  Ei-Gruppe; Gefangene mit `.hast`), andere Anfänge derselben Länge als `.tk`.
- Mehr Details (`moreHtml`, `detail.mehr`): eingeklappt; Eier und EVs nur, wo das Spielprofil sie kennt.
- Formen zum Ansehen (`optikHtml`, `detail.optik`): eingeklappt unter den getragenen Items, nur bei Pokémon mit mehreren
  Formen gleicher Werte; die Standardform zuerst.
- Extras (`extrasHtml`, `detail.extras`): Knöpfe nur für schon geladene Dateien; `/shiny/<id>`, `/anim/<id>`,
  `/rufe/<id>`.
- Attacken: `moveMarks` setzt Marken für Lehrer und Beherrschung nach den Wegen; `setsHtml` zeigt die bewährten Sets
  (`sets`, `sets_gen` aus `/api/pokemon/<id>/attacken`), grau, was nicht in der Lernliste steht. „Übernehmen“ nimmt
  `vorschlag` (die vier lernbaren mit der höchsten Wertung, Status zuletzt). Eigene Auswahl: im Team in `details`,
  sonst je Spiel und Pokémon im Browser.
- Forschungsaufgaben (`researchHtml`, Legenden: Arceus, Punkte als Rechen-Tooltip), Aufträge (`requestsHtml`), Raids
  (`raidHtml`), in Colosseum/XD Crypto-Pokémon (`cryptoHtml`).
- Detailseite eines Team-Platzes: `#formsel` tauscht die Form des Platzes.
- „Zurück“ (`backLink`) führt in die Ansicht, aus der man kam.

### Team

- Mitglieder je Platz (`ids` und parallel `details` mit Level, Attacken, Item, Fähigkeit, Wesen, Tera-Typ, Werten);
  dasselbe Pokémon darf mehrfach hinein. Neue Mitglieder bekommen die Standard-Attacken (wie im Spiel die letzten vier
  Level-Attacken bis zum Level, ohne Level die ersten vier).
- Ein gespeichertes Team ändert sich auf dem Server erst mit „Speichern“ (`POST /api/teams`); bis dahin steht „nicht
  gespeichert“ in der Leiste (`dirty`), „Verwerfen“ lädt den Serverstand.
- Showdown-Text (`#sdbox`): `sdExport` und `sdImport` (ersetzt das Team nach Rückfrage); `slotExtra` zeigt Item,
  Fähigkeit, Wesen und Tera-Typ aus `plaetze` der Bewertung.
- Bewertung mit Tera-Hinweis (`ev.tera`); Effort Levels des Teams `elTeam` (`#elteam`, `/api/effort/team`, wenn `LA()`).
- Kampfspiel (0.99.111): „nur aus deiner Sammlung“, die Vorschläge und `caughtBox` zählen mit, was in HOME gefangen und hier spielbar ist (`aus_home` vom
  Server, Zeichen `HOMECHIP`). Der Filter im Reiter Pokémon bleibt bei den Marken des Spiels, weil von dort übertragen wird.
- Gegner und Trainer als Gegner; Schadensrechner `calcBox` im Reiter Team (`#calcbox`, `calcT`, Gegner aus `S.foes`,
  Team, Favoriten des Spiels `favs` oder eigene, Level beider Seiten), eigene Gegner `calcFoes:<Spiel>`; Ansicht
  „Übersicht“ über `/api/schaden/uebersicht` (`.dmgx`). Statusstufen (`stufenBox`, 0.99.113): gespeichert je Seite (`stufen`: `ich`, `er`), geschickt je
  Rolle (`a` greift an, `v` verteidigt; bei „Gegner greifen an“ vertauscht). Balken `.dbar` (kleinster Wurf kräftig, größter blass).

### Typen

- Typtabelle des Spiels; Typfilter je Tabelle (`typeFilter`: `chartPick` Zeilen der Typtabelle, `combosPick`
  Kombinationen mit allen gewählten Typen, `ttPick<d|a>` Spalten der Team-Tabellen); Zählspalten farbig (`cntTd`,
  `DEFC`, `ATTC`).
- „Mein Team“ (`chartTeam`): nur die Typen des Teams als Zeilen, dazu `teamTypeHtml` (Verteidigung und Angriff je
  Mitglied, einklappbar).
- Typkombinationen (`combosHtml`, unter der Typtabelle, aufklappbar, nicht bei „Mein Team“): Sicht `combosSicht` als
  Verteidiger (Faktoren multipliziert) oder Angreifer (bester der beiden Typen), sortierbar, Zeilen und Spalten
  markierbar (`CPIN`).

### Items

- `itemsView` (`#items`): Daten aus `/api/items?spiel=…` (mit ETag wie alle Leselisten, siehe `docs/abrufe.md`); Suche, Tasche und Art filtern im Browser, Bilder laden erst
  beim Scrollen. Spalten je Tasche (`COLS`): KP, AP, EP und Statusprobleme bei Medizin und Beeren (`itemFx`, aus
  Kurztext und Beschreibung des Spiels), Fangfaktor und Bedingung bei Bällen (`BALL`; in Legenden: Arceus die Tabelle
  des Servers, `hisui_baelle` aus `/api/meta`, gelesen von `ballHisui`), die Attacke des Spiels bei Maschinen.
- Bilder unter `itembild/<Nummer>`; unfertige Einträge (`unfertig`) nur mit dem Schalter. In Legenden: Arceus
  Rezepte mit Haken (in `gefunden` unter Karte `rezept`).

### Karte

- Große Karte (`mgView`, `#karte/mg/<Karte>`, `/api/mapgenie`, Kacheln `/mgkachel/<Spiel>/<Karte>/<z>/<x>/<y>`): eigene
  Kachelanzeige (Web-Mercator), gebrochener Zoom (Kachelstufe `tz()`, Kacheln per CSS skaliert), Regler `#mgz`, Mausrad
  in halben Stufen. Nur Kacheln innerhalb von `bounds`; `#mgwarn` erklärt fehlende Kacheln (`kacheln` in der Antwort).
  Kachelebene `.mgtiles`; beim Zoomen bleibt das alte Bild in `.mgold`, bis alle neuen Kacheln da sind; `.mgload` zählt
  offene Kacheln, danach lädt der Browser Nachbarn und die Stufen ±1 vor. `#mgstock` zeigt den Vorrat. Bildebenen nur im
  sichtbaren Bereich.
- Einstieg je Karte in `MGSTART` (Zahl: Stufen näher als „ganze Karte im Bild“; als Liste mit der Mitte in Anteilen von
  links und von oben; Schlüssel `spiel/karte`, `/karte`, Spiel), erste Karte in `MGFIRST`, Karten nur für ein Spiel in
  `MG_EDITION`.
- Punkte aus einer Datenbank (`d.punkte` aus `mapgenie.merge`): `t` "mg" (Ort von Map Genie, vielleicht mit `o` und
  `drin` aus den Spieldaten), "ob" (nur Spieldaten), "sp" (Spawnpunkt); Kategorien mit `art` zeigen das Symbol der
  Einzelkarten. Punkte bringen `pk`/`it` mit (Bilder in der Seitenleiste). Beschreibungen über `mgMd` (Markdown,
  Feldnamen deutsch über `MGWORDS`, Werte über `MGVALS`).
- Ebenen: Gruppen in der Seitenleiste `.mgside` (Details oben fest, Ebenen darunter), offene Gruppen in `mgOpen`,
  sichtbare Ebenen je Karte in `mgEbenen3:<Spiel>/<Karte>`; am Anfang nur Orte, Schnellreise und Lager, zusammen
  höchstens 150 Punkte (`mgStartHide`). Suche auch in ausgeblendeten Ebenen; „Gehe zu“ und `#karte/mg/<Karte>/<Ort>`
  springen zu einem Ort, `#karte/mg/<Karte>/k:<Kategorie>` zeigt nur diese Ebene.
- Gefunden: Rechtsklick (`/api/gefunden`, ausblenden mit `mapGotHide`); Schlüssel von Map Genie, alte Marken am eigenen
  Symbol gelten mit (`isGot`).
- Übersicht mit Bildern (`#mgheat`, `heatCells`): Raster fest auf der Karte je ganzer Zoomstufe; wer im Elternfeld
  gezeigt wurde, bleibt im Teilfeld. Auf der Gesamtkarte „Häufig auf dieser Karte“.
- Karten der Quelle „ironmon“ wandelt `mgConvert` beim ersten Öffnen in Kacheln um (Stufe für Stufe halb so groß, je
  bis 60 Kacheln als Base64 an `/api/kacheln/umwandeln`), Meldung mit Fortschritt in `#mgwarn`.
- Einzelkarten von Legenden: Arceus (`mapView`, `#karte/<Karte>/<Form>`, `/api/karte/<Karte>`): Welt 2048 px =
  Spielkoordinate × 2; Kacheln `karten/<Karte>/<z>-<x>-<y>.png` (Zoom 0–2), Punkte behalten ihre Größe (`--inv`). Mit
  Form werden ihre Punkte gelb hervorgehoben und die Ansicht passt sich ihnen an. Symbole (`.mobj`, Zeichen in `MOBJ`)
  sind Ebenen in Gruppen (`MGROUPS`, gemerkt in `mapHide`, „alle“ und „keine“). Filter Tageszeit und Wetter (`mapZeit`,
  `mapWetter`; Anteil je Bedingung `c`, Tageszeit × 9 + Wetter), Punkte ohne Pokémon unter der Bedingung sind blass.
  Übersicht `mapHeat` (Felder zu 64 Spieleinheiten, je Feld bis zu drei Pokémon) mit den häufigsten Pokémon des Gebiets
  und dem Vergleich aller Gebiete. Ziehen beginnt überall (ab 4 px, danach zählt kein Klick); der Ausschnitt bleibt beim
  Filtern (`MAPPOS`); die Daten bleiben im Browser (`MAPCACHE`). Jubeldorf (`jubilifevillage`) hat statt Kacheln ein
  Bild (`bild.png`).
- Gebiete (`areasView`, `#karte/gebiete/<Ort>`, `/api/gebiete`): links die Orte mit „noch nicht gefangen / alle“, rechts
  das Bildergitter nach Methode; Spiele ohne Karte landen unter „Karte“ direkt hier. Ort je Spiel gemerkt
  (`gebiet:<Spiel>`), Filter `gebietFehlend`.
- Auswahl mit Bildern (`.pick`): Knopf, darunter Suche und Liste aus echten Links; Enter nimmt den ersten Treffer.

### Nuzlocke

- `nuzView` (`#nuzlocke/<Lauf>`, `/api/nuzlocke?spiel=…&lauf=…`): Kopf mit Lauf-Auswahl und „Neuer Lauf“; Name und
  Stand des Laufs, Hinweise des Servers (`.note.warn`), Levelgrenze, „Regeln“ und „Bosse“ eingeklappt (offen gemerkt in
  `nuzRegeln`, `nuzBosse`). Team, Box und Friedhof als Karten (`.nzk`, über der Grenze `.ueber`), darunter die Gebiete
  (`table.nzg`): ohne Begegnung eine Auswahl der Pokémon des Gebiets (gesperrte mit Grund, nicht wählbar), sonst
  Spitzname, Level und Status. „Von Hand“: Gebiet frei, erste Begegnung, Shiny oder Geschenk, Pokémon über
  `autocomplete`. Jede Änderung schickt die ganze Ansicht zurück (`nuzRender`); bei einem Fehler zeichnet sie die alte.
- Soul-Link („Neuer Soul-Link“): Namen der beiden Spieler im Kopf, in den Gebieten eine Spalte je Spieler, Team, Box und
  Friedhof je Spieler eine Zeile (`.nzsp`), an jeder Karte der Partner (⛓). Die Regel „Typen“ steht nur hier.

### HOME-Boxen

- `homeView` (Reiter HOME, `#home`, `/api/home?spiel=…&modus=…&shiny=1`): seit 0.91.0 die Boxen des oben gewählten Spiels
  (Titel „Boxen: <Spiel>“, Nummer im Spiel; mit Pokémon HOME, `in_home`, die Boxen in HOME). Kopf mit Auswahl „Arten“ oder „mit Formen“, Shiny,
  „nur Boxen mit Lücken“ (gemerkt in `homeModus`, `homeShiny`, `homeLuecken`) und „Wo gehört … hin?“ (`#hq`, Treffer mit
  `.hp.such` und Box, Reihe, Spalte in `#hwo`). Darunter die Boxen (`.hboxen`, je Box `.hbox` mit 6 Spalten in `.hgrid`;
  volle Box `.voll`). Ein Platz (`.hp`) ist blass, solange er fehlt, mit gestricheltem Rand (`.woanders`), wenn ein Spiel
  ihn hat (auch HOME); der Tooltip nennt die Spiele, Legende in `.hlegende`. Marken im gewählten Spiel (`/api/gefangen`,
  mit Shiny `/api/schillernd`, eine Liste von ids in einem Aufruf, `homeMarken`): Klick, mit der Maus Ziehen über mehrere
  Plätze (gespeichert beim Loslassen; bei Berührung scrollt Ziehen), je Box „alle an/aus“ (`[data-hbox]`) und „Alle
  gestrichelten übernehmen“ (`[data-handerswo]`, `anderswo` vom Server, mit Rückfrage). Die letzte Sammelaktion merkt
  sich `HOMEV.zurueck` für „Rückgängig“ (`[data-hzurueck]`, nur im selben Spiel und Shiny-Stand; nimmt das Entfernen von
  „gefangen“ zurück, nicht ein dabei mit entferntes „schillernd“). Danach zeichnet die Ansicht neu; bei einem Fehler
  zeichnet sie den alten Stand. Fragliche Formen stehen eingeklappt darunter.
  Seit 0.93.0 „Übertragen“ (`.hxfer`, Ziel `#hxto` und „hier behalten“ `#hxkeep`, gemerkt wie im Pokémon-Reiter in
  `xferTo`, `xferKeep`) über `/api/uebertragen`. Seit 0.95.0 mit eigener Auswahl: `[data-hxmodus]` schaltet
  `HOMEV.xmodus`, dann wählen Klick und Ziehen Plätze (`HOMEV.xsel`, `.hp.xon`, nur markierte) statt Marken zu setzen; je
  Box `[data-hxbox]`, `[data-hxalle]` „Alle markierten“, `[data-hxkeine]`, `[data-hxgo]` überträgt. Die Auswahl gilt für ein
  Spiel, eine Ansicht und den Shiny-Stand. Übertragen werden die markierten Formen (`marken` je Platz, bei Arten alle
  Formen der Art). Mit Shiny zeigen die Plätze schillernde Bilder (`img(id, cls, art, shiny)`, Rückfall auf das normale).
  `homeUebertragen` merkt sich für „Rückgängig“, was im Ziel neu war, und die schillernden Marken im Spiel.
  Seit 0.96.0 ist „Rückgängig“ ein Verlauf (`HOMEV.verlauf`, höchstens 30 Schritte bis zum Neuladen, Knopf
  `[data-hzurueck]`, seit 0.99.20 rechts in der Zeile mit dem Stand der Boxen): jeder Klick, jedes Ziehen, „alle an/aus“ (mit Rückfrage, im Auswahlmodus
  ausgeblendet), „Alle gestrichelten übernehmen“ und jedes Übertragen. Ein Schritt merkt sich (`homeStand`), welche der
  betroffenen Formen schillernd oder Alpha waren (sie fallen mit „gefangen“ weg) und welche „schillernd“ neu gefangen
  setzte. Im Auswahlmodus wählt Ziehen den Bereich vom ersten bis zum aktuellen Platz.
  Seit 0.99.110 Punkt „spielbar in Champions“ (`.hp.kampf`, `kampf` je Platz, Zahlen in `kampfspiel`; Schalter `[data-hkampf]`, gemerkt in
  `homeKampf`, anfangs an). Ohne Weg über HOME ins Kampfspiel und in dessen eigenen Boxen fehlen Punkt und Schalter.
- `livingDexView` (`#home/planer`, `GET /api/livingdex`): Editionen nach Generation, lokaler Besitzstatus, optionale
  DLCs, Artenliste mit Statusfilter und Sortierung. „Solo-Erhalt je Edition“ zeigt positive Belege für Fänge,
  Spielgeschenke, mehrere Starter-Durchläufe, reguläre Raids und unterstützte Entwicklungs- und Zuchtwege.
  Ein Klick auf den Status öffnet die Belege auch auf dem Smartphone. Auswahl, DLC, Besitz und Auswertung
  stehen in `localStorage`.
  Der HOME-Reiter merkt sich die letzte Unteransicht. [Datenvertrag und Quellen](livingdex.md).

### Fortschritt, Shiny-Jagd, Tauschliste, Was fehlt mir noch und Sammelobjekte

- Seit 0.94.0 tragen Fortschritt, Was fehlt mir noch, Tauschliste, Sammelobjekte, Shiny-Jagd und Nuzlocke oben dieselbe
  Leiste `unterseiten(aktiv)` (`kopf.js`, Liste `UNTERSEITEN`): links „← Herkunft“, rechts alle Unterseiten. `HERKUNFT` ist
  die Adresse, von der man in die Gruppe kam (`herkunftMerken` in `route`; Wechsel innerhalb der Gruppe, eine Detailseite
  und Neuladen ändern sie nicht; im Tab gemerkt in `sessionStorage` `px.herkunft`). `reiterVon` markiert ihren Reiter.
  Die Detailseite (`backLink`) kennt die Unterseiten als Ziel für „Zurück“.
- `tradeView` (`#tausch`, `/api/tausch?spiel=…&edition=…`): Edition wie in „Was fehlt mir noch“ (`edition:<Spiel>`),
  links „Suche“ mit den Gruppen als aufklappbare Kästen (`details.sub`, „ohne Weg“ zu), rechts „Biete“ und die Liste
  zum Kopieren (`text` vom Server, Knopf mit `copyText`). Kacheln `.tk` (grüner Rahmen: gefangen oder Vorstufe da).

- `huntView` (`#jagd`, `/api/jagd?spiel=…`): Suche für eine neue Jagd (`autocomplete`), darunter je laufende Jagd eine
  Karte (`huntCard`) mit Methode, Optionen und Schillerpin (nur, wo das Spiel einen hat), großer Taste (`.jplus`), Taste
  −, Zählerstand, Notiz und „Gefunden“; darunter die gefundenen mit „Weiter“. Quote und „bis jetzt“ rechnet der Server;
  die Oberfläche zeigt nach jedem Zählen die Antwort von `/api/jagd/zaehlen` (die Zahl selbst sofort, bei einem Fehler
  zurück). Leertaste oder + zählt die oberste Jagd, − nimmt zurück (nicht in Eingabefeldern). `#jagd/neu/<Form>` (Knopf
  auf der Detailseite, nicht im Kampfspiel) legt eine Jagd mit der ersten Methode an.

- `progressView` (`#fortschritt`, `/api/fortschritt?spiel=…`): oben das gewählte Spiel (Auswahl `.gamesel` wie im Kopf),
  darunter zwei Tabellen nach Generation und nach Typ, dann alle Spiele mit HOME zuerst. Jede Zeile mit Balken
  (`.pbar`) und Anteil (`anteil`, abgerundet); eine Zeile nach Generation oder Typ springt zu `#fehlt/gen/<N>` oder
  `#fehlt/typ/<Typ>`, eine Zeile der Spiele wählt das Spiel (`setGame`).
- `missingView` (`#fehlt`, `/api/fehlt?spiel=…&edition=…`): Standard-Karten (`monCard` mit `extra`), Gruppen nach `weg`
  in der Reihenfolge von `WEG` (wie `abfragen.WAYS`), darunter der Weg als Marke, alle Wege im Hinweis. Knöpfe `#fseg`
  filtern, Edition je Spiel im Browser (`edition:<Spiel>`). Aus dem Fortschritt nur eine Generation oder ein Typ
  (`#fehlt/gen/3`, `#fehlt/typ/10`, Knopf „nur … ×“ zeigt wieder alle). In HOME gibt es nur den Weg „Übertragen“. Der Pokéball auf einer Karte (`.fmon .gball`,
  `data-act="caught"`) macht sie
  blass; aus der Liste fällt sie erst beim nächsten Öffnen.
- Sammelobjekte (`collectView`, `#sammeln`, `/api/sammeln?spiel=…`): Tabelle mit Balken (`.cbar`) und Links auf die
  Karte mit nur dieser Ebene.

### Vergleich, Initiative und Kampf

- Vergleich (`compareView`, `#vergleich/<A>/<B>`, „-“ = leer): zwei Suchfelder mit Schnellwahl (gemerkte `cmpMerk`,
  bis 8, und Favoriten), Artwork und Netz wie die Hover-Karte, Werte mit Unterschied, „Kurz gesagt“ (Initiative Lv 50,
  bester Eigentyp-Faktor, physisch/speziell, Schwächen), Verteidigung je Angriffstyp, Fähigkeiten, Attacken (nur A,
  beide, nur B).
- Initiative-Liste (`speedView`, `#initiative`): Spalten minimal, neutral, maximal, maximal mit Wesen; Team-Zeilen
  (`tr.mine`) mit eigenem Wert an ihrer Stelle; in Legenden: Arceus mit `laStat` und `EL_FAKTOR`. Einstellungen in
  `speed`.
- Kampf (`battleView`, `#kampf`, wenn `BATTLE()`): Der Reiter „Karte“ heißt „Kampf“, `#karte` leitet dorthin, aus
  „gefangen“ wird „im Kader“ (ohne Schillernd, ohne Fangchance). Umschalter Einzel/Doppel (`EINZEL()`,
  `kampfart`, ohne Wahl Einzel): Bewertung aus `/api/team/einzel` oder `/api/team/doppel`, `calcBox`
  (Schadensrechner, `/api/schaden`, Einstellungen in `calc`, Gegner aus Smogon, Team oder eigene; Vorgabe `vert` = `set`, häufigstes Set,
  bis zur ersten eigenen Wahl (`sets`); „Gegner greifen an“ über `/api/schaden/gegen`), `logBox`
  (Kampftagebuch, `/api/kampftagebuch`, Gegner `LOGPICK`, eingesetzt `LOGTEAM`, Filter `logAlle` und `logSaison`; `regelProbe`: taugt die Wertung der Teamvorschau), `regelBox` (Regelwerk und
  Saison, `/api/regelwerk`), `vorschauBox` (Auswahlhilfe, `/api/team/auswahl`; wählt `LOGPICK`, „übernehmen“ setzt `LOGTEAM`, beide in `kampfwahl`), `usageBox` (Tabelle aus `/api/smogon` mit `art`, Anzahl `usageN`),
  „Gefahr für“ und „Antwort“ über die Typtabelle (mit Set: Typen seiner Form), „Top 6 als Gegner“ setzt `S.foes`.

### Raids und Aufträge

- Raids (`raidsView`, `#raids/<Sterne>`, wenn `RAIDS()`, Reiter neben der Karte): `/api/raids`, Konter und Gefahr aus
  dem Team.
- Aufträge (`requestsView`, `#auftraege`, wenn `REQ_GAME()`): Suche, Offen/Alle/Erledigt, Haken `reqdone` (`toggleReq`,
  `/api/gefunden` mit Karte `auftrag`), 📍 springt zum Ort auf der Karte.

### Einstellungen

- Reihenfolge ab 0.99.78 in allen drei Tools gleich, eine Spalte: Status, Zu erledigen, (Eigenes des Tools,) Abgleich, Sicherung,
  Benachrichtigungen (0.99.102), Gast-Modus, hier zuletzt „Seite untersuchen“. `foldBoxes` macht aus jedem Kasten ein `details.fold` mit Leiste oben (`.jump`, Zahlen für
  Status, Zu erledigen und Abgleich, „alle aufklappen“, „alle zuklappen“). Grau im Kopf (`.kinfo`) steht das Wichtigste, auch zugeklappt.
  Von Haus aus zu sind Status, Benachrichtigungen, Gast-Modus und Seite untersuchen (`EINST_ZU`); gemerkt wird nur die Abweichung (`einstKlappen`).
  Sprünge gehen über `einstZeige(id)`: öffnet jede Klappe darum und rechnet die Höhe der Leiste ein. Zeiten mit `deTime` (deutsch, Zeit des Browsers), Protokollzeilen mit `logLocal`.
- Zustand als Marke `.badge` (ok grün, warn, bad rot, still grau) hinter der Überschrift, in allen drei Tools gleich:
  Status („alles in Ordnung“, „n Hinweise“, „n Probleme“), Zu erledigen („n offen“), Abgleich („alles ok“, „n Quellen
  mit Problem“, „mit Fehlern“ …, dahinter „Stand … · nächster …“), Gast-Modus („an“). Speicherplatz überall „… belegt,
  … frei“, eine Nachkommastelle, „von …“ nur in der Klappe Speicherplatz. Kartenüberschrift 17 px, Klappteil 15 px,
  Angaben daneben 13 px. Tabellen sind so breit wie ihr Inhalt. (0.99.84, `marke`)
- Status (`statusBox`, `/api/statuskarte`): ganz oben, anfangs zu.
  Eingeklappt der Gesamtstatus als `.badge`, die Gründe und der Speicherplatz (`platzText`: belegt laut letzter Zählung und frei). Aufgeklappt die Gründe als Hinweise, eine Tabelle `.kv` (Version, letzter und
  nächster Abgleich, letzte Sicherung, Wiederherstellungstest mit „jetzt prüfen“ (`wtest`, `/api/wiederherstellung`, danach neu
  gezeichnet), Datenbanken, Arbeitsspeicher), darunter der Speicherplatz (`#diskd`, Teile erst beim Aufklappen) und der Leistungstest
  `details.sub#leistungd` mit „Leistung messen“ (`leistung`, `/api/leistung` mit dem gewählten Spiel, während eines Abgleichs gesperrt) und
  dem jüngsten Ergebnis (Wege mit erster und wiederholter Zeit und Größe, Rechenzeit, Speicher, Laden, Speichern).
  Quellen, Ruhezeiten und Fehler stehen nur beim Abgleich, Namen der Quellen deutsch aus `QUELLEN_DE`. Was welche Stufe ergibt, rechnet der Server
  (`docs/abrufe.md`, „Statuskarte“).
- Zu erledigen: nur, wenn etwas offen ist: „Anpassung nötig“ (Hinweise des Wächters) und „Abweichungen der Quellen“, beide zu. Schon
  Entschiedenes steht beim Abgleich („Entschiedene Abweichungen“, mit „zurück“).
- Knapper Speicherplatz (`S.meta.platz_knapp`, unter 2 GB frei): Zeile in `#hinweise` über jeder Ansicht mit „Belegung ansehen“;
  weggeklickt bleibt sie es bis zum Neuladen.
- Abgleich: oben der Zeitplan (Abstand in Tagen und feste Uhrzeit, `uhrLocal`/`uhrUtc` rechnen zwischen Ortszeit und der
  Weltzeit des Servers um; darüber der nächste Lauf), dann `details.sub` (Quellen mit farbigen Zählern `.badge`,
  Verbindungstest mit Fortschrittsbalken, Protokoll); „kopieren“ und „herunterladen“ stehen im Kopf (`.slinks`), Knöpfe
  dort klappen nicht. Ein laufender Verbindungstest wird beim Öffnen wieder aufgenommen.
- Gast-Modus: Der Kasten „Gast-Modus“ (`Zugang.kasten`) schaltet ein und aus, listet die Geräte und zeigt den Kurzcode;
  „entfernen“ und „ausschalten“ verlangen einen zweiten Klick. Gäste (`Zugang.gast()`) bekommen statt der Einstellungen
  `gastEinstellungen` (ab 0.99.79 dieselben klappbaren Karten: Dein Pokédex, Ansicht, Gerät freischalten und Version und
  Quellen, die beiden letzten anfangs zu; keine Sprungleiste). Die Marke „Gast“ öffnet „Gerät freischalten“; die übrigen Wege beantwortet der Server ihnen mit 403.
  Eine abgelehnte Änderung trägt `gast` am Fehler: `api` zeigt die Meldung, `ungespeichert` nimmt nur die Anzeige zurück,
  ohne Hinweis über der Ansicht. Anzeigen, die ein Gast nicht ändern darf, bleiben sichtbar (Marken, Zähler).
- Gast-Ansicht (ab 0.99.92, Baustein Stand 9): Am freigeschalteten Gerät steht hinter der Version der runde Knopf mit dem Auge
  (`#zg-ansicht`, so groß wie der Knopf für hell und dunkel). Eingeschaltet wird er zur Marke „Gast“ mit dem Auge davor (am Handy
  ohne, damit die Kopfzeile so breit ist wie beim Gast); ein Klick beendet sie. `Zugang.gast()` ist dann wahr, und der Server
  antwortet wie einem Gast (`probe` im Stand). Nur zwei Zusätze sieht ein echter Gast nicht: die Meldung beim Einschalten und
  „Gast-Ansicht beenden“ unter „Gerät freischalten“.
- Knöpfe der Kopfzeile (ab 0.99.94, in allen drei Tools gleich): Version, Auge oder „Gast“, hell und dunkel. Zwischen
  allen 10 px (`gap` von `header.top`, keine eigenen Ränder an den Knöpfen), auch am Handy.
- Eigene Stände der Gäste (`bereich.js`, 0.99.74): Unter der Kopfzeile steht für Gäste immer, wessen Stand zu sehen ist
  (`.stz`: fremd gelb, eigen grün). Lehnt der Server eine Änderung am Spielstand ab, trägt die Antwort `bereich`, und `api`
  ruft `Bereich.frage`: „Möchtest du einen eigenen Pokédex anfangen?“ mit einem Feld für den Namen
  (0.99.85: jeder eigene Pokédex ist ein Konto; ist der Name vergeben, fragt sie noch einmal). Bei Ja legt der Server ihn an, der Klick gilt gleich
  mit, wenn er etwas hinzufügt (`uebernehmen`), und die Seite lädt neu; das Versprechen der ersten Anfrage bleibt so lange offen.
  Bei „Nur weiter ansehen“ fragt derselbe Tab nicht noch einmal, dann genügt die kurze Meldung.
- Links mit Code (0.99.75): `#freischalten=…` schaltet ein Gerät frei, `#konto=…` öffnet ein Konto. `Zugang.ausLink` liest den
  Code beim Laden der Datei und nimmt ihn aus der Adresszeile; beide fragen nach, bevor sie etwas tun. `Zugang.teilen` zeigt
  Code, QR-Code und Link; unter `localhost` nur den Code, denn der Link führte am anderen Gerät ins Leere.
- Gemeinsame Geräteliste (0.99.80, Baustein Stand 4): Der Kasten führt zur Seite `/anmelden`
  (`app/anmelden.html`, eigenes kleines Aussehen, in allen Tools gleich): Übersicht der Adressen, „Überall anmelden“, Rückfrage bei
  einer neuen Adresse. Gäste sehen unter „Gerät freischalten“ den Knopf „In einem anderen Tool schon freigeschaltet“.
  Seit 0.99.81 (Stand 5) steht darin je Tool eine Zeile mit „an“ oder „aus“ und einem Knopf; „ausschalten“ fragt mit einem zweiten Klick
  nach. Darunter eingeklappt „Wie ging das noch mal?“ (`.zg-hilfe`): kurze Anleitung zum Nachschlagen. Ändert sich ein Ablauf, dort mitpflegen.
- „Konten“ (`Bereich.verwaltung`, bis 0.99.84 „Stände für Gäste“): Zahl und Obergrenze in der Überschrift, bei belegten Plätzen ein
  Hinweis (`.note.warn`); Gäste lesen dann „Alle Plätze … belegt“ statt „Eigenen anfangen“. Je Konto ein Block `.b-st` mit einer Zeile Angaben und den Knöpfen darunter, damit
  auch in der halben Breite und am Handy alle zu sehen sind. Darunter eingeklappt „Sicherungen der Konten“ (0.99.77): je Konto eine
  Auswahl der Sicherungen und „zurückholen“, gelöschte Konten mit dem Zusatz „gelöscht“.
- Sicherung: `/api/export` lädt herunter, `/api/restore` ersetzt alle eigenen Daten (vorher `vor-einlesen-…` in
  `sicherung/`); Spieldaten als ZIP unter `/api/spieldaten`. Speicherplatz (`diskBox`): `/api/speicher` erst beim
  Aufklappen von `#diskd` (anfangs zu); Balken je Teil im Verhältnis zum Ganzen. Der Server zählt höchstens einmal
  zugleich (0.99.50); wer währenddessen fragt, etwa beim Neuladen der Einstellungen alle vier Sekunden während eines
  Abgleichs, wartet auf dieselbe Zählung. Beim Neuzeichnen während eines Abgleichs merkt sich die Seite offene Kästen,
  Scrollstand und Protokollstand (`einstZustand`, `einstZurueck`, 0.99.51).
- Benachrichtigungen (`meldenBox`, `/api/melden`): Marke „an“, „kommen nicht an“ (letzter Versand gescheitert) oder grau „aus“. „Was gemeldet wird“ hat einen Haken je Art
  (`MELDEN_ARTEN`, auf dem Server `melden.ARTEN`), klickbar nur auf Kästchen und Text. Speichern schickt die Zeitzone des Browsers mit (Nachtruhe). Mit gemeinsamer Geräteliste (`gemeinsam`) gibt es den Haken
  „Eigene Adresse und eigenes Token“ (`eigen`), und „Token löschen“, ein Haken, nennt „für alle Tools“. Aufbau und Maße stehen in `meldeform.js`, nicht in `style.css`: vier Felder in einer Reihe, bei wenig Platz zwei und zwei, am Handy untereinander. Das gespeicherte Token liefert der Server nie zurück, nur ob es eines gibt. Lehnt der Server
  etwas ab, steht der Grund neben den Knöpfen (`.mf-err`), das Ergebnis unter dem Formular (`#meldmsg`). Regeln: `docs/benachrichtigungen.md`.
- Fehler: die Liste des Servers (`/api/fehler`), eingeklappt, mit Anzahl; „leeren“ ruft `/api/fehler/leeren`.
- „Zu erledigen“: „Auftrag kopieren“ (`/api/aufgabe`), „Antwort einlesen“ mit Vorschau (`/api/antwort`, erst mit `dry`),
  „herunterladen“ als CSV.
- Seite untersuchen: Lesezeichen, das Seiten, deren Karten erst im Browser laden, als Datei liest.
