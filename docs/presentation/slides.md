---
marp: true
lang: pl
paginate: true
title: ZeroRisk v1.0
---

<!--
Slajdy w formacie Marp: podgląd w VS Code (rozszerzenie „Marp for VS Code”),
eksport do PDF/PPTX: npx @marp-team/marp-cli docs/presentation/slides.md --pdf
Scenariusz pokazu na żywo: docs/presentation/demo-script.md
-->

# ZeroRisk

### Kasyno bez ryzyka – gra wyłącznie wirtualnymi żetonami

Projekt zespołowy UG 2026/27 · wersja 1.0 · 12 grudnia 2026

Patryk Matysiewicz · Fabian Staszkiewicz · Dominik Serafin

---

## Problem

- Hazard na prawdziwe pieniądze to ryzyko finansowe i uzależnienia.
- Wiele serwisów hazardowych działa w Polsce nielegalnie – gracz ryzykuje odpowiedzialność prawną i utratę pieniędzy.
- Osoby, które lubią **sam przebieg gry i strategię**, nie mają legalnej i bezpiecznej alternatywy.

**ZeroRisk:** te same emocje, zero prawdziwych pieniędzy – 5 000 żetonów na start, codzienny bonus, ranking.

---

## Co zbudowaliśmy w v1.0

| Obszar | Funkcje |
| --- | --- |
| Konto i portfel | rejestracja i logowanie, 5 000 żetonów na start, bonus dzienny 500, historia transakcji, wynik z 7 dni |
| Blackjack | stół z 6-taliowym shoe, hit / stand / double / split, wypłata 3:2 |
| Boty AI | 1–4 boty przy stole, poziomy EASY i MEDIUM, liczenie kart Hi-Lo |
| Wyścigi konne | symulacja biegu, kursy WIN / PLACE z Monte Carlo, zakłady i rozliczenie |
| Rywalizacja | ranking top 20, historia gier ze statystykami |
| Infrastruktura | HTTPS na Azure, automatyczny deploy z `main`, nocne kopie bazy |

---

## Architektura

```
React + TypeScript (Vite)  ──/api──▶  Django + DRF  ──▶  PostgreSQL (JSONB)
                                        │
                                        └── game_engine (czysty Python, bez Django)
                                             blackjack · boty · symulator wyścigów
```

- **Aplikacje Django:** `accounts`, `wallet`, `games`, `blackjack`, `racing`, `leaderboard`
- **`game_engine` nie importuje Django** – reguły gier i boty testujemy jak zwykłe biblioteki.
- Stan stołu blackjacka żyje w `GameSession.state` (JSONB) – odświeżenie strony przywraca grę.
- Kontrakty API w OpenAPI (`docs/api/*.yaml`), Swagger pod `/api/docs/`.

---

## Portfel – żetony, które się zawsze zgadzają

- Każda zmiana salda to **transakcja w księdze** (zakład, wygrana, zwrot, bonus) z saldem po operacji.
- `CHECK balance >= 0` w bazie – saldo nie zejdzie poniżej zera nawet przy błędzie w kodzie.
- `transaction.atomic()` + `select_for_update()` – równoległe zakłady nie „rozmnażają” żetonów.
- Testy współbieżności: równoległe obciążenia nigdy nie schodzą poniżej 0, podwójne odebranie bonusu płaci raz.

---

## Blackjack – reguły stołu

- Shoe z **6 talii**, tasowanie po karcie cięcia (~75%) – dzięki temu liczenie kart ma sens.
- Krupier staje na miękkim 17, **blackjack płaci 3:2**, krupier sprawdza blackjacka.
- Double na dowolnych dwóch kartach, jeden split (rozdzielone asy dostają po jednej karcie).
- Silnik `BlackjackGame` jest deterministyczny przy znanym ziarnie – testy na ustalonych rozdaniach (`Deck.from_cards`).
- Każdy ruch zapisany w `GAME_MOVE` – gracza i botów.

---

## Boty AI przy stole

| | EASY | MEDIUM |
| --- | --- | --- |
| Decyzje | podstawowa strategia (tabela dla 6 talii, S17) | podstawowa strategia |
| Stawka | zawsze minimalna | według **true count Hi-Lo** (1–4 jednostki) |

- Boty zajmują wolne miejsca i grają same, w kolejności miejsc – przed graczem i po nim.
- Żetony botów są tylko w stanie gry; bot bez żetonów **odchodzi od stołu**.
- Liczą wyłącznie odkryte karty – jak człowiek przy stole. Gracz „widzi” liczenie po rosnących stawkach.

---

## Wyścigi konne – symulacja

- Koń ma statystyki (szybkość, wytrzymałość, regularność), **styl biegu** (front runner / stalker / closer) i ulubioną nawierzchnię.
- Każdy bieg: forma dnia, stan toru (suchy / mokry / błotnisty), zmęczenie i **losowe zdarzenia** (potknięcie, zryw, kontuzja, upadek, zły start).
- Ten sam seed → ten sam bieg, co do zdarzenia – wyścig można odtworzyć i przetestować.

---

## Wyścigi konne – kursy i zakłady

- **Kursy z Monte Carlo:** 1 000 symulacji biegu przed startem → prawdopodobieństwa WIN i PLACE (top 3) z marżą 10%.
- Zakład zapamiętuje kurs z chwili postawienia; stawka schodzi z portfela w tej samej transakcji.
- Bieg i rozliczenie w jednej transakcji: wygrane wypłacane raz, nawet przy równoległych żądaniach.
- Trajektoria biegu zapisana do animacji na ekranie.

---

## Ranking i historia gier

- **Ranking:** top 20 graczy według salda, publiczny, z wyróżnieniem zalogowanego gracza.
- **Historia gier:** rundy blackjacka i zakłady wyścigowe na jednej liście (SQL `UNION`), od najnowszych, ze stronicowaniem.
- Podsumowanie: liczba gier, procent wygranych, postawione i wypłacone żetony, wynik netto.

---

## Jak pracowaliśmy

- **Scrum, 4 sprinty** w Jirze: Inicjalizacja i MVP → Portfel i blackjack → Blackjack z botami → Wyścigi i oddanie v1.0.
- Każde zadanie = gałąź `typ/SCRUM-xx-…` + Pull Request; klucz Jiry w każdym commicie (sprawdza CI).
- Ochrona `main`: review innej osoby, zielone CI, rozwiązane wątki, historia liniowa (*rebase and merge*).
- **Definition of Done** w repozytorium – checklisty w każdym PR.

---

## Jakość i wdrożenie

- **CI (GitHub Actions):** ruff, `manage.py check`, kontrola migracji, ponad 500 testów backendu; oxlint, typecheck, Vitest i build frontendu.
- **CD:** każdy merge do `main` wdraża aplikację na VPS w Azure (Docker Compose), wersja = skrót commita widoczny na stronie.
- **HTTPS** z certyfikatem Let's Encrypt i automatycznym odnawianiem, ciasteczka sesji i CSRF z flagą `Secure`.
- **Kopie zapasowe:** nocny `pg_dump`, 7 dni wstecz, sprawdzona procedura odtwarzania.

---

## Pokaz na żywo

1. Rejestracja → 5 000 żetonów, bonus dzienny
2. Blackjack z botami MEDIUM – double, split, rozliczenie
3. Wyścig: kursy, zakład, przebieg, wypłata
4. Ranking i historia gier

*Scenariusz: `docs/presentation/demo-script.md`*

---

## Co dalej

- **Makao** z botami (ISMCTS) – zaprojektowane w architekturze, poza zakresem v1.0.
- Bot blackjacka uczony **Q-learningiem** i porównanie z podręcznikową strategią.
- Poziom trudności HARD i **tryb treningu liczenia kart**.
- Więcej typów zakładów wyścigowych (np. kolejność na mecie).

---

# Dziękujemy

### Pytania?

Repozytorium: dokumentacja w `README.md` i `docs/` · API: `/api/docs/`
