# Roadmap

Was geplant ist, was offen ist und was entschieden wurde. Was sich je Version geändert hat, steht nur in `NEUIGKEITEN`
(`app/sources.py`, in der Oberfläche ein Klick auf die Version) und in Git (Commits und Pull Requests). Die frühere
ausführliche Versionsgeschichte bis 0.64.0, mit den Begründungen für entfernten Code, ist in Git nachlesbar:
`git show cf028e7:ROADMAP.md`.

Leitsätze (Arbeitsauftrag vom 13.11.2026): Richtig vor neu. Lieber melden als raten. Regeln je Spiel zentral und
nachvollziehbar halten. Nutzen belegen. Nutzerdaten haben Vorrang vor jeder technischen Vereinfachung.

## Als Nächstes

In dieser Reihenfolge, nach dem Arbeitsauftrag vom 13.11.2026. Abschnitte 1 bis 4 (Rechenlogik, Betrieb, Tests,
Spielprofil, Aufteilen der großen Dateien, Aufräumen), die Statuskarte (0.66.0), der monatliche
Wiederherstellungstest (0.67.0), der Leistungstest auf Klick (0.68.0), der Fortschritt auf einen Blick (0.69.0),
der Shiny-Jagd-Zähler (0.70.0), die Tauschliste (0.71.0), die Ei-Attacken-Kette (0.72.0) und Nuzlocke mit
Soul-Link (0.73.0, 0.74.0) sind erledigt.

1. **Messung auf dem Heimserver auswerten.** Dort einmal die Karten des meistgenutzten Spiels öffnen, dann in der
   Statuskarte „messen“ (der Test öffnet selbst keine Karten, weil das Zusammenführen den Kartencache schreibt). Danach
   anhand von Arbeitsspeicher und Antwortzeiten entscheiden, ob der Speicher der Karten verkleinert werden soll
   (Python-Objekte, fertige und gepackte Antworten); ohne Messung keine Optimierung.
2. **Pokopia-Reiter** (Kurzkonzept, Entscheidung 08.12.2026: Namen und Reihenfolge der Reiter bleiben, damit nichts
   verrutscht). Gebaut wird in dieser Reihenfolge, je Schritt eine Version: Filter im Pokémon-Reiter (0.99.39 erledigt),
   „Attacken“ mit Dittos Attacken (0.99.40 erledigt), „Items“
   mit den Pokopia-Items (Serebii: Gruppen, Bild, Herkunft; 0.99.41 erledigt), „Team“ als Dorf (Bewohner, Lebensräume mit Marke
   „gebaut“, Anfragen; Habitate 0.99.43, Bewohner 0.99.45, PokéLife-Challenges 0.99.48 und Wünsche der Pokémon 0.99.52
   erledigt; die Wünsche nur englisch von Bulbapedia, weil keine deutsche Quelle sie als Liste führt. Offen: ob der Leser
   den echten Wikitext trifft (nach dem ersten Abgleich auf dem Server prüfen, Protokoll und Verbindungstest nennen die Zahl)), „Typen“ als Übersicht der Spezialitäten (0.99.47 erledigt)
   (Talente; deutsche Namen seit 0.99.45). Offen: ob Shinys über Events kommen, welche Gerichte welche Attacke Dittos verstärken.
   Englisch ist sonst noch: in den Rezepten von Legenden: Arceus Personen und Orte ohne belegten deutschen Namen (Anvin, Mai,
   Melli, Taeko, Tuli, Craftworks, Läden; das PokéWiki hat für sie keine Seite), Texte der Kartenpunkte (Map Genie u. a.),
   Eventnamen in GO (ScrapedDuck; Aufgaben und Event-Arten seit 0.99.61 deutsch); das PokéWiki hätte zum Teil deutsche Seiten.
3. **Funktionen**, in dieser Reihenfolge:
   1. Export aus PKHeX übernehmen (Entscheidung 19.11.2026, statt eines eigenen Spielstandlesers): den „Box Data Report“
      als CSV einlesen und daraus Gefangenes markieren, mit Vorschau und Bestätigung. Wartet auf einen Beispielexport:
      Welche Spalten der Bericht hat und ob Arten als Name oder Nummer stehen, ist öffentlich nicht beschrieben.

## Living-Dex-Planer im HOME-Reiter

Arten je Generation lassen sich für eine einzelne Edition unabhängig von der Planerauswahl prüfen.
Fehlende Regionaldex- und DLC-Daten bleiben in der Auswertung sichtbar.

Der Planer vergleicht Regionaldexe und belegte Erhaltswege nach Einzeleditionen. Dateninventar, Quellen und offene
Kompatibilitätsfragen stehen in [Living-Dex-Planer](docs/livingdex.md).
Für eine vollständige Artenmatrix fehlen unter anderem verbleibende Sonderbedingungen bei
Spielfiguren und getrennte Nachweise für Wiederveröffentlichungen (etwa Kristall auf der Virtual Console).

Geplant nach dem Review vom 07.12.2026, in dieser Reihenfolge:
1. Raids in Schwert/Schild: Event-Raids (Wild Area News) unter der Option „Events“. Die festen Nester sind vollständig
   (Abgleich 08.12.2026 mit dem PKHeX Raid Plugin: alle 346 Arten der Naturzone und alle Arten der DLC-Nester gezählt;
   Schwert zählt 372 Arten im Grundspiel, die frühere Erwartung „rund 520“ beruhte auf einer falschen Annahme).
2. Hinweis auf das Ende von Pokémon Bank bei aktivem 3DS-Bestand. (Fehlende Arten sind seit 0.99.5 getrennt in „in anderen
   Editionen“ und „in keiner Edition belegt“; mit allen Editionen bis Generation 8 bleiben nur Event-Arten wie Mew.)
3. Erwartungszahlen je Edition als Test; Planstand zusätzlich in user.db statt nur im Browser.

Offen: Pokémon GO zählt veröffentlichte Arten, nicht die gerade erhältlichen; Wildfänge in GO hat keine Quelle.

Pokémon GO als Spiel (Entscheidung 07.12.2026: eigener Eintrag in der Spielauswahl mit angepassten Reitern, wie Champions).
Schritt 1 (Pokédex, Detailseite, Typen, Reiter „Aktuell“) und Schritt 2 (Reiter Attacken, Ligen auf der Detailseite,
Team für die Ligen mit den Ranglisten von PvPoke) sind umgesetzt. Offen:
- Items und Fangen in GO (Bälle, Beeren, Wurf) erst nach einem Kurzkonzept; bis dahin zeigt „Items“ die Hauptreihe,
- Werte von Crypto-Pokémon im Kampf (Angriff ×1,2, Verteidigung ×0,83) und Level 51 mit Kumpel-Bonus,
- Team für die Ligen nur aus der Sammlung (HOME-Boxen für GO), Cups außer den drei offenen Ligen.

| Phase | Stand und Abnahme |
|---|---|
| 1 · P0 · Bestand und Quellen | GitHub-CI, lokale Basis, Tabellen, IDs und Grenzen geprüft. Form- und patchbezogene Einzelnachweise für Erhalt, Lagerung und Transfer stehen aus. |
| 2 · P0 · Einzeleditionen, Cover, DLC | Editionen getrennt wählbar, DLC je Basis, Cover-Abgleich und lokaler Namensfallback. Patchdaten bleiben offen. |
| 3 · P0 · HOME und lesende API | Unteransicht und Katalog umgesetzt. Boxen bleiben bedienbar, die Auswahl bleibt im Browser, die Sammlung bleibt unverändert. |
| 4 · P0 · Artenabdeckung | Vereinigung, Generationen, sortierbare Artenliste, fehlende Dex-Daten und positiver Schwesterversionsvergleich umgesetzt. Offen bleibt eine vollständige Per-Edition-Matrix mit belastbaren Ausschlüssen und formgenauer Überschneidung. |
| 5 · P0 · Formen, Erhalt und Shinys | Editionsgenaue Fänge, ausgewählte Spielgeschenke und einfache Level-Entwicklungen zählen solo. Belegte Starter sind über mehrere Durchläufe erreichbar; Durchgänge je Edition mit Plan (Entscheidung 07.12.2026: Starter plus gepflegte, belegte Wahlen). Seit 0.99.2 mit allen belegten Wahlen der Bulbapedia-Liste, Formwahlen und „ab wann abgeben“; die früher offenen Wahlen sind am 08.12.2026 geklärt (`docs/livingdex.md`). Offen sind vollständige Basis-/DLC-Daten je Edition, weitere Entwicklungsbedingungen und Ei-Kombinationen, Item-Tausch zwischen Spielständen und weitere Eventquellen, lagerbare Formen und Normal-/Shiny-Ziele mit belegten Sperren. |
| 6 · P1 · Persönliche Sammlung | Marken je Form und Spiel lesend verfügbar. Einzeln erfasste Exemplare mit aktuellem Spielstand, Geschlecht, Farbe, Level und geprüften Zielen werden im Browserplan gespeichert. Eine automatische Inventarübernahme und Herkunftshistorie bleiben offen. |
| 7 · P1 · Grenznutzen und Kombinationssuche | Kombinationen für Solo-Erhalt, Basisspiele und DLC, Plattformfilter und Restarten verfügbar. Weitere Kaufziele für Formen, Preise und Transfernutzen bleiben offen. |
| 8 · P1 · Kapazität und Max-Flow | Zuordnung und Engpässe für freie Plätze und Reserven je Spielstand verfügbar. Eine optionale HOME-Herkunft aus Pokémon GO sowie automatisch belegte Kapazitäten und Freischaltungen je Spiel stehen aus. Ungeklärte Kanten getrennt auswerten. |
| 9 · P1 · Boxen- und Transferplan | Bestätigte Einzelwege über HOME und bekannte Sperren verfügbar. Weitere Herkunfts-, Port- und Dienstregeln belegen. Optional die Zuweisung nach Transferaufwand verbessern. Markenübernahme separat mit Vorschau und Bestätigung entwerfen. |
| 10 · P1 · Champions | Vier Besuchsnachweise aus Z-A verfügbar. Die Formen im Spiel kommen seit 0.99.103 aus den Daten von Showdown. Eigene Regeln für Attacken, Fähigkeiten und Statusprobleme stehen in `extra/champions_regeln.json`. Offen: welche Formen aus HOME zu Besuch kommen dürfen. Regelwerke und Saisons stehen seit 0.99.108 in `extra/regelwerke.json`. |
| 11 · P2 · Preise und Coupons | Manuelle Preisstände, fällige Kosten und Coupon-Berechtigung nachvollziehbar auswerten. Unbekannte Preise ausdrücklich ausweisen. |
| 12 · Optional · eShop-Kompass | Lose Schnittstelle. Der Planer funktioniert eigenständig. |

## Danach: Backlog

Erwünscht, aber erst nach den Funktionen oben und dann neu zu ordnen.

- **Erweiterter Schadensrechner**, einfache Bedienung bleibt Standard: Felder, Schilde und
  Schadensreduktionen, Doppelkämpfe mit mehreren Beteiligten; nur, was es im Spiel gibt, nichts doppelt. Dazu
  Fähigkeiten mit Bedingung und Attacken, deren Stärke von den Statusstufen abhängt (Kraftvorrat, Überheblichkeit, Strafattacke). Moveset-Vorschläge
  werten Body Press und Schmarotzer noch mit dem eigenen Angriff.
- **Kompetitive Sets und Nutzungsstatistiken**, nicht nur Smogon: Nutzung, redaktionelle Empfehlung und veröffentlichte
  Beispielteams getrennt; nach dem Abgleich offline; Qualität und Aktualität prüfen.
- **Ereignisse und Geheimgeschenke**: Verteilungen je Spiel mit Zeitraum, Belohnung, abgeholt, verpasst, laufend;
  Quellen und Lizenzen vorher prüfen.
- **Nuzlocke, weitere Varianten**: etwa Wonderlocke oder Monotype; nicht auf eine Variante
  festgelegt.

## Offene Befunde

Gefunden und nicht behoben; in Klammern die Version, in der der Befund aufgenommen wurde.

- Die Entwicklungsreihe auf der Detailseite zeigt die heutigen Typen, die Kopfzeile die der gewählten Generation
  (0.59.0).
- „Was fehlt mir noch“: Ist keine Stufe einer Reihe im Spiel zu bekommen, verweisen die Wege im Kreis („Ei von X“, „aus Y
  entwickeln“) (0.59.0).
- `importer.NEEDED` nennt `time_of_day_prose`; die Datei gibt es bei der PokéAPI nicht mehr (404). Wirkt nur ohne
  Dateiliste und dann als ein gemeldeter Fehler (0.59.0).
- `blocked_target` prüft die Adresse vor dem Verbinden; löst ein Name zwischen Prüfung und Verbindung anders auf (DNS
  Rebinding), greift die Prüfung nicht. Abhilfe wäre, auf die geprüfte Adresse zu verbinden (0.59.0).
- Die Tests melden `ResourceWarning` (nicht geschlossene Dateien in zwei Tests, nicht geschlossene Datenbanken in den
  Kartentests) (0.59.0).
- Die Mini-Datenbank der Tests enthält nur, was aus PokéAPI, Showdown und `extra/` kommt; Raids, Aufträge, Spawnpunkte
  und Karten sind dort leer, ihre Antworten haben im Vertrag keine Form (0.59.0).
- Die engen `except` (`OSError`, `TypeError`, `ValueError` bei Eingaben und Dateien, rund 75 Stellen) sind nicht
  durchgesehen (0.58.1).
- Die Stelle im Fehlerhinweis ist der Name der Funktion (`shiny_locks`), kein deutscher Begriff (0.58.1).
- Der Browser-Selbsttest lieferte in der CI einmal in 180 Sekunden kein Ergebnis; der zweite Lauf ohne Änderung war
  grün. Bei einer Zeitüberschreitung meldet der Test nur die Ausgabe von Chrome, nicht den letzten Schritt der Seite;
  das sollte er nachholen (0.64.0).
- Formeln, die so umgesetzt, aber nicht belegt sind (Legenden: Z-A und Mega-Dimension wie die Hauptreihe, Fangtabelle
  für Pokopia, Federball): `docs/formeln.md`, Abschnitte „Offen“.
- Shiny-Quoten ohne Beleg: Pokéradar unter Kette 40, Schwert/Schild „Besiegte derselben Art“ (gelten die Zusatzwürfe
  nur bei funkelnden Pokémon?), DexNav, Legenden: Z-A über die Grundquote hinaus (`docs/formeln.md`, „Schillernde
  Pokémon“). Wer eine Quelle findet, ergänzt `extra/shiny_quoten.json` und einen Vergleichswert in den Tests `Jagd`
  (0.70.0).
- Tauschliste: Die Fundorte von Karmesin/Purpur und einigen anderen Spielen nennen keine Editionen; Exklusive lassen
  sich dort nicht erkennen und stehen meist unter „Ohne Weg in den Daten“. Auch in X/Y fehlen einzelne bekannte
  Exklusive, weil ihre Fundorte in den Daten in beiden Editionen stehen (0.71.0).
- Ei-Attacken-Kette: sucht nur in den Arten des Spiel-Dex; Arten aus HOME oder anderen Spielen und die Weitergabe im
  Pokémon-Hort stehen nicht in der Kette (`docs/formeln.md`, „Ei-Attacken“, 0.72.0).
- HOME-Boxen: 30 Plätze je Box sind nicht mit einer Quelle belegt; ob HOME Herrscher-Formen, Partner-Pikachu und -Evoli,
  die verschmolzenen Formen von Necrozma und Coronospa, Ogerpons Masken und die Kerne von Meteno als eigene Form lagert,
  ist offen. Diese Formen stehen getrennt und zählen nicht. Formen, die nur anders aussehen (Vivillon, Alcremie), kennt
  der Pokédex nicht (`docs/formeln.md`, „HOME-Boxen“, 0.75.0).

## Zu entscheiden

- **Federball in Legenden: Arceus:** Grundwert 0,5 oder 1 (`docs/formeln.md`). Bis zur Entscheidung gilt 1.
- **Ruhe je Server statt je Quelle auch im Abgleich:** Heute fragt eine zweite Quelle am selben Server weiter, wenn die
  erste gesperrt wurde. Der Verbindungstest ruht schon je Server.
- **Verpasster Termin:** Heute holt der Abgleich einen verpassten Termin (Server aus) am selben Tag nach; alternativ in
  der nächsten Nacht.

## Ältere Wünsche und offene Punkte

Gesammelt aus den Abschnitten der früheren ROADMAP bis 0.56.2 (vor dem Arbeitsauftrag). Erledigtes ist weggelassen, der
Rest ist nicht einzeln gegen den Code geprüft. Vor der Umsetzung prüfen, ob der Punkt noch gilt und noch gewünscht ist.
In Klammern die Version, in der er zuletzt als offen genannt war.

Karten:

- Let's Go: Punkte von IGN (die Abfrage der Punkte antwortet nicht) (0.56.2).
- Eine bessere Karte für Strahlender Diamant/Leuchtende Perle (0.56.2).
- Größere Alola-Inselbilder (Bulbapedia, 650 bis 750 px) mit anderem Ausschnitt; bräuchten eine Ausrichtung (0.56.0).
- Freie englische Sätze in Kartentexten (0.43.0); deutsche Kartentexte für Legenden: Z-A und Karmesin/Purpur (0.40.0).
- Aufträge 95 bis 122 von Legenden: Arceus auf der Karte; BisaFans nennt den Ort ohne Koordinaten (0.40.0).
- Eigene Punkte mit Map Genie auch in anderen Spielen zusammenführen, sobald es eigene Punkte gibt (0.24.0); die Punkte
  für Gelb aus pokemoncompletion und Map Genie zusammenführen (0.28.0).
- Bewertung je Kartenquelle (Auflösung, Zoom, Abdeckung, Punkte) und Wahl der Grundkarte; Leser für PokéTools (0.29.0);
  RankedBoost für weitere Spiele (0.40.0).

Fundorte und Sammlung:

- Safari-Zone: Fangen folgt dort eigenen Regeln, bisher gibt es nur die Fundorte (0.56.2).
- „Was fehlt mir noch“: Editionsexklusive in Spielen nur mit PKHeX-Daten (Karmesin/Purpur, Strahlender
  Diamant/Leuchtende Perle); Raid-Nester von Schwert/Schild als Weg (0.54.0).
- Fundorte von Schwert/Schild aus Serebii (0.40.0); in Karmesin/Purpur Tageszeit, Wetter, Massenauftreten und feste
  Pokémon aus PKHeX (0.5.0).
- Deutsche Ortsnamen für Colosseum und XD (0.22.0).
- Formen-Galerie für Pokémon wie Burmy und Shellos (0.13.0).
- PokéWiki-Leser: Edelhorden, getragene Items weiterer Spiele (0.5.0).

Werte, Kampf und Attacken:

- Die Wertung der Attacken auf der Detailseite kennt Fähigkeiten, die Typ oder Stärke ändern, noch nicht; der Schadensrechner schon (0.99.106).
- Let's Go: Freundschafts-Bonus der Werte (bis × 1,1), heute nicht eingerechnet (0.32.0).
- Legenden: Arceus: Kraft- und Tempostil im Schadensrechner (0.32.0).
- Legenden: Z-A: Plus-Attacken (0.30.0). Pokopia: deutsche Namen der Spezialitäten (0.30.0).
- Effort Levels: Anfangsstufe aus eingegebenen DVs; `effort.start_level` rechnet sie, die Oberfläche fragt sie nicht ab
  (0.25.0).
- Bonbons und Minzen (0.27.0).
- Tutor-Attacken der Erweiterungen von Schwert/Schild und Karmesin/Purpur aus PKHeX (0.15.0).
- Fähigkeiten, die im Kampf zählen (Einschüchterung, Wetter, Typ-Verstärker, Immunitäten), knapp in der Teambewertung
  (0.5.0).
- Aus dem Quellenprotokoll vom 11.11.2026: Werte-Spanne Level 50 und 100, Moveset-Suche, Abdeckungs-Prüfer, Vergleich
  bis vier Pokémon (0.18.0).

Items und Sonstiges:

- Wirkung auch für Beeren und getragene Items; Fundorte der Items; Bilder in besserer Auflösung; Beschreibungen für
  Items, die es nur in PKHeX gibt (0.5.0).
- Links auf die Gebietsseiten im PokéWiki statt eigener Bilder, wo Bildrechte es verlangen (0.5.0).
- Als App auf dem Handy installierbar (PWA) (0.1.0).

## Entscheidungen, die weiter gelten

- **Schriftgrößen** (23.12.2026): Der Pokédex behält seine eigenen Größenverhältnisse, auch halbe Pixel (13,5 px Tabellen und Typen,
  12,5 px Spaltenköpfe); 0.99.88 hatte sie auf ganze gezogen und ist zurückgenommen. Nur die Diagramm-Beschriftung wurde größer (11 px).
- **Eine Datenbank** (11.11.2026): Alle Quellen werden zu einem Bestand zusammengeführt, keine Ebenen nach Herkunft.
  Ziel ist die Nutzung ohne Netz nach dem Abgleich: Karten, Kacheln und Kartenpunkte liegen im Datenordner.
- **Widersprechen sich Quellen** (11.11.2026): Spieldaten gehen vor Wikis; PokéAPI gegen Showdown landet unter „Zu
  erledigen“. Eine Mehrheit zählt erst ab drei unabhängigen Quellen.
- **Teambewertung mit Basiswerten** (11.11.2026): Sie vergleicht Pokémon untereinander; Effort Levels und ähnliche
  Werte ändern daran wenig.
- **Quellenzuordnung bleibt bei der Quelle** (19.11.2026): Welche Seite einer Quelle zu welchem Spiel gehört (Map Genie,
  PokéWiki, PKHeX, Serebii und andere), steht beim Leser der Quelle, nicht im Spielprofil; die Einstiegswerte der Karten
  (`MGSTART`, `MG_EDITION`) stehen in `karte.js`.
- **Kein eigener Spielstandleser** (19.11.2026): Spielstände liest der User mit PKHeX; der Pokédex übernimmt dessen
  Export. Machbarkeit je Spiel: Switch-Spiele nur mit eigener Firmware exportierbar, auf der Switch 2 gar nicht, ihr Format
  verschlüsselt und frei fast nur im Quelltext von PKHeX (GPL-3.0) beschrieben.
- **Reddit ist keine Quelle** (12.11.2026): keine strukturierten Daten.
- **Kartenbilder nie im Repository**, nur im Datenordner.
- **Benachrichtigungen** (28.12.2026, ersetzt „keine ntfy-Meldungen“): Störungen gehen über einen eigenen ntfy-Server aufs Handy, ein
  Server für alle Tools, je Tool ein Kanal. Nur Störungen, keine Neuigkeiten; je Art ein Haken; aus, bis ntfy eingetragen ist (`docs/benachrichtigungen.md`).
  Das Formular ist in allen Tools dasselbe (29.12.2026, `js/meldeform.js`).
  Adresse und Token liegen für alle Tools bei der gemeinsamen Geräteliste (29.12.2026); ändern darf sie nur ein freigeschaltetes Gerät.
- **Leiste über Listen wie in den Geschwistern** (23.12.2026): Knopf „Filter“ mit Regler-Symbol, offen nur Rahmen und Symbol
  leicht in der Markenfarbe, kein Pfeil, nie gefüllt; was offen in der Suchzeile steht, bleibt dort (keine zusätzliche Zeile).
  Umschalten ohne Animation. Erst im Betrieb ausprobieren (0.99.86).

## Von den Geschwistern

Was beim Arbeiten am Pokédex auffällt und für eShopKompass oder VR-Navigator taugen könnte. Nur Empfehlungen; die
anderen Repositories ändert niemand von hier aus.

- **19.11.2026, große Dateien mit Werkzeug teilen.** Im Pokédex wurden `app.js`, `abfragen.py` und `abruf.py` an
  Abschnittsgrenzen geschnitten und alt gegen neu geprüft: bei JavaScript Byte für Byte, bei Python über den Syntaxbaum
  (jede Anweisung genau einmal), dazu die Antworten des Servers mit echten Daten. Empfehlung: dasselbe Vorgehen, wenn
  dort Dateien zu groß werden; Handarbeit beim Schneiden vermeiden.
- **19.11.2026, Ersatz in Tests nach einer Paketteilung.** Ersetzt ein Test einen Namen nur im Paket, merken die Module
  nichts davon; der Test bleibt grün und prüft nichts mehr. Abhilfe: ein Helfer, der den Namen im Paket und in jedem
  Modul mit demselben Objekt ersetzt (`tests.basis.im_paket`), und ein Test gegen die alte Schreibweise. Empfehlung:
  übernehmen, sobald dort ein Modul zum Paket wird.
- **19.11.2026, Wege des Servers ohne Aufrufer.** Ein Test gleicht jeden Weg des Servers mit den Aufrufen der Oberfläche
  ab (`Vertrag.test_wege`) und fand so toten Code. Empfehlung: für beide Geschwister übernehmbar.
- **19.11.2026, jedes Skript mit Kennung seines Inhalts.** Nach der Teilung der Oberfläche lädt ein Update nur die
  geänderten Teile neu. Empfehlung: übernehmen, wo die Oberfläche aus mehreren Dateien besteht.
- **19.11.2026, Regeln je Gegenstand an einer Stelle.** Im Pokédex hingen Regeln je Spiel an Listen von Kennungen in
  Server und Oberfläche (elf Listen, rund 50 Vergleiche); eine neue Erweiterung musste an jede Stelle. Jetzt ein Profil je
  Spiel mit Vorgaben je Generation, die Oberfläche bekommt es über die Grunddaten, ein Test verbietet den Vergleich mit
  Kennungen. Empfehlung: in den Geschwistern suchen, wo Regeln an Kennungen hängen (etwa je Shop oder je Gerät), und
  erst dann entscheiden; ob es dort solche Listen gibt, ist von hier aus nicht geprüft.
- **19.11.2026, Selbsttest im Rahmen: Aufrufe im Rahmen laufen lassen.** Ruft die Testseite eine Funktion der Oberfläche
  direkt auf und diese setzt `location.replace("#…")`, löst der Browser den Weg gegen die Testseite auf und lädt sie in
  den Rahmen. Abhilfe: die Funktion über den Zeitgeber des Rahmens starten (`win.setTimeout(new win.Function(…))`).
  Empfehlung: in den Selbsttests der Geschwister prüfen, ob sie Funktionen der Oberfläche direkt aufrufen.
- **16.11.2026, `TCP_NODELAY` am Webserver.** Wer mit `http.server` Kopfzeilen und Inhalt getrennt schreibt und
  Verbindungen offen hält (HTTP/1.1), verliert je Antwort rund 40 ms (Nagle trifft auf verzögerte Bestätigung). Eine
  Zeile behebt es: `disable_nagle_algorithm = True` am Handler. Ob die Geschwister betroffen sind, ist von hier aus
  nicht geprüft. Empfehlung: im Browser-Selbsttest messen (Zeit zwischen Kopfzeilen und Inhalt) und bei Befund übernehmen.
- **16.11.2026, Selbsttest: eine Anfrage ist erst fertig, wenn ihr Inhalt da ist.** Zählt der Selbsttest laufende
  Anfragen nur bis zu den Kopfzeilen, hält er eine Ansicht für fertig, während der Inhalt noch unterwegs ist (hier:
  leere Liste in einem von drei Läufen). Empfehlung: in den Selbsttests der Geschwister prüfen, woran „fertig“ hängt.
- **16.11.2026, Testdaten durch den echten Importer.** Eine kleine erfundene Welt als Eingabe des echten Imports statt
  einer von Hand gebauten Testdatenbank: prüft den Import mit und hält die Tests ehrlich. Dazu die Form der Antworten
  als Datei und der Abgleich „die Oberfläche kennt jedes Feld“. Empfehlung: für beide Geschwister prüfen, wo Tests mit
  Daten heute nur lokal laufen.
- **16.11.2026, Ziele im Heimnetz.** `ipaddress.is_global` lässt Multicast und NAT64 durch. Empfehlung: Wo die
  Geschwister dieselbe Prüfung haben, `public_ip` übernehmen und die Fälle der Klasse `Heimnetz` als Test.
- **16.11.2026, Fehlerregister statt stiller Ersatzwerte.** Eine kleine Datei je Dienst: je Fehler (Quelle, Stelle, Art)
  ein Eintrag mit Anzahl, erstem und letztem Zeitpunkt, begrenzt; der Traceback einmal je Fehler und Start im Protokoll.
  `except Exception` meldet dorthin und macht mit dem Ersatzwert weiter; „Tabelle fehlt in älterer Datenbank“ ist
  ausdrücklich kein Fehler. Ein Test sucht stille Stellen im Quelltext. Das Review nennt stille `except` und `.catch`
  für beide Geschwister. Empfehlung: übernehmen, je mit eigener Liste begründeter Ausnahmen.
- **16.11.2026, Antwort mit Lücke kennzeichnen.** Eine Kopfzeile an der Antwort, wenn beim Rechnen ein Teil gescheitert
  ist; die Oberfläche zeigt einen Hinweis über der Ansicht, und die Antwort ist nicht zwischenspeicherbar. In der
  Oberfläche zwei Helfer für `.catch` (Teil nicht geladen, Änderung nicht gespeichert und zurückgenommen), 404 bleibt
  still. Empfehlung: für beide Geschwister übernehmbar.
- **14.11.2026, Stand des Abgleichs nach jeder Quelle speichern.** Teile des Zustands, die sich im Lauf ändern (Quellen,
  Ruhezeiten), als Wörterbuch, das bei jeder Änderung speichert; ein Kennzeichen „läuft“ im Stand, an dem der Dienst
  nach dem Start einen unterbrochenen Lauf erkennt und fortsetzt (begrenzt oft). Das Review nennt denselben Befund für
  den VR-Navigator (Fehler außerhalb der Stränge überspringt das Speichern). Empfehlung: dort übernehmen; im
  eShopKompass prüfen, ob der Stand mitten im Lauf geschrieben wird.
- **14.11.2026, Ruhezeiten in eigener kleiner Datei, geschrieben im Augenblick der Sperre.** Im Pokédex lag eine
  Ruhezeit nur im Speicher (Kartenkacheln). Das Review nennt für den eShopKompass, dass die Ruhe nur für zwei Quellen
  dauerhaft gemerkt wird. Empfehlung: in beiden Geschwistern jede Stelle suchen, die nach 403 oder 429 eine Ruhe nur im
  Speicher setzt.
- **14.11.2026, Verbindungstest und Ruhezeit.** Der Test fragt keinen Server, der nach einer Sperre ruht, und teilt
  Sperre und Pause je Server mit dem Abgleich. Das Review nennt den Befund für beide Geschwister. Empfehlung: übernehmen.
- **14.11.2026, schlanker Stand und Adressen mit Prüfsumme.** Ein Endpunkt nur für den Stand des Abgleichs; Dateien der
  Oberfläche mit der Prüfsumme des Inhalts in der Adresse und unbegrenzter Haltbarkeit, einmal gepackt. Die Prüfsumme
  statt der Versionsnummer schützt davor, dass eine geänderte Datei bei gleicher Nummer ein Jahr im Browser bleibt.
  Empfehlung: für beide Geschwister übernehmbar.
- **14.11.2026, feste Uhrzeit als Weltzeit.** Der Container kennt keine Zeitzone; die Oberfläche rechnet in die
  Ortszeit des Browsers um. Nur übernehmen, wo ein Zeitplan nach dem letzten Lauf stört; kein Handlungsbedarf erkannt.
- **13.11.2026, Test gegen Privates im Repository.** Der Test liest `git ls-files` und scheitert bei Dateien, die nicht
  in eine erlaubte Liste passen (Wurzelverzeichnis, `*.log`, `*.db`, Bilder außerhalb von `app/static`), und bei Mustern
  für private Adressen und Zugangsdaten im Inhalt. Anlass war eine versehentlich eingecheckte `srv.log` im Pokédex.
  Empfehlung: in beiden Geschwistern übernehmen, mit je eigener Liste erlaubter Dateien.
- **13.11.2026, Vergleichswerte aus einer fremden Referenz.** Für Rechenlogik eine Datei mit Fällen aus einer
  anerkannten Referenz erzeugen (festes Werkzeug unter `tools/`, fester Startwert) und nur die Datei im Test lesen. Das
  Werkzeug ist keine Abhängigkeit. Für die Geschwister nur dort sinnvoll, wo es eine solche Referenz gibt (etwa
  Preis- und Währungsumrechnung im eShopKompass); kein Handlungsbedarf erkannt.
- **13.11.2026, Formeln mit Quelle in einer eigenen Datei** (`docs/formeln.md`, mit dem Abschnitt „Offen“ für alles, was
  angenommen statt belegt ist). Entspricht dem Leitsatz „Lieber melden als raten“ des eShopKompass; dort und im
  VR-Navigator für Bewertungs- und Sortierregeln denkbar.
- **19.11.2026, Statuskarte statt Gesundheitsseite.** Der Server rechnet Gründe mit Stufe (in Ordnung, Einschränkungen,
  Fehler), die Oberfläche zeigt nur; Platz, Sicherung, Ruhezeiten und Fehlerregister sind dieselben Fragen wie dort.
  Empfehlung: übernehmen; Grenzen als Annahme kennzeichnen, bis sie gemessen sind.
- **19.11.2026, Sicherung wirklich zurückholen.** Monatlich die jüngste SQLite-Sicherung nur lesend öffnen, mit dem
  SQLite-Backup in einen temporären Ordner kopieren, dort `integrity_check`, Migration und Lesen wie die Anwendung;
  Ergebnis in einer kleinen JSON-Datei. Ein Test prüft, dass sich keine Datei im Datenordner ändert. Empfehlung:
  übernehmen, wo die Sicherung eine SQLite-Datei ist.
- **19.11.2026, Leistungstest über die eigene Schnittstelle.** Der Dienst fragt sich selbst über `127.0.0.1` ab; den
  Port nimmt der Server, nie die Anfrage, sonst ließe sich der Test auf andere lokale Dienste richten. Empfehlung:
  übernehmen.
- **19.11.2026, Vorgabe beim Lesen kleiner JSON-Dateien.** `store.load_json(name, None)` legte eine gültige Datei als
  kaputt beiseite, weil die Vorgabe den Typ bestimmt. Empfehlung: in den Geschwistern nach derselben Hilfe mit `None`
  als Vorgabe suchen.
- **22.12.2026, jeder eigene Pokédex eines Gasts ist gleich ein Konto.** Mit Namen, auf mehreren Geräten, täglich gesichert, ohne Verfall;
  höchstens 10 zusammen. Sind alle belegt, kommt keines dazu: Verdrängte ein neues Konto ein altes, könnte jeder fremde Konten
  hinausdrängen. Von selbst verfallen nur fast leere (bis drei Einträge, ohne Team, Shiny-Jagd oder Nuzlocke-Lauf).
- **22.12.2026, Gast-Modus als gemeinsamer Baustein.** `app/zugang.py` und `js/zugang.js` sind in allen drei Tools gleich
  (Stand im Kopf der Datei); nur die Einordnung der Wege in frei, eigen und admin gehört dem Tool, und ein Test verlangt,
  dass jeder Weg eingeordnet ist. Seit Stand 2 dazu `js/qr.js` (QR-Codes ohne Bibliothek). Empfehlung: in beiden Geschwistern übernehmen.
  Seit Stand 4 dazu `app/anmelden.html` und die gemeinsame Geräteliste (freiwillig, ein Ordner in jedem Stack; an und aus seit Stand 5 je Tool). Ein künftiges Tool
  nimmt diese vier Dateien und `tests/gemeinsame_geraete.py`, dazu den Weg `/anmelden` und `/geraete` im Dockerfile.
