"""Dane aplikacji (notatka, wynik AI) i walidacja tego, co wpisał użytkownik."""

from dataclasses import dataclass

MAX_TITLE_LENGTH = 200

# Rodzaje wyników AI zapisywanych przy notatce (klucz -> nazwa dla użytkownika).
AI_KINDS = {
    "summary": "Streszczenie",
    "tags": "Tagi",
    "key_points": "Kluczowe informacje",
}


class NoteValidationError(ValueError):
    """Dane notatki są niepoprawne; komunikat nadaje się do pokazania użytkownikowi."""


class NoteNotFoundError(LookupError):
    """W bazie nie ma notatki o podanym id (np. usunięta w międzyczasie)."""


@dataclass(frozen=True)
class Note:
    id: int
    title: str
    content: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class AiResult:
    """Wynik wygenerowany automatycznie przez model, zapisany przy notatce."""

    note_id: int
    kind: str
    content: str
    model: str
    generated_at: str


def validate_note(title: str, content: str) -> tuple[str, str]:
    """Sprawdza tytuł i treść; zwraca tytuł bez spacji na brzegach i treść bez zmian."""
    clean_title = title.strip()
    if not clean_title:
        raise NoteValidationError("Tytuł notatki nie może być pusty.")
    if len(clean_title) > MAX_TITLE_LENGTH:
        raise NoteValidationError(f"Tytuł może mieć najwyżej {MAX_TITLE_LENGTH} znaków.")
    if not content.strip():
        raise NoteValidationError("Treść notatki nie może być pusta.")
    return clean_title, content


def validate_ai_result(kind: str, content: str, model: str) -> None:
    """Sprawdza wynik AI przed zapisem (rodzaj, niepusta treść, nazwa modelu)."""
    if kind not in AI_KINDS:
        raise NoteValidationError(f"Nieznany rodzaj wyniku AI: {kind!r}.")
    if not content.strip():
        raise NoteValidationError("Wynik AI jest pusty, nie ma czego zapisać.")
    if not model.strip():
        raise NoteValidationError("Brak nazwy modelu, który wygenerował wynik.")
