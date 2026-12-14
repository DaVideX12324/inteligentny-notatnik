"""Repozytorium notatek: cały SQL aplikacji jest w tym pliku.

Zasady:
- dane użytkownika trafiają do SQL wyłącznie jako parametry ``?`` (nigdy przez f-string),
- każda operacja otwiera własne połączenie i zawsze je zamyka,
- zapisy idą w transakcji: wszystko albo nic,
- w logach są tylko id i liczby, nigdy tytuły ani treść notatek.
"""

import logging
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from notatnik.models import (
    AiResult,
    Note,
    NoteNotFoundError,
    validate_ai_result,
    validate_note,
)

logger = logging.getLogger(__name__)

# Migracje schematu. Numer wersji bazy (PRAGMA user_version) = liczba wykonanych migracji.
# Zmianę schematu dopisujemy jako NOWY element na końcu listy; starych nie poprawiamy,
# bo istniejące bazy już je wykonały. Limit 200 znaków tytułu = MAX_TITLE_LENGTH z models.py.
MIGRATIONS: list[list[str]] = [
    # 1: notatki
    [
        """
        CREATE TABLE notes (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL
                CHECK (length(trim(title)) > 0 AND length(title) <= 200),
            content TEXT NOT NULL CHECK (length(trim(content)) > 0),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        "CREATE INDEX idx_notes_updated_at ON notes (updated_at)",
    ],
    # 2: wyniki AI (jeden wynik każdego rodzaju na notatkę; znikają razem z notatką)
    [
        """
        CREATE TABLE ai_results (
            id INTEGER PRIMARY KEY,
            note_id INTEGER NOT NULL REFERENCES notes (id) ON DELETE CASCADE,
            kind TEXT NOT NULL CHECK (kind IN ('summary', 'tags', 'key_points')),
            content TEXT NOT NULL CHECK (length(trim(content)) > 0),
            model TEXT NOT NULL CHECK (length(trim(model)) > 0),
            generated_at TEXT NOT NULL,
            UNIQUE (note_id, kind)
        )
        """,
    ],
]


def lower_text(text: str) -> str:
    """Małe litery także dla polskich znaków (wbudowane LIKE w SQLite zna tylko ASCII)."""
    return text.lower()


def like_pattern(phrase: str) -> str:
    """Wzorzec LIKE „zawiera frazę”; znaki % i _ z frazy są traktowane dosłownie."""
    escaped = phrase.replace("\\", "\\\\")
    escaped = escaped.replace("%", "\\%")
    escaped = escaped.replace("_", "\\_")
    return "%" + lower_text(escaped) + "%"


def current_time() -> datetime:
    return datetime.now()


class NoteRepository:
    def __init__(self, db_path: Path, clock: Callable[[], datetime] = current_time):
        # clock podmieniamy w testach, żeby daty były przewidywalne
        self.db_path = Path(db_path)
        self.clock = clock

    # --- połączenia i transakcje -------------------------------------------------

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Otwiera połączenie i ZAWSZE je zamyka.

        Samo ``with sqlite3.connect(...)`` tylko zatwierdza transakcję, ale połączenia
        nie zamyka — dlatego zamykamy je jawnie w ``finally``.
        """
        connection = sqlite3.connect(self.db_path, autocommit=True)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.create_function("pl_lower", 1, lower_text, deterministic=True)
            yield connection
        finally:
            connection.close()

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """Polecenia w bloku zapisują się razem albo (przy wyjątku) wcale."""
        with self._connect() as connection:
            connection.execute("BEGIN")
            try:
                yield connection
            except BaseException:
                connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")

    def _now(self) -> str:
        return self.clock().isoformat(sep=" ", timespec="seconds")

    # --- schemat -----------------------------------------------------------------

    def initialize(self) -> None:
        """Tworzy bazę (i folder) albo dociąga brakujące migracje. Można wołać wielokrotnie."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            for number in range(version, len(MIGRATIONS)):
                for statement in MIGRATIONS[number]:
                    connection.execute(statement)
                logger.info("Wykonano migrację bazy nr %d", number + 1)
            # PRAGMA nie przyjmuje parametrów ?, ale to liczba z naszego kodu, nie od użytkownika
            connection.execute(f"PRAGMA user_version = {len(MIGRATIONS)}")

    def schema_version(self) -> int:
        with self._connect() as connection:
            return connection.execute("PRAGMA user_version").fetchone()[0]

    # --- notatki -----------------------------------------------------------------

    def add(self, title: str, content: str) -> int:
        clean_title, clean_content = validate_note(title, content)
        now = self._now()
        with self._transaction() as connection:
            cursor = connection.execute(
                "INSERT INTO notes (title, content, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (clean_title, clean_content, now, now),
            )
            note_id = int(cursor.lastrowid)
        logger.info("Dodano notatkę id=%d", note_id)
        return note_id

    def get(self, note_id: int) -> Note | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, title, content, created_at, updated_at FROM notes WHERE id = ?",
                (note_id,),
            ).fetchone()
        if row is None:
            return None
        return Note(**dict(row))

    def list_all(self) -> list[Note]:
        """Wszystkie notatki, ostatnio zmieniane na górze."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, title, content, created_at, updated_at FROM notes ORDER BY updated_at DESC, id DESC"
            ).fetchall()
        return [Note(**dict(row)) for row in rows]

    def search(self, phrase: str) -> list[Note]:
        """Notatki, których tytuł lub treść zawiera frazę (bez rozróżniania wielkości liter)."""
        phrase = phrase.strip()
        if not phrase:
            return self.list_all()
        pattern = like_pattern(phrase)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, title, content, created_at, updated_at FROM notes
                WHERE pl_lower(title) LIKE ? ESCAPE '\\'
                   OR pl_lower(content) LIKE ? ESCAPE '\\'
                ORDER BY updated_at DESC, id DESC
                """,
                (pattern, pattern),
            ).fetchall()
        logger.info("Wyszukiwanie: %d wyników", len(rows))
        return [Note(**dict(row)) for row in rows]

    def update(self, note_id: int, title: str, content: str) -> None:
        """Zmienia tytuł i treść; data utworzenia zostaje, data modyfikacji = teraz."""
        clean_title, clean_content = validate_note(title, content)
        with self._transaction() as connection:
            cursor = connection.execute(
                "UPDATE notes SET title = ?, content = ?, updated_at = ? WHERE id = ?",
                (clean_title, clean_content, self._now(), note_id),
            )
            if cursor.rowcount == 0:
                raise NoteNotFoundError(f"Nie ma notatki o id {note_id}.")
        logger.info("Zmieniono notatkę id=%d", note_id)

    def delete(self, note_id: int) -> None:
        """Usuwa notatkę razem z jej wynikami AI (ON DELETE CASCADE)."""
        with self._transaction() as connection:
            cursor = connection.execute("DELETE FROM notes WHERE id = ?", (note_id,))
            if cursor.rowcount == 0:
                raise NoteNotFoundError(f"Nie ma notatki o id {note_id}.")
        logger.info("Usunięto notatkę id=%d", note_id)

    def count(self) -> int:
        with self._connect() as connection:
            return connection.execute("SELECT COUNT(*) FROM notes").fetchone()[0]

    # --- wyniki AI ---------------------------------------------------------------

    def save_ai_result(self, note_id: int, kind: str, content: str, model: str) -> AiResult:
        """Zapisuje wynik AI; poprzedni wynik tego samego rodzaju jest zastępowany."""
        validate_ai_result(kind, content, model)
        result = AiResult(note_id, kind, content.strip(), model.strip(), self._now())
        with self._transaction() as connection:
            note_exists = connection.execute(
                "SELECT 1 FROM notes WHERE id = ?", (note_id,)
            ).fetchone()
            if note_exists is None:
                raise NoteNotFoundError(f"Nie ma notatki o id {note_id}.")
            connection.execute(
                """
                INSERT INTO ai_results (note_id, kind, content, model, generated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (note_id, kind) DO UPDATE SET
                    content = excluded.content,
                    model = excluded.model,
                    generated_at = excluded.generated_at
                """,
                (result.note_id, result.kind, result.content, result.model, result.generated_at),
            )
        logger.info("Zapisano wynik AI (%s) dla notatki id=%d", kind, note_id)
        return result

    def get_ai_results(self, note_id: int) -> dict[str, AiResult]:
        """Wyniki AI notatki jako słownik rodzaj -> wynik."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT note_id, kind, content, model, generated_at FROM ai_results WHERE note_id = ? ORDER BY kind",
                (note_id,),
            ).fetchall()
        results = {}
        for row in rows:
            result = AiResult(**dict(row))
            results[result.kind] = result
        return results

    def delete_ai_result(self, note_id: int, kind: str) -> None:
        with self._transaction() as connection:
            connection.execute(
                "DELETE FROM ai_results WHERE note_id = ? AND kind = ?",
                (note_id, kind),
            )
        logger.info("Usunięto wynik AI (%s) notatki id=%d", kind, note_id)
