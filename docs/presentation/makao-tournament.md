# Turniej botów Makao

Wyniki rozgrywek bot przeciwko botowi na tym samym silniku `MakaoGame`. Każdy pojedynek to 120 partii z ziarnami od 0 do 119, a miejsca graczy są obracane, więc żaden bot nie ma stałej przewagi pierwszego ruchu. HARD gra z 250 iteracjami ISMCTS na ruch.

Odtworzenie wyników (około 6 minut na dwóch rdzeniach, tabela pojawia się na ekranie; opcja `--output plik.md` zapisuje ją do pliku):

```
cd backend
python -m game_engine.makao_tournament --games 120 --workers 2
```

| Pojedynek | Partii | Wygrane (udział) | Uczciwy udział |
| --- | --- | --- | --- |
| EASY vs MEDIUM | 120 | EASY 23 (19%), MEDIUM 97 (81%) | 50% na gracza |
| EASY vs HARD | 120 | EASY 12 (10%), HARD 108 (90%) | 50% na gracza |
| MEDIUM vs HARD | 120 | MEDIUM 45 (38%), HARD 75 (62%) | 50% na gracza |
| 2x MEDIUM vs HARD | 120 | 2x MEDIUM 65 (54%), HARD 55 (46%) | 33% na gracza |
| EASY vs MEDIUM vs HARD | 120 | EASY 13 (11%), MEDIUM 56 (47%), HARD 51 (42%) | 33% na gracza |
| 3x MEDIUM vs HARD | 120 | 3x MEDIUM 67 (56%), HARD 53 (44%) | 25% na gracza |

W wierszach z kilkoma botami tego samego poziomu liczba wygranych jest wspólna dla wszystkich takich botów, więc ich uczciwy udział to liczba botów razy udział na gracza (na przykład 2 boty MEDIUM razem 67%).

## Jak to czytać

- **Drabinka siły jest wyraźna.** HARD wygrywa z EASY w 90% partii, a MEDIUM z EASY w 81%. W pojedynku jeden na jednego HARD wygrywa z MEDIUM w 62% partii przy uczciwym udziale 50%.
- **Przy kilku graczach wygrywa też los.** W partii z trzema lub czterema graczami o wyniku mocno decydują karty, a boty nie grają przeciwko jednemu rywalowi. HARD ma tam 42 do 46% wygranych przy uczciwym udziale 25 do 33%, czyli wyraźnie więcej niż przypadkowy gracz, ale nie przewyższa o dużo najlepszego z pozostałych botów (w partii EASY, MEDIUM i HARD różnica między MEDIUM a HARD mieści się w błędzie próby: 56 i 51 wygranych na 120).
- Błąd statystyczny przy 120 partiach wynosi około 5 punktów procentowych, więc różnice rzędu kilku punktów nie są wiarygodne.

## Dlaczego tak

ISMCTS wybiera ruch po setkach symulacji na losowo dolosowanych kartach rywali, ale symulacje dogrywa losową polityką, a dobry ruch w Makao często zależy od kart, których bot nie widzi. Sprawdziłem też wariant z symulacjami według reguł podobnych do MEDIUM: w pojedynku z MEDIUM dał 64% wygranych zamiast 63%, a działał wolniej, więc zostawiłem prostszą, losową politykę. Więcej iteracji też niewiele dawało (600 iteracji przeciw dwóm botom MEDIUM: 42% wygranych zamiast 40%). Dalsza poprawa wymagałaby lepszego modelu ukrytych kart rywali niż równomierne losowanie.
