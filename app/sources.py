"""Netzabrufe: eine Stelle für alle Quellen (PokéAPI, Pokémon Showdown, Sprites, PokéWiki).

Übernommen aus dem VR-Navigator: ehrliche Kennung, nur öffentliche Ziele, Grenzen für Antwortgröße
und Zeit. Alle Abrufe laufen über `fetch(url)`, damit Tests eine Attrappe einsetzen können.
"""
import ipaddress
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

VERSION = "0.99.117"

# Was sich je Version ändert, für den Hinweis in der Oberfläche. Neueste zuerst; der erste Eintrag
# muss VERSION sein (Test). Ausführlich steht es in Git (Commit und Pull Request); ROADMAP.md führt nur Geplantes.
NEUIGKEITEN = [
    ("0.99.117", "29.12.2026", [
        "Die Karte „Benachrichtigungen“ ist jetzt in allen Tools gleich aufgebaut: Adresse, Kanal und Token stehen am PC in einer Reihe, "
        "Überschriften und Haken sind überall gleich groß."]),
    ("0.99.116", "29.12.2026", [
        "Benachrichtigungen: Adresse und Token von ntfy gelten jetzt für alle Tools, die sich die Geräteliste teilen. Einmal in einem davon "
        "eintragen genügt. Kanal und Auswahl bleiben je Tool, ein Haken nimmt den Pokédex davon aus. Ändern lässt sich der gemeinsame Zugang nur an "
        "einem freigeschalteten Gerät, und eine neue Adresse verlangt auch das Token neu."]),
    ("0.99.115", "29.12.2026", [
        "Einstellungen, Benachrichtigungen: Die Haken reagieren nur noch auf Kästchen und Text, nicht mehr auf den leeren Rest der Zeile."]),
    ("0.99.114", "29.12.2026", [
        "Betrieb: Portainer zeigt den Container jetzt als „unhealthy“, wenn der Datenordner nicht beschreibbar oder ein Dienst im Hintergrund "
        "abgestürzt ist. Den Grund nennt die Seite /healthz. Bisher blieb die Anzeige grün, solange der Server antwortete. "
        "Am Stack ändert sich nichts."]),
    ("0.99.113", "29.12.2026", [
        "Schadensrechner: „Statusstufen“ von −6 bis +6 für dein Team und die Gegner, je Wert. So siehst du, was nach Schwerttanz, Drachentanz oder "
        "Bedroher noch trifft, auch in der Übersicht und wenn die Gegner angreifen. Volltreffer, Unkenntnis und Attacken wie Sanctoklinge übergehen sie wie im Spiel.",
        "Berichtigt: Body Press rechnet mit der eigenen Verteidigung, Schmarotzer mit dem Angriff des Ziels, Psychoschock, Psychostoß und Mystoschwert gegen die "
        "Verteidigung. In Generation 4 stimmt die Rundung bei Zielen mit zwei Typen."]),
    ("0.99.112", "29.12.2026", [
        "Champions, Kampftagebuch: Jeder neue Kampf mit vollzähliger Auswahl merkt sich, wie die Teamvorschau sie bewertet hätte und was ihr bester "
        "Vorschlag war. Ab 30 solchen Kämpfen sagt das Tagebuch, ob die Wertung taugt: ob du mit höherer Wertung wirklich öfter gewinnst.",
        "Teamvorschau: zeigt jetzt auch die Wertung deiner eigenen Auswahl."]),
    ("0.99.111", "29.12.2026", [
        "Champions, Reiter Team: „nur aus deiner Sammlung“ kennt jetzt auch deine Sammlung in Pokémon HOME. „Bestes Team suchen“, die Vorschläge für den "
        "nächsten Platz und „Aus deiner Sammlung“ nehmen alles dazu, was dort als gefangen markiert und in Champions spielbar ist, und zeigen „in HOME“ dahinter.",
        "In allen anderen Spielen bleibt es bei der Sammlung des Spiels."]),
    ("0.99.110", "29.12.2026", [
        "HOME-Boxen: Ein Punkt in der Ecke zeigt, was in Champions antreten kann. Die Legende zählt, wie viele Plätze das sind und wie viele davon du "
        "schon markiert hast. Kann nur eine andere Form der Art antreten, nennt die Hover-Karte sie. Abschaltbar über „spielbar in Champions“."]),
    ("0.99.109", "29.12.2026", [
        "Champions, Reiter Kampf: neue Auswahlhilfe für die Teamvorschau. Du tippst die sechs des Gegners an und bekommst drei Vorschläge, welche drei "
        "(im Doppel vier) von deinen am besten passen, dazu eine Tabelle mit jedem Duell. „Übernehmen“ trägt die Auswahl ins Kampftagebuch ein.",
        "Die angetippten Gegner bleiben stehen, auch wenn die Seite während des Kampfs neu lädt.",
        "Schadensrechner in Champions: Trägt eins deiner Pokémon seinen Mega-Stein, rechnet er mit der Mega-Form."]),
    ("0.99.108", "29.12.2026", [
        "Champions, Reiter Kampf: Oben steht, welches Regelwerk gilt, bis wann und welche Saison läuft. Stammen die häufigen Gegner noch aus dem "
        "vorigen Regelwerk, sagt es ein Hinweis.",
        "Kampftagebuch: Es merkt sich Einzel oder Doppel und welche deiner Pokémon gekämpft haben. Es zeigt die Bilanz je Kampfart und Saison, "
        "je eingesetztem Pokémon und je Auswahl. Ältere Einträge bleiben und stehen unter „Einzel und Doppel“.",
        "Der Abgleich meldet, wenn ein Regelwerk abgelaufen ist oder Smogon schon ein neueres führt."]),
    ("0.99.107", "29.12.2026", [
        "Champions, Schadensrechner: Die Gegner rechnen jetzt mit ihrem häufigsten Set aus der Nutzungsstatistik: Punkte, Wesen, Item, Fähigkeit und "
        "Mega-Form. Abschalten mit der Auswahl „Gegner“. Dein eigenes Team verteidigt mit den eingetragenen Punkten.",
        "Neue Ansicht „Gegner greifen an“: welcher Gegner welches deiner Pokémon mit welcher Attacke wie hart trifft.",
        "Häufige Gegner: Set unter dem Namen; „Gefahr für“ und „Antwort“ zählen die Typen der Mega-Form. Nach dem Update einmal abgleichen."]),
    ("0.99.106", "29.12.2026", [
        "Champions: Attacken mit eigenen Regeln beschreibt der Pokédex jetzt richtig, etwa Pökelsalz (1/16 statt 1/8 der KP je Runde), Zugabe, "
        "Mogelhieb und Unheilsklauen. Fähigkeiten mit anderer Wirkung nennen sie auf der Detailseite unter „In diesem Spiel“.",
        "Schadensrechner: Fähigkeiten, die Attacken ändern, zählen mit, in allen Spielen ab ihrer Generation: Zenithaut (Mega-Brutalanda), "
        "Krallenwucht (Mega-Metagross), Drachenschicht, Scharfkantig, Aura-Abwehr, Filter und andere. Gefriertrockner trifft Wasser sehr effektiv.",
        "Neue Mega-Formen heißen deutsch (Mega-Meganie statt Mega Meganium), ihre neuen Fähigkeiten haben eine Beschreibung.",
        "Kurz-Infos nennen, wie oft der Gegner zurückschreckt. „Kurz erklärt“ im Reiter Kampf beschreibt Paralyse, Schlaf und Eis in Champions.",
        "Der Abgleich meldet, wenn sich eine dieser Regeln ändert. Nach dem Update einmal abgleichen."]),
    ("0.99.105", "28.12.2026", [
        "Benachrichtigungen kommen seltener: nur noch, was du sonst verpassen würdest oder was sich nicht von selbst erledigt. Sicherung "
        "älter als drei Tage, weniger als 1 GB frei, seit zwei Tagen kein gelungener Abgleich, eine Quelle seit einer Woche stumm, "
        "derselbe eigene Fehler an mehr als einem Tag.",
        "Einzelne Fehlschläge, die der nächste Abgleich meist selbst behebt, stehen weiter nur unter Status und Fehler."]),
    ("0.99.104", "28.12.2026", [
        "Benachrichtigungen: Was gemeldet wird, ist jetzt einstellbar, mit je einem Haken für Sicherung, Speicher, Abgleich, einzelne "
        "Quellen und eigene Fehler des Pokédex. Zu Beginn sind alle an.",
        "Ist die Platte ganz voll, kommt die Meldung dazu trotzdem nur einmal."]),
    ("0.99.103", "28.12.2026", [
        "Champions, Stand des laufenden Regelwerks M-D: Lernlisten und Formen kommen jetzt von Pokémon Showdown. Neu dabei sind Listen "
        "für 46 Arten (etwa Tectass, Heatran und Latios) und 12 Mega-Formen (etwa Mega-Brutalanda und Mega-Knakrack Z).",
        "Champions: Attacken mit den Werten von dort, zum Beispiel Überrumpler mit Stärke 100. Schadensrechner und Wertung rechnen "
        "damit. Die AP sind die von Champions (8 bis 20).",
        "Champions, Reiter Items: nur noch Items, die es dort gibt.",
        "Die neuen Daten sind nach dem nächsten Abgleich da."]),
    ("0.99.102", "28.12.2026", [
        "Neu in den Einstellungen: Benachrichtigungen. Der Pokédex meldet Störungen über deinen eigenen ntfy-Server aufs Handy: Abgleich "
        "gescheitert, Speicher knapp, Sicherung fehlt, Wiederherstellungstest gescheitert, neuer Eintrag im Fehlerregister.",
        "Jede Störung kommt einmal, mehrere zusammen in einer Nachricht, nachts bleibt es still (abschaltbar). Aus, bis du Adresse, Kanal und Token einträgst."]),
    ("0.99.101", "28.12.2026", [
        "Champions, Reiter Kampf: Umschalter Einzel und Doppel, voreingestellt auf Einzel. Er gilt für Bewertung, Kurzerklärung, "
        "häufige Gegner und Schadensrechner.",
        "Einzel hat eine eigene Bewertung: Eingangsfallen, Aufbau, Erstschlag, Erholung, Statusprobleme und Auswechsel-Attacken, "
        "dazu Angriffsarten und Tempo.",
        "Schadensrechner im Einzel: Flächenattacken zählen mit voller Stärke.",
        "Häufige Gegner im Einzel: Die Statistik holt der nächste Abgleich von Smogon."]),
    ("0.99.100", "28.12.2026", [
        "Champions rechnet jetzt mit Punkten statt EVs: auf der Detailseite bis zu 32 Punkte je Wert und 66 zusammen eintragen; "
        "Schadensrechner und Initiative-Liste nehmen sie, immer auf Level 50.",
        "Team als Text in Champions: Die Zeile „EVs:“ enthält dort die Punkte, wie bei Pokémon Showdown. EVs aus anderen Spielen "
        "werden umgerechnet. Früher eingelesene Champions-Teams bitte einmal neu einlesen.",
        "Champions: „minimal“ in der Initiative-Liste war zu niedrig (IVs sind dort immer 31), Level 100 und Tera sind weg.",
        "Häufige Gegner: Die Statistik kommt nach dem nächsten Abgleich aus den Ranglistenkämpfen, nicht mehr aus „Best of 3“."]),
    ("0.99.99", "23.12.2026", [
        "Ruf auf der Detailseite: Das Lautsprecher-Symbol ist jetzt ein Knopf mit Rahmen wie „▶ Ruf“ daneben.",
    ]),
    ("0.99.98", "23.12.2026", [
        "Ruf auf der Detailseite: Statt des Schiebers steht neben ▶ Ruf ein Lautsprecher-Symbol, das grob die Lautstärke zeigt (stumm, eine, zwei oder drei Wellen). Beim Hovern erscheint darüber der Regler, beim Ziehen die Prozentangabe; ein Klick auf das Symbol schaltet stumm und wieder zurück.",
    ]),
    ("0.99.97", "23.12.2026", [
        "Einstellungen in der Gast-Ansicht: Der Hinweis heißt jetzt „Du befindest dich in der Gast-Ansicht.“ und steht nicht mehr fett.",
    ]),
    ("0.99.96", "23.12.2026", [
        "Schneller geöffnet, vor allem über eine langsame Leitung: Auch kleinere Antworten kommen gepackt, und alle Listen und Detailseiten lädt der Browser nur neu, wenn sich etwas geändert hat (bisher nur Items und Attacken).",
    ]),
    ("0.99.95", "23.12.2026", [
        "Der Reiter Items öffnet deutlich schneller: Die Liste ist in rund einem Zehntel der Zeit fertig. Auch Pokopia, Aufträge und Kartentexte mit farbigen Namen profitieren.",
        "Nach einem Update lädt der Browser nur noch die geänderten Teile der Oberfläche, nicht alle. Items und Attacken lädt er nur neu, wenn sich etwas geändert hat.",
    ]),
    ("0.99.94", "23.12.2026", [
        "Kopfzeile: Die Knöpfe stehen in Pokédex, eShopKompass und VR-Navigator jetzt gleich: Version, Auge oder „Gast“, dann die übrigen, überall mit demselben Abstand.",
        "Einstellungen in der Gast-Ansicht: „Gast-Ansicht beenden“ steht als eigener Knopf unter dem Hinweis statt am Ende des Satzes.",
    ]),
    ("0.99.93", "23.12.2026", [
        "Alle auf- und zuklappen wie im VR-Navigator und im eShopKompass: zwei Symbole statt der Textlinks „alle auf · alle zu“ "
        "im Living-Dex-Planer und „auf · zu“ auf der Karte. Neu stehen sie auch auf der Detailseite und im Reiter Team, rechts in "
        "der Leiste oben, für alle Kästen der Seite. Ein Symbol ist grau, wenn es nichts ändern würde.",
    ]),
    ("0.99.92", "23.12.2026", [
        "Neu in der Kopfzeile, neben der Version: das Auge „Als Gast anzeigen“ (nur an freigeschalteten Geräten, solange der Gast-Modus an ist). Ein Klick zeigt das ganze Tool so, wie Gäste es sehen, ein Klick auf „Gast“ an derselben Stelle führt zurück.",
    ]),
    ("0.99.91", "23.12.2026", [
        "Pokémon GO: Mega-Attacken mit „+“ (etwa Ladungsstoß+ von Mega-Voltenso, Eisstrahl+ von Mega-Firnontor) heißen jetzt mit dem „+“ "
        "und stehen nicht mehr doppelt unter demselben Namen wie die gewöhnliche Attacke. Die Mega-Form führt sie als Lade-Attacke "
        "mit der Marke „Mega“, und im Reiter Attacken zählen sie bei „Lernen“ mit.",
        "Neu in GO und im Reiter Attacken: Rüstungskanone, Reueschwert und Multi-Angriff mit Werten und Wirkung von PvPoke.",
    ]),
    ("0.99.90", "23.12.2026", [
        "Attacken: Knopf „Filter“ wie in der Pokémon-Liste. Typ-Knöpfe und Filterzeile klappen weg, Suche, „Zurücksetzen“ und die Trefferzahl bleiben. "
        "Am Handy ist er zu Beginn zu, am PC offen; die Zahl am Knopf nennt die wirkenden Filter.",
    ]),
    ("0.99.89", "23.12.2026", [
        "Schriftgrößen wieder wie vor 0.99.88, die Verhältnisse wirkten vorher stimmiger. "
        "Geblieben ist nur die etwas größere Beschriftung des Basiswerte-Diagramms in der Vorschaukarte und auf der Detailseite (11 statt 10,5 px).",
    ]),
    ("0.99.88", "23.12.2026", [
        "Schriftgrößen ohne halbe Pixel: Typen, Namen in Tabellen und Spaltenköpfe sind einen halben Pixel kleiner, kleine Zusätze einen halben größer. "
        "Die großen Tabellenzeilen (14 px) bleiben, der Pokédex liest sich weiter etwas größer als VR-Navigator und eShop-Kompass.",
    ]),
    ("0.99.87", "23.12.2026", [
        "Pokémon: Häkchen und Auswahlfelder der Filter stehen wieder in einer Zeile mit den Treffern und den Links wie vor 0.99.86. "
        "Dort hatte „Basiswerte ab“ bei schmalerem Fenster eine eigene Zeile bekommen.",
    ]),
    ("0.99.86", "23.12.2026", [
        "Pokémon: Die Filter klappen unter dem neuen Knopf „Filter“ zu, wie im VR-Navigator und im eShopKompass. Am Handy starten sie "
        "zugeklappt, am PC offen; jedes Gerät merkt sich deine Wahl. Die Zahl am Knopf zeigt, wie viele Filter gerade wirken.",
    ]),
    ("0.99.85", "22.12.2026", [
        "Gast-Modus: Fängt ein Gast einen eigenen Pokédex an, ist das jetzt immer gleich ein Konto mit Namen. Er kann es selbst auf "
        "weiteren Geräten öffnen, es bleibt auch ohne Besuch, und der Server sichert es täglich. Vorher ging das erst nach „behalten“.",
        "Es gibt höchstens 10 Konten (einstellbar). Sind alle belegt, kommt kein neues dazu, und die Einstellungen weisen dich darauf hin; "
        "ein neues Konto verdrängt nie ein vorhandenes.",
        "Konten eines Gasts mit höchstens drei Einträgen verfallen weiter nach einem Tag ohne Besuch, aber nicht mehr, wenn ein Team, "
        "eine Shiny-Jagd oder ein Nuzlocke-Lauf darin steckt."]),
    ("0.99.84", "22.12.2026", [
        "Einstellungen: Der Zustand steht als farbige Marke hinter Status und Abgleich, auch zugeklappt und in allen "
        "drei Tools gleich.",
        "Gast-Modus: Geräte und Tools stehen am PC nebeneinander, die Tools heißen dort wie in ihrer eigenen Kopfzeile.",
        "Der Leistungstest hat unter „Status“ wieder einen eigenen Abschnitt mit Knopf. Tabellen der Einstellungen sind "
        "nur noch so breit wie nötig."]),
    ("0.99.83", "22.12.2026", [
        "Öffnest du die Tools über https, meldet sich ein neues Gerät jetzt auch unter ihren IP-Adressen (http) mit an. Bisher "
        "hieß es dort „gerade nicht erreichbar“."]),
    ("0.99.82", "22.12.2026", [
        "Im Kasten „Gast-Modus“ haben die Listen der Geräte und der Tools jetzt sichtbaren Abstand zueinander.",
        "„Weiteres Gerät freischalten“ ist dort nicht mehr hell gefüllt; so sehen nur noch Hauptknöpfe aus."]),
    ("0.99.81", "22.12.2026", [
        "Teilen sich die Tools eine Geräteliste, schaltest du den Gast-Modus jetzt für jedes Tool einzeln an und aus, und zwar von "
        "jedem Tool aus. Die Geräte gelten weiter überall.",
        "Neu im Kasten „Gast-Modus“: „Wie ging das noch mal?“ erklärt in wenigen Sätzen, was bei einem neuen Gerät, einer neuen "
        "Adresse, einem neuen Tool oder ohne freigeschaltetes Gerät zu tun ist."]),
    ("0.99.80", "22.12.2026", [
        "Gast-Modus: Pokédex, eShopKompass und VR-Navigator können sich jetzt eine Geräteliste teilen. Ein Gerät schaltest du dann einmal "
        "frei, und es gilt in allen Tools, auch unter ihrer IP-Adresse; entfernen genauso.",
        "Dafür braucht es einmal einen gemeinsamen Ordner im Stack, die Zeilen stehen in der README unter „Ein Gerät, alle Tools“. Ohne ihn "
        "bleibt alles wie bisher."]),
    ("0.99.79", "22.12.2026", [
        "Die Einstellungen eines Gasts sind jetzt aufgebaut wie deine: Jede Karte klappt ganz ein, sagt auch zugeklappt das Wichtigste und "
        "merkt sich ihren Stand. „Dein Pokédex“ nennt dort Einträge und Ablauf.",
        "Ein Klick auf „Gast“ in der Kopfzeile führt direkt zum Feld für den Code. Bei der Ansicht ist markiert, welche Farben gerade gelten."]),
    ("0.99.78", "22.12.2026", [
        "Einstellungen neu geordnet, in allen drei Tools gleich: Status, Zu erledigen, Abgleich, Sicherung, Gast-Modus. Alles steht "
        "untereinander, und jede Karte sagt auch zugeklappt das Wichtigste.",
        "Der Status nennt zugeklappt den Grund und den Speicherplatz (belegt und frei). Quellen, Ruhezeiten und Fehler stehen nur noch beim "
        "Abgleich, Quellen mit Problem zuerst; „Zu erledigen“ erscheint nur, wenn etwas offen ist.",
        "Wird der Speicherplatz knapp (unter 2 GB frei), steht das über allen Ansichten. Neue Bilder und Karten warten dann."]),
    ("0.99.77", "22.12.2026", [
        "Konten im Gast-Modus werden jetzt täglich gesichert, die letzten 14 Tage bleiben. In den Einstellungen unter „Sicherungen der "
        "Konten“ holst du einen früheren Stand zurück, auch den eines gelöschten Kontos.",
        "Der monatliche Wiederherstellungstest prüft auch die Sicherungen der Konten."]),
    ("0.99.76", "22.12.2026", [
        "Gast-Modus: Ist die Liste der freigeschalteten Geräte beschädigt, bleibt das Tool jetzt gesperrt. Vorher durfte dann jeder "
        "wieder ändern. Hinein geht es mit dem Startcode."]),
    ("0.99.75", "22.12.2026", [
        "Gast-Modus: Weitere Geräte lassen sich per QR-Code oder Link freischalten. „Weiteres Gerät freischalten“ zeigt beides neben "
        "dem Code; am Handy genügt die Kamera.",
        "Die Einstellungen zeigen alle eigenen Pokédexe der Gäste mit Einträgen, Größe, letztem Besuch und Ablauf. Du kannst sie "
        "behalten, an ein weiteres Gerät koppeln, herunterladen und löschen.",
        "Neu sind Konten: ein eigener Pokédex mit Namen, der nicht verfällt und auf mehreren Geräten gilt. Du legst ihn an und "
        "gibst den QR-Code oder Link weiter; er gilt einmal und einen Tag lang."]),
    ("0.99.74", "22.12.2026", [
        "Gast-Modus: Gäste können einen eigenen Pokédex führen. Zuerst sehen sie deinen; wollen sie etwas ändern, fragt die Seite, "
        "ob sie einen eigenen anfangen. Er beginnt leer, eine Zeile oben schaltet zwischen beiden um. An deinem Stand ändert sich nichts.",
        "Jeder Gast kann seinen Pokédex als Datei herunterladen und auf einem anderen Gerät einlesen. Nach 30 Tagen ohne Besuch "
        "löscht ihn der Server, fast leere schon nach einem Tag.",
        "Wie viele Stände es höchstens gibt (Vorgabe 10, 0 = keine), steht in den Einstellungen im Kasten „Gast-Modus“."]),
    ("0.99.73", "22.12.2026", [
        "Gast-Modus (Einstellungen, Kasten „Gast-Modus“): Eingeschaltet ändern nur noch freigeschaltete Geräte etwas. Alle "
        "anderen sehen, suchen, filtern und rechnen wie bisher, aber speichern nichts und sehen nur kleine Einstellungen. "
        "Vorerst aus: Bis zum Einschalten bleibt alles, wie es war.",
        "Eingeschaltet wird mit dem Startcode aus dem Protokoll des Containers, weitere Geräte mit einem Kurzcode von "
        "einem freigeschalteten Gerät. Ein Passwort gibt es nicht."]),
    ("0.99.72", "17.12.2026", [
        "Die Hoverkarten haben einen dezenten grauen Rahmen statt des dunklen, wie im eShopKompass.",
    ]),
    ("0.99.71", "13.12.2026", [
        "Neben dem Pokémon-Ruf steht ein Lautstärkeregler. Der Browser merkt sich die Einstellung.",
        "Im Living-Dex-Planer lassen sich die größten Gruppen wieder abwählen. Die Arten nach Generation können zusätzlich für eine einzelne Edition angezeigt werden.",
        "Tabellenköpfe bleiben auch im Scrollkasten auf kleinen Bildschirmen sichtbar.",
    ]),
    ("0.99.70", "09.12.2026", [
        "Pokopia, Dorf › Bewohner: der Ball (gefangen) steht in einer eigenen Spalte „Gefangen“ ganz rechts, mittig zur Zeile; "
        "Talente und Lieblingsdinge dort so groß wie im Dorf-Kasten"]),
    ("0.99.69", "09.12.2026", [
        "Farbige Namen mit Endung: „Nockchans“, „Steine“, „Blätter“, „Äste“ werden ganz markiert, die Hoverkarte zeigt das Item",
        "Farbige Namen mit Hoverkarte auch in allen Itembeschreibungen (alle Spiele, auch in der Item-Hoverkarte) und in den "
        "Pokopia-Wünschen (englische Namen, Hoverkarte mit dem deutschen Item)"]),
    ("0.99.68", "09.12.2026", [
        "Farbige Namen auch in den Rezepthinweisen von Legenden: Arceus und in Pokopia bei Habitaten (Beschreibung) und "
        "Challenges (Aufgabe, Belohnung, Text) und bei Dittos Attacken (Wirkung, So lernst du sie)",
        "Pokopia: Talente und Lieblingsdinge auf der Detailseite und in der Hoverkarte größer; Kasten „In Pokopia“ als Liste mit Pokédex und Talenten wie im Dorf-Kasten statt einer Tabellenzeile"]),
    ("0.99.67", "09.12.2026", [
        "Aufträge und Missionen (Legenden: Arceus, Z-A, Blaubeer-Missionen): Pokémon und Items in Aufgabe, Belohnung und "
        "Missionstext stehen farbig, mit Hoverkarte; ein Klick auf ein Item sucht es im Items-Reiter",
        "Karten: ebenso in den Texten der Kartenpunkte"]),
    ("0.99.66", "09.12.2026", [
        "Pokopia, Items: in den Beschreibungen stehen Pokémon (blauviolett, Link mit Hoverkarte) und Items (orange wie im Spiel, "
        "Hoverkarte mit Bild, Gruppe, Beschreibung und Fundorten, Klick sucht das Item) farbig; erst als Beispiel an dieser Stelle"]),
    ("0.99.65", "09.12.2026", [
        "Pokopia, Wünsche: Wörter, die das Spiel farbig hervorhebt (etwa Items und Mengen in Orange), stehen auch hier farbig; "
        "kommt mit dem nächsten Abgleich"]),
    ("0.99.64", "09.12.2026", [
        "Einstellungen: „Zu erledigen“ zeigt auch zugeklappt, wie viel offen ist",
        "Pokopia, Items → Herstellen: die gekürzte Liste unter „Zutat für“ steht nicht mehr fett"]),
    ("0.99.63", "09.12.2026", [
        "Abgleich ruhiger: die Kopfzeile zeigt während des Laufs nur noch den Schritt (ohne die festen Zahlen, bricht nicht mehr "
        "um), die Einstellungen führen nur Schritt und Protokoll nach, statt alle vier Sekunden die ganze Seite neu zu laden",
        "Zu erledigen: Vendetta und Verderben fallen weg (Stärke 1 und 0 heißen beide „berechnet“)",
        "Pokopia: der Team-Reiter heißt „Dorf“, die Hover-Karte ist schmaler, Habitatbilder stehen kleiner mit Rand",
        "Pokopia, Wünsche: Texte wie „Use F8970C to …“ zeigen wieder das Wort statt des Farbcodes (nach dem nächsten Abgleich)",
        "Pokopia, Items → Herstellen: lange Listen unter „Zutat für“ zeigen acht Items, der Rest klappt auf"]),
    ("0.99.62", "09.12.2026", [
        "Colosseum und XD: die Crypto-Pokémon auf der Detailseite nennen Trainer und Fundorte jetzt deutsch (Listen des "
        "PokéWiki, zugeordnet über Art und Level); kommt mit dem nächsten Abgleich"]),
    ("0.99.61", "09.12.2026", [
        "Pokémon GO, Reiter Aktuell: die Aufgaben der Feldforschung („Fange 10 Pokémon vom Typ Flug“, „Mach 3 großartige "
        "Würfe hintereinander“) und die Art der Events (Raid-Stunde, Rampenlicht-Stunde, Dyna-Kämpfe …) stehen auf Deutsch. "
        "Die Namen der Events bleiben englisch wie bei Leek Duck"]),
    ("0.99.60", "09.12.2026", [
        "Pokopia: die Vorschaukarte beim Überfahren eines Pokémon zeigt statt Basiswerten und Typwirkung, was im Dorf zählt: "
        "Talente, Umgebung, Lieblingsdinge und bis zu vier Habitate mit Bild, Häufigkeit, Zeit und Wetter",
        "Pokopia: Pokémon aus dem Team eines anderen Spiels tragen in der Liste keinen grünen „im Team“-Rahmen mehr"]),
    ("0.99.59", "09.12.2026", [
        "Legenden: Arceus, Items → Herstellen: wie man ein Rezept bekommt und wo die Zutaten liegen, steht jetzt auf Deutsch, "
        "Aufträge und Missionen mit ihrem deutschen Namen (etwa „Belohnung für Auftrag 14 …“, „Bäume: Rotes Sumpfland“). "
        "Personen und Orte, deren deutscher Name nicht belegt ist (Anvin, Taeko, Craftworks …), bleiben englisch. Mit dem "
        "nächsten Abgleich"]),
    ("0.99.58", "09.12.2026", [
        "Pokopia: die Sonderbewohner Schlappchu (ein blasses Pikachu), Chefkoch Schlaraffel und Bauleiter Granforgita stehen "
        "jetzt bei den Bewohnern und in ihren Habitaten, ebenso eF-eM, das das PokéWiki „EF-eM“ schreibt. Sie kommen mit dem "
        "nächsten Abgleich",
        "Das Protokoll meldet das Spielkürzel „go“ nicht mehr als unbekannt: Attackentexte des PokéWiki für Pokémon GO gelten "
        "jetzt für GO"]),
    ("0.99.57", "09.12.2026", [
        "Verbindungstest: zehn Testadressen aus der Quellenrecherche vom November gab es nicht (mehr) und meldeten „404“. "
        "Kein Abgleich hat sie gebraucht; sie fallen weg, damit der Test nur noch echte Probleme meldet"]),
    ("0.99.56", "09.12.2026", [
        "Pokopia, Items: neue Ansicht „Herstellen“ mit allen Rezepten aus dem PokéWiki: Zutaten mit Bild, womit (Werkbank …) "
        "und welches Talent es braucht, wofür ein Item selbst Zutat ist, und ein Haken „Rezept habe ich“. Ein Klick auf eine "
        "Zutat sucht sie in der Liste",
        "Im Dorf nennt der Tooltip eines Bausteins jetzt auch sein Rezept",
        "Die Rezepte kommen mit dem nächsten Abgleich: er holt dafür einmal alle Itemseiten von Pokopia neu (etwa eine Minute)"]),
    ("0.99.55", "09.12.2026", [
        "Talente in Pokopia: der Filter heißt jetzt „Nicht gefangen“ wie bei den Bewohnern (vorher „Mit ungefangenen“); er "
        "zeigt nur die Pokémon, die dir noch fehlen, und blendet Talente aus, bei denen du alle hast"]),
    ("0.99.54", "09.12.2026", [
        "Pokopia, Detailseite: statt „Die PokéAPI kennt hier keine Fundorte“ steht dort, was das Pokémon im Dorf ausmacht: "
        "Talente, Umgebung, Lieblingsdinge und Gebiete, dazu die Habitate, in denen es erscheint, mit Bild, Häufigkeit, Zeit "
        "und Wetter; ein Klick öffnet das Habitat im Dorf. Abneigungen führt das PokéWiki nicht"]),
    ("0.99.53", "09.12.2026", [
        "Pokopia, Dorf: jedes Habitat zeigt sein Bild aus dem Spiel (Serebii, kommt mit dem nächsten Abgleich), die Pokémon "
        "als Karten wie im Pokémon-Reiter und die Bausteine als große Kacheln mit Bild",
        "Bausteine wie „Lagerfeuer“ oder Lampen hatten kein Bild, weil ein Talent-Symbol im Namen landete („Lagerfeuer 15px“); "
        "jetzt stimmt der Name, und der Baustein nennt das Talent (Anzünden, Elektrisieren)",
        "„Beliebiger Tisch“ und ähnliche Bausteine zeigen ein Beispiel-Item mit Bild, die einfachste Form der Gruppe",
        "Bilder der Pokémon bei Bewohnern, Wünschen und Dittos Attacken größer; Dittos Attacken als Karten, Talente mit Karten wie im Pokémon-Reiter",
        "Lange Knopfgruppen (etwa die Gruppen der Items in Pokopia) brechen um, statt rechts abgeschnitten zu werden",
        "Bewohner: die Knöpfe der Umgebungen sind selbst farbig statt mit einem Punkt davor",
        "Talente: „Mit ungefangenen“ sagt, wenn noch keins gefangen ist und deshalb dieselbe Liste bleibt"]),
    ("0.99.52", "09.12.2026", [
        "Pokopia, Reiter Team (Dorf): neue Ansicht „Wünsche“ mit den Wünschen der Pokémon je Gebiet: wer was möchte, Art des "
        "Wunschs, Aufgabe und Rezept, zum Abhaken, mit Suche und Filtern nach Gebiet, Art und Stand. Quelle ist Bulbapedia "
        "(englisch, Pokémon-Namen übersetzt); die Liste kommt mit dem nächsten Abgleich und wird wöchentlich aufgefrischt",
        "Alle Suchfelder haben jetzt das × zum Leeren, auch in Items, Karten, Kampf und Team",
        "Verbindungstest: Probe für die Bulbapedia-Seite der Wünsche (zeigt, wie viele der Leser findet)"]),
    ("0.99.51", "09.12.2026", [
        "Einstellungen: Während eines Abgleichs bleiben aufgeklappte Kästen (etwa Fehler) offen, die Seite bleibt, wo sie war, "
        "und das Protokoll springt nicht mehr nach oben; stand es unten, folgt es den neuen Zeilen",
        "Kopfzeile: Ein laufender Abgleich zeigt bei Schritten mit vielen Teilen den Stand (etwa Item-Bilder 412/1344)",
    ]),
    ("0.99.50", "09.12.2026", [
        "Abgleich: Beim Bauen der Datenbank zeigt der Stand den Teilschritt, das Protokoll nennt lange Schritte mit Dauer und "
        "die Gesamtdauer. Hängt ein Schritt länger als 15 Minuten, steht im Protokoll und unter Fehler, woran er gerade rechnet",
        "Speicherplatz: Der Server zählt nur noch einmal zugleich. Bisher startete jedes Neuladen der Einstellungen während eines "
        "Abgleichs eine eigene Zählung über alle Kacheln, die den Server auslastete",
        "Schließt der Browser eine Verbindung, bevor die Antwort fertig ist, steht das nicht mehr als Fehler (Broken pipe) im Register",
    ]),
    ("0.99.49", "08.12.2026", [
        "Durchgänge: Bei Exklusiven ohne Zucht, von denen ein Spielstand ein zweites Exemplar liefert (Ultrabestien in Sonne/Mond "
        "und Ultrasonne/Ultramond, Paradox-Pokémon in Karmesin/Purpur), nennt der Plan sie als Tauschware ohne weiteren Durchgang",
    ]),
    ("0.99.48", "08.12.2026", [
        "Pokopia-Dorf: neue Ansicht „Challenges“ im Reiter Team mit den PokéLife-Challenges (Aufgabe, Belohnung, "
        "Umgebungslevel, Text) zum Abhaken, Suche und Filter offen/erledigt; darunter die täglichen Challenges (PokéWiki). "
        "Die Wünsche einzelner Pokémon führt keine Quelle als Liste",
    ]),
    ("0.99.47", "08.12.2026", [
        "Pokopia: Der Reiter Typen zeigt die Talente: je Talent die Pokémon damit (mit Ball und weiteren Talenten), wie viele du "
        "schon hast, Suche, „Mit ungefangenen“ und ein Sprung in die nach dem Talent gefilterte Liste",
    ]),
    ("0.99.46", "08.12.2026", [
        "Living-Dex-Planer: „Alle Arten: Status und Erhaltswege“ hat eine Suche (Name oder Nummer, mit ×)",
        "Durchgänge: Fehlt die Schwester-Edition, plant der Plan ein zweites eigenes Legendäres als Tauschware für ihr Legendäres ein "
        "(Option „Tauschware für Tausche mit anderen einplanen“, Standard an)",
        "Erhaltswege: je Art „Laut Plan“, also aus welchem Durchgang sie kommt, bei Entwicklungen wie Starterstufen per Zucht und "
        "Entwickeln, bei Legendären als Tauschware oder Tauschziel",
    ]),
    ("0.99.45", "08.12.2026", [
        "Pokopia-Dorf: neue Ansicht „Bewohner“ im Reiter Team mit Talenten, Umgebung (farbig), Lieblingsdingen und Habitaten "
        "jedes Pokémon (PokéWiki). Talent, Umgebung und Lieblingsding filtern per Klick, ein Habitat springt zur Habitat-Ansicht",
        "Pokopia: Spezialitäten tragen jetzt die offiziellen deutschen Namen (im Spiel „Talente“, etwa Düngen, Plattwalzen, Aufspüren)",
        "Pokopia: „Was fehlt mir noch“ nennt Habitate als Weg und kein Ei mehr",
    ]),
    ("0.99.44", "08.12.2026", [
        "Pokopia-Dorf: Häufigkeit farbig (häufig grün, selten gelb, extrem selten rot), Tooltips an Bausteinen mit "
        "Beschreibung und Fundorten, Klick auf ein Item öffnet es im Reiter Items, Klick auf ein Gebiet sucht danach, "
        "Ball je Pokémon zum Abhaken und gefangene Pokémon je Habitat und im ganzen Dorf gezählt",
    ]),
    ("0.99.43", "08.12.2026", [
        "Pokopia: Der Reiter Team zeigt das Dorf: alle Habitate (Habitatdex, Events, Blubbmeeria) mit Aufbau, Pokémon, "
        "Häufigkeit, Tageszeit, Wetter und Gebiet (Quelle: PokéWiki), mit Marke „gebaut“ und dem Filter „Pokémon fehlen“ "
        "für Habitate, die noch ungefangene Pokémon bringen",
    ]),
    ("0.99.42", "08.12.2026", [
        "Pokopia: Items auf Deutsch. Namen, Beschreibungen und Fundorte kommen aus dem PokéWiki, wo ein Item dort steht "
        "(zugeordnet über den englischen Namen; der englische Name steht im Tooltip). Die Gruppen heißen wie im Spiel "
        "(Außenbereich, Nahrung, Gebäudeteile, Wichtiges, Verschiedenes, Sonstiges), Relikte heißen „Aus kleinen/großen Fundsachen“",
    ]),
    ("0.99.41", "08.12.2026", [
        "Pokopia: Der Reiter Items zeigt die Items von Pokopia (Serebii) mit Gruppe, Schlagwort, Herkunft und Beschreibung; "
        "Relikte und Fossilien stehen zusätzlich unter ihrer eigenen Gruppe. Namen und Texte sind noch englisch, die Bilder "
        "lädt der nächste Abgleich",
        "Die Umschalter „alle/habe ich/fehlen“ der Maschinen erscheinen nur noch, wo sie gelten",
    ]),
    ("0.99.40", "08.12.2026", [
        "Pokopia: Der Reiter Attacken zeigt die 15 Attacken, die Ditto von Pokémon lernt: von wem, wo, wie man sie "
        "freischaltet, was sie bewirken und ob ein Gericht sie verstärkt, mit Marke „gelernt“ (Quelle: BisaFans)",
    ]),
    ("0.99.39", "08.12.2026", [
        "Pokopia: Filter „Spezialität“ im Pokémon-Reiter, und die Karten zeigen die Spezialitäten statt der Basiswerte",
        "Pokopia: Filter, die dort nichts bedeuten, entfallen (stark gegen, Mega und Gigadynamax, Basiswerte, Shiny-Filter, "
        "Shiny-Jagd, Nuzlocke); in Pokopia gibt es keine Kämpfe und bisher keine schillernden Pokémon",
    ]),
    ("0.99.38", "08.12.2026", [
        "Aufträge: Erledigte Zeilen bleiben ausgegraut, das grüne Häkchen ist aber wieder kräftig.",
    ]),
    ("0.99.37", "08.12.2026", [
        "Spielauswahl: Die Ableger stehen nach Erscheinen, das neueste oben (Champions, Pokopia, Pokémon GO).",
    ]),
    ("0.99.36", "08.12.2026", [
        "Items und andere Tabellen: Beim Darüberfahren schrumpfte die Zeile und alles verrutschte (ein Stil der HOME-Legende galt auch für die Hover-Markierung). Behoben.",
    ]),
    ("0.99.35", "08.12.2026", [
        "Pokopia: Marken zählen nur für Pokopia. Übertragen von oder nach Pokopia ist gesperrt (nur Freilassen), und „Shiny-Ziele je Edition“ im Living-Dex-Planer lässt Pokopia-Marken weg.",
        "Pokopia: Der Reiter Team bleibt an seinem Platz, ist aber ausgegraut (bis ein eigener Pokopia-Reiter dort steht); Team- und Favoritenknöpfe an Karten und Detailseite fallen weg (Profilfeld team).",
    ]),
    ("0.99.34", "08.12.2026", [
        "HOME-Boxen mit Shiny: Wo es ein Pokémon im Spiel nie schillernd gibt (Shiny-Sperre), steht kein „übertragbar“ mehr und der Platz ist nicht gestrichelt.",
    ]),
    ("0.99.33", "08.12.2026", [
        "HOME-Boxen: „aus … übertragbar“ und die gestrichelten Plätze nur noch, wo ein Pokémon über HOME wirklich hinkommt. Alte Spiele, Let’s Go, GO und Pokopia empfangen nichts aus HOME; Legenden: Z-A gibt nur an Champions weiter; ältere Spiele nennen ihren Weg (etwa über Pokémon Bank).",
    ]),
    ("0.99.32", "08.12.2026", [
        "Pokémon-Reiter: Bei der Sortierung „Nationale Nummer“ zeigen die Karten auch die nationale Nummer statt der Nummer im Pokédex des Spiels.",
    ]),
    ("0.99.31", "08.12.2026", [
        "HOME-Boxen von Pokopia: kein „aus … übertragbar“ mehr, denn Pokopia ist nicht mit HOME verbunden (Profilfeld home); die Boxen bleiben als Sammelliste.",
        "Living-Dex-Planer: Die Pokémon in den Tooltips der Fehlzahlen sind nicht mehr ausgegraut.",
        "Pokémon GO: Würggeschoss von Schalellos (mit Pfeilhechti oder Pikachu) heißt jetzt deutsch; der Wächter meldet es nicht mehr als Attacke ohne Namen.",
    ]),
    ("0.99.30", "08.12.2026", [
        "Einstellungen: „Letzter Abgleich je Quelle“ lässt sich einklappen und zeigt oben, wie viele Quellen in Ordnung sind; bei einem Problem ist es offen.",
        "Spielauswahl: Pokémon GO, Champions und Pokopia stehen in einer eigenen Gruppe „Ableger“ unter „Sammlung“ statt bei Generation 9.",
        "Karte: Spiele ohne Fundorte in den Daten (Pokopia, Champions, GO) zeigen keinen Knopf „Gebiete“ mehr, und der Hinweis verweist nicht mehr auf die Karte von Legenden: Arceus.",
    ]),
    ("0.99.29", "08.12.2026", [
        "Pokopia: neue Karten von PokeTools, eine je Gebiet (Palette Town, Withered Wasteland, Bleak Beach, Rocky Ridges, Sparkling Skylands, Bubbly Basin, Dream Islands) mit Werkbänken, Toren, PCs, Pokémon-Centern samt Reparaturkosten, Sammelobjekten und Items. Sie stehen vor den Karten von Map Genie; Bilder und Punkte holt der Abgleich.",
    ]),
    ("0.99.28", "08.12.2026", [
        "Wächter „Neu in den Quellen“: Nach jedem Abgleich prüft der Pokédex, ob die Quellen etwas Neues liefern, etwa ein Spiel ohne Spielprofil, neue Arten, neue GO-Attacken oder eine Quelle mit deutlich weniger Einträgen. Die Statuskarte meldet das als „Anpassung nötig“, bis es als erledigt markiert ist.",
    ]),
    ("0.99.27", "08.12.2026", [
        "Pokémon GO: Der Reiter Team baut ein Team für die Super-, Hyper- oder Meisterliga mit drei Plätzen. Je Pokémon stehen Platz und Wertung in der Rangliste von PvPoke, empfohlene Attacken, Rollen und die besten Werte unter der WP-Grenze.",
        "Die Bewertung nennt gemeinsame Schwächen, Lücken (Konter ohne sehr effektive Antwort im Team) und Vorschläge für den freien Platz; „Team vervollständigen“ füllt freie Plätze damit.",
    ]),
    ("0.99.26", "08.12.2026", [
        "Pokémon GO: Die Detailseite zeigt je Liga (Super-, Hyper-, Meisterliga) Level und WP mit 15/15/15 unter der Grenze, die Werte mit dem höchsten Wertprodukt und den Platz in der Rangliste von PvPoke mit Rollen, empfohlenen Attacken, guten Paarungen und Kontern.",
    ]),
    ("0.99.25", "08.12.2026", [
        "Pokémon GO: Der Reiter Attacken zeigt die Attacken im Kampf gegen Trainer mit Stärke, Energie, Runden und den Kennzahlen DPT und EPT (Sofort-Attacken) sowie DPE (Lade-Attacken); filterbar nach Typ, Art und Top-TM, mit den Pokémon, die sie lernen.",
    ]),
    ("0.99.24", "08.12.2026", [
        "Raids in Schwert/Schild geprüft: Die festen Nester sind vollständig gezählt (346 Arten der Naturzone je Edition, wie im PKHeX Raid Plugin). Offen bleiben nur Event-Raids; die ROADMAP ist berichtigt.",
    ]),
    ("0.99.23", "08.12.2026", [
        "Durchgänge: Mit „Vollständige Sammlung bis 3DS“ brauchen Editionen, die nichts darüber hinaus bieten (alle bis 3DS, dazu Let's Go und Strahlender Diamant/Leuchtende Perle), keinen Durchgang mehr. Sie stehen in einer Zeile über dem Plan statt in der Liste.",
    ]),
    ("0.99.22", "08.12.2026", [
        "Durchgänge: Yancy (männliche Spielfigur) und Curtis (weibliche) in Schwarz 2/Weiß 2 sind jetzt zugeordnet; in XD gibt es nur zwei Feuersteine (höchstens zwei von Vulnona, Arkani und Flamara).",
        "Regigigas zählt nur noch, wenn die nötigen Regis in derselben Edition erreichbar sind; mit der Krone-Schneefelder also nur mit mehreren Durchgängen (Regieleki und Regidrago sind eine Wahl).",
        "Ab wann ein Spielstand Pokémon abgeben kann, steht jetzt auch für Ultrasonne/Ultramond, Karmesin/Purpur und Legenden: Z-A im Plan.",
    ]),
    ("0.99.21", "08.12.2026", [
        "Living-Dex-Planer: Die Zahlen „in anderen Editionen“, „in keiner Edition belegt“ und „auch in GO“ zeigen im Tooltip die gemeinten Arten als Bildraster (Bild und Name, bei anderen Editionen mit deren Zahl).",
    ]),
    ("0.99.20", "08.12.2026", [
        "HOME-Boxen: „↶ Rückgängig“ steht jetzt rechts in der Zeile mit dem Stand der Boxen (belegt, fehlen, Boxen zu 30) statt neben der Überschrift.",
    ]),
    ("0.99.19", "08.12.2026", [
        "Living-Dex-Planer öffnet schneller: Der Server hält den Katalog fertig gepackt bereit und bereitet ihn nach dem Start und nach jedem Abgleich im Hintergrund vor; beim erneuten Öffnen kommt er aus dem Browser-Cache und wird nicht noch einmal gelesen.",
        "Im Browser fallen unnötige Neuberechnungen weg: Erhaltswege je Edition bleiben gemerkt, die Bildgruppen erzwingen kein wiederholtes Layout mehr, Daten der Eventhinweise nutzen ein gemeinsames Format.",
    ]),
    ("0.99.18", "08.12.2026", [
        "Gemeinsame Arten je Paar: wieder die Farben wie bis 0.99.15 (Rot–Gelb–Grün und die gestrichelte Diagonale sind zurückgenommen); Zahlen bleiben mittig, Tooltips bleiben.",
    ]),
    ("0.99.17", "08.12.2026", [
        "Hover-Karten im Planer: Die japanischen Ausgaben heißen dort kurz etwa „Rot (JP)“ und „Grüne (JP)“, damit die Zeile nicht umbricht.",
        "Gemeinsame Arten je Paar: Die Zellen zeigen den Anteil von Rot (wenig) über Gelb nach Grün (fast alles), die Diagonale ist wieder neutral gefüllt.",
    ]),
    ("0.99.16", "08.12.2026", [
        "Durchgänge je Edition: Editionen in ihrer Farbe, „erledigt“ grün, kurze Durchgänge (früh abbrechen) vor dem ganzen, Erklärungen klappbar. Statt „keine Wahl festgelegt“ steht „frei wählen“ mit Erklärung im Tooltip.",
        "Mit „Vollständige Sammlung bis 3DS“ brauchen Wahlen, deren Arten alle bis Zeraora reichen, keinen Durchgang mehr; ein Hinweis nennt die Option. Deine Marken in Liste und Boxen bleiben davon unberührt.",
        "Gemeinsame Arten je Paar: Zahlen mittig, die Diagonale (die Edition selbst) gestrichelt statt dunkel gefüllt; Tooltips mit Generation, Plattform, Arten und „nur hier“ an den Editionen. Die größten Gruppen: Tooltips je Säule mit den Editionen in Farbe, Namen mit denselben Edition-Tooltips, Erklärung verständlicher.",
        "Tooltips über breiten Zeilen erscheinen am Mauszeiger statt in der Mitte der Zeile. Hover-Karten mit Zusatz neben dem Diagramm trennen ihn als eigene Fläche ab.",
        "Shiny-Bilanz, Kaufvorschlag und Erhaltswege je Art: Zahlen in den Planerfarben, Editionen in ihrer Farbe.",
    ]),
    ("0.99.15", "08.12.2026", [
        "Hover-Karten im Planer: Alle Editionen stehen einheitlich halbfett in ihrer Farbe; die Fett-Markierung der gewählten und der Hinweis dazu entfallen.",
    ]),
    ("0.99.14", "08.12.2026", [
        "Editionen stehen überall als Name in ihrer Farbe statt mit Punkt davor: in Tooltips, Hover-Karten, Matrix, UpSet, Event-Zeile und auf der HOME-Detailseite.",
        "HOME-Detailseite: Jedes Spiel hat bei „Erhalt in den Editionen“ eine eigene Zeile (etwa Sonne / Mond und Ultrasonne / Ultramond getrennt).",
        "Editionsfarben für den dunklen Modus überarbeitet: Let’s Go, Pikachu! gelb und Let’s Go, Evoli! braun, Ultrasonne und Ultramond klar anders als Sonne und Mond, Diamant blau, Colosseum und XD getrennt.",
        "Living-Dex-Planer: „Editionen“ hat „alle auf“ und „alle zu“.",
    ]),
    ("0.99.13", "08.12.2026", [
        "Editionspunkte hängen an ihrem Namen: Der Abstand zum Text davor ist größer als zum eigenen Namen, etwa in „Läuft gerade“.",
        "Living-Dex-Planer: Pokémon GO steht unter „Zusätzliche Arten je Kauf“ nach seiner Zahl zwischen den Käufen, nicht mehr immer oben. „auch in GO“ ist leiser Text mit farbiger Zahl statt eines Kästchens.",
        "Spielnamen in Editionsfarbe sind mit der Textfarbe gemischt und damit hell und dunkel lesbar (etwa Schwarz, Rot und Blau im dunklen Modus).",
    ]),
    ("0.99.12", "08.12.2026", [
        "„Als Shiny erhältlich“ ist in Spielen der Generation I jetzt leer; das Spiel kannte noch keine Shinys.",
        "HOME-Boxen im Shiny-Modus: Abwählen heißt nicht gefangen (wie in der Shiny-Liste), was es im Spiel nie schillernd gibt, ist gesperrt, und in Generation I gibt es den Shiny-Modus nicht.",
        "„aus … übertragbar“ in den Hover-Karten der HOME-Boxen nennt die Spiele in ihren Editionsfarben statt mit Punkt.",
        "Pokémon GO: „So bekommst du es in GO“ steht als eigener Kasten links unter der Hauptkarte; rechts heißt der Kasten „WP und Attacken“. Das × im Suchfeld ist größer.",
    ]),
    ("0.99.11", "08.12.2026", [
        "Living-Dex-Planer: Oben sind nur noch die Zahlen farbig. Die Aufteilung der fehlenden Arten (andere Editionen, keine Edition, auch in GO) steht ohne Klammern in einer eigenen Zeile.",
        "Hover-Karten im Planer zeigen neben dem Wertediagramm die Editionen untereinander, je Generation in Erscheinungsfolge (Rot/Blau vor Gelb), ohne die Typwirkung. Passt eine Karte sonst nicht ins Fenster, rückt ihr Zusatz ebenso neben das Diagramm. In Shiny-Ansichten zeigen die Karten das schillernde Bild.",
        "HOME-Boxen: Die Hover-Karte nennt den Platz, was ein Klick tut, und aus welchen Spielen (mit Editionsfarben) du übertragen kannst.",
        "Pokémon-Liste: Das Suchfeld hat ein × zum Leeren. „ausgrauen“ ist kürzer (Erklärung im Tooltip), das Feld „Basiswerte ab“ ist niedriger. In den Shiny-Ansichten wechselt der Pokéball zwischen schillernd und nicht gefangen.",
        "„Als Shiny erhältlich“ zeigt nur noch, was es im gewählten Spiel selbst schillernd gibt, ohne „nur per Tausch“ (in Generation I gibt es keine Shinys).",
        "Pokémon HOME hat keinen Reiter „Karte“ mehr. Pokémon GO: Die Detailseite zeigt unter „So bekommst du es“, was gerade läuft, die Vorstufe zum Entwickeln und die üblichen Wege laut den Merkmalen (legendär, mysteriös, regional, Crypto, Mega).",
    ]),
    ("0.99.10", "08.12.2026", [
        "HOME-Boxen: Jeder Platz zeigt beim Hovern die Hover-Karte wie in der Pokémon-Liste. Darunter stehen der Platz (Box, Reihe, Spalte), ob du es in diesem Spiel hast, in welchen Spielen sonst (übertragbar) und was ein Klick tut.",
        "Living-Dex-Planer: Die Bilder in „Alle Arten“, im Kaufvergleich und in den Überschneidungen zeigen dieselbe Hover-Karte, darunter die Editionen mit Erhaltsweg je Generation.",
    ]),
    ("0.99.9", "08.12.2026", [
        "Living-Dex-Planer: Solange Pokémon GO nicht mitzählt, siehst du, wo GO helfen würde. „Zusätzliche Arten je Kauf“ führt GO als eigene Zeile ohne Kauf, und jeder Kauf nennt, wie viele seiner neuen Arten es auch in GO gibt. Im Tooltip steht, was der Kauf mit GO noch brächte.",
        "Auch die Fehlzahl oben, die offenen Arten nach dem Kaufvorschlag und der Status fehlender Arten in der Liste nennen den GO-Anteil.",
    ]),
    ("0.99.8", "08.12.2026", [
        "Pokémon-Liste: Neue Option „nicht gefangene ausgrauen“. Pokémon, die du im gewählten Spiel nicht als gefangen markiert hast, erscheinen blass, die Liste bleibt vollständig.",
        "Living-Dex-Planer: Die Zahlen oben sind farbig: grün was deine Auswahl abdeckt, gelb was fehlt (davon gelb in anderen Editionen, rot in keiner), blau was erst später eingeführt wurde.",
    ]),
    ("0.99.7", "08.12.2026", [
        "Pokémon HOME: Die Detailseite zeigt statt „Fundorte“ die Erhaltswege in allen Editionen, erst in deiner Auswahl aus dem Living-Dex-Planer, dann die übrigen, je Generation; Schwestereditionen mit denselben Wegen stehen in einer Zeile, Editionen deiner Auswahl ohne Weg darunter.",
        "Dazu Events, Boni und Aktionen für die Art (laufende hervorgehoben) und ob es sie in Pokémon GO gibt.",
    ]),
    ("0.99.6", "08.12.2026", [
        "Durchgänge zum Abarbeiten: Jeder Durchgang lässt sich abhaken, oben stehen der Stand und der nächste offene Durchgang.",
        "Hast du in einem Durchgang etwas anderes gewählt, stellst du es in seiner Zeile um; der Plan verteilt die übrigen Wahlen neu. Abgehakte Durchgänge behalten ihre Wahlen. Beides steht auch in der Sicherung des Plans.",
    ]),
    ("0.99.5", "08.12.2026", [
        "Living-Dex-Planer: Der Zugewinn jeder Option unter „Was zählt zur Auswahl?“ steht immer da, grau solange sie aus ist. 3DS-Bestand und frühere Events stehen untereinander.",
        "Statt „ungeklärt“ steht, wie viele Arten in deiner Auswahl fehlen und ob es sie in anderen Editionen gibt oder in keiner.",
        "Laufende Events sind ein klappbares Fach mit Farbpunkt je Edition; oben ausgeblendete Hinweise lassen sich dort wieder zeigen.",
        "Tooltips der Pokémon nennen die Editionen je Generation, Schwestereditionen in einer Zeile, deine Auswahl fett; auch in „Alle Arten“.",
        "Hauptfächer haben größere Überschriften, „Arten nach Generation“ und „Durchgänge je Edition“ lassen sich ganz auf- und zuklappen. Die rechte Spalte scrollt nur neben den Editionen mit, Überschneidungen und Schwesterversionen stehen in voller Breite darunter.",
        "Durchgänge: Die Erklärung ist eingeklappt, „allein“ hat einen Tooltip.",
    ]),
    ("0.99.4", "08.12.2026", [
        "Durchgänge möglichst kurz: Bieten mehrere Editionen eine Wahl, landet sie dort, wo sie keinen weiteren Durchgang kostet und der Durchgang am kürzesten bleibt. Späte Wahlen teilen sich Durchgänge, die übrigen enden früh.",
        "Je Durchgang steht der Haltepunkt mit dem Zeitpunkt, ab dem der Spielstand Pokémon abgeben kann, und je Edition eine Kurzfassung wie „1× ganz, 2× Anfang“.",
    ]),
    ("0.99.3", "08.12.2026", [
        "Durchgänge: Umschalter „Ziel“ zwischen Living Dex (jede Art besitzen) und Pokédex (jede Art registrieren). Für den Pokédex zählt in Generation 1 und XD eine ganze Entwicklungslinie als eine Wahl, Rot und Blau brauchen dann zusammen drei statt neun Durchgänge.",
    ]),
    ("0.99.2", "08.12.2026", [
        "Durchgänge: alle belegten Entweder-oder-Wahlen der Bulbapedia-Liste, etwa Starter mit Entwicklungsstufen, Evoli und Fossilien in Generation 1, die Entwicklungssteine in Gold/Silber, Mondstein, Latias oder Latios in Smaragd, das legendäre Tier zum Starter in Feuerrot/Blattgrün, Fossil in Platin, Yancy oder Curtis, Sannahs Tausch und die Vögel in X/Y, Evoli in XD und die Digda-Suche auf der Insel der Rüstung.",
        "Formwahlen wie Wulaosus Stil stehen im Plan je Edition, ohne eine Art zu zählen. Bei mehreren Durchgängen steht dabei, ab wann der Spielstand Pokémon abgeben kann.",
    ]),
    ("0.99.1", "07.12.2026", [
        "Durchgänge: weitere belegte Wahlen (Kicklee oder Nockchan, der Affe im Traumhof je nach Starter, Johto-, Einall- und Sinnoh-Starter von Birch in Smaragd und Omega Rubin/Alpha Saphir, Kanto-Starter von Eich in HeartGold/SoulSilver, Starter in Strahlender Diamant/Leuchtende Perle und Karmesin/Purpur, Bisasam oder Schiggy im Meisterdojo).",
        "Der Plan sagt je Durchgang, was du wählen musst und wie weit du spielen musst: ganz durch oder nur bis zur letzten Wahl, dann übertragen und neu beginnen. Je Edition steht dazu, wie viele Durchgänge sie allein bräuchte.",
        "Der Kasten mit der Abdeckung steht jetzt in der linken Spalte; rechts beginnt gleich die Kaufhilfe.",
    ]),
    ("0.99.0", "07.12.2026", [
        "Living-Dex-Planer: „Durchgänge je Edition“ zeigt, wie oft du jede gewählte Edition spielen musst, um alle Arten aus Entweder-oder-Wahlen zu bekommen (Starter, Fossilien, einige Geschenke), und was du in welchem Durchgang wählst.",
        "Was eine andere gewählte Edition ohne Wahl bietet, braucht keinen eigenen Durchgang. Starter wie Bisasam in X und HeartGold verteilt der Plan auf die Editionen.",
        "Neue Einstellung „Mehrere Durchgänge je Edition“ unter „Was zählt zur Auswahl?“: ohne Haken zählt je Edition nur der erste Durchgang.",
    ]),
    ("0.98.0", "07.12.2026", [
        "Pokémon GO steht als Spiel in der Auswahl. Der Pokédex zeigt, was in GO erschienen ist (Spieldaten von PvPoke, ab dem nächsten Abgleich).",
        "Die Detailseite zeigt in GO die GO-Werte, die höchsten WP auf Level 40, 50 und 51, die WP beim Fang aus Raids und Forschung, Kumpel-Distanz, Crypto und die Sofort- und Lade-Attacken mit Top-TM-Markierung.",
        "Typwirkung und Typtabelle rechnen in GO mit ×1,6, ×0,625 und ×0,39 (statt keiner Wirkung).",
        "Statt „Karte“ hat GO den Reiter „Aktuell“: Raids nach Stufe, Eier nach Distanz, Feldforschung und Events von Leek Duck. Links zu PoGoMap (PokéStops, Arenen, Nester) und zur Community-Day-Karte stehen darunter; sie laufen live im Netz.",
    ]),
    ("0.97.0", "07.12.2026", [
        "Living-Dex-Planer aufgeräumt: „Alle Arten: Status und Erhaltswege“ steht jetzt in „Arten nach Generation“, Platzbedarf und Boxen- und Transferplan stehen unter „Lagern“, der Besuch in Pokémon Champions bei den Quellen.",
        "„Meine Sammlung und Shiny-Ziele“ heißt „Shiny-Ziele je Edition“: Shiny-Wege und -Sperren je gewählter Edition, der Markenstand nur noch als eine Zeile mit Links zu den Boxen und zum Fortschritt.",
        "Kästen wie „Was zählt zur Auswahl?“, die Kaufhilfe und die HOME-Boxen haben jetzt genau die Farbe der Hover-Karte.",
    ]),
    ("0.96.0", "07.12.2026", [
        "HOME-Boxen: „Rückgängig“ steht jetzt oben neben dem Titel und nimmt bis zu 30 Schritte zurück, auch einzelne Klicks. Weggenommene Marken kommen mit Shiny und Alpha zurück.",
        "„alle an“ und „alle aus“ fragen vorher nach und fehlen im Auswahlmodus. Im Auswahlmodus wählt Ziehen den ganzen Bereich, auch über leere Plätze.",
        "Living-Dex-Planer: „Was zählt zur Auswahl?“ (3DS-Bestand, Eigentausch, Boni, Events, GO) steht wieder sichtbar oben bei der Abdeckung. Überschneidungen und Schwesterversionen stehen unter den Editionen, Matrix und Gruppen lassen sich einklappen.",
        "Die Zahlen der Kaufhilfe sind wieder einheitlich grün; bei den Schwesterversionen ist „belegt“ grün und „nur hier“ rot. Fehlende Pokémon zeigen im Tooltip, in welchen Editionen es sie gibt.",
        "Der Planer lädt schneller: der Katalog bleibt im Speicher, bis sich seine Daten ändern. Die Statuskarte bricht lange Zeilen um.",
    ]),
    ("0.95.0", "07.12.2026", [
        "Im Pokémon-Reiter zeigt „als Shiny erhältlich“ alle Pokémon des Spiels außer denen, die es dort nie schillernd gibt. Dort und bei „nur schillernde“ zeigen die Karten die schillernden Bilder (aus den Extras im Abgleich), und der Pokéball schaltet direkt schillernd.",
        "In den Boxen gibt es zum Übertragen jetzt eine eigene Auswahl: „⇄ Zum Übertragen auswählen“, dann Plätze anklicken oder überziehen, je Box ⇄, „Alle markierten“ oder „Keine“, Ziel wählen und übertragen. In der Shiny-Ansicht zeigen die Boxen schillernde Bilder.",
    ]),
    ("0.94.0", "07.12.2026", [
        "Fortschritt, Was fehlt mir noch?, Tauschliste, Sammelobjekte, Shiny-Jagd und Nuzlocke haben oben dieselbe Leiste: alle diese Seiten zum Wechseln und links ein Knopf zurück zu der Seite, von der du gekommen bist, etwa „← HOME-Boxen“ statt „Zur Liste“.",
        "Der Reiter, von dem du gekommen bist, bleibt dabei markiert; auch von einer Detailseite geht „Zurück“ wieder auf diese Seiten.",
    ]),
    ("0.93.0", "07.12.2026", [
        "In den Boxen eines Spiels lässt sich jetzt übertragen: alle markierten Plätze oder die einer Box (⇄) nach HOME oder in ein anderes Spiel, auf Wunsch „hier behalten“. „Rückgängig“ holt sie zurück.",
        "Im Pokémon-Reiter gibt es den Filter „nur schillernde“; dort schaltet der Pokéball direkt schillernd an und aus, und die Auswahl lässt sich mit ⇄ übertragen.",
    ]),
    ("0.92.0", "07.12.2026", [
        "Im Living-Dex-Planer zeigt „Zusätzliche Arten je Kauf“ nur noch Käufe, die mindestens eine Art bringen; die übrigen stehen als Zahl darunter.",
        "Die Zahlen der zusätzlichen Arten stehen auf einer grünen Plakette, die mit der Zahl kräftiger wird, auch im Kombinationsvorschlag. Der Farbstreifen unter nicht gewählten Editionen ist jetzt wie das Cover gedämpft.",
    ]),
    ("0.91.0", "07.12.2026", [
        "Die Boxen im Reiter HOME folgen jetzt dem oben gewählten Spiel: dessen Pokédex mit der Nummer im Spiel. Farbig ist, was du dort markiert hast, gestrichelt, was du nur in anderen Spielen oder in HOME hast, grau, was fehlt. Mit „Pokémon HOME“ siehst du wie bisher die Boxen in HOME.",
        "Markieren geht jetzt auch in einem Zug: mit gedrückter Maus über mehrere Plätze ziehen, je Box „alle an“ oder „alle aus“ und „Alle gestrichelten übernehmen“. Die letzte Sammelaktion nimmt „Rückgängig“ zurück.",
    ]),
    ("0.90.0", "07.12.2026", [
        "Laufende Events, etwa Eventraids in Karmesin und Purpur, stehen jetzt auf allen Seiten oben, aber nur für Editionen, die du im Living-Dex-Planer gewählt hast, und nur bis zum Ende des Events.",
        "„×“ blendet ein Event aus; ein neues Event erscheint wieder.",
    ]),
    ("0.89.0", "07.12.2026", [
        "„Überschneidungen zwischen Editionen“ im Living-Dex-Planer zeigt eine Matrix: je Paar von Editionen die gemeinsamen Arten, je kräftiger, desto mehr Überschneidung. Das geht für deine Auswahl und für alle Editionen.",
        "Dazu für deine Auswahl ein UpSet-Diagramm: Säulen für die größten Gruppen von Arten, die es genau in bestimmten Editionen gibt, darunter Punkte für die Editionen. Ein Klick auf eine Zelle oder Säule zeigt die Arten.",
    ]),
    ("0.88.0", "07.12.2026", [
        "Im Living-Dex-Planer lässt sich Pokémon GO dazunehmen (standardmäßig aus): Es zählen Arten, die in GO veröffentlicht sind und sich über HOME übertragen lassen. Kommt eine Art nur so dazu, steht bei ihr „Per GO“.",
        "„Gerade in GO“ zeigt oben, welche fehlenden Arten aktuell in Raids, Eiern oder Feldforschung stecken. Beides kommt mit dem nächsten Abgleich.",
    ]),
    ("0.87.1", "07.12.2026", [
        "Der Living-Dex-Planer zählt nach „Erhältlich“: ohne Events und ohne Tausch mit anderen Spielern. Die Überschrift nennt, was zusätzlich mitzählt, etwa „Erhältlich mit Events und Eigentausch“.",
        "Kommt eine Art nur über ein Event, einen Bonus oder den Eigentausch dazu, steht in der Liste „Per Event“, „Per Bonus“ oder „Per Eigentausch“ statt „Belegt“.",
    ]),
    ("0.87.0", "07.12.2026", [
        "„Eigentausch zwischen ausgewählten Editionen“ kennt jetzt alle Tauschentwicklungen aus Living Form Dex, auch die mit Item wie Stahlos, Scherox oder Porygon2. Getauscht werden darf mit jeder gewählten Edition derselben Generation, etwa Diamant mit HeartGold oder X mit Alpha Saphir.",
        "Statt „Solo-Erhalt“ heißt es im Planer jetzt „selbst erhältlich“: ohne Tausch mit anderen Spielern und ohne Event. Die neuen Tauschwege erscheinen nach dem nächsten Abgleich.",
    ]),
    ("0.86.0", "07.12.2026", [
        "Der Living-Dex-Planer zählt in älteren Editionen auch feste Begegnungen, Geschenke, Fossilien, Entwicklungen über Steine oder Freundschaft und Zucht, etwa Lapras, Evoli und die legendären Vögel in Rot. Diamant kommt so auf rund 360 statt 220 Arten.",
        "Tauschentwicklungen zählen weiter nur mit „Eigentausch“, Geschenke über den Pokéwalker gar nicht. Die neuen Wege erscheinen nach dem nächsten Abgleich.",
    ]),
    ("0.85.2", "07.12.2026", [
        "Der Living-Dex-Planer zählt Level-Entwicklungen wieder, deren Art auch eine Regionalform hat, etwa Gallopa in Rot oder Igelavar in Gold. Die Veränderungshöhle in Feuerrot und Blattgrün zählt nur noch ohne Event. Solgaleo zählt nur in Sonne, Lunala nur in Mond.",
        "Mit „Vollständige Sammlung bis 3DS“ ist „Frühere Events“ automatisch angehakt und gesperrt. Der Schalter zwischen Solo-Erhalt und Regionaldex steht jetzt oben bei der Abdeckung.",
        "Oben im Planer steht, welche zeitlich begrenzten Wege gerade laufen oder angekündigt sind, etwa die PokéPortal-Eventraids mit Windewoge und Eisenblatt. Kurz vor dem Ende wird der Hinweis hervorgehoben.",
        "„Meine Sammlung und Shiny-Ziele“ zeigt markierte, schillernde und offene Ziele sowie die Shiny-Wege mit Bildern. Weitere Abschnitte haben Tooltips.",
    ]),
    ("0.85.1", "05.12.2026", [
        "Die Editionsauswahl zeigt bis zu fünf Cover pro Reihe. Schwesterversionen bleiben zusammen.",
        "Alle Generationenzeilen lassen sich mit einem einheitlichen Pfeil öffnen. Der Überschneidungsvergleich nennt den gewählten Umfang direkt am Ergebnis.",
    ]),
    ("0.85.0", "04.12.2026", [
        "Der Living-Dex-Planer zeigt die Regionen der Editionen, offene Arten je Generation und die Überschneidungen der eigenen Auswahl oder aller Editionen.",
        "Frühere Events sind mit einem mitgelieferten Archiv sofort verfügbar. Bei den Kaufangeboten lässt sich außerdem eine vollständige Sammlung bis 3DS als Ausgangspunkt voraussetzen.",
    ]),
    ("0.84.0", "04.12.2026", [
        "Der Living-Dex-Planer zeigt die neuesten Generationen zuerst. Editionen tragen ihre Farbe und einen Haken oben rechts. Beim erneuten Auswählen bleibt der DLC aus.",
        "Tausche mit Spielfiguren zählen entsprechend der Edition und erreichbaren Gegenleistung. Frühere Eventverteilungen bis zum 3DS zählen in der Planung. Der Abgleich übernimmt die offiziellen Termine für Windewoge und Eisenblatt.",
    ]),
    ("0.83.0", "04.12.2026", [
        "Die Editionsauswahl zeigt füllbare HOME-Plätze, Überschneidungen und den Beitrag jedes zusätzlichen Kaufs. "
        "Neue Belege für Fossilien, Geschenke, Entwicklungen und legendäre Pokémon schließen Lücken.",
        "Der Platzrechner zählt Regionalformen, Geschlechter, Shinys und Levelpaare. Eigene Exemplare lassen sich "
        "auf bestätigte Lagerziele verteilen. HOME unterstützt Basis und Premium.",
    ]),
    ("0.82.0", "04.12.2026", [
        "HOME verknüpft Boxen, Fortschritt und Planer. Editionscover, Besitzschalter und Kaufvergleich zeigen "
        "den zusätzlichen Solo-Erhalt. Persönliche Marken, Shiny-Wege und Lagerplanung sind getrennt einsehbar.",
        "Der Abgleich bewahrt die Datenbank bei fehlenden Bauquellen und speichert den tatsächlichen Quellenstand "
        "bei der Datenbank. Der Verbindungstest nennt fehlende Test-URLs und Ruhezeiten getrennt.",
    ]),
    ("0.81.0", "04.12.2026", [
        "Der Living-Dex-Planer zählt Gierspenst (Truhenform) und Monetigo im Basisspiel von Karmesin und Purpur. "
        "Der Eintrag zu Monetigo nennt die Entwicklung mit 999 Gierspenst-Münzen.",
    ]),
    ("0.80.0", "04.12.2026", [
        "Der Abgleich baut die Spieldatenbank auch mit den aktuellen Lernlisten der PokéAPI. "
        "Die Level für Beherrschung in Arceus und Boost-Attacken in Z-A erscheinen in den Lernwegen.",
    ]),
    ("0.79.0", "03.12.2026", [
        "Der Living-Dex-Planer übernimmt Editions- und DLC-Belege aus Living Form Dex beim Abgleich. "
        "In Karmesin und Purpur zählen auch eigene reguläre Tera-Raids und belegte Zuchtwege mit Ditto.",
        "Der Planer berücksichtigt Crypto-Pokémon in Orre und die eigenen Fangtabellen von Japanisch Blau. "
        "Die Artenliste zeigt auf Klick die Erhaltswege je Edition.",
    ]),
    ("0.78.0", "03.12.2026", [
        "Der Verbindungstest prüft zusätzliche Quellen für den Solo-Erhalt. Er zeigt Editionskennungen und "
        "Bedingungen aus Living Form Dex sowie Stichproben für Orre, Paldea und die japanischen Kanto-Editionen.",
    ]),
    ("0.77.0", "03.12.2026", [
        "Auswertung „Solo-Erhalt je Edition“ im Living-Dex-Planer. Sie zählt belegte Fänge und Spielgeschenke sowie "
        "einfache Level-Entwicklungen in derselben Edition. Belegte Starter zählen über mehrere Durchläufe.",
        "Der Besitzstatus „Vorhanden“ verwendet die bisherigen gespeicherten Angaben.",
        "Der Verbindungstest prüft den PokeDB-Exportkatalog und eine PokéAPI-Stichprobe für editionsgenaue Fundorte.",
    ]),
    ("0.76.0", "03.12.2026", [
        "Living-Dex-Planer im HOME-Reiter: Editionen und DLC-Dexe auswählen, Besitz im Browser merken und die "
        "überschneidungsbereinigte Regionaldex-Abdeckung nach Arten und Generationen ansehen.",
        "Fehlende Dex-Daten werden ausgewiesen. Für Erhalt, Shinys, Lagerung, Transfers und Champions fehlen "
        "gesonderte Belege.",
        "Die HOME-Boxen berücksichtigen 9.000 Premium-Plätze seit Pokémon HOME 4.1.0.",
    ]),
    ("0.75.0", "19.11.2026", [
        "Neuer Reiter HOME: die Sammlung in Pokémon HOME als Living Dex in Boxen zu 30, nach Arten oder mit Formen, auch "
        "als Shiny-Living-Dex; Lücken je Box, Platz im Premium-Plan und für jedes fehlende Pokémon, in welchem Spiel du es hast",
        "„Wo gehört … hin?“ sucht ein Pokémon und zeigt Box, Reihe und Spalte; ein Klick auf einen Platz setzt die Marke in HOME",
    ]),
    ("0.74.0", "19.11.2026", [
        "Nuzlocke als Soul-Link zu zweit („Neuer Soul-Link“): je Gebiet eine erste Begegnung je Spieler, die beiden sind "
        "gekoppelt; Tod, Team und Box gelten für beide, ein verpasster Fang schickt den Partner in die Box",
        "Regel „Typen“: kein Typ in beiden Teams; die Dupes-Klausel gilt je Spieler",
    ]),
    ("0.73.0", "19.11.2026", [
        "Nuzlocke (Knopf in der Liste): Läufe je Spiel mit erster Begegnung je Gebiet, Team, Box und Friedhof; Shiny und "
        "Geschenke extra",
        "Regeln je Lauf (Dupes-Klausel, Shiny-Klausel, Geschenke, Levelgrenze, Spitznamen, Niederlage); die Levelgrenze "
        "kommt aus dem Team des nächsten Bosses, Verstöße stehen als Hinweis da",
        "Die Sicherung enthält jetzt auch die Nuzlocke-Läufe",
    ]),
    ("0.72.0", "19.11.2026", [
        "Ei-Attacken-Kette (Link „Ei ›“ bei den Attacken der Detailseite): die kürzeste Kette von Eltern, über die das "
        "Pokémon die Ei-Attacke bekommt, mit Ei-Gruppe je Schritt; gefangene Pokémon zuerst",
        "Karmesin und Purpur: der Weg per Spiegelkraut im Picknick; geschlechtslose und nur männliche Pokémon sagen, "
        "warum sie keine Ei-Attacken erben",
    ]),
    ("0.71.0", "19.11.2026", [
        "Tauschliste (Knopf in „Was fehlt mir noch“ und im Fortschritt): was du im Spiel nur über einen Tauschpartner "
        "bekommst und was du ihm bieten kannst, als Text zum Kopieren",
        "Nur in der anderen Edition heißt: auch nicht über eine Vorstufe oder ein Ei aus deiner Edition",
    ]),
    ("0.70.0", "19.11.2026", [
        "Shiny-Jagd (Knopf in der Liste oder auf der Detailseite): Zähler je Jagd mit der Methode des Spiels, Optionen wie "
        "Lockparfüm oder Schillerkraft und Schillerpin; zeigt die Quote der nächsten Begegnung und den Anteil der Jäger, die "
        "mit so vielen Begegnungen schon eins gefunden hätten. Leertaste oder + zählt, „Gefunden“ setzt schillernd gefangen",
        "Quoten mit Quelle (Bulbapedia, Serebii); was die Quelle nicht belegt, sagt die Jagd dazu",
        "Die Sicherung enthält jetzt auch die Shiny-Jagden",
    ]),
    ("0.69.0", "19.11.2026", [
        "Fortschritt auf einen Blick (Knopf in der Liste): gefangene Arten je Spiel und in Pokémon HOME, für das gewählte "
        "Spiel nach Generation und Typ; ein Klick auf eine Zeile zeigt genau die Pokémon, die dort noch fehlen",
        "Was fehlt mir noch: jetzt auch für Pokémon HOME",
    ]),
    ("0.68.0", "19.11.2026", [
        "Statuskarte: Leistungstest auf Klick („messen“). Er misst die Antwortzeiten der wichtigsten Wege (einmal und "
        "wiederholt), ihre Größe, Arbeitsspeicher, Rechenzeit und das Speichern mit erfundenen Teams in einer "
        "temporären Datenbank; ohne Netz, nicht während eines Abgleichs, deine Daten bleiben unberührt",
    ]),
    ("0.67.0", "19.11.2026", [
        "Sicherung: Einmal im Monat holt der Server die jüngste Sicherung probehalber in einen temporären Ordner zurück "
        "und prüft, ob sie heil ist und sich laden lässt; deine Daten bleiben dabei unberührt. Das Ergebnis steht in der "
        "Statuskarte, dort auch „jetzt prüfen“",
    ]),
    ("0.66.0", "19.11.2026", [
        "Einstellungen: oben eine Statuskarte. Eingeklappt zeigt sie „Alles in Ordnung“, „Einschränkungen“ oder „Fehler "
        "vorhanden“, aufgeklappt die Gründe, den letzten Abgleich je Quelle, Ruhezeiten, die jüngsten Fehler, freien Platz, "
        "Größe der Datenbanken, Arbeitsspeicher, Versionen und die letzte Sicherung",
        "Der Speicherplatz merkt sich seine Zählung nur noch für denselben Datenordner",
    ]),
    ("0.65.0", "19.11.2026", [
        "Unter der Haube: Die Roadmap führt nur noch Geplantes, offene Befunde und Entscheidungen; die Versionsgeschichte "
        "steht hier und in Git. Die Beschreibung der Oberfläche ist nach Gestaltung, Verhalten und Ansichten geordnet",
    ]),
    ("0.64.0", "19.11.2026", [
        "Unter der Haube: vier Stücke Code ohne Aufrufer entfernt (ein Weg des Servers, eine alte Attackenabfrage, ein "
        "Zwischenspeicher, eine Tooltip-Funktion); Verhalten unverändert",
    ]),
    ("0.63.0", "19.11.2026", [
        "Unter der Haube: Der Abgleich ist nach Thema in acht Module geteilt (Grundlage, Bilder, Quellen, Wiki, Seiten, "
        "Karten, Lauf, Verbindungstest); Verhalten unverändert",
    ]),
    ("0.62.0", "19.11.2026", [
        "Unter der Haube: Die Abfragen des Servers sind nach Thema in elf Module geteilt (Liste, Attacken, Karten, Fangen, "
        "Detailseite, Aufträge, Items, Teams, Kampf, Raids und eine gemeinsame Grundlage); Antworten unverändert",
    ]),
    ("0.61.0", "19.11.2026", [
        "Unter der Haube: Die Oberfläche ist in zehn Dateien nach Reitern geteilt (Liste, Detailseite, Team, Karten, "
        "Items, Kampf, Einstellungen und andere), Inhalt unverändert; jede Datei hat eine eigene Kennung, ein Update lädt "
        "also nur die geänderten Teile neu",
    ]),
    ("0.60.0", "19.11.2026", [
        "Item-Liste der Erweiterungen: Die TMs des Hauptspiels tragen jetzt ihre Attacke (vorher nur die neuen TMs der "
        "Erweiterung); Die Insel der Rüstung und Die Schneelande der Krone zeigen die TMs von Schwert/Schild",
        "Mehr Details: Ei-Gruppen und Ei-Zyklen nur noch in Spielen mit Zucht (nicht mehr in Colosseum, XD, Let’s Go, "
        "Legenden: Z-A, Mega-Dimension und Champions), die EV-Ausbeute nur, wo es EVs gibt (nicht in Let’s Go, Champions "
        "und Pokopia)",
        "Champions zeigt keine Fangchance mehr (gefangen wird dort nicht); Mega-Dimension kennzeichnet die Fangchance wie "
        "Legenden: Z-A als Richtwert",
        "Unter der Haube: Was in welchem Spiel gilt (Fähigkeiten, Zucht, Tera, Raids, Aufträge, Formeln, Bälle, "
        "Statuswerte), steht an einer Stelle, dem Spielprofil; Server und Oberfläche fragen nur noch das Profil",
    ]),
    ("0.59.0", "16.11.2026", [
        "Gebiete: Die Häufigkeit eines Pokémon stimmt jetzt in Spielen mit zwei Editionen (vorher doppelt gezählt: Route 1 "
        "in Rot und Blau zeigte zweimal 100 % statt zweimal 50 %) und bei Tageszeit, Schwarm oder Radio (vorher mehrfach "
        "gezählt). Hängt sie von einer Bedingung ab, steht der höchste Wert da, den das Pokémon erreicht",
        "Antworten kommen schneller an: Bei fast jeder zweiten Antwort blieb der Inhalt rund 40 ms hinter den Kopfzeilen "
        "zurück; im Selbsttest steht eine Ansicht jetzt im Mittel nach 85 statt 122 ms",
        "Karte von Legenden: Arceus: Fehlen die Kartendaten, sagt die Ansicht das und verweist auf den Abgleich, statt "
        "„Fehler: keine Karte“ zu zeigen",
        "Getragene Items wilder Pokémon fehlen nicht mehr, wenn der Abgleich die Dateiliste der PokéAPI nicht bekommt",
        "Abrufe gehen nur ins öffentliche Internet: Zusätzlich gesperrt sind Multicast-Adressen und IPv6-Adressen, in "
        "denen eine private IPv4-Adresse steckt",
        "Unter der Haube: Die Tests laufen gegen eine erfundene Mini-Datenbank, die der echte Importer baut, sichern die "
        "Form der Antworten für die Oberfläche und gehen die Oberfläche im Browser durch, bei jedem Pull Request",
    ]),
    ("0.58.1", "16.11.2026", [
        "Fehler werden gezählt statt verschluckt: Kann der Server einen Teil einer Ansicht nicht lesen, zeigt die Ansicht "
        "einen Hinweis, statt still weniger anzuzeigen",
        "Lässt sich etwas nicht laden oder nicht speichern (Haken auf der Karte, Aufträge, Forschungsaufgaben), steht das "
        "über der Ansicht; ein nicht gespeicherter Haken wird sichtbar zurückgenommen",
        "Einstellungen, Fehler: was beim Abgleich oder beim Anzeigen gescheitert ist, je Fehler eine Zeile mit Quelle, "
        "Art, Anzahl, erstem und letztem Zeitpunkt (höchstens 100, lässt sich leeren)",
        "Fehlt nur eine Tabelle, weil die Datenbank älter ist als die Version, zählt das weiterhin nicht als Fehler",
        "Karten werden nach dem Start für das Spiel vorbereitet, dessen Karten du zuletzt geöffnet hast, nicht mehr immer "
        "für Legenden: Arceus",
    ]),
    ("0.58.0", "14.11.2026", [
        "Der Abgleich übersteht einen Neustart: Der Stand wird nach jeder fertigen Quelle gespeichert, das Protokoll bleibt, "
        "und ein unterbrochener Lauf wird wenige Minuten nach dem Start fortgesetzt",
        "Sperrt eine Quelle (HTTP 403 oder 429), gilt die Ruhe von 24 Stunden sofort und auch nach einem Neustart; das gilt "
        "jetzt auch für die Kartenkacheln, deren Ruhe bisher mit dem Neustart verloren ging",
        "Zeitplan mit fester Uhrzeit (Einstellungen, Voreinstellung nachts) statt „so viele Tage nach dem letzten Lauf“; "
        "die Einstellungen zeigen den nächsten Lauf",
        "Die Meldung „Abgleich läuft“ endet zuverlässig: Die Kopfzeile fragt einen schlanken Stand ab (wenige hundert Byte "
        "statt der ganzen Grunddaten mit Versionsgeschichte)",
        "Die Versionsgeschichte wird nur noch geladen, wenn du sie öffnest",
        "Die Seite lädt schneller: CSS und JavaScript bleiben im Browser, bis sich ihr Inhalt ändert; Bilder, Kacheln und "
        "Karten kommen bei unverändertem Stand nicht noch einmal über die Leitung",
        "Die Gebiete mehrerer Spiele bleiben nebeneinander bereit (vorher verdrängte jedes Spiel das vorige)",
        "Der Verbindungstest fragt keinen Server, der gerade nach einer Sperre ruht, und hält dieselbe Pause je Server "
        "ein wie der Abgleich, auch wenn beide gleichzeitig laufen",
    ]),
    ("0.57.0", "13.11.2026", [
        "Legenden: Arceus rechnet jetzt mit der eigenen Schadensformel des Spiels: Eigentyp ×1,25, doppelt sehr effektiv ×2,5 "
        "statt ×4, doppelt nicht sehr effektiv ×0,4 statt ×¼. Das gilt im Schadensrechner, in der Typwirkung auf der "
        "Detailseite, im Typ-Duell und in der Teambewertung",
        "Legenden: Arceus, Werte: Das Wesen wirkt wie im Spiel auf den abgerundeten Grundwert; einzelne Werte ändern sich um 1",
        "Fangchance in Generation 5 war zu hoch (Fangrate 45, volle KP, Pokéball: 11,9 % statt 20,3 %); Generation 3 und 4 "
        "runden jetzt wie das Spiel",
        "Bälle aus Hisui: überall dieselben Faktoren (vorher drei Tabellen, die sich widersprachen)",
        "Schadensrechner, Generation 3 und 4: eigene Reihenfolge und Rundung statt der ab Generation 5; das ändert Ergebnisse "
        "um einzelne KP, vor allem mit Wetter, Leben-Orb und Typ-Items",
        "Schadensrechner, Generation 2: Der Drachenzahn wirkt nicht (im Spiel verstärkt die Drachenhaut), der Volltreffer "
        "zählt vor dem Item",
        "Schadensrechner, Tera: Tera-Typ gleich Originaltyp mit Anpassung ergibt ×2,25; Attacken des Tera-Typs unter "
        "Stärke 60 zählen mit 60. Speckschicht, Hitzeschutz und Trockenheit wirken an der Stelle, an der das Spiel sie einrechnet",
        "Der Rechenweg im Tooltip zeigt die Formel und die Reihenfolge des gewählten Spiels",
    ]),
    ("0.56.2", "13.11.2026", [
        "Was fehlt mir noch?: die gewohnten Pokémon-Karten mit Hover-Karte, dazu nur der Weg (wild fangen, entwickeln …); "
        "„Zurück“ auf der Detailseite führt wieder dorthin, ebenso zur Karte, zu Items und Aufträgen",
        "Karten: Einstieg je Karte nachgestellt; Karmesin/Purpur und die beiden Erweiterungen zeigen je ihre eigene Karte; "
        "HeartGold/SoulSilver beginnt mit „Johto (ganze Welt)“; anfangs sind nur die wichtigsten Orte eingeblendet "
        "(höchstens rund 150 Punkte); die Team-Leiste klappt auf der Karte zu",
        "Übersicht mit Bildern: Beim Hineinzoomen verschwindet kein Pokémon mehr, es kommen nur welche dazu",
        "Team: Das Häkchen bei „Bessere Alternative“ fragt jetzt, wen es ersetzt; die dritte Spalte ist breiter",
        "Legenden: Arceus: Rezepte lassen sich unter Items, Herstellen abhaken; die Trainer aus Hisui kommen mit dem nächsten "
        "Abgleich in den Schadensrechner (sie fehlten wegen eines Fehlers)",
        "Detailseite: „Status-Attacken“ merkt sich, ob sie aufgeklappt ist; Zahlen der Forschungsaufgaben fett; "
        "Alpha-Knopf auf den Karten 1 px nach rechts",
    ]),
    ("0.56.1", "13.11.2026", [
        "Schadensrechner: Leben-Orb und Expertengurt rechnen jetzt genau wie im Spiel (bei sehr hohem Schaden kam bisher "
        "manchmal 1 KP zu viel heraus)",
        "Der Server nimmt keine unendlichen Zahlen mehr an (ein so gespeichertes Team hätte die Teamliste unlesbar gemacht)",
    ]),
    ("0.56.0", "12.11.2026", [
        "Karten für Sonne/Mond und Ultrasonne/Ultramond: je Insel eine Karte (Mele-Mele, Akala, Ula-Ula, Poni, Æther-Paradies) "
        "aus den Bildkarten des PokéWiki, mit deutschen Ortsnamen und den Pokémon je Ort aus den Fundorten",
        "Die Anzeige „Abgleich läuft“ oben aktualisiert sich jetzt in jedem Reiter und verschwindet, wenn der Abgleich fertig ist",
    ]),
    ("0.55.0", "12.11.2026", [
        "Sammelobjekte (Knopf auf der Karte und bei „Was fehlt mir noch?“): Geisterlichter, Icognito, Pflöcke, Schrauben, "
        "Digda und alles andere aus der Gruppe „Sammelobjekte“ der Karten, je mit Fortschritt wie 23 / 107",
        "Ein Klick auf eine Karte dort öffnet sie mit nur dieser Ebene; die Haken sind dieselben wie auf der Karte (Rechtsklick)",
    ]),
    ("0.54.0", "12.11.2026", [
        "Was fehlt mir noch? (Knopf in der Pokémon-Liste): alle Arten des Spiel-Dex, die du noch nicht gefangen hast, "
        "geordnet nach dem besten Weg: geht jetzt (Vorstufe oder Weiterentwicklung gefangen), wild, Geschenk oder einmalig, "
        "entwickeln, Tera-Raid, züchten, Tausch-Entwicklung, andere Edition",
        "Wähle deine Edition: was es wild nur in der anderen gibt, steht unter „Andere Edition“; den Pokéball setzt du direkt auf der Karte",
        "Begegnungsarten, die es bei der PokéAPI nur englisch gab (Geschenk, feste Begegnung, Notruf, Inselscan …), heißen jetzt deutsch",
    ]),
    ("0.53.0", "12.11.2026", [
        "Items › Maschinen: TMs und VMs abhaken, die du im Spiel hast; Filter „habe ich“ und „fehlen“, Zähler, und in der Spalte „Wo“ "
        "die Kartenpunkte, die die Maschine nennen (Klick zeigt sie auf der Karte)",
        "Hast du Maschinen abgehakt, schlägt das Moveset nur Attacken vor, die du wirklich beibringen kannst; reine TM-Attacken "
        "ohne die TM tragen den Hinweis „TM50 fehlt“",
        "Karten: die fertig zusammengeführte Karte liegt jetzt im Datenordner und gilt, bis ein Abgleich oder eine neue Version "
        "kommt; nach einem Neustart muss der Server sie nicht neu rechnen",
    ]),
    ("0.52.0", "12.11.2026", [
        "Karte Legenden: Arceus öffnet schneller: der Server führt die Karten schon beim Start und nach jedem Abgleich im "
        "Hintergrund zusammen und packt sie vor; das Protokoll des Containers nennt die Dauer („Karte vorbereitet …“)",
        "Verbindungstest: neue Proben für Alola (Inselbilder mit hervorgehobenen Orten aus dem PokéWiki, Inselkarten von Bulbapedia) "
        "und für die Wikis auf Französisch, Spanisch, Italienisch, Chinesisch und Japanisch sowie pokemon.com",
    ]),
    ("0.51.0", "12.11.2026", [
        "Shiny-Sperren für alle Spiele (Quelle: Bulbapedia): gibt es ein Pokémon im Spiel gar nicht schillernd, überspringt der "
        "Klick am Pokéball „schillernd“; geht es nur per Tausch oder Verteilung, bleibt es markierbar und der Tooltip sagt es",
        "Generation I kennt keine schillernden Pokémon: dort heißt „schillernd“ immer „erst nach dem Tausch nach Gold, Silber oder Kristall“",
    ]),
    ("0.50.0", "12.11.2026", [
        "Fangchance in Legenden: Arceus mit der echten Formel des Spiels und den eigenen Fangraten von Hisui (etwa Garados 55 statt 45, "
        "Dialga 45 statt 3)",
        "Schalter für die Lage: Level und Alpha, dein Sternrang, Verhalten (frisst, schläft, betäubt …), Wurf in den Rücken, unbemerkt, "
        "fliegt, Himmihbeere und Massenausbruch; der Rechenweg steht im Tooltip jeder Zelle",
        "Hisui-Bälle mit den richtigen Faktoren: Pokéball ×0,75, Zentnerball ×1,75 (unbemerkt ×2), Flügelball ×1,25 (fliegt ×2)",
    ]),
    ("0.49.0", "12.11.2026", [
        "Karten: der interne Fehler (AttributeError) bei Colosseum, XD, HeartGold/SoulSilver, Schwarz/Weiß 1 und 2, X/Y, ORAS und "
        "Strahlender Diamant/Leuchtende Perle ist behoben",
        "Karten: Startzoom je Spiel angepasst (näher heran, bei Feuerrot/Blattgrün, Z-A und Pokopia auch ein anderer Ausschnitt)",
        "Forschungsaufgaben in Legenden: Arceus: Klick auf eine Stufe hakt sie ab (bis dahin erreicht, dezent grün), "
        "die Punkte bis Level 10 stehen darunter; neue Sortierung „Offene Forschung“ in der Liste",
        "Team: die Spalte mit der Typwirkung je Mitglied ist breiter, ohne Markier-Knöpfe; bei „bessere Alternative“ "
        "ein Häkchen hinter dem Stern statt „Tauschen“",
        "Einstellungen: „Verbindung testen“ ist gesperrt, solange der Test läuft",
        "Pokémon-Karten: α 1 px näher am Ball",
    ]),
    ("0.48.9", "12.11.2026", [
        "Fangchance in den übrigen Spielen mit allen Bällen des Spiels: Netz-, Turbo-, Mond-, Schwer- und Ultraball, wo sie beim Pokémon wirken, "
        "dazu Tauch-, Finster-, Flott-, Timer-, Nest-, Wieder-, Köder-, Traum-, Level- und Sympaball mit ihrer Bedingung; Faktoren je Generation",
        "Pokémon-Karten: Stern 1 px weiter links",
    ]),
    ("0.48.8", "12.11.2026", [
        "Verbindungstest: Proben für die echte Fangformel in Legenden: Arceus (Bulbapedia „Catch rate“ und alle Hisui-Bälle, PokéWiki „Fangchance“)",
    ]),
    ("0.48.7", "12.11.2026", [
        "Fangchance in Legenden: Arceus mit allen Hisui-Bällen (Feder-, Flügel-, Düsenball, Schwer-, Zentner-, Tonnenball), "
        "die Schwer-Bälle auch für unbemerkt, der Düsenball für fliegende Pokémon",
    ]),
    ("0.48.6", "12.11.2026", [
        "Schadensrechner: „eine Attacke“/„Übersicht“ wie der gewählte Angreifer, „gegen …“-Zeile mit normalem Abstand",
        "Schadensrechner, Übersicht: Zeilen und Spalten markierbar, alle Prozente farbig von Rot bis Grün",
        "Nach einem Update lädt die Seite sich selbst neu, sobald sie die neue Version bemerkt; CSS und JS tragen die Version in der Adresse",
        "Karte Rot/Blau zeigt nur die Rot/Blau-Karte, Gelb nur die Gelb-Karte (Wechsel des Spiels wechselt die Karte)",
        "Trainer als Gegner auch in Legenden: Arceus (Charaktere aus Hisui im PokéWiki), dazu Proben im Verbindungstest",
    ]),
    ("0.48.5", "12.11.2026", [
        "Schadensrechner: gewählter Angreifer im Hintergrund der Hover-Karte statt grau, „gegen …“ und die übrigen Einstellungen immer in der nächsten Zeile",
    ]),
    ("0.48.4", "12.11.2026", [
        "Verbindungstest: Listen der Shiny-Sperren je Spiel (Bulbapedia, PokéWiki) als Proben, damit der Pokéball „schillernd“ nur dort anbietet, wo es das gibt",
    ]),
    ("0.48.3", "12.11.2026", [
        "Schadensrechner: Knöpfe wieder wie ab 0.43 (Ansicht kräftig hervorgehoben, gewählter Angreifer ruhiger ohne Rahmen); 0.46 hatte das versehentlich wieder umgestellt",
    ]),
    ("0.48.2", "12.11.2026", [
        "Formen zum Ansehen: Formen ohne eigenes Bild bei der Quelle (z. B. Moterpel, das in jeder Form gleich aussieht) erscheinen nicht mehr, der Hinweis auf den nächsten Abgleich kommt nur noch, wenn wirklich noch etwas zu laden ist",
    ]),
    ("0.48.1", "12.11.2026", [
        "Verbindungstest: Inselkarten von MewMaps (Google Drive) mit Größe und die Datenquellen der FrontierNav-Karte für Alola",
    ]),
    ("0.48.0", "12.11.2026", [
        "X/Y bekommt eine Karte: die Regionskarte von Kalos (1032 × 676 Pixel) mit 54 Orten und den Pokémon je Ort, deutsche Ortsnamen (gilt nach dem nächsten Abgleich)",
    ]),
    ("0.47.12", "12.11.2026", [
        "Pokémon-Karten: Bild und Knöpfe 2 Pixel höher; die Knöpfe stehen immer unten am Kartenrand (auch bei höheren Karten legendärer Pokémon); α leuchtet beim Hovern weiß wie die anderen",
    ]),
    ("0.47.11", "12.11.2026", [
        "Pokémon-Karten: Bild und Knöpfe zusammen 3 Pixel tiefer; in Legenden: Arceus stehen Häkchen, Stern und Pokéball auch ohne Alpha-Knopf an derselben Stelle",
    ]),
    ("0.47.10", "12.11.2026", [
        "Pokémon-Karten: Häkchen, Stern und Pokéball reagieren wieder auf ihrer ganzen Fläche (das tiefer gesetzte Bild lag über ihrer oberen Hälfte)",
    ]),
    ("0.47.9", "12.11.2026", [
        "Menü „… ersetzt …“: Hintergrund wie die Hover-Karten, Typ-Schilder nur so breit wie ihr Text",
    ]),
    ("0.47.8", "12.11.2026", [
        "Pokémon-Karten: das Bild sitzt 4 Pixel tiefer als ursprünglich (6 war zu tief)",
    ]),
    ("0.47.7", "12.11.2026", [
        "Favoriten im Team-Reiter: ohne ⇄-Knopf (ins Team oder tauschen geht über das Häkchen), Abstände wie im Pokémon-Reiter",
    ]),
    ("0.47.6", "12.11.2026", [
        "Pokémon-Karten: das Bild sitzt wieder etwas höher (6 statt 8 Pixel tiefer)",
        "Häkchen auch bei vollem Team: ein Klick fragt, wen das Pokémon ersetzt, wie ⇄ bei den Favoriten",
    ]),
    ("0.47.5", "12.11.2026", [
        "Pokémon-Karten: das rote „+“ ist weg, ins Team geht es über das Häkchen; das Häkchen ist nur grün, wenn das Pokémon im Team ist",
    ]),
    ("0.47.4", "12.11.2026", [
        "Favoriten im Team-Reiter: der grüne Haken nimmt genau dieses Pokémon aus dem Team und ist danach aus (vorher traf er einen beliebigen Platz und blieb an)",
    ]),
    ("0.47.3", "12.11.2026", [
        "Pokémon-Karten: das Bild sitzt noch 3 Pixel tiefer (zusammen 8 Pixel)",
    ]),
    ("0.47.2", "12.11.2026", [
        "Verbindungstest: weitere Kartenquellen für X/Y, Sonne/Mond und Ultrasonne/Ultramond (große Fan-Karten von Kalos und Alola, MewMaps, japanische X/Y-Übersicht)",
    ]),
    ("0.47.1", "12.11.2026", [
        "Favoriten im Team-Reiter: Abstand der Reihen und Größe des ⇄-Knopfs wieder wie vor 0.46",
    ]),
    ("0.47.0", "12.11.2026", [
        "Schwert/Schild: jedes Raid-Nest auf den Karten zeigt jetzt, welche Pokémon dort erscheinen, mit Sternen, Galar-Form und Gigadynamax, getrennt nach normalem und seltenem Strahl und, wo es sich unterscheidet, nach Schwert und Schild (Naturzone, Insel der Rüstung, Schneelande; gilt nach dem nächsten Abgleich)",
        "Verbindungstest: Größe der Kartenbilder im PokéWiki und bei Bulbapedia für X/Y, Sonne/Mond, Ultrasonne/Ultramond, ORAS und BDSP, damit die beste Karte gewählt werden kann",
    ]),
    ("0.46.0", "12.11.2026", [
        "Klapp-Pfeile überall gleich: derselbe größere Pfeil in derselben Farbe vor allem, was sich aufklappen lässt (Detailseite, Team, Einstellungen, Karten)",
        "Pokémon-Karten: das Bild sitzt ein paar Pixel tiefer, die Nummer bleibt frei; die Favoriten im Team-Reiter stehen wieder so eng wie die Liste",
        "Forschungsaufgaben: die Stufen stehen in festen Spalten untereinander",
        "Gegen Gegner: ein gewählter Trainer lässt sich mit „✕ entfernen“ direkt abwählen, „Gegner leeren“ ist auch nach der Wahl eines Trainers da; in der Tabelle markiert „Dein Team“ oben links die Spalte deines Teams",
        "Team: die Typen stehen bei „Bessere Alternative“ und „Langfristig mehr Potential“ immer in einer eigenen Zeile; Löschen in der Rückfrage auch im dunklen Modus in Nintendo-Rot",
        "Schadensrechner: die gewählte Einstellung ist ruhiger hervorgehoben",
        "Typen: die Markierungszeichen in den Tabellen sind weg, ein Klick auf Typ oder Zelle hält weiterhin fest",
        "Aufträge: die Erklärung ist eingeklappt, die Tabellen haben senkrechte Linien",
        "Einstellungen: der Speicherplatz steht jetzt in der Sicherung, deren Erklärung ist eingeklappt",
    ]),
    ("0.45.0", "12.11.2026", [
        "Einstellungen: neues Feld „Speicherplatz“ zeigt, was Spieldatenbank, deine Daten mit Sicherungen, Bilder und Kartenkacheln belegen, die Karten aufklappbar nach Quelle und Karte, dazu der freie Platz auf dem Laufwerk. Gezählt wird nur, wenn das Feld aufgeklappt ist",
    ]),
    ("0.44.1", "12.11.2026", [
        "Verbindungstest: Bildkarten des PokéWiki (Kalos, Alola, Hoenn, Einall, Sinnoh mit deutschen Ortsnamen), Kartenbilder von Bulbapedia und Pokémon Database, für die Spiele ohne oder mit nur grober Karte",
    ]),
    ("0.44.0", "12.11.2026", [
        "HeartGold/SoulSilver: große Karten von Johto und Kanto mit allen Häusern und Höhlen, dazu über 400 Trainer mit Level und über 400 Items (HGSS IronMON Map). Beim ersten Öffnen wandelt der Browser das große Bild einmal in Kacheln um (etwa eine Minute), danach lädt die Karte schnell",
        "Schwert/Schild: Karten mit allen 276 Raid-Nestern der Naturzone, der Insel der Rüstung und der Schneelande; die Erweiterungen haben damit erstmals eine eigene Karte",
        "Verbindungstest: Gamer Guides (Untergrund in Strahlender Diamant/Leuchtende Perle, Indigoblaue Scheibe) und Pokédens (Inhalt der Raid-Nester)",
    ]),
    ("0.43.0", "12.11.2026", [
        "Karten: Zoom-Regler und feinere Stufen (auch auf den Einzelkarten), Startausschnitt je Spiel angepasst, schneller durch Bilder nur im sichtbaren Bereich; zu Beginn nur Orte und Schnellreise sichtbar",
        "Karten: Pokémon und Items in den Punkten als Bilder, Namen und häufige Sätze auf Deutsch; „Übersicht mit Bildern“ und „Häufig auf dieser Karte“ auch auf der Gesamtkarte",
        "Karmesin/Purpur und Z-A zeigen wieder Map Genie (die Megakarten von RankedBoost überlagerten sich)",
        "Pokémon: Nummer im Regional-Dex des Spiels, bei mehreren Dexen mit Kürzel (etwa #K12 in X/Y); Sortierung auch nach nationaler Nummer",
        "Trainer als Gegner jetzt auch von Routen, Höhlen und Städten (PokéWiki); Schadensrechner in der Karte „Gegen Gegner“",
        "Team: Haken in den Favoriten setzt ins Team, Favorit entfernen lässt sich rückgängig machen, engere Zeilen",
        "Detailseite: Effort-Level-Diagramm wie die Basiswerte, mit Summe; „Aufträge mit …“ klappbar; Klapppfeile überall vor dem Text",
        "Attacken und Items: Wirkung und Beschreibung wieder markierbar (nur die Zeile); Aufträge: Pokémon sortierbar, Kartensprung als eigene Spalte",
    ]),
    ("0.42.0", "12.11.2026", [
        "Trainer als Gegner: im Reiter Team unter „Gegen Gegner“ die Teams der Arenaleiter, Top Vier, Champs und Rivalen des Spiels (PokéWiki), je Rolle nach Level sortiert, Rückkämpfe auf Wunsch, Suche nach Trainer, Ort oder Pokémon. Ein Klick setzt das Team als Gegner, mit Level und Attacken",
        "Die Bewertung gegen ein Trainerteam rechnet mit dessen echten Attacken, der Schadensrechner mit dessen Level",
        "Karmesin/Purpur: der Reiter Aufträge zeigt die Blaubeer-Missionen der Indigoblauen Scheibe mit BP, nach Solo-, Bonus- und Gruppen-Missionen",
        "RankedBoost auch für Karmesin/Purpur und Legenden: Z-A",
    ]),
    ("0.41.0", "12.11.2026", [
        "Legenden: Z-A hat jetzt auch den Reiter Aufträge: alle Nebenmissionen auf Deutsch (BisaFans, auch die der Mega-Dimension) und die Haupt- und Dimensions-Missionen (PokéWiki), abhakbar und mit der Karte verbunden",
        "Karten für alle übrigen Spiele: HeartGold/SoulSilver (Johto und Kanto), Schwarz/Weiß und Schwarz 2/Weiß 2, X/Y, Omega Rubin/Alpha Saphir, Sonne/Mond, Ultrasonne/Ultramond, Strahlender Diamant/Leuchtende Perle, Colosseum und XD als Regionskarte von Serebii; je Ort ein Punkt mit den Pokémon dort",
        "Die Erweiterungen von Schwert/Schild zeigen die Karte von Galar",
    ]),
    ("0.40.0", "12.11.2026", [
        "Aufträge und Karte hängen zusammen: ein Haken im Reiter Aufträge gilt auch auf der Karte und umgekehrt; 📍 springt vom Auftrag zur Stelle auf der Karte",
        "Auf der Karte von Legenden: Arceus tragen Aufträge und Hauptmissionen jetzt den deutschen Namen und Text von BisaFans (Beschreibung, Aufgabe, Lösung, Belohnung), der englische steht darunter",
        "Neu im Reiter Aufträge: die Hauptmissionen (Mission 1 bis 27 mit Kapitel und Weg, aus der Komplettlösung von BisaFans), abhakbar wie die Nebenaufträge",
        "Aufträge ohne Ort verweisen auf die Karte; die Aufträge 95 bis 122 (Update „Ein neuer Tag in Hisui“) kennt die Karte von Map Genie nicht und sind als „nach dem Spiel“ gekennzeichnet",
        "Karte: doppelte Punkte sind zusammengelegt (gleiche Pflanze mehrfach an einer Stelle, Massenauftreten mit mehreren Pokémon an derselben Stelle sind ein Punkt mit allen Pokémon)",
        "Neue Kartenquelle RankedBoost für Let’s Go und Feuerrot/Blattgrün: je Ort ein Bild an seiner Stelle und ein Punkt mit den Pokémon je Fangart und Level; alles liegt auf dem Server",
    ]),
    ("0.39.0", "12.11.2026", [
        "Schneller: beim Reiterwechsel verschwindet der alte Reiter sofort, oben zeigt ein Balken, dass geladen wird; der Server hält Verbindungen offen und hat die Karten fertig gepackt bereit",
        "Kacheln: fehlende Kacheln (Rand, Meer) merkt sich der Server auch über einen Neustart, und ist eine Karte ganz durchgesehen, fragt er nicht mehr nach. Das lange „Kacheln laden …“ ist damit weg",
        "Detailseite: „Entwicklung“ steht wieder direkt unter „Im Duell gegen Typen“; Typwirkung, Duell, Entwicklung, Forschungsaufgaben, Getragene Items, Fundorte, Attacken und die Wertung lassen sich per Klick auf die Überschrift einklappen",
        "Das Netz bei Effort Levels und Werten ist größer und sieht aus wie das Radar oben, mit Werten an den Ecken; Minzen wählt man über das Wesen",
        "Team: Bewertung, Verbesserungen, Sammlung (auch Bessere Alternative und Potential einzeln) und Gegen Gegner einklappbar, Typen unter dem Namen, Zeilen in „Gegen Gegner“ markierbar, Löschen in Nintendo-Rot, ruhigere Auswahl im Schadensrechner, Favoriten enger",
        "Attacken und Items: Zellen mittig; Wirkung und Beschreibung markieren nur die Zeile, nicht die ganze Spalte",
        "Typen: Zählspalten ohne Farbfläche und in allen Tabellen rechts",
        "Karte: startet eine Stufe näher, Details höher, Ebenen-Gruppen auch in den Einzelkarten einklappbar (alle auf/zu)",
        "Gold/Silber: eigene Karte von DittoBase (Items und Trainer aus Gold/Silber), dazu die Karte von pokemoncompletion",
        "Getragene Items: Namen ohne Wiki-Code",
    ]),
    ("0.38.0", "12.11.2026", [
        "Kristall (auch Gold/Silber): neue Karte von DittoBase, aus den Spieldaten selbst gezeichnet, mit allen Items, versteckten Items, Beerenbäumen, Trainern samt Team und Preisgeld, festen Pokémon und den wilden Pokémon je Gebiet (mit Tageszeit)",
        "Was in Häusern, Höhlen und tieferen Etagen liegt, steht am Eingang auf der Karte, mit dem Weg dorthin im Text",
        "Schwert/Schild und Let’s Go: die Karten von IGN holen jetzt alle Punkte, nicht nur die, die die Seite mitbringt",
        "Bei Punkten anderer Quellen steht die richtige Quelle (pokemoncompletion, IGN, DittoBase) statt immer Map Genie",
        "Verbindungstest: neue Proben für weitere DittoBase-Spiele, die Daten der Let’s-Go-Karte von RankedBoost und die Kacheln von PokéTools",
    ]),
    ("0.37.1", "12.11.2026", [
        "Verbindungstest: eine Auswertung großer Kartenseiten lief quadratisch lange und bremste den ganzen Dienst aus; jetzt in Sekundenbruchteilen",
    ]),
    ("0.37.0", "12.11.2026", [
        "Legenden: Arceus: neuer Reiter „Aufträge“ mit allen Nebenmissionen auf Deutsch (Aufgabe, Ort, Belohnung, Lösung im Tooltip), Suche und Haken für erledigte",
        "Auf der Detailseite stehen die Aufträge, in denen das Pokémon vorkommt",
    ]),
    ("0.36.0", "12.11.2026", [
        "Pokédex-Einträge, Attacken- und Fähigkeitstexte auf Deutsch für das gewählte Spiel, auch für ältere Spiele und Karmesin/Purpur (aus dem PokéWiki)",
        "Fehlt der Text im Spiel, steht dabei, aus welchem Spiel er stammt; bei zwei Editionen stehen beide",
        "Legenden: Arceus: Forschungsaufgaben mit Stufen und doppelt zählenden Aufgaben auf der Detailseite",
    ]),
    ("0.35.4", "12.11.2026", [
        "Verbindungstest: die Anzeige gibt nicht mehr auf, wenn eine Nachfrage beim Dienst ausbleibt",
        "Höchstens sechs Abfragen gleichzeitig und ein zweiter Versuch, wenn die Namensauflösung kurz überlastet ist",
    ]),
    ("0.35.3", "12.11.2026", [
        "Verbindungstest: das Zeitlimit greift jetzt auch bei tröpfelnden Seiten wirklich, und nach zwei Minuten ohne Fortschritt endet der Test trotzdem",
    ]),
    ("0.35.2", "12.11.2026", [
        "Verbindungstest: eine Seite, die nach 60 Sekunden noch tröpfelt, wird mit dem bis dahin Geladenen ausgewertet statt verworfen",
    ]),
    ("0.35.1", "12.11.2026", [
        "Verbindungstest hängt nicht mehr: jede Abfrage gibt nach 20 Sekunden ohne Antwort oder 60 Sekunden insgesamt auf",
    ]),
    ("0.35.0", "12.11.2026", [
        "Verbindungstest fragt verschiedene Server gleichzeitig an (jeden für sich mit Pause) und zeigt, wie weit er ist",
        "Der Test läuft weiter, wenn du den Reiter wechselst; die Einstellungen zeigen danach Stand oder Ergebnis",
        "Einstellungen: Zeitplan oben im Kasten, Quellen mit farbigen Zählern, Kopieren und Herunterladen im Kopf von Protokoll und Test",
    ]),
    ("0.34.0", "12.11.2026", [
        "Fangchance: jede Zelle zeigt im Tooltip den Rechenweg (Fangrate, KP, Ball, Status, Fangwert, Rüttelproben)",
        "Initiative-Liste: jeder Wert zeigt im Tooltip Basis, Level, IV, EV, Wesen, die Formel mit Zahlen und Rückenwind oder Wahlschal",
    ]),
    ("0.33.0", "11.11.2026", [
        "Getragene Items wilder Pokémon jetzt für alle Spiele von Rubin bis Ultrasonne (PokéAPI, je Edition)",
        "Rechenweg als Tooltip: Schadensrechner mit Werten, Grundschaden-Formel und allen Faktoren der Reihe nach",
        "Werte-Diagramm und Effort Levels: Tooltip zeigt die farbigen Anteile, die Summe und die Formel",
    ]),
    ("0.32.0", "11.11.2026", [
        "Schadensrechner Legenden: Arceus: Werte nach Effort Levels statt EVs; Let's Go: mit AVs",
        "Schadensrechner gegen das eigene Team: Items der Verteidiger zählen (Offensivweste, Evolith, Fokusgurt)",
        "Werte-Diagramm auch in Let's Go (IVs und AVs)",
        "Legenden: Z-A: die Abklingzeit fließt in die Attacken-Wertung ein und steht auch in der Attackenliste der Detailseite",
    ]),
    ("0.31.0", "11.11.2026", [
        "Detailseite: Werte-Diagramm für alle Spiele mit IVs und EVs (bis Generation 2 DVs und Stat Exp): Balken und Netz zeigen "
        "live, woraus jeder Wert besteht (Basiswert, Level, IV, EV, Wesen), dazu Ziel-EVs mit Rest bis 510; im Team je Platz gemerkt",
    ]),
    ("0.30.0", "11.11.2026", [
        "Legenden: Z-A: Abklingzeit jeder Attacke (Serebii) in den Attackenlisten, mit Hinweis, wie Initiative sie verkürzt",
        "Pokopia: welche Pokémon es gibt, mit Nummer im Pokédex und ihren Spezialitäten (Serebii); die Liste filtert danach",
        "Schadensrechner auch für Generation 1 und 2 (DVs, Stat Exp, Spezial-Wert, Zufall 217 bis 255)",
        "Schadensrechner: Item und Fähigkeit des Team-Platzes zählen, wo sie ohne Bedingung wirken (Leben-Orb, Wahlband, "
        "Wahlglas, Expertengurt, Typ-Items und Platten, Kraftkoloss, Anpassung, Techniker …), dazu Sonne und Regen; "
        "Fähigkeiten der Gegner wie Schwebe oder Speckschicht",
    ]),
    ("0.29.0", "11.11.2026", [
        "Karten für Schwert/Schild (Galar) und Let’s Go (Kanto) von IGN: Kachelkarte zum Zoomen, bei Galar mit den Orten; "
        "die Kacheln lädt der Server im Hintergrund, danach braucht die Karte kein Netz",
        "Mehrere Kartenquellen je Spiel: jede Quelle liegt in einer eigenen Datei, die Karte zeigt alle zur Auswahl",
        "Pokopia als eigenes Spiel mit der Karte von Map Genie (die PokéAPI führt es noch nicht; die Datenbank baut einmal neu)",
    ]),
    ("0.28.3", "11.11.2026", [
        "Verbindungstest: Kartenseiten von IGN, RankedBoost, DittoBase und PokéTools ganz, IGNs Abfragen für Kartenpunkte "
        "und je eine IGN-Kachel (Vorbereitung für Karten zu Schwert/Schild und Let’s Go)",
    ]),
    ("0.28.2", "11.11.2026", [
        "Verbindungstest: Kachelpfad der Map-Genie-Karten wieder richtig angezeigt; Kartenseiten melden eingebettete Daten "
        "(Next.js, JSON-Blöcke, Marker mit Koordinaten)",
    ]),
    ("0.28.1", "11.11.2026", [
        "Verbindungstest: richtige Adressen für Serebii (Naturzone, Insel der Rüstung, Kronen-Schneelande, Untergrund), "
        "Bulbapedia-Kategorie aller Spielkarten; IGN-Pfade, die es nicht gibt, sind raus",
    ]),
    ("0.28.0", "11.11.2026", [
        "Karten für Kristall, Smaragd und Platin (auch Gold/Silber, Rubin/Saphir, Diamant/Perl): Orte, Pokémon, Items, Trainer "
        "und Sammelobjekte von pokemoncompletion, mit Ebenen, Suche und Abhaken wie bei Map Genie; die Kacheln lädt der "
        "Server im Hintergrund, danach braucht die Karte kein Netz",
        "Verbindungstest: weitere Kartenquellen (IGN, RankedBoost, MewMaps, Poké Atlas, FrontierNav, Ironmon-Karten u. a.)",
    ]),
    ("0.27.3", "11.11.2026", [
        "Map Genie: der Abgleich fragt nur noch die Spiele ab, die es dort gibt (Legenden: Arceus, Karmesin/Purpur, "
        "Legenden: Z-A, Feuerrot/Blattgrün, Rot/Blau/Gelb)",
    ]),
    ("0.27.2", "11.11.2026", [
        "Karten älterer Spiele: der Abgleich fragt Map Genie jetzt auch für Rot/Blau/Gelb bis Ultrasonne/Ultramond "
        "(und SwSh, BDSP, Let’s Go unter weiteren Schreibweisen); Schwester-Editionen zeigen anfangs ihre eigene Karte",
        "Verbindungstest: pokemoncompletion (Gelb, Kristall, Smaragd, Platin: Kartenpunkte als JSON, Karte als Bild und Kacheln)",
    ]),
    ("0.27.1", "11.11.2026", [
        "Langfristig mehr Potential: zählt, was die Endstufe dem Team bringt, nicht der Abstand zur heutigen Stufe; "
        "Kadabra steht damit nie schlechter da als Abra. Mitglieder im Team zeigen ihre Endstufe schon ab +0,5",
        "Eigentyp-Bonus: „Gegen Gegner“ rechnet ihn bei gewählten Attacken ein (ohne ihn zählt eine Attacke ein Drittel weniger, "
        "mit Hinweis); der Schadensrechner nennt ihn",
        "Verbindungstest: Kartenquellen für Schwert/Schild, Strahlender Diamant/Leuchtende Perle und Let’s Go "
        "(Map Genie unter anderen Namen, IGN, Serebii, Bulbapedia-Archiv, pokemoncompletion)",
    ]),
    ("0.27.0", "11.11.2026", [
        "Karten: Kacheln von Karmesin/Purpur und Legenden: Z-A laden wieder (Z-A nennt erst y, dann x; keine Anfragen mehr unter der "
        "kleinsten Zoomstufe, und viele fehlende Randkacheln lassen Map Genie nicht mehr ruhen). Menü und Details mit Hintergrund, "
        "ohne Springen, auch in den Einzelkarten; die Oberfläche fasst bei kurzen Netzfehlern zweimal nach",
        "Effort Levels: Balken und Netz zeigen live, woraus jeder Wert besteht (Basiswert, Level, Effort Levels, Wesen, bis zum Ziel); "
        "Rechnung im Tooltip; das Ziel folgt der Stufe, bis du es eigens setzt",
        "Detailseite: Entwicklungsäste untereinander (Waumpel), größeres α, „⚖ Vergleichen“ und „merken“ nebeneinander",
        "Vergleich: Hover-Karten an der Schnellwahl, sofort neu gezeichnet, lesbare Verteidigungstabelle, „Kurz gesagt“ mit Farben und Typ",
        "Team: Teamsuche einklappbar unter den Effort Levels, Angreifer im Schadensrechner mit Bildern, „zurück“ zur vorigen Gegnerwahl, "
        "Spaltenwahl in „Gegen Gegner“ richtig, Löschen rot umrandet, Potential zeigt auch knappere Entwicklungen (Kadabra → Simsala)",
        "Attacken und Items: Namensspalte markierbar; Typen: dezentere Zählspalten mit Tooltip; Einstellungen neu geordnet; "
        "Champions: Hover-Karten im Kampftagebuch, Anteil als Balken bei den häufigen Gegnern",
    ]),
    ("0.26.0", "11.11.2026", [
        "Legenden: Arceus: Effort Levels im Reiter Team: je Mitglied Stand und Ziel, was dem ganzen Team an Leistungs-Items "
        "fehlt; nicht eingetragene Mitglieder rechnen vorsichtig mit Stufe 0 und sind markiert",
        "Legenden: Arceus: Initiative-Liste mit der Formel des Spiels (Effort Level 0 und 10 statt EVs und DVs); dein Team mit seinen Stufen. "
        "Andere Spiele bleiben, wie sie waren",
    ]),
    ("0.25.0", "11.11.2026", [
        "Legenden: Arceus: Effort Levels auf der Detailseite. Je Wert die Stufe 0 bis 10 und ein Ziel, dazu Wesen und Level; "
        "die Werte rechnen sich mit (jetzt, am Ziel, höchstens), und der Planer sagt, wie viel Leistungssand, -kies, -stein und "
        "-fels bis zum Ziel fehlen. Im Team merkt sich jeder Platz seine Stufen",
    ]),
    ("0.24.0", "11.11.2026", [
        "Karten ganz offline: Der Server holt im Hintergrund alle Kacheln aller Zoomstufen jeder Karte und hebt sie auf; "
        "Orte, Punkte und Texte liegen ohnehin seit dem Abgleich bei ihm. Danach braucht die Karte kein Internet mehr",
        "Eine Datenbank statt zwei Quellen: Map Genie und die Spieldaten sind auf der großen Karte zusammengeführt. Was an derselben "
        "Stelle dasselbe ist (Geisterlicht, Beerenbaum, Erzbrocken, Alpha …), ist ein Punkt mit allen Angaben: Text von Map Genie, "
        "Items aus den Spieldaten, Pokémon im Baum oder Kristallbrocken. Ebenen nach Bedeutung und auf Deutsch, die Herkunft steht "
        "nur noch klein in den Details",
        "Schadensrechner: Favoriten als Gegner (Champions und Reiter Team)",
        "Let’s Go: Fangen ohne Kampf (Beeren, Würfe, Bälle, Wurfkreis), Fang-Kombo (schillernd, selten, perfekte Werte) auf der "
        "Detailseite; Partner-Pikachu und Partner-Evoli zeigen ihre Partner-Techniken und die Geheimen Techniken",
        "Karte: die Anzeige „Kacheln laden“ zählt nicht mehr ins Minus",
    ]),
    ("0.23.0", "11.11.2026", [
        "Karten: Der Server legt einen Vorrat an Kartenkacheln an (im Hintergrund, mit Pause, weite Stufen zuerst); beim Zoomen "
        "bleibt das alte Bild vergrößert stehen, bis die neuen Kacheln da sind, mit Anzeige „Kacheln laden … noch n“; "
        "Nachbarn und die nächste Stufe lädt der Browser still vor. Fehlende Kacheln lassen die Quelle nicht mehr gleich einen Tag ruhen",
        "Karten: robuster bei Karten ohne Grenzen oder mit getrennt angegebener Bildendung (Legenden: Z-A); der Verbindungstest "
        "zeigt je Karte Muster, Zoom, Grenzen und Vorrat",
        "Schadensrechner jetzt im Reiter Team für alle Spiele ab Generation 3: gegen die Gegner aus „Gegen Gegner“, das eigene Team "
        "oder eine eigene Auswahl, mit Level für beide Seiten; „Übersicht“ zeigt jedes Mitglied gegen jeden Gegner mit seiner "
        "stärksten Attacke. Bis Generation 5 zählt ein Volltreffer doppelt",
        "Champions: eigene Gegner im Schadensrechner, größere Bilder, Schadensbalken in eigener Spalte und farbig",
        "Generation 1: Spezial-Wert statt Sp.-Angriff und Sp.-Verteidigung; ältere Spiele zeigen die Basiswerte von damals "
        "(aus den Generations-Mods von Showdown)",
        "Typen: eigener Filter für jede Tabelle (auch die Team-Tabellen); Zählspalten (Schwächen, ×4, Resistenzen, Immunitäten "
        "bzw. stark, schwach, ohne Wirkung) farbig, jetzt auch in der Typtabelle und den Team-Tabellen",
        "Vergleich: Auswahl unter dem Vergleich mit größeren Bildern, „Zum Vergleich gemerkt“ getrennt von den Favoriten, "
        "„alle entfernen“, Verteidigung besser lesbar und mit Tooltips",
        "Team: „Team als Text“ erklärt und über den Favoriten, ⇄ bei Favoriten tauscht ins Team, Sterne nur beim Darüberfahren; "
        "„Langfristig mehr Potential“ zeigt keine Vorstufe mehr, wenn eine spätere Stufe schon gefangen ist",
        "Einstellungen wie im VR-Navigator: Quellen, Verbindungstest und Protokoll aufklappbar im Abgleich, Spieldaten und "
        "Sicherung in einem Kasten",
        "Detailseite wieder zweispaltig; α in der Knopfreihe; breitere Spalten bei Attacken und Items, Statusfarben in den Items",
        "Verbindungstest: neue Proben für Abklingzeiten in Legenden: Z-A und Karten älterer Spiele",
    ]),
    ("0.22.0", "11.11.2026", [
        "Karmesin/Purpur: Tera-Typen zählen in der Team-Bewertung (welche Schwächen die Terakristallisierung nimmt und welche sie bringt)",
        "Neuer Reiter „Raids“ in Karmesin/Purpur: alle Tera-Raids aus den Spieldaten (1 bis 7 Sterne, Paldea, Kitakami, "
        "Blaubeer-Akademie, Events) mit Tera-Typ, Attacken, Konter und Gefahr aus dem eigenen Team; auch auf der Detailseite",
        "Colosseum und XD: Crypto-Pokémon auf der Detailseite (Trainer, Orte, Level, Attacken, Läuterung)",
        "Team: Form je Platz tauschen, etwa Mega-Entwicklung für den Kampf (Detailseite eines Mitglieds, „Platz … als“)",
        "Champions: Schadensrechner in der Kampfansicht (gewählte Attacke gegen die häufigsten Gegner oder das eigene Team, "
        "Level 50, Fläche, Volltreffer, Tera, Investition der Gegner)",
        "Champions: Kampftagebuch mit Ergebnis, Gegnern und Notiz, Bilanz und häufigsten Gegnern; steckt in der Sicherung",
    ]),
    ("0.21.0", "11.11.2026", [
        "Champions: „Häufige Gegner“ in der Kampfansicht aus der Nutzungsstatistik von Smogon (monatlich beim Abgleich): Anteil, "
        "Attacken, Items, Fähigkeit und Tera-Typen, dazu wer im Team gefährdet ist und wer antwortet; „Top 6 als Gegner“ für den Team-Reiter",
        "Karmesin/Purpur: Tera-Typ je Team-Platz auf der Detailseite, mit der Typwirkung nach der Terakristallisierung",
        "Generation 1 und 2 sowie Let’s Go ohne Fähigkeiten; bis Generation 3 gilt physisch oder speziell nach dem Typ der Attacke "
        "(auch in der Wertung)",
        "Let’s Go: Hinweis zur eigenen Fangformel (Beeren, Wurfkreis, Fangkombo)",
    ]),
    ("0.20.0", "11.11.2026", [
        "Abgleich parallel: Quellen an verschiedenen Servern laufen gleichzeitig (Showdown, PKHeX, PokéWiki, Altissimo …, danach "
        "Bilder, Kartenkacheln, Map Genie und große Item-Bilder); die Pause je Server gilt weiter für alle zusammen",
        "Detailseite mit festem Raster aus drei Spalten: Stammdaten, Typwirkung, Entwicklung und Fang; die Fundorte folgen direkt darunter",
        "Vergleich: „Zum Vergleich merken“ auf der Detailseite, Schnellwahl aus Gemerkten und Favoriten, Artworks, großes Netz wie auf der "
        "Hover-Karte, „Kurz gesagt“ (wer schneller ist, wer wen härter trifft) und mehr Tooltips",
        "Team: „Langfristig mehr Potential“ nimmt die weiteste Stufe, auch aus dem Team (Kadabra statt Abra); Sterne an Vorschlägen und "
        "Team-Karten; „Team als Text“ erklärt, weiter unten und mit „Team kopieren“ im Kopf",
        "Typen: Filter nach Typen, Kombinationen als Verteidiger oder Angreifer, Spalten markierbar; „Mein Team“ ohne Kombinationen und mit "
        "Hinweis auf Mitglieder, die es im Spiel nicht gibt",
        "Spalten markieren über ein Spaltensymbol vor dem Titel, jetzt auch bei Beschreibungen",
        "Pokémon-Karten: Knöpfe ohne Rahmen, leuchten beim Hovern; α steht rechts neben dem Pokéball",
        "Feste Tabellenköpfe gleiten so schnell wie die Kopfzeile",
        "Große Item-Bilder auch für Namen mit Bindestrich oder Apostroph (Königsblatt, Selfe-Kralle, Doppelrettich …)",
        "„Zu erledigen“ sagt, dass der neueste Stand der Hauptspiele verglichen wird, nicht ein einzelnes Spiel",
        "Champions: Kampfansicht erklärt Doppelkampf, Rollen und Tempo; beim Wechsel in ein anderes Spiel geht es zur Karte",
    ]),
    ("0.19.1", "11.11.2026", [
        "Karten von Map Genie laden wieder ganz: Kacheln außerhalb der Karte werden nicht mehr angefragt (Map Genie "
        "antwortete dort mit 403, und der Pokédex ließ die Quelle daraufhin einen Tag ruhen); fehlen Kacheln, sagt die Karte warum",
        "Beschreibungen auf der Karte gegliedert (Absätze, Listen, Links zu anderen Orten), Begriffe deutsch; „erledigt“ statt „gefunden“; "
        "die eigenen Punkte heißen „Aus dem Pokédex“ und erklären sich per Tooltip",
    ]),
    ("0.19.0", "11.11.2026", [
        "Champions: Reiter „Kampf“ statt „Karte“, „im Kader“ statt gefangen, ohne Schillernd und Fangchance",
        "Doppelkampf-Bewertung (Reiter Kampf): Rollen wie Schutz, Tempo-Kontrolle, Störer, Umlenken und Unterstützung mit "
        "Vorschlägen, wer sie lernen kann; Flächenattacken und ob sie den Partner treffen; Rat zu Rückenwind oder Bizarroraum",
    ]),
    ("0.18.0", "11.11.2026", [
        "Team als Showdown-Text: übernehmen (auch PokePaste, deutsche Namen gehen ebenfalls) und weitergeben, mit Item, "
        "Fähigkeit, Wesen, EVs, IVs und Tera-Typ; die Plätze zeigen Item, Fähigkeit und Wesen",
        "Initiative-Liste: alle Pokémon des Spiels nach Initiative (minimal, neutral, maximal, mit Wesen), Level 50 oder 100, "
        "mit Rückenwind und Wahlschal; dein Team steht mit seinem eigenen Wert dazwischen",
    ]),
    ("0.17.0", "11.11.2026", [
        "Große Karte: Legenden: Arceus zeigt ganz Hisui mit den eigenen Spawnpunkten und Symbolen (an Geisterlichtern "
        "und Icognito ausgerichtet); „Gehe zu“ für Gebiete, Suche nach Ort, Symbol oder Pokémon mit Trefferliste, ein Klick zoomt hin",
        "Vergleich zweier Pokémon nebeneinander: Werte mit Unterschied, Typwirkung, Fähigkeiten, Attacken (Detailseite → Vergleichen)",
        "Typen: alle 171 Typkombinationen als Verteidiger, sortierbar nach Schwächen und Resistenzen, Filter auf einen Typ",
    ]),
    ("0.16.0", "11.11.2026", [
        "Karten von Map Genie für jedes Spiel, das es dort gibt: Orte, Sammelobjekte und Materialien als Ebenen, "
        "Suche, Kacheln lädt der Server beim ersten Ansehen (Karte → Map Genie)",
        "Kartensymbole als gefunden markieren (Rechtsklick oder ✓ in den Details), Zähler je Ebene, „gefundene ausblenden“",
        "Erweiterungen (Die Insel der Rüstung, Die Schneelande der Krone, Die türkisblaue Maske, Die Indigoblaue Scheibe) "
        "zeigen die Lernliste ihres Hauptspiels mit den Lehrer-Attacken und TMs der Erweiterung",
        "Verbindungstest: Map Genie je Spiel, pokemoncompletion für ältere Spiele",
    ]),
    ("0.15.0", "11.11.2026", [
        "Gebiete für alle Spiele: Ort wählen, alle Pokémon dort als Bilder mit Methode, Level, Anteil und Edition; "
        "Gefangene blass, auf Wunsch nur die fehlenden (Karte → Gebiete)",
        "Strahlender Diamant/Leuchtende Perle: Fundorte aus den Spieldaten (PKHeX)",
        "Ortsnamen ohne doppelten Ort („Dunkelhöhle (Viola City Eingang)“)",
    ]),
    ("0.14.0", "11.11.2026", [
        "Legenden: Z-A und Mega-Dimension: eigene Lernlisten (Level und TMs) aus den Spieldaten (PKHeX)",
        "Detailseite: „Formen zum Ansehen“ für Pokémon mit Formen ohne eigene Werte (Burmy, Vivillon, Icognito …)",
        "Verbindungstest: mögliche Kartenquellen für Karmesin/Purpur und Legenden: Z-A",
    ]),
    ("0.13.0", "11.11.2026", [
        "Karte: Schnellreise und Lager (PLA Companion), Filter für Tageszeit und Wetter, Ebenen in Gruppen; "
        "Ziehen geht auch über Bildern und Symbolen, die Bilder der Übersicht ohne dunklen Hintergrund",
        "Pokémon: α über dem Pokéball markiert ein Pokémon als Alpha gefangen (nur, wo es Alphas gibt)",
        "Team: „Langfristig mehr Potential“ zeigt je Endstufe nur die weiteste gefangene Form, nichts schon Vorgeschlagenes",
        "Attacken und Items: Tabellenkopf bleibt beim Scrollen stehen; Items mit Linien und markierbaren Spalten, "
        "Herstellen mit Zutaten untereinander und farbigen Orten",
        "Typen: im Angriff je Mitglied ist ×2 grün und ½ rot (aus Sicht des Mitglieds)",
        "Bilder: mehr Item-Bilder je Lauf, Ersatz aus anderen Ordnern; getragene Items finden ihr Bild im Spiel",
    ]),
    ("0.12.0", "10.11.2026", [
        "Karte: Übersicht mit Pokémon-Bildern (je größer, desto wahrscheinlicher) und Vergleich der Gebiete je Pokémon",
        "Karte: Kristallbrocken, Raum-Zeit-Verzerrungen, Massenauftreten, Pokémon in Bäumen, feste Alphas, Items am Boden "
        "und die Items der Grabstellen (PokéWiki); Ebenen „alle“ und „keine“; die Wahl eines Pokémon geht schneller",
        "Pokéball: dritter Klick markiert das Pokémon als schillernd gefangen",
        "Typen: Filter „Mein Team“ mit Verteidigung und Angriff je Mitglied; Attacken: Filter „Team-Attacken“, "
        "Spalten lassen sich markieren, der Name markiert nur die Zeile",
        "Items: große Bilder, Spalten für KP, AP, EP und Statusprobleme, Fangfaktor der Bälle, Preise farbig",
        "Detailseite: Gebiete farbig, Fangchance von Rot über Gelb nach Grün; Einstellungen kompakter, Zeiten deutsch",
    ]),
    ("0.11.0", "10.11.2026", [
        "Fundorte aus den Spieldaten auch für Karmesin/Purpur (mit beiden Erweiterungen), Legenden: Z-A (mit Alpha) "
        "und Mega-Dimension, dazu Filter „Gebiet“ für diese Spiele",
        "Fundorte: Spalten nur, wo es Daten gibt (Stellen, Tageszeit, Wetter, Alpha)",
        "Einstellungen: Lesezeichen „Seite untersuchen“ liest Seiten, deren Karten erst im Browser laden (etwa das PokéWiki), als Datei",
        "Verbindungstest: Karten von GamerGuides und Pokébip zum Vergleich",
    ]),
    ("0.10.1", "10.11.2026", [
        "Karte: Geisterlichter und Gedichte heißen jetzt wie im Spiel",
        "Verbindungstest: mögliche Quellen für bessere Item-Bilder (Serebii, PokéWiki) sowie Lager und Schnellreise "
        "(Serebii-Karte, PokéWiki) mit Probe-Seiten",
    ]),
    ("0.10.0", "10.11.2026", [
        "Karte: Jubeldorf mit eigenem Kartenbild, Irrlichtern und Icognito",
        "Karte: Aprikoko- und Beerenbäume, Erzbrocken, Laub- und Heuhaufen, Kisten, Irrlichter, Icognito, alte Verse und "
        "Grabstellen als Symbole, jede Art einzeln ein- und ausblendbar, mit den Items und ihrem Anteil",
        "Items: Legenden: Arceus, Karmesin/Purpur, Legenden: Z-A, Strahlender Diamant/Leuchtende Perle und die Erweiterungen "
        "von Schwert/Schild mit eigener Item-Liste (deutsche Namen aus den Spieltexten)",
        "Items in Legenden: Arceus: „Herstellen“ zeigt die Rezepte mit Zutaten, Zutaten zeigen, wo sie zu finden sind",
    ]),
    ("0.9.1", "10.11.2026", [
        "Pokémon-Liste: wieder vier Spalten, Symbole mittig, Pokéball beim Aktivieren gleich groß",
        "Sammlung übertragen: ⇄ auf der unteren Kartenlinie, Ziel wie die Spielauswahl, neu „Freilassen“ zum Aufräumen",
        "Detailseite: „Deine Auswahl“ und „Vorschlag“ gleich aufgebaut und auf gleicher Höhe",
        "Team: Hinweis bei gewählten Attacken, die es im Spiel für dieses Pokémon nicht gibt",
        "Attacken: Zeilen und Spalten markieren wie in den anderen Tabellen, Filter „bis/nur Gen …“",
        "Items: Anzahl steht in der Leiste, nichts springt mehr",
        "Abgleich: PokéAPI-Dateien werden zwischengespeichert, Nachläufe ohne neuen Stand sind deutlich schneller",
    ]),
    ("0.9.0", "10.11.2026", [
        "PokéWiki-Leser: Stärke, Genauigkeit und AP der Attacken in Legenden: Arceus mit Kraft- und Tempostil (unter der Stärke)",
        "Detailseite: getragene Items wilder Pokémon in Legenden: Arceus, mit Anteil und „Elite“",
        "Pokémon HOME in der Spielauswahl: eigene Sammlung mit allen Pokémon",
        "Sammlung übertragen: bei „nur aus deiner Sammlung“ mit ⇄ auswählen und nach HOME oder in ein anderes Spiel übertragen",
        "Verbindungstest prüft den gebündelten Abruf aus dem PokéWiki",
    ]),
    ("0.8.2", "10.11.2026", [
        "Liste: Nummer oben links, Netz mit allen Zahlen, Häkchen, Stern, Pokéball und + an festen Plätzen, Pokéball größer, kein Rand beim Hovern; Typen nebeneinander",
        "Detailseite: Netz-Hinweis als Tabelle mit Balken, Fangchance farbig, Fundort-Art farbig (frei grün, Verzerrung violett, Massenauftreten blau …)",
        "PokéWiki-Links ohne Pfeil: der Name selbst ist der Link, unterstrichen beim Hovern",
        "Attacken-Tabellen bündig und zentriert, Level und Beherrschung in zwei Zeilen, Status-Attacken mit denselben Spalten; Statuswörter wie „paralysiert“ farbig",
        "Artwork: beim Zurückschalten kein altes Bild mehr",
        "Team: „Gegen Gegner“ nur mit farbiger Schrift; eigene Rückfragen statt Browser-Dialogen; Pin und Tauschen mit mehr Abstand",
        "Items: große Bilder, Preis an zweiter Stelle, alle Einträge ohne Grenze",
    ]),
    ("0.8.1", "10.11.2026", [
        "Dunkle Ansicht: Hover-Karte und Hinweise wieder wie vor 0.7.1; nichts ist dunkler als die Team-Plätze, Festhalten macht nichts heller",
        "Liste: größere Bilder und Netze; Stern, Pokéball und Team-Häkchen stehen genau dort, wo die Knöpfe sind, und sind größer",
        "Hover-Karte: Angriff (mit den eigenen Typen), Verteidigung und „gut einzusetzen gegen“ statt doppelter Listen",
        "Detailseite: Fangchance sortierbar und mit Paralyse, Gift und Verbrennung; „Alle entfernen“ für die eigene Attacken-Auswahl",
        "Sortieren überall: Text erst A–Z, Zahlen erst absteigend, dann umgekehrt, beim dritten Klick wie am Anfang",
        "Artworks: alte Ersatzbilder aus dem Browser-Speicher werden ersetzt",
        "Team: „aus deiner Sammlung“ statt „Gefangene“, Verbesserungen untereinander mit der zu ersetzenden Attacke fett, Gegner beim Ziehen mit Zielrahmen",
        "Attacken: Beschreibung erscheint am Namen, nicht mehr bei der Klasse",
    ]),
    ("0.8.0", "10.11.2026", [
        "Items: Bilder (nach dem nächsten Abgleich), Spalte „Art“ mit Filter, sortierbare Spalten, gemerkte Tasche",
        "Items je Tasche: Medizin und Bälle mit Wirkung (etwa „KP +20“, „Fangfaktor ×1,5“), Maschinen mit Attacke, Typ, Stärke und AP",
        "Unfertige Einträge mit Platzhaltern wie [VAR] sind ausgeblendet und nur auf Wunsch zu sehen",
        "Attacken: Kurz-Info jetzt für alle Status-Attacken (147 gepflegte Texte, etwa für Schutzschild, Tarnsteine, Delegator)",
        "Einstellungen: Spieldaten als ZIP herunterladen (Datenbank, Protokoll, Übersicht fehlender Bilder)",
        "„Zu erledigen“: Auftrag für einen KI-Chat kopieren, Antwort einlesen mit Vorschau, Liste als CSV",
        "Karte: Pokémon-Auswahl mit Bildern und Suche",
    ]),
    ("0.7.1", "10.11.2026", [
        "Fehler behoben: Ovale an den Pin-Nadeln und in der Typtabelle, verschobene Spalte beim Festhalten",
        "Liste: Marken auf der Bildecke statt hinter dem Namen, richtiger Pokéball, Knöpfe unter dem Bild",
        "Hover-Karte breiter und dunkler; Schwächen und Duelle als Zeilen je Multiplikator; „im Vorteil“ und „im Nachteil“ "
        "statt „stark“ und „schwer“, mit ↑ austeilen und ↓ einstecken",
        "Dunkle Ansicht: Auswahl, Verbesserungen und Hinweise dunkler abgesetzt statt heller",
        "Detailseite: Verteidigung, Duell, Entwicklung und Fangchance als eigene Karten; Fangchance offen, solange nicht gefangen; "
        "eigene Attacken-Auswahl nach Spalten sortierbar; schillernd als Artwork (nach dem nächsten Abgleich)",
        "Team: Typwirkung je Mitglied und „Gegen Gegner“ mit Linien, Fadenkreuz und Festhalten; Gegner per Ziehen umsortieren",
        "Attacken: Kurz-Info zur Wirkung (etwa „Angriff −1 (Gegner)“), Beschreibung beim Hovern, feste Spaltenbreiten; "
        "keine Texte „kann nicht eingesetzt werden“ mehr, wenn es einen älteren Text gibt",
        "Typtabelle größer; Karte lädt nur den sichtbaren Ausschnitt, Zoom-Knöpfe auf der Karte",
        "Nach einem Update mit neuen Tabellen startet der Abgleich von selbst",
    ]),
    ("0.7.0", "10.11.2026", [
        "Attacken: bewährte Sets aus Pokémon Showdown (Random Battle) für die Generation des Spiels, mit Rolle und "
        "Fähigkeit; „Übernehmen“ setzt die vier stärksten lernbaren als eigene Auswahl",
        "Attacken: Marken für Lehrer-Attacken und Beherrschung (Legenden: Arceus) hinter dem Namen",
    ]),
    ("0.6.1", "10.11.2026", [
        "Neuer Reiter „Items“: alle Items des Spiels mit Tasche, Beschreibung und Preis, mit Suche",
        "Detailseite: „Mehr Details“ zum Aufklappen mit Fangchance je Ball (volle KP, 1 KP, schlafend), Geschlecht, "
        "Wachstum, Ei-Gruppen und EV-Ausbeute, je nach Spiel",
        "Detailseite: schillerndes und animiertes Sprite zum Umschalten, Ruf zum Anhören (lädt der Abgleich mit den Bildern)",
        "Attacken: TM-Nummer des Spiels statt nur „TM“",
    ]),
    ("0.6.0", "09.11.2026", [
        "Neuer Reiter „Karte“ für Legenden: Arceus: alle Spawnpunkte je Gebiet zum Ziehen und Zoomen, Alpha rot, "
        "beim Hovern wer dort erscheint, beim Klick mit Anteil, Tageszeit und Wetter",
        "Fundorte mit Tageszeit und Wetter (aus den Spawn-Tabellen) und Link „Karte“, der die Spawnpunkte des Pokémon hervorhebt",
        "Feste Begegnungen (Geschenke, Legendäre, einmalige Pokémon) als eigene Zeilen in den Fundorten",
        "Abgleich lädt die Kartenbilder einmal und hält sie im Datenordner",
    ]),
    ("0.5.1", "09.11.2026", [
        "Verbindungstest prüft weitere Quellen: feste Begegnungen (Geschenke, Legendäre) und Raids aus PKHeX, "
        "Werte je Form in Legenden: Arceus, schillernde und animierte Sprites, Rufe, Showdown-Stufen und Random-Battle-Sets",
        "Verbindungstest zeigt, was die Datenbank schon hat, aber noch nicht nutzt (TM, Wesen, Ei-Gruppen, Fangraten, Beeren)",
        "Abgleich holt TM-Listen, Wesen, Ei-Gruppen und Beeren auch ohne Dateiliste von GitHub",
    ]),
    ("0.5.0", "09.11.2026", [
        "Fundorte in Legenden: Arceus aus den Spieldaten (PKHeX): je Gebiet die Stellen mit Level, Alpha-Level und Art "
        "(frei, Raum-Zeit-Verzerrung, Baum oder Erzbrocken, Massenauftreten)",
        "Filter „Gebiet“ in der Liste und bei der Teamsuche: nur Pokémon, die dort frei vorkommen",
        "PKHeX als neue Quelle im Abgleich und unter „Quellen und Lizenzen“",
    ]),
    ("0.4.2", "09.11.2026", [
        "Verbindungstest prüft auch mögliche neue Quellen: Items (PokéAPI, Showdown, PKHeX), Fundorte aus den Spieldaten "
        "(PKHeX für Legenden: Arceus, Karmesin/Purpur, Legenden: Z-A), Wikis (PokéWiki, Bulbapedia, Serebii, Pokémon Database), "
        "Karten (Map Genie) und Kampfdaten (Smogon)",
        "Probe-Seiten der Quellen zum Herunterladen, damit sich Leser für sie bauen lassen",
    ]),
    ("0.4.1", "09.11.2026", [
        "Hover-Karte mit eigenem, getöntem Hintergrund und kräftigerem Rahmen, damit sie sich von den Karten abhebt",
    ]),
    ("0.4.0", "09.11.2026", [
        "Kopfzeile und Team-Leiste gleiten beim Scrollen sanft weg und kommen beim Hochscrollen zurück",
        "Gefangen (Pokéball) je Spiel: Empfehlungen daraus im Team, Filter „nur Gefangene“ oder „nur Favoriten“, Teamsuche nur aus Gefangenen",
        "„Im Duell gegen Typen“ auf Hover-Karte und Detailseite: klar stark, stark, schwer, mit der Rechnung beim Hovern",
        "Marken (im Team, gefangen, Favorit) direkt hinter dem Namen; Knöpfe zum Setzen beim Hovern auf dem Bild",
        "Filter: „bis“ oder „nur“ Generation, „stark gegen“ wahlweise nur klar",
        "Deine Attacken als feste Liste mit vier Zeilen, Auswahl in der Tabelle hinterlegt, Status-Attacken offen mit Wirkung",
        "Team: Sortierung bleibt sichtbar, Abweichungen in Verbesserungen und Teamsuche hinterlegt, volles Team fragt nach dem Platz",
        "Ziehen aus der Suche ins Team und auf Favoriten oder Gefangene; Gegner mit rotem Rahmen und Namen; Vorteil, Nachteil, ausgeglichen",
        "Attacken mit Farben für die Werte, Hinweise zu Vorrang und Kontakt; PokéWiki-Links an Attacken, Fähigkeiten und Orten",
        "Ansicht per rundem Knopf (System, Hell, Dunkel), Version rechts daneben, Stand des letzten Abgleichs in der Kopfzeile",
        "Spielauswahl nach Generationen gruppiert; Versionen schließen per Klick daneben",
        "Einstellungen: Sicherung herunterladen und wieder einlesen, Kopieren erst, wenn es etwas gibt",
    ]),
    ("0.3.0", "09.11.2026", [
        "Nintendo-Rot, dezentere Linien; Klick auf den Titel lädt alles neu",
        "Netzdiagramm mit Speichen und Ringen; außen = Höchstwert aller Pokémon, an den Ecken eine Skala von 0 bis 10",
        "Team: dasselbe Pokémon darf mehrfach hinein, Plätze per Drag & Drop umsortieren, Sortieren nach Werten",
        "Gespeicherte Teams ändern sich erst mit „Speichern“; bis dahin „Verwerfen“ möglich",
        "Favoriten je Spiel (☆): Klick auf einen leeren Platz oder ⇄ tauscht schnell ein",
        "Hinweis, wenn Team-Mitglieder nicht zum gewählten Spiel passen",
        "Hover-Karten auch im Team, in der Team-Leiste, bei Verbesserungen und Gegnern",
        "Filter „stark gegen Typ“; ausgeschlossene Typen rot umrandet und durchgestrichen; Festgesetzte grün",
        "Attacken: Reihenfolge per Ziehen, Standard-Attacken wie im Spiel, beigebrachte Attacken (TM, Lehrer) hinzufügen",
        "„Zurück“ führt dorthin, woher du kamst; Tabellen: dritter Klick stellt die ursprüngliche Reihenfolge her",
        "Typtabelle: Zeile und Spalte per Klick festhalten, Hinweise mit Typ-Bubbles",
        "Protokoll und Verbindungstest kopieren oder herunterladen; eigene Daten als JSON herunterladen",
    ]),
    ("0.2.1", "09.11.2026", [
        "Version in der Kopfzeile; nach einem Update erscheint einmal ein Hinweis, was neu ist",
    ]),
    ("0.2.0", "09.11.2026", [
        "Liste: Hover-Karte mit Artwork, Netzdiagramm und Schwächen, Typ-Filter als Bubbles (und/oder, ausschließen), "
        "Zurücksetzen, Nachladen beim Scrollen, Links lassen sich in neuem Tab öffnen",
        "Team-Leiste unten in jedem Reiter mit Drag & Drop und „+“ auf jeder Karte",
        "Teams je Spiel speichern sich selbst, mit Level und vier Attacken je Mitglied und Verbesserungsvorschlägen",
        "Detailseite: Spielwahl, Level ohne Neuladen, eigene Attacken-Auswahl, mehr Hover-Infos",
        "Team-Ansicht: alle Filter, Gegner-Team mit bis zu sechs Pokémon",
        "Attacken: alle Attacken je Spiel inklusive Status, mehr Filter, sortierbare Spalten",
        "Typtabelle: lesbare Kopfzeile, Linien, Legende, Hervorhebung von Zeile und Spalte",
        "Offizielle Artworks in 475 × 475 zusätzlich zu den Sprites",
    ]),
    ("0.1.0", "09.11.2026", [
        "Erste Version als Dienst: Abgleich mit PokéAPI und Showdown, Liste, Detailseite, Team-Planer, Typtabelle",
    ]),
]

# Das Tool gibt sich immer als es selbst zu erkennen. Antwortet eine Quelle mit einer Sperre
# (403, 429) oder einer Prüfseite, hört es auf, statt sich zu tarnen.
USER_AGENT = f"pokedex/{VERSION} (privates Nachschlage-Tool)"
BLOCKED = (403, 429)
MAX_BODY = 40 << 20      # größte Antwort: pokemon_moves.csv hat gut 10 MB


NAT64 = ipaddress.ip_network("64:ff9b::/96")         # IPv4-Adresse in den letzten 32 Bit (RFC 6052)


def public_ip(ip):
    """Ob eine Adresse im öffentlichen Internet liegt. Nicht öffentlich: privat, lokal, reserviert, Multicast; bei IPv6
    auch, wenn eine nicht öffentliche IPv4-Adresse darin steckt (::ffff:a.b.c.d und NAT64). Seit 0.59.0 eigene Funktion:
    `is_global` allein lässt Multicast und NAT64 durch und behandelt ::ffff: je nach Python-Version anders."""
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            return public_ip(ip.ipv4_mapped)
        if ip in NAT64:
            return public_ip(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return ip.is_global and not ip.is_multicast


def blocked_target(url):
    """Grund, warum das Tool eine Adresse nicht abruft, sonst "". Abgerufen wird nur das
    öffentliche Internet, damit nie Geräte im Heimnetz angesprochen werden."""
    p = urllib.parse.urlsplit(str(url or ""))
    if p.scheme not in ("http", "https"):
        return "nur http und https"
    if p.username or p.password:
        return "Adresse mit Zugangsdaten"
    try:
        port = p.port or (443 if p.scheme == "https" else 80)
        infos = socket.getaddrinfo(p.hostname or "", port, proto=socket.IPPROTO_TCP)
    except (OSError, ValueError, UnicodeError):
        return ""
    for info in infos:
        try:
            ip = ipaddress.ip_address(str(info[4][0]).split("%")[0])
        except ValueError:
            continue
        if not public_ip(ip):
            return "Adresse nicht öffentlich"
    return ""


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Weiterleitungen nur ins öffentliche Internet."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        why = blocked_target(newurl)
        if why:
            raise urllib.error.URLError(f"Weiterleitung abgelehnt: {why}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_SafeRedirect)


class FetchError(Exception):
    def __init__(self, url, status, detail=""):
        super().__init__(f"{status} bei {url} {detail}".strip())
        self.url, self.status = url, status


def _inflate(raw, wbits):
    d = zlib.decompressobj(wbits)
    out = d.decompress(raw, MAX_BODY + 1)
    if len(out) > MAX_BODY:
        raise ValueError("Antwort zu groß")
    return out


def _decode(raw, enc):
    if enc == "gzip":
        return _inflate(raw, 16 + zlib.MAX_WBITS)
    if enc == "deflate":
        try:
            return _inflate(raw, zlib.MAX_WBITS)
        except zlib.error:
            return _inflate(raw, -zlib.MAX_WBITS)
    return raw


def _read(resp, deadline):
    """Antwort in Stücken lesen; bricht ab, wenn sie zu groß wird oder die Gesamtzeit überschreitet (timeout gilt
    nur je Lesevorgang: ein Server, der tröpfchenweise sendet, hielt die Abfrage sonst beliebig lange fest).
    Gibt (Bytes, vollständig) zurück: nach Ablauf der Zeit das, was bis dahin kam."""
    parts, n = [], 0
    # read1: kommt zurück, sobald etwas da ist; read(n) wartet, bis n Bytes beisammen sind (tröpfelt es, ewig)
    rd = getattr(resp, "read1", None) or resp.read
    while True:
        chunk = rd(1 << 16)
        if not chunk:
            return b"".join(parts), True
        parts.append(chunk)
        n += len(chunk)
        if n > MAX_BODY:
            raise ValueError("Antwort zu groß")
        if deadline and time.monotonic() > deadline:
            return b"".join(parts), False


def request(url, timeout=40, encoding="gzip, deflate", headers=None, raw=False, limit=None, data=None):
    """HTTP GET ohne Ausnahme: liefert Status, Text (mit raw die Bytes unter „body“) und Kopfdaten
    für den Verbindungstest. limit: Gesamtzeit in Sekunden (Vorgabe: keine, nur timeout je Lesevorgang).
    data: Objekt, das als JSON per POST geht (für GraphQL-Abfragen, die nur lesen)."""
    deadline = time.monotonic() + limit if limit else None
    head = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json,text/plain;q=0.9,*/*;q=0.8",
        "Accept-Language": "de-DE,de;q=0.9,en;q=0.7",
        "Accept-Encoding": encoding,
        **({"Content-Type": "application/json"} if data is not None else {}),
        **(headers or {}),
    }
    payload = json.dumps(data).encode("utf-8") if data is not None else None
    out = {"url": url, "status": 0, "text": "", "enc": "", "server": "", "error": blocked_target(url)}
    if out["error"]:
        return out
    try:
        try:
            resp = _opener.open(urllib.request.Request(url, data=payload, headers=head), timeout=timeout)
        except urllib.error.HTTPError as e:
            resp = e                      # Fehlerseiten haben auch einen Inhalt
        with resp:
            body, whole = _read(resp, deadline)
            if not whole:
                out["teil"] = True            # Zeit abgelaufen: nur der Anfang
            out["status"] = getattr(resp, "status", None) or resp.getcode()
            out["enc"] = (resp.headers.get("Content-Encoding") or "").lower()
            out["server"] = resp.headers.get("Server") or ""
            if out["enc"] not in ("", "identity", "gzip", "deflate") and encoding != "identity":
                return request(url, timeout, "identity", headers, raw, max(1, deadline - time.monotonic()) if deadline else None, data)
            try:
                data = _decode(body, out["enc"])
            except Exception:
                if whole:
                    raise
                data = zlib.decompressobj(16 + zlib.MAX_WBITS if out["enc"] == "gzip" else zlib.MAX_WBITS).decompress(body) if out["enc"] in ("gzip", "deflate") else body
            if raw:
                out["body"] = data
            else:
                out["text"] = data.decode(resp.headers.get_content_charset() or "utf-8", errors="replace")
    except Exception as e:                # Zeitüberschreitung, DNS, TLS
        out["error"] = str(e)[:160]
    return out


def fetch(url, timeout=40, headers=None, raw=False, data=None):
    """HTTP GET (mit data: POST als JSON), gibt Text zurück, mit raw die Bytes. Wirft FetchError mit Statuscode."""
    r = request(url, timeout, headers=headers, raw=raw, data=data)
    if r["error"]:
        raise FetchError(url, 0, r["error"])
    if r["status"] >= 400:
        raise FetchError(url, r["status"])
    return r.get("body", b"") if raw else r["text"]


def challenge(text):
    """Prüfseite statt Inhalt (Cloudflare „Just a moment…“), sonst ""."""
    t = str(text or "")[:200_000]
    if "cf_chl_opt" in t or "<title>Just a moment" in t:
        return "Prüfseite von Cloudflare"
    return ""
