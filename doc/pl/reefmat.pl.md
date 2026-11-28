[← Powrót do strony głównej](README.pl.md)

# ReefMat:
- Przełącznik automatycznego posuwu (włącz/wyłącz)
- Zaplanowany posuw
- Niestandardowa wartość posuwu: pozwala wybrać wartość posuwu rolki
- Ręczny posuw
- Zmień rolkę.
>[!TIP]
> Dla nowej, pełnej rolki ustaw „Średnica rolki" na minimum (4,0 cm). Rozmiar zostanie dopasowany do wersji RSMAT. Dla częściowo zużytej rolki wpisz wartość w cm.
- Dwa ukryte parametry: model i pozycja, jeśli musisz ponownie skonfigurować RSMAT
<p align="center">
<img src="../img/rsmat_ctr.png" alt="Image">
<img src="../img/rsmat_sensors.png" alt="Image">
<img src="../img/rsmat_diag.png" alt="Image">
</p>

### Nadzór nad niekontrolowanym przewijaniem

Mata, która przewija się znacznie więcej niż zwykle, rzadko jest brudną matą:
rolka goni wodę, której nie potrafi odprowadzić — zatkany worek z węglem
aktywnym pod rolką, zablokowany powrót, skarpeta obok. Urządzenie widzi tylko
wodę podnoszącą się nad matą i przewija dalej: cała rolka może zniknąć w kilka
godzin, a prawdziwa przyczyna pozostaje nietknięta.

Czujnik problemu **Niekontrolowane przewijanie** tego pilnuje: włącza się, gdy
tylko przewinięto więcej niż **Próg alarmu przewijania** cm w ciągu ostatnich
minut **Okna obserwacji**. **Ostatnie zużycie** to wynik pomiaru tego okna,
a oba czujniki noszą pomiar w swoich atrybutach (`recent_usage`,
`window_minutes`, `measured_span_minutes`, `samples`, `threshold`).

| Ustawienie | Domyślnie | Zakres |
| ---------- | --------- | ------ |
| Próg alarmu przewijania | 5 cm | 0 – 100 cm (0: nadzór wyłączony) |
| Okno obserwacji | 20 min | 10 – 180 min |

>[!TIP]
> Zostaw w oknie co najmniej dwa odczyty (RSMAT jest czytany co 5 min) i
> podnieś próg, jeśli obfite karmienie go wyzwala. W historii, na podstawie
> której powstał ten nadzór, zdrowa mata przewinęła najwyżej 3,7 cm w 20 min,
> a mata rozpędzona za zatkanym węglem od 20 do 30 cm.

Jako czujnik problemu dołącza do wspólnego alarmu karty reef i jest zgłaszany
jak każdy inny alarm. Jego okno żyje w pamięci: ponowne uruchomienie Home
Assistanta, nowa rolka albo urządzenie, które przestało odpowiadać, uruchamiają
je od nowa, a wypełnia się w ciągu jednego okna.

### Zadania konserwacyjne
| Zadanie | Domyślnie | Zakres |
| ------- | --------- | ------ |
| Wymiana węgla aktywnego | 25 dni | 2 – 5 tygodni |

Zobacz sekcję [Konserwacja](maintenance.pl.md#konserwacja).

---

[← Powrót do strony głównej](README.pl.md)
