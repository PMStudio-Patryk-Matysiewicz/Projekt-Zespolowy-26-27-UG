# ZeroRisk – architektura

Dokument opisuje architekturę projektu ZeroRisk w wersji v1.0: przegląd systemu, przypadki użycia, model danych (ERD), diagramy klas, API i frontend.
Diagramy są w Mermaid – GitHub renderuje je bezpośrednio w podglądzie pliku.

Elementy zaplanowane, ale niezrealizowane w v1.0, zostały w dokumencie i są oznaczone jako **Poza zakresem v1.0 / praca na przyszłość**. Ich zbiorcza lista jest w sekcji 7.

## Założenia

- Wyścigi są **na żądanie**: gracz tworzy wyścig, widzi konie i kursy, obstawia, a serwer od razu liczy wynik (z seeda). Frontend tylko animuje gotowy przebieg.
- Waluta to całe **żetony** (liczby całkowite, bez groszy). Nowy gracz dostaje startową pulę 5000 żetonów, potem bonus dzienny 500 żetonów (raz na dzień kalendarzowy w strefie Europe/Warsaw).
- **Makao** (gracz kontra 1–3 boty, wpisowe do puli, wygrany zabiera pulę) – **w v1.0**: silnik `MakaoGame`, boty EASY, MEDIUM i HARD (ISMCTS), `MakaoService`, API `/api/makao/*` i ekrany. Zasady są uproszczone (patrz 4.1).
- Ranking jest liczony z danych (saldo portfela), bez osobnej tabeli: 20 graczy z największym saldem, dostępny także bez logowania.

## Ustalenia – wyścigi konne

- Konie są **symulowane algorytmicznie** (statystyki + styl biegu + forma dnia + warunki toru + losowość z seeda), nie przez wytrenowany model.
- Taktyka konia jest wydzielona za interfejsem `PacingStrategy`. `RLPacingStrategy` – „dżokej” wytrenowany offline metodą RL na naszym symulatorze – jest **poza zakresem v1.0 / praca na przyszłość**.
- W trakcie wyścigu występują **zdarzenia losowe**: potknięcie, zryw, kontuzja, upadek, zły start. Losowane z seeda wyścigu, więc są odtwarzalne.
- Kontuzja działa **tylko do końca wyścigu** – konie nie mają stanu przenoszonego między wyścigami.
- Kursy liczone metodą **Monte Carlo** (1000 symulacji z różnymi seedami), więc automatycznie uwzględniają zdarzenia losowe.
- Typy zakładów w v1.0: **zwycięzca (WIN) i miejsce – top 3 (PLACE)**. Zakłady kombinowane – **dwójka w dowolnej kolejności, dokładna dwójka, dokładna trójka** – są **poza zakresem v1.0 / praca na przyszłość**: silnik (`BetType`, `OddsTable.odds_for`, `BetEvaluator`) je obsługuje, ale model `Bet` i API przyjmują tylko WIN i PLACE.
- Koń, który nie ukończył wyścigu (DNF), przegrywa wszystkie zakłady, w których występuje.

## Ustalenia – blackjack

- Przy stole siedzi **gracz + 0–4 boty** (5 miejsc), wszyscy grają przeciwko krupierowi. Gracz wybiera miejsce, liczbę botów i ich poziom przy otwarciu stołu; boty zajmują najniższe wolne miejsca. Ruchy wykonuje się w kolejności miejsc – boty przed graczem grają od razu po rozdaniu, boty za nim po jego ostatnim ruchu.
- Sesja blackjacka to **stół z wieloma rundami**. Karty idą z **shoe** (6 talii), który przechodzi między rundami i jest tasowany po przekroczeniu karty cięcia (75% shoe) – bez tego liczenie kart nie miałoby sensu.
- Zasady: hit, stand, double (na dowolnych dwóch pierwszych kartach), **split** (jedno rozdzielenie, bez ponownego splitu; rozdzielone asy dostają po jednej karcie). Krupier sprawdza blackjacka od razu po rozdaniu. Bez insurance i surrender. Krupier staje na miękkim 17, blackjack płaci 3:2 (zaokrąglenie w dół). Stawka gracza: 10–1000 żetonów.
- Boty **liczą karty systemem Hi-Lo**. Poziomy:
  - EASY – podstawowa strategia, stała stawka (minimalna stawka stołu),
  - MEDIUM – podstawowa strategia + stawka zależna od true count,
  - HARD – stawka jak MEDIUM, a decyzje z **tabeli wyuczonej przez Q-learning** (SCRUM-127, sekcja 4.2).
- Boty są **tymczasowe** – powstają przy otwarciu stołu z 1000 żetonów, ich żetony i wspólny licznik Hi-Lo żyją tylko w stanie gry (`GAME_SESSION.state`, JSONB, klucze `bots` i `count`). Bot, którego nie stać na minimalną stawkę, odchodzi od stołu. Double i split bot zagra tylko wtedy, gdy ma żetony na dodatkową stawkę.
- Gracz widzi liczenie **tylko po zachowaniu botów** (rosnące stawki). Licznik (`HiLoCounter`) jest osobną klasą, żeby później dodać **tryb treningu liczenia kart** bez zmian w silniku – sam tryb treningu jest **poza zakresem v1.0 / praca na przyszłość**.

## Ustalenia – AI botów

- Bez płatnych API i bez LLM. Wszystko liczy się lokalnie w `game_engine`, na zwykłym CPU.
- **Blackjack w v1.0 – podręcznikowa podstawowa strategia + liczenie Hi-Lo.** Decyzje z tabeli podstawowej strategii dla 6 talii i krupiera stającego na miękkim 17, stawka MEDIUM z true count.
- **Blackjack – Q-learning (uczenie ze wzmocnieniem)** – poziom HARD (SCRUM-127). Agent trenuje offline (skrypt, 10 mln rozdań w `BlackjackGame`) i zapisuje tabelę Q do JSON. W runtime bot tylko ją odczytuje. Na prezentację: heatmapa strategii wyuczonej przez AI obok podręcznikowej podstawowej strategii + krzywa uczenia (`docs/presentation/img/`).
- **Makao – ISMCTS (Information Set Monte Carlo Tree Search)** – poziom HARD (SCRUM-129). Bez treningu i danych: przed ruchem bot losuje możliwe karty przeciwników zgodnie z tym, co widział, rozgrywa wiele symulacji i wybiera najbardziej odwiedzany ruch (4.2). Na prezentację: turniej botów (EASY vs MEDIUM vs HARD) z tabelą win-rate w `docs/presentation/makao-tournament.md`.
- Komentarze botów przy stole z puli szablonów tekstowych (bez AI) – **poza zakresem v1.0 / praca na przyszłość**.

---

## 1. Przegląd systemu

```mermaid
flowchart TB
    browser["Przeglądarka<br/>React SPA (Vite + TypeScript)"]
    gha["GitHub Actions<br/>CI → Deploy (SSH)"]
    cron["cron na VPS<br/>scripts/backup-db.sh (pg_dump)"]

    subgraph vps["VPS – Docker Compose"]
        nginx["frontend: nginx<br/>zbudowany React, HTTPS (Let's Encrypt)<br/>reverse proxy"]
        subgraph django["backend: Django + DRF (gunicorn)"]
            apps["Django apps<br/>core · accounts · wallet · games<br/>blackjack · racing · leaderboard"]
            engine["game_engine<br/>czysty Python, bez Django"]
            apps --> engine
        end
        db[("db: PostgreSQL 18")]
    end

    browser -- "HTTPS, REST/JSON<br/>sesja + CSRF" --> nginx
    nginx -- "/api/*, /admin/*, /static/*" --> apps
    apps --> db
    gha -. "git pull, docker compose up -d --build" .-> nginx
    cron -. "co noc" .-> db
```

Zasada: `game_engine` nie importuje niczego z Django. Django apps odpowiadają za użytkownika, portfel, bazę i API; `game_engine` – tylko za reguły gier, boty i symulację.

| Aplikacja | Odpowiada za |
| --- | --- |
| `core` | `GET /api/health` (status i skrót commita), komenda `seed_demo` (konta demo z historią w ledgerze) |
| `accounts` | własny model `User`, rejestracja (od razu zakłada portfel), logowanie i wylogowanie (sesja Django + CSRF), `me` |
| `wallet` | `Wallet` i ledger `Transaction`, bonus dzienny, wynik z 7 dni, historia transakcji |
| `games` | `GameSession`, `GameRound`, `GameMove` – modele wspólne dla gier karcianych; historia gier `GET /api/history` |
| `blackjack` | `BlackjackService` i endpointy stołu (bez własnych modeli – używa `games`) |
| `racing` | `Horse`, `Race`, `RaceEntry`, `RaceEvent`, `Bet`, `BetSelection`, `RacingService` i endpointy wyścigów; migracja z 12 końmi (po 4 na styl biegu) |
| `leaderboard` | ranking top 20 (bez własnych modeli – czyta portfele) |
| `makao` | `MakaoService` i endpointy gry `/api/makao/game*` (bez własnych modeli – używa `games`) |

Wdrożenie:

- **Produkcja** (`compose.yaml` + `compose.prod.yaml`): trzy kontenery – `db` (PostgreSQL), `backend` (gunicorn, 2 workery; migracje przy starcie kontenera, statyki Django przez whitenoise) i `frontend` (nginx z buildem Reacta, HTTP przekierowuje na HTTPS, certyfikat z certbota na hoście). Bezpieczne ciasteczka sesji i CSRF poza trybem DEBUG.
- **Środowisko deweloperskie** (`compose.override.yaml`): `runserver` z kodem z hosta i serwer Vite (`:5173`), który przekazuje `/api`, `/admin` i `/static` do backendu.
- **CI/CD**: CI (ruff, testy Django, oxlint, tsc, vitest, build Vite) na każdym PR-ze i na `main`; po zielonym CI na `main` workflow Deploy loguje się przez SSH na VPS, robi `git pull` i `docker compose up -d --build`, a potem sprawdza, że `/api/health` zwraca skrót wdrożonego commita.
- **Kopie zapasowe**: co noc `pg_dump` z crona na VPS, zostaje 7 najnowszych kopii; procedura odtworzenia jest w [docs/docker.md](docker.md).

---

## 2. Diagram przypadków użycia

Mermaid nie ma natywnego diagramu przypadków użycia, więc są one narysowane jako flowchart: aktorzy na zewnątrz, przypadki użycia w zaokrąglonych węzłach wewnątrz granicy systemu. Dla czytelności podzielone są na trzy obszary. Przypadki z przerywaną ramką są **poza zakresem v1.0 / praca na przyszłość**.

### 2.1. Konto i portfel

```mermaid
flowchart LR
    guest(["👤 Gość"])
    player(["👤 Gracz"])

    subgraph zr["ZeroRisk – konto i portfel"]
        uc_register(["Zarejestruj się"])
        uc_login(["Zaloguj się"])
        uc_rank(["Przeglądaj ranking"])
        uc_logout(["Wyloguj się"])
        uc_profile(["Zarządzaj profilem"])
        uc_wallet(["Sprawdź saldo i historię transakcji"])
        uc_bonus(["Odbierz bonus dzienny"])
        uc_history(["Przeglądaj historię gier"])
    end

    guest --- uc_register
    guest --- uc_login
    guest --- uc_rank
    uc_rank --- player
    uc_logout --- player
    uc_profile --- player
    uc_wallet --- player
    uc_bonus --- player
    uc_history --- player
```

### 2.2. Rozgrywka

```mermaid
flowchart LR
    player(["👤 Gracz"])
    bot(["🤖 Bot AI"])

    subgraph zr["ZeroRisk – rozgrywka"]
        uc_bj(["Zagraj w blackjacka"])
        uc_makao(["Zagraj w makao"])
        uc_race(["Obstaw wyścig konny"])
        uc_bet(["Postaw zakład / wpisowe"])
        uc_watch(["Obejrzyj przebieg wyścigu<br/>(ze zdarzeniami losowymi)"])
        uc_diff(["Wybierz liczbę i poziom trudności botów"])
        uc_bettype(["Wybierz typ zakładu<br/>(v1.0: zwycięzca, top 3<br/>dwójka, trójka – poza v1.0)"])
        uc_seat(["Wybierz miejsce przy stole"])
        uc_train(["Trenuj liczenie kart<br/>(poza v1.0)"])
    end

    player --- uc_bj
    player --- uc_makao
    player --- uc_race
    uc_bj -. "«include»" .-> uc_bet
    uc_makao -. "«include»" .-> uc_bet
    uc_race -. "«include»" .-> uc_bet
    uc_race -. "«include»" .-> uc_watch
    uc_race -. "«include»" .-> uc_bettype
    uc_diff -. "«extend»" .-> uc_makao
    uc_diff -. "«extend»" .-> uc_bj
    uc_bj -. "«include»" .-> uc_seat
    uc_train -. "«extend»" .-> uc_bj
    uc_bj --- bot
    uc_makao --- bot

    classDef future stroke-dasharray: 5 5
    class uc_train future
```

### 2.3. Administracja

```mermaid
flowchart LR
    admin(["👤 Administrator"])

    subgraph zr["ZeroRisk – panel administracyjny"]
        uc_users(["Zarządzaj użytkownikami"])
        uc_horses(["Zarządzaj końmi<br/>(statystyki, styl biegu)"])
        uc_races(["Przeglądaj wyścigi i zakłady"])
        uc_config(["Konfiguruj parametry gry<br/>(bonus, limity stawek)<br/>(poza v1.0)"])
    end

    admin --- uc_users
    admin --- uc_horses
    admin --- uc_races
    admin --- uc_config

    classDef future stroke-dasharray: 5 5
    class uc_config future
```

| Aktor | Opis |
| --- | --- |
| Gość | Niezalogowany użytkownik. Może się zarejestrować, zalogować i zobaczyć ranking. |
| Gracz | Zalogowany użytkownik. Gra, obstawia, zarządza swoim kontem. |
| Bot AI | Aktor drugorzędny (systemowy): gracze przy stole blackjacka i przeciwnicy w makao. Krupier nie jest botem – jego ruchy wynikają z zasad. |
| Administrator | Zarządza danymi przez panel Django Admin: użytkownicy, konie, wyścigi (z polami startowymi), zdarzenia i zakłady. Parametry gry (pula startowa, bonus, limity stawek, liczba żetonów botów) są w v1.0 stałymi w kodzie serwisów, a ich edycja z panelu jest **poza zakresem v1.0 / praca na przyszłość**. |

W v1.0 każdy przypadek użycia poza treningiem liczenia i konfiguracją parametrów ma endpoint API (sekcja 5). „Zarządzaj profilem” to w v1.0 odczyt i zmiana danych konta (`GET`, `PATCH /api/auth/profile`: nazwa wyświetlana) oraz zmiana hasła (`POST /api/auth/password`). Które przypadki mają już ekran we frontendzie, opisuje sekcja 6.

---

## 3. Diagram encji (ERD)

Encje odpowiadają modelom Django w PostgreSQL. Kwoty to `bigint` (żetony). `jsonb` przechowuje stan gry i przebieg wyścigu. Wartości pól wyliczeniowych są zapisywane małymi literami (np. `active`, `win`).

```mermaid
erDiagram
    USER ||--|| WALLET : "ma"
    WALLET ||--o{ TRANSACTION : "rejestruje"
    USER ||--o{ GAME_SESSION : "rozgrywa"
    GAME_SESSION ||--o{ GAME_ROUND : "składa się z"
    GAME_ROUND ||--o{ GAME_MOVE : "zawiera"
    GAME_ROUND |o--o{ TRANSACTION : "rozliczana przez"
    USER ||--o{ RACE : "tworzy"
    RACE ||--|{ RACE_ENTRY : "ma uczestników"
    HORSE ||--o{ RACE_ENTRY : "startuje w"
    RACE ||--o{ RACE_EVENT : "przebieg"
    RACE_ENTRY ||--o{ RACE_EVENT : "dotyczy"
    USER ||--o{ BET : "stawia"
    RACE ||--o{ BET : "obstawiany w"
    BET ||--|{ BET_SELECTION : "wybrane konie"
    RACE_ENTRY ||--o{ BET_SELECTION : "wybrany w"
    BET |o--o{ TRANSACTION : "rozliczany przez"

    USER {
        bigint id PK
        varchar username UK
        varchar email UK "unikalny bez względu na wielkość liter"
        varchar password "hash"
        varchar display_name "pusty lub unikalny bez względu na wielkość liter"
        timestamptz date_joined
        timestamptz last_login
        boolean is_active
        boolean is_staff
    }
    WALLET {
        bigint id PK
        bigint user_id FK,UK
        bigint balance "CHECK >= 0"
        timestamptz created_at
        timestamptz updated_at
    }
    TRANSACTION {
        bigint id PK
        bigint wallet_id FK
        varchar type "starting_pool, bonus, bet, win, refund"
        bigint amount "dodatnia = wpływ, ujemna = wydatek; CHECK != 0"
        bigint balance_after "CHECK >= 0"
        varchar description
        bigint game_round_id FK "nullable"
        bigint bet_id FK "nullable"
        timestamptz created_at
    }
    GAME_SESSION {
        bigint id PK
        bigint user_id FK
        varchar game_type "blackjack, makao"
        varchar status "active, finished, abandoned"
        varchar bot_difficulty "easy, medium, hard; NULL bez botów"
        smallint bot_count "0-4, liczba botów przy otwarciu stołu"
        smallint player_seat "1-5, miejsce gracza (blackjack)"
        jsonb state "stan BlackjackGame + bots (żetony botów) + count (licznik Hi-Lo)"
        timestamptz created_at
        timestamptz finished_at "nullable"
    }
    GAME_ROUND {
        bigint id PK
        bigint game_session_id FK
        int round_no
        bigint stake "suma stawek gracza (z double i split)"
        bigint payout "NULL do rozliczenia"
        varchar result "win, loss, push, blackjack; NULL do rozliczenia"
        timestamptz started_at
        timestamptz finished_at "NULL do rozliczenia"
    }
    GAME_MOVE {
        bigint id PK
        bigint game_round_id FK
        int seq "kolejność ruchu"
        varchar actor "player lub bot-N (N = miejsce bota)"
        smallint hand_index "0, a po splicie 0 lub 1"
        varchar action "bet, hit, stand, double, split; play, draw dla makao (czekanie na czwórkę to draw z payload wait)"
        jsonb payload "np. amount przy bet, double, split"
        timestamptz created_at
    }
    HORSE {
        bigint id PK
        varchar name UK
        smallint speed "1-100"
        smallint stamina "1-100"
        smallint consistency "1-100"
        varchar running_style "front_runner, closer, stalker"
        varchar preferred_track "dry, wet, muddy"
        boolean is_active
    }
    RACE {
        bigint id PK
        bigint user_id FK
        bigint seed "nie trafia do klienta"
        int distance "metry: 1200, 1600, 2000 lub 2400"
        varchar track_condition "dry, wet, muddy"
        varchar status "open, finished"
        jsonb trajectory "pozycje koni w kolejnych krokach; po biegu"
        jsonb odds_snapshot "kursy win i place z Monte Carlo"
        timestamptz created_at
        timestamptz finished_at "nullable"
    }
    RACE_ENTRY {
        bigint id PK
        bigint race_id FK
        bigint horse_id FK
        smallint lane "tor, od 1"
        numeric day_form "forma dnia, symulator losuje 0.85-1.15"
        numeric win_odds "kurs na zwycięzcę, np. 3.50"
        numeric place_odds "kurs na top 3"
        varchar status "running, finished, dnf"
        smallint final_position "tylko gdy finished; NULL przy DNF"
        numeric finish_time "sekundy; nullable"
    }
    RACE_EVENT {
        bigint id PK
        bigint race_id FK
        bigint race_entry_id FK
        int tick "krok symulacji"
        varchar type "stumble, burst, injury, fall, bad_start"
        jsonb effect "np. spadek prędkości, czas trwania"
    }
    BET {
        bigint id PK
        bigint user_id FK
        bigint race_id FK
        varchar bet_type "win, place (kombinacje poza v1.0)"
        bigint amount "CHECK > 0"
        numeric odds_at_bet "CHECK >= 1"
        varchar status "pending, won, lost"
        bigint payout "NULL przy pending, 0 przy przegranej"
        timestamptz created_at
    }
    BET_SELECTION {
        bigint id PK
        bigint bet_id FK
        bigint race_entry_id FK
        smallint position "dla zakładów z kolejnością (poza v1.0); w v1.0 NULL"
    }
```

Najważniejsze reguły integralności:

- `WALLET.balance` ma `CHECK (balance >= 0)`; każda zmiana salda idzie przez `wallet.services.post_transaction` (lub `credit` / `debit`) w `transaction.atomic()` z `select_for_update()` i tworzy rekord `TRANSACTION`. `TRANSACTION` ma `CHECK (amount <> 0)`, `CHECK (balance_after >= 0)` oraz najwyżej jedno z `game_round_id` i `bet_id`. Usunięcie rundy lub zakładu nie kasuje transakcji, tylko zeruje klucz.
- Bonus dzienny nie ma własnej kolumny: o tym, czy go odebrano, decyduje wpis `bonus` w ledgerze od północy w strefie Europe/Warsaw.
- `RACE_ENTRY` ma `UNIQUE (race_id, horse_id)` oraz `UNIQUE (race_id, lane)`; `final_position` jest ustawione dokładnie wtedy, gdy `status = finished`.
- `RACE.finished_at` jest ustawione dokładnie wtedy, gdy `status = finished`. `HORSE` ma statystyki w zakresie 1–100 (`CHECK`).
- `GAME_ROUND` ma `UNIQUE (game_session_id, round_no)`; `payout`, `result` i `finished_at` są ustawiane razem przy rozliczeniu (`CHECK`). Blackjack ma wiele rund na sesję; makao ma jedną (cała partia, `stake` = wpisowe, `payout` = pula albo 0).
- `GAME_MOVE` ma `UNIQUE (game_round_id, seq)`. Ruchy botów też są zapisywane (`actor = bot-<miejsce>`) – przydają się do historii, a w przyszłości do trybu treningu.
- `GAME_SESSION`, `GAME_ROUND` i `GAME_MOVE` są w aplikacji `games`, wspólnej dla gier karcianych (w v1.0 tylko blackjack). Gracz ma najwyżej jedną sesję `active` danej gry (`UNIQUE (user_id, game_type) WHERE status = 'active'`); `finished_at` jest ustawione dokładnie wtedy, gdy sesja nie jest aktywna. `player_seat` jest w zakresie 1–5, a `bot_count` ≤ 4 (`CHECK`).
- `BET` można postawić tylko na własny wyścig w statusie `open`. `BET.payout` zgadza się ze statusem (`CHECK`: `pending` – NULL, `won` – więcej niż 0, `lost` – 0).
- `BET_SELECTION` ma `UNIQUE (bet_id, race_entry_id)`. W v1.0 zakład WIN i PLACE ma dokładnie jeden wybór (walidacja w `RacingService`). Zakłady QUINELLA/EXACTA (2 wybory) i TRIFECTA (3 wybory) są **poza zakresem v1.0 / praca na przyszłość**.
- `RACE_EVENT` to źródło prawdy o zdarzeniach (statystyki typu „ile razy koń upadł”); `RACE.trajectory` służy tylko do animacji.

Typy zakładów:

| Typ | Nazwa | Wygrywa, gdy | v1.0 |
| --- | --- | --- | --- |
| `WIN` | Zwycięzca | wybrany koń jest 1. | tak |
| `PLACE` | Miejsce | wybrany koń jest w top 3 | tak |
| `QUINELLA` | Dwójka | dwa wybrane konie zajmują miejsca 1–2 w dowolnej kolejności | poza zakresem v1.0 (tylko w silniku) |
| `EXACTA` | Dokładna dwójka | dwa wybrane konie zajmują miejsca 1 i 2 w podanej kolejności | poza zakresem v1.0 (tylko w silniku) |
| `TRIFECTA` | Dokładna trójka | trzy wybrane konie zajmują miejsca 1, 2, 3 w podanej kolejności | poza zakresem v1.0 (tylko w silniku) |

---

## 4. Diagramy klas

### 4.1. `game_engine` – karty i blackjack

Moduły `game_engine/cards.py` i `game_engine/blackjack.py`.

```mermaid
classDiagram
    direction TB

    class Suit {
        <<enumeration>>
        CLUBS
        DIAMONDS
        HEARTS
        SPADES
    }
    class Rank {
        <<enumeration>>
        TWO … TEN
        JACK
        QUEEN
        KING
        ACE
    }
    class Card {
        +Rank rank
        +Suit suit
        +str code
        +from_code(code)$ Card
    }
    class Deck {
        +list~Card~ cards
        +int position
        +int remaining
        +draw() Card
        +standard()$ Deck
        +from_cards(cards)$ Deck
    }
    class Hand {
        +list~Card~ cards
        +list~str~ codes
        +add(card) None
        +from_codes(codes)$ Hand
    }
    class Shoe {
        +int seed
        +int decks
        +float penetration
        +int shuffle_no
        +int cut_position
        +bool needs_shuffle
        +reshuffle() None
        +draw() Card
        +to_dict() dict
        +from_dict(data)$ Shoe
    }
    class BlackjackHand {
        +int bet
        +bool doubled
        +bool from_split
        +bool finished
        +Result result
        +int payout
        +int total
        +bool is_soft
        +bool is_blackjack
        +bool is_bust
        +bool is_pair
    }
    class Phase {
        <<enumeration>>
        BETTING
        PLAYER_TURNS
        SETTLED
    }
    class Action {
        <<enumeration>>
        HIT
        STAND
        DOUBLE
        SPLIT
    }
    class Result {
        <<enumeration>>
        WIN
        LOSS
        PUSH
        BLACKJACK
    }
    class BlackjackGame {
        +list~str~ seats
        +Shoe shoe
        +Phase phase
        +int round_no
        +dict~str, list~BlackjackHand~~ hands
        +BlackjackHand dealer
        +tuple turn
        +bool reshuffled
        +start_round(bets) None
        +available_actions(seat) list~Action~
        +hit(seat) None
        +stand(seat) None
        +double(seat) None
        +split(seat) None
        +dealer_play() None
        +settle() None
        +settlement() dict
        +view_for(seat) dict
        +to_dict() dict
        +from_dict(data)$ BlackjackGame
    }
    class IllegalAction {
        <<exception>>
    }

    Card --> Suit
    Card --> Rank
    Deck o-- Card
    Hand o-- Card
    Deck <|-- Shoe
    Hand <|-- BlackjackHand
    BlackjackHand --> Result
    BlackjackGame *-- Shoe
    BlackjackGame *-- BlackjackHand
    BlackjackGame --> Phase
    BlackjackGame ..> Action
    BlackjackGame ..> IllegalAction : rzuca
```

`BlackjackGame` to jeden stół: miejsca (`seats`, identyfikatory `"1"`–`"5"`) w kolejności gry, shoe przechodzący między rundami i krupier. `start_round(bets)` przyjmuje stawki miejsc, rozdaje karty i od razu rozlicza rundę, gdy krupier ma blackjacka. Ruch przechodzi kolejno przez ręce (`turn = (miejsce, ręka)`), a po ostatniej ręce krupier dobiera do 17 i runda jest rozliczana. `settlement()` zwraca dla każdego miejsca sumę stawek i wypłat. Kolejność kart w shoe wynika z seeda i numeru tasowania, a cały stan mieści się w JSON (`to_dict` / `from_dict`), więc serwis trzyma go w `GAME_SESSION.state`.

`view_for(seat)` zwraca to, co widzi gracz na danym miejscu: zakryta karta krupiera pozostaje ukryta do rozliczenia rundy. Licznik Hi-Lo botów jest aktualizowany w serwisie dopiero po rozliczeniu, ze wszystkich kart pokazanych w rundzie – boty liczą tylko to, co widziałby człowiek przy stole.

**Makao** (`game_engine/makao.py`) to osobna klasa `MakaoGame`, bez wspólnej bazy z blackjackiem: talia 52 kart, stos kart odrzuconych, kary za karty bojowe, żądania figury i koloru, zapis stanu do JSON (`to_dict` / `from_dict`) i `view_for(gracz)`, który pokazuje tylko własną rękę i liczbę kart rywali. Tasowanie wynika z seeda (jak w `Shoe`). Zasady po uproszczeniach: pięć kart na start, zagrać można kartę w kolorze lub figurze karty na stosie, a kilka kart jednej figury naraz; 2 i 3 (oraz król kier i król pik, po 5) dają karne karty, które można przebić kolejną kartą bojową; 4 zatrzymuje następnego gracza na jedną kolejkę za każdą czwórkę; walet żąda figury od 5 do 10 przez jedno okrążenie; as żąda koloru; dama pasuje na wszystko i wszystko na nią; kto zostawia jedną kartę, mówi „makao”, a kto zapomni, dobiera 5; kto pierwszy zagra ostatnią kartę, wygrywa (także funkcyjną). Dobrana karta nie jest zagrywana od razu. Gdy talia się skończy, stos odrzuconych (bez wierzchniej karty) jest tasowany na nowo. `clone(seed)` daje niezależną kopię gry dla ISMCTS (nowe ziarno sprawia, że kolejne tasowania są nieprzewidywalne). **Poza zakresem v1.0 / praca na przyszłość:** wspólna abstrakcja gier karcianych (`CardGame`) i wzorzec Observer (`CardObserver`).

### 4.2. `game_engine` – boty blackjacka

Moduł `game_engine/bots.py` (eksportowany też przez `game_engine/blackjack_bot.py`).

```mermaid
classDiagram
    direction TB

    class Difficulty {
        <<enumeration>>
        EASY
        MEDIUM
    }
    class BasicStrategy {
        +choose_action(hand, dealer_upcard, legal_actions)$ Action
    }
    class HiLoCounter {
        +int running_count
        +observe(card) None
        +reset() None
        +true_count(decks_remaining) float
    }
    class BlackjackBot {
        +Difficulty difficulty
        +int min_bet
        +int bet_spread
        +choose_bet(view, chips) int
        +choose_action(hand, dealer_upcard, legal_actions) Action
        +observe(card) None
    }

    BlackjackBot --> Difficulty
    BlackjackBot o-- BasicStrategy : policy
    BlackjackBot *-- HiLoCounter : counter
```

Poziomy botów:

| Poziom | Stawka | Decyzje |
| --- | --- | --- |
| EASY | stała: minimalna stawka stołu (10) | `BasicStrategy` |
| MEDIUM | minimalna stawka × liczba jednostek z true count: TC ≤ 1 → 1, dalej część całkowita TC, najwyżej `bet_spread` = 4 (czyli 10–40) | `BasicStrategy` |
| HARD | jak MEDIUM | tabela Q wyuczona offline (`QTablePolicy`) |

- `BasicStrategy` to podręcznikowa tabela dla 6 talii i krupiera stającego na miękkim 17 (pary, ręce miękkie, ręce twarde). Wybiera tylko spośród dozwolonych akcji: gdy double nie jest możliwy, ręka miękka 18+ staje, a pozostałe dobierają.
- `HiLoCounter`: karty 2–6 to +1, 10–A to −1; true count = running count / liczba talii w shoe (co najmniej 0,25).
- `BlackjackBot` przyjmuje politykę decyzji (`policy`): EASY i MEDIUM dostają `BasicStrategy`, HARD – `QTablePolicy.default()`.
- Nazwy z pierwotnego projektu są w module aliasami: `BasicStrategyBot` i `TextbookPolicy` = `BasicStrategy`, `CardCounter` = `HiLoCounter`, `HiLoBettingBot` = `BlackjackBot`.

Krupier nie jest botem – jego zachowanie wynika z zasad (`BlackjackGame.dealer_play()`).
Bot dostaje tylko swoją rękę, odkrytą kartę krupiera i stan shoe (liczba pozostałych kart) – nie widzi zakrytej karty ani kolejnych kart w shoe.

#### Boty HARD – Q-learning (SCRUM-127)

```mermaid
classDiagram
    direction LR

    class QTablePolicy {
        +dict q
        +bool fallback
        +choose_action(hand, dealer_upcard, legal_actions) Action
        +load(path)$ QTablePolicy
        +default()$ QTablePolicy
    }
    class QLearningTrainer {
        +float epsilon_start
        +float epsilon_end
        +float alpha_power
        +list curve
        +play_round(epsilon) None
        +train(episodes, checkpoints, eval_rounds) QTablePolicy
        +to_dict(baseline_return) dict
    }

    QLearningTrainer ..> QTablePolicy : trenuje offline
    QLearningTrainer ..> BlackjackGame : rozgrywa rundy
    BlackjackBot o-- QTablePolicy : poziom HARD
    QTablePolicy ..> BasicStrategy : stan spoza tabeli
```

- **Stan** to ręka i odkryta karta krupiera (2–10, A): para do rozdzielenia (`pair:8:10`), suma twarda albo miękka i to, czy ręka ma jeszcze dwie karty, czyli czy można podwoić (`hard:16:10:first`, `soft:18:6`). Razem ok. 580 stanów. **Akcje**: HIT / STAND / DOUBLE / SPLIT, tylko dozwolone w danej chwili. **Nagroda**: wynik ręki w stawkach początkowych (blackjack +1,5, wygrany double +2); split jest wart sumę obu nowych rąk.
- **Uczenie**: Q-learning jednokrokowy, γ = 1, krok 1 / (liczba odwiedzin)^0,8, ε-greedy z ε malejącym liniowo od 1 do 0,05. Agent gra przy jednym miejscu tymi samymi zasadami i shoe co stoły (`BlackjackGame`), 10 mln rund, ok. 5 minut na zwykłym CPU.
- **True count nie jest częścią stanu** – przy 6 taliach odchylenia strategii od liczenia są małe, a każdy przedział count mnożyłby liczbę stanów i potrzebnych rozdań. Liczenie HARD wykorzystuje tak jak MEDIUM: w wysokości stawki.
- **Trening i wykresy** (z katalogu `backend/`):

  ```bash
  python -m game_engine.qlearning train     # zapisuje game_engine/data/q_table.json
  python -m game_engine.qlearning charts    # rysuje docs/presentation/img/qlearning-*.svg
  ```

  `q_table.json` jest w repo; serwer tylko go wczytuje (raz na proces). Plik zawiera też parametry, krzywą uczenia i liczbę odwiedzin każdej pary stan–akcja.
- **Krzywa uczenia**: po każdym z 25 etapów treningu bot gra zachłannie (bez eksploracji i bez podpowiedzi z podstawowej strategii) 50 tys. rozdań z tego samego, stałego shoe. Mierzymy średni wynik na rozdanie i zgodność z tabelą podstawowej strategii (340 pól: twarde 5–20, miękkie A,2–A,9, pary).
- **Wynik**: tabela zgadza się z podstawową strategią w 325 z 340 pól (96%). Średni wynik po treningu to −0,9% stawki na rozdanie wobec −0,8% podstawowej strategii na tym samym shoe – w granicach szumu pomiaru. Różnice są w polach, gdzie wartości akcji dzielą ułamki procenta (np. 12 przeciw 4, double miękkich rąk, 2,2 i 3,3 przeciw 2), więc do ich rozstrzygnięcia potrzeba znacznie więcej rozdań.

![Strategia wyuczona przez Q-learning obok podstawowej strategii](presentation/img/qlearning-strategy.svg)

![Krzywa uczenia](presentation/img/qlearning-curve.svg)

#### Boty makao i plany na przyszłość

Boty makao (`game_engine/makao_bots.py`) mają wspólny kształt: `choose(game, player)` zwraca ruch (`play`, `draw` albo `wait`), a losowość pochodzi z RNG zasianego seedem gry i numerem ruchu, więc ta sama partia daje te same ruchy botów. `RandomMakaoBot` (EASY), `HeuristicMakaoBot` (MEDIUM) i `IsmctsMakaoBot` (HARD, `game_engine/makao_ismcts.py`) są w v1.0, a fabryką jest funkcja `make_bot`. Turniej botów to `game_engine/makao_tournament.py`. Diagram poniżej to projekt wyjściowy: `BotFactory` i wspólny interfejs `BotStrategy` pozostają planem na przyszłość.

```mermaid
classDiagram
    direction TB

    class BotStrategy {
        <<interface>>
        +choose_move(view, legal_moves) Move
    }
    class BotFactory {
        +create(game_type, difficulty)$ BotStrategy
    }
    class RandomMakaoBot {
        +choose_move(view, legal_moves) Move
    }
    class HeuristicMakaoBot {
        +choose_move(view, legal_moves) Move
        -score(move, view) float
    }
    class ISMCTSMakaoBot {
        +int iterations
        +float exploration
        +choose_move(view, legal_moves) Move
        -determinize(view, rng) MakaoGame
        -select(node) MCTSNode
        -expand(node, game) MCTSNode
        -rollout(game) str
        -backpropagate(node, winner) None
    }
    class MCTSNode {
        +Move move
        +int visits
        +float wins
        +list~MCTSNode~ children
        +ucb1(c) float
    }
    class BotTournament {
        +run(bots, games) dict
    }

    BotFactory ..> BotStrategy : tworzy
    BotStrategy <|.. RandomMakaoBot
    BotStrategy <|.. HeuristicMakaoBot
    BotStrategy <|.. ISMCTSMakaoBot
    ISMCTSMakaoBot ..> MCTSNode
    BotTournament ..> BotStrategy : porównuje
```

| Poziom | Blackjack | Makao |
| --- | --- | --- |
| EASY | w v1.0 (`BlackjackBot`, stała stawka) | w v1.0 (`RandomMakaoBot`: losowa legalna karta, czasem zapomina o „makao”) |
| MEDIUM | w v1.0 (`BlackjackBot`, stawka z Hi-Lo) | w v1.0 (`HeuristicMakaoBot`: zawsze gra, jeśli może, przebija kary, żąda figury lub koloru, który ma w ręce) |
| HARD | jest (`BlackjackBot`, stawka z Hi-Lo, decyzje z `QTablePolicy`) | w v1.0 (`IsmctsMakaoBot`: ISMCTS, 250 iteracji na ruch) |

**Q-learning (blackjack)** jest opisany wyżej (Boty HARD).

**ISMCTS (makao, SCRUM-129).** Bot widzi tylko swoją rękę, stos kart odrzuconych i liczbę kart rywali, więc w każdej iteracji **determinizuje** grę: tasuje karty, których nie widzi (ręce rywali i talię), rozdaje je na nowo przy zachowaniu liczby kart na ręce i rozgrywa partię na kopii (`MakaoGame.clone()` z nowym ziarnem, żeby bot nie znał kolejności po następnym tasowaniu). Iteracja idzie jednym drzewem wspólnym dla wszystkich determinizacji: węzeł to ciąg ruchów, a nie ukryty stan, więc statystyki sumują się z wielu światów. Ruch wybierany jest wg UCB1, w którym zamiast liczby odwiedzin rodzica jest liczba przypadków, gdy dany ruch był dozwolony (w części światów jest nielegalny). Co iterację dochodzi jeden węzeł, partia jest dogrywana losową polityką (do 36 ruchów, potem ocena po liczbie kart na rękach), a wynik wraca w górę drzewa dla gracza, który wykonał dany ruch. Bot gra najczęściej odwiedzony ruch korzenia, nigdy nie zapomina o „makao”, a RNG jest zasiany seedem gry i numerem ruchu, więc ta sama partia daje te same ruchy. Jeden ruch to około 0,1 s przy 250 iteracjach. W turnieju (120 partii na pojedynek, miejsca rotowane) wyniki są w `docs/presentation/makao-tournament.md`; skrypt: `python -m game_engine.makao_tournament`. Poziom trudności można zmieniać liczbą iteracji.

**`BotTournament`** rozgrywałby serię partii bot vs bot i zwracał statystyki (win-rate, średni wynik) – do testów i na prezentację.

**Tryb treningu liczenia kart.** `HiLoCounter` nie zna gry ani botów, więc posłuży jako „wzorzec” do sprawdzania odpowiedzi gracza.

### 4.3. `game_engine` – wyścigi konne

Moduł `game_engine/racing.py`. Symulacja jest algorytmiczna. Taktyka konia (`PacingStrategy`) i zdarzenia losowe (`EventGenerator`) są wydzielone, żeby dało się je osobno testować i podmieniać.

```mermaid
classDiagram
    direction TB

    class RunningStyle {
        <<enumeration>>
        FRONT_RUNNER
        CLOSER
        STALKER
    }
    class TrackCondition {
        <<enumeration>>
        DRY
        WET
        MUDDY
        +speed_modifier(horse) float
    }
    class HorseStats {
        +str id
        +str name
        +int speed
        +int stamina
        +int consistency
        +RunningStyle style
        +TrackCondition preferred_track
        +float top_speed
        +float energy_capacity
        +float steadiness
    }
    class RaceView {
        +float progress
        +int rank
        +int field_size
        +float gap_to_leader
    }
    class RunnerState {
        +HorseStats horse
        +float position
        +float energy
        +float day_form
        +float speed_penalty
        +int penalty_ticks
        +float injury
        +float boost
        +bool finished
        +bool dnf
        +float finish_time
        +speed_at(effort) float
    }
    class RaceSimulator {
        +int seed
        +int distance
        +TrackCondition track
        +draw_day_forms(horses, rng) dict
        +run(horses, day_forms, record) RaceResult
    }
    class PacingStrategy {
        <<interface>>
        +decide(runner, view) float
    }
    class FrontRunnerPacing
    class CloserPacing
    class StalkerPacing
    class RLPacingStrategy {
        <<poza v1.0>>
        +load(path)$ RLPacingStrategy
        +decide(runner, view) float
    }
    class EventGenerator {
        +dict~EventType, float~ base_rates
        +float bad_start_rate
        +roll_start(runner, rng) RaceEvent
        +roll(runner, tick, expected_ticks, rng) RaceEvent
    }
    class EventType {
        <<enumeration>>
        STUMBLE
        BURST
        INJURY
        FALL
        BAD_START
    }
    class RaceEvent {
        +int tick
        +str horse_id
        +EventType type
        +dict effect
        +apply(runner) None
    }
    class RaceResult {
        +list~str~ finishing_order
        +list~str~ dnf
        +dict~str, float~ finish_times
        +list~RaceEvent~ events
        +dict~str, float~ day_forms
        +list~dict~ trajectory
        +to_dict() dict
    }
    class BetType {
        <<enumeration>>
        WIN
        PLACE
        QUINELLA
        EXACTA
        TRIFECTA
    }
    class OddsCalculator {
        +int simulations
        +float margin
        +float min_odds
        +float max_odds
        +compute(horses, track, seed, distance, day_forms) OddsTable
    }
    class OddsTable {
        -list~tuple~ sampled_top3
        +probability(bet_type, selection) float
        +odds_for(bet_type, selection) float
        +win_odds() dict~str, float~
        +place_odds() dict~str, float~
    }
    class BetEvaluator {
        +is_winning(bet_type, selection, result)$ bool
    }

    HorseStats --> RunningStyle
    HorseStats --> TrackCondition
    RunnerState --> HorseStats
    RaceSimulator *-- RunnerState
    RaceSimulator --> TrackCondition
    RaceSimulator --> EventGenerator
    RaceSimulator ..> PacingStrategy : wybiera wg stylu
    RaceSimulator ..> RaceResult : zwraca
    PacingStrategy ..> RaceView
    PacingStrategy <|.. FrontRunnerPacing
    PacingStrategy <|.. CloserPacing
    PacingStrategy <|.. StalkerPacing
    PacingStrategy <|.. RLPacingStrategy
    EventGenerator ..> RaceEvent : tworzy
    RaceEvent --> EventType
    RaceResult o-- RaceEvent
    OddsCalculator ..> RaceSimulator : wiele symulacji
    OddsCalculator ..> OddsTable : zwraca
    OddsTable ..> BetType
    BetEvaluator ..> BetType
    BetEvaluator ..> RaceResult
```

Uwagi do implementacji:

- **Odtwarzalność:** ten sam `seed`, konie, dystans i warunki toru zawsze dają ten sam wynik, łącznie ze zdarzeniami losowymi. Czas biegnie krokami po 2 s, w każdym kroku koń wybiera wysiłek (0,6–1,0 prędkości maksymalnej) wg swojej `PacingStrategy`.
- **Zdarzenia:** szansa zdarzenia zależy od stanu konia (niska `energy` zwiększa szansę potknięcia, wysoka `consistency` zmniejsza szansę każdego zdarzenia). Orientacyjne częstości na konia na wyścig: potknięcie ~10%, zryw ~10%, zły start ~5% (tylko na starcie), kontuzja ~3%, upadek ~1%. `FALL` ustawia `dnf = True`, `INJURY` obniża prędkość do końca biegu. Koń, który nie dobiegnie w limicie kroków, też jest DNF.
- **Kursy:** `OddsCalculator` puszcza 1000 symulacji z seedami pochodnymi od seeda wyścigu, z formą dnia pokazaną graczowi, i zapamiętuje top 3 każdego biegu. Kurs = (1 − marża) / prawdopodobieństwo, marża 10%, w granicach 1,01–100 (wynik, który nie wypadł w żadnej symulacji, dostaje kurs maksymalny). Kursy WIN/PLACE zapisujemy w `RACE.odds_snapshot` i w `RACE_ENTRY`, a zakład zapamiętuje swój kurs w `BET.odds_at_bet`. Liczenie kursów kombinacji przy stawianiu zakładu jest **poza zakresem v1.0 / praca na przyszłość** (silnik ma do tego `OddsTable.odds_for`).
- **`RLPacingStrategy`** – **poza zakresem v1.0 / praca na przyszłość**: trenowana offline na `RaceSimulator`, w runtime tylko inferencja (numpy).

### 4.4. Warstwa Django – serwisy

Serwisy łączą `game_engine` z bazą i portfelem. Widoki DRF tylko walidują żądanie i wołają serwis. Serwisy są modułami z funkcjami (`wallet/services.py`, `blackjack/services.py`, `racing/services.py`, `leaderboard/services.py`); na diagramie pokazane są jako klasy.

Kontrakt endpointów blackjacka (ścieżki, ciała żądań, kody błędów, kształt stołu) jest w [docs/api/blackjack.yaml](api/blackjack.yaml). Widoki i ekrany budujemy według niego; zmiana kontraktu idzie przez PR. Pozostałe endpointy są opisane w schemacie OpenAPI generowanym przez drf-spectacular (`/api/schema/`, Swagger UI pod `/api/docs/`).

Kontrakt endpointów wyścigów (otwarcie wyścigu z kursami, odczyt, zakłady i uruchomienie) jest w [docs/api/racing.yaml](api/racing.yaml). `RacingService` (`backend/racing/services.py`) ma `create_race(user)`, `place_bet(...)` i `run_race(...)`. Seed, dystans, tor, stawka 6 do 8 koni, forma dnia i kursy Monte Carlo (1000 symulacji) wynikają z seeda i są zapisywane razem z wyścigiem. Seed nie jest wysyłany do klienta, bo z nim dałoby się policzyć zwycięzcę.

Kontrakt profilu gracza (odczyt, zmiana nazwy wyświetlanej i zmiana hasła) jest w [docs/api/profile.yaml](api/profile.yaml). Nazwa wyświetlana jest unikalna bez względu na wielkość liter (częściowy indeks w bazie, pusta nazwa jest dozwolona i wtedy ranking pokazuje login), a nikt nie może wziąć cudzego loginu jako nazwy, żeby nie podszywać się pod innego gracza w rankingu. Migracja `0002_unique_display_name` przed założeniem indeksu zmienia powtórzone nazwy: najstarsze konto zostaje przy swojej, pozostałym dopisuje się ich numer. Zmiana hasła wymaga starego hasła, a sesja gracza zostaje ważna.

Zakład WIN lub PLACE (10 do 1000 żetonów, nie więcej niż saldo) powstaje razem z wpisem `bet` w ledgerze w jednej transakcji, więc odrzucone obciążenie nie zostawia zakładu. Kurs zostaje przy zakładzie z chwili jego złożenia. `run_race` blokuje wiersz `RACE` przez `select_for_update()`, a portfel dopiero po nim (ta sama kolejność co w blackjacku). Symulacja biegnie z zapisanego seeda i kolejności torów, wynik, zdarzenia i trajektoria są zapisywane, a wygrane wypłacane wpisem `win` z `bet_id` w tej samej transakcji. Wyścig po biegu ma status `finished`, więc drugie uruchomienie dostaje 409 i nic nie wypłaca. Wypłata to stawka razy kurs zaokrąglona w dół do pełnych żetonów, a koń, który nie ukończył biegu, przegrywa zakłady WIN i PLACE.

`BlackjackService` (`backend/blackjack/services.py`) ma `open_table(user, seat, bot_count, difficulty)`, `get_table(user)`, `place_bet(user, amount)`, `play_action(user, action, hand_index)`, `leave_table(user)` i `table_view(session)`. Gracz ma jeden otwarty stół, więc zamiast `session_id` wystarcza `user`. Każda zmiana stołu blokuje wiersz `GAME_SESSION` przez `select_for_update()` do końca transakcji, a portfel zawsze po nim. Zakład, double, split i wypłata są w ledgerze z `game_round_id` (`bet`, a wypłata jako `win` albo `refund` przy remisie); runda jest rozliczana w tym samym żądaniu, w którym się kończy. Gdy coś się nie uda (niedozwolony ruch, za mało żetonów), nic nie jest zapisywane.

Boty przy stole:

- `open_table` przyjmuje `bot_count` (0–4, domyślnie 0) i `difficulty` (`easy` / `medium`). Boty siadają na najniższych wolnych miejscach, każdy z 1000 żetonów; ich żetony i wspólny running count Hi-Lo są w `GAME_SESSION.state` pod kluczami `bots` i `count`.
- `place_bet` pobiera stawkę gracza, boty stawiają swoje (EASY – minimalna stawka, MEDIUM – wg true count), po czym boty siedzące przed graczem od razu grają podstawową strategią. Po ruchu gracza, który kończy jego ręce, grają boty za nim, potem krupier, i runda jest rozliczana.
- Bot gra double lub split tylko wtedy, gdy stać go na dodatkową stawkę. Ruchy botów trafiają do `GAME_MOVE` z `actor = bot-<miejsce>`.
- Po rozliczeniu boty dostają wypłaty, licznik Hi-Lo jest aktualizowany o wszystkie karty pokazane w rundzie (i zerowany przed rundą, w której shoe jest tasowany), a bot z mniej niż minimalną stawką odchodzi od stołu.
- Widok stołu ma `bots` (żetony botów wg miejsca) i `bot_difficulty`.

`wallet.services`: `open_wallet` (pula startowa przy rejestracji), `post_transaction` / `credit` / `debit` (blokada wiersza portfela i wpis w ledgerze), `claim_daily_bonus` (500 żetonów raz na dzień kalendarzowy, sprawdzane pod blokadą portfela, więc dwa równoległe żądania nie wypłacą dwa razy), `bonus_status` i `wallet_summary` (saldo, wynik z 7 dni bez puli startowej, stan bonusu).

`leaderboard.services.top_players` buduje ranking jednym zapytaniem po portfelach aktywnych kont: 20 największych sald, przy remisie wcześniej założony portfel; wiersz zalogowanego gracza jest oznaczony `is_current_player`.

Historia gier (`GET /api/history`, aplikacja `games`) jest tylko dla zalogowanego gracza i zbiera rozliczone rundy blackjacka i makao (`GAME_ROUND`) i rozliczone zakłady na wyścigi (`BET`) w jedną listę od najnowszych – jednym zapytaniem SQL z `UNION` po obu tabelach, więc sortowanie i stronicowanie robi baza. Stronicowanie: `page`, `page_size` (domyślnie 20, najwyżej 100), opcjonalny filtr `game=blackjack|makao|racing`. Odpowiedź: `{summary: {games, wins, win_rate, staked, paid_out, net}, count, next, previous, results: [{game, id, played_at, stake, payout, result, details}]}`. `played_at` to chwila rozliczenia rundy albo biegu wyścigu, `result` przyjmuje wartości `win`, `loss`, `push`, `blackjack` (zakład wyścigowy: `win` albo `loss`), a `details` zawiera `session_id` i `round_no` dla blackjacka i makao oraz `race_id`, `bet_type`, `horse` i `odds` dla wyścigu. Rundy w toku i zakłady `pending` nie trafiają na listę. `summary` liczy całą historię (z uwzględnieniem filtra `game`), nie tylko bieżącą stronę; `win_rate` to `wins / games`, a za wygraną uznajemy `win` i `blackjack`.

`MakaoService` (`backend/makao/services.py`) ma `start_game(user, fee, bot_count, difficulty)`, `play_cards`, `draw_cards`, `wait_turn`, `leave_game` i `game_view`. Wpisowe (100 do 1000 żetonów) jest pobierane jako transakcja `bet` w tej samej transakcji bazy, która zakłada partię; każdy bot wnosi wirtualnie tyle samo, więc pula to wpisowe razy (liczba botów + 1). Zwycięzca bierze całą pulę: gracz dostaje ją jedną transakcją `win`, a przy wygranej bota nic się już nie księguje, bo wpisowe zostało zapłacone na starcie. Partia to jedna runda w historii. Po zakończeniu sesja zostaje otwarta, żeby ekran mógł pokazać wynik; zamyka ją `leave_game` albo start nowej partii. Wyjście z partii w trakcie zamyka sesję jako `abandoned` i przegrywa wpisowe. Kontrakt jest w [docs/api/makao.yaml](api/makao.yaml). Boty grają od razu po każdym ruchu gracza w tej samej transakcji. Poza zakresem v1.0: `BotFactory` (serwisy tworzą boty bezpośrednio).

```mermaid
classDiagram
    direction TB

    class WalletService {
        +open_wallet(user) Wallet
        +post_transaction(wallet, type, amount, description, game_round, bet) Transaction
        +credit(wallet, type, amount, description, game_round, bet) Transaction
        +debit(wallet, type, amount, description, game_round, bet) Transaction
        +claim_daily_bonus(user) Transaction
        +bonus_status(wallet) dict
        +wallet_summary(wallet) dict
    }
    class BlackjackService {
        +open_table(user, seat, bot_count, difficulty) GameSession
        +get_table(user) GameSession
        +place_bet(user, amount) GameRound
        +play_action(user, action, hand_index) GameRound
        +leave_table(user) GameSession
        +table_view(session) dict
        -bot_bets(table) dict
        -play_bots(table, game_round) None
        -settle(game_round, game, seat, wallet) None
        -settle_bots(table) None
    }
    class RacingService {
        +plan_race(seed, pool) RacePlan
        +create_race(user, seed) Race
        +place_bet(user, race_id, bet_type, entry_id, amount) Bet
        +run_race(user, race_id) Race
        -settle_bets(race, result) None
    }
    class LeaderboardService {
        +top_players(limit, current_user) list
    }

    class BlackjackGame
    class BlackjackBot
    class HiLoCounter
    class RaceSimulator
    class OddsCalculator
    class BetEvaluator

    BlackjackService --> WalletService
    RacingService --> WalletService
    BlackjackService ..> BlackjackGame
    BlackjackService ..> BlackjackBot
    BlackjackService ..> HiLoCounter
    RacingService ..> RaceSimulator
    RacingService ..> OddsCalculator
    RacingService ..> BetEvaluator
```

---

## 5. API (REST)

Wszystkie endpointy zwracają JSON. Uwierzytelnianie to sesja Django (ciasteczko `sessionid`), a każde żądanie POST wymaga nagłówka `X-CSRFToken`. Domyślnie endpoint wymaga zalogowania.

| Metoda i ścieżka | Aplikacja | Dostęp | Opis |
| --- | --- | --- | --- |
| `GET /api/health` | `core` | publiczny | status i wersja (skrót commita) |
| `GET /api/auth/csrf` | `accounts` | publiczny | ustawia ciasteczko CSRF |
| `POST /api/auth/register` | `accounts` | gość | rejestracja, portfel z pulą startową, od razu logowanie |
| `POST /api/auth/login` | `accounts` | publiczny | logowanie loginem lub e-mailem |
| `POST /api/auth/logout` | `accounts` | publiczny | wylogowanie |
| `GET /api/auth/me` | `accounts` | gracz | dane zalogowanego gracza |
| `GET`, `PATCH /api/auth/profile` | `accounts` | gracz | profil: login, nazwa wyświetlana, data dołączenia, saldo; zmiana nazwy wyświetlanej (unikalna bez względu na wielkość liter) |
| `POST /api/auth/password` | `accounts` | gracz | zmiana hasła (wymaga starego hasła), sesja gracza zostaje ważna |
| `GET /api/wallet` | `wallet` | gracz | saldo, wynik z 7 dni, stan bonusu |
| `GET`, `POST /api/wallet/bonus` | `wallet` | gracz | stan bonusu dziennego / odebranie bonusu (409, gdy już odebrany) |
| `GET /api/wallet/transactions` | `wallet` | gracz | historia transakcji od najnowszych; filtr `type`, `days` (1–90, wtedy bez stronicowania) |
| `GET /api/leaderboard` | `leaderboard` | publiczny | top 20 graczy wg salda |
| `GET /api/history` | `games` | gracz | historia rozliczonych gier (blackjack, makao i wyścigi) z podsumowaniem |
| `GET`, `POST /api/blackjack/table` | `blackjack` | gracz | stan otwartego stołu / otwarcie stołu (`seat`, `bot_count`, `difficulty`) |
| `POST /api/blackjack/table/bet` | `blackjack` | gracz | stawka i rozdanie |
| `POST /api/blackjack/table/{hit,stand,double,split}` | `blackjack` | gracz | ruch na ręce, która ma turę |
| `POST /api/blackjack/table/leave` | `blackjack` | gracz | zamknięcie stołu między rundami |
| `GET`, `POST /api/makao/game` | `makao` | gracz | stan otwartej partii / start partii (`fee` od 100 do 1000, `bot_count` od 1 do 3, `difficulty` easy, medium lub hard); wpisowe schodzi w tej samej transakcji |
| `POST /api/makao/game/play` | `makao` | gracz | zagranie jednej lub kilku kart tej samej figury (`cards`, `demand` po walecie lub asie, `makao`); w odpowiedzi są też ruchy botów |
| `POST /api/makao/game/{draw,wait}` | `makao` | gracz | dobranie karty lub kary / czekanie po czwórce |
| `POST /api/makao/game/leave` | `makao` | gracz | zamknięcie partii; wyjście przed końcem traci wpisowe |
| `POST /api/racing/races` | `racing` | gracz | nowy wyścig z polem startowym i kursami |
| `GET /api/racing/races/{id}` | `racing` | gracz | wyścig gracza (po biegu z wynikiem, zdarzeniami i trajektorią) |
| `POST /api/racing/races/{id}/bets` | `racing` | gracz | zakład WIN lub PLACE |
| `POST /api/racing/races/{id}/run` | `racing` | gracz | bieg i rozliczenie zakładów (409 przy drugim uruchomieniu) |
| `GET /api/schema/`, `/api/docs/` | – | publiczny | schemat OpenAPI i Swagger UI |
| `/admin/` | Django Admin | administrator | panel administracyjny |

---

## 6. Frontend

React SPA (Vite + TypeScript, React Router). Klient API wysyła ciasteczka sesji i nagłówek CSRF; w produkcji nginx serwuje zbudowaną aplikację, a każdą nieznaną ścieżkę oddaje do `index.html`.

| Ścieżka | Ekran | Dostęp |
| --- | --- | --- |
| `/` | strona główna | publiczny |
| `/rejestracja` | rejestracja | publiczny |
| `/logowanie` (alias `/login`) | logowanie | publiczny |
| `/lobby` | lobby gracza: saldo, karty gier, panel boczny | gracz |
| `/portfel` | portfel: saldo, bonus dzienny, wynik z 7 dni, historia transakcji | gracz |
| `/gry/blackjack` | otwarcie stołu blackjacka (wybór miejsca) | gracz |
| `/gry/blackjack/stol` | stół blackjacka | gracz |
| `/gry/makao` | otwarcie partii makao (wpisowe, liczba i poziom botów) | gracz |
| `/gry/makao/stol` | stół makao | gracz |
| `/ranking` | ranking graczy (top 20 według salda) | publiczny |
| `/gry/wyscigi` | wyścigi: pole startowe i kursy, obstawianie | gracz |
| `/gry/wyscigi/:raceId` | wyścig: zakład, bieg i wynik | gracz |
| `/historia` | historia gier ze statystykami i filtrem gry | gracz |
| `*` | strona 404 | publiczny |

Strony gracza są za `ProtectedRoute` – niezalogowany użytkownik trafia na logowanie.

**Poza zakresem frontendu v1.0 / praca na przyszłość:** tryb treningu liczenia kart. Wszystko inne ma ekran albo jest dostępne przez API (sekcja 5).

---

## 7. Poza zakresem v1.0 / praca na przyszłość

| Element | Gdzie opisany |
| --- | --- |
| `BotFactory` i wspólny interfejs `BotStrategy` | 4.2, 4.4 |
| Wzorzec Observer dla odkrytych kart (`CardObserver`) | 4.1 |
| Tryb treningu liczenia kart | Ustalenia – blackjack, 2.2, 4.2 |
| Komentarze botów przy stole | Ustalenia – AI botów |
| Zakłady kombinowane QUINELLA, EXACTA, TRIFECTA w API i modelu `Bet` | Ustalenia – wyścigi, 3, 4.3 |
| `RLPacingStrategy` (taktyka konia z RL) | Ustalenia – wyścigi, 4.3 |
| Konfiguracja parametrów gry z panelu administracyjnego | 2.3 |
| Edycja profilu: zmiana nazwy wyświetlanej i hasła | 2 |
| Ekrany frontendu: wyścigi, ranking, historia gier, profil, wybór botów | 6 |
