# Benachrichtigungen über ntfy

Der Pokédex meldet Störungen an einen eigenen [ntfy](https://ntfy.sh)-Server, das Handy holt sie dort mit der ntfy-App ab. Es ist kein Port nach
außen nötig. Ein ntfy-Server reicht für alle Tools, jedes bekommt einen eigenen Kanal. Aus, bis Adresse und Kanal eingetragen sind.

## Einrichten

1. **ntfy-Server, Zugänge, Handy, VPN:** einmal für alle Tools, beschrieben in der
   [Anleitung der Kaufzentrale](https://github.com/GreenkeeperX/Bestpreis-Validator/blob/main/docs/benachrichtigungen.md) (Abschnitte 1 bis 4).
   Läuft ntfy schon für ein anderes Tool, ist hier nichts mehr zu tun: Das Token des Zugangs `tools` gilt auch für den Pokédex.
2. **Handy:** in der ntfy-App zusätzlich den Kanal `pokedex` abonnieren.
3. **Pokédex:** *Einstellungen → Benachrichtigungen*: Adresse, Kanal und Token eintragen, einschalten, *Speichern und Testnachricht senden*.
   Adresse und Token stehen schon da, wenn sie in einem anderen Tool eingetragen sind (nächster Abschnitt). Läuft ntfy im selben Docker-Netz,
   geht als Adresse auch `http://ntfy:8795`.

## Ein Zugang für alle Tools

Seit 0.99.116 (Entscheidung 29.12.2026, Vorbild Kaufzentrale 0.9.1). Ist die [gemeinsame Geräteliste](../README.md#ein-gerät-alle-tools) eingehängt,
liegen Adresse und Token dort in `ntfy.json`. Am Stack ändert sich nichts, es ist dasselbe Volume. Ohne das Volume bleibt alles wie vorher.

- **Je Tool bleiben:** ein und aus, Kanal, Auswahl der Meldungen, Nachtruhe und die Adresse zum Antippen.
- **Ausnahme:** Mit dem Haken „Eigene Adresse und eigenes Token“ nimmt der Pokédex seinen eigenen Zugang. War hier schon ein anderer eingetragen,
  als der gemeinsame dazukam, ist der Haken von selbst gesetzt.
- **Ändern** lässt sich der gemeinsame Zugang nur an einem freigeschalteten Gerät, auch wenn der Gast-Modus aus ist. Sonst könnte jeder im
  Heimnetz die Nachrichten aller Tools umleiten. Eine neue Adresse verlangt immer auch das Token neu, sonst ginge das gespeicherte an eine fremde.
- **Steht dort noch keiner,** kommt der hier eingetragene beim Start hinein, wenn der Gast-Modus an ist. Ist er aus, könnte ihn jeder
  eingetragen haben: Dann gilt er nur hier, bis du die Einstellungen einmal an einem freigeschalteten Gerät speicherst.
- **Fehlt der Ordner** oder ist `ntfy.json` beschädigt, gilt die letzte Kopie in `melden.json`.

## Was gemeldet wird

Nur, was man sonst verpassen würde oder was sich nicht von selbst erledigt (Entscheidung 28.12.2026, Schwellen nach dem Vorbild der
Kaufzentrale). Je Art ein Haken in den Einstellungen, zu Beginn sind alle an:

| Art | Störung | Vorbei |
|---|---|---|
| Sicherung | die jüngste ist älter als drei Tage, oder es gibt keine | mit einer neuen Sicherung |
| Sicherung | der monatliche Wiederherstellungstest ist gescheitert | mit einem bestandenen Test |
| Speicher | weniger als 1 GiB frei | ab 2 GiB frei |
| Abgleich | seit zwei Tagen kein gelungener, obwohl einer fällig war: alle Anläufe scheiterten oder brachen ab, oder es startete keiner | mit einem gelungenen Abgleich |
| Quelle | lieferte vorher, seit sieben Tagen aber nicht mehr, bei Versuchen an mindestens zwei Tagen | sobald sie wieder liefert |
| Pokédex | derselbe eigene Fehler im Fehlerregister im Abstand von mindestens einem Tag, auch ein Leser, der eine Seite nicht mehr versteht | mit „leeren“ |

Warum so und nicht früher:

- Nach einem gescheiterten Abgleich versucht es der Pokédex jede Stunde neu; erst wenn das zwei Tage nicht hilft, braucht es jemanden.
  Ohne Zeitplan (nur von Hand) meldet sich diese Art nicht.
- Der Abgleich läuft von Haus aus nur alle sieben Tage. Eine verstummte Quelle meldet sich deshalb meist erst nach dem zweiten Lauf ohne Daten.
  „Liefert nicht“ heißt: Der Abruf wurde gesperrt oder nach mehreren Fehlern abgebrochen; eine einzelne fehlende Seite zählt nicht.
- Die Statuskarte ist empfindlicher (Sicherung nach zwei Tagen, Speicher ab 2 GiB, jeder Eintrag im Fehlerregister): Dort stört ein Hinweis nicht.
- Den Speicher meldet jedes Tool für sich. Liegen mehrere auf derselben Platte, reicht der Haken in einem.

Schaltest du eine Art später wieder ein, meldet sich, was dann noch ansteht und noch nicht gemeldet war. Angenommen, nicht gemessen: alle Schwellen.

## Regeln (`app/melden.py`)

- Alle 30 Minuten eine Runde, die erste zehn Minuten nach dem Start; alles Neue kommt in einer Nachricht (höchstens zehn Zeilen, dann „und n weitere“).
- Der Stand des Abgleichs (`sync.json`) merkt sich dafür „offen_seit“ (erster Anlauf seit dem letzten gelungenen Lauf) und je Quelle „ok_at“ und
  „fehl_seit“ (`abruf.steht`, `abruf.verstummt`). Eine Quelle, die nie lieferte (oder beim Update auf 0.99.105 schon
  gestört war), meldet sich erst, nachdem sie einmal geliefert hat.
- Nachts von 22 bis 8 Uhr bleibt es still (abschaltbar), was ansteht, kommt am Morgen. Der Container läuft in UTC; die Zeitzone nennt der Browser
  beim Speichern.
- Kommt eine Nachricht nicht an, steht der Grund in den Einstellungen, und die nächste Runde versucht es wieder. Er steht nicht im
  Fehlerregister, sonst meldete die Meldung sich selbst.
- Lässt sich `melden.json` nicht schreiben (Platte voll), gilt der Stand im Speicher: Dieselbe Meldung kommt nicht jede Runde wieder.
- Ist der ganze Container oder der Server aus, kommt keine Nachricht: Der Pokédex kann nur melden, solange er läuft.
- Einstellungen, Token und was schon gemeldet ist, stehen in `melden.json` im Datenordner. Die Oberfläche bekommt das Token nie zurück; es ist
  weder in der Sicherung noch in den Spieldaten zum Herunterladen. Mit Gast-Modus sehen und ändern nur freigeschaltete Geräte diese Einstellungen.

`app/ntfy.py` verschickt nur und ist unverändert aus der Kaufzentrale übernommen (Stand dort 0.9.1). Anders als alle Abrufe geht es nicht über
`app/sources.py`: Dort sind Adressen im Heimnetz gesperrt, der ntfy-Server steht aber genau da. Es folgt keiner Weiterleitung und benutzt
keinen Proxy, damit das Token nur an die eingetragene Adresse geht.
