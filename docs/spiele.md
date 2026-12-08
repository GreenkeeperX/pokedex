# Spielprofile

Was in welchem Spiel gilt, steht an einer Stelle: `app/spiele.py`. Server und Oberfläche fragen
Eigenschaften des Profils („gibt es Zucht?“), nicht die Kennung des Spiels („ist es Legenden: Arceus?“). Ein Test
(`Spiele.test_server_fragt_das_profil`, `Spiele.test_oberflaeche_fragt_das_profil`) hält das fest.

## Aufbau

- `grund(gen)`: das Übliche einer Generation, ein Hauptspiel ohne Besonderheiten.
- `SPIELE`: je Spiel die Generation und nur, was davon abweicht. Eine Erweiterung (`hauptspiel`) übernimmt zuerst, was
  bei ihrem Hauptspiel steht; `hauptspiel` und `lernliste` erbt sie nicht.
- `profil(kennung, gen=None)`: das fertige Profil mit allen Feldern, nur lesbar. `gen` ist die Generation aus der
  Datenbank; sie geht der des Eintrags vor (wie überall sonst im Server).
- `basis(kennung)`: das Spiel, dessen Texte und Trainer gelten (Hauptspiel einer Erweiterung, sonst das Spiel).
- `OBERFLAECHE`, `fuer_oberflaeche(p)`: die Felder, die `/api/meta` je Spiel unter `profil` mitgibt; die Oberfläche liest sie
  über `PROFIL()` (`basis.js`).
- `EIGENE`: Spiele, die die PokéAPI nicht führt (Feld `eigen` mit dem Namen); der Importer legt sie an
  (`importer.EIGENE_SPIELE` verweist darauf).
- `pruefe()`: Fehler in `SPIELE` als Liste (unbekanntes Feld oder unbekannter Wert, Hauptspiel ohne Eintrag oder selbst
  Erweiterung, andere Generation als das Hauptspiel). Ein Test verlangt eine leere Liste.

In `app/abfragen/basis.py` gibt `profil(g)` das Profil zu einem Spiel aus `D.games` (ohne Spiel: das Übliche der neuesten
Generation), `profil_von(D, kennung)` zu einer Kennung. Ein Spiel der Datenbank ohne Eintrag läuft als Hauptspiel seiner
Generation und steht im Fehlerregister („Spiel ohne Profil“), ebenso eine abweichende Generation.

## Felder

| Feld | Werte | bedeutet | gelesen von |
|---|---|---|---|
| `gen` | Zahl | Generation (Typtabelle, Basiswerte, Schadensformel, Fangformel der Hauptreihe) | überall; in der Oberfläche `GEN()` aus `gen` des Spiels |
| `hauptspiel` | Kennung oder leer | Erweiterung oder Schwester-Edition: Texte und Trainer vom Hauptspiel, Maschinen dazu | `pick_text`, `trainer_list`, `item_list`, `learn_game` |
| `lernliste` | `eigene`, `hauptspiel` | wessen Lernliste gilt (die PokéAPI führt Lehrer und TMs der Erweiterungen beim Hauptspiel) | `learn_game` |
| `boost_attacken` | ja/nein | nennt das in der Lernliste vermerkte Aufwertungslevel „Boost-Attacke“ | `how` |
| `schaden` | `hauptreihe`, `lgpe`, `la` | Schadensformel: die der Generation, Let's Go (AV statt EV, ohne Items und Fähigkeiten), Legenden: Arceus | `damage_view` |
| `typfaktoren` | `hauptreihe`, `la`, `go` | ×2 und ×0,5; ×2,5 und ×0,4 mit Eigentyp ×1,25; Pokémon GO ×1,6, ×0,625 und ×0,390625 mit Eigentyp ×1,2 | `chart_of` |
| `fangformel` | `genau`, `gen12`, `letsgo`, `legenden`, `hisui`, `keine` | wie die Fangchance rechnet; `gen12`, `letsgo`, `legenden` sind Richtwerte (`FANG_GROB`), `keine`: keine Tabelle | `_more`, `catchHtml` |
| `baelle` | `standard`, `hisui` | Balltabelle | `_more`, `ballOf` |
| `werte` | `dv`, `ev`, `av`, `el`, `ohne` | Statuswerte: DV und Stat Exp, EV, AV, Effort Levels, nicht gerechnet | `stats_view`, `_more` (EV-Ausbeute), `STATS_OK()`, `LA()`, `statBox` |
| `faehigkeiten` | ja/nein | gibt es Fähigkeiten | `no_abilities`, `noAbil()` |
| `zucht` | ja/nein | Eier und Pension: Weg „Zucht“, Ei-Gruppen und Ei-Zyklen | `missing`, `_more`, `eikette` |
| `eiattacken` | `zucht`, `spiegelkraut` | wie Ei-Attacken weitergehen: nur beim Züchten (ein männlicher Elternteil derselben Ei-Gruppe) oder auch im Picknick per Spiegelkraut von jedem Pokémon, das die Attacke kann (Karmesin/Purpur) | `eikette` |
| `tera` | ja/nein | Tera-Typ je Team-Platz | `team_view`, `TERA()` |
| `raids` | Kennung oder leer | Spiel, unter dem die Tera-Raids liegen; Reiter Raids | `detail`, `missing`, `RAIDS()` |
| `auftraege` | Kennung oder leer | Schlüssel, unter dem Aufträge und Haken liegen; Reiter Aufträge | `request_list`, `detail`, `_quests_de`, `REQ_GAME()` |
| `blaubeer` | ja/nein | die Aufträge sind die Blaubeer-Missionen (eigene Tabelle) | `request_list` |
| `forschung` | ja/nein | Forschungsaufgaben | `detail`, `candidates` (Sortierung), Filter der Liste |
| `crypto` | ja/nein | Crypto-Pokémon | `detail` |
| `kampf` | ja/nein | Kampfspiel: Kader statt Sammlung, Reiter Kampf statt Karte, Level 50 fest, Doppelkampf | `damage_view`, `BATTLE()` |
| `go` | ja/nein | Pokémon GO: GO-Werte, WP und Attacken auf der Detailseite (Tabelle `go_form`), Reiter Aktuell statt Karte, keine Fundorte und Lernlisten | `detail`, `GO()` |
| `ligen` | ja/nein | Team für die Ligen im Kampf gegen Trainer: drei Plätze, Liga mit WP-Grenze, Rangliste von PvPoke (`/api/go/team`, seit 0.99.27) | `teamView`, `PROFIL().ligen` |
| `spawnkarten` | ja/nein | Einzelkarten mit Spawnpunkten, eigene Punkte auf der Karte von Map Genie | `_mg_map` (eigene Punkte in der zusammengeführten Karte), Karte in `karte.js` |
| `eigene_dexe` | ja/nein | eigene Pokédexe (Tabelle `pokopia`) | `_pokopia` |
| `home` | ja/nein | mit Pokémon HOME verbunden (nein: Pokopia); sonst zeigen die HOME-Boxen des Spiels nicht, woher sich Fehlendes übertragen lässt | `home_boxen` |
| `ableger` | ja/nein | kein Hauptspiel (GO, Champions, Pokopia): eigene Gruppe „Ableger“ in der Spielauswahl statt unter seiner Generation (Entscheidung 08.12.2026) | `profil`, `gameOptions` |
| `fundorte` | ja/nein | Fundorte je Gebiet in den Daten: nein bei Pokopia, Champions und GO (ohne wilde Begegnungen); dann gibt es keinen Knopf „Gebiete“ | `profil` |
| `sammlung` | ja/nein | Sammlung über alle Spiele (nur Pokémon HOME): die Detailseite zeigt statt der Fundorte die Erhaltswege in allen Editionen (Living-Dex-Katalog), getrennt nach deiner Auswahl und den übrigen | `profil`, `SAMMLUNG()` |

Die Spiele mit Abweichungen: Rot/Grün und Blau (Japan) mit Hauptspiel Rot/Blau; Colosseum und XD (Crypto, keine Zucht);
Let's Go (Formel `lgpe`, AV, keine Fähigkeiten, keine Zucht); die Erweiterungen von Schwert/Schild und Karmesin/Purpur
(Lernliste vom Hauptspiel); Legenden: Arceus (eigene Schadens-, Typ- und Fangformel, Hisui-Bälle, Effort Levels,
Aufträge, Forschung, Spawnkarten); Karmesin/Purpur (Tera, Raids, Blaubeer-Missionen); Legenden: Z-A (Richtwert beim
Fangen, keine Zucht, Aufträge) und Mega-Dimension als seine Erweiterung (eigene Lernliste); Champions (Kampfspiel, keine
Fangtabelle, keine Werte); Pokopia (von der PokéAPI nicht geführt, eigene Dexe, keine Werte); Pokémon GO (von der PokéAPI
nicht geführt, Pokédex und Werte von PvPoke, Typfaktoren von GO, keine Fähigkeiten, Zucht und Fangtabelle).

## Ein neues Spiel

1. Eintrag in `SPIELE` mit der Generation; bei einer Erweiterung `hauptspiel` (und `lernliste: "hauptspiel"`, wenn die
   PokéAPI für sie keine eigene Lernliste hat). Führt die PokéAPI das Spiel nicht, `eigen` mit dem Namen.
2. Nur, was abweicht, als Feld. Passt ein Feld nicht, kommt ein neuer Wert in `FELDER` und die Stelle, die ihn liest.
3. `python3 -m unittest tests.test_all`: `Spiele` prüft den Eintrag, `Welt.test_spielprofil` jedes Spiel der
   Mini-Datenbank. Ändert sich, was die Oberfläche bekommt, `python3 -m tests.vertrag`.
4. Was das Spiel wirklich Neues kann (eigene Formel, eigene Tabelle), bleibt eine eigene Funktion; das Profil sagt nur,
   dass sie gilt.

## Pokémon HOME

HOME ist kein Spiel der PokéAPI (`HOME`); sein Profil ist das Übliche der neuesten Generation. Was nur für HOME gilt, steht
als eigene Werte daneben (0.75.0, gelesen von `app/abfragen/home.py`): `HOME_BOX` (Plätze je Box), `HOME_PLAETZE`
(Basis- und Premium-Plan), `HOME_NICHT_LAGERBAR` (Kennungen von Formen, die HOME nicht lagert, zusätzlich zu den
Kampfformen) und `HOME_FRAGLICH` (Muster auf Kennungen, bei denen das offen ist). Quellen: `docs/formeln.md`,
„HOME-Boxen“.

## Was nicht im Profil steht

- Regeln, die nur an der Generation hängen: Schaden je Generation (`schaden.py`), Typtabelle (`typen.py`), physisch
  oder speziell nach Typ bis Generation 3, Kritfaktor, Wetter ab Generation 2, Wesen ab Generation 3, Minzen ab
  Generation 8. Sie fragen `gen`.
- Welche Seite oder Datei einer Quelle zu welchem Spiel gehört (Map Genie, PokéWiki, Serebii, PKHeX, Bulbapedia,
  RankedBoost, IGN, PokéEarth, Raid-Nester): Das bleibt bei der Quelle, weil es zur Quelle gehört und sich mit ihr ändert.
- Schlüssel von Tabellen, die genau einem Spiel gehören (`fangrate`, Forschung, Aufträge von Legenden: Arceus):
  `abfragen.LA` und `abfragen.ZA` nennen sie; die Oberfläche speichert Haken der Spawnkarten unter `MAPSPIEL`.
- Einstiegswerte der Karten je Spiel (`MGSTART`, `MGFIRST`, `MG_EDITION` in `karte.js`): Darstellung, keine Spielregel.

## Offen

Angenommen statt belegt (Einzelheiten in `docs/formeln.md`, „Spiele ohne eigene Formel“): Legenden: Z-A und
Mega-Dimension rechnen wie die Hauptreihe der Generation 9; Pokopia bekommt die Fangtabelle der Generation 9.
