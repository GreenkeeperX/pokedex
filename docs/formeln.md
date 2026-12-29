# Formeln: Schaden, Statuswerte, Typwirkung, Fangchance

Was der Pokédex rechnet, woher die Formel stammt und wie sie abgesichert ist. Regel: keine Formel aus dem Gedächtnis.
Jede steht hier mit Quelle; wo eine Quelle etwas offenlässt, steht das unter „Offen“.

Die Rechnung liegt in `app/schaden.py` (Schaden), `app/effort.py` (Werte in Legenden: Arceus), `app/typen.py`
(Typwirkung) und `app/abfragen/fangen.py` (`catch_chance`, `catch_chance_la`). Tests: Klasse `Rechnen` und
`test_fangchance` in `tests/test_all.py`.

## Schaden je Generation

Quelle für die Reihenfolge und die Rundung: [smogon/damage-calc](https://github.com/smogon/damage-calc) (MIT-Lizenz),
Paket `@smogon/calc` 0.12.0, Dateien `mechanics/gen12.ts`, `gen3.ts`, `gen4.ts`, `gen56.ts`, `gen789.ts`, `util.ts`. Der Code
ist nachgeschrieben, nicht übernommen; der Pokédex braucht das Paket nicht.

`⌊x⌋` heißt abrunden. „Runden“ heißt hier die Rundung des Spiels ab Generation 5: ab mehr als ,5 auf, genau ,5 ab.

| | Grundschaden | danach der Reihe nach |
|---|---|---|
| Gen. 1 | `min(⌊⌊(2·L/5 + 2) · S · A / V⌋ / 50⌋, 997) + 2`; Volltreffer: Level doppelt; A oder V über 255: beide geviertelt | Eigentyp ⌊× 1,5⌋, Typ 1 ⌊⌋, Typ 2 ⌊⌋, Zufall 217–255 von 255 |
| Gen. 2 | wie Gen. 1; vor dem Deckel: Volltreffer × 2, dann Typ-Item ⌊× 1,1⌋ | Wetter ⌊⌋, Eigentyp ⌊× 1,5⌋, beide Typen als ein Produkt ⌊⌋, Zufall |
| Gen. 3 | `⌊⌊(2·L/5 + 2) · A · S / V⌋ / 50⌋`; Typ-Item ⌊× 1,1⌋ und Wahlband am Angriffswert | Fläche ⌊÷ 2⌋, Wetter ⌊⌋, physisch mindestens 1, + 2, Volltreffer × 2, Eigentyp ⌊× 1,5⌋, Typ 1 ⌊⌋, Typ 2 ⌊⌋, zuletzt Zufall 85–100 % ⌊⌋ |
| Gen. 4 | `⌊⌊(2·L/5 + 2) · S · A / 50⌋ / V⌋`; Typ-Item ⌊× 1,2⌋ und Techniker an der Stärke | Fläche ⌊× ¾⌋, Wetter ⌊⌋, + 2, Volltreffer × 2, Leben-Orb ⌊× 1,3⌋, Zufall ⌊⌋, Eigentyp ⌊× 1,5⌋ (Anpassung × 2), Typ 1 ⌊⌋, Typ 2 ⌊⌋, Expertengurt ⌊× 1,2⌋ |
| ab Gen. 5 | `⌊⌊(2·L/5 + 2) · S · A / V⌋ / 50⌋ + 2`; Faktoren an Stärke und Angriff in 4096steln verkettet und gerundet | Fläche (3072), Wetter (6144 oder 2048), Volltreffer × 2 (Gen. 5) oder ⌊× 1,5⌋, Zufall ⌊⌋, Eigentyp (gerundet), Wirkung ⌊⌋, Items am Schluss (Leben-Orb 5324, Expertengurt 4915; gerundet, mindestens 1) |

Sonderfälle, die das Review vom 13.11.2026 genannt hat, und was jetzt gilt:

- **Generation 3 und 4** haben eigene Funktionen (`rolls_gen3`, `rolls_gen4`) mit der Reihenfolge der Faktoren und
  Rundungen ihres Spiels, nicht der ab Generation 5.
- **Generation 2:** Der Drachenzahn wirkt nicht, die Drachenhaut verstärkt Drache (im Spiel vertauscht;
  `TYPE_ITEMS_GEN2`). Der Volltreffer steht vor dem Typ-Item. Beide Typen des Ziels zählen als ein Produkt.
- **Tera:** Eigentyp-Bonus in 4096steln: 4096, + 2048 für einen ursprünglichen Typ, + 2048 für den Tera-Typ. Anpassung:
  + 2048, oder + 1024, wenn der Tera-Typ auch ein ursprünglicher Typ ist. Tera-Typ gleich Originaltyp mit Anpassung ergibt
  also 9216 / 4096 = × 2,25 (`stab_of`). Attacken des Tera-Typs unter Stärke 60 zählen mit 60, nach Techniker und Typ-Item,
  nicht bei Mehrfach-Treffern und Attacken mit Erstschlag.
- **Fähigkeiten des Verteidigers** wirken dort, wo das Spiel sie einrechnet (`DEF_ABILITY_WHERE`): Speckschicht am
  Angriffswert (Gen. 4: an der Stärke), Hitzeschutz und Trockenheit an der Stärke (Hitzeschutz ab Gen. 9 am Angriffswert),
  Flauschigkeit am Schluss. Vorher zählten sie alle wie ein weiterer Typ.
- **Fähigkeiten, die Attacken ändern** (0.99.106, alle in 4096steln an ihrer Stelle in der Kette): Zenithaut, Feenschicht, Frostschicht,
  Elektrohaut und Drachenschicht machen aus Normal einen anderen Typ und erhöhen die Stärke × 4915 (Gen. 6: 5325) (`HAUT`); Attacken, die ihren
  Typ selbst bestimmen, bleiben (`HAUT_NICHT`). Krallenwucht, Eisenfaust, Titankiefer, Megawumme, Scharfkantig und Punk Rock erhöhen die Stärke
  nach Merkmal (`MERKMAL_FAEHIGKEIT`), Stahlprofi, Transistor, Flammenmähne und andere den Angriffswert nach Typ (`TYP_FAEHIGKEIT`).
  Mega-Solarladung rechnet die eigenen Attacken wie bei Sonne. Beim Verteidiger zählen Flauschigkeit und Aura-Abwehr (Kontakt × ½) und
  Filter, Felskern, Prismarüstung (sehr effektiv × ¾). Quelle: `data/abilities.ts` und die Mods der Generationen bei Showdown.
- **Gefriertrockner** trifft Wasser immer sehr effektiv (`typen.fuer_attacke`).
- **Wesen:** ganzzahlig × 110 / 100 oder × 90 / 100, abgerundet (`nature_amp`; so auch PKHeX, `NatureAmp.AmplifyStat`).
- **Was es in einer Generation nicht gibt, wirkt nicht:** Leben-Orb, Expertengurt, Wahlglas, Anpassung und Techniker
  erst ab Generation 4.

**Vergleichswerte.** `tests/schaden_referenz.json` enthält 550 Fälle aus `@smogon/calc` 0.12.0, erzeugt mit
`tools/schaden_referenz.js` (fester Startwert, ein neuer Lauf ergibt dieselbe Datei): Generation 1: 30, 2: 60, 3: 80,
4: 100, 5: 60, 6 bis 8: je 40, 9: 100. Der Test vergleicht je Fall alle 16 Schadenswerte (bis Generation 2: 39) und die
KP. Mit dem Stand 0.56.2 wichen bei Minimum oder Maximum ab: Generation 2: 6 von 60, Generation 3: 20 von 80,
Generation 4: 11 von 100, Generation 5 bis 9: 15 von 280. Der Block `faehigkeiten` (0.99.106) hat 200 weitere Fälle mit Fähigkeiten,
davon 80 für Champions.

### Statusstufen (0.99.113)

    ab Gen. 3:  Wert × (2 + n) / 2  für n ≥ 0,   Wert × 2 / (2 − n)  für n < 0,   abgerundet
    Gen. 1, 2:  Wert × (25, 28, 33, 40, 50, 66, 100, 150, 200, 250, 300, 350, 400) / 100,   abgerundet, 1 bis 999

Quelle: `@smogon/calc` 0.12.0, `mechanics/util.ts` (`getModifiedStat`) und die Funktionen für Angriff und Verteidigung je Generation. `schaden.mit_stufe`,
`schaden.wirksam`, `schaden.stellen`.

- **An welcher Stelle:** ab Generation 4 am Statuswert, vor Item und Fähigkeit; in Generation 3 am Angriffswert erst danach.
- **Volltreffer** übergehen ab Generation 3, was dem Angreifer schadet (seine gesenkten und die erhöhten Werte des Ziels). Generation 1: alle Stufen.
  Generation 2: beide, wenn die Stufe des Angriffs nicht höher ist als die der Verteidigung.
- **Unkenntnis** übergeht die Stufen des Gegners. **Sanctoklinge, Zermürben, Dark Lariat, Tilgungslicht** übergehen die der Verteidigung.
- **Andere Werte:** Body Press nimmt die eigene Verteidigung (samt Stufe), Schmarotzer den Angriff des Ziels (samt dessen Stufe, Punkten und Wesen),
  Psychoschock, Psychostoß und Mystoschwert treffen auf die Verteidigung. Vorher rechneten alle fünf wie jede andere Attacke ihrer Klasse.
- **Zwei Typen in Generation 4:** Der Vergleich zeigte, dass die Reihenfolge der Typtabelle (`GEN3_ORDER`) auch dort gilt; sie ändert das Abrunden,
  wenn sich ×2 und ×½ aufheben.

Der Block `stufen` der Vergleichsdatei hat 330 Fälle: je 30 für Generation 1 bis 9 und 60 für Champions, mit Stufen auf beiden Seiten, Volltreffern,
Unkenntnis, Wahlband und den Attacken oben.

Offen (so umgesetzt, aber nicht belegt oder nicht eingerechnet):

- **Legenden: Z-A** rechnet Statusstufen wie die Hauptreihe; eine Quelle dafür gibt es hier nicht.
- **Kraftvorrat, Überheblichkeit und Strafattacke** werden mit den Stufen stärker; die Stärke bleibt hier die der Attacke.
- **Wankelmut** verdoppelt in Generation 4 die Stufen beim Rechnen; hier zählt die gewählte Stufe.

Nicht eingerechnet (wie bisher): Statusprobleme, Schilde, Felder, Fähigkeiten mit Bedingung. Das ist der
geplante „erweiterte Modus“ des Schadensrechners.

## Legenden: Arceus

### Schaden

    Grundschaden = ⌊ ⌊ ⌊(100 + Angriff + 15 × Level) × Stärke⌋ / (Verteidigung + 50) ⌋ / 5 ⌋

Danach der Reihe nach: Volltreffer × 1,5, Zufall 85 bis 100 % (ganzzahlig, abgerundet), Eigentyp × 5120 / 4096 = × 1,25
(genau ,5 rundet ab), Wirkung × 2,5 / × 2 / × 0,5 / × 0,4 (abgerundet). `schaden.rolls_la`, `schaden.calc_la`.

Quellen:

1. Smogon-Forum, „Legends: Arceus Battle Mechanics Research“
   (https://www.smogon.com/forums/threads/legends-arceus-battle-mechanics-research.3696826/), Beitrag 110 (31.07.2022):
   Rechnung aus dem zerlegten Spiel (Version 1.1.1), mit der Reihenfolge Grundschaden, Statusstufen, Regen/Feuer,
   Volltreffer, Zufall, Eigentyp (5120/4096), Wirkung (0,4 / 0,5 / 1 / 2 / 2,5), Statusprobleme.
2. Die Zerlegung selbst: https://gist.github.com/Lusamine/eae5afb01ad6cf3fe11e76bec8e3de17 mit den Funktionen
   `calc_initial_damage_LA` (dreimal abschneiden: nach × Stärke, nach ÷ (Verteidigung + 50), nach ÷ 5),
   `calc_attack_damage` (Faktoren in 4096steln: bis genau zur Hälfte ab, darüber auf; Zufall `Schaden × Wurf / 100`
   ganzzahlig) und `apply_damage_effectiveness_modifier` (Stufen: 0 = keine Wirkung, 1 bis 5 = × 0,4, 6 = × 0,5,
   7 = × 1, 8 = × 2, 9 bis 13 = × 2,5; abgeschnitten). Die Beiwerte 100, 15, 50 und 5 liest das Spiel aus einer
   Tabelle; sie stehen im Forum (Beiträge vom 12. bis 14.02.2022) und ergeben das Beispiel unten.
3. **Messung im Spiel** (Beitrag 107): Level 70, Angriff 204, Stärke 100 mit Eigentyp gegen Verteidigung 44 ergab
   305, 309, 312, 316, 320, 324, 327, 330, 334, 337, 341, 345, 349, 352, 356, 360. Die Formel oben liefert genau diese
   16 Werte (Test `test_legenden_arceus_schaden`); die Rundung der Hauptreihe läge bei fünf davon um 1 daneben. Der
   Pokédex rechnet für diese Werte (Basis 110 und 10, Level 70, Effort Level 0) auch Angriff 204 und Verteidigung 44.

Offen (so umgesetzt, aber nicht belegt):

- **Mindestens 1 Schaden.** Die gelesenen Funktionen kappen nicht nach unten; ob der Aufrufer es tut, steht nicht in den
  Quellen. Angenommen wie in der Hauptreihe. Betrifft nur Treffer, die rechnerisch 0 ergäben.
- **Nicht eingerechnet:** starker und schneller Stil, Statusstufen (× 1,5 und × 0,66), „Wilde Macht“ der Alpha-Pokémon
  (Werte × 1,5), Regen, Verbrennung, Frostbeule, Schläfrigkeit, Fixierung. Die Werte dazu stehen im Beitrag 110.

### Statuswerte und Effort Levels

    KP          = ⌊(Level/100 + 1) × Basis + Level⌋ + Bonus
    andere      = Wesen(⌊(Level/50 + 1) × Basis / 1,5⌋) + Bonus        Wesen: × 110 / 100 oder × 90 / 100, abgerundet
    Bonus       = (√Basis × Faktor + Level) / 2,5, kaufmännisch gerundet
    Faktor je Stufe 0–10: 0, 2, 3, 4, 7, 8, 9, 14, 15, 16, 25

Quelle: PKHeX, `PKHeX.Core/PKM/PA8.cs` (`GetStatHp`, `GetStat`, `GetGanbaruStat`) und `IGanbaru.cs` (Faktoren; Stufe aus
den DVs: 31 → 3, ab 26 → 2, ab 20 → 1). PKHeX prüft damit, ob die Werte eines Pokémon zum Spiel passen, und rechnet
deshalb wie das Spiel mit einfacher Genauigkeit; `effort.f32` bildet das nach. Dieselben Formeln nennen Bulbapedia
(„Effort level“) und Pokébip. Nur die Formel ist nachgeschrieben, kein Code übernommen (PKHeX steht unter GPL-3.0).

Geändert mit 0.57.0: Das Wesen wirkt auf den abgerundeten Grundwert (vorher auf den ungerundeten), und die Rechnung
folgt der einfachen Genauigkeit. Über alle Basiswerte 1 bis 255 und Level 1 bis 100 ändert sich damit bei neutralem
Wesen etwa 3 von 1000 Werten um 1, mit förderndem oder hemmendem Wesen gut 4 von 10.

### Typwirkung

Doppelt sehr effektiv × 2,5 statt × 4, doppelt nicht sehr effektiv × 0,4 statt × ¼, Eigentyp × 1,25 statt × 1,5
(`typen.for_la`, `typen.combine`). Quelle: `apply_damage_effectiveness_modifier` (oben) und der Forschungsfaden. Die
Regel hängt an der Typtabelle des Spiels (`typen.Chart.doppelt`, `.stab`); Detailseite, Typtabelle, Teambewertung,
Typ-Duell, Attacken-Wertung und Schadensrechner lesen sie von dort, die Oberfläche bekommt sie über `/api/typen`
(`doppelt`) und rechnet nur in `effMul` zusammen.

## Fangchance

Quelle: Bulbapedia, „Catch rate“ (https://bulbapedia.bulbagarden.net/wiki/Catch_rate).

    a = (3 × KPmax − 2 × KP) / (3 × KPmax) × Fangrate × Ball × Status        ab a = 255 fängt der Ball immer

| | Probe | Zahl der Proben |
|---|---|---|
| Gen. 1 und 2 | eigene Formeln; der Pokédex zeigt `a / 255` als Richtwert (`fang_grob`) | |
| Gen. 3 und 4 | `b = ⌊1048560 / ⌊√⌊√⌊16711680 / ⌊a⌋⌋⌋⌋⌋`, a mindestens 1 | 4 |
| Gen. 5 | `b = ⌊65536 × (a / 255)^0,25⌋` | 3 |
| ab Gen. 6 | `b = ⌊65536 × (a / 255)^0,1875⌋` | 4 |

Jede Probe gelingt mit `b / 65536`. Generation 5 und spätere kommen beide auf `(a/255)^0,75`. Bis 0.56.2 rechnete
Generation 5 mit dem Exponenten 0,1875 und drei Proben: Fangrate 45, volle KP, Pokéball zeigte 20,3 % statt 11,9 %.
Generation 3 und 4 rechneten mit `a / 255` (5,9 % statt 6,2 % im selben Fall).

Nicht eingerechnet: kritischer Fang (ab Generation 5), dunkles Gras, Fangkraft, Boni durch Level und Pokédex.

**Legenden: Arceus** (`catch_chance_la`, in der Oberfläche `fangLA`):

    a = 0,75 × Fangrate (+ 10 im Massenausbruch) + 30 × (Rang + KP-Faktor × Status × Ball × Verhalten × Rücken × Beere)
    b = 65535 × (1 − √(1 − a/255)), zwei Proben, eine muss gelingen

**Bälle aus Hisui.** Eine Tabelle, `abfragen.HISUI_BALLS`; die Oberfläche bekommt sie über `/api/meta` (`hisui_baelle`)
und führt keine eigene mehr (ein Test prüft das). Vorher gab es drei Tabellen mit verschiedenen Werten (Zentnerball 1,75
oder 1,25, Flügelball 1,25 oder 1,5, Pokéball 0,75 oder 1).

| Ball | Faktor | verstärkt | wann |
|---|---|---|---|
| Pokéball / Superball / Hyperball | 0,75 / 1,5 / 2,25 | | |
| Schwerball / Zentnerball / Tonnenball | 1 / 1,75 / 2,5 | 1,25 / 2 / 2,75 | Pokémon hat dich nicht bemerkt, oder im Kampf |
| Federball / Flügelball / Düsenball | 1 / 1,25 / 2 | 1,25 / 2 / 2,75 | Pokémon fliegt |

Offen: **Federball.** Die Tabelle im Artikel „Catch rate“ nennt 0,5 als Grundwert, der Artikel „Feather Ball“ nennt × 1
und × 1,25 nur „bei bestimmten fliegenden Begegnungen“. Der Pokédex nimmt wie bisher 1. Wer es im Spiel prüfen kann:
Ein Federball auf ein Pokémon am Boden entscheidet es.

## Schillernde Pokémon (Shiny-Jagd)

Quellen: Bulbapedia, „Shiny Pokémon“ (https://bulbapedia.bulbagarden.net/wiki/Shiny_Pok%C3%A9mon), für Karmesin und
Purpur zusätzlich Serebii (https://serebii.net/scarletviolet/shinypokemon.shtml); Stand 19.11.2026. Die Tabelle liegt
gepflegt in `extra/shiny_quoten.json`, gerechnet wird in `app/jagd.py`.

**Würfe.** Für eine Begegnung prüft das Spiel n Werte, jeder ist mit 1/Nenner schillernd (Nenner 8192 bis Generation 5,
4096 ab Generation 6). Die Quote ist

    p = 1 − (1 − 1/Nenner)^n

Die Methoden unterscheiden sich nur in n: Grundwurf, Zusatzwürfe der Kette (`stufen`: ab welchem Zählerstand wie viele,
oder `je`: so viele je Zählerstand bis zu einer Grenze), Optionen (Lockparfüm, Forschung, Schillerkraft) und Schillerpin
(`pin` je Spiel: 2, in Legenden: Arceus 3, 0 wo es keinen gibt). Mit dieser Formel kommen alle Dezimalwerte der
Quellen auf zwei Stellen heraus, etwa 2 Würfe 1/2048,25, 7 Würfe 1/585,57, 26 Würfe 1/158,02 (Tests `Jagd`). Daraus
ließ sich auch die Zahl der Würfe ablesen, wo die Quelle nur die Quote nennt: In der Fang-Kombo von Let's Go sind es
3, 7 und 11 Zusatzwürfe (1/1024,38 bei Kombo 11), in der SOS-Kette 4, 8 und 12 (1/819,6 bei Kette 11).

Wo die Quelle n/Nenner schreibt (Masuda-Methode 6/4096, Kettenangeln 41/4096, Schillerpin in Generation 5 3/8192),
rechnet der Pokédex mit n Würfen; der Unterschied ist höchstens 0,5 % (1/683,08 statt 1/682,67).

| Methode | Würfe | Spiele |
|---|---|---|
| Zufällige Begegnung | 1 | alle mit Eintrag |
| Masuda-Methode | 5 in Generation 4, sonst 6 | DPPt, HGSS, ab Schwarz/Weiß mit Zucht |
| Kettenangeln | 1 + 2 je Fang in Folge, ab 20 gleich | X/Y, ORAS |
| SOS-Kette | +4 ab 11, +8 ab 21, +12 ab 31 | Sonne/Mond, Ultrasonne/Ultramond |
| Fang-Kombo | +3 ab 11, +7 ab 21, +11 ab 31; Lockparfüm +1 | Let's Go |
| Besiegte derselben Art | +1 ab 1, +2 ab 50, +3 ab 100, +4 ab 200, +5 ab 300, +6 ab 500 | Schwert/Schild |
| Massenausbruch (Legenden: Arceus) | 26; Massiver Massenausbruch 13; Forschung Stufe 10 +1, perfekt +3 | Legenden: Arceus |
| Massenausbruch (Karmesin/Purpur) | +1 ab 30, +2 ab 60; Schillerkraft +1 bis +3 | Karmesin/Purpur |

Feste Quoten der Quelle statt Würfen: Pokéradar ab Kette 40 (41/8192 in DPPt, 1/99 in SDLP), Dyna-Abenteuer etwa
1/300, mit Schillerpin etwa 1/100.

**Bis jetzt.** Der Zähler zählt Begegnungen, die Quote gilt für die nächste beim aktuellen Zählerstand. Die
Wahrscheinlichkeit, in z Begegnungen mindestens ein schillerndes gesehen zu haben, ist `1 − Π (1 − p(k))` für k von 0
bis z − 1; zwischen zwei Stufen ist p gleich, das Produkt also eine Potenz (`jagd.schon`).

Offen (so umgesetzt, aber nicht belegt):

- **Pokéradar unter Kette 40.** Die Quelle nennt Werte erst ab 40. Darunter zeigt der Pokédex die Grundquote und sagt,
  dass sie eine Untergrenze ist; „bis jetzt“ ist dann ebenfalls eine Untergrenze.
- **Pokéradar in SDLP mit Schillerpin** und andere feste Quoten ohne Wert mit Schillerpin: der Schillerpin ist nicht
  eingerechnet, die Jagd sagt das.
- **Schwert/Schild, Besiegte derselben Art.** Die Quelle nennt die Zusatzwürfe neben der Chance auf ein funkelndes
  Pokémon (1,5 bis 3 %). Ob sie nur bei einem funkelnden Pokémon gelten, steht dort nicht eindeutig; der Pokédex nimmt
  die Quote der Tabelle.
- **Ohne Eintrag:** DexNav (ORAS), Pokéradar und Kontaktsafari in X/Y, Zucht mit schillerndem Elternteil in
  Generation 2, Legenden: Z-A über die Grundquote hinaus (Methoden, Schillerpin). Colosseum und XD haben keinen
  Eintrag (keine wilden Begegnungen), Champions und Pokopia auch nicht.

## Ei-Attacken

Quelle: Bulbapedia, „Egg Move“ (https://bulbapedia.bulbagarden.net/wiki/Egg_Move), Stand 19.11.2026. Gerechnet wird in
`app/abfragen/eikette.py`; welche Regel ein Spiel hat, sagt das Spielprofil (`zucht`, `eiattacken`).

**Zucht.** Das Ei erbt eine Ei-Attacke, wenn ein Elternteil sie kann: bis Generation 5 nur der Vater, ab Generation 6
beide. Die Art des Eis bestimmt die Mutter (oder der Partner von Ditto). Über Artgrenzen hinweg gibt deshalb immer ein
männlicher Elternteil weiter, der eine Ei-Gruppe mit der Mutter teilt; das gilt in allen Generationen und ist die Regel,
nach der die Kette sucht. Ditto gibt nichts weiter. Wer nur mit Ditto züchten kann (geschlechtslos, wie Sterndu in der
Quelle, oder nur männlich), erbt keine Ei-Attacken.

**Kette.** Ein Schritt ist ein Ei: Vater (♂, Art mit Männchen, nicht Unbekannt oder Ditto) und Mutter (♀, eine Art
derselben Familie wie das Ei, die Weibchen hat) teilen eine Ei-Gruppe. Am Anfang steht ein Vater, der die Attacke
selbst lernt (Level, TM, Lehrer …); jeder weitere Vater hat sie als Ei-Attacke geerbt, seine Familie muss sie also als
Ei-Attacke haben. Gesucht wird rückwärts von der Familie des gewählten Pokémon (Breitensuche, höchstens fünf Schritte);
eine Familie kommt nur einmal vor, außer ein Vater der eigenen Familie lernt die Attacke selbst (etwa die Endstufe per
Level für die Basisstufe).

**Karmesin und Purpur** (`eiattacken`: `spiegelkraut`): Im Picknick lernt ein Pokémon mit Spiegelkraut und freiem
Platz eine Ei-Attacke von einem anderen Pokémon der Gruppe, ohne Ei-Gruppe; laut Quelle der einzige Weg für nur
männliche und geschlechtslose Pokémon. Die Kette ist dann ein Schritt.

**Besondere Eier.** Volttackle für Pichu ist keine Ei-Attacke: ab Smaragd kann ein gezüchtetes Pichu sie, wenn ein
Elternteil einen Kugelblitz trägt. Die PokéAPI führt das als eigene Lernmethode; die Kette zeigt ihren Text.

Offen (so umgesetzt, aber nicht belegt oder bewusst weggelassen):

- **Nur Arten des Spiel-Dex.** Arten, die nur per Tausch oder aus HOME ins Spiel kommen, stehen nicht in der Kette.
- **TM-Vererbung bis Generation 5** (das Ei erbt TM-Attacken des Vaters, wenn es sie lernen kann) ist kein Schritt der
  Kette; sie betrifft keine Ei-Attacke.
- **Weitergabe im Pokémon-Hort** (Schwert/Schild, Strahlender Diamant/Leuchtende Perle: zwei Pokémon derselben Art,
  eins mit freiem Platz) sucht die Kette nicht; sie bringt keine neue Art in die Kette.
- **Mutter mit der Attacke ab Generation 6**: Die Kette nutzt sie nicht, weil die Mutter dieselbe Familie wie das Ei
  hat; die Kette wäre nicht kürzer.

## Nuzlocke

Quellen: Bulbapedia, „Nuzlocke Challenge“ (https://bulbapedia.bulbagarden.net/wiki/Nuzlocke), Smogon, „An Introduction
to Pokémon Nuzlockes and Challenges“ (https://smogon.com/articles/introduction-nuzlockes); Stand 19.11.2026. Umgesetzt in
`app/nuzlocke.py`.

- **Grundregeln:** Je Gebiet zählt nur die erste wilde Begegnung; ein besiegtes Pokémon ist tot. Ein Gebiet ist, was
  im Spiel als Fundort („Getroffen in“) erscheint (Smogon; Bulbapedia „'Met in' Confirmation“).
- **Dupes-Klausel:** Eine Art (oder Entwicklungsreihe), die schon gefangen ist, zählt nicht als erste Begegnung
  (beide Quellen; die Reihe ist eine Variante bei Smogon). Gefangen heißt hier: im Team, in der Box oder tot.
- **Shiny-Klausel:** Ein schillerndes Pokémon darf zusätzlich gefangen werden (beide Quellen).
- **Levelgrenze:** das Level des stärksten Pokémon im Team des nächsten Arenaleiters, der Top Vier oder des Champs
  (Bulbapedia: „the next Gym Leader/Elite Four/Champion's highest-levelled Pokémon“).
- **Soul-Link** (Bulbapedia, Smogon, Soul-Link-Regeln unter
  https://emeraldvoid.github.io/pokemon-challenges/soul-link.html): zwei Spieler, die ersten Begegnungen eines Gebiets
  sind gekoppelt. Stirbt eins, stirbt der Partner mit; kommt eins in die Box, kommt der Partner mit; misslingt ein Fang,
  gibt der andere seins auf (freilassen oder für immer in die Box; der Pokédex legt es in die Box). Wahlweise darf kein
  Typ in beiden Teams vorkommen (Bulbapedia: „If either player is using a Pokémon of a certain type, the other player
  cannot use any Pokémon of that same type“).
- **Niederlage:** Laut Bulbapedia endet der Lauf, wenn kein Pokémon mehr lebt; mit „Full Wipe“ schon bei einer
  Niederlage im Kampf, auch wenn in der Box noch welche leben. Smogon überlässt es dem Spieler. Der Lauf wählt „Lauf
  vorbei“ oder „weiter mit der Box“; eine Niederlage im Kampf sieht der Pokédex nicht, den Stand des Laufs setzt der
  Spieler.

Offen (so umgesetzt, aber nicht belegt):

- **Gebiete** sind die Fundorte des Pokédex (PKHeX, sonst PokéAPI). Sie können feiner oder gröber sein als „Getroffen
  in“ im Spiel; ein Gebiet, das fehlt, lässt sich von Hand eintragen.
- **Reihenfolge der Bosse** nach ihrem höchsten Level, nicht nach dem Spiel; Rückkämpfe zählen nicht. Die Bosse kommen
  aus den Trainerteams des PokéWiki. Ohne sie (oder in Spielen ohne Arenen) gibt es keine Levelgrenze, die Ansicht sagt
  das.
- **Level im Team** trägt der Spieler selbst ein; der Pokédex liest keinen Spielstand.
- **Soul-Link:** Shiny und Geschenke haben keinen Partner (die Quellen sagen dazu nichts). Die Dupes-Klausel gilt je
  Spieler. Zurück ins Team holt der Pokédex den Partner nur, wenn er lebt.

## HOME-Boxen

Umgesetzt in `app/abfragen/home.py`, Werte in `app/spiele.py` (`HOME_BOX`, `HOME_PLAETZE`, `HOME_NICHT_LAGERBAR`,
`HOME_FRAGLICH`); HOME-Planplätze geprüft am 03.12.2026.

- **Plätze je Plan**: 30 im Basis-Plan und 9.000 im Premium-Plan seit HOME 4.1.0 vom 06.10.2026.
  [Pokémon HOME](https://home.pokemon.com/en-us/), [Nintendo-Änderungsprotokoll](https://en-americas-support.nintendo.com/app/answers/detail/a_id/49104/p/856).
- **Nicht lagerbar** (Serebii, „Undepositable Pokémon“, https://serebii.net/pokemonhome/nondepositablepokemon.shtml:
  „there are some Pokémon forms that you can't actually deposit … either form changes that take place within battle,
  require a hold item to change, or are combined Pokémon“): Mega-Entwicklungen, Proto-Kyogre und -Groudon, Formeo
  (Sonnen-, Regen-, Schneeform), Zen-Modus, Klingenform, Kampfformen allgemein (Feld `kampfform` der Datenbank, aus
  `is_battle_only` der PokéAPI); dazu nach der Liste Giratina, Dialga und Palkia (Urform) sowie Kyurem (Schwarz,
  Weiß). Die Typen von Arceus und Genesects Module stehen ebenfalls dort; der Pokédex führt sie nicht als eigene Form.
- **Einteilung:** nach der Nummer im Nationaldex; mit Formen folgen die Formen einer Art ihrer Standardform. Box, Reihe
  und Spalte: Platz *n* (ab 0) liegt in Box ⌊*n*/30⌋ + 1, Reihe ⌊(*n* mod 30)/6⌋ + 1, Spalte (*n* mod 30) mod 6 + 1.

- **Spielbar im Kampfspiel** (0.99.110, `spielbar_im_kampf`): eine Form mit Punkt steht im Kader von Champions (Showdown, `formats-data` des
  Champions-Mods, siehe `docs/abrufe.md`), und vom Spiel der Boxen führt ein Weg über HOME dorthin (`spiele.home_weg`). Bei „Arten“ genügt eine
  Form der Art; „davon markiert“ zählt nur Plätze, von denen eine Form aus dem Kader markiert ist. Mega-Formen zählen nicht (sie entstehen
  im Kampf), Vorentwicklungen nur, wenn sie selbst im Kader stehen. Das Kampfspiel ist das Spiel mit `kampf` im Spielprofil.

Offen (so umgesetzt, aber nicht belegt):

- **Besuch in Champions je Form** (auch für die Teamsuche aus HOME, `aus_home`, 0.99.111)**:** Der Kader sagt, was dort antritt, nicht, welche Form HOME als Besuch zulässt. Bisher keine Liste dazu.
- **30 je Box, 6 Spalten:** Einteilung der Projektansicht. Die offiziellen Tabellen oben bestätigen die Gesamtplätze.
- **Liste nicht lagerbarer Formen:** Die Seite von Serebii war nur bis Nr. 740 lesbar. `HOME_FRAGLICH` führt Formen,
  bei denen offen ist, ob HOME sie als eigene Form lagert: Herrscher-Formen, Partner-Pikachu und -Evoli, Unendynamax,
  Necrozma (Abendmähne, Morgenschwingen), Coronospa (Reiter), die Masken von Ogerpon, die Kerne von Meteno und Formen,
  die sich nur in der Fähigkeit unterscheiden (Zygarde mit Wandlungsfähigkeit, Ash-Quajutsu-Fähigkeit, Wuffels mit
  Tempomacher). Die Boxen zeigen sie getrennt und zählen sie nicht.
- **Formen, die nur anders aussehen** (Vivillon, Alcremie, Hüte von Pikachu und Ähnliches), führt der Pokédex nicht als
  eigene Form; eine Living Dex mit allen Optikformen kann er deshalb nicht zeigen.

## Pokémon GO

Quelle für Werte, Formel und Faktoren ist PvPoke (MIT-Lizenz), das GO-Kämpfe nachrechnet:

- **WP** (`pokemongo.wp`): abgerundet (Angriff + IV) · √(Verteidigung + IV) · √(Ausdauer + IV) · CPM² / 10, mindestens 10
  ([Pokemon.js](https://github.com/pvpoke/pvpoke/blob/master/src/js/pokemon/Pokemon.js), `calculateCP`). Den
  Multiplikator je Level (1 bis 55 in halben Schritten) übernimmt `pokemongo.CPM` aus derselben Datei (`cpms`).
  Vergleichswerte im Test: Bisaknosp mit 0/0/0 auf Level 25 hat bei PvPoke `level25CP` 1002; Mewtu 4178 (Level 40) und
  4724 (Level 50) mit 15/15/15, im Raid 2294 bis 2387.
- **Fang aus Raids und Forschung**: Level 20 (mit Wetterbonus 25), Werte von 10/10/10 bis 15/15/15. Das ist die übliche
  Regel der Spielerseiten (etwa Leek Duck, dessen WP-Spannen dieselben Zahlen zeigen); eine Quelle von Niantic gibt es nicht.
- **Höchstes Level**: 50, mit Bester-Kumpel-Bonus 51 (`pokemongo.LEVEL`).
- **Typwirkung** (`typen.for_go`): sehr effektiv ×1,6, nicht sehr effektiv ×0,625, keine Wirkung der Hauptreihe ×0,390625;
  zwei Typen als Produkt (×2,56, ×0,244 …), Eigentyp ×1,2
  ([DamageCalculator.js](https://github.com/pvpoke/pvpoke/blob/master/src/js/battle/DamageCalculator.js), `DamageMultiplier`).
- **Attacken**: Stärke, Energie und Runden aus `moves.json` von PvPoke gelten für Kämpfe gegen Trainer. Raids und Arenen
  rechnen mit anderen Werten; die zeigt der Pokédex nicht.
- **Mega-Attacken „+“** (seit 0.99.91): `moves.json` markiert sie mit `isMegaMove` (etwa `DISCHARGE_PLUS`, Ladungsstoß+),
  `pokemon.json` nennt sie bei der Mega-Form unter `extraChargedMoves`. Laut Niantic ([More Mega updates](https://pokemongo.com/en/news/more-mega-updates-2026))
  sind es zusätzliche Lade-Attacken in der Mega-Entwicklung, deren Stärke mit der Mega-Stufe steigt; nutzbar in der GO
  Battle League, nicht gegen Arenen. Der Pokédex zeigt die Werte von PvPoke, ordnet sie der Mega-Form als Lade-Attacke mit
  der Marke „Mega“ zu und hängt das „+“ an den deutschen Namen der Attacke der PokéAPI. Andere `extraChargedMoves`
  (Würggeschoss von Schalellos) bleiben außen vor. Offen: wie die Stärke je Mega-Stufe wächst; PvPoke führt einen Wert.
- **Kennzahlen der Attacken** (`abfragen.go_kennzahlen`, Reiter Attacken seit 0.99.25): Sofort-Attacken Schaden je Runde
  (DPT = Stärke ÷ Runden) und Energie je Runde (EPT = Energie ÷ Runden), Lade-Attacken Schaden je Energie (DPE = Stärke ÷
  Energie); eine Runde dauert 0,5 Sekunden. Begriffe nach Pokémon GO Hub
  ([PvP Move Stats](https://pokemongohub.net/post/pvp/pvp-move-stats-in-pokemon-go/): „Damage per turn … Energy per turn …
  Damage per energy“, „Each turn lasts for 0.5s“). Ohne Eigentyp und Typwirkung, auf zwei Stellen gerundet. Vergleichswerte
  im Test aus `moves.json` (Konter, Lehmschuss, Zielschuss, Aquahaubitze, Fauna-Statue, Spukball).

- **Ligen und Wertprodukt** (`pokemongo.werte`, `pokemongo.liga`, seit 0.99.26): Angriff und Verteidigung im Kampf =
  (Basis + IV) · CPM, KP = abgerundet (Ausdauer + IV) · CPM; Wertprodukt = Angriff · Verteidigung · KP, in Tausend wie
  `stats.product` in den Ranglisten von PvPoke ([Pokemon.js](https://github.com/pvpoke/pvpoke/blob/master/src/js/pokemon/Pokemon.js)).
  Je Liga (WP-Grenze 1500, 2500, ohne) das höchste Level bis 50 mit WP unter der Grenze; die besten Werte sind die
  4096 IV-Kombinationen mit dem höchsten Wertprodukt auf ihrem höchsten Level (Gleichstand: mehr Angriff, dann kleinere
  Summe). Vergleichswerte im Test: Melmetal mit den Standardwerten der Superliga (Level 15,5, 4/10/14) Angriff 120,9,
  Verteidigung 105,1, KP 146, Produkt 1858; Azumarill (Level 43, 4/15/13) 2400; das beste Azumarill der Superliga ist
  0/15/15 auf Level 45,5 mit 1499 WP. Bis Level 50 wie PvPoke ohne Kumpel-Bonus (Entscheidung 08.12.2026, offen im
  Kurzkonzept); Angriff und Verteidigung zeigt der Pokédex wie PvPoke auf eine Stelle abgeschnitten.
- **Rollen in der Rangliste**: Das Feld `scores` hat sechs Teilwertungen in der Reihenfolge Lead, Closer, Switch,
  Charger, Attacker, Consistency (`pokemongo.ROLLEN`; geprüft am 08.12.2026 gegen die Ranglisten je Rolle: Melmetal
  87,7 / 86,6 / 91 / 94,6 / 85,1 / 94 in beiden).

- **Team für die Ligen** (`abfragen.go_team`, seit 0.99.27): eine gemeinsame Schwäche ist ein Angriffstyp, der zwei oder
  mehr Mitglieder sehr effektiv trifft (Faktor ≥ 1,6), während keines widersteht (≤ 0,625). Eine Lücke ist ein Konter
  eines Mitglieds aus der Rangliste, gegen den keine empfohlene Attacke des Teams sehr effektiv ist. Vorschläge kommen aus
  den ersten 150 der Rangliste, geordnet nach geschlossenen Lücken, dann nach Platz. Das ist eine eigene Faustregel, keine
  Kampfrechnung; PvPoke simuliert die Kämpfe selbst.

Offen: WP von Crypto- und Mega-Pokémon im Kampf (Angriff ×1,2 und Verteidigung ×0,83 bei Crypto) rechnet der Pokédex nicht.

## Champions: Statuspunkte

Statt EVs vergibt man in Champions Statuspunkte: höchstens 32 je Wert und 66 zusammen. IVs sind immer 31, gekämpft wird immer
auf Level 50. Quellen: Bulbapedia, [„Stat point“](https://bulbapedia.bulbagarden.net/wiki/Stat_point), und Pokémon Showdown,
[`data/mods/champions/scripts.ts`](https://github.com/smogon/pokemon-showdown/blob/master/data/mods/champions/scripts.ts)
(`statModify`: „The first stat point gives 4 EVs and the others give 8 EVs.“).

- KP = Basis + Punkte + 75
- übrige Werte = ⌊(Basis + Punkte + 20) × Wesen⌋, Wesen ganzzahlig × 110 / 100 oder × 90 / 100

Herleitung aus der Formel ab Generation 3: Auf Level 50 mit IV 31 ist ⌊(2 × Basis + 31 + ⌊EV / 4⌋) × 50 / 100⌋ =
Basis + 15 + ⌊(⌊EV / 4⌋ + 1) / 2⌋. Der letzte Teil steigt bei EV 4, 12, 20 … 252 um je 1, also genau 32-mal: n Punkte sind
8 × n − 4 EVs (`schaden.sp_ev`), und EVs sind ⌊(EV + 4) / 8⌋ Punkte (`schaden.ev_sp`). Mit „+ 5“ und bei den KP „+ Level + 10“
kommen die 20 und 75 heraus. 510 EVs ergeben höchstens 66 Punkte. Deshalb rechnet der Schadensrechner mit der Formel der Generation 9
und den gleichwertigen EVs weiter; der Test `test_schaden` vergleicht beide Wege für alle Basiswerte, Punkte und Wesen.
Beispiel: Basis 130 mit 32 Punkten und steigerndem Wesen = 200, Basis 102 ohne Punkte mit senkendem Wesen = 109.

Der Text von Showdown führt die Punkte in der Zeile „EVs:“. Steht dort ein Wert über 32, sind es EVs aus einem anderen Spiel; der
Import rechnet sie um und sagt es. Eine Terakristallisierung gibt es in Champions nicht (Showdown, `canTerastallize` im selben Mod).

Schaden: sonst wie Generation 9. `@smogon/calc` 0.12.0 rechnet Champions getrennt (`mechanics/champions`); 80 Vergleichsfälle daraus
stehen in `tests/schaden_referenz.json` und stimmen Wert für Wert. Eigene Messungen im Spiel gibt es hier nicht.

### Regelwerke und Saisons (0.99.108)

`extra/regelwerke.json`, gerechnet in `app/regelwerk.py`. Tage nach [Serebii](https://www.serebii.net/pokemonchampions/rankedbattle.shtml)
(Regelwerke M-A bis M-D, Saisons M-1 bis M-9, abgerufen 29.12.2026), Uhrzeit nach
[Bulbapedia](https://bulbapedia.bulbagarden.net/wiki/Ranked_Battles_Seasons_in_Pok%C3%A9mon_Champions): Beginn 02:00 UTC, Ende 01:59 UTC. Dort
beginnt nur M-2 um 04:00 UTC; gerechnet wird auch sie ab 02:00.

- Das Kampftagebuch speichert den Zeitpunkt, nicht die Saison; sie wird beim Lesen abgeleitet.
- Offen (angenommen): Nach der letzten eingetragenen Saison läuft die mit der nächsten Nummer. Dauert sie länger als 35 Tage, die bisher
  längste Saison, meldet es der Wächter.
- Das Regelwerk der Nutzungsstatistik steht im Namen des Formats (`…regmc` = M-C).

### Häufigstes Set der Gegner (0.99.107)

Im Schadensrechner von Champions verteidigen und greifen die Gegner mit ihrem häufigsten Set an (`haeufigstes_set` in
`app/abfragen/kampf.py`), gelesen aus der Nutzungsstatistik von Smogon (`docs/abrufe.md`):

- Punkte und Wesen: die häufigste Verteilung. Smogon zählt beides zusammen („Impish:32/0/32/0/2/0“, Reihenfolge KP, Angriff,
  Verteidigung, Spezial-Angriff, Spezial-Verteidigung, Initiative; in Champions sind es Statuspunkte).
- Item, Fähigkeit, Attacken: je das häufigste, von Smogon einzeln gezählt. Das Set ist also zusammengesetzt; der Anteil von
  Verteilung und Item steht beim Darüberfahren in der Tabelle „häufige Gegner“.
- Mega-Form: wenn das häufigste Item der Mega-Stein der Art ist (`requiredItem` in `pokedex.ts` von Showdown, Spalte `item` in
  `sd_pokemon`). Dann gelten Basiswerte, Typen und Fähigkeit der Mega-Form.
- Ohne Eintrag in der Statistik: ohne Punkte, neutrales Wesen. Das eigene Team verteidigt immer mit seinen eingetragenen Werten.
- Trägt ein eigenes Pokémon seinen Mega-Stein, gilt auch bei ihm die Mega-Form, im Angriff und in der Verteidigung (0.99.109).
- „Gegner greifen an“: je Gegner die Attacke seines Sets (die häufigsten, die Smogon nennt) mit dem größten Schaden gegen das Mitglied.

Vergleich: Block `sets` in `tests/schaden_referenz.json`, 60 Fälle aus `@smogon/calc` 0.12.0 mit ganzer Punkteverteilung und Wesen auf
beiden Seiten, Wert für Wert gleich.

Offen (so umgesetzt): Beeren, die Schaden halbieren, und Luftballon zählen nicht; die Mega-Entwicklung gilt vom ersten Treffer an.

## Champions: Attacken

Quelle ist der Mod von Pokémon Showdown,
[`data/mods/champions/moves.ts`](https://github.com/smogon/pokemon-showdown/blob/master/data/mods/champions/moves.ts); er nennt nur,
was von der Generation 9 abweicht. Übernommen werden Stärke, Genauigkeit, Typ, AP, Merkmale (Kontakt, Schnitt, Schlag, Schall …),
Wertänderungen am Anwender und in der Kurz-Info die Chance der Zusatzwirkung und die Stufen einer Wertänderung.

AP: `scripts.ts` im selben Mod begrenzt den Grundwert auf 20 (`init`) und rechnet daraus (AP / 5 + 1) × 4 (`calculatePP`). Aus 5, 10, 15
und 20 werden 8, 12, 16 und 20; nicht steigerbare Attacken behalten ihren Wert. Weil das alle Attacken trifft, bekommen
Attacken nur mit anderen AP keine Marke „Spielwert“.

Was bei Showdown als Programmtext steht (Pökelsalz 1/16 statt 1/8 der KP, Zugabe, Fluch, Aussetzer …), lässt sich nicht einlesen. Diese Regeln
sind von Hand gelesen und stehen als Kurz-Info in `extra/champions_regeln.json`, dazu geänderte und neue Fähigkeiten
(`data/mods/champions/abilities.ts`) und Statusprobleme (`conditions.ts`). Die Beschreibungstexte stammen weiter aus den Hauptspielen; die Detailseite nennt bei
Fähigkeiten die abweichende Regel unter „In diesem Spiel“.

- Paralyse: der Zug fällt in 1/8 der Fälle aus (sonst 1/4). Schlaf: 1 Zug mit 1/3, 2 Züge mit 2/3 Wahrscheinlichkeit (sonst 1 bis 3). Eis: je Zug
  25 % Chance aufzutauen (sonst 20 %), im dritten Zug sicher.
- Name von „Special Order“ (Spezialqualität): [BisaFans](https://www.bisafans.de/spiele/spin-offs/champions/neue-faehigkeiten-mega-pokemon.php).

**Prüfsummen.** Zu jeder gelesenen Regel steht unter `programm` die Prüfsumme ihres Eintrags bei Showdown (`showdown.programm`, ohne Kommentare und
Leerraum), unter `gleich` die der Einträge, die nur anders programmiert sind und dasselbe bewirken. Kommt eine Regel dazu oder ändert
sich eine, meldet der Wächter sie nach dem Abgleich (Kennungen aus `mod_regeln_offen`). Dann den Eintrag lesen, Text und Prüfsumme
anpassen: `python3 -c "from app import showdown; print(showdown.programm(open('moves.ts').read()))"`.

Offen: `scripts.ts` (Umlenken bei Heerashai und Nigiragi, Reihenfolge bei Bizarroraum) ist gelesen, aber ohne Prüfsumme.

## Einzelkampf-Bewertung (Champions)

`app/einzel.py` gibt bis zu 100 Punkte: 70 für sechs Rollen (Eingangsfallen, Aufbau, Erstschlag, Erholung, Statusprobleme,
Auswechsel-Attacke; je Rolle reicht ein Mitglied), 15 für physische und spezielle Angreifer (je 7,5) und 15 für Tempo (ein Mitglied mit
Basis-Initiative ab 95 oder eine Erstschlag-Attacke). Unter vier Mitgliedern zählt nur der Anteil. Das ist eine eigene Faustregel
und sagt nichts über die Siegchance. Rahmen (sechs melden, drei auswählen, Level 50, keine Art und kein Item doppelt): Pokémon
Showdown, `flatrules` in `data/mods/champions/rulesets.ts`.

Offen: Rollen und Gewichte sind nicht an Kampfergebnissen geprüft.

## Auswahlhilfe für die Teamvorschau (Champions, 0.99.109)

`app/auswahl.py` (Regel) und `team_auswahl` in `app/abfragen/kampf.py` (Daten). Eine eigene Faustregel, keine Siegchance.

1. Je Paar aus eigenem Pokémon und Gegner zählt die Attacke mit dem größten durchschnittlichen Schaden (Mitte aus kleinstem und größtem
   Wurf, Schadensrechner oben). Treffer bis zum K.O. = ⌈100 / Schaden in %⌉; über sechs zählt als „gar nicht“.
2. Wert des Duells = (Treffer des Gegners − eigene Treffer ± 0,5) / der größere der beiden, höchstens 1, mindestens −1. „Gar nicht“ zählt als sieben. + 0,5,
   wenn das eigene Pokémon schneller ist, − 0,5, wenn langsamer. Können beide nichts ausrichten: 0. Initiative mit Punkten, Wesen und Wahlschal.
3. Eine Gruppe (Einzel drei, Doppel vier) bekommt je Gegner 0,7 × ihr bestes Duell + 0,3 × ihr zweitbestes; der Durchschnitt über alle
   Gegner, auf 0 bis 100 gebracht, ist die Wertung. 50 heißt ausgeglichen.
4. Mega-Entwicklung geht einmal je Kampf: Gruppen mit zwei Mega-Formen kommen nur vor, wenn es keine anderen gibt.

Gegner rechnen mit ihrem häufigsten Set. Fehlen beim eigenen Pokémon Punkte oder Attacken, gelten dafür das häufigste Set, sonst null
Punkte und die empfohlenen Attacken der Detailseite; die Ansicht nennt, bei wem.

Beispiel: Beide brauchen zwei Treffer, das eigene ist schneller: (2 − 2 + 0,5) / 2 = 0,25. Einer gegen drei Treffer, langsamer: (3 − 1 − 0,5) / 3 = 0,5.

**Prüfung an echten Kämpfen** (0.99.112, `auswahl.pruefe`): Jeder Eintrag im Kampftagebuch mit vollzähliger Auswahl speichert die Wertung der
eingesetzten Gruppe und den besten Vorschlag (`kampf.vorschlag`), dazu die Fassung der Regel (`auswahl.STAND`; Einträge einer anderen Fassung zählen
nicht mit). Geteilt wird am Median der Wertungen: „oben“ liegt darüber, „unten“ ist der Rest. Ab 30 Kämpfen gibt es ein Urteil mit dem exakten Test
nach Fisher, einseitig: Wahrscheinlichkeit, dass „oben“ bei zufällig verteilten Siegen mindestens so viele hätte, Σ C(n, i) · C(m, s − i) / C(n + m, s)
für i ab der Zahl der Siege oben (n, m: Kämpfe oben und unten, s: alle Siege). Höchstens 10 %: „hilft“; umgekehrt gerechnet höchstens 10 %: „führt in
die Irre“; sonst „noch kein klarer Unterschied“. Vergleichswert: Fishers Teeprobe, 3 von 4 gegen 1 von 4, ergibt 17/70. Die Grenzen 30 und 10 % sind
gewählt, nicht hergeleitet: Bei 30 Kämpfen fällt nur ein großer Unterschied auf (etwa 11 von 15 gegen 6 von 15).

Offen: Gewichte und Tempo-Vorsprung sind angenommen und noch nicht an Kampfergebnissen geprüft. Wer meist den Vorschlag spielt, vergleicht nur ähnliche
Wertungen; Stärke der Gegner und Übung gehen nicht ein. Es zählen nicht: Genauigkeit, Statusattacken, Aufbau,
Priorität, Heilung, Auswechseln und im Doppel das Zusammenspiel. Alle sechs Gegner wiegen gleich, auch wenn nur drei oder vier kämpfen.

## Spiele ohne eigene Formel

Welches Spiel welche Formel nimmt, steht im Spielprofil (`app/spiele.py`, `docs/spiele.md`: Felder `schaden`,
`typfaktoren`, `fangformel`, `werte`). Eigene Formeln haben nur Legenden: Arceus (oben) und Let's Go (AV, `schaden.stat_lgpe`);
Champions vergibt Statuspunkte (oben).

Offen (so umgesetzt, aber nicht belegt):

- **Legenden: Z-A und Mega-Dimension** rechnen Schaden, Typwirkung und Werte wie die Hauptreihe der Generation 9. Eine
  Quelle dafür gibt es hier nicht. Die Fangtabelle ist dort als Richtwert gekennzeichnet (`fangformel` „legenden“).
- **Pokopia** bekommt die Fangtabelle der Generation 9, obwohl dort nicht im Kampf gefangen wird.
