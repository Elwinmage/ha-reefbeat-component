[← Zurück zur Hauptseite](README.de.md)

# ReefMat:
- Automatischer Vorschubschalter (aktivieren/deaktivieren)
- Geplanter Vorschub
- Benutzerdefinierter Vorschubwert: Vorschubwert der Rolle wählbar
- Manueller Vorschub
- Rolle wechseln.
>[!TIP]
> Für eine neue, volle Rolle stellen Sie „Rollendurchmesser" auf das Minimum (4,0 cm). Die Größe wird entsprechend Ihrer RSMAT-Version angepasst. Für eine teilweise verbrauchte Rolle geben Sie den Wert in cm ein.
- Zwei versteckte Parameter: Modell und Position, falls Sie Ihr RSMAT neu konfigurieren müssen
<p align="center">
<img src="../img/rsmat_ctr.png" alt="Image">
<img src="../img/rsmat_sensors.png" alt="Image">
<img src="../img/rsmat_diag.png" alt="Image">
</p>

### Überwachung des außer Kontrolle geratenen Vorschubs

Eine Matte, die viel mehr abwickelt als gewöhnlich, ist selten eine schmutzige
Matte: die Rolle läuft Wasser nach, das nicht abfließen kann — ein verstopfter
Aktivkohlebeutel unter der Rolle, ein blockierter Rücklauf, eine Socke daneben.
Das Gerät sieht nur das Wasser über der Matte steigen und schiebt weiter vor:
eine ganze Rolle kann in wenigen Stunden durchlaufen, ohne dass die wirkliche
Ursache angetastet wird.

Ein Problemsensor **Vorschub außer Kontrolle** achtet darauf: er geht an,
sobald mehr als **Schwelle für Vorschubalarm** cm innerhalb der letzten Minuten
des **Beobachtungsfenster** abgewickelt wurden. **Kürzlicher Verbrauch** ist,
was dieses Fenster gemessen hat; beide Sensoren tragen die Messung in ihren
Attributen (`recent_usage`, `window_minutes`, `measured_span_minutes`,
`samples`, `threshold`).

| Einstellung | Standard | Spanne |
| ----------- | -------- | ------ |
| Schwelle für Vorschubalarm | 5 cm | 0 – 100 cm (0: Überwachung aus) |
| Beobachtungsfenster | 20 min | 10 – 180 min |

>[!TIP]
> Lassen Sie mindestens zwei Abfragen im Fenster (ein RSMAT wird alle 5 min
> gelesen), und erhöhen Sie die Schwelle, wenn eine starke Fütterung sie
> auslöst. In der Historie, aus der diese Überwachung entstand, wickelte eine
> gesunde Matte höchstens 3,7 cm in 20 min ab, eine außer Kontrolle geratene
> Matte hinter verstopfter Aktivkohle 20 bis 30 cm.

Als Problemsensor schließt er sich dem gemeinsamen Alarm der Reef-Karte an und
wird wie jeder andere Alarm benachrichtigt. Sein Fenster liegt im Speicher: ein
Neustart von Home Assistant, eine neue Rolle oder ein Gerät, das nicht mehr
antwortet, starten es neu, und es füllt sich innerhalb eines Fensters.

### Wartungsaufgaben
| Aufgabe | Standard | Spanne |
| ------- | -------- | ------ |
| Aktivkohle tauschen | 25 Tage | 2 – 5 Wochen |

Siehe den Abschnitt [Wartung](maintenance.de.md#wartung).

---

[← Zurück zur Hauptseite](README.de.md)
