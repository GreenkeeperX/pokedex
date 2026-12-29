# Pokédex

Nachschlagewerk und Team-Planer für alle Pokémon und Spiele, als kleiner Dienst im Heimnetz. Python (nur
Standardbibliothek) mit SQLite, Oberfläche in reinem JavaScript, gehärteter Container. Aufbau und Betrieb nach
dem Vorbild von VR-Navigator und eShopKompass.

## Was es kann

Neben **▶ Ruf** auf der Pokémon-Detailseite zeigt ein Lautsprecher-Symbol grob die Ruflautstärke. Beim Hovern
erscheint darüber der Regler, beim Ziehen die Prozentangabe; ein Klick auf das Symbol schaltet stumm und zurück.
Die Einstellung gilt für alle Pokémon in diesem Browser.
Unter **HOME → Living-Dex-Planer → Arten nach Generation je Edition** zeigt je ein Balken die
Arten im Regionaldex oder die selbst erhältlichen Arten einer einzelnen Edition, bei Bedarf mit DLC.
Im Vergleich **Die größten Gruppen** blendet ein zweiter Klick auf die Säule die Liste aus.

- **Pokémon**: alle Arten mit Regional- und anderen Formen, die eigene Werte haben (Typ, Basiswerte oder
  Fähigkeiten). Filter nach Spiel (Regional-Dex, etwa Hisui für Legenden: Arceus), Typen als Bubbles (und/oder,
  ausschließen) oder „stark gegen Typ“, bis oder nur Generation, Endstufe, Legendäre, Basiswerten, nur Favoriten,
  Gefangene, schillernde oder als Shiny erhältliche (dann mit schillernden Bildern), Gebiet (Legenden: Arceus); Sortierung nach Werten. Die Filter klappen unter dem Knopf „Filter“ zu (am Handy zu Beginn zu, am PC offen). Hover-Karte mit Artwork, Netzdiagramm (außen = Höchstwert aller Pokémon),
  Schwächen und Typ-Duellen; Karten lassen sich in die Team-Leiste ziehen; „Pokémon HOME“ als eigene Sammlung,
  Übertragen der Sammlung mit ⇄ (nach HOME, in ein anderes Spiel oder freilassen); Favoriten (Stern) und Gefangene (Pokéball,
  ein weiterer Klick: schillernd gefangen) je Spiel.
- **Detailseite**: rechts oben zwei Symbole, die alle Kästen auf- oder zuklappen (ebenso im Reiter Team); Basiswerte, Fähigkeiten, Typwirkung (mit Fähigkeiten wie Schwebe), Entwicklung mit Bedingungen,
  „Im Duell gegen Typen“ (klar im Vorteil, im Vorteil, im Nachteil; ↑ austeilen, ↓ einstecken), Fangchance je Ball
  (offen, solange nicht gefangen), Fundorte im Spiel (Legenden: Arceus, Karmesin/Purpur samt Erweiterungen, Legenden: Z-A und
  Mega-Dimension aus den Spieldaten mit Level, in den Legenden-Spielen mit Alpha, in Legenden: Arceus mit Stellen), „Mehr Details“ zum Aufklappen (Geschlecht, Wachstum, Ei-Gruppen, EV-Ausbeute, je nach Spiel),
  schillerndes Artwork und animiertes Sprite, Ruf, getragene Items, Links ins PokéWiki. Pokédex-Eintrag und
  Fähigkeitstexte auf Deutsch für das gewählte Spiel (PokéAPI, ergänzt aus dem PokéWiki), in Legenden: Arceus die
  Forschungsaufgaben und die Aufträge, in denen das Pokémon vorkommt.
- **Trainer als Gegner** (Reiter Team): Arenaleiter, Top Vier, Champs, Rivalen und die Trainer auf Routen, in Höhlen und
  Städten jedes Hauptspiels mit Team, Level und Attacken (PokéWiki); eine Rolle zur Zeit, nach Level sortiert, mit Suche.
- **Aufträge** (Legenden: Arceus und Legenden: Z-A; in Karmesin/Purpur die Blaubeer-Missionen): alle Neben- und Hauptmissionen auf Deutsch mit Aufgabe, Ort, Belohnung und Lösung, Suche,
  Haken für erledigte.
- **Attacken je Pokémon und Spiel**: Wertung mit Gründen (Stärke, Genauigkeit, Eigentyp-Bonus, passender
  Angriffswert, Aussetzen, Anlauf, Rückstoß, Vorrang), Werte des gewählten Spiels, Filter „bis Level“ und ein
  Vorschlag für vier Attacken mit Typ-Abdeckung. Eigene Auswahl mit Standard-Attacken wie im Spiel, beigebrachten
  Attacken (TM, Lehrer) und Reihenfolge per Ziehen. TM-Nummern des Spiels, Marken für Lehrer-Attacken und
  Beherrschung, bewährte Sets aus Pokémon Showdown (Random Battle) zum Übernehmen.
- **Attacken**: alle Attacken des gewählten Spiels mit Filtern (auch „Team-Attacken“, einklappbar über den Knopf „Filter“) und sortierbaren Spalten;
  Zeilen und Spalten lassen sich markieren.
- **Team-Leiste** unten in jedem Reiter (Drag & Drop, „+“, Favoriten). Dasselbe Pokémon darf mehrfach ins Team;
  Level und vier Attacken je Platz. Gespeicherte Teams ändern sich erst mit „Speichern“ („Verwerfen“ geht zurück).
  Ein Hinweis zeigt, wenn Mitglieder nicht zum gewählten Spiel passen.
- **Team**: Bewertung nach fünf Kriterien mit einstellbaren Gewichten (Defensive, Abdeckung, Tempo, Stärke,
  Balance), offene Schwächen, Vorschläge für den nächsten Platz mit Gründen, Suche nach dem besten Team mit
  festgesetzten Plätzen und denselben Filtern wie die Liste, Verbesserungsvorschläge zu den gewählten Attacken,
  Gegner-Modus auch gegen ein ganzes Gegner-Team (Vorteil, Nachteil), Empfehlungen aus den Gefangenen (bessere
  Alternative, langfristig mehr Potential) und Teamsuche nur aus Gefangenen.
- **Items** des Spiels mit Bild, Tasche, Art, Beschreibung (deutsch, wo vorhanden) und Preis; je Tasche passende
  Spalten (KP, AP, EP und Statusprobleme bei Medizin und Beeren, Fangfaktor bei Bällen, die Attacke bei Maschinen), Suche und Filter nach Art. Spiele ohne Liste in
  der PokéAPI (Legenden: Arceus, Karmesin/Purpur, Legenden: Z-A, SDLP) nach PKHeX; in Legenden: Arceus „Herstellen“
  mit Rezepten und Zutaten.
- **Rezepte abhaken** (Legenden: Arceus, Items → Herstellen): Spalte ✓ für Rezepte, die du schon hast.
- **Shiny-Jagd** (Knopf in der Liste oder auf der Detailseite, `#jagd`): Zähler je Jagd mit Methode des Spiels
  (Masuda, Ketten, Kombo, Massenausbrüche …), Optionen wie Lockparfüm oder Schillerkraft und Schillerpin; zeigt die
  Quote der nächsten Begegnung und wie viele Jäger mit so vielen Begegnungen schon eins gefunden hätten. Große Taste,
  Leertaste oder +, angeheftete Jagden oben; „Gefunden“ setzt das Pokémon auf schillernd gefangen. Quoten mit Quelle in
  `extra/shiny_quoten.json` und `docs/formeln.md`.
- **Tauschliste** (Knopf in „Was fehlt mir noch“ und im Fortschritt, `#tausch`): was du im Spiel nur über einen
  Tauschpartner bekommst (nur in der anderen Edition, auch nicht über Vorstufe oder Ei; Tausch-Entwicklungen; ohne Weg in
  den Daten) und was du bieten kannst (nur in deiner Edition, Gefangenes markiert); als Text zum Kopieren.
- **Ei-Attacken-Kette** (Link „Ei ›“ in den Attacken der Detailseite, `#kette/<Form>/<Attacke>`): die kürzeste Kette
  von Eltern, über die das Pokémon die Ei-Attacke bekommt, mit Ei-Gruppe je Schritt, Gefangene zuerst; in
  Karmesin/Purpur der Weg per Spiegelkraut im Picknick. Regeln nach Bulbapedia in `docs/formeln.md`.
- **Nuzlocke** (Knopf in der Liste, `#nuzlocke`): Läufe je Spiel, allein oder als Soul-Link zu zweit (gekoppelte
  erste Begegnungen: Tod, Team und Box gelten für beide; wahlweise kein Typ in beiden Teams), mit erster Begegnung je Gebiet (Auswahl aus den
  Fundorten, schon Gefangenes nach Dupes-Klausel gesperrt), Team, Box und Friedhof, Shiny und Geschenken extra, Regeln
  je Lauf und Levelgrenze bis zum nächsten Boss; Verstöße als Hinweise. Regeln nach Bulbapedia und Smogon in
  `docs/formeln.md`.
- **HOME-Boxen** (Reiter HOME, `#home`): eine Living Dex in Boxen zu 30 für das gewählte Spiel (sein Pokédex mit der
  Nummer im Spiel) oder, mit Pokémon HOME, die Boxen in HOME nach Nationaldex; je Art oder mit Formen, wahlweise als
  Shiny-Living-Dex. Farbig ist, was im Spiel markiert ist, gestrichelt, was anderswo markiert ist und über HOME hierher
  kommt (der Tooltip nennt die Spiele und bei alten Spielen den Weg, etwa über Pokémon Bank; alte Spiele, Let’s Go, GO und
  Pokopia empfangen nichts aus HOME). Lücken je Box, freie Plätze im Premium-Plan und „Wo gehört … hin?“ mit Box, Reihe und Spalte. Markieren per
  Klick, Ziehen über mehrere Plätze, „alle an/aus“ je Box oder „Alle gestrichelten übernehmen“, mit „Rückgängig“.
  Übertragen aus den Boxen eines Spiels mit eigener Auswahl (Klick, Ziehen, je Box ⇄, alle markierten) nach HOME oder in ein anderes Spiel.
  Ein Punkt in der Ecke zeigt, was in Champions antreten kann (abschaltbar), mit der Zahl der Plätze und wie viele davon markiert sind.
  In Champions sucht der Reiter Team mit „nur aus deiner Sammlung“ auch in dem, was in HOME liegt.
  Welche Formen HOME lagert, mit Quellen in `docs/formeln.md`.
- **Hover-Karten** auch in den HOME-Boxen und im Living-Dex-Planer, unter dem Wertediagramm mit dem, was in der Ansicht
  zählt (Platz und Stand, Editionen mit Weg).
- **Pokémon-Liste**: Option „nicht gefangene ausgrauen“ (nur Ansicht, die Liste bleibt vollständig).
- **Detailseite in Pokémon HOME**: statt Fundorten die Erhaltswege der Art in allen Editionen (erst deine Auswahl aus dem
  Living-Dex-Planer, dann die übrigen, je Generation), dazu Events, Boni und Aktionen und Pokémon GO.
- **Living-Dex-Planer** (Reiter HOME, `#home/planer`): Editionen und DLC über die Cover auswählen. Die Auswahl bleibt im Browser gespeichert.
  Auf breiten Bildschirmen stehen bis zu fünf Editionen nebeneinander. Schwesterversionen bleiben in derselben Reihe.
  Der Kaufvergleich zeigt zusätzliche Arten pro Edition oder DLC (nur Käufe mit mindestens einer Art; die Zahl wird mit
  ihrer Größe kräftiger grün), Kombinationen für die gewählte Plattform und die verbleibenden Lücken. Jeder Schritt zeigt seinen zusätzlichen Beitrag im Boxenraster.
  Boxenraster und Belegliste lassen sich aufklappen. Der Lagerplan berücksichtigt freie Plätze, Reserven,
  bestätigte Transferrichtungen, einzelne Exemplare und HOME Basis oder Premium. Der Platzrechner vergleicht Sammelideen mit Regionalformen, Geschlechtern, Shinys und Levelpaaren. Oben bei der Abdeckung wird zwischen „Erhältlich je Edition“ und „Einträge im Regionaldex“ umgeschaltet. „Solo-Erhalt je Edition“ zeigt pro Art, wie sie in dieser Edition erhältlich ist. Der Abgleich ergänzt
  Editions- und DLC-Belege aus Living Form Dex. Seit 0.86.0 zählen daraus auch feste Begegnungen, Geschenke, Entwicklungen und Zucht älterer Editionen. Der Eigentausch nutzt seit 0.87.0 alle Tauschentwicklungen daraus, zwischen gewählten Editionen derselben Generation. Seit 0.88.0 lässt sich Pokémon GO dazunehmen (veröffentlichte Arten laut PvPoke); „Gerade in GO“ zeigt fehlende Arten aus aktuellen Raids, Eiern und Forschung. Die Überschneidungen zeigt eine Matrix je Paar und ein UpSet-Diagramm der größten Gruppen. Laufende Events zu den gewählten Editionen stehen auf allen Seiten oben und lassen sich wegklicken. Dazu kommen Crypto-Pokémon in Orre, die japanischen Kanto-Ausgaben,
  reguläre eigene Raids in Galar und Paldea sowie belegte Eier mit Ditto in Paldea. Bedingte Entwicklungen mit
  redaktionellem Nachweis zeigen ihre Voraussetzung, etwa 999 Gierspenst-Münzen für Monetigo.
  Starter zählen über mehrere Durchläufe. „Durchgänge je Edition“ zeigt, wie oft jede gewählte Edition gespielt werden muss,
  um alle Arten aus Entweder-oder-Wahlen (Starter, Fossilien, Entwicklungssteine, Geschenke und Tausche; Formwahlen wie Wulaosu) zu bekommen, mit Plan je Durchgang (was wählen,
  ganz durchspielen oder nur bis zur letzten Wahl, Haltepunkt je Durchgang mit „ab wann abgeben“, späte Wahlen gebündelt; Ziel Living Dex oder Pokédex; ohne Schwester-Edition ein zweites Legendäres als Tauschware für das der Schwester; Ultrabestien und Paradox-Pokémon liefert schon ein Spielstand doppelt) und der Zahl für die Edition allein. In „Alle Arten“ (mit Suche) steht je Art, wie sie laut Plan kommt (etwa Starter-Entwicklungen per Zucht); ohne
  „Mehrere Durchgänge je Edition“ zählt nur der erste. Bei der Kaufempfehlung lassen sich 3DS-Ausgangsbestand, Eigentausch und Zusatzwege einstellen; der 3DS-Bestand schließt die früheren Events ein. Mit ihm brauchen Editionen, die nichts darüber hinaus bieten, keinen Durchgang. „Meine Sammlung und Shiny-Ziele“ zeigt die Ziele als Bilder. Historische Events bis zum 3DS zählen standardmäßig und sind auch vor dem ersten Abgleich verfügbar. Offene Arten je Generation und Überschneidungen zwischen Editionen sind im Boxenraster sichtbar. Die Termine für Windewoge und Eisenblatt kommen vom PokéPortal; laufende oder angekündigte Fenster stehen oben im Planer. Die Auswertung funktioniert nach dem Abgleich offline.
  Der [Datenvertrag](docs/livingdex.md) beschreibt Quellen, Datenlücken und lokale Cover. Der
  [Verbindungstest](docs/abrufe.md#verbindungstest) untersucht zusätzliche Datenquellen für die Editionsabdeckung.
- **Fortschritt** (Knopf in der Liste, `#fortschritt`): gefangene Arten je Spiel und in Pokémon HOME, für das gewählte
  Spiel nach Generation und Typ; jede Zeile springt zu den fehlenden Pokémon.
- **Was fehlt mir noch?** (Knopf in der Liste, `#fehlt`): die Arten des Spiel-Dex ohne gefangene Form, nach dem besten
  Weg geordnet (geht jetzt, wild, Geschenk oder einmalig, entwickeln, Tera-Raid, züchten, Tausch-Entwicklung, andere
  Edition), mit Wahl der eigenen Edition und Pokéball direkt auf der Karte; auch für Pokémon HOME und auf Wunsch nur eine
  Generation oder ein Typ (aus dem Fortschritt).
- **Sammelobjekte** (`#sammeln`): Geisterlichter, Icognito, Pflöcke, Schrauben und alles aus der Gruppe „Sammelobjekte“
  aller Karten des Spiels mit Fortschritt; ein Klick öffnet die Karte mit nur dieser Ebene.
- **Typtabelle** der Generation des Spiels; Zeile und Spalte lassen sich festhalten, jede Tabelle hat ihren eigenen
  Typfilter, farbige Zählspalten (stark, schwach, ohne Wirkung bzw. Schwächen, ×4, Resistenzen, Immunitäten). „Mein Team“
  zeigt nur die Typen des Teams und dazu Verteidigung und Angriff je Mitglied.
- **Schadensrechner** (Reiter Team, alle Spiele): eine Attacke gegen die Gegner aus „Gegen Gegner“, das
  eigene Team oder eine eigene Auswahl, mit Level beider Seiten; „Übersicht“ zeigt jedes Mitglied gegen jeden Gegner.
  Item und Fähigkeit des Mitglieds zählen, wo sie immer wirken, dazu Sonne oder Regen und Statusstufen von −6 bis +6 je Wert für beide Seiten
  (nicht in Legenden: Arceus); Generation 1 und 2 mit eigener Formel,
  Legenden: Arceus mit Effort Levels, Let's Go mit AVs. Gegen das eigene Team zählen dessen Items (Offensivweste, Evolith, Fokusgurt).
  Jede Zeile zeigt im Tooltip den Rechenweg: Werte, Grundschaden-Formel mit Zahlen, Faktoren der Reihe nach, Ergebnis.
  Auch Werte-Diagramm und Effort Levels erklären jeden Wert im Tooltip (Anteile, Summe, Formel), ebenso Fangchance und
  Initiative-Liste (Formel mit den eingesetzten Zahlen).
- **Legenden: Z-A**: Abklingzeit jeder Attacke, auch in der Attacken-Wertung. **Pokopia**: die Pokémon des Spiels mit ihren Spezialitäten (auf den Karten und als Filter); die Marken dort sind Spielfortschritt für sich (kein Übertragen, kein Team, Reiter Team ausgegraut). Filter für Kämpfe und Shinys entfallen dort (keine Kämpfe, keine schillernden Pokémon). Der Reiter Attacken zeigt in Pokopia die 15 Attacken, die Ditto von Pokémon lernt: von wem, wo, wie, mit welcher Wirkung, mit Marke „gelernt“ (BisaFans), der Reiter Items die Items von Pokopia mit Gruppe, Fundorten und Bild (Serebii, deutsche Namen und Texte aus dem PokéWiki) und unter „Herstellen“ die Rezepte mit Zutaten, Werkbank, Talent und „Zutat für“ (PokéWiki; Klick auf eine Zutat sucht sie), der Reiter Team das Dorf: alle Habitate mit Bild aus dem Spiel (Serebii) und Aufbau als Kacheln (Tooltip mit Beschreibung und Fundorten, Klick führt zum Item; „Beliebige …“ mit Beispiel-Item, Talent zum Anzünden oder Einschalten), Pokémon als Karten wie im Pokémon-Reiter mit farbiger Häufigkeit (die Detailseite und die Vorschaukarte beim Überfahren zeigen dazu Talente, Habitate und Lieblingsdinge des Pokémon) und Ball zum Abhaken, Tageszeit und Wetter, Marke „gebaut“, Zählern je Habitat und Filter „Pokémon fehlen“, dazu die Bewohner mit Talenten, Umgebung, Lieblingsdingen und Habitaten, filterbar per Klick, die PokéLife-Challenges zum Abhaken (PokéWiki) und die Wünsche der Pokémon je Gebiet mit Aufgabe und Rezept zum Abhaken (Bulbapedia, englisch). Die Spezialitäten tragen die deutschen Spielnamen (Talente); der Reiter Typen zeigt sie mit ihren Pokémon und dem Stand je Talent; „Was fehlt mir noch“ nennt in Pokopia Habitate als Weg.
- **Frühere Basiswerte**: ältere Spiele zeigen die Werte von damals, Generation 1 den Spezial-Wert (Showdown-Mods).
- **Attacken-Liste** mit Kurz-Info zur Wirkung von Status-Attacken (etwa „Angriff −1 (Gegner)“).
- **Karte** (Legenden: Arceus): Jubeldorf und die fünf Gebiete zum Ziehen und Zoomen; Spawnpunkte (Alpha hervorgehoben,
  wer dort wann erscheint), Bäume, Erzbrocken, Haufen, Kisten, Geisterlichter, Icognito, Gedichte und Grabstellen,
  Kristallbrocken, Raum-Zeit-Verzerrungen, Massenauftreten, Pokémon in Bäumen, feste Alphas, Items am Boden,
  Schnellreise und Lager als Ebenen in Gruppen zum Ein- und Ausblenden; Filter für Tageszeit und Wetter; von der
  Detailseite aus mit den Spawnpunkten des Pokémon. Die „Übersicht mit Bildern“
  zeigt je Kartenfeld die häufigsten Pokémon (je größer, desto wahrscheinlicher), die häufigsten im Gebiet und für ein
  gewähltes Pokémon den Vergleich aller Gebiete.
- **Showdown-Text** (Reiter Team): Team aus dem Text von Pokémon Showdown oder PokePaste übernehmen und als Text
  weitergeben, mit Item, Fähigkeit, Wesen, EVs, IVs und Tera-Typ; in Champions mit Punkten statt EVs (Zeile „EVs:“, wie in Showdown).
- **Initiative-Liste** (Team → Initiative-Liste): alle Pokémon des Spiels nach Initiative auf Level 50 oder 100 (Champions: immer 50), mit
  Rückenwind und Wahlschal; das eigene Team steht mit seinem Wert dazwischen.
- **Kampf** (in Champions statt „Karte“, sonst über `#kampf`): Umschalter Einzel (drei aus sechs) und Doppel. Bewertung des Teams mit Rollen und Tempo,
  im Einzel mit Angriffsarten, im Doppel mit Flächenattacken und Gefahr für den Partner, dazu häufige Gegner aus der Nutzungsstatistik von Smogon, ein
  Schadensrechner (Level 50, mit den Attackenwerten von Champions, gegen die häufigsten Gegner mit ihrem häufigsten Set samt Mega-Form, das eigene Team, die Favoriten oder eigene Gegner; umgekehrt auch, wie hart die Gegner das eigene Team treffen), eine Auswahlhilfe für die Teamvorschau (welche drei oder vier gegen die sechs des Gegners) und ein Kampftagebuch mit Bilanz je Kampfart, Saison und eingesetzten Pokémon, das ab 30 Kämpfen auch prüft, ob die Wertung der Teamvorschau taugt. Oben stehen Regelwerk und Saison mit Ablaufdatum (gepflegt in `extra/regelwerke.json`). Werte in Champions: bis zu 32 Punkte je Wert, 66 zusammen, auf der Detailseite eintragen. In Champions heißt „gefangen“ „im Kader“.
- **Raids** (Karmesin/Purpur): alle Tera-Raids aus den Spieldaten mit Tera-Typ, Attacken und Kontern aus dem eigenen Team.
- **Pokémon GO** (als Spiel in der Auswahl): Pokédex der in GO erschienenen Pokémon (PvPoke), auf der Detailseite GO-Werte,
  höchste WP (Level 40, 50, 51), WP beim Fang aus Raids und Forschung, Kumpel-Distanz, Crypto und Sofort- und Lade-Attacken;
  Typwirkung mit den Faktoren von GO; Reiter „Aktuell“ statt „Karte“ mit Raids, Eiern, Feldforschung und Events (Leek Duck);
  Reiter Attacken mit den Werten im Kampf gegen Trainer und DPT, EPT und DPE (Mega-Attacken „+“ mit Marke „Mega“ bei der Mega-Form); auf der Detailseite je Liga WP-Grenze,
  bestes Wertprodukt und Platz in der Rangliste von PvPoke; Reiter Team für die Ligen (drei Plätze, Schwächen, Lücken,
  Vorschläge).
- **Crypto-Pokémon** (Colosseum, XD): auf der Detailseite, mit Trainer, Ort, Level und Attacken.
- **Vergleich**: zwei Pokémon nebeneinander (Werte mit Unterschied, Kurzfazit, Typwirkung, Fähigkeiten, Attacken), über
  „Vergleichen“ auf der Detailseite; „Zum Vergleich merken“ und Favoriten stehen dort zur schnellen Wahl.
- **Typkombinationen** (Reiter Typen): alle 171 Kombinationen als Verteidiger, sortierbar.
- **Karte (Map Genie)**: für jedes Spiel mit Karte bei Map Genie die Orte, Sammelobjekte und Materialien als Ebenen auf Deutsch,
  „Gehe zu“, Suche mit Trefferliste; Symbole lassen sich als gefunden markieren (Rechtsklick). In Legenden: Arceus ist alles
  eine Datenbank: Map Genie und die Spieldaten (Spawnpunkte, Items, Pokémon in Bäumen und Erzbrocken) sind zusammengeführt,
  gleiche Stellen sind ein Punkt. Kacheln, Punkte und Texte liegen auf dem Server; die Karte braucht kein Internet.
  Weitere Kartenquellen: IGN (Schwert/Schild, Let’s Go, alle Punkte), pokemoncompletion (Kristall, Smaragd, Platin) und
  DittoBase (Kristall und Gold/Silber, aus den Spieldaten gezeichnet, mit Trainern samt Team und den wilden Pokémon je Gebiet; was in
  Häusern und Höhlen liegt, steht am Eingang) und RankedBoost (Let’s Go, Feuerrot/Blattgrün: je Ort ein Bild und ein Punkt mit den
  Pokémon je Fangart). HeartGold/SoulSilver hat Johto und Kanto als ganze Welt mit Trainern und Items (HGSS IronMON Map),
  Schwert/Schild und seine Erweiterungen Karten mit allen Raid-Nestern, Pokopia je Gebiet eine Karte von PokeTools (sieben
  Gebiete samt Bubbly Basin und Traum-Inseln, Werkbänke, Tore, Pokémon-Center, Sammelobjekte und Items). Alle übrigen Spiele bekommen die Regionskarte von
  Serebii mit einem Punkt je Ort und den Pokémon dort.
- **Effort Levels** (Legenden: Arceus, Detailseite): Stufe 0 bis 10 je Wert mit Wertrechnung, Ziel und Planer für
  Leistungssand, -kies, -stein und -fels; im Team je Platz gespeichert. Im Reiter Team der Stand aller Mitglieder und was dem
  Team fehlt; die Initiative-Liste rechnet in diesem Spiel mit Effort Levels. Balken und Netz zeigen live, woraus jeder Wert
  besteht (Basiswert, Level, Effort Levels, Wesen, bis zum Ziel).
- **Werte** (übrige Spiele, Detailseite): dasselbe Diagramm mit IVs, EVs und Wesen (bis Generation 2 DVs und Stat Exp, Let's Go AVs),
  Ziel-EVs mit Rest bis 510; im Team je Platz gemerkt.
- **Let’s Go**: Fangen ohne Kampf und Fang-Kombo auf der Detailseite, Partner-Techniken und Geheime Techniken beim Partner.
- **Gebiete** (alle Spiele mit Fundorten): Ort wählen, alle Pokémon dort als Bilder mit Methode, Level, Anteil und Edition;
  Gefangene blass, auf Wunsch nur die fehlenden.
- **Einstellungen** (Leiste mit den Abschnitten, Kästen zum Einklappen, wie im VR-Navigator): ab 0.99.78 in derselben Reihenfolge wie dort und im eShopKompass: Status, Zu erledigen (nur wenn etwas offen ist), Abgleich, Sicherung, Benachrichtigungen, Gast-Modus. Oben die Statuskarte (eingeklappt „Alles in Ordnung“, „Einschränkungen“ oder „Fehler vorhanden“ mit Grund und Speicherplatz; aufgeklappt Abgleich, Speicherplatz nach Teilen, Arbeitsspeicher, Versionen, letzte Sicherung, Hinweise „Anpassung nötig“ des Wächters, der nach jedem Abgleich Neues in den Quellen meldet (ein Spiel ohne Spielprofil, neue Arten, neue GO-Attacken, eine Quelle mit deutlich weniger Einträgen), der monatliche Wiederherstellungstest, der die jüngste Sicherung probehalber zurückholt und prüft, und ein Leistungstest auf Klick mit Antwortzeiten, Größen, Speicher und Rechenzeit), Abgleich mit Zeitplan, Speicherplatz (Datenbanken, Bilder, Kartenkacheln je Quelle und Karte), Quellen, Protokoll und Verbindungstest zum Aufklappen; der Verbindungstest (auch für mögliche
  neue Quellen, mit Probe-Seiten zum Herunterladen) fragt verschiedene Server gleichzeitig an, zeigt seinen Fortschritt und
  läuft weiter, wenn du den Reiter wechselst, Lesezeichen „Seite untersuchen“ für Seiten, deren Karten erst im Browser laden (liest geladene
  Daten-Dateien, Variablen und Kartenmarker in eine Datei; nichts geht an einen Server), „Zu erledigen“ (Abweichungen zwischen
  PokéAPI und Showdown zum Entscheiden), Kopieren und Herunterladen von Protokoll und Test, Sicherung der eigenen
  Daten zum Herunterladen und Einlesen. „Zu erledigen“ lässt sich als Auftrag für einen KI-Chat kopieren, die Antwort
  mit Vorschau einlesen. Die Spieldaten (Datenbank, Protokoll, Übersicht fehlender Bilder) gibt es als ZIP.

## Quellen

| Quelle | Rolle | Lizenz |
|---|---|---|
| [PokéAPI](https://github.com/PokeAPI/pokeapi) (CSV) | Primärquelle: alle Grunddaten, alle Spiele, deutsche Namen, getragene Items (Generation 3 bis 7) | BSD-3 |
| [Pokémon Showdown](https://github.com/smogon/pokemon-showdown) | Gegenprüfung von Werten und Attacken, Merkmale wie „Aufladen“; Formen, Lernlisten, Attackenwerte, Items und eigene Regeln (Attacken, Fähigkeiten, Statusprobleme) in Champions | MIT |
| [PokéAPI-Sprites](https://github.com/PokeAPI/sprites) | Bilder (Sprites und offizielle Artworks) | siehe dort |
| [PKHeX](https://github.com/kwsch/PKHeX) | Fundorte aus den Spieldaten (Strahlender Diamant/Leuchtende Perle, Legenden: Arceus, Karmesin/Purpur, Legenden: Z-A, Mega-Dimension: Gebiet, Level, Alpha, feste Begegnungen); Item-Listen und Itemnamen je Spiel; Lernlisten von Legenden: Z-A | GPL-3.0 |
| [Altissimo](https://github.com/Altissimo1/altissimo1.github.io) | Legenden: Arceus: Kartensymbole, Geisterlichter, Icognito, Gedichte, Grabstellen, Kartenbild Jubeldorf, Rezepte | GPL-3.0 (Kartenbild nur im Datenordner) |
| [PLA-Live-Map](https://github.com/Lincoln-LM/PLA-Live-Map), [JS-Finder](https://github.com/Lincoln-LM/JS-Finder) | Spawnpunkte mit Koordinaten, Tageszeit und Wetter (Legenden: Arceus) | GPL-3.0 |
| [Serebii](https://www.serebii.net) | Kartenbilder (Kacheln) und große Item-Bilder, nur im Datenordner auf dem Server; Abklingzeiten in Legenden: Z-A, Pokémon, Spezialitäten und Items in Pokopia (mit Bildern) | Bilder von Serebii, Spielgrafik von Nintendo |
| [PLA Companion](https://software-notion.de/apps/pla-companion/) | Legenden: Arceus: Schnellreise und Lager | Daten von software-notion.de |
| [Map Genie](https://mapgenie.io) | Interaktive Karten (Orte, Sammelobjekte, Materialien) für jedes Spiel, das es dort gibt; nur im Datenordner, für den privaten Gebrauch | Daten und Kacheln von Map Genie |
| [IGN Maps](https://www.ign.com/maps) | Kachelkarten für Schwert/Schild und Let’s Go mit allen Punkten (über die Abfrage der Seite); nur im Datenordner, für den privaten Gebrauch | Karten von IGN |
| [pokemoncompletion](https://github.com/RainingChain/pokemoncompletion) | Karten für Kristall, Smaragd und Platin (Orte, Pokémon, Items, Trainer, Sammelobjekte); auch für Gold/Silber, Rubin/Saphir, Diamant/Perl | GPL-3.0 |
| [DittoBase](https://www.dittobase.com) | Kristall, Gold/Silber: Karte aus den Spieldaten (selbst gezeichnet), Items, versteckte Items, Trainer mit Team, wilde Pokémon je Gebiet; nur im Datenordner, für den privaten Gebrauch | Daten und Grafik von DittoBase, Spielgrafik von Nintendo |
| [PokéWiki](https://www.pokewiki.de) | Links; deutsche Pokédex-Einträge, Attacken- und Fähigkeitstexte je Spiel, Forschungsaufgaben in Legenden: Arceus; Attackenwerte in Legenden: Arceus (Kraft- und Tempostil), getragene Items, Karte (Kristalle, Verzerrungen, Massenauftreten, Bäume, Alphas, Items am Boden und in Grabstellen); Pokopia: deutsche Itemnamen, Beschreibungen und Fundorte, Habitate, Bewohner (Talente, Lieblingsdinge), Challenges; geplant: Edelhorden | CC BY-SA 3.0 DE |
| [RankedBoost](https://rankedboost.com) | Let’s Go, Feuerrot/Blattgrün: Ortsbilder als Karte und die Pokémon je Ort und Fangart; nur im Datenordner, für den privaten Gebrauch | Daten und Bilder von RankedBoost, Spielgrafik von Nintendo |
| [BisaFans](https://www.bisafans.de) | Aufträge (Nebenmissionen) und Hauptmissionen (Komplettlösung) in Legenden: Arceus, Nebenmissionen in Legenden: Z-A auf Deutsch | Daten von BisaFans, für den privaten Gebrauch |
| [Bulbapedia](https://bulbapedia.bulbagarden.net) | Shiny-Sperren je Spiel; Pokopia: Wünsche der Pokémon (englisch) | CC BY-NC-SA 2.5 |
| [HGSS IronMON Map](https://github.com/kelseyyoung/HGSSIronmonMap) | HeartGold/SoulSilver: Weltkarten Johto und Kanto, Trainer mit Level, Items; nur im Datenordner | MIT (Code), Spielgrafik von Nintendo |
| [PokeTools](https://www.poketools.com/pokopia-map) | Pokopia: ein Bild je Gebiet und die Punkte darauf; nur im Datenordner, für den privaten Gebrauch | Daten und Bilder von PokeTools, Spielgrafik von Nintendo |
| [PKHeX Raid Plugin](https://github.com/Leanny/PKHeX_Raid_Plugin) | Schwert/Schild: Lage und Inhalt der Raid-Nester, Karten der Naturzone, Insel der Rüstung, Schneelande; nur im Datenordner | Daten und Bilder des Projekts, Spielgrafik von Nintendo |
| [Serebii PokéEarth](https://www.serebii.net/pokearth/) | Regionskarten (Johto, Kanto, Hoenn, Sinnoh, Einall, Orre) für die Spiele ohne andere Karte; nur im Datenordner | Bilder von Serebii, Spielgrafik von Nintendo |
| [PokéWiki](https://www.pokewiki.de/) und [Bulbapedia-Archiv](https://archives.bulbagarden.net/) | Regionskarte Kalos (X/Y): Orte aus der Bildkarte des PokéWiki, Bild in groß von Bulbapedia; Inselkarten Alola (Sonne/Mond, USUM) aus den Bildkarten des PokéWiki; nur im Datenordner | Spielgrafik von Nintendo |

Pokémon und alle Namen sind Marken von Nintendo, Creatures und GAME FREAK. Dies ist ein privates Nachschlage-Tool.

## Betrieb auf dem Heimserver

1. Ein Push auf `main` baut per GitHub Actions das Image `ghcr.io/greenkeeperx/pokedex` (Tags `latest`, Version, Commit).
   Das Paket unter *Packages* einmalig auf „public“ stellen oder Portainer Zugang zu GHCR geben.
2. In Portainer einen Stack mit dem Inhalt von `docker-compose.yml` anlegen. Port 8789, Volume `pokedex-daten`,
   Watchtower holt neue Images selbst.
3. Beim ersten Start holt der Container die Daten (einige Minuten, danach die Sprites). Danach gleicht er
   nach Zeitplan ab (Standard: alle 7 Tage zu einer festen Uhrzeit nachts, einstellbar). Ein Neustart mitten im
   Abgleich schadet nicht: Der Stand ist gespeichert, der Lauf wird fünf Minuten nach dem Start fortgesetzt.

Scheitert etwas (eine Quelle antwortet nicht, eine Tabelle lässt sich nicht lesen, ein Haken wird nicht gespeichert),
steht es über der betroffenen Ansicht und unter Einstellungen, Fehler; die technischen Einzelheiten stehen im Protokoll
des Containers.

Aufruf über IP-Adresse oder Namen im eigenen Netz. Für eine Domain `ALLOWED_HOSTS` setzen (siehe Compose-Datei).

### Healthcheck

Portainer zeigt „healthy“, solange das Programm arbeitet: Der Server antwortet, der Datenordner ist beschreibbar, und die Dienste im
Hintergrund (Abgleich und Sicherung, Benachrichtigungen, Karten vorbereiten) laufen. Bei „unhealthy“ nennt `http://<server>:8789/healthz` den
Grund, Einzelheiten stehen im Protokoll des Containers; danach den Container neu starten, von selbst tut Docker das nicht. Was ein
Neustart nicht behebt (Quelle gesperrt, Abgleich mit Fehlern, wenig Platz), steht nur unter Einstellungen, „Status“.

Die Prüfung steht im Image, der Stack braucht keinen `healthcheck`. Die Regeln gelten für alle Tools auf dem Server:
[Betrieb im Container](https://github.com/GreenkeeperX/Bestpreis-Validator/blob/main/docs/betrieb.md).

### Benachrichtigungen

Auf Wunsch meldet der Pokédex Störungen (Abgleich steht, Speicher fast voll, Sicherung veraltet und Ähnliches) über einen eigenen
[ntfy](https://ntfy.sh)-Server aufs Handy. Aus, bis du ihn unter Einstellungen, „Benachrichtigungen“ einträgst; mit gemeinsamer
Geräteliste gelten Adresse und Token für alle Tools. Einrichtung und was wann kommt: [docs/benachrichtigungen.md](docs/benachrichtigungen.md).

### Gast-Modus

Aus, bis du ihn einschaltest: Jeder im Heimnetz darf alles ändern. Eingeschaltet ändern nur freigeschaltete Geräte; alle
anderen sind Gäste, sehen, suchen, filtern und rechnen wie bisher, ändern aber nichts an deinen Daten und bekommen
Protokolle und Einstellungen nicht zu sehen.

1. Startcode holen: Er steht im Protokoll des Containers in der Zeile „Gast-Modus: Startcode …“ (gilt einmal, bei jedem Start neu).
2. Einstellungen, Kasten „Gast-Modus“: Code eingeben und einschalten. Dieser Browser ist das erste freigeschaltete Gerät.
3. Weitere Geräte: dort „Weiteres Gerät freischalten“, am neuen Gerät den QR-Code mit der Kamera öffnen, oder auf „Gast“ in
   der Kopfzeile klicken und den Kurzcode eingeben (zehn Minuten gültig, einmal). Entfernen geht in derselben Liste.

Ein Gast kann einen eigenen Pokédex führen: Ändert er etwas, fragt die Seite, ob er einen anfangen will, und nach einem Namen.
Er beginnt leer und ist gleich ein Konto auf dem Server. „Weiteres Gerät“ in den Einstellungen des Gasts öffnet es auf bis zu
10 Browsern, und eine Zeile unter der Kopfzeile schaltet zwischen dem eigenen und deinem Stand um. Als Datei lässt es sich herunterladen
und wieder einlesen. In seinen Einstellungen sieht ein Gast nur, was ihn angeht: seinen Pokédex, die Ansicht, das Freischalten,
Version und Quellen.

**Was sehen Gäste?** Das Auge in der Kopfzeile, neben der Version, zeigt dir das Tool wie einem Gast (ab 0.99.92; nur an einem freigeschalteten
Gerät, solange der Gast-Modus an ist). Der Server schickt dann auch nur, was Gäste bekommen, und nimmt keine Änderung an. Einen eigenen Pokédex kannst du dabei wie
ein Gast anfangen; er belegt einen Platz, bis du ihn unter „Konten“ löschst. Ein Klick auf
„Gast“ an derselben Stelle führt zurück. Es gilt für diesen Browser und dieses Tool, bis du es beendest oder den Browser schließt.

Es gibt höchstens 10 Konten (einstellbar, 0 = keine für Gäste) zu je 1 MB. Sind alle Plätze belegt, kommt keines dazu, bis du eines
löschst oder mehr erlaubst; ein neues verdrängt nie ein vorhandenes. Von selbst verfällt nur ein von einem Gast angefangenes Konto mit
höchstens drei Einträgen (gefangene Pokémon, Favoriten, Kartenfunde …) und ohne Team, Shiny-Jagd oder Nuzlocke-Lauf, nach einem Tag
ohne Besuch.

Unter „Konten“ im Kasten „Gast-Modus“ siehst du alle und kannst sie umbenennen, koppeln, herunterladen und löschen. „Konto anlegen“
legt eines für jemanden an und zeigt eine Einladung. Der QR-Code oder Link gilt einmal und einen Tag lang, höchstens bis zum nächsten
Neustart. Konten sichert der Server täglich (fast leere nicht) und hebt die Sicherungen 14 Tage auf. „Sicherungen der Konten“ holt einen
früheren Stand zurück, auch den eines gelöschten Kontos.

#### Ein Gerät, alle Tools

Freiwillig: Pokédex, eShopKompass und VR-Navigator können sich eine Geräteliste teilen (ab 0.99.80). Dann schaltest du ein Gerät einmal frei, und
es gilt überall; entfernen ebenso. Wer in einem Tool ändern darf, darf es damit in allen. An und aus ist der Gast-Modus je Tool (ab 0.99.81),
geschaltet von jedem Tool aus. Wo du noch nie geschaltet hast, geht er mit an, sobald er irgendwo an ist.

1. Einmal ein Volume anlegen (Portainer: Volumes, Add volume), Name `geraete`.
2. In jedem Stack zwei Stellen ergänzen, dann mit „Re-pull image“ aktualisieren:

```yaml
    volumes:
      - pokedex-daten:/data
      - geraete:/geraete      # neu

volumes:
  pokedex-daten:
  geraete:                    # neu
    external: true
```

3. Jedes Tool einmal am freigeschalteten Gerät öffnen, dann in einem davon unter Einstellungen, „Gast-Modus“ auf „Dieses Gerät überall
   anmelden“. Die bisherigen Geräte ziehen von selbst um.

Ein neues Gerät schaltest du danach in irgendeinem Tool frei; der Browser läuft einmal kurz durch die übrigen. Jeder Name und jede
IP-Adresse zählt im Browser für sich: Öffnest du ein Tool unter einer neuen Adresse, klicke auf „Gast“ und dann auf „In einem anderen
Tool schon freigeschaltet“. Von da an ist die Adresse bekannt. Tools über https und ihre IP-Adressen über http dürfen gemischt sein. Das alles steht zum Nachschlagen auch im
Kasten „Gast-Modus“ unter „Wie ging das noch mal?“. Fällt der Ordner weg, gilt in jedem Tool die letzte Kopie der Liste weiter.

Sind alle Geräte verloren, den Container neu starten; im Protokoll steht ein neuer Startcode. Dasselbe hilft, wenn
die Liste der Geräte beschädigt ist: Dann bleibt das Tool gesperrt. Der Schutz gilt gegen
Versehen und Neugier im eigenen Netz: Ohne HTTPS geht die Kennung eines Geräts unverschlüsselt durchs Netz.

### Datenordner (`/data`)

- `pokeapi.db`: Spieldaten. Der Abgleich baut sie bei einem neuen Datenstand oder geänderten Importregeln neu.
- `user.db`: deine Teams, Favoriten, Gefangenen und Entscheidungen; der Abgleich berührt sie nie. Tägliche Kopie in `sicherung/` (14 Tage), einmal im Monat probehalber wiederhergestellt (`wiederherstellung.json`)
- `sprites/`, `artwork/`: Bilder (Sprites 96 × 96, offizielle Artworks 475 × 475, zusammen gut 180 MB)
- `settings.json`, `sync.json`: Einstellungen und Stand des Abgleichs (nach jeder Quelle gespeichert)
- `ruhe.json`: Quellen und Server, die nach einer Sperre (403, 429) ruhen, mit dem Ende der Ruhe
- `fehler.json`: was beim Abgleich oder beim Anzeigen gescheitert ist (höchstens 100 Einträge mit Anzahl und Zeitpunkt);
  zu sehen unter Einstellungen, Fehler
- `zugang.json`: ob der Gast-Modus an ist, und die freigeschalteten Geräte (Name, Tage, Prüfsumme der Kennung); mit gemeinsamer
  Geräteliste nur noch die Kopie davon
- `sicherung/konten/`: tägliche Sicherungen der Konten (14 Tage), mit ihren Namen in `namen.json`
- `gaeste/`, `gaeste.json`: eigene Stände der Gäste (je Stand eine Datei wie `user.db`) und Konten, mit Namen, letztem Besuch und den Prüfsummen ihrer Browser
- `melden.json`: Benachrichtigungen (ntfy-Adresse, Kanal, Token, was schon gemeldet ist; mit gemeinsamer Geräteliste sind Adresse und
  Token nur die Kopie von `ntfy.json` dort); nicht in der Sicherung zum Herunterladen
- `bedarf.json`: das Spiel, dessen Karten zuletzt geöffnet wurden; dessen Karten bereitet der Server nach dem Start vor

## Entwicklung

    python3 -m unittest tests.test_all
    DATA_DIR=./data python3 -m app.server      # http://localhost:8789, holt beim Start die Daten

Die Tests laufen ohne Netz gegen eine erfundene Mini-Datenbank, die der echte Importer baut, und prüfen die Oberfläche
im Browser ohne Fenster (Chromium oder Chrome; fehlt er lokal, wird nur dieser Test übersprungen). Bei jedem Pull Request
laufen sie in der CI. Nur lokal: `POKEAPI_DB=./data/pokeapi.db python3 -m unittest tests.test_all` prüft zusätzlich gegen
eine gebaute Datenbank. Welche Tests wo laufen und was kein Test abdeckt: `docs/tests.md`.
Formeln für Schaden, Statuswerte, Typwirkung und Fangchance mit Quellen: `docs/formeln.md`. Was in welchem Spiel gilt
und wie ein neues Spiel dazukommt: `docs/spiele.md`. Die Vergleichswerte der
Schadensrechnung (`tests/schaden_referenz.json`) erzeugt `tools/schaden_referenz.js` aus `@smogon/calc`; das Werkzeug
braucht Node, der Pokédex und seine Tests nicht.
Hinweise zum Arbeiten am Repository: `CLAUDE.md`. Geplantes: `ROADMAP.md`.
