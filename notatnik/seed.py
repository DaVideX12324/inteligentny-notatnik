"""Wczytanie notatek demonstracyjnych (bez danych osobowych) do bazy."""

import json
from pathlib import Path

from notatnik.repository import NoteRepository

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEMO_NOTES_PATH = PROJECT_ROOT / "data" / "notatki_demo.json"


def load_demo_notes(path: Path = DEMO_NOTES_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def seed_demo_notes(repo: NoteRepository, path: Path = DEMO_NOTES_PATH) -> int:
    """Dodaje notatki demonstracyjne, których tytułów jeszcze nie ma w bazie.

    Zwraca liczbę dodanych notatek; drugie uruchomienie nie robi duplikatów.
    """
    existing_titles = set()
    for note in repo.list_all():
        existing_titles.add(note.title)

    added = 0
    for demo in load_demo_notes(path):
        if demo["title"] in existing_titles:
            continue
        repo.add(demo["title"], demo["content"])
        added += 1
    return added
