# Test ręczny: wyścigi konne

Scenariusz do przejścia na serwerze deweloperskim po każdym wdrożeniu, które dotyka wyścigów, kursów albo portfela (SCRUM-116). Sprawdza losowanie wyścigu, kursy, zakłady Wygrana i Top 3, bieg wyścigu, rozliczenie wypłat i historię.

## Jak to działa i czego się spodziewać

Wyścig jest losowany na serwerze z ziarna: dystans, tor, stawka koni, forma dnia i kursy wynikają z niego, a sam bieg symuluje się raz, w chwili startu. Wyniku nie da się przewidzieć, więc przypadki sprawdzają zasady i rachunek, a nie to, który koń wygra. Te same zasady mają testy automatyczne (`backend/racing/tests/`, `backend/game_engine/tests/test_racing.py`), tu sprawdzasz je na żywym serwerze i w ekranie.

Zasady: w wyścigu jest od 6 do 8 koni, dystans to 1200, 1600, 2000 albo 2400 m, tor jest suchy, mokry albo błotnisty. Kursy są dziesiętne i zawierają stawkę: kurs 3,5 na stawkę 100 płaci 350. Kursy mieszczą się między 1,01 a 100 i mają 10 procent marży. Stawka od 10 do 1 000 żetonów. Wypłatę zaokrągla się w dół do pełnego żetonu. Wygrana wygrywa tylko pierwszy koń, Top 3 wygrywa koń z pierwszej trójki. Koń, który nie ukończył biegu, przegrywa oba rodzaje zakładu.

## Środowisko i przygotowanie

| Co | Wartość |
| --- | --- |
| Adres | `https://zerorisk.swedencentral.cloudapp.azure.com` |
| Wersja do testu | skrót commita ze stopki strony; musi się zgadzać z `version` w `/api/health` |
| Konto testowe | `qa_<inicjały>` z `docs/qa/login.md` (część A3), saldo co najmniej 1 000 żetonów |
| Podgląd wyścigu | w nowej karcie przeglądarki, zalogowany: `<adres>/api/racing/races/<numer>` (numer jest w adresie ekranu wyścigu) |

Przed każdym przypadkiem zanotuj saldo z paska u góry. Pełną listę transakcji pokazuje ekran Portfel (`/portfel`).

## Przypadki

### R1. Losowanie wyścigu

Wejdź w Lobby, kafelek Wyścigi konne, Graj (`/gry/wyscigi`).

**Oczekiwane:** po chwili (symulacja kursów trwa około sekundy) przekierowanie na `/gry/wyscigi/<numer>`. Karta wyścigu pokazuje dystans (jedna z czterech wartości), tor i liczbę koni od 6 do 8. Tabela koni ma kolor, styl biegu, ulubiony tor, paski szybkości, wytrzymałości i regularności, formę dnia oraz kursy Wygrana i Top 3. Saldo się nie zmienia.

### R2. Kursy

W tabeli koni porównaj kursy.

**Oczekiwane:** każdy kurs mieści się między 1,01 a 100. Kurs Top 3 konia nie jest wyższy niż jego kurs Wygrana. Suma odwrotności kursów Wygrana (1 podzielone przez kurs, dla wszystkich koni) wychodzi nieco powyżej 1 (zwykle od 1,0 do 1,2, bo kursy mają marżę, a skrajne są obcinane).

### R3. Wyścig zostaje po odświeżeniu

Odśwież stronę (F5), potem otwórz ten sam adres w nowej karcie.

**Oczekiwane:** ten sam wyścig z tymi samymi koniami i kursami, nie nowe losowanie. Przycisk "Losuj nowy wyścig" tworzy inny wyścig z innym numerem.

### R4. Cudzy i nieistniejący wyścig

Zmień numer w adresie na dużo większy (np. 999999) albo na numer wyścigu innego gracza.

**Oczekiwane:** ekran z komunikatem o braku wyścigu. Wyścig innego gracza jest niedostępny (404, bez ujawniania, że istnieje).

### R5. Limity zakładu

Kliknij kurs Wygrana jednego konia i wpisz kolejno stawkę 9, 1001 oraz kwotę wyższą niż saldo.

**Oczekiwane:** za każdym razem błąd, zakład nie powstaje, saldo bez zmian. Stawki 10 i 1000 (przy wystarczającym saldzie) są przyjęte.

### R6. Postawienie zakładu

Kliknij kurs Wygrana (albo Top 3) wybranego konia, wpisz 100 i kliknij "Postaw zakład".

**Oczekiwane:** saldo spada o 100 od razu. Zakład pojawia się na liście postawionych z koniem, rodzajem, stawką, kursem i możliwą wypłatą. W Portfelu jest transakcja `bet` na minus 100.

### R7. Wiele zakładów i kurs z chwili zakładu

Postaw ten sam rodzaj zakładu dwa razy na tego samego konia, a potem trzeci zakład na innego konia (Top 3).

**Oczekiwane:** każdy zakład to osobny wpis i osobna transakcja, saldo spada o sumę stawek. Każdy zakład trzyma kurs z chwili postawienia.

### R8. Start wyścigu i animacja

Kliknij "Start wyścigu". W trakcie sprawdź prędkość x1, x2, x4 i "Pomiń do wyniku".

**Oczekiwane:** konie biegną po torach, widać zdarzenia (zryw, potknięcie, upadek i tym podobne), kolejność na żywo i postęp. Saldo w górnym pasku zmienia się dopiero na ekranie wyniku (wypłaty nie pojawiają się w trakcie animacji).

### R9. Wynik i rozliczenie

Po zakończeniu biegu sprawdź ekran wyniku.

**Oczekiwane:** podium z pierwszą trójką i tabela z czasami. Każdy zakład ma status Wygrany albo Przegrany. Zakład Wygrana wygrywa tylko dla zwycięzcy, Top 3 dla każdego konia z podium. Wypłata to stawka razy kurs z chwili zakładu, zaokrąglona w dół (np. stawka 33 i kurs 2,5 dają 82, stawka 100 i kurs 3,5 dają 350). Przegrany zakład ma wypłatę 0.

### R10. Zgodność salda z wypłatami

Po wyścigu porównaj saldo przed pierwszym zakładem i po wyniku.

**Oczekiwane:** saldo po wyścigu równa się saldu sprzed zakładami minus suma stawek plus suma wypłat zakładów wygranych. Bilans wyścigu na ekranie wyniku jest taki sam. W Portfelu każdy wygrany zakład ma osobną transakcję `win`, przegranych nie ma.

### R11. Koń, który nie ukończył

Powtarzaj wyścigi (stawka 10 na kilka koni), aż któryś koń zaliczy upadek albo kontuzję i nie ukończy biegu.

**Oczekiwane:** taki koń ma w wynikach status "nie ukończył", bez miejsca i czasu. Zakłady na niego (Wygrana i Top 3) są przegrane.

### R12. Wyścig tylko raz

Otwórz ten sam wyścig w dwóch kartach i w obu kliknij "Start wyścigu" (w drugiej już po biegu z pierwszej).

**Oczekiwane:** druga karta pokazuje, jak wyścig się skończył (wynik), bez błędu i bez drugiego biegu. Saldo nie zmienia się po raz drugi: stawki nie są pobierane ponownie, wypłaty nie są powtarzane. Serwer odrzuca ponowny start i zakład na zakończony wyścig (409).

### R13. Powtórka i odświeżenie po wyścigu

Na ekranie wyniku kliknij "Obejrzyj powtórkę", potem odśwież stronę.

**Oczekiwane:** powtórka pokazuje ten sam bieg (te same zdarzenia i kolejność). Po odświeżeniu wyścig otwiera się od razu na wyniku, a wypłaty nie są liczone drugi raz.

### R14. Historia i ranking

Po kilku wyścigach wejdź na `/historia`, ustaw filtr na wyścigi. Sprawdź też `/ranking`.

**Oczekiwane:** każdy zakład ma datę, stawkę, wypłatę i wynik zgodne z ekranem wyniku, a podsumowanie na górze zgadza się z listą. Twoje saldo w rankingu zgadza się z paskiem u góry (wiersz gracza jest wyróżniony).

## Zapis wyniku

| Przypadek | OK / błąd | Uwagi |
| --- | --- | --- |
| R1 | | |
| R2 | | |
| R3 | | |
| R4 | | |
| R5 | | |
| R6 | | |
| R7 | | |
| R8 | | |
| R9 | | |
| R10 | | |
| R11 | | |
| R12 | | |
| R13 | | |
| R14 | | |

Każdy błąd zgłoś w Jirze jako Zadanie z numerem przypadku, skrótem commita ze stopki i zrzutem ekranu.
