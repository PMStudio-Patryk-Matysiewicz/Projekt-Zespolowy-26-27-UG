# Test ręczny: logowanie i wylogowanie

Scenariusz do przejścia na serwerze deweloperskim po każdym wdrożeniu, które dotyka kont, sesji albo ekranu logowania. Część A sprawdza API z PowerShella, część B ekran logowania (SCRUM-65).

## Środowisko i przygotowanie

| Co | Wartość |
| --- | --- |
| Adres | `https://zerorisk.swedencentral.cloudapp.azure.com` |
| Wersja do testu | skrót commita ze stopki strony; musi się zgadzać z wynikiem A1 |
| Konto testowe | `qa_<inicjały>`, e-mail `qa_<inicjały>@example.com`, hasło tylko do testów (ASCII, nie używane nigdzie indziej) |

Część A jest dla Windows PowerShell (`curl.exe`, nie `curl`). Wklej raz na początku:

```powershell
$base = 'https://zerorisk.swedencentral.cloudapp.azure.com'
$jar  = "$env:TEMP\zerorisk-qa.txt"
Remove-Item $jar -ErrorAction SilentlyContinue
$login = 'qa_fs'                               # nazwa konta testowego
$pass  = Read-Host 'Hasło konta testowego'     # ASCII; nie trafia do historii poleceń z danymi
function Get-Csrf { ((Select-String -Path $jar -Pattern 'csrftoken').Line -split "`t")[-1] }
curl.exe -s -o NUL -c $jar -b $jar "$base/api/auth/csrf"
$csrf = Get-Csrf
```

Zasady: po każdym logowaniu i rejestracji Django wymienia token CSRF, więc przed kolejnym `POST` wykonaj `$csrf = Get-Csrf`. Każde polecenie z `-w` dopisuje kod odpowiedzi HTTP w osobnej linii.

## Część A: API

### A1. Serwer żyje i pokazuje wersję

```powershell
curl.exe -s -w "`n%{http_code}`n" "$base/api/health"
```

**Oczekiwane:** `200`, `{"status":"ok","version":"<skrót>","database":"ok"}`; `version` to skrót commita ze stopki strony (nie `dev`).

### A2. Bez logowania brak dostępu

```powershell
curl.exe -s -w "`n%{http_code}`n" -b $jar "$base/api/auth/me"
curl.exe -s -w "`n%{http_code}`n" -b $jar "$base/api/wallet"
```

**Oczekiwane:** oba `403`, `{"detail":"Authentication credentials were not provided."}`.

### A3. Rejestracja konta testowego (tylko za pierwszym razem)

Pomiń, jeśli konto już istnieje (wtedy kod `400` z błędem `username` jest w porządku).

```powershell
@{ username = $login; email = "$login@example.com"; display_name = 'QA'; password = $pass } |
  ConvertTo-Json -Compress | Set-Content -Encoding ascii "$env:TEMP\zr-register.json"
curl.exe -s -w "`n%{http_code}`n" -b $jar -c $jar -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" --data "@$env:TEMP\zr-register.json" "$base/api/auth/register"
$csrf = Get-Csrf
```

**Oczekiwane:** `201`, odpowiedź z `username`, `email`, `display_name`, `balance: 5000` (bez hasła). Gracz jest od razu zalogowany. Do kroku A5 zostań w tej sesji.

### A4. Sesja: kim jestem

```powershell
curl.exe -s -w "`n%{http_code}`n" -b $jar "$base/api/auth/me"
```

**Oczekiwane:** `200`, dane konta testowego z `balance`.

### A5. Wylogowanie

```powershell
curl.exe -s -w "%{http_code}`n" -b $jar -c $jar -H "X-CSRFToken: $csrf" -X POST "$base/api/auth/logout"
```

**Oczekiwane:** `204`, pusta treść.

### A6. Po wylogowaniu sesja nie działa

```powershell
curl.exe -s -w "`n%{http_code}`n" -b $jar "$base/api/auth/me"
```

**Oczekiwane:** `403`, `Authentication credentials were not provided.`

### A7. Logowanie nazwą konta

```powershell
$csrf = Get-Csrf
@{ login = $login; password = $pass } | ConvertTo-Json -Compress | Set-Content -Encoding ascii "$env:TEMP\zr-login.json"
curl.exe -s -w "`n%{http_code}`n" -b $jar -c $jar -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" --data "@$env:TEMP\zr-login.json" "$base/api/auth/login"
$csrf = Get-Csrf
curl.exe -s -w "`n%{http_code}`n" -b $jar "$base/api/wallet"
```

**Oczekiwane:** logowanie `200` z danymi konta; `GET /api/wallet` `200` z `balance` zgodnym z `balance` z logowania.

### A8. Logowanie e-mailem, wielkość liter bez znaczenia

```powershell
curl.exe -s -w "%{http_code}`n" -b $jar -c $jar -H "X-CSRFToken: $csrf" -X POST "$base/api/auth/logout"
$csrf = Get-Csrf
@{ login = "$($login.ToUpper())@EXAMPLE.COM"; password = $pass } | ConvertTo-Json -Compress | Set-Content -Encoding ascii "$env:TEMP\zr-login-mail.json"
curl.exe -s -w "`n%{http_code}`n" -b $jar -c $jar -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" --data "@$env:TEMP\zr-login-mail.json" "$base/api/auth/login"
```

**Oczekiwane:** wylogowanie `204`, logowanie `200` z danymi tego samego konta.

### A9. Złe hasło

```powershell
curl.exe -s -w "%{http_code}`n" -b $jar -c $jar -H "X-CSRFToken: $csrf" -X POST "$base/api/auth/logout"
$csrf = Get-Csrf
@{ login = $login; password = 'zle-haslo' } | ConvertTo-Json -Compress | Set-Content -Encoding ascii "$env:TEMP\zr-bad.json"
curl.exe -s -w "`n%{http_code}`n" -b $jar -c $jar -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" --data "@$env:TEMP\zr-bad.json" "$base/api/auth/login"
curl.exe -s -w "`n%{http_code}`n" -b $jar "$base/api/auth/me"
```

**Oczekiwane:** logowanie `400`, `{"non_field_errors":["Invalid login or password."]}`; `me` nadal `403` (brak sesji).

### A10. Nieistniejące konto daje ten sam komunikat

```powershell
@{ login = 'nie_ma_takiego_konta'; password = 'zle-haslo' } | ConvertTo-Json -Compress | Set-Content -Encoding ascii "$env:TEMP\zr-unknown.json"
curl.exe -s -w "`n%{http_code}`n" -b $jar -c $jar -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" --data "@$env:TEMP\zr-unknown.json" "$base/api/auth/login"
```

**Oczekiwane:** `400` i dokładnie ta sama treść co w A9 (serwer nie zdradza, które konta istnieją).

### A11. Logowanie bez tokenu CSRF jest odrzucone

```powershell
curl.exe -s -w "`n%{http_code}`n" -H "Content-Type: application/json" --data "@$env:TEMP\zr-login.json" "$base/api/auth/login"
```

**Oczekiwane:** `403`, `CSRF Failed: CSRF token missing.` Konto nie zostaje zalogowane.

### A12. Wylogowanie bez sesji jest nieszkodliwe

```powershell
curl.exe -s -w "%{http_code}`n" -b $jar -c $jar -H "X-CSRFToken: $csrf" -X POST "$base/api/auth/logout"
```

**Oczekiwane:** `204`.

Po teście posprzątaj pliki: `Remove-Item $jar, "$env:TEMP\zr-*.json" -ErrorAction SilentlyContinue`.

## Część B: ekran logowania (SCRUM-65)

Przeglądarka z czystą sesją (okno prywatne). Adres jak wyżej. Ekran logowania jest pod `/logowanie`, wylogowanie to przycisk „Wyloguj się” w menu bocznym. Teksty poniżej pochodzą z kodu ekranu z `main` (stan z 04.12); przy rozbieżności zgłoś błąd albo popraw scenariusz.

| # | Kroki | Oczekiwany wynik |
| --- | --- | --- |
| B1 | Otwórz stronę główną i przejdź do ekranu logowania (`/logowanie`). | Nagłówek „Zaloguj się”, pola „Nazwa użytkownika lub e-mail” i „Hasło”, przycisk „Zaloguj się”. Stopka pokazuje ten sam skrót wersji co A1. |
| B2 | Zaloguj się poprawną nazwą konta i hasłem. | Przekierowanie do lobby; w górnym pasku saldo zgodne z A7 (5 000 dla nowego konta). |
| B3 | Odśwież lobby (F5). | Nadal zalogowany, saldo bez zmian. |
| B4 | Wyloguj się. | Powrót na stronę publiczną; brak salda i menu gracza. |
| B5 | Po wylogowaniu wpisz ręcznie adres `/lobby`. | Zamiast lobby ekran logowania (`/logowanie`), bez błysku danych gracza. Po zalogowaniu wracasz do `/lobby`. |
| B6 | Zaloguj się adresem e-mail zapisanym inaczej niż przy rejestracji (np. wielkimi literami). | Logowanie udane. |
| B7 | Wpisz złe hasło. | Komunikat „Nieprawidłowa nazwa użytkownika, e-mail lub hasło.” bez wskazania, które pole jest złe; login zostaje, pole hasła jest wyczyszczone. Ten sam komunikat dla nieistniejącego konta. |
| B8 | Wyślij formularz z pustymi polami. | Pod polami „Podaj nazwę użytkownika lub e-mail.” i „Podaj hasło.”; formularz nie wysyła żądania do API (zakładka Sieć bez nowego `POST /api/auth/login`). |
| B9 | Zaloguj się, w drugiej karcie wyloguj, wróć do pierwszej i kliknij w lobby dowolną akcję wymagającą API. | Aplikacja przekierowuje do logowania zamiast pokazywać błąd. |

## Wyniki

Wpisz wynik przy każdym przejściu: `OK` albo `BŁĄD` (z numerem zgłoszenia w uwagach). Wersja = skrót ze stopki.

| # | Wynik | Data | Wersja | Tester | Uwagi |
| --- | --- | --- | --- | --- | --- |
| A1 |  |  |  |  |  |
| A2 |  |  |  |  |  |
| A3 |  |  |  |  |  |
| A4 |  |  |  |  |  |
| A5 |  |  |  |  |  |
| A6 |  |  |  |  |  |
| A7 |  |  |  |  |  |
| A8 |  |  |  |  |  |
| A9 |  |  |  |  |  |
| A10 |  |  |  |  |  |
| A11 |  |  |  |  |  |
| A12 |  |  |  |  |  |
| B1 |  |  |  |  |  |
| B2 |  |  |  |  |  |
| B3 |  |  |  |  |  |
| B4 |  |  |  |  |  |
| B5 |  |  |  |  |  |
| B6 |  |  |  |  |  |
| B7 |  |  |  |  |  |
| B8 |  |  |  |  |  |
| B9 |  |  |  |  |  |
