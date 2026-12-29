# Gepflegte Ergänzungen

Jede `*.json`-Datei hier landet beim nächsten Abgleich in der Tabelle `extra` von pokeapi.db (Name der Datei → Inhalt).
Gedacht für Daten, die keine Quelle liefert oder die ein Mensch geprüft hat. Eine kaputte Datei bricht den Bau ab;
die bisherige Datenbank bleibt dann.

`livingdex_eventarchiv.json` enthält den mitgelieferten Stand der historischen Erhaltsbelege bis einschließlich
Nintendo 3DS. Die Art-IDs je Edition stammen aus `app.livingformdex.auswerten`, Feld
`hinweise[edition]["basis"]["Frühere Eventverteilung"]`. Quelle, Abrufdatum und SHA-256 des verwendeten Exports
stehen in der Datei. Die Daten stammen aus [Living Form Dex](https://github.com/luff211/living-form-dex),
GPL-3.0-or-later ([Lizenztext](livingdex_eventarchiv_LIZENZ.txt)). Spielgrafiken und Beschreibungen sind nicht enthalten.

`pokopia_ditto.json` führt die 15 Attacken, die Ditto in Pokopia von Pokémon lernt (Reihenfolge, deutsche Namen und
Gebiete nach BisaFans; Texte eigene Kurzfassung), mit Quellen. Der Server liest die Datei direkt (`app/abfragen/pokopia.py`).

`regelwerke.json` führt je Spiel die Regelwerke und Saisons der Ranglistenkämpfe mit Zeitraum und Quellen (nur Champions). Der Server
liest die Datei direkt (`app/regelwerk.py`). Kommt ein Regelwerk oder eine Saison dazu: anhängen, `stand` anpassen; ein Zeitraum beginnt
dort, wo der vorige endet (Test `Regelwerke`).

`livingdex_wahlen.json` führt Entweder-oder-Wahlen außer der Starterwahl (Fossilien, einige Geschenke), je mit Editionen,
Arten, Bulbapedia-Seite und wörtlichem Beleg. Der Living-Dex-Planer rechnet daraus die Durchgänge je Edition.
