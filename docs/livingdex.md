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
| `fundort`, `tauschliste` | Positive Erhaltsbelege können aus geprüften Fundorten, Entwicklungen, Geschenken und weiteren Wegen entstehen. Die vorhandenen Abfragen kennen unvollständige und teils fehlende Editionszuordnungen. Eine fehlende Zeile belegt keine Exklusivität. |
| `shinysperre` | `_derive_shiny` importiert aus Bulbapedia Regeln je Spiel/Form. `tausch` und `nie` beschreiben den eingelesenen Kontext. Eine fehlende Regel belegt weder selbstständigen Shiny-Erhalt noch globale Verfügbarkeit. |
| `home_boxen`, `lagerbar`, `/api/uebertragen` | Virtuelle Einteilung und HOME-Formregeln. Quellen und offene optische Formen stehen in [Formeln](formeln.md#home-boxen). Übertragen verschiebt App-Marken. Die Route verfügt über keine vollständige Prüfung der Herkunft oder Spielkompatibilität. |
| `gefangen`, `schillernd` | Marken je Spiel/Form. Shiny setzt auch Gefangen. Daraus lassen sich weder zwei physische Exemplare noch Herkunft, Belegung eines realen Platzes oder Benutzerprofil ableiten. |

Die Rohdaten folgen dem bestehenden [PokéAPI-Import](https://github.com/PokeAPI/pokeapi/tree/master/data/v2/csv).
Lesen und Abgleich brauchen für den Planer weder neue SQLite-Tabellen noch weitere externe Abrufe.

## Vertrag und lokale Bedienung

`GET /api/livingdex` liefert den Katalog aus einer lesenden SQLite-Sicht. Ohne Spieldaten antwortet die API mit 404.
Auswahlparameter im Aufruf ergeben 400. Die Oberfläche erkennt Editionsschlüssel anhand des
Katalogs. Besitz, Auswahl und DLC-Einstellung sind getrennte lokale Browserwerte. Beim Abwählen einer Edition ruht ihre
DLC-Einstellung bis zur erneuten Auswahl. Persönliche App-Marken liegen außerhalb dieses Vertrags.

- `editionen`: stabile `id`, Datenbankgruppe `spiel`, Name, Generation, optionale lokale `cover`-Adresse und
  `dex` als sortierte Art-IDs. `dex_luecke` zeigt fehlende Zeilen eines zugeordneten Basis-Dexes an. Ohne verwertbare
  Dex-Zeilen ist `dex` null. Solche Editionen bleiben auswählbar.
- `dlc`: optionales editionsgebundenes Paket mit ID, Name und eigener Dex-Menge. `luecke` zeigt an, dass wenigstens
  einer der erwarteten Teil-Dexe fehlt. DLC-Gebietsdexe zählen nur bei aktiver Basis und aktivem Paket, auch wenn
  PokéAPI sie gleichzeitig der gemeinsamen Basisgruppe zuordnet.
- `arten`: Art-ID und Anzeigename, ursprüngliche Generation, verlinkbare repräsentative Form-ID oder null.
- `quelle`, `datenstand`: Herkunft und Datum der lokalen DB-Datei in UTC. Der genaue Quell-Commit, der Patchstand
  und die Vollständigkeit einzelner importierter Dex-Listen gehen daraus nicht hervor.
- `unbekannt`: Abdeckungsarten ohne auswertbaren Belegbestand. Dazu zählen derzeit selbstständiger Erhalt,
  Shiny-Erhalt, Lagerung, Transfer, Champions und persönliche Abdeckung.

Ergebnisse zählen jede Art mit wenigstens einem positiven Eintrag einmal. Fehlen aktive Dex-Daten ganz oder teilweise,
bleiben Arten ohne Treffer ungeklärt. Bei vorhandenen Listen bedeutet „Kein Eintrag im Import“ das Fehlen in diesen
Listen. Es ist kein belegtes Nein im Spiel. Die Übersicht zeigt dies auch für die Listen einzelner Generationen und
berücksichtigt keine Besitzmarke bei der theoretischen Auswahl. Die Tabelle nennt die Editionen mit Treffer, hat
Sortierung, Statusfilter, Seitennavigation und Links zu vorhandenen Detailseiten.

Optional lassen sich lokal verwendbare PNG-Cover im Datenordner unter `cover/<editions-id>.png` ablegen.
Der Server liefert vorhandene Bilder mit ETag aus. Die Editionskarte zeigt stets ihren Namen als Fallback.
Cover und Markenabbildungen unterliegen den Rechten ihrer Herausgeber. Für die Verteilung mit dem Projekt ist noch
keine freigegebene Quelle belegt. Darum verwendet der Katalog keine externen Cover-Adressen und enthält keine Packshots.

## Prüffälle aus offiziellen Quellen

Stand 03.12.2026. Diese Belege grenzen die Dimensionen ab. Die Einzelfälle fließen erst mit einem versionierten
Belegbestand in Erhalts-, Lager- oder Transferberechnungen ein.

- **Dex-Stichprobe**. Der Test mit echten Importdaten prüft unter anderem Dakuma. Die offizielle Spielseite ordnet
  Dakuma der Rüstungsinsel zu. Im Import erscheint es im Insel-Dex und fehlt im Basis-Dex.
  [Dakuma auf der Rüstungsinsel](https://swordshield.pokemon.com/en-gb/expansionpass/pokemon/kubfu/).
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

Nächster Datenabschnitt ist ein kleiner belegter, versionsbezogener Datensatz für ausgewählte Formen,
Erhaltsbedingungen und Shiny-Sperren. Für Lager-/Transferkanten kommen zusätzlich Herkunft, Nachweisrichtung und
Version hinzu. Vor einer breiten Freigabe müssen Einzelfälle, unbekannte Kanten und der Datenstand mit Spieldaten
geprüft werden.
