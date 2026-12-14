from datetime import datetime, timedelta

import pytest

from notatnik.repository import NoteRepository


class FakeClock:
    """Zegar do testów: zwraca ustaloną godzinę i przesuwa się tylko na żądanie."""

    def __init__(self):
        self.now = datetime(2026, 12, 1, 10, 0, 0)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, minutes: int = 1) -> None:
        self.now = self.now + timedelta(minutes=minutes)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "notatki.db"


@pytest.fixture
def repo(db_path, clock) -> NoteRepository:
    repository = NoteRepository(db_path, clock=clock)
    repository.initialize()
    return repository
