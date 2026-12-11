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

Dwanaście koni do wyścigów tworzy migracja `racing.0002_seed_horses`, więc są w bazie od pierwszego `migrate` (lokalnie i po każdym wdrożeniu). Komenda `seed_demo` ich nie dotyka, a wyścig otwiera gracz przez `POST /api/racing/races`.

## Sprawdzenie po wdrożeniu v1.0

Przed oddaniem projektu, na VPS, z katalogu repozytorium:

1. `curl https://zerorisk.swedencentral.cloudapp.azure.com/api/health` zwraca status `ok` i 7-znakowy skrót commita, który widać na stronie.
2. `docker compose exec backend python manage.py seed_demo --password '<hasło na prezentację>'` zakłada pięć kont demo (hasło wpisz sam, nie zapisuj go w repozytorium ani w rozmowie).
3. `docker compose exec backend python manage.py shell -c "from racing.models import Horse; print(Horse.objects.filter(is_active=True).count())"` wypisuje `12`.
4. Zaloguj się kontem `ela`, otwórz stół blackjacka z botami i wyścig, a na końcu sprawdź ranking i historię gier.
5. Dopiero potem tag `v1.0` na `main` (`git tag v1.0` i `git push origin v1.0`).

Ta sama ścieżka (rejestracja, bonus, blackjack z botami, wyścig, historia, ranking) jest sprawdzana w CI testem `backend/core/tests/test_release_flow.py`, więc po zielonym CI wiadomo, że API działa razem, a punkty powyżej sprawdzają już tylko samo wdrożenie.
