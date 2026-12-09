# Dane demonstracyjne

Do prezentacji i ręcznych testów jest komenda `seed_demo`. Tworzy pięć kont graczy z krótką historią żetonów, dzięki czemu ranking ma kolejność, a historia transakcji nie jest pusta. Konta powstają tą samą drogą co przy rejestracji (portfel z 5 000 żetonów przez `open_wallet`), a reszta historii idzie przez księgę transakcji (`post_transaction`), więc saldo zawsze zgadza się z listą transakcji.

| Login | Nazwa wyświetlana | Saldo |
| --- | --- | --- |
| `ela` | Ela M. | 9 000 |
| `bartek` | Bartek | 6 800 |
| `ania` | Ania K. | 6 600 |
| `celina` | Celina | 4 400 |
| `darek` | Darek | 4 200 |

## Uruchomienie

Lokalnie albo na VPS, z katalogu repozytorium:

```bash
docker compose exec backend python manage.py seed_demo
```

Komenda wypisuje wygenerowane hasło (jedno dla wszystkich kont) i robi to tylko raz. Własne hasło ustawisz przez `--password`:

```bash
docker compose exec backend python manage.py seed_demo --password 'Haslo-na-prezentacje-1'
```

Hasło nie leży w repozytorium ani w kodzie. Własne hasło musi przejść walidację haseł Django (min. 8 znaków, nie może być popularne ani same cyfry).

## Ponowne uruchomienie

Komenda jest bezpieczna przy powtórzeniu. Konto o takim loginie, które już istnieje (też prawdziwego gracza), jest pomijane: nie zmienia się jego hasło, saldo ani transakcje, a w wyniku pojawia się linia `Skipped …`. Jeśli wszystkie pięć kont już jest, nic się nie dzieje.

## Usuwanie kont demo

Przez panel `/admin/` (Użytkownicy → zaznacz konta → usuń). Portfel i transakcje znikają razem z kontem.

## Konie

Dane koni do wyścigów (12 koni) tworzy aplikacja `racing` w SCRUM-110, a nie ta komenda. Po jej wejściu do `main` seed koni dołączamy tutaj.
