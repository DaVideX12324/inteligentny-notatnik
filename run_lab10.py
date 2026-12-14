"""Lab 10: baza SQLite i operacje create/read/update/delete z Pythona (bez GUI i bez Ollamy).

Uruchomienie:
    python run_lab10.py                  # demonstracja na tymczasowej bazie
    python run_lab10.py --db data/x.db   # demonstracja na wskazanym pliku (zostaje na dysku)
    python run_lab10.py --seed           # tylko wczytanie notatek demonstracyjnych do data/notatki.db
"""

import argparse
import tempfile
import time
from pathlib import Path

from notatnik.models import NoteNotFoundError, NoteValidationError
from notatnik.repository import NoteRepository
from notatnik.seed import seed_demo_notes

DEFAULT_DB = Path("data") / "notatki.db"


def print_notes(header: str, notes) -> None:
    print(f"\n{header} ({len(notes)}):")
    for note in notes:
        print(f"  [{note.id}] {note.title}  (zmieniona {note.updated_at})")


def run_demo(db_path: Path) -> None:
    print(f"Baza: {db_path}")
    repo = NoteRepository(db_path)
    repo.initialize()
    print(f"Schemat utworzony, wersja bazy: {repo.schema_version()}")

    # CREATE
    added = seed_demo_notes(repo)
    print(f"Dodano notatki demonstracyjne: {added}")
    own_id = repo.add("Notatka z run_lab10", "Treść z apostrofem: it's OK; i polskie znaki: ąęłóśźż.")
    print(f"Dodano własną notatkę, id={own_id}")

    # READ
    print_notes("Lista notatek", repo.list_all())
    note = repo.get(own_id)
    print(f"\nSzczegóły [{note.id}]: {note.title!r}")
    print(f"  treść: {note.content!r}")
    print(f"  utworzona {note.created_at}, zmieniona {note.updated_at}")

    # wyszukiwanie (wielkość liter i polskie znaki bez znaczenia)
    print_notes("Wyszukiwanie „GĘŚLĄ”", repo.search("GĘŚLĄ"))
    print_notes("Wyszukiwanie „o'brien”", repo.search("o'brien"))
    print_notes("Wyszukiwanie „' OR 1=1 --” (próba wstrzyknięcia SQL)", repo.search("' OR 1=1 --"))

    # UPDATE (sekunda przerwy, żeby było widać zmianę daty modyfikacji)
    time.sleep(1)
    repo.update(own_id, "Notatka z run_lab10 (poprawiona)", note.content + "\nDopisek po edycji.")
    note = repo.get(own_id)
    print(f"\nPo edycji: {note.title!r}, utworzona {note.created_at}, zmieniona {note.updated_at}")

    # walidacja: pusty tytuł nie przechodzi
    try:
        repo.add("   ", "treść")
    except NoteValidationError as error:
        print(f"\nPusty tytuł odrzucony: {error}")

    # DELETE
    repo.delete(own_id)
    print(f"\nUsunięto notatkę id={own_id}; get() zwraca teraz: {repo.get(own_id)}")
    try:
        repo.delete(own_id)
    except NoteNotFoundError as error:
        print(f"Ponowne usunięcie: {error}")

    # „restart”: nowy obiekt repozytorium na tym samym pliku widzi te same dane
    after_restart = NoteRepository(db_path)
    after_restart.initialize()
    print(f"\nPo „restarcie” liczba notatek w bazie: {after_restart.count()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Demonstracja CRUD na bazie SQLite (lab 10).")
    parser.add_argument("--db", type=Path, help="plik bazy (domyślnie tymczasowy)")
    parser.add_argument(
        "--seed",
        action="store_true",
        help=f"tylko wczytaj notatki demonstracyjne do bazy (domyślnie {DEFAULT_DB})",
    )
    args = parser.parse_args()

    if args.seed:
        db_path = args.db or DEFAULT_DB
        repo = NoteRepository(db_path)
        repo.initialize()
        added = seed_demo_notes(repo)
        print(f"{db_path}: dodane notatki demonstracyjne: {added}, wszystkich notatek: {repo.count()}")
        return

    if args.db:
        run_demo(args.db)
        return

    with tempfile.TemporaryDirectory() as folder:
        run_demo(Path(folder) / "demo.db")


if __name__ == "__main__":
    main()
