# Scenariusz pokazu ZeroRisk v1.0

Pokaz na żywo na serwerze deweloperskim (HTTPS, Azure) po slajdzie „Pokaz na żywo” z [slides.md](slides.md). Czas: **ok. 8 minut**. Prowadzi jedna osoba przy klawiaturze, druga komentuje.

## Przygotowanie (dzień wcześniej i 30 min przed)

1. Na serwerze działa wersja z otagowanego `main` (`v1.0`): w źródle strony `meta name="version"` ma skrót commita taga, a `/api/health` zwraca `ok`.
2. Konta demo są założone (szczegóły: [docs/demo.md](../demo.md)):
   ```bash
   docker compose exec backend python manage.py seed_demo --password '<hasło na prezentację>'
   ```
   Hasło zna tylko osoba prowadząca pokaz, nie wpisujemy go na slajdy.
3. W przeglądarce otwarte karty:
   - strona główna aplikacji (wylogowany),
   - druga karta zalogowana jako `ela` (najwyższe saldo – do rankingu),
   - Swagger `/api/docs/` zalogowany jako konto pokazowe (plan B).
4. Login nowego konta na pokaz przygotowany wcześniej (np. `demo1212`); jeśli zajęty – dopisać cyfrę.
5. Zbliżenie przeglądarki na 125%, wyłączone powiadomienia, tryb pełnoekranowy.

## Przebieg

### 1. Rejestracja i portfel – ok. 1,5 min

| Krok | Co robimy | Co mówimy |
| --- | --- | --- |
| 1 | Strona główna → **Załóż konto**, rejestracja nowego gracza | Gra tylko żetonami, bez płatności i bez danych karty. |
| 2 | Lobby: saldo **5 000** żetonów | Każde konto startuje z tą samą pulą. |
| 3 | Odebranie **bonusu dziennego** (+500) przyciskiem w lobby | Bonus raz na dobę (czas polski) – drugie kliknięcie nic nie da, sprawdzone testem współbieżności. |
| 4 | Ekran **Portfel**: transakcje i wynik z 7 dni | Każda zmiana salda to wpis w księdze – saldo zawsze zgadza się z historią. |

### 2. Blackjack z botami – ok. 3 min

| Krok | Co robimy | Co mówimy |
| --- | --- | --- |
| 1 | Lobby → Blackjack → wybór miejsca **3**, **2 boty MEDIUM** | Boty siadają na wolnych miejscach i grają same. |
| 2 | Zakład 100, rozdanie | Boty przed nami już zagrały; widać ich karty i stawki. |
| 3 | Ruch zgodnie z kartami: **double** na 10–11, **split** na parze, inaczej hit/stand | Dostępne są tylko legalne ruchy – liczy je silnik na serwerze. |
| 4 | Rozliczenie rundy, saldo po wypłacie | Blackjack płaci 3:2, remis zwraca stawkę. |
| 5 | Druga runda; **odświeżenie strony (F5)** w trakcie | Stan stołu jest w bazie – gra wraca dokładnie w tym miejscu. |
| 6 | Zwrócić uwagę na stawki botów MEDIUM | Bot MEDIUM liczy karty Hi-Lo: przy wysokim true count podnosi stawkę. |

Karty są losowe, więc double/split pokazujemy tylko, gdy wypadną; nie gramy na siłę dłużej niż 3 rundy.

### 3. Wyścig konny – ok. 2 min

| Krok | Co robimy | Co mówimy |
| --- | --- | --- |
| 1 | Lobby → Wyścigi → **nowy wyścig** | Stawka koni, dystans i stan toru są losowane; kursy liczy 1 000 symulacji Monte Carlo. |
| 2 | Pokazać różnicę kursów WIN i PLACE dla faworyta i outsidera | PLACE = koń w pierwszej trójce, więc kurs niższy. |
| 3 | Zakład **WIN 100** na faworyta, **PLACE 100** na outsidera | Kurs zapisuje się w chwili zakładu. |
| 4 | Start – animacja biegu ze zdarzeniami | Potknięcia, zrywy, kontuzje wynikają z symulacji; ten sam seed daje ten sam bieg. |
| 5 | Wynik i wypłata, saldo | Rozliczenie i wypłata w jednej transakcji – wypłata tylko raz. |

### 4. Ranking i historia – ok. 1 min

| Krok | Co robimy | Co mówimy |
| --- | --- | --- |
| 1 | **Ranking**: top 20, nasz gracz wyróżniony | Ranking jest publiczny, liczony z sald portfeli. |
| 2 | Karta zalogowana jako `ela` – pierwsze miejsce | Konta demo mają różne salda, żeby ranking miał kolejność. |
| 3 | **Historia gier** nowego gracza: rundy blackjacka i zakłady z wyścigu, podsumowanie | Procent wygranych i wynik netto z całej historii, nie tylko z bieżącej strony. |

### 5. Zakończenie – ok. 30 s

Wrócić do slajdów („Co dalej”). Jeśli jest czas na pytania o technikę – Swagger `/api/docs/` z kontraktami API.

## Plan B

| Problem | Co robimy |
| --- | --- |
| Ekran danej funkcji nie wszedł do v1.0 (przycisk bonusu, wybór botów, wyścigi, ranking, historia) | Pokazujemy to samo w Swaggerze `/api/docs/`: `POST /api/wallet/bonus`, `POST /api/blackjack/table` z `{"seat": 3, "bot_count": 2, "difficulty": "medium"}`, `POST /api/racing/races` i zakład, `GET /api/leaderboard`, `GET /api/history`. |
| Serwer nie odpowiada | Lokalnie: `docker compose up --build`, `seed_demo`, pokaz na `http://localhost:5173/`. |
| Za mało żetonów na zakład | Przejść na konto `ela` (9 000 żetonów). |
| Rejestracja odrzuca login | Login zajęty – dopisać cyfrę i spróbować ponownie. |

## Po pokazie

- Konta demo i konto z pokazu można usunąć w `/admin/` (portfel i transakcje znikają razem z kontem).
