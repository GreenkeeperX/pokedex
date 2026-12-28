# Benachrichtigungen über ntfy

Der Pokédex meldet Störungen an einen eigenen [ntfy](https://ntfy.sh)-Server, das Handy holt sie dort mit der ntfy-App ab. Es ist kein Port nach
außen nötig. Ein ntfy-Server reicht für alle Tools, jedes bekommt einen eigenen Kanal. Aus, bis Adresse und Kanal eingetragen sind.

## Einrichten

1. **ntfy-Server, Zugänge, Handy, VPN:** einmal für alle Tools, beschrieben in der
   [Anleitung der Kaufzentrale](https://github.com/GreenkeeperX/Bestpreis-Validator/blob/main/docs/benachrichtigungen.md) (Abschnitte 1 bis 4).
   Läuft ntfy schon für ein anderes Tool, ist hier nichts mehr zu tun: Das Token des Zugangs `tools` gilt auch für den Pokédex.
2. **Handy:** in der ntfy-App zusätzlich den Kanal `pokedex` abonnieren.
3. **Pokédex:** *Einstellungen → Benachrichtigungen*: Adresse, Kanal und Token eintragen, einschalten, *Speichern und Testnachricht senden*.
   Läuft ntfy im selben Docker-Netz, geht als Adresse auch `http://ntfy:8080`.

## Was gemeldet wird

Je Art ein Haken in den Einstellungen (seit 0.99.104), zu Beginn sind alle an:

| Art | Störung | Meldet sich wieder |
|---|---|---|
| Sicherung | keine Sicherung, oder die jüngste ist älter als zwei Tage | nach einer neuen Sicherung |
| Sicherung | der monatliche Wiederherstellungstest ist gescheitert | nach einem bestandenen Test |
| Speicher | knapp (unter 2 GiB frei), noch einmal bei fast voll (unter 500 MiB) | wenn zwischendurch wieder genug frei war |
| Abgleich | der letzte Abgleich endete mit Fehlern | nach einem gelungenen Abgleich |
| Quellen | neuer Eintrag im Fehlerregister von einer Quelle (HTTP-Fehler, Sperre) | nach „leeren“; öfter derselbe Fehler zählt nur hoch |
| Pokédex | neuer Eintrag im Fehlerregister vom Pokédex selbst (Anzeige, Server, Karten, Bau der Datenbank) | ebenso |

Schaltest du eine Art später wieder ein, meldet sich, was dann noch ansteht und noch nicht gemeldet war. Nicht gemeldet wird, was der Abgleich selbst erledigt oder keine Störung ist: ältere Datenbank, unterbrochener Lauf,
Ruhezeiten, Hinweise „Anpassung nötig“.

## Regeln (`app/melden.py`)

- Alle 30 Minuten eine Runde, die erste zehn Minuten nach dem Start; alles Neue kommt in einer Nachricht (höchstens zehn Zeilen, dann „und n weitere“).
- Während eines Abgleichs warten Abgleich, Sicherung und die Fehler der Quellen auf sein Ende. Fehler des Pokédex selbst, auch ein hängender Bau
  der Datenbank, melden sich sofort.
- Nachts von 22 bis 8 Uhr bleibt es still (abschaltbar), was ansteht, kommt am Morgen. Der Container läuft in UTC; die Zeitzone nennt der Browser
  beim Speichern.
- Kommt eine Nachricht nicht an, steht der Grund in den Einstellungen, und die nächste Runde versucht es wieder. Er steht nicht im
  Fehlerregister, sonst meldete die Meldung sich selbst.
- Lässt sich `melden.json` nicht schreiben (Platte voll), gilt der Stand im Speicher: Dieselbe Meldung kommt nicht jede Runde wieder.
- Ist der ganze Container oder der Server aus, kommt keine Nachricht: Der Pokédex kann nur melden, solange er läuft.
- Einstellungen, Token und was schon gemeldet ist, stehen in `melden.json` im Datenordner. Die Oberfläche bekommt das Token nie zurück; es ist
  weder in der Sicherung noch in den Spieldaten zum Herunterladen. Mit Gast-Modus sehen und ändern nur freigeschaltete Geräte diese Einstellungen.

`app/ntfy.py` verschickt nur und ist unverändert aus der Kaufzentrale übernommen (Stand dort 0.7.0). Anders als alle Abrufe geht es nicht über
`app/sources.py`: Dort sind Adressen im Heimnetz gesperrt, der ntfy-Server steht aber genau da. Es folgt keiner Weiterleitung und benutzt
keinen Proxy, damit das Token nur an die eingetragene Adresse geht.
