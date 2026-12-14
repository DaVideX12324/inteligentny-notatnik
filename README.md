# Inteligentny notatnik lokalny

Projekt 3 z Programowania V (laboratoria 10–12). Notatnik zapisuje notatki w lokalnej bazie SQLite.
Na żądanie użytkownika lokalny model językowy (Ollama) przygotowuje streszczenie, tagi albo kluczowe
informacje. Notatki nie są wysyłane do żadnej usługi w chmurze.

> Stan: **lab 10 gotowy** (baza, repozytorium, testy). GUI (lab 11) i Ollama (lab 12) w przygotowaniu.

## Wymagania

- Python 3.12 lub nowszy (używany `sqlite3.connect(..., autocommit=True)`, dostępny od 3.12).
  Projekt sprawdzony na Pythonie 3.14.
- Biblioteki z `requirements.txt`.

## Instalacja

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Jeśli PowerShell blokuje `.venv\Scripts\activate` (ExecutionPolicy), można pominąć aktywację
i wywoływać `.\.venv\Scripts\python.exe` bezpośrednio, jak w przykładach.

## Lab 10: baza danych i repozytorium

```powershell
.\.venv\Scripts\python.exe run_lab10.py            # demonstracja CRUD na tymczasowej bazie
.\.venv\Scripts\python.exe run_lab10.py --seed     # notatki demonstracyjne do data/notatki.db
.\.venv\Scripts\python.exe -m pytest               # testy
```

### Schemat

| Tabela | Kolumny | Ograniczenia |
| --- | --- | --- |
| `notes` | `id`, `title`, `content`, `created_at`, `updated_at` | tytuł i treść niepuste (`CHECK`), tytuł ≤ 200 znaków |
| `ai_results` | `id`, `note_id`, `kind`, `content`, `model`, `generated_at` | `kind` ∈ {`summary`, `tags`, `key_points`}, jeden wynik danego rodzaju na notatkę (`UNIQUE`), usuwany razem z notatką (`ON DELETE CASCADE`) |

Wyniki AI leżą w osobnej tabeli, więc nie mieszają się z tekstem użytkownika. Przy każdym wyniku
zapisane są nazwa modelu i data wygenerowania.

### Jak działa repozytorium (`notatnik/repository.py`)

- **Cały SQL jest w jednym pliku.** GUI i usługa LLM wołają metody repozytorium:
  `add`, `get`, `list_all`, `search`, `update`, `delete`, `save_ai_result`, `get_ai_results`,
  `delete_ai_result`.
- **Zapytania parametryzowane.** Dane użytkownika trafiają do SQL tylko jako parametry `?`.
  Jedyny f-string w SQL to `PRAGMA user_version = <liczba migracji>`: PRAGMA nie przyjmuje `?`,
  a liczba pochodzi z kodu, nie od użytkownika.
- **Połączenia.** Każda operacja otwiera własne połączenie i zamyka je w `finally`. Samo
  `with sqlite3.connect(...)` zatwierdza transakcję, ale pliku nie zamyka.
- **Transakcje.** Zapisy idą w bloku `BEGIN` … `COMMIT`. Przy wyjątku wykonywany jest `ROLLBACK`,
  więc nic nie zapisuje się „w połowie”.
- **Migracje.** `initialize()` tworzy plik bazy (i folder) przy pierwszym uruchomieniu, a przy starszej
  bazie wykonuje brakujące migracje z listy `MIGRATIONS`. Numer wersji jest trzymany w
  `PRAGMA user_version`.
- **Daty.** Format `RRRR-MM-DD GG:MM:SS`, czas lokalny. `created_at` nie zmienia się przy edycji,
  a `updated_at` przyjmuje czas edycji. W testach zegar jest podmieniany, więc daty są przewidywalne.
- **Wyszukiwanie** po tytule lub treści, bez rozróżniania wielkości liter, także dla polskich liter
  (funkcja `pl_lower` zarejestrowana w SQLite). Znaki `%` i `_` z frazy są traktowane dosłownie.
- **Walidacja.** Pusty tytuł lub treść daje `NoteValidationError` z komunikatem dla użytkownika.
  Ograniczenia `CHECK` w bazie są drugą linią obrony.
- **Logi** zawierają tylko id i liczby, nigdy tytułów ani treści notatek.

### Testy (`tests/`)

Każdy test ma własną bazę w folderze tymczasowym (`tmp_path`). Sprawdzane są:

- tworzenie i migracja schematu;
- CRUD i daty;
- walidacja i odrzucenie pustych notatek;
- apostrof i polskie znaki;
- próba wstrzyknięcia SQL;
- `%` i `_` w wyszukiwaniu;
- wyniki AI i ich usuwanie razem z notatką;
- wycofanie transakcji;
- trwałość po „restarcie”;
- zamykanie połączeń (na Windows plik bazy da się usunąć dopiero po zamknięciu);
- brak treści notatek w logach.

### Dane demonstracyjne

`data/notatki_demo.json` to 4 notatki bez danych osobowych: wykład, notatka ze spotkania, zakupy
z apostrofem i polskimi znakami, pomysły na prezenty. `run_lab10.py --seed` wczytuje je do bazy
i nie tworzy duplikatów. Pliki `*.db` nie trafiają do repozytorium, bo mogą zawierać prywatne
notatki.

## Struktura

```
notatnik/
  models.py       Note, AiResult, walidacja, wyjątki
  repository.py   NoteRepository – cały SQL, migracje, transakcje
  seed.py         notatki demonstracyjne
data/notatki_demo.json
run_lab10.py      demonstracja CRUD z Pythona
tests/            pytest na bazie tymczasowej
```
