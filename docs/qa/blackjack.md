# Test ręczny: blackjack

Scenariusz do przejścia na serwerze deweloperskim po każdym wdrożeniu, które dotyka blackjacka, portfela albo ekranu stołu (SCRUM-91). Sprawdza zasady stołu: wypłata 3:2, remis, podwojenie, rozdzielanie (w tym asów), tasowanie talii oraz boty.

## Jak to działa i czego się spodziewać

Karty na serwerze są losowe, więc część przypadków (blackjack, rozdzielanie asów) trzeba "złapać" w trakcie gry. Graj stawką 10 i nie zatrzymuj się na jednej rundzie. Te same zasady mają osobne testy automatyczne na ustalonych taliach (`backend/game_engine/tests/test_blackjack.py`, `backend/blackjack/tests/test_api.py`, `backend/blackjack/tests/test_moves.py`), więc tu sprawdzasz, że działają także na żywym serwerze i w ekranie.

Reguły stołu: talia 6 x 52 kart, krupier dobiera do 17 i staje na miękkim 17, blackjack płaci 3:2 (w dół do pełnego żetonu), jeden split (bez ponownego rozdzielania), podwojenie na pierwszych dwóch kartach (także po splicie), bez ubezpieczenia i poddania się. Stawka od 10 do 1 000 żetonów.

## Środowisko i przygotowanie

| Co | Wartość |
| --- | --- |
| Adres | `https://zerorisk.swedencentral.cloudapp.azure.com` |
| Wersja do testu | skrót commita ze stopki strony; musi się zgadzać z `version` w `/api/health` |
| Konto testowe | `qa_<inicjały>`, utworzone w scenariuszu `docs/qa/login.md` (część A3), z saldem co najmniej 1 000 żetonów |
| Podgląd stanu stołu | w nowej karcie przeglądarki, zalogowany: `<adres>/api/blackjack/table` (odpowiedź JSON z kartami, fazą i stanem talii) |

Jak zapisywać wynik: przed każdym przypadkiem zanotuj saldo z paska u góry, po rundzie sprawdź je ponownie. Pełną listę transakcji pokazuje ekran Portfel (`/portfel`).

## Przypadki

### B1. Otwarcie stołu

1. Wejdź w Lobby, kafelek Blackjack, Graj (`/gry/blackjack`).
2. Wybierz miejsce 3, zero botów, kliknij start.

**Oczekiwane:** ekran stołu z jednym miejscem gracza, faza zakładu ("Postaw zakład, aby zacząć rundę"). W `/api/blackjack/table` pole `phase` ma wartość `betting`, `round` to 0.

### B2. Limity zakładu

Na stole w fazie zakładu wpisz kolejno stawkę 9, 1001 oraz kwotę wyższą niż saldo.

**Oczekiwane:** za każdym razem komunikat o błędzie, karty nie są rozdane, saldo bez zmian. Stawka 10 i stawka 1000 (przy wystarczającym saldzie) są przyjęte.

### B3. Rozdanie i pobranie stawki

Postaw 100 i kliknij "Rozdaj karty".

**Oczekiwane:** saldo spada o 100 od razu. Gracz ma dwie odkryte karty, krupier jedną odkrytą i jedną zakrytą. W Portfelu jest transakcja `bet` na minus 100.

### B4. Blackjack płaci 3:2

Graj stawką 100, aż rozdanie da Ci As i figurę lub dziesiątkę (naturalny blackjack). Powtórz z stawką 15.

**Oczekiwane:** runda kończy się od razu po rozdaniu. Stawka 100: wypłata 250, saldo rośnie netto o 150. Stawka 15: wypłata 37 (zysk 22, połówka żetonu przepada). W Portfelu transakcja `win` na plus 250 (albo 37).

### B5. Blackjack krupiera

Gdy krupier ma blackjacka, a Ty nie, runda kończy się przed Twoim ruchem, stawka przepada (transakcji `win` nie ma). Gdy blackjack mają obie strony, stawka wraca (`refund`, wypłata równa stawce).

**Oczekiwane:** zgodnie z opisem. Przy blackjacku krupiera nie możesz już dobrać ani podwoić.

### B6. Remis

Graj, aż Ty i krupier skończycie z tą samą sumą (bez blackjacków).

**Oczekiwane:** wynik "remis", stawka wraca w całości, w Portfelu transakcja `refund` równa stawce, saldo takie jak przed rundą.

### B7. Podwojenie

Na rozdaniu z dwóch kart (najlepiej suma 10 albo 11) kliknij "Podwój".

**Oczekiwane:** saldo spada o kolejną stawkę, dostajesz dokładnie jedną kartę i ręka kończy się sama. Wygrana płaci 4 razy stawka początkowa (stawka 100: wypłata 400, zysk 200), przegrana zabiera obie stawki. Po dobraniu trzeciej karty przycisk "Podwój" jest już niedostępny.

### B8. Rozdzielanie pary

Na rozdaniu z parą o tej samej wartości (np. 8 i 8, ale też król i dziesiątka) kliknij "Rozdziel".

**Oczekiwane:** powstają dwie ręce, druga stawka pobrana z salda. Grasz je po kolei, każda ma osobny wynik i osobną wypłatę. Para różnych wartości (np. 9 i 10) nie ma przycisku "Rozdziel". Na rękach po splicie nie ma drugiego "Rozdziel" (bez ponownego rozdzielania), ale "Podwój" jest dostępne na dwóch kartach.

### B9. Rozdzielenie asów

Graj, aż dostaniesz parę asów, i kliknij "Rozdziel".

**Oczekiwane:** każda ręka dostaje dokładnie jedną kartę i obie kończą się same, bez dobierania. 21 z asa i figury po splicie jest zwykłą wygraną 1:1 (stawka 100: wypłata 200), nie blackjackiem 3:2.

### B10. Zasady krupiera

Po Twoim "Stój" obserwuj krupiera przez kilka rund.

**Oczekiwane:** krupier dobiera, dopóki ma mniej niż 17, i staje na 17 (także na miękkim 17, np. As i 6). Gdy wszystkie Twoje ręce przegrały (przekroczone 21), krupier nie dobiera kart.

### B11. Przekroczenie 21

Dobieraj ("Dobierz"), aż suma przekroczy 21.

**Oczekiwane:** ręka przegrywa od razu, stawka przepada, przy jednej ręce runda się rozlicza bez dobierania krupiera.

### B12. Tasowanie talii

Usiądź przy stole z 4 botami (szybciej zużywa talię) i graj stawką 10. Co kilka rund odświeżaj `/api/blackjack/table` i patrz na pole `shoe`.

**Oczekiwane:** `shoe.remaining` maleje od 312. Gdy z talii wyjdzie około 234 kart (75 procent, zostaje mniej niż 78), następna runda zaczyna się od przetasowania: `shoe.reshuffled` jest `true`, a `remaining` wraca w okolice 312 minus karty rozdane w tej rundzie. W następnej rundzie `reshuffled` jest znów `false`.

### B13. Odświeżenie w trakcie rundy

W środku rundy (po rozdaniu, przed "Stój") odśwież stronę (F5).

**Oczekiwane:** ten sam stół, te same karty i ten sam ruch do wykonania. Nie ma ponownego rozdania ani drugiego pobrania stawki.

### B14. Boty

Odejdź od stołu, otwórz nowy z 2 botami poziomu MEDIUM i zagraj kilka rund. Potem powtórz to samo z poziomem HARD.

**Oczekiwane:** boty zajmują najniższe wolne miejsca, grają same w kolejności miejsc (przed Tobą i po Tobie), przy każdym widać karty, stawkę, wynik i żetony. Bot MEDIUM dobiera stawkę według liczenia kart, a odznaka "Stawka x3" pokazuje podwyższoną stawkę. Bot bez żetonów na minimalną stawkę odchodzi od stołu po rozliczeniu rundy, jego ręka z tej rundy zostaje widoczna.

Bot HARD jest wybieralny (karta nie jest wyszarzona), nagłówek stołu pokazuje jego poziom, stawkę dobiera jak MEDIUM, a ruchy bierze z tabeli wyuczonej Q-learningiem. Tabela zgadza się z podstawową strategią w 96 procentach pól, więc zwykle gra tak samo (dobiera na 12 przy dziesiątce krupiera, staje na 17 i wyżej, podwaja 11 przy szóstce). Pojedyncze odchylenia od podstawowej strategii są normalne i nie są błędem. Przez 10 rund przy stole nie ma błędów serwera ani zawieszonej kolejki, bo każdy bot zawsze wykonuje swój ruch.

### B15. Odejście od stołu

1. W trakcie rundy kliknij "Odejdź od stołu".
2. Dokończ rundę i kliknij ponownie.

**Oczekiwane:** w trakcie rundy odejście jest odrzucone (najpierw trzeba dokończyć rundę). Po rozliczeniu stół się zamyka, a rozegrane rundy zostają w historii.

### B16. Zgodność portfela i historii

Po serii rund porównaj trzy miejsca.

**Oczekiwane:** saldo z paska równa się sumie wszystkich transakcji w Portfelu (pula startowa 5 000 plus bonus plus wygrane i zwroty minus stawki). Na ekranie Historia (`/historia`) każda runda ma poprawną stawkę, wypłatę i wynik (wygrana, przegrana, remis, blackjack), a podsumowanie na górze zgadza się z listą.

## Zapis wyniku

| Przypadek | OK / błąd | Uwagi |
| --- | --- | --- |
| B1 | | |
| B2 | | |
| B3 | | |
| B4 | | |
| B5 | | |
| B6 | | |
| B7 | | |
| B8 | | |
| B9 | | |
| B10 | | |
| B11 | | |
| B12 | | |
| B13 | | |
| B14 | | |
| B15 | | |
| B16 | | |

Każdy błąd zgłoś w Jirze jako Zadanie z numerem przypadku, skrótem commita ze stopki i zrzutem ekranu.
