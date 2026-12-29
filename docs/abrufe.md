# Abrufe

Alle Abrufe laufen über `app/sources.py`: ehrliche Kennung `pokedex/<Version> (privates Nachschlage-Tool)`, nur
öffentliche Ziele, Grenzen für Größe und Zeit. Der Abgleich in `app/abruf/` hält je Server eine Pause ein
(`PAUSE`, Sprites 0,2 s) und versucht es nach einem Netzfehler einmal erneut. Die Pause gilt je Server für alle Quellen
zusammen (`_HOST_LAST`, eine Sperre je Server): Quellen ohne Abhängigkeit laufen gleichzeitig (`_parallel`), Abrufe am
selben Server aber nie. Antwortet eine Quelle mit 403, 429
oder einer Prüfseite, hört sie für diesen Lauf auf und ruht 24 Stunden.

Die Ruhezeiten stehen in `ruhe.json` im Datenordner (`abruf.rest_set`, `rest_until`), geschrieben im Augenblick der
Sperre: Sie gelten auch nach einem Neustart des Containers. Schlüssel ist die Quelle (`pokeapi`, `smogon` …), für
Kacheln `kacheln` (Map Genie) und `kacheln:<Quelle>`, dazu `server:<Name>` für den Server, der gesperrt hat. Den
Server-Schlüssel beachtet nur der Verbindungstest; der Abgleich lässt weiterhin Quellen ruhen, nicht Server.

## Neustart mitten im Lauf

Der Stand (`sync.json`) geht auf die Platte, bevor die erste Quelle gefragt wird, nach dem Bauen der Datenbank und nach
jeder abgeschlossenen Quelle (`abruf._Merker`: jede Änderung an `sources` und `rest`). Solange der Lauf nicht zu Ende
ist, trägt der Stand `laeuft`. Das Ende (`finished`, Protokoll) schreibt ein `try/finally`, auch nach einem Fehler
außerhalb der Quellen. Findet der Dienst nach dem Start einen Stand mit `laeuft`, setzt er den Lauf fort (fünf Minuten
nach dem Start, mit dem bisherigen Protokoll; höchstens `RESUME_MAX`-mal nacheinander, danach wie nach einem
Fehlschlag). Was schon geholt war, bleibt: CSV-Texte im Zwischenspeicher, Bilder und Kacheln auf der Platte.

## Ablauf eines Laufs

1. Sicherung von user.db (einmal am Tag, 14 bleiben). Unabhängig vom Lauf löscht der Zeitplan einmal am Tag verfallene
   Stände von Gästen (`bereich.taeglich`); die stehen in keiner Sicherung.
2. **PokéAPI**: Dateiliste und letzter Commit von `data/v2/csv` über die GitHub-API. Ohne Antwort (etwa
   Ratenlimit) die feste Liste `importer.NEEDED`.
3. **Showdown**: `data/pokedex.ts` und `data/moves.ts`, dazu die Random-Battle-Sets je Generation
   (`abruf.sets_url`, Generation 1 nur `data.json`) für die bewährten Sets (Tabelle `moveset`).
   **PKHeX**: Begegnungsdatei, deutsche Ortsnamen (dazu die Liste ab 30000 für Geschenke) und feste Begegnungen je
   Spiel in `abruf.PKHEX_GAMES`: Legenden: Arceus, Karmesin/Purpur, Legenden: Z-A und Mega-Dimension (Hyperspace).
   `importer.pkhex_areas` erkennt das Format an der Kennung („la“, „sv“, „za“; bei „za“ BinLinker16 mit 16-Bit-Offsets).
   Karmesin/Purpur: Gebiete mit Herkunft (Pokémon aus dem Nachbargebiet) sind Doppel und fallen weg. Erweiterungen
   bekommen die Fundorte ihres Hauptspiels dazu (`importer.PKHEX_SHARE`). In Legenden: Arceus liest es je Gebiet die
   Ortsnummern (die erste ist das Gebiet, die übrigen die Stellen),
   die Art (frei, Raum-Zeit-Verzerrung, Baum oder Erzbrocken, Massenauftreten) und Plätze mit Art, Form, Level und
   Alpha. Die Formnummer im Spiel wird über `pokemon_forms.form_order` zur Form der PokéAPI (Tabelle `fundort`).
   Dazu die festen Begegnungen aus der Quelldatei (`Encounters8a.cs`, `importer.pkhex_static`). Strahlender Diamant und
   Leuchtende Perle haben je eine Datei (`encounter_bd.pkl`, `encounter_sp.pkl`); beide zusammen ergeben die Fundorte.
   **Spawnpunkte** (Legenden: Arceus): Koordinaten je Karte von JS-Finder, die Tabellen je Punkt nach Tageszeit und
   Wetter von PLA-Live-Map (`abruf.PLA_MAPS`); `importer._derive_spawn` rechnet Gewichte in Anteile je Bedingung um.
   **Altissimo** (Legenden: Arceus, `app/altissimo.py`): je Gebiet Bäume, Erzbrocken, Haufen und Kisten
   (`Landmarks/json/<Gebiet>-spawns.json`) und Sammelobjekte (`Collectibles/json/<Gebiet>.json`, auch Jubeldorf), dazu
   `recipes.html` und einmal das Kartenbild von Jubeldorf (`karten/jubilifevillage/bild.png` im Datenordner). Die Lage
   steht in Prozent des Kartenbilds; `altissimo.FIT` rechnet sie in Spielkoordinaten um (Geraden aus den Bäumen und
   Erzbrocken, die auch JS-Finder hat). **PKHeX** liefert außerdem die Itemnamen (deutsch, englisch) und die Itemlisten
   je Spiel (`ItemStorage<Kürzel>.cs`, `importer.ITEM_LISTS`) für Spiele ohne Liste in der PokéAPI, dazu die Lernlisten
   von Legenden: Z-A (`byte/levelup/lvlmove_za.pkl`, `byte/personal/personal_za`; `importer.PKHEX_LEARN`), solange die
   PokéAPI dort keine hat. Dazu die Tera-Raids von Karmesin/Purpur (`legality/wild/Gen9/encounter_<Datei>.pkl`,
   `importer.PKHEX_RAIDS`: Sätze zu 0x18 bzw. 0x3E Bytes mit Art, Form, Level, Sternen, Tera-Typ und Attacken; Tabelle `raid`)
   und die Crypto-Pokémon aus `Gen3/Encounters3Colo.cs` und `Encounters3XD.cs` (Liste `Shadow`, `importer.pkhex_shadow`;
   Trainer und Ort aus dem Kommentar, englisch; Tabelle `crypto`).
   **PokéWiki**: je Spiel in `abruf.WIKI_GAMES` die Seiten der Attacken, die dort jemand lernt (nur die Infobox,
   `rvsection=0`), und der Arten im Spiel, gebündelt zu 50 Seiten je Anfrage mit 2 Sekunden Pause. `app/pokewiki.py`
   liest Attackenwerte (Legenden: Arceus mit Kraft- und Tempostil) und getragene Items, dazu je Gebiet die Kartendateien
   `extensions/PwMapHisui/data/{pokemon,items}/ha_area01…05.json` (`pokewiki.map_pokemon`, `pokewiki.map_items`; gleiche
   Spielkoordinaten wie JS-Finder). `importer._derive_wiki_karte` ordnet jede Datei der Karte zu, deren Spawnpunkte sie am
   häufigsten genau trifft, und legt Kristallbrocken, Verzerrungen, Massenauftreten, Bäume, feste Alphas und Items am Boden
   in `kartenobjekt` (ohne Stellen, die Altissimo schon führt; viele Items an einer Stelle gehen an die nächste Grabstelle).
   Dazu deutsche Texte je Spiel (`abruf._wiki_texts`): die Seiten aller Arten, Attacken und Fähigkeiten (ganze Seiten,
   20 je Anfrage), alle 30 Tage komplett, sonst nur neue Namen; was in einer Antwort fehlt, kommt in einer zweiten
   Runde, Attacken und Fähigkeiten ohne Text noch einmal als „Name (Attacke)“ bzw. „Name (Fähigkeit)“. Gespeichert in
   `pokewiki_texte.json` mit den Kürzeln der Vorlagen; `importer._derive_texts` ordnet sie über `pokewiki.per_game` den
   Spielen zu (Tabellen `spieltext` und `forschung`) und meldet unbekannte Kürzel im Protokoll.
   **BisaFans** (`app/bisafans.py`): die Seite der Nebenmissionen von Legenden: Arceus, einmal je Abgleich mit
   3 Sekunden Pause; ohne Treffer gilt `bisafans.json` vom letzten Lauf. `importer._derive_auftrag` legt die Aufträge in
   `auftrag` und sucht darin die Namen der Arten aus dem Hisui-Pokédex. Dazu die neun Seiten der Komplettlösung
   (`bisafans.LA_STORY`): die Hauptmissionen („Mission N: Name“ mit dem Anfang des Wegs) in `la_missionen`,
   `importer._derive_mission` legt sie in `mission`. Für Legenden: Z-A die Nebenmissionen (`bisafans.ZA_REQUESTS`, Hauptspiel
   und Mega-Dimension) und aus dem PokéWiki die Seite „Missionen in Pokémon-Legenden: Z-A“ (`pokewiki.za_missions`): Haupt-
   und Dimensions-Missionen, dazu Nebenmissionen, die BisaFans noch fehlen. In derselben Anfrage die Seite „Blaubeer-Punkte“
   (`pokewiki.bbq_missions`), daraus die Tabelle `blaubeer`.
   **Trainer** (`abruf._trainer`, PokéWiki): die Kategorien Arenaleiter, Top Vier, Champ, Rivale und „Ort aus einem
   Hauptspiel“ (Routen, Höhlen, Städte; dort ist `Name` der Trainer), dann deren Seiten zu je 50; je Seite die Vorlagen
   `Team/Zeile` (Edition, Trainerklasse, id/lvl/item/fähigkeit/atk je Platz). Gleiche Kämpfe von Trainer- und Ortsseite
   nur einmal (`pokewiki.dedupe_teams`). Gespeichert in
   `pokewiki_trainer.json`, neu geholt alle 7 Tage; `importer._derive_trainer` legt je Spiel und Kampf eine Zeile an.
   **Shiny-Sperren** (`abruf._shiny`, Bulbapedia „List of unobtainable Shiny Pokémon“, eine Seite als Wikitext):
   gespeichert in `bulbapedia_shiny.json`, neu geholt alle 30 Tage. `app/shiny.py` liest die Tabelle (Spalte je Generation,
   ✔/~/✘ mit Spielkürzeln), `importer._derive_shiny` legt je Spiel und Form „tausch“ oder „nie“ in `shinysperre`.
   **Wünsche in Pokopia** (0.99.52, im selben Schritt, nach den Shiny-Sperren): Bulbapedia „Request (Pokopia)“ als Wikitext,
   gespeichert in `bulbapedia_wuensche.json`, neu geholt alle 7 Tage (`WUENSCHE_DAYS`). `app/bulbapedia.py` liest je
   Abschnitt (Gebiet) Wikitabellen mit Kopfzeile (Spalten nach Namen, rowspan) oder Zeilen als Vorlagen; das Protokoll nennt
   die Zahl der gelesenen Wünsche. `importer._derive_wuensche` übersetzt Gebiete und englische Artnamen und legt sie in
   `pokopia_wunsch`. Vom Container aus ist die Seite gesperrt (Cloudflare); der Aufbau ist darum nur aus der gerenderten
   Seite bekannt, die Probe im Verbindungstest zeigt den Anfang des Wikitexts.
   **Fangraten Legenden: Arceus** (PKHeX `personal_la`, Byte 0x08 je Art): Tabelle `fangrate`.
   **PLA Companion** (software-notion.de, `app/companion.py`): je Karte `/apps/pla-companion/map/<Karte>/data?lang=de`
   mit 2 Sekunden Pause; Schnellreise und Lager, ausgerichtet an Geisterlichtern und Icognito von Altissimo
   (`companion.fit`, `importer._derive_companion`). Das Protokoll zählt alle Arten von Einträgen.
   Das Ergebnis liegt in
   `pokewiki.json` im Datenordner und gilt weiter, wenn das Wiki ruht. Die Namen stammen aus der bisherigen Datenbank.
   **Serebii** (`abruf._serebii`, `app/serebii.py`, 2 Sekunden Pause): die Attackenliste von Legenden: Z-A
   (`serebii.za_cooldowns`: Abklingzeit, Stärke, Typ) und die drei Pokédexe von Pokopia (`serebii.pokopia_dex`: Nummer,
   nationale Nummer aus dem Bild, Name, Spezialitäten), dazu die Items von Pokopia (`serebii.pokopia_items`, 0.99.41:
   Gruppe, Name, Beschreibung, Schlagwort, Herkunft; Tabelle `pokopia_item`). Ergebnis in `serebii.json`; was ein Lauf nicht bekommt, gilt vom
   letzten weiter. Beim Bauen läuft es mit dem PokéWiki zusammen (`importer._derive_serebii`).
   **Pokopia-Items auf Deutsch** (0.99.42, `abruf._pokopia_items_de` im Lauf des PokéWiki): die Seite „Item-Liste (Pokémon
   Pokopia)“ (`pokewiki.pokopia_itemliste`) bei jedem Lauf, die Itemseiten (`pokewiki.pokopia_item`: Name_de, Name_en,
   Beschreibung und Fundorte aus `{{Item Tabelle|mode=…|poko=…}}`) je 50 auf einmal, alle 30 Tage ganz, sonst nur neue
   Titel; Seiten ohne englischen Namen merkt sich `ohne`. Ergebnis in `pokewiki_pokopia.json`. Zugeordnet wird über den
   englischen Namen (`pokewiki.en_schluessel`), was nicht passt, bleibt englisch (Spalten `name_de`, `text_de`, `orte_de`).
   **Crypto-Pokémon** (0.99.62, `abruf._crypto_listen`): die Listen zu Colosseum und XD (`pokewiki.CRYPTO_LISTEN`), eine
   Anfrage je Lauf, gelesen mit `pokewiki.crypto_liste`; Ergebnis in `pokewiki_crypto.json`. Der Bau ersetzt Trainer und
   Orte von PKHeX dort, wo Art und Level einer Zeile passen.
   Seit 0.99.56 liest dieselbe Anfrage die Rezepte (`pokewiki.pokopia_rezepte` aus `{{Pokopia Herstellung}}`: womit, Talent,
   bis zu fünf Zutaten, Ergebnis und Stückzahl); `abruf.POKOPIA_ITEM_FORMAT` holt bei älterem Stand einmal alle Seiten neu.
   Tabelle `pokopia_rezept`, deutsche Namen, dasselbe Rezept auf mehreren Seiten einmal.
   **Habitate von Pokopia** (0.99.43, `abruf._pokopia_habitate`): die Seite „Habitate (Pokémon Pokopia)“, eine Anfrage je
   Lauf, gelesen mit `pokewiki.pokopia_habitate` (Abschnitte Habitatdex, Events, Blubbmeeria; Aufbau, Pokémon über die
   nationale Nummer oder den Namen einer Sonderform, Häufigkeit, Tageszeit, Wetter, Gebiet); Ergebnis in
   `pokewiki_habitate.json`, Tabellen `pokopia_habitat` und `pokopia_habitat_pkmn` (`importer._derive_habitate`).
   **Bewohner von Pokopia** (0.99.45): ohne eigene Anfrage aus den Pokémon-Seiten, die die deutschen Texte ohnehin holen
   (`_wiki_page`, `pokewiki.pokopia_bewohner`: Vorlagen `{{Spin-off/Pokopia}}` mit Varianten aus der Zeile „;…“ davor), gespeichert
   unter „pokopia“ je Seite in `pokewiki_texte.json`, Tabelle `pokopia_bewohner` (`importer._derive_bewohner`). Ändert sich, was
   eine Seite liefert, steigt `WIKI_TEXT_FORMAT`; ein anderes Format in der Datei holt beim nächsten Abgleich alle Seiten neu.
   **Challenges von Pokopia** (0.99.48): eine Anfrage auf den Artikel „Pokémon Pokopia“ (`_pokopia_challenges`,
   `pokewiki.pokopia_challenges`: Tabellen im Abschnitt „Challenges“, die Unterüberschrift „Tägliche Challenges“ als täglich,
   doppelte Titel nur einmal); Ergebnis in `pokewiki_challenges.json`, Tabelle `pokopia_challenge` (`importer._derive_challenges`).
4. Hat sich nichts geändert (Commit, Prüfsumme von Showdown, PKHeX, PokéWiki, Altissimo und `extra/`, `importer.VERSION`), bleibt die
   Datenbank. Sonst alle CSV-Dateien holen (raw.githubusercontent.com; bei unverändertem Commit aus
   `pokeapi-csv.json.gz` im Datenordner), in `pokeapi.db.neu` bauen und nach
   bestandener Selbstprüfung (Mindestzahl Arten, Attacken, Spiele, 18 Typen) austauschen. Scheitert etwas,
   bleibt die alte Datenbank. Beim Bau vereinheitlicht der Importer die Lernlisten. Die aktuelle PokéAPI-Spalte
   `enhancement_level` wird als `mastery` geführt. Alte CSVs mit `mastery` behalten ihre Werte. Fehlen beide
   Spalten, sind die Level für Beherrschung und Boost-Attacken unbekannt.
   [PokéAPI-Feldbeschreibung](https://pokeapi.co/docs/v2#pokemonmoveversion).
   Teilschritte des Baus (0.99.50, `importer.build(fortschritt=…)`, `abruf._Bauprotokoll`): Der Stand zeigt
   „Datenbank bauen: <Schritt>“, Schritte ab `BAU_LANG_S` (10 s) stehen mit Dauer im Log, am Ende die Gesamtdauer. Läuft
   ein Schritt länger als `BAU_HAENGER_S` (15 min), steht einmal im Log und im Fehlerregister („Langsamer Schritt“),
   in welcher Funktion der bauende Faden gerade rechnet (die innersten sechs Aufrufe). Der Bau läuft weiter.
5. **Bilder**: fehlende Sprites (96 × 96) und danach offizielle Artworks (475 × 475) je Form, je Art höchstens 1500 je Lauf. Gibt es ein Bild nicht (404), fragt der
   Abgleich 30 Tage nicht erneut. Danach die Extras (`abruf.EXTRAS`, Quelle „extras“): schillernde Sprites nach
   `shiny/`, animierte (Showdown-Stil, GIF) nach `anim/`, Rufe nach `rufe/`. Die Endung richtet sich nach dem Inhalt
   (`abruf.file_kind`): Die Rufe der PokéAPI heißen `.ogg`, sind aber MP3.
6. **Kartenkacheln** (Legenden: Arceus): fehlende Kacheln von Serebii (`abruf.MAP_TILES`, 5 Karten × 84 Kacheln) nach
   `karten/<Karte>/<z>-<x>-<y>.png`, eine Sekunde Pause je Kachel; fehlende (404) 30 Tage nicht erneut.
7. **IGN** (`app/ign.py`, Quelle „ign“): je Spiel in `ign.GAMES` die Kartenseite; aus `__NEXT_DATA__` Kachelmuster, Zoom,
   Größe und die mitgelieferten Punkte; alle übrigen Punkte über die GraphQL-Abfrage der Seite (`ign.query`, POST an
   `ign.GRAPH`), gespeichert unter `mapgenie/<Spiel>.ign.json`. Die Kacheln holt der Kachelvorrat.
7. **DittoBase** (`app/dittobase.py`, Quelle „dittobase“): je Spiel in `dittobase.GAMES` (Kristall) die Kartenseite
   (`/<Spiel>/map`, 3 Sekunden Pause), daraus Karte und Punkte nach `mapgenie/<Spiel>.db.json`. Die Kachelsätze (PNG) kommen
   einmal nach `mapgenie/kacheln/db/_saetze/`; daraus zeichnet der Abgleich alle Kacheln selbst nach
   `mapgenie/kacheln/db/<Spiel>/<z>/<x>-<y>.png` (`app/png.py`), neu nur, wenn sich Daten oder Kachelsätze ändern
   (`stand.json`). Gold/Silber hat eine eigene Karte; von Kristall kommt dort nur die Karte von pokemoncompletion dazu.
7. **Serebii PokéEarth** (`app/pokearth.py`, Quelle „pokearth“): je Region in `pokearth.GAMES` die Regionsseite
   (`/pokearth/<Region>/`, 2 Sekunden Pause) mit Bildkarte; das Bild einmal nach `mapgenie/kacheln/se/<Region>.png`, je
   Spiel die Karten seiner Regionen nach `mapgenie/<Spiel>.se.json`. Die Pokémon je Ort setzt `abfragen._pokearth_mons`
   beim Anzeigen aus den Fundorten des Spiels ein. Hat Serebii keine Bildkarte (Kalos), kommen die Orte aus der
   PokéWiki-Vorlage in `pokearth.PW_MAPS` (`<imagemap>`, deutsche Namen) und das Bild in groß von Bulbapedia, wenn es
   dasselbe Seitenverhältnis hat wie das kleine PokéWiki-Bild (sonst das kleine); Adressen über `imageinfo`. Alola
   hat keine Gesamtkarte: die Vorlage „USUM-Map Alola“ enthält je Insel eine Bildkarte (`pokearth.pw_islands`), daraus
   wird je Insel eine Karte (`se-alola-<Insel>`, Bild `se/alola-<Insel>.png` in Originalgröße, 270 px). Der Punkt eines
   Orts liegt im Schwerpunkt seiner Fläche (`_centre`).
7. **HGSS IronMON Map** (`app/ironmon.py`, Quelle „ironmon“, GitHub): je Region Trainer und Items (`src/data/*.ts`) und
   einmal das Bild (`src/assets/Full<Region>.webp`) nach `mapgenie/kacheln/im/<Region>.webp`; Karten nach
   `mapgenie/heartgold-soulsilver.im.json`. Kacheln macht der Browser beim ersten Öffnen (`/api/kacheln/umwandeln`),
   abgelegt unter `mapgenie/kacheln/im/<Region>/<z>/<x>-<y>.png`.
7. **Raid-Nester** (`app/raidnester.py`, Quelle „raidnester“, GitHub, PKHeX Raid Plugin): `Nests/NestLocations.cs`,
   `Raid/RaidParameters.cs`, `Nests/RaidTables.cs` (Pokémon je Nest) und einmal die drei Bilder nach `mapgenie/kacheln/rn/<Teil>.png`; je Spiel
   `mapgenie/<Spiel>.rn.json` (Schwert/Schild, Insel der Rüstung, Schneelande der Krone).
7. **PokeTools** (`app/poketools.py`, Quelle „poketools“): für Pokopia die Kartenseite `/pokopia-map` (Next.js; in
   `self.__next_f.push` steht ein Objekt mit `regions` (Kürzel, Titel, Breite, Höhe) und `pins` (Gebiet, Gruppe,
   Kategorie, Titel, Text, x und y als Anteil des Bilds)). Je Gebiet eine Karte `pt-<Gebiet>` nach
   `mapgenie/pokopia.pt.json`; das Bild `/art/pokopia-map/<Gebiet>.webp` kommt nach `mapgenie/kacheln/pt/<Gebiet>.webp`,
   neu nur, wenn die Seite eine andere Größe nennt. PokeTools-Karten stehen vor denen von Map Genie (`MAP_FILES`).
7. **RankedBoost** (`app/rankedboost.py`, Quelle „rankedboost“): je Spiel in `rankedboost.GAMES` (Let’s Go, Feuerrot/Blattgrün)
   die Fundortseite, darin die Adresse der Kartendaten (`megamap-<Spiel>-<Prüfsumme>.json`; ohne Treffer die zuletzt
   bekannte), daraus Orte und Pokémon nach `mapgenie/<Spiel>.rb.json`. Die Ortsbilder (webp) kommen einmal nach
   `mapgenie/kacheln/rb/<Karte>/<Nr>.webp` (neu nur bei geänderter Adresse, `stand.json`); der Server gibt sie unter
   `/mgbild/<Spiel>/<Karte>/<Nr>` aus, Kacheln gibt es nicht.
7. **pokemoncompletion** (`app/pkcompletion.py`, Quelle „pkcompletion“): für Kristall, Smaragd und Platin die Spieldaten
   aus dem Repository (raw.githubusercontent.com), umgerechnet in eine Karte wie bei Map Genie und unter `mapgenie/<Spiel>.pc.json`
   gespeichert; Gold/Silber, Rubin/Saphir und Diamant/Perl zeigen sie mit. Die Kacheln (512 Pixel, `{z}_{x}_{y}.png`) holt
   der Kachelvorrat vom CDN; nach 403 oder 429 ruht nur diese Quelle.
7. **Map Genie** (`app/mapgenie.py`, Quelle „mapgenie“): je Spiel in `mapgenie.GAMES` (Legenden: Arceus, Karmesin/Purpur, Legenden: Z-A, Feuerrot/Blattgrün, Rot/Blau/Gelb) die Spielseite, daraus die Karten
   (`/<Spiel>/maps/<Karte>`), je Karte die Seite (`window.mapData`) und `/api/v1/maps/<Nummer>/data`, 3 Sekunden Pause.
   Ergebnis kompakt in `mapgenie/<Spiel>.json` im Datenordner; Spiele, die es dort nicht gibt, melden 404 und fallen weg.
   Kacheln (`abruf.mg_tile`) liegen unter `mapgenie/kacheln/`: Die Oberfläche fragt sie über `/mgkachel/…` an (0,3 Sekunden
   Pause), der Kachelvorrat (`abruf.mg_stock`, eigener Thread nach jedem Abgleich und beim Start) holt im Hintergrund alle
   Kacheln aller Stufen (erst für alle Karten bis eine unter der größten, dann die größte), 0,6 Sekunden Pause; was da ist,
   bleibt. Danach braucht die Karte kein Netz; ohne Vorrat holt das Ansehen eine fehlende Kachel einmal. Eine Anfrage zur
   Zeit. Ein einzelnes 403 heißt bei Map Genie „Kachel gibt es nicht“ (kommt außerhalb der Karte); nach 8 nacheinander fragt
   der Dienst eine Kachel an, die es sicher gibt: kommt sie, fehlen nur Randkacheln; sonst (oder bei 429) ruht die Quelle 24
   Stunden. Gefragt wird nur ab der kleinsten Zoomstufe der Karte (darunter gibt es keine Kacheln). Fehlende Kacheln
   stehen mit Datum in `mapgenie/kacheln/fehlt.json` (30 Tage), der Stand des Vorrats in `vorrat.json`; ist eine Karte ganz
   durchgesehen, fragt die Oberfläche nicht mehr bei der Quelle nach. Z-A nennt im Muster erst y,
   dann x. Fehlen die Grenzen einer Karte, gelten die der Orte (`mapgenie.bounds_of`).
8. **Showdown-Mods** (mit Showdown): `data/mods/gen{1,2,4,5,6,7,8}/pokedex.ts` für frühere Basiswerte (Tabelle `werte_alt`,
   Generation 1 mit Spezial-Wert); fehlende Mods (404) fallen weg.
9. **Champions** (mit Showdown, seit 0.99.103): `data/items.ts` und aus `data/mods/champions/` die Dateien `learnsets.ts`,
   `formats-data.ts`, `moves.ts`, `items.ts`, `abilities.ts` und `conditions.ts` (`showdown.MOD_SPIELE`, `MOD_DATEIEN`). Der Mod steht auf dem laufenden Regelwerk, die
   PokéAPI hing am 28.12.2026 zwei Regelwerke zurück. Der Importer macht daraus:
   - Lernlisten: Showdown ersetzt die Liste der PokéAPI Form für Form (`_derive_mod_lernen`). Mega- und Kampfformen nehmen die Liste
     der Form, aus der sie entstehen. Was Showdown nicht führt, behält seine Liste.
   - Formen: Wer eine Lernliste hat, steht in `spiel_form`; die Nummer kommt weiter aus dem Dex der PokéAPI.
   - Attacken: AP und geänderte Werte in `attacke_spiel` (`_derive_mod_attacken`), Regeln in `docs/formeln.md`.
   - Regeln als Programmtext (seit 0.99.106): Texte aus `extra/champions_regeln.json`; was dort fehlt oder sich geändert hat, steht in
     `extra` unter `mod_regeln_offen` und wird ein Hinweis des Wächters (`docs/formeln.md`, „Champions: Attacken“).
   - Items: das Spiel in `item.spiele`, genau bei den erlaubten (`_derive_mod_items`).

   Kennungen ohne Gegenstück in der PokéAPI oder ohne Liste nennt das Protokoll des Abgleichs. Abweichende Schreibweisen stehen
   in `showdown.FORM_KENNUNG` und `ITEM_KENNUNG`.

## Nutzungsstatistik (Smogon)

`_smogon` (parallel zu den Bildern, 2 Sekunden Pause): Übersicht `https://www.smogon.com/stats/`, im neuesten Monat
(oder dem davor) die Liste `chaos/`, daraus `smogon.pick` je Kampfart ein Format, nie die getrennt gezählte Fassung „bo3“ (Best of 3):

- Doppel (`smogon.json`): Champions VGC, dann andere Champions-Doppel, sonst die neueste VGC-Regel der Generation 9;
- Einzel (`smogon_einzel.json`, seit 0.99.101): Champions BSS (Battle Stadium Singles, drei aus sechs), sonst BSS der Generation 9.

Grenze 1630, sonst 1500, 1760 oder die höchste. Die chaos-Datei wird auf die
60 häufigsten Pokémon gekürzt (`smogon.digest`) und gespeichert. Gleicher Monat, gleiches Format und gleicher
Aufbau der Kurzfassung (`smogon.FASSUNG`): kein neuer Abruf der großen Datei. Kommt ein Feld dazu, `FASSUNG` erhöhen; so kamen
in 0.99.107 die Verteilungen (`Spreads`: Wesen und Punkte) ohne Warten auf den nächsten Monat.

## Item-Bilder

Extra `itembild`: `sprites/items/<Kennung>.png` aus dem Sprite-Repository der PokéAPI, gespeichert als
`itembild/<Nummer>.png`. Ohne Maschinen und unfertige Einträge; was es nicht gibt (404), wird 30 Tage nicht erneut gefragt.
Items, die nur PKHeX kennt, haben dort kein Bild.

Extra `itemhq`: größere Bilder von Serebii (`itemdex/sprites/legends/<name>.png` für Legenden: Arceus, sonst
`itemdex/sprites/sv/<name>.png` für Karmesin/Purpur, Legenden: Z-A und Mega-Dimension; Name = englischer Name klein ohne
Zeichen, `importer.en_key`, und wie bei Serebii mit Bindestrich und Apostroph, `serebii_key`), gespeichert als `itemhq/<Nummer>.png`, eine Sekunde Pause, höchstens 1500 je Lauf. Fehlt es
im Ordner des Spiels, versucht der Abgleich den anderen Ordner und dann das kleine Bild (`itemdex/sprites/<name>.png`);
dazu kommen die Items, die nur PKHeX kennt. Fehlende stehen in `itemhq3_fehlen.json`. Läuft als eigene Quelle `itemhq` neben den anderen Bildern. `/itembild/<Nummer>` liefert zuerst
das große Bild. Ebenso die Bilder der Pokopia-Items (Extra `pokopiaitem`, 0.99.41): `pokemonpokopia/items/<Kennung>.png`,
gespeichert als `pokopiaitem/<Kennung>.png`, mit derselben Pause, Ruhe und Grenze; `/pokopiaitem/<Kennung>` liefert es.
Seit 0.99.53 ebenso die Bilder der Habitate (Extra `pokopiahabitat`): `pokemonpokopia/habitatdex/<Nr>.png`, Becken `b<Nr>`,
Events `e<Nr>` (Nummern wie im PokéWiki, 209/36/12 Habitate), gespeichert als `pokopiahabitat/<dex>-<Nr>.png`.

Extra `formen`: Formen nur zum Ansehen (gleiche Werte, eigenes Aussehen) aus `sprites/pokemon/<Art>-<Form>.png`,
gespeichert als `formen/<Nummer aus pokemon_forms>.png`.

## Zeitplan

Prüfung jede Minute, erster Blick fünf Minuten nach dem Start (ohne Datenbank sofort). Passt `importer.VERSION`
nicht mehr zum gebauten Stand (nach einem Update mit neuen Tabellen), ist der Abgleich sofort fällig. Sonst zur festen
Uhrzeit (`uhr` in `settings.json`, Voreinstellung 02:30 UTC), wenn der letzte Lauf mindestens den eingestellten Abstand
in Kalendertagen zurückliegt (1 bis 30, Standard 7); `abruf.due`, `next_run`. Ein verpasster Termin (Server aus) wird
am selben Tag nachgeholt. Nach einem Fehlschlag frühestens nach einer Stunde. Der Zeitplan hängt nicht am Neustart
durch ein Update: Ein Neustart löst keinen Lauf aus, außer es war einer unterbrochen. Bei jeder Prüfung legt der
Zeitplan außerdem die tägliche Sicherung an (einmal am Tag) und startet den monatlichen Wiederherstellungstest, wenn er
fällig ist.

Die Uhrzeit steht als Weltzeit (UTC) in der Einstellung, weil der Container keine Zeitzone kennt. Die Oberfläche zeigt
und nimmt die Ortszeit des Browsers; mit der Zeitumstellung verschiebt sich der Lauf um eine Stunde.

## Nur öffentliche Ziele

Jeder Abruf geht durch `sources.request`; davor steht `sources.blocked_target`. Abgerufen wird nur über http und https,
ohne Zugangsdaten in der Adresse, und nur, wenn jede Adresse, zu der der Name auflöst, im öffentlichen Internet liegt
(`sources.public_ip`): nicht privat, nicht lokal, nicht reserviert, kein Multicast; eine IPv6-Adresse mit eingebetteter
IPv4-Adresse (`::ffff:`, NAT64) zählt nach der eingebetteten. Dasselbe gilt für jedes Ziel einer Weiterleitung. So
spricht der Dienst nie ein Gerät im Heimnetz an, auch wenn eine Quelle dorthin verweist. Tests: Klasse `Heimnetz`.
Grenze: Geprüft wird vor dem Verbinden; ein Name, der zwischen Prüfung und Verbindung anders auflöst, wird nicht erkannt.

### Quellenstand der aktiven Datenbank

Der Neubau speichert seine verwendeten Bauquellen samt CSV-Dateiliste vor dem atomaren Austausch in
`pokeapi.db` (`bauquellen`). Fehlen zuvor verwendete optionale Quellen oder protokollierte Dateien, bleibt die
bisherige Datenbank aktiv. Der nächste Lauf vergleicht mit dem Stand der Datenbank. Ein erstmaliger Import
kann mit einem Teilbestand starten und fehlende Quellen bei ihrer Rückkehr ergänzen. Die
Einstellungen zeigen den übernommenen Stand getrennt von den letzten Netzabrufen. Der Spieldatenexport enthält
die lokalen Living-Form-Dex-Belege, sofern bereits geladen.

## Verbindungstest

Die Zusammenfassung unterscheidet fehlende Test-URLs (HTTP 404), andere Testfehler und durch die
Ruhezeit ausgelassene Abfragen. Diese Werte beschreiben die Testanfragen. Der tatsächlich übernommene
Datenbankstand steht im Kasten „Abgleich“.


Fragt Beispiele aus den Datenquellen ab und beschreibt die Antworten in Gruppen. Ein Server, der nach einer Sperre ruht
(`server:<Name>` in `ruhe.json`), wird nicht gefragt. Bei HTTP 403, HTTP 429 oder einer Prüfseite setzt auch der
Verbindungstest die Ruhezeit; weitere Abfragen an denselben Server werden bis zum Ablauf ausgelassen. Sperre und Pause je Server teilt der
Test mit dem Abgleich (`_host_lock`, `_HOST_LAST`). Verschiedene Server fragt er gleichzeitig an, jeden
Server für sich nacheinander mit Pause (`abruf.DIAG_PAUSE`, sonst `PAUSE`); die Zeilen bleiben in der Reihenfolge der
Abfragen. Der Test läuft im Dienst und geht weiter, wenn die Oberfläche den Reiter wechselt; `GET /api/diag` liefert
den Fortschritt (`gesamt`, `fertig`, `laeuft`) und am Ende Start, Dauer und Zeilen. Ergebnis und Probe-Seiten liegen nur
im Speicher. Dauerhaft gespeichert werden die Ruhezeiten. Jede Abfrage gibt nach 20 Sekunden ohne
Antwort (`DIAG_TIMEOUT`) auf; nach 60 Sekunden insgesamt (`DIAG_LIMIT`) wertet er aus, was bis dahin kam („nur der
Anfang“). Der Abgleich selbst wartet ohne Gesamtlimit, bis eine Datei ganz da ist. Geht 120 Sekunden lang
gar nichts voran (`DIAG_HANG`), endet der Test trotzdem und nennt die hängenden Abfragen. Höchstens sechs Abfragen
laufen gleichzeitig (`DIAG_PARALLEL`); mehr überlastete auf dem Heimserver die Namensauflösung.

- heutige Quellen: GitHub-API, eine CSV der PokéAPI, Showdown, ein Sprite,
- Solo-Erhalt je Edition: [PokeDB-Exportkatalog](https://pokedb.org/data-export/) mit Erkennung relevanter
  Tabellen und direkt verlinkter CSV-/JSON-Adressen, Link zum [Begegnungsschema](https://pokedb.org/editors/docs/data-model/tables/encounters),
  und PokéAPI-Fundorte von Larvitar als Editionsstichprobe. Die Verbindung zum Katalog und die Struktur der Stichprobe
  sind getrennte Befunde. PokeDB-Exporte und deren Inhalt werden in diesem Test nicht heruntergeladen.
- Weitere Proben zum Solo-Erhalt prüfen Editionskennungen und Felder für DLC oder Fremdspiel im komprimierten
  [Living-Form-Dex-Export](https://github.com/luff211/living-form-dex#data-and-accuracy), den Spielindex einschließlich
  Orre und eine Artdatei von [Pelagix](https://github.com/HydrosPlays/Pelagix/blob/main/docs/DATA.md), Wildfang-Abschnitte
  bei [G-Takumi](https://pokemon.g-takumi.com/area/19/) und Editionszweige bei [pokejp](https://github.com/digita-LUNA/pokejp)
  und [pret](https://github.com/pret/pokered). Das [Begegnungsmodul Rot/Blau](https://github.com/Scotts-Thoughts/pokemon-data/blob/main/encounters/by_pokemon/red_blue.js)
  wird als Text nach Editionsfeldern durchsucht. Eine getrennte Probe liest die Originaltabelle für Japanisch Blau.
  Der reguläre Abgleich übernimmt geeignete Wege aus Living Form Dex einmal je Lauf. Der letzte erfolgreiche
  Stand liegt atomar geschrieben in `living-form-dex.json`. Sperren und Lese- oder Schemafehler stehen im Protokoll.
  Der Planer liest den lokalen Stand auch bei ausgefallenem Netz. [Editionsregeln](livingdex.md)
- Pokémon GO (seit 0.88.0, Schlüssel `pokemongo`): veröffentlichte Arten aus den Spieldaten von
  [PvPoke](https://github.com/pvpoke/pvpoke) (`src/data/gamemaster/pokemon.json`, Feld `released`; Ditto und Ninjatom
  fehlen dort und sind in `app/pokemongo.py` ergänzt). Weniger als 500 Arten oder ein ungültiger Eintrag ersetzen den
  letzten Stand nicht. Danach Raids, Eier und Feldforschung von [ScrapedDuck](https://github.com/bigfoott/ScrapedDuck)
  (liest Leek Duck aus, inoffiziell); nur wenn alle drei lesbar sind, ersetzen sie den letzten Stand. Beides liegt in
  `pokemon-go.json`. Wildfänge in GO hängen von Ort und Wetter ab und sind nicht erfasst.
  Seit 0.98.0 läuft dieser Abruf vor dem Bau der Datenbank: Aus derselben Datei kommen die Formen mit GO-Werten und
  Attacken (`pokemongo.formen`), dazu `moves.json` von PvPoke (`pokemongo.attacken`, mindestens 200 Attacken) für das
  Spiel „Pokémon GO“ (`importer._derive_go`, Tabellen `go_form` und `go_attacke`; ändern sie sich, baut der nächste
  Abgleich neu). ScrapedDuck liefert zusätzlich `events.min.json`; Einträge mit Form, WP und Shiny und die Events stehen
  für den Reiter „Aktuell“ in `pokemon-go.json` (`liste`, `events`).
  Seit 0.99.26 kommen nach `moves.json` die Gesamt-Ranglisten der Super-, Hyper- und Meisterliga von PvPoke
  (`src/data/rankings/all/overall/rankings-<grenze>.json`, je 0,4 bis 1,2 MB), gekürzt mit `pokemongo.rangliste` auf
  Wertung, sechs Teilwertungen, Moveset, fünf Paarungen und fünf Konter, in `pokemon-go.json` (`rang`, `rang_stand`).
  Die Detailseite liest sie direkt (`abfragen.go_ligen`), ohne neuen Bau der Datenbank. Eine fehlende Rangliste bricht ab
  und lässt den letzten Stand stehen; weniger als 100 Einträge gelten als unlesbar.
- Items: `items.csv` und `item_flavor_text.csv` der PokéAPI, `items.ts` von Showdown, deutsche Itemnamen aus PKHeX,
- Fundorte aus den Spieldaten: Begegnungsdateien von PKHeX (GPL-3.0) für Legenden: Arceus (mit Alpha und Level
  von–bis, `abruf.pkhex_areas` liest sie), Karmesin/Purpur und Legenden: Z-A, dazu deutsche Ortsnamen, Beherrschung
  und Level-Attacken für Legenden: Arceus,
- Wikis und Datenbanken: PokéWiki (API und Beispielseiten), Bulbapedia, Serebii, Pokémon Database, Map Genie,
- mögliche Quellen zum Testen: Item-Bilder (Serebii, PokéWiki), Kartenseiten von Serebii, GamerGuides (Lager,
  Schnellreise) und Pokébip (Stichwörter und Skripte, als Probe bis 400 000 Zeichen),
- weitere Spieldaten: feste Begegnungen aus den Quelldateien von PKHeX (`importer.pkhex_static`), Werte je Form in
  Legenden: Arceus (Raids in Karmesin/Purpur und Crypto-Pokémon sind eingebaut),
- Bilder und Rufe: schillernde und animierte Sprites, Rufe (PokéAPI-Repos),
- schon geladen, noch ungenutzt: TM, Wesen, Ei-Gruppen, Fangraten, Beeren und EV-Ausbeute in pokeapi.db,
- Kampfdaten: Smogon-Sets (data.pkmn.cc), Smogon-Nutzungsstatistik, `learnsets.ts`, `formats-data.ts`,
  Random-Battle-Sets und `abilities.ts` von Showdown.

Speichert nichts. Wiki- und Datenbankseiten bleiben gekürzt (60 000 Zeichen) als Proben im Speicher;
`/api/diag/proben` lädt sie als JSON herunter, damit sich Leser für neue Quellen bauen lassen.

Seiten, die ihre Daten erst im Browser per Skript laden (Karten im PokéWiki), sieht der Server nur als Hülle. Dafür
gibt es in den Einstellungen das Lesezeichen „Seite untersuchen“ (`probeHelper` in `einstellungen.js`, wie im VR-Navigator):
es läuft auf der fremden Seite, holt die nachgeladenen Daten-Dateien (`performance`-Einträge vom Typ fetch/xhr und
`.json`, höchstens 40 und 6 MB) samt Inhalt, Daten in globalen Variablen, Kartenmarker, Skripte und das HTML und
speichert alles als `pokedex-probe-<Seite>.json`. Benutzername und Schlüssel der Seite werden entfernt.

## Fehlerregister

`app/fehler.py` zählt, was scheitert, ohne den Lauf oder die Ansicht abzubrechen: je Fehler (Quelle, Stelle, Art) ein
Eintrag mit Text, erstem und letztem Zeitpunkt und Anzahl. Höchstens 100 Einträge (`MAX`), die am längsten nicht
aufgetretenen fallen weg. Das Register steht in `fehler.json`, wird gesammelt geschrieben (`SAVE_S`) und übersteht den
Neustart. Den Traceback schreibt es einmal je Eintrag und Start ins Protokoll des Containers.

- Quellen des Abgleichs (`_Source`): Quelle, Server, Art („HTTP 404“, „keine Verbindung“, „gesperrt (HTTP 429)“), als
  Text die zuletzt betroffene Adresse. Ein Statuscode, den der Aufrufer als „gibt es nicht“ erwartet (`absent`), zählt
  nicht.
- Abgleich selbst (`abgleich`): Abbruch des Laufs, verworfene Datenbank, Fehler in einem der parallelen Teile, Zeitplan.
- Abfragen für die Oberfläche (`abfrage`), Karten (`karte`), abgebrochene Anfragen (`server`, Adresse ohne Nummern).
  Hat der Browser die Verbindung schon geschlossen (`BrokenPipeError`, `ConnectionResetError`), ist das kein Fehler und
  der Dienst schickt keine Antwort mehr (0.99.50).
- Kein Fehler (`fehler.fehlt`): „no such table“ und „no such column“ (die Datenbank ist älter als die Version, der
  nächste Abgleich baut sie) und Abfragen, solange es noch keine Datenbank gibt.

Der Server sammelt je Anfrage, was dabei gemeldet wurde (`beginne`, `ende`), und gibt es in der Kopfzeile
`X-Pokedex-Fehler` mit; eine solche Antwort ist nicht zwischenspeicherbar und trägt keinen `ETag`. Anzeige: siehe
`docs/oberflaeche.md`, „Fehler und Hinweise“.

Alle Antworten, die auch ein Gast lesen darf (`GAST_FREI`, `GAST_FREI_MUSTER`), tragen ab 0.99.96 über 1,4 KB einen `ETag` aus ihrem Inhalt (vorher nur
Items, Attacken, Katalog und Karten): Der Browser fragt weiter jedes Mal nach und bekommt 304, solange sich nichts geändert hat. Ausgenommen sind
Zugang, Stände und Lauf (`OHNE_ABLAGE`) und alles, was nur der Admin liest. Gepackt wird ab 1,4 KB statt ab 20 KB (`PACKEN_AB`).

## Statuskarte

`app/statuskarte.py` (`/api/statuskarte`) fasst den Betrieb für die Karte oben in den Einstellungen zusammen: Abgleich
und nächster Lauf, letzter Stand je Quelle (aus `sync.json`), laufende Ruhezeiten, die zehn jüngsten Einträge des
Fehlerregisters (Quelle, Zeitpunkt, Art, Anzahl), freier Platz, Größe von `pokeapi.db` und `user.db`, Arbeitsspeicher
des Dienstes (jetzt aus `/proc/self/status`, Spitze seit dem Start), Version von Anwendung und Daten, letzte tägliche
Sicherung und das Ergebnis des letzten Wiederherstellungstests (`wiederherstellung.json`, siehe unten). Die Antwort
braucht kein Netz und zählt den Datenordner nicht: dessen Größe steht nur darin, wenn `/api/speicher` ihn vor kurzem
gezählt hat (`abruf.disk_known`, gilt fünf Minuten und nur für denselben Datenordner); sonst gilt die Zählung am Ende des
letzten Abgleichs (`datenordner` in `sync.json`, ab 0.99.78).

Sind auf dem Laufwerk weniger als 2 GB frei (`abruf.FREI_KNAPP`), überspringt der Abgleich Bilder und Karten und schreibt es ins
Protokoll; Spieldaten und Sicherungen laufen weiter. Über allen Ansichten steht dann ein Hinweis (`platz_knapp` in `/api/meta`).

Der Gesamtstatus ist die schlechteste Stufe der Gründe; jeder Grund steht als Satz in der Karte.

| Lage | Stufe |
|---|---|
| noch keine Spieldaten; Datenbank aus einer älteren Version (`importer.VERSION`) | Einschränkungen |
| letzter Abgleich von einem Neustart unterbrochen | Einschränkungen |
| letzter Abgleich mit Fehlern beendet | Fehler |
| eine Quelle mit Problem beim letzten Abgleich; eine Quelle ruht | Einschränkungen |
| mindestens ein Eintrag im Fehlerregister | Fehler |
| weniger als 2 GiB frei auf dem Laufwerk des Datenordners | Einschränkungen |
| weniger als 500 MiB frei | Fehler |
| `user.db` vorhanden, aber keine Sicherung oder die jüngste älter als zwei Tage | Einschränkungen |
| letzter Wiederherstellungstest gescheitert | Fehler |
| offener Hinweis des Wächters („Anpassung nötig“) | Einschränkungen |

Das Fehlerregister zählt auch, was beim Aufbau eines Zwischenspeichers scheitert (Spieldaten beim Start, zusammengeführte
Karten): Solange der Eintrag steht, zeigt die Karte „Fehler vorhanden“, nicht nur die eine Anfrage, die ihn auslöste.
Liest die Karte selbst etwas nicht (etwa den freien Platz), meldet sie es ins Register und kommt trotzdem.

Angenommen, nicht gemessen: die Grenzen für den Platz (2 GiB reichen für einen Neubau der Datenbank und neue Kacheln,
500 MiB nicht mehr sicher) und zwei Tage für die Sicherung (sie läuft täglich; ein ausgefallener Tag ist noch keine
Einschränkung).

## Wächter „Neu in den Quellen“

`app/waechter.py` (seit 0.99.28) prüft am Ende jedes Abgleichs, ob die Quellen etwas liefern, das der Pokédex noch nicht
kennt, und hält das als Hinweis in `waechter.json` fest. Die Statuskarte zeigt offene Hinweise unter „Anpassung nötig“;
„erledigt“ (`POST /api/waechter/erledigt`, ein Schlüssel oder alle) nimmt sie heraus. Jeder Befund hat einen festen
Schlüssel und erscheint nur einmal; ein neuer Stand (etwa eine weitere neue Art) ist ein neuer Befund.

Verglichen wird ein Schnappschuss mit dem des vorigen Abgleichs:

| Befund | Woher | Was zu tun ist |
|---|---|---|
| Spiel ohne Spielprofil | Tabelle `spiel` (PokéAPI, eigene Spiele) | Eintrag in `app/spiele.py` (auch im Fehlerregister) |
| höchste Art größer als vorher | Tabelle `form` | Spielprofil, Planer, HOME-Boxen prüfen |
| neue Attacken in GO; Attacken ohne Attacke der PokéAPI | `go_attacke` | Wirkung prüfen; Zuordnung in `pokemongo.ATTACKE` |
| mehr veröffentlichte Arten in GO | `pokemon-go.json` (`arten`) | nur zur Kenntnis |
| Regel bei Showdown neu oder geändert (Champions) | Tabelle `extra`, `mod_regeln_offen` | Programmtext lesen, `extra/champions_regeln.json` anpassen |
| Regelwerk abgelaufen, Smogon führt ein neueres, oder die angenommene Saison läuft über 35 Tage (Champions) | `extra/regelwerke.json`, Name des Formats in `smogon.json` und `smogon_einzel.json` | Regelwerk und Saisons eintragen |
| Rangliste einer Liga fehlt | `pokemon-go.json` (`rang`) | Abruf prüfen |
| eine Zahl fällt unter 90 % des vorigen Stands | Formen (PokéAPI, GO), Arten in GO, Einträge je Rangliste | Format der Quelle prüfen |

Beim ersten Lauf ohne vorigen Stand meldet er nur, was für sich gilt (Spiel ohne Profil, Attacke ohne Namen). Nicht
geprüft: neue Editionen in der Living Form Dex (die meldet schon der Abruf als Fehler), neue Formate bei Showdown, neue Cups in GO. Die Grenze von 90 % ist angenommen.

## Wiederherstellungstest

`app/wiederherstellung.py` prüft einmal im Monat, ob sich die jüngste tägliche Sicherung (`sicherung/user-JJJJMMTT.db`)
zurückholen lässt. Der Zeitplan (`abruf.scheduler`) startet ihn nach der täglichen Sicherung, wenn es eine Sicherung gibt
und der letzte Test fehlt oder 30 Tage alt ist (`faellig`, `ABSTAND`), nach einem gescheiterten Test schon nach einem Tag
(`ABSTAND_FEHLER`, dann mit der nächsten Sicherung); „jetzt prüfen“ in der Statuskarte
(`POST /api/wiederherstellung`) startet ihn von Hand.

1. Die Sicherung wird nur lesend geöffnet (`mode=ro`) und mit dem SQLite-Backup in einen temporären Ordner kopiert
   (`/tmp`, im Container ein tmpfs), danach ist der Ordner wieder weg. Während der Kopie schreibt niemand eine Sicherung
   (`db.sicherung_lock`, auch in `db.backup`).
2. An der Kopie: `PRAGMA integrity_check` muss „ok“ melden.
3. `db.migrate` an der Kopie: Sie lädt wie `user.db` nach einem Update (fehlende Tabellen und Spalten der jetzigen
   Version kommen dazu, nur in der Kopie).
4. Lesen wie die Anwendung: jede Tabelle zählen, die JSON-Spalten von `team` und `kampf` zerlegen.
5. Dasselbe mit der jüngsten Sicherung jedes Kontos (`sicherung/konten/`, `app/kontensicherung.py`). Scheitert eine, nennt das
   Ergebnis das Konto.

`user.db`, die Sicherungen und der übrige Datenordner bleiben unberührt (Test: Inhalt und Zeit jeder Datei gleich).
Geschrieben wird nur `wiederherstellung.json`: Zeit, Ergebnis (`ok`), ein Satz (bei Erfolg die gezählten Einträge, sonst
der Grund), die geprüfte Datei und die Dauer. Taugt die Sicherung nicht (keine Datenbank, verletzte Integrität, nicht
lesbare Einträge), steht das nur im Ergebnis; die Statuskarte zeigt dann „Fehler vorhanden“. Scheitert der Test selbst
(etwa kein Platz im temporären Ordner), steht das zusätzlich im Fehlerregister. Ohne Sicherung gibt es keinen Test und
kein Ergebnis.

## Leistungstest

`app/leistung.py` misst auf Klick („messen“ in der Statuskarte, `POST /api/leistung`) am laufenden Dienst. Er fragt die
eigene Schnittstelle über `127.0.0.1` und den Port dieses Servers (`Handler.MIT_PORT`: der Port kommt vom Server, nie aus
der Anfrage), also auf dem Weg der Oberfläche mit JSON und Packen; nach außen geht nichts.

- Wege (`wege`): Pokémon-Liste, Attacken, Detailseite und Attacken eines Pokémon, Items, Typen, „Was fehlt mir noch“,
  Metadaten, Statuskarte. Spiel ist das in der Oberfläche gewählte (sonst das neueste), das Pokémon das erste der Liste.
- Je Weg die erste Antwort im Test und der Median von drei weiteren (`WIEDERHOLUNGEN`), Größe ausgepackt und übertragen
  (ab 1,4 KB gepackt). Ein Weg, der scheitert (Status nicht 200, Zeitlimit 120 s), steht mit Status und Meldung im
  Ergebnis; `ok` ist dann falsch, der Test läuft weiter.
- Arbeitsspeicher vorher und nachher (`/proc/self/status`), Spitze seit dem Start, Rechenzeit des Prozesses während des
  Tests (`os.times`, alle Fäden, also auch die, die die Anfragen beantworten), Kerne und Last. Die Rechenzeit ist nur
  so genau, wie das System sie zählt; andere Anfragen zur selben Zeit zählen mit.
- Wie lange das letzte Laden der Spieldaten in den Speicher dauerte (`abfragen.ladezeit`, beim Start oder nach einem
  Abgleich).
- Schreibtest: 100 erfundene Teams, jedes für sich gespeichert, in einer temporären Datenbank in einem temporären
  Ordner im Datenordner (`.leistung-…`, dasselbe Laufwerk wie `user.db`); danach ist der Ordner wieder weg.

Nicht während eines Abgleichs und nie zwei zugleich (Antwort 400 mit Grund), ohne Spieldaten nicht. `user.db` wird
nicht geschrieben (Test: Inhalt und Zeit gleich); kein Neustart, kein Docker-Socket. Karten öffnet der Test nicht: Das
Zusammenführen schriebe den Kartencache. Das Ergebnis steht mit Version, Datenstand und Zeit in `leistung.json` (die
letzten zehn, das jüngste zuerst); die Statuskarte zeigt das jüngste.

## Karten vorbereiten

Nach dem Start und nach jedem Abgleich bereitet der Server die Karten eines Spiels vor (`server._warm_loop`,
`_prewarm`): das Spiel, dessen Kartenliste die Oberfläche zuletzt geholt hat (`map_need`, `bedarf.json`). Ohne
gemerkten Bedarf bereitet er nichts vor; das erste Öffnen der Karten stößt das Vorbereiten an und merkt den Bedarf.

## Gegenprüfung

Beim Bau vergleicht der Importer Basiswerte, Typen und Attackenwerte mit Showdown (Tabelle `pruefung`). Jede
Abweichung steht unter Einstellungen → „Zu erledigen“; deine Wahl liegt in user.db (`entscheidung`) und bleibt
über neue Abgleiche erhalten.
