# Living-Dex-Planer

## Ausgangsstand und Dateninventar

Ausgangsbasis war `50295b1` (0.75.0, HOME-Boxen). Auf GitHub waren die
[PR-Tests](https://github.com/GreenkeeperX/pokedex/actions/runs/44606376285/job/135851057274)
und der [Image-Lauf für main](https://github.com/GreenkeeperX/pokedex/actions/runs/44606558238) grün.
Der Ausgangsstand bestand außerdem lokal mit einer echten Spieldatenbank und Chromium.

| Bestand | Verwendbarkeit und Grenze |
|---|---|
| `versions`, `version_names`, `spiel` | Stabile Editions- und Gruppenschlüssel. Der Import fasst Titel in `spiel` nach `version_group` zusammen. Der Planer liest die Einzeleditionen aus den Rohdaten. Neue Wiederveröffentlichungen brauchen eigene Schlüssel, bevor sie als eigene Transferquelle dienen können. |
| `pokemon_species`, `pokedexes`, `pokemon_dex_numbers`, `pokedex_version_groups` | Art-Nenner und positive Einträge je importiertem Dex. Schwesterversionen nutzen dieselben Gruppendexe. Die nationalen Einträge werden beim Zähler ausgelassen, die Art-IDs des Imports bilden den Nenner. |
| `spiel_form`, `D.in_game`, `D.in_dex` | `_derive_spiel_form` ordnet Arten der Regional-Dexe anhand von Lernlisten oder Standardformen zu. Ohne Regionaldex verwendet es Lernlisten und leere Dexnummern. Mehrfachzugehörigkeiten gehen in dieser Ansicht zugunsten der ersten Dexnummer verloren. Diese Daten beantworten keine Fragen zum selbstständigen Erhalt, zur Lagerbarkeit oder zum Transfer. |
| `encounters`, `fundort`, `tauschliste` | PokéAPI-Begegnungen können eine konkrete `version_id` haben. Die PKHeX-Tabelle `fundort` und die Tauschliste können Einträge mit unvollständiger oder gruppenweiter Editionszuordnung enthalten. Eine fehlende Zeile belegt keine Exklusivität. |
| `fundort_edition` | Seit Importer 28 hält der Import reguläre PKHeX-Fundortbelege aus getrennten Dateien für Strahlender Diamant und Leuchtende Perle fest. Ältere Spieldatenbanken erhalten diesen Bestand beim nächsten erfolgreichen Abgleich. |
| `pokemon_evolution` | Strukturierte Entwicklungsregeln. In die Rechnung „Erhältlich“ fließen eindeutig versionierte Level-Regeln ohne zusätzliche Bedingungen ein. Der jeweilige Editionsstand und die Verfügbarkeit einer Vorstufe sind Voraussetzung. |
| `shinysperre` | `_derive_shiny` importiert aus Bulbapedia Regeln je Spiel/Form. `tausch` und `nie` beschreiben den eingelesenen Kontext. Eine fehlende Regel belegt weder selbstständigen Shiny-Erhalt noch globale Verfügbarkeit. |
| `home_boxen`, `lagerbar`, `/api/uebertragen` | Virtuelle Einteilung und HOME-Formregeln. Quellen und offene optische Formen stehen in [Formeln](formeln.md#home-boxen). Übertragen verschiebt App-Marken. Die Route verfügt über keine vollständige Prüfung der Herkunft oder Spielkompatibilität. |
| `gefangen`, `schillernd` | Marken je Spiel/Form. Shiny setzt auch Gefangen. Daraus lassen sich weder zwei physische Exemplare noch Herkunft, Belegung eines realen Platzes oder Benutzerprofil ableiten. |

Die Rohdaten folgen dem bestehenden [PokéAPI-Import](https://github.com/PokeAPI/pokeapi/tree/master/data/v2/csv).
Der Sinnoh-Abgleich bezieht weiterhin dieselben PKHeX-Dateien. Der Importer speichert die bereits getrennt heruntergeladenen
Sinnoh-Begegnungen zusätzlich pro Edition. Für Paldea übernimmt der Abgleich die Editions- und DLC-Kennungen aus Living Form Dex.

## Vertrag und lokale Bedienung

`GET /api/livingdex` liefert den Katalog aus einer lesenden SQLite-Sicht. Ohne Spieldaten antwortet die API mit 404.
Auswahlparameter im Aufruf ergeben 400. Die Oberfläche erkennt Editionsschlüssel anhand des
Katalogs. Die Editions- und DLC-Auswahl bleibt im Browser. Beim Abwählen einer Edition wird ihr DLC abgewählt. Persönliche App-Marken liegen außerhalb dieses Vertrags.

„Arten nach Generation“ (darin die Liste aller Arten mit Status und Erhaltsweg), die Editionsauswahl und die Schwestergruppen beginnen mit der neuesten Generation.
Unter der Hauptspalte folgen „Lagern“ (Platzbedarf, Boxen- und Transferplan), „Shiny-Ziele je Edition“, „Plan sichern und einlesen“
und „Quellen und Datenstand“ (mit dem Besuch in Champions). Gefangen- und Shiny-Marken einzeln zeigen die HOME-Boxen und der Fortschritt;
der Planer nennt davon nur die Zahl.
Käufe ergänzen erhältliche Arten (ohne Events) zum Bestand aus gewählten Editionen und aktiven Zusatzwegen. Der
optionale 3DS-Ausgangsbestand setzt die Nationaldex-Arten 1 bis 807 als vorhanden voraus. Meltan und
Melmetal kamen erst danach hinzu. Die Annahme gilt für die Artenrechnung und trägt keine persönlichen
Sammlungsmarken ein. Die Gesamtansicht kann zusätzlich Spielstand-Boni,
Internet-Aktionen und frühere Eventverteilungen bis einschließlich 3DS berücksichtigen. Spielstand-Boni setzen
die gewählte Partneredition auf derselben Konsole voraus. Datierte Aktionen gelten ab Beginn bis ausschließlich
zum angegebenen UTC-Ende. Bei Geheimgeschenken ohne bekannte Frist wird der Empfang vorausgesetzt.
Das Eventarchiv wird standardmäßig eingerechnet und lässt sich neben den anderen Zähloptionen bei der Kaufempfehlung umschalten. Bis zum ersten erfolgreichen Archivabgleich gilt der mitgelieferte Stand.
Es zählt bestätigte beendete Verteilungen mit passender Editionskennung. Regionen und einzelne damalige Teilnahmen
werden nicht persönlich erfasst. Mew zählt bei den belegten historischen Verteilungen in Rot, Blau, Gelb und den japanischen Originalausgaben. Ein fehlender Eintrag lässt die Verfügbarkeit offen. Das Archiv erfasst Erhaltsbelege. [Japanische Mew-Verteilung](https://www.nintendo.com/de-de/iwata_asks/interview_16288/16288.html) · [Archivierte Mew-Verteilungen](https://bulbapedia.bulbagarden.net/wiki/Mew_(Pok%C3%A9mon)#Event_distributions).

Der Abgleich liest den PokéPortal-Index und die verlinkten englischen Ankündigungen für Windewoge und Eisenblatt.
Die Veröffentlichungszeit im Index und das Fangfenster auf der jeweiligen Meldungsseite sind getrennt.
Das Ende der veröffentlichten letzten Minute ist die exklusive UTC-Grenze. Eine angekündigte Neuauflage braucht
kein Update des Planers. Bei einem Ausfall bleibt der frühere Stand mitsamt den ursprünglichen Zeitgrenzen erhalten.
Redaktionelle Spielstand-Boni und Geheimgeschenke stehen weiterhin in `extra/livingdex_regeln.json`.
[PokéPortal-Nachrichten](https://sv-news.pokemon.co.jp/en/list).

- `editionen`: stabile `id`, Datenbankgruppe `spiel`, Name, Generation, optionale lokale `cover`-Adresse und
  `dex` als sortierte Art-IDs. `dex_luecke` zeigt fehlende Zeilen eines zugeordneten Basis-Dexes an. Ohne verwertbare
  Dex-Zeilen ist `dex` null. Solche Editionen bleiben auswählbar.
- `dlc`: optionales editionsgebundenes Paket mit ID, Name und eigener Dex-Menge. `luecke` zeigt an, dass wenigstens
  einer der erwarteten Teil-Dexe fehlt. DLC-Gebietsdexe zählen nur bei aktiver Basis und aktivem Paket, auch wenn
  PokéAPI sie gleichzeitig der gemeinsamen Basisgruppe zuordnet.
- `arten`: Art-ID und Anzeigename, ursprüngliche Generation, verlinkbare repräsentative Form-ID oder null.
- `fang` in Edition und DLC: bestätigte Arten aus importierten PokéAPI-Begegnungen per `version_id`. DLC-Versionen
  sind an die konkrete Edition gebunden. Bei Basis und DLC zählen nur ausgewählte normale Fangmethoden mit positivem
  Slot und ohne ungeprüfte Voraussetzungen. Zeit, Wetter, Saison, Schwarm und Radar können als belegte Bedingungen
  einfließen. Fehlt die Bedingungstabelle, werden nur Zeilen ohne Bedingung gewertet.
- `fang_pkhex`: Arten aus den parallel gespeicherten regulären Sinnoh-Fundorten. `belege`: redaktionell geprüfte
  positive Artbelege mit Titel, URL, Geltungsbereich und Erhaltsweg aus `extra/livingdex_belege.json`. Die belegten
  wilden Gruppen von Legenden: Arceus und Legenden: Z-A lassen sich direkt dem jeweiligen Basisspiel zuordnen.
- Ein redaktioneller `belege`-Eintrag mit `von` setzt eine Ausgangsart für eine Entwicklung oder einen Tausch mit einer Spielfigur voraus. Diese Art muss in der gewählten Edition
  erreichbar sein. Die Bedingung steht im Weg. In Karmesin und Purpur führt der Fang von Gierspensts Truhenform
  über 999 Münzen und einen Levelaufstieg zu Monetigo.
  [Offizielle Pokémon-Quelle](https://press.pokemon.com/en/OVER-ONE-THOUSAND-POKEMON-ACROSS-THE-FRANCHISE-NOW-DISCOVERED).
- `belege` in Basis und DLC enthält auch die Wege aus Living Form Dex, nach Edition, benanntem DLC-Teil
  und Methode gruppiert. In Orre wird bei Crypto-Pokémon die gespeicherte Form in eine Art aufgelöst.
  Die Crypto-Nummer bezeichnet den Begegnungseintrag. Sie ist keine Nationaldexnummer.
- `nester` in Basis und DLC enthält eigene Dyna-Raids aus der exakten PokéAPI-Edition mit positivem Gewicht und
  ausdrücklich normalem oder seltenem Nest. Sondertabellen und zusätzliche Voraussetzungen bleiben ausgeschlossen.
  Abgleich 08.12.2026 mit dem PKHeX Raid Plugin (RaidTables.cs, das auch `app/raidnester.py` liest): Die Naturzone hat
  dort wie hier 346 Arten je Edition; die Arten der DLC-Nester sind ebenfalls alle gezählt, vier davon (Rotomurf,
  Stalobor, Frubberl, Knapfel) schon im Grundspiel. Es fehlen nur Event-Raids (Wild Area News). Test
  `test_livingdex_galar_nester_vollstaendig` (mit `POKEAPI_DB`).
- `zuchtwege` enthält mögliche Eltern und Zielarten aus belegten Paldea-Zuchtzeilen. Ein Weg zählt erst, wenn
  sowohl Ditto als auch das zuchtfähige Elternteil im selben Editions- und DLC-Kontext erreichbar sind.
- `starter` und `geschenke`: konkrete Starter- und Geschenkrouten aus bekannten Spielorten der PokéAPI. Die
  Positivliste schützt vor Spielstandboni anderer Titel und zeitlich begrenzten Geschenken. DLC-Geschenke
  bleiben an ihren Editions- und DLC-Kontext gebunden.
- `levelwege`: Kanten aus Art der Vorstufe, Zielart und Level. Einfache Levelregeln ab ihrer belegten Einführung
  werden nur für Zielarten im aktiven Dex-Kontext ausgegeben. Ein Dex-Eintrag allein ist dabei keine Erhaltsroute.
  Mehrdeutige Formzuordnungen, Tausch- und Itembedingungen bleiben offen.
- `quelle`, `datenstand`: Herkunft und Datum der lokalen DB-Datei in UTC. Der genaue Quell-Commit, der Patchstand
  und die Vollständigkeit einzelner importierter Dex-Listen gehen daraus nicht hervor.
- `exportstand` und `exporthash` bezeichnen den letzten übernommenen Living-Form-Dex-Export (Abrufzeit in UTC,
  erste 16 Stellen des SHA-256). Vor dem ersten erfolgreichen Abruf sind beide leer.
- `formen`, `home` und `sperren` liefern die vorhandenen Formen, HOME-Pläne und formgenauen Shiny-Sperren des Imports.
  `regeln` enthält die getrennten Belege für garantierte Shiny-Wege, Transferrichtungen und Champions-Besuche.
  `hinweise` der Edition gruppiert ausgeschlossene oder ungeprüfte Wege aus dem Export nach Basis und DLC.
  `unbekannt` führt Dimensionen auf, deren vollständiger Belegbestand noch aussteht.

Ergebnisse zählen jede Art mit wenigstens einem positiven Eintrag einmal. Fehlen aktive Dex-Daten ganz oder teilweise,
bleiben Arten ohne Treffer ungeklärt. Bei vorhandenen Listen bedeutet „Kein Eintrag im Import“ das Fehlen in diesen
Listen. Es ist kein belegtes Nein im Spiel. Die Übersicht zeigt dies auch für die Listen einzelner Generationen und
berücksichtigt keine Besitzmarke bei der theoretischen Auswahl. Die Tabelle nennt die Editionen mit Treffer, hat
Sortierung, Statusfilter, Seitennavigation und Links zu vorhandenen Detailseiten.

Die Detailseite im Spiel Pokémon HOME (Profilfeld `sammlung`) nutzt dieselbe Rechnung: je Edition die Wege aus
`livingDexSoloarten`, getrennt nach deiner Auswahl und den übrigen Editionen; ein DLC zählt dort, wenn die Edition nicht
gewählt ist oder du ihn gewählt hast. Darunter stehen die Sonderwege der Art (Events, Boni, Aktionen).

„Erhältlich je Edition“ berechnet erst jede gewählte Edition für sich. Belegte Fänge und Spielgeschenke sind
Startpunkte für einfache Level-Entwicklungen, deren Ergebnisse wieder als Vorstufen dienen können. Zeilen der PokéAPI
für eine Regionalform (`required_pokemon_form_id`, `evolved_pokemon_form_id`, `region_id`) gelten nur für diese Form
und bleiben bei der Artregel außen vor. Editionsgebundene Level-Entwicklungen ohne Kennung in der PokéAPI
(Solgaleo und Lunala) und Gebiete, die nur nach einer Verteilung erreichbar sind (Veränderungshöhle in
Feuerrot/Blattgrün), stehen im Spielprofil (`PLANER_LEVEL_EDITIONEN`, `PLANER_EVENTGEBIETE`). Danach werden
die Artenmengen der gewählten Editionen vereinigt. Belegte Starteralternativen zählen über mehrere Durchläufe
derselben Edition, solange „Mehrere Durchgänge je Edition“ gewählt ist (Standard).

### Durchgänge (seit 0.99.0)

Eine Entweder-oder-Wahl gibt in einem Durchgang nur eine ihrer Arten. Jede Edition liefert ihre Wahlen in `wahlen`:

- Starter aus der PokéAPI (`gift` am Starterort, `LIVINGDEX_STARTERORTE`), getrennt nach Region
  (`LIVINGDEX_STARTERREGIONEN`); nur zwei oder mehr Starter derselben Region an einem Ort sind eine Wahl. Psiana und
  Nachtara in Colosseum sind keine.
- gepflegte Wahlen in `extra/livingdex_wahlen.json`, je mit Quelle (Bulbapedia: „List of mutually exclusive Pokémon“,
  „Gift Pokémon“ und Einzelseiten; Serebii) und wörtlichem Beleg, Zeitpunkt (`zeit`: start, story, liga) und Ort (`wann`).
  Generation 1 (ohne Zucht): Starter mit allen Stufen als eine Wahl aus neun (Rot, Grün, Blau), in Gelb je Starterlinie eine
  Stufe, Fossil im Mondberg mit Entwicklung (vier Arten), Evoli oder eine seiner drei Entwicklungen, Kicklee oder Nockchan.
  Gold/Silber: Feuer-, Wasser-, Donner- und Blattstein (je eine Art je Stein). Rubin/Smaragd: Mondstein (Piepi oder Eneco),
  Fossil auf Route 111 (Rubin, Saphir), Latias oder Latios (Smaragd). Feuerrot/Blattgrün: Fossil, Kicklee oder Nockchan, Starter
  mit dem legendären Tier für Celio als Bündel. Platin: Fossil nach der ID-Nummer. HeartGold/SoulSilver: Kanto-Starter von
  Eich, Hoenn-Starter von Troy. Schwarz/Weiß: Starter mit Affe im Traumhof als Bündel, Fossil im Wüstenpalast. Schwarz 2/Weiß 2:
  Tausch mit Yancy oder Curtis (drei Arten als Bündel). X/Y: Kanto-Starter von Platan, Fossil in der Glanzgrotte, Starter mit dem
  Tausch von Sannah als Bündel, legendärer Vogel. Smaragd und ORAS: Johto-, Einall- und Sinnoh-Starter von Birch. XD: Evoli und
  Blattstein. Strahlender Diamant/Leuchtende Perle und Karmesin/Purpur: Starter (die PokéAPI hat dort keine Begegnungen).
  Erweiterungspass von Schwert/Schild: Bisasam oder Schiggy im Meisterdojo, Regieleki oder Regidrago, Polarross oder Phantoross,
  Alola-Starter der Digda-Suche (hängt am Galar-Starter, Bündel mit `ersetzt`).
- Formwahlen (`form`): Wulaosu (Fokussierter oder Fließender Stil, nur ein Dakuma je Spiel) und Galar-Lahmus oder
  Galar-Laschoking (Legenden: Z-A ohne Mega-Dimension). Sie ändern keine Art; der Plan nennt sie je Edition.
- Kopplungen ohne Beleg stehen in `kopplung`: welcher Vogel in X/Y zu welchem Starter gehört, ist nicht belegt.
- Ein Bündel ersetzt die Starterwahl seiner Edition, eine gepflegte Wahl dieselbe Starterwahl der PokéAPI; ein Bündel aus
  dem Erweiterungspass ersetzt sie nur mit DLC (`ersetzt`). Die Arten der Wahlen zählen als Erhaltsweg.
- Ziel (`#ld-ziel`, Entscheidung 08.12.2026): Living Dex (Standard, jede Art gleichzeitig besitzen) oder Pokédex (jede Art
  registrieren). Wahlen mit `linien` (Generation 1 und XD, ohne Zucht) bieten für den Pokédex je Linie eine Option, weil eine
  entwickelte Art Vor- und Endstufe registriert; für die Living Dex bleibt jede Stufe eine eigene Option.
- Ab wann ein Spielstand Pokémon abgeben kann, steht je Edition in `abgabe` (Bulbapedia „Link trade“); der Plan nennt es bei
  mehreren Durchgängen.

Nicht aufgenommen, weil die anderen Optionen später doch erhältlich sind oder die Edition sie festlegt: Fossil in Smaragd
(nach der Liga in der Wüstenunterführung), Fossilien in Schwarz 2/Weiß 2 (Einkaufsmeile), Kicklee/Nockchan in Let's Go
(Siegesstraße), Starter in Legenden: Arceus (von Laventon nach dem Abspann) und Legenden: Z-A (Wildzone 20 nach dem Abspann),
Fossilien in Diamant/Perl, Strahlender Diamant/Leuchtende Perle, Omega Rubin/Alpha Saphir, Sonne/Mond; Latios/Latias in
Rubin/Saphir und ORAS, Koraidon/Miraidon.

`livingDexDurchgaenge` rechnet so: Eine Art braucht keinen Durchgang, wenn eine gewählte Edition sie ohne Wahl bietet
(Rechnung je Edition ohne alle Wahlarten) oder, mit „Vollständige Sammlung bis 3DS“, wenn sie bis Zeraora reicht (`vorhanden`,
seit 0.99.16; Sammlungsmarken bleiben unberührt, Entscheidung 08.12.2026). Bietet eine Edition dann nichts außerhalb des
Bestands, entfällt sie ganz (`entfallen`, seit 0.99.23, Entscheidung 08.12.2026: alle Editionen bis 3DS ohne Durchgang; die Regel
folgt den Daten, daher fallen auch Let's Go und Strahlender Diamant/Leuchtende Perle weg). Die übrigen Arten verteilt der Plan auf die Durchgänge der Editionen, die sie
anbieten, zuerst die Arten mit den wenigsten Angeboten, zuerst in freie Plätze vorhandener Durchgänge, sonst mit einem
weiteren. Bieten mehrere Editionen eine Option, gewinnt (seit 0.99.4) der Ort ohne weiteren Durchgang, dann der mit der
kleinsten zusätzlichen Spieltiefe (Spielbeginn 1, Geschichte 2, Liga 3; Durchgang 1 zählt als ganz gespielt), dann die
Edition mit weniger Durchgängen. Jede Wahl belegt ihre Durchgänge von vorn, späte Wahlen teilen sich also Durchgänge. Das ist
eine Näherung; bei den heutigen Wahlen (gleiche Arten in Schwesterausgaben) trifft sie die kleinste Zahl. Ein Durchgang endet
nach seiner spätesten Wahl (`zeit`) und frühestens, wenn der Spielstand abgeben kann (`abgabe`); Durchgang 1 wird ganz gespielt; „allein“ ist dieselbe
Rechnung nur mit dieser Edition. Ohne „Mehrere Durchgänge je Edition“ zählt je Edition nur, was der erste Durchgang wählt; die Linie der übrigen
Arten fehlt dann mit (`ausschluss`). Seit 0.99.6 lässt sich der Plan abarbeiten: je Durchgang ein Haken
(`livingDexDurchgangErledigt`, „Edition|Durchgang“; seit 0.99.16 zeigt `livingDexLaeufe` je Edition die früh abgebrochenen
Durchgänge vor dem ganzen, gespeichert bleibt der Index), je Wahl eine Auswahl der Option (`livingDexDurchgangFest`,
{"Edition|Wahl": {Durchgang: Option}}). Feste Optionen stehen vor der Verteilung, abgehakte Durchgänge legen ihre Wahlen fest;
beides steht in der Sicherung des Plans. Die Kaufhilfe zählt weiter alle Wahlen.

Tauschware (seit 0.99.46, Wunsch User 08.12.2026, Option „Tauschware für Tausche mit anderen einplanen“, Standard an): Fehlt
die Schwester-Edition (gleiches `spiel`) in der Auswahl, kommen ihre Legendären (`legendaer` aus `pokemon_species.is_legendary`),
die keine gewählte Edition bietet, nur über einen Tausch mit anderen Menschen. Dafür bietet man meist ein eigenes Legendäres an,
das die Schwester nicht hat. Legendäre gibt es je Spielstand einmal und sie schlüpfen aus keinem Ei; je Tauschrunde (je eines
der eigenen gegen je eines der anderen, `runden` = aufgerundet gesuchte durch gebotene) braucht es also einen weiteren Durchgang
bis zum Fang (Pseudo-Wahl „Tauschware“, `tauschware` je Edition im Ergebnis). Durchgang 1 behält sein Exemplar. Wann das
Legendäre im Spiel kommt, ist nicht hinterlegt; der Haltepunkt heißt deshalb „bis … gefangen ist“ (Spieltiefe Geschichte).
Annahme: Wer tauscht, will Gleichwertiges; das ist Brauch, keine Spielregel.
Andere Exklusive ohne Zucht (geprüft 08.12.2026 über alle Editionspaare: Arten der Ei-Gruppe „Unbekannt“ ohne Baby-Pokémon)
sind nur Ultrabestien und Paradox-Pokémon; von ihnen liefert ein Spielstand ein zweites Exemplar (Ultra-Taskforce in
Sonne/Mond, Ultrapforten und Poni-Hain in Ultrasonne/Ultramond, Zone Null in Karmesin/Purpur). Sie brauchen keinen weiteren
Durchgang; der Plan nennt sie als Hinweis (`regeln.tauschexemplare` mit Beleg, `zweites` je Edition im Ergebnis, seit 0.99.49).
Koraidon und Miraidon gibt es nach dem Abspann ein zweites Mal, doch das Reit-Exemplar lässt sich nicht tauschen; deshalb
bleibt dort der weitere Durchgang.

„Laut Plan“ (seit 0.99.46): In der Ansicht „Erhaltswege“ steht je Art, wie sie laut Durchgangsplan kommt: aus der Wahl in
Edition und Durchgang (Nummer in Spielreihenfolge), als Entwicklung einer gewählten Art (mit Zucht: Ei züchten und das Junge
entwickeln, die gewählte Vorstufe bleibt; ohne Zucht im Spielprofil verbraucht das Entwickeln die Vorstufe) oder als Tauschware
und Tauschziel. Die Vorstufen kommen aus den Levelwegen der Editionen.

Geklärt am 08.12.2026 (Auftrag User, alle früher offenen Punkte):
- Yancy und Curtis (Schwarz 2/Weiß 2): Yancy ruft bei männlicher Spielfigur an, Curtis bei weiblicher (Bulbapedia „Yancy“);
  dazu gehört Schalellos Westmeer (Yancy) oder Ostmeer (Curtis).
- Feuerstein in XD: zwei Steine (M.S. Libra und eine Wahl im Hafen von Gateon), also höchstens zwei von Vulnona, Arkani und
  Flamara; jetzt eine Wahl „Zwei Feuersteine“ mit Hinweis, dass Flamara einen der Steine braucht.
- Regigigas: Seit 0.99.22 kennt der Katalog Voraussetzungen fester Begegnungen (`voraussetzungen` in
  `extra/livingdex_regeln.json`): in Schwert/Schild mit der Krone-Schneefelder alle fünf Regis, in ORAS und Strahlender
  Diamant/Leuchtende Perle Regirock, Regice und Registeel. Weil Regieleki und Regidrago eine Wahl sind, zählt Regigigas dort
  nur mit „Mehrere Durchgänge je Edition“ (über HOME zwischen den Spielständen).
- `abgabe` für Ultrasonne/Ultramond (Festival-Plaza beim ersten Pokémon-Center, Route 1), Karmesin/Purpur (Poké-Portal in Los
  Platos) und Legenden: Z-A (Hauptmission 3 bei Mabel).
- Bewusst keine Wahl: Perlu als Schmerbe oder Saganabyss (in Rubin/Saphir/Smaragd nur Abyssalzahn oder Abyssalschuppe in
  Graphitport; die Entwicklung braucht ohnehin einen Tausch, also einen zweiten Spielstand), Dialga/Palkia/Giratina in der
  Sinjoh-Ruine (nur mit einem Event-Arceus), Kicklee/Nockchan in HeartGold/SoulSilver (dort keine Dojo-Wahl; beide über
  Rabauz). Magearna in Sonne/Mond und USUM: QR-Code nach dem Titel Champion, Abholung im Antiquitätenladen von Hauholi;
  die Codes laufen nicht ab (Serebii). Zählt als erhältlich wie bisher. Die Rechnung modelliert die Erreichbarkeit von Arten im
Spiel; HOME-Übertragbarkeit und der tatsächliche Besitz mehrerer Exemplare sind eigene Fragen.

Arten ohne Weg in der Auswahl „fehlen in deiner Auswahl“ (seit 0.99.5, vorher „ungeklärt“); Zahl und Status trennen, ob
eine andere Edition die Art bietet („in anderen Editionen“) oder keine („in keiner Edition belegt“, meist Event-Arten); seit 0.99.21 zeigt der Tooltip jeder dieser Zahlen (und von „auch in GO“) die Arten als Bildraster, höchstens 25. Der Schwesterversionsvergleich stellt die Basisspiele nebeneinander,
einschließlich geprüfter kostenloser Updates. Eine einzeln ausgewiesene Art hat ihren Nachweis innerhalb der angezeigten Schwestergruppe nur in dieser Edition.
Schlurp zählt in Rot und Blau über den Tausch gegen Lahmus auf Route 18. Gelb hat einen Wildfang.
Die hinterlegten Tauschangebote verwenden die tatsächlichen Editionen, die geforderte Art und gegebenenfalls den
DLC. Sie lassen ungenutzte Einträge der Originalspiele aus. Eine Tauschentwicklung zählt sofort, wenn sie bei der
Übergabe wirklich ausgelöst wird. Mindys Alpollo in Sinnoh trägt einen Ewigstein und bleibt Alpollo.
`extra/livingdex_tausche.json` enthält weitere Artenwege aus dem [Tauschkatalog](https://bulbapedia.bulbagarden.net/wiki/In-game_trade).
[Rot und Blau](https://github.com/pret/pokered/blob/master/data/events/trades.asm) · [Gelb](https://github.com/pret/pokeyellow/blob/master/data/events/trades.asm).
Der Abgleich prüft den komprimierten Export einmal und speichert die zugeordneten Arten als
`living-form-dex.json` im Datenordner. Die Ansicht liest den letzten erfolgreichen Stand. Ein unlesbarer Export,
fehlende Editionsgruppen oder eine Sperre lassen dessen Datum und Daten bestehen. Unter „Quellen und Datenstand“ steht
dieser Stand getrennt vom Datum der Spieldatenbank. Über die Statuszelle einer Art lassen sich die Wege aufklappen.

Aus Living Form Dex zählen Wildfänge, feste Begegnungen, Spielgeschenke, Entwicklungen und Zucht ohne zusätzliche
Hinweise (seit 0.86.0 für alle Generationen). Eine Entwicklung zählt nur, wenn die Vorstufe in derselben Edition
erreichbar ist, die Zucht nur mit Ditto und einem Elternteil. Tauschentwicklungen (Ort „Vorstufe (trade)“) speichert der
Abgleich als Eigentauschweg der Edition (seit 0.87.0). Geschenke über den Pokéwalker brauchen das Zusatzgerät; keine Art
gibt es in HeartGold und SoulSilver nur über ihn. Die Galar-Vögel führt der Export ohne die
DLC-Kennung der Schneelande der Krone; sie zählen nur im DLC. Für Diamant, Perl und Platin fehlen im Export die
Slot-2-Bedingungen. Dort zieht der Planer Arten ab, die die PokéAPI in der Edition nur mit einem GBA-Modul im zweiten
Schacht führt. Reguläre Raids in Galar kommen weiter nur aus den editionsgebundenen PokéAPI-Tabellen, weil der Export
Basis- und DLC-Nester als „Pokémon Den“ zusammenfasst. Paldea ergänzt reguläre Tera-Raids,
ausgewählte feste Begegnungen und Zuchtwege, Z-A ergänzt Starterwahl und Fossilien im Forschungslabor. In Galar kommen reguläre Nester
aus den editionsgebundenen PokéAPI-Tabellen. Eine Zeitgrenze, Fremdspiel- oder Mehrspielerpflicht,
unbestätigte Wege und Hinweise auf einen bestimmten Port verhindern die direkte Übernahme. Das betrifft etwa
Celebi in Kristall. Einträge ohne Beleg zählen nicht.
[Quellen und Sonderfälle](livingdex-quellen.md) · [Zucht in Paldea](https://www.serebii.net/scarletviolet/breeding.shtml).

### Editionswahl und Kaufvergleich

Der Bilder-Abgleich lädt die 43 editionsspezifischen Cover einmal in den Datenordner. Die einzelnen URLs stehen in
`extra/editionscover.json`. Die Dateien stammen für ältere Plattformen aus Libretro Thumbnails und für Switch aus
GameTDB. Der Browser liest ausschließlich lokale Bilder. Bereits vorhandene PNG- oder JPEG-Dateien
(`cover/<editions-id>.png` oder `.jpg`) haben Vorrang. Ohne Bild bleiben Farbe und Editionsname sichtbar.
[Libretro Thumbnails](https://github.com/libretro-thumbnails) · [GameTDB](https://www.gametdb.com/Switch/Downloads)

Der Standard ist „Erhältlich“: ohne Events und ohne Tausch mit anderen Spielern. Die Überschrift nennt, was zusätzlich mitzählt („Erhältlich mit Events und Eigentausch“); kommt eine Art nur so dazu, steht in der Liste „Per Event“, „Per Bonus“ oder „Per Eigentausch“ statt „Belegt“. Der Regionaldex ist über „Zählen nach“ oben bei der Abdeckung als
Nachschlageansicht erreichbar. Ein Klick auf ein Cover schaltet die Edition für alle Vergleiche um. Eine gespeicherte Auswahl hat Vorrang. Fehlt sie, übernimmt der Rechner beim ersten Start frühere Besitzmarken.

Der Zusatznutzen ist die Menge der neuen Art-IDs gegenüber dem gesamten gewählten Ausgangspunkt. Ein DLC setzt
sein Basisspiel voraus. Die Kombination maximiert zuerst die mit den zugelassenen Angeboten belegte Artenmenge.
Für diese Menge minimiert sie wahlweise die Zahl der neuen Basisspiele (bei Gleichstand die Käufe insgesamt) oder
die gesamte Zahl der Käufe. Die Suche verzweigt bei einer selten abdeckbaren Restart. Nach Ablauf des Zeitbudgets
zeigt sie die beste gefundene Kombination an. Die Anzeige nennt das Minimum nur bei abgeschlossener Suche.
Die Kombination zeigt den zusätzlichen Beitrag jedes Kaufs nach Abzug der vorherigen Schritte.
Seit 0.92.0 (Entscheidung 07.12.2026) blendet „Zusätzliche Arten je Kauf“ Käufe ohne neue Art aus und nennt nur ihre
Zahl. Die Zahlen dort, in der Kombination und beim besten Einzelkauf stehen auf einer Plakette in einer Farbe (Grün), die
mit der Zahl kräftiger wird (`livingDexZahl`, Wurzel-Skala von 12 % bis 70 % Deckkraft der Farbe, bezogen auf die größte
Zahl der Liste); die Schrift bleibt in der Textfarbe. Der Farbstreifen unter einem nicht gewählten Cover ist wie das
Cover gedämpft.
Die Restliste umfasst auch Arten, für die kein verifizierter eigener Weg bekannt ist. In der gewählten
Abdeckung führt der Planer Arten aus später eingeführten Generationen gesondert auf.
Die Gesamtüberschneidung zeigt Arten mit genau einem, mehreren oder ohne eigenen Beleg. Die eigene Auswahl berücksichtigt die aktivierten DLCs und die Gesamtansicht alle DLCs. Jede Generationenzeile lässt sich aufklappen und zeigt die fehlenden Arten oder die vollständige Abdeckung.
Seit 0.96.0 (Wunsch User 07.12.2026) steht „Was zählt zur Auswahl?“ offen bei der Abdeckung oben (vorher eingeklappt in
der Kaufhilfe), „Überschneidungen“ und „Schwesterversionen“ stehen in der linken Spalte unter den Editionen, Matrix und
Gruppen sind einzeln klappbar. Die Bildgruppen nennen im Tooltip die Editionen, in denen eine Art erhältlich ist (mit
Editionsfarbe; ohne Events und Tausch). Der Katalog (`/api/livingdex`) bleibt im Speicher, bis sich pokeapi.db, eine
Datei aus dem Abgleich oder `extra/*.json` ändert. Seit 0.99.19 hält der Server ihn dazu fertig als JSON, gepackt und mit
ETag bereit und baut ihn nach dem Start und nach einem Abgleich im Hintergrund (`_warm_loop`, alle 5 Minuten ein Blick auf
die Änderungszeiten). Der Browser fragt bei jedem Öffnen nach und bekommt 304; bleibt die Kennung gleich, nutzt die
Oberfläche das schon gelesene Objekt weiter (`api(pfad, undefined, true)`), ebenso die gemerkten Erhaltswege je Edition
(`livingDexSoloarten` ohne Ausschluss). Der Katalog wird deshalb in der Oberfläche nirgends verändert.
Darunter stehen seit 0.89.0 (Entscheidung 07.12.2026) zwei Darstellungen: eine Matrix je Paar von Editionen
(gemeinsame Arten; die Farbe zeigt den Anteil an der kleineren Edition, eine Farbe von hell bis kräftig) für die
Auswahl und für alle Editionen, und für die Auswahl ein UpSet-Diagramm mit den 20 größten Gruppen von Arten, die es
genau in einer Kombination von Editionen gibt. Venn-Diagramme taugen ab vier Mengen nicht mehr. Ein Klick auf eine
Zelle oder Säule zeigt die Arten als Bilder.
Die Schwesterausgaben teilen ihre belegten Arten in disjunkte Gruppen auf. Eine Art mit drei
Treffern erscheint genau einmal in der gemeinsamen Gruppe aller drei Ausgaben.

Bei aktiviertem Eigentausch ergänzt die Abdeckung Tauschentwicklungen, wenn die Vorstufe in einer gewählten Edition
erhältlich ist und eine zweite gewählte Edition derselben Tauschgruppe dazukommt (`tauschgruppen` in
`extra/livingdex_regeln.json`: Editionen einer Generation, die miteinander tauschen, etwa Diamant mit HeartGold).
Gepflegt sind zehn Wege ohne Item, Laukaps und Schnuthelm (der Partner muss in der Gegenausgabe erhältlich sein) sowie
Parfinesse und Sabbaione mit den Items aus Relievera City (Y bzw. X als Ursprung). Seit 0.87.0 kommen alle übrigen
Tauschentwicklungen aus Living Form Dex dazu, je Edition, in der der Export sie ohne Hinweis führt; für eine Art mit
gepflegtem Weg gilt nur dieser. Offen: Der Export prüft nicht ausdrücklich, dass das nötige Item in derselben Edition
erhältlich ist; der Planer übernimmt seine Zuordnung. Die Auswahl unterstellt zwei passende Geräte und einen echten
Tausch im Spiel. Neu vorgeschlagene Käufe bringen nur erhältliche Arten ohne Events und Tausch mit.

Pokémon GO (seit 0.88.0, Entscheidung 07.12.2026) ist eine eigene Option, standardmäßig aus. Sie zählt zuletzt und
nur Arten, die kein anderer Weg bringt; ihr Status heißt „Per GO“. Grundlage ist, ob eine Art in GO veröffentlicht ist,
nicht ob sie gerade erscheint: viele Arten gibt es dort nur in Events, Raids oder Forschung (Mysteriöses wie Mew nur
über einmalige Spezialforschungen). Was gerade in Raids, Eiern und Feldforschung steckt und in der Auswahl fehlt, zeigt
oben „Gerade in GO“ als Hinweis, ohne die Zählung zu ändern. Quellen und Prüfungen: [Abrufe](abrufe.md).
Solange GO nicht mitzählt (seit 0.99.9), zeigt der Planer, wo GO helfen würde: „Zusätzliche Arten je Kauf“ führt
Pokémon GO als eigene Zeile ohne Kauf, jeder Kauf nennt, wie viele seiner neuen Arten es auch in GO gibt (im Tooltip, was
er mit GO noch brächte), die Fehlzahl oben und die offenen Arten nach dem Kaufvorschlag nennen ihren GO-Anteil, und der
Status fehlender Arten endet mit „in GO“.

### Sammlung, Lager und Besuch

`GET /api/livingdex/sammlung` liest die persönlichen Marken je Spiel und Form getrennt vom öffentlichen Katalog.
Eine zusammen gesetzte Gefangen-/Shiny-Marke zählt als ein Shiny. Die Sammlung kann auf HOME und die lagerbaren
Formen beschränkt werden. Die Zahl markierter Ziele ist keine Inventur physischer Exemplare.

Der lokale Lagerplan verteilt Art-Ziele auf Spielstände mit selbst eingetragener freier Kapazität abzüglich Reserve.
Bei zwei Exemplaren pro Art führt er Normal und Shiny als getrennte Ziele. Ein allgemeiner Artweg beweist keine
bestimmte Farbe. Der Plan wertet belegte Shiny-Routen und für das einzelne Exemplar bestätigte Wege aus. Das
kapazitierte bipartite Matching kann bereits zugewiesene Ziele umverteilen. Die Zuweisung gilt unter den eingegebenen
Platz- und Wegannahmen. Starteralternativen können weitere Durchläufe und externe Zwischenlagerung benötigen
(siehe „Durchgänge“).

Ein HOME-Lager verwendet die Basis- oder Premium-Plangröße des Spielprofils. Direkte Transferbestätigungen gelten für Form,
Farbe, Quell- und Zielspielstand. Zwischen zwei Switch-Spielständen muss ein freier HOME-Zwischenplatz außerhalb
der Reserve vorhanden sein. Zuerst erfolgen Auslagerungen und Durchgänge, zuletzt die dauerhaften HOME-Einlagerungen.
Belegte Sperren wie Pandir in SDLP oder der Weg aus Z-A in frühere Spiele greifen vor der persönlichen Bestätigung.
Der Plan verändert keine Sammlungsmarken. Auswahl, Lager, einzelne Exemplare und bestätigte Wege lassen sich separat als lokale
Plandatei sichern und wieder einlesen.

Der Platzrechner zählt Arten aus der lokalen Datenbank. Nach dem nächsten vollständigen Formenkatalog-Abgleich
ergänzt er die Zahl regionaler Varianten, sichtbarer Geschlechtsformen, beider möglicher Geschlechter (PokéAPI
`gender_rate`) oder aller Formzeilen der Quelle. Die Pikachu-Kappe „Alola“ zählt nur im breiten Formenkatalog.
Shiny und ein zweites Exemplar auf Level 100 verdoppeln jeweils das Wunschziel. Der Rechner trifft keine Aussage
über das legale Mindestlevel oder die Shiny-Erhältlichkeit jeder Variante.

Unter „Eigene Exemplare verteilen“ ist jeder Eintrag ein eigenes Pokémon. Level, Geschlecht, Farbe und Form
identifizieren es. Der Nutzer bestätigt für genau dieses Pokémon die erreichbaren Ziele in HOME.
Der Vorschlag verteilt auf die heute freien Zielplätze. Frei werdende Ursprungsplätze werden für diese Runde
nicht weiterverplant. Was keinen Platz bekommt, bleibt am Ausgangsort.

Für Champions zeigt der Planer unter „Quellen und Datenstand“ die vier für den Besuch aus Z-A ausdrücklich bestätigten Formen und den
Beleg „Erhältlich“ auf Artebene separat. Saisonberechtigung, weitere Besucher und individuelle Herkunft benötigen eigene
Belege. [Offizielle HOME-Kompatibilität](https://home.pokemon.com/en-us/move/)

## Prüffälle aus offiziellen Quellen

Stand 03.12.2026. Diese Belege grenzen die Dimensionen ab. Die im Planer verwendeten Einzelfälle stehen in den versionierten Belegdateien unter `extra/`.

- **Dex-Stichprobe**. Der Test mit echten Importdaten prüft unter anderem Dakuma. Die offizielle Spielseite ordnet
  Dakuma der Rüstungsinsel zu. Im Import erscheint es im Insel-Dex und fehlt im Basis-Dex.
  [Dakuma auf der Rüstungsinsel](https://swordshield.pokemon.com/en-gb/expansionpass/pokemon/kubfu/).
- **Editions-Stichprobe**. Die offizielle Schwert/Schild-Seite ordnet Humanolith Schwert und Kubuin Schild zu.
  Für Paldea sind Larvitar in Karmesin und Kindwurm in Purpur belegt. Ein Probeimport der zwei PKHeX-Dateien,
  Stand `2a98ea6c`, trennte Skunkapuh in Strahlender Diamant und Charmian in Leuchtende Perle wie auf der
  offiziellen Spielseite. [Schwert/Schild](https://swordshield.pokemon.com/de-de/gameplay/version-exclusives/),
  [Karmesin/Purpur](https://press.pokemon.com/en/NEW-DETAILS-REVEALED-FOR-POKEMON-SCARLET-AND-POKEMON-VIOLET-INCLUDING-),
  [Strahlender Diamant/Leuchtende Perle](https://diamondpearl.pokemon.com/en-us/features/).
- **DLC und Patch separat**. In Schwert/Schild sind die Pässe editionsgebunden. Die Updates 1.2.0 und 1.3.0
  ergänzen auch für Spieler ohne Pass Pokémon über Netzwerkfunktionen. Karmesin/Purpur verwenden die bestehenden
  Spielstände für den zugehörigen DLC. Das Update-Protokoll bestätigt auch dort zusätzliche Pokémon über lokale oder
  Online-Kommunikation ohne Kauf. Für Legenden: Z-A ist Mega-Dimension für das passende Basisspiel erhältlich; das
  Switch-2-Upgrade ist ein eigener Produkttyp, für den der Planer keinen zweiten Spielstand zählt. Die allgemeine
  Nintendo-Anleitung beschreibt die Nutzung desselben Speicherstands mit Switch-2-Upgrades. Formweise Lagerfähigkeit
  je Patch und Einschränkungen einzelner Herkunftswege sind separat zu prüfen.
  [Schwert/Schild DLC](https://swordshield.pokemon.com/en-gb/expansionpass/how-to-purchase/),
  [Schwert/Schild Updates](https://www.nintendo.com/en-gb/Support/Nintendo-Switch/Game-Updates/How-to-Update-Pokemon-Sword-and-Pokemon-Shield-1705790.html),
  [Karmesin/Purpur DLC](https://press.pokemon.com/en/The-Hidden-Treasure-of-Area-Zero-Announcement),
  [Karmesin/Purpur Updates](https://www.nintendo.com/en-gb/Support/Nintendo-Switch/Game-Updates/How-to-Update-Pokemon-Scarlet-and-Pokemon-Violet-2299678.html),
  [Z-A DLC und Upgrade](https://en-americas-support.nintendo.com/app/answers/detail/a_id/68629/p/1076/c/120),
  [Nintendo zu Spielständen und Upgrades](https://en-americas-support.nintendo.com/app/answers/detail/a_id/41213/p/988/c/898).
- **HOME-Kapazität**. Basis 30, Premium 9.000 seit Version 4.1.0 vom 06.10.2026. Spielstände, tatsächliche
  Freischaltungen, Belegungen und Reserven brauchen eigene Nachweise. Die Plan-Kapazität von HOME allein ergibt keine
  zuweisbare Artenmenge. [Planübersicht](https://home.pokemon.com/en-us/),
  [HOME-Versionshistorie](https://en-americas-support.nintendo.com/app/answers/detail/a_id/49104/p/856).
- **Transfer und Herkunft**. In SDLP gefangenes Pandir kann nicht nach HOME, und ein Pandir aus Bank kann nicht
  von HOME nach SDLP. Für Let’s Go dokumentiert Pokémon Support gesperrte Rückwege nach Besuchen späterer Titel.
  Seit HOME 4.0.0 ist die Verbindung mit Z-A verfügbar. Die Spielseite unterscheidet den Austausch mit HOME vom
  Rückweg in frühere Titel, den sie für Pokémon aus Z-A ausschließt. Reguläre Ansicht zur Stichprobe ist „Kompatible
  Spiele“ am konkreten Pokémon. [Pandir](https://support.pokemon.com/hc/en-us/articles/6425807283220),
  [Let’s Go](https://support.pokemon.com/hc/en-us/articles/6372731346452),
  [Z-A und HOME](https://legends.pokemon.com/en-ca/news/pokemon-home-connectivity),
  [Kompatible Spiele](https://support.pokemon.com/hc/en-us/articles/360039592832).
- **Ältere und weitere Ursprünge**. Bank → HOME erfordert Premium und ist gerichtet. Nintendo kündigt das
  Bank-Dienstende für Februar 2027 an. GO → HOME hat ebenfalls keinen Rückweg und verwendet Transporter-Energie.
  Karmesin/Purpur nennt im Update-Protokoll Sonderfälle für aus GO importierte Pokémon. HOME 4.1.0 unterstützt die
  Switch-Veröffentlichungen von Feuerrot/Blattgrün als Quelle ohne Rückweg. Der Editionsimport enthält noch keine
  gesonderten IDs für diese Veröffentlichungen. [Nintendo-Transferanleitung](https://en-americas-support.nintendo.com/app/answers/detail/a_id/48802/p/856),
  [Bank-Dienstende](https://en-americas-support.nintendo.com/app/answers/detail/a_id/61543),
  [Karmesin/Purpur Updates](https://www.nintendo.com/en-gb/Support/Nintendo-Switch/Game-Updates/How-to-Update-Pokemon-Scarlet-and-Pokemon-Violet-2299678.html).
- **Champions**. Verfügbare Pokémon können aus HOME zu Besuch kommen und zurückkehren. In Champions rekrutierte
  Pokémon haben keinen Ausgang zu HOME. Saisonregeln begrenzen separat die Teilnahme an Kämpfen. Eine
  versionierte Arten-/Formliste und die konkrete Regelprüfung fehlen im Bestand.
  [Besuchsregeln](https://champions.pokemon.com/de-de/pokemon/),
  [Saisons und Reglements](https://champions.pokemon.com/de-de/gameplay/).

Für breitere Wilddaten veröffentlicht PokeDB ein Exportformat mit konkreten Editionskennungen und Bedingungen.
Der Exportabruf war bei der Prüfung am 03.12.2026 begrenzt (HTTP 429). Eine Einbindung braucht eine Prüfung von
Editionskennungen, Methoden, Quellstand und Nutzungsbedingungen anhand echter Exportzeilen.
[PokeDB-Export](https://pokedb.org/data-export/), [PokeDB-Begegnungsschema](https://pokedb.org/editors/docs/data-model/tables/encounters).

Für die Prüfung eines entpackten PokeDB-JSON-Exports gibt es einen lokalen Befehl.

```bash
python3 tools/pokedb_pruefen.py /pfad/zum/pokedb-export
```

Er liest `encounters.json`, `versions.json`, `pokemon_forms.json`, `location_areas.json` und `locations.json`.
Der Bericht zeigt Zeilen je Edition, Region und Methode sowie Stichproben für Larvitar, Kindwurm, Humanolith und
Kubuin. Er meldet auch Sammelkennungen, fehlende Zuordnungen und Zeilen mit Tausch- oder Hinweisfeldern.
Die Ortszuordnung dient der Prüfung von Paldea, Kitakami und der Blaubeer-Akademie. DLC-Pflicht und eigener Erhalt
brauchen eigene Belege. Der Befehl gibt den Bericht im Terminal aus und arbeitet offline.

Der Verbindungstest in den Einstellungen prüft den öffentlichen Exportkatalog vom laufenden Pokédex-Server aus.
Der Abschnitt „Erhältlich je Edition“ prüft außerdem Beispiele aus PokéAPI, Living Form Dex, Pelagix, G-Takumi,
pokejp, pret und der Begegnungssammlung für ältere Spiele von Scotts-Thoughts. Ein auswertbarer Export belegt die
Datenstruktur. Die Übernahme in die Berechnung setzt geprüfte Editionsschlüssel und Voraussetzungen je Weg voraus.
[Verbindungstest](abrufe.md#verbindungstest), [Quellenrecherche](livingdex-quellen.md).

Weitere Datenabschnitte sind zusätzliche Zucht- und Entwicklungswege, Formen, Shiny-Sperren sowie Lager-/Transferkanten
mit Herkunft, Richtung und Version.
