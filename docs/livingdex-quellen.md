# Erhaltswege nach Pokémon-Edition

**Living Form Dex ist die beste verfügbare Basis für den Planer.** Der veröffentlichte JSON-Export liefert Erhaltswege für **38 der 43 Einzeleditionen**, die der lokale Planer in Version 0.77.0 führt. Für **Colosseum und XD** liefert Pelagix verwertbare Kandidaten. Für **Japanisch Rot, Grün und Blau** und für Wiederveröffentlichungen mit geänderten Erhaltswegen bleiben eigene Zuordnungen und Nachweise nötig. Die Recherche fand damit Daten für fast den gesamten heutigen Spielekatalog, aber keinen durchgehend geprüften Datensatz für jede Art, Edition und Voraussetzung. Gerade für Karmesin und Purpur zeigen echte Exportzeilen, dass wir die Editionsunterschiede unabhängig von PokeDB auswerten können. [Living Form Dex und Datenmodell](https://github.com/luff211/living-form-dex#what-obtainable-means) · [Pelagix-Datenbeschreibung](https://github.com/HydrosPlays/Pelagix/blob/main/docs/DATA.md)

## Der Download deckt 38 Einzeleditionen ab

Der geprüfte **Living-Form-Dex-Export** vom Branch `gh-pages` enthält 1.387 Formzeilen und 38 Editionscodes in 18 Spielgruppen. Die Datei ist gzip-komprimiertes JSON mit rund 296 kB. In allen 38 Editionen finden sich Erhaltskandidaten. Ein Eintrag nennt unter anderem `versions`, `method`, `dlc`, `needs_other_game`, `ended`, `until` und `unverified`. Die Quelle kombiniert PKHeX 26.10.18 mit handgepflegten Regeln, etwa für Starter, Fossilien und abgelaufene Verteilungen. Das Repository nennt GPL-3.0-or-later. [Geprüfter Export am Commit b4c5959](https://raw.githubusercontent.com/luff211/living-form-dex/b4c5959e86e3fdfbbfb3d4bb02aeeab1b39e366e/data/dex.json.gz) · [Regeln und Lizenz](https://github.com/luff211/living-form-dex#data-and-accuracy)

| Spiele | Verfügbare Quelle und offene Abdeckung |
| --- | --- |
| Rot, Blau, Gelb bis Ultrasonne und Ultramond | Living Form Dex führt die regulären Einzeleditionen einschließlich Remakes und Neuauflagen wie Schwarz 2 und Weiß 2. PokéAPI liefert ergänzende editionsgenaue Begegnungszeilen. |
| Japanisch Rot, Grün und Blau | PokéAPI führt alle drei separat. Im geprüften Stand gibt es für Rot und Grün je 882 Zeilen, für Blau sechs Geschenkzeilen. G-Takumi ergänzt editionsgetrennte Wilddaten als HTML-Gebietstabellen. |
| Colosseum und XD | Pelagix führt beide Spiele separat und kennzeichnet Crypto-Pokémon als eigene Methode. Geschenke mit Fremdspiel- oder Bonusdisc-Bezug brauchen einen eigenen Nachweis. |
| Let’s Go, Schwert/Schild, Strahlender Diamant/Leuchtende Perle, Legenden: Arceus, Karmesin/Purpur und Legenden: Z-A | Living Form Dex führt die Einzeltitel und kann Erhaltswege DLCs zuordnen. PokéAPI ergänzt die älteren Switch-Titel bis Schwert/Schild samt Erweiterungen. Im geprüften PokéAPI-Stand fehlen Begegnungszeilen ab Strahlender Diamant und Leuchtende Perle. |

[Living Form Dex](https://github.com/luff211/living-form-dex) · [Pelagix-Spiele und Methoden](https://github.com/HydrosPlays/Pelagix/blob/main/docs/DATA.md#kinds-of-source) · [PokéAPI-Versionen und Begegnungsdaten](https://github.com/PokeAPI/pokeapi/tree/master/data/v2/csv)

## Die Stichproben trennen Edition, DLC und Voraussetzungen

**Larvitar und Kindwurm** haben in beiden geprüften Exporten jeweils 14 reguläre Wildzeilen, Larvitar ausschließlich in Karmesin und Kindwurm ausschließlich in Purpur. Beide haben jeweils zusätzlich einen regulären Drei-Sterne-Raid in derselben Edition und getrennte Event-Einträge. Bei **Mortcha** nennt Living Form Dex die Türkisgrüne Maske für beide Editionen. **Keilflamme** steht nur in Karmesin und **Eisenfels** nur in Purpur, jeweils mit der Indigoblauen Scheibe. Ihr Fundort Zone Null allein würde diese DLC-Pflicht nicht zeigen. Bei diesen beiden Zeilen fehlt die explizite DLC-Pflicht im Pelagix-Export. [Living-Form-Dex-Daten](https://raw.githubusercontent.com/luff211/living-form-dex/b4c5959e86e3fdfbbfb3d4bb02aeeab1b39e366e/data/dex.json.gz) · [Pelagix Larvitar](https://github.com/HydrosPlays/Pelagix/blob/cfc4020271508de573b326a2f8de0ed1a710a/src/renderer/public/data/species/246.json) · [Pelagix Kindwurm](https://github.com/HydrosPlays/Pelagix/blob/cfc4020271508de573b326a2f8de0ed1a710a/src/renderer/public/data/species/371.json) · [PKHeX zu den festen Begegnungen](https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/Legality/Encounters/Data/Gen9/Encounters9.cs#L746)

Weitere Proben stimmen mit den erwarteten Versionsunterschieden überein, darunter **Vulpix auf Route 8 in Blau** und **Humanolith in Schwert beziehungsweise Kubuin in Schild**. Die drei Paldea-Starter sind in beiden Editionen als direkte Erhaltswege enthalten und können nach unserer Regel über mehrere Durchläufe zählen. Ein wichtiger Gegencheck ist **Mew in Strahlender Diamant und Leuchtende Perle**. Pelagix führt es als Geschenk. Living Form Dex markiert die Abhängigkeit von einem anderen Spiel, und die offizielle Spielseite bestätigt den erforderlichen Let’s-Go-Spielstand. Beide Datensätze ziehen PKHeX heran, sodass eine Übereinstimmung gemeinsame Herkunft haben kann. [Route 8 in Rot und Blau](https://github.com/pret/pokered/blob/master/data/wild/maps/Route8.asm) · [Schwert/Schild-Editionsunterschiede](https://swordshield.pokemon.com/de-de/gameplay/version-exclusives/) · [Offizielle Spielstandboni](https://diamondpearl.pokemon.com/en-us/shop/other-games-bonus/)

## Für Sondereditionen bleiben gezielte Ergänzungen nötig

Für **die japanischen Erstauflagen** ist G-Takumi eine konkrete Quelle. Die HTML-Tabellen enthalten pro Gebiet eigene Abschnitte für Rot, Grün, Blau und Gelb. Im Felstunnel UG1 steht Ditto auf Level 18 mit 10 Prozent in Blau. Die Assembler-Fanrekonstruktion `pokejp` führt Ditto auf Level 18 ebenfalls im `_BLUE`-Zweig. Sie eignet sich für Stichproben, da sie stellenweise internationale Daten verwendet. Die Freigabe zur Übernahme der G-Takumi-Tabellen wurde nicht geprüft. Pelagix ergänzt eine `green`-Kennung, weist aber keine drei sauber getrennten japanischen Releases aus. [G-Takumi-Gebietsindex](https://pokemon.g-takumi.com/area/) · [Felstunnel UG1](https://pokemon.g-takumi.com/area/19/) · [pokejp-Tabelle zum Felstunnel](https://github.com/digita-LUNA/pokejp/blob/master/data/wild/maps/RockTunnelB1F.asm)

**Pelagix** ist die stärkste Ergänzung. Das Projekt veröffentlicht einen JSON-Spielindex und Dateien je Nationaldexnummer mit 44.873 Erhaltszeilen über 46 Spiel- und Dienstkennungen. Das Projekt nennt GPL-3.0 und dokumentiert PKHeX, PokéAPI und eigene Regeln als Herkunft. Seine Kategorie *Obtainable* umfasst auch spielinterne Tausche. Für unsere Regel sind die einzelnen Wege und ihre Voraussetzungen maßgeblich. **Scotts-Thoughts/pokemon-data** eignet sich als zusätzliche Referenz für ältere Wildfänge. Das Repository stellt ES-Module bereit und dokumentiert Lücken, etwa die Safari-Zone in HeartGold/SoulSilver und Wilddaten ab Schwert/Schild. Eine ausdrückliche Nachnutzungslizenz wurde bei der Prüfung nicht gefunden. [Pelagix-Spielindex](https://raw.githubusercontent.com/HydrosPlays/Pelagix/cfc4020271508de573b326a2f8de0ed1a710a/src/renderer/public/data/dex.json) · [Pelagix-Lizenz](https://github.com/HydrosPlays/Pelagix#credits-and-licence) · [Scotts-Thoughts und bekannte Lücken](https://github.com/Scotts-Thoughts/pokemon-data#known-gaps)

**Kristall auf Cartridge und Virtual Console** brauchen für Celebi getrennte Erhaltsregeln. Living Form Dex nennt im Export nur `Crystal`, während The Pokémon Company den GS-Ball-Weg für die Virtual Console belegt. **Feuerrot und Blattgrün auf Switch** brauchen ebenfalls getrennte Kennungen vom GBA-Original. Die zusätzlichen Insel-Tickets verändern den regulären Zugang zu Deoxys, Lugia und Ho-Oh. Für PokeDB liegt weiterhin HTTP 429 aus dem Verbindungstest vor. Der Exportinhalt bleibt ungeprüft. [Celebi auf der Virtual Console](https://www.pokemon.com/fr/articles/souvenirs-dune-region-johto-en-vedette) · [Nintendo zu Feuerrot und Blattgrün auf Switch](https://en-americas-support.nintendo.com/app/answers/detail/a_id/71365/p/1095/c/950) · [Insel-Tickets](https://bulbapedia.bulbagarden.net/wiki/Event_item)

## Übernahme im Planer ab 0.79

Der Abgleich liest den Living-Form-Dex-Export. Die verwendeten Methoden und Ausschlüsse stehen im
[Datenvertrag](livingdex.md). Ein konkreter Gegencheck ist Vulpix in Diamant und Perl. Die exportierten
Wildzeilen für Route 209 enthalten keine Slot-2-Bedingung. Deshalb gelten für die DS-Sinnoh-Editionen die
Bedingungen der PokéAPI. Bei Dyna-Raids unterscheidet die PokéAPI Basis, Rüstungsinsel und Schneelande auch dann,
wenn Living Form Dex als Ort nur „Pokémon Den“ ausgibt. Reguläre eigene Tera-Raids in Paldea sind nach Edition
und DLC zuordenbar. Ein Geheimgeschenk, eine Gruppenaufgabe oder eine Verteilung lässt sich aus der Kategorie
„feste Begegnung“ allein nicht ausschließen. In Z-A zählt der Exportleser die belegten Partner und Fossilien im
Forschungslabor. Andere Geschenkorte in Illumina verraten die tatsächliche DLC-Pflicht nicht zuverlässig.
[Spielgeschenke und Aufgaben im Forschungslabor](https://www.serebii.net/legendsz-a/giftpokemon.shtml) [Begegnungsbedingungen der PokéAPI](https://github.com/PokeAPI/pokeapi/blob/master/data/v2/csv/encounter_condition_values.csv)

Für Japanisch Blau dient die Rekonstruktion der japanischen Originalausgabe als fester Stand. Aus der Gebietsliste
wurden alle referenzierten Gras- und Wasserplätze mit positiver Rate gelesen, dazu die Angelgruppen. Das ergibt
78 Arten an Gras- und Wasserplätzen und 16 Angelarten, zusammen 86 verschiedene Arten. Alle 59 Arten aus der
getrennten PKHeX-Datei für Japanisch Blau sind darin enthalten. Die App liefert die Arten und ihre jeweilige
Quellenangabe mit. Die sechs Spielhallenpreise je japanischer Edition und die Starterwahl sind eigene Belege.
[Gebiets- und Angeltabellen](https://github.com/Narishma-gb/pokeblue/tree/69cd1814203dd24533c46af383d7cff5591aea90/data/wild) ·
[PKHeX-Editionsdateien](https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/Legality/Encounters/Data/Gen1/Encounters1.cs) ·
[Spielhallenpreise je Edition](https://pokemon.g-takumi.com/version/)

Die japanischen Tabellen für Rot, Grün und Blau stimmen in allen 52 Level-Entwicklungen überein. Alle 41 vom
PokéAPI-Leser akzeptierten einfachen Levelregeln des internationalen Rot/Blau sind darin mit derselben Vorstufe,
Zielart und Levelschwelle enthalten. Für die drei japanischen Editionen dient dieser Stand als Regelreferenz.
Die erreichbaren Vorstufen kommen weiter aus den jeweiligen Einzeltiteln.
[Levelregeln Rot/Grün](https://github.com/Narishma-gb/pokegreen/blob/master/data/pokemon/evos_moves.asm) ·
[Levelregeln Blau](https://github.com/Narishma-gb/pokeblue/blob/69cd1814203dd24533c46af383d7cff5591aea90/data/pokemon/evos_moves.asm)

Für Colosseum und XD liefert der vorhandene PKHeX-Import die Crypto-Begegnungen. Der PokéAPI-Leser schließt den
Kartenleser-Raum in Colosseum aus. Die anderen regulären Snag-Zeilen erhält er auch bei fehlenden PKHeX-Daten. Ergänzend zählen belegte Spielgeschenke,
darunter die beiden ersten Partner in Colosseum und Evoli in XD. Pelagix, pokejp, pret und die weiteren
Vergleichsquellen bleiben im Verbindungstest. [Crypto-Tabellen in PKHeX](https://github.com/kwsch/PKHeX/tree/master/PKHeX.Core/Legality/Encounters/Data/Gen3)
