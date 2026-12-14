"""Testy repozytorium na tymczasowej bazie (każdy test ma własny plik w tmp_path)."""

import logging
import sqlite3

import pytest

from notatnik.models import MAX_TITLE_LENGTH, NoteNotFoundError, NoteValidationError
from notatnik.repository import MIGRATIONS, NoteRepository, like_pattern


def table_names(db_path) -> set[str]:
    connection = sqlite3.connect(db_path)
    try:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    finally:
        connection.close()
    return {row[0] for row in rows}


# --- schemat i migracje ----------------------------------------------------------


def test_initialize_creates_database_with_tables(tmp_path):
    db_path = tmp_path / "nowy_folder" / "notatki.db"
    repo = NoteRepository(db_path)

    repo.initialize()

    assert db_path.exists()
    assert {"notes", "ai_results"} <= table_names(db_path)
    assert repo.schema_version() == len(MIGRATIONS)


def test_initialize_twice_keeps_data(repo):
    note_id = repo.add("Zakupy", "mleko")

    repo.initialize()

    assert repo.get(note_id).content == "mleko"
    assert repo.schema_version() == len(MIGRATIONS)


def test_migration_from_version_1_keeps_old_notes(db_path):
    # baza „ze starej wersji programu”: tylko pierwsza migracja i jedna notatka
    connection = sqlite3.connect(db_path)
    for statement in MIGRATIONS[0]:
        connection.execute(statement)
    connection.execute(
        "INSERT INTO notes (title, content, created_at, updated_at) VALUES (?, ?, ?, ?)",
        ("Stara", "notatka", "2026-01-01 08:00:00", "2026-01-01 08:00:00"),
    )
    connection.execute("PRAGMA user_version = 1")
    connection.commit()
    connection.close()

    repo = NoteRepository(db_path)
    repo.initialize()

    assert repo.schema_version() == len(MIGRATIONS)
    assert "ai_results" in table_names(db_path)
    assert [note.title for note in repo.list_all()] == ["Stara"]


def test_database_rejects_empty_title_even_without_python_validation(repo, db_path):
    # ograniczenie CHECK w bazie to druga linia obrony (gdyby ktoś pominął repozytorium)
    connection = sqlite3.connect(db_path)
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO notes (title, content, created_at, updated_at) VALUES (?, ?, ?, ?)",
            ("   ", "treść", "2026-01-01", "2026-01-01"),
        )
    connection.close()


# --- dodawanie i odczyt ------------------------------------------------------------


def test_add_and_get_returns_saved_note(repo):
    note_id = repo.add("  Plan dnia  ", "Rano: siłownia\nPo południu: laby\n")

    note = repo.get(note_id)

    assert note.id == note_id
    assert note.title == "Plan dnia"  # spacje na brzegach tytułu obcięte
    assert note.content == "Rano: siłownia\nPo południu: laby\n"  # treść bez zmian
    assert note.created_at == "2026-12-01 10:00:00"
    assert note.updated_at == note.created_at


@pytest.mark.parametrize(
    ("title", "content", "message"),
    [
        ("", "treść", "Tytuł"),
        ("   ", "treść", "Tytuł"),
        ("Tytuł", "", "Treść"),
        ("Tytuł", " \n\t ", "Treść"),
        ("x" * (MAX_TITLE_LENGTH + 1), "treść", "200"),
    ],
)
def test_add_rejects_invalid_note_and_saves_nothing(repo, title, content, message):
    with pytest.raises(NoteValidationError, match=message):
        repo.add(title, content)

    assert repo.count() == 0


def test_get_missing_note_returns_none(repo):
    assert repo.get(999) is None


def test_list_all_newest_change_first(repo, clock):
    first = repo.add("Pierwsza", "a")
    clock.advance()
    second = repo.add("Druga", "b")
    clock.advance()
    repo.update(first, "Pierwsza", "a – poprawiona")

    ids = [note.id for note in repo.list_all()]

    assert ids == [first, second]


def test_apostrophe_and_polish_characters_survive(repo):
    title = "Notatka O'Briena – „cudzysłów”"
    content = "Zażółć gęślą jaźń; DROP TABLE notes; -- ' \" \\"

    note_id = repo.add(title, content)

    note = repo.get(note_id)
    assert note.title == title
    assert note.content == content
    assert repo.count() == 1


# --- edycja i usuwanie -----------------------------------------------------------------


def test_update_changes_text_and_updated_at_only(repo, clock):
    note_id = repo.add("Przed", "stara treść")
    clock.advance(minutes=5)

    repo.update(note_id, "Po", "nowa treść")

    note = repo.get(note_id)
    assert note.title == "Po"
    assert note.content == "nowa treść"
    assert note.created_at == "2026-12-01 10:00:00"
    assert note.updated_at == "2026-12-01 10:05:00"


def test_update_with_empty_title_keeps_old_version(repo):
    note_id = repo.add("Tytuł", "treść")

    with pytest.raises(NoteValidationError):
        repo.update(note_id, "", "inna treść")

    assert repo.get(note_id).content == "treść"


def test_update_missing_note_raises(repo):
    with pytest.raises(NoteNotFoundError):
        repo.update(999, "Tytuł", "treść")


def test_delete_removes_only_that_note(repo):
    keep_id = repo.add("Zostaje", "a")
    delete_id = repo.add("Do usunięcia", "b")

    repo.delete(delete_id)

    assert repo.get(delete_id) is None
    assert repo.get(keep_id) is not None


def test_delete_missing_note_raises(repo):
    with pytest.raises(NoteNotFoundError):
        repo.delete(999)


# --- wyszukiwanie ----------------------------------------------------------------------


def test_search_by_title_and_by_content(repo):
    shopping = repo.add("Zakupy", "mleko, chleb")
    lab = repo.add("Laboratorium", "kupić mleko do kawy")
    repo.add("Inne", "nic")

    assert {note.id for note in repo.search("zakupy")} == {shopping}
    assert {note.id for note in repo.search("mleko")} == {shopping, lab}


def test_search_ignores_letter_case_also_for_polish_letters(repo):
    note_id = repo.add("Wycieczka do Łodzi", "Zażółć GĘŚLĄ jaźń")

    assert [note.id for note in repo.search("łodzi")] == [note_id]
    assert [note.id for note in repo.search("gęślą")] == [note_id]
    assert [note.id for note in repo.search("ŻÓŁĆ")] == [note_id]


def test_search_with_apostrophe(repo):
    note_id = repo.add("Spotkanie", "u O'Briena o 18:00")

    assert [note.id for note in repo.search("O'Brien")] == [note_id]


def test_search_treats_percent_and_underscore_literally(repo):
    percent = repo.add("Rabat", "zniżka 50% na książki")
    repo.add("Inne", "500 zł")
    underscore = repo.add("Plik", "nazwa_pliku.txt")
    repo.add("Plik 2", "nazwaXpliku.txt")

    assert [note.id for note in repo.search("50%")] == [percent]
    assert [note.id for note in repo.search("a_p")] == [underscore]


def test_search_with_sql_injection_text_finds_nothing_and_breaks_nothing(repo):
    repo.add("Zwykła", "notatka")

    assert repo.search("' OR 1=1 --") == []
    assert repo.search("'; DROP TABLE notes; --") == []
    assert repo.count() == 1


def test_search_with_empty_phrase_returns_all(repo):
    repo.add("A", "a")
    repo.add("B", "b")

    assert len(repo.search("   ")) == 2


def test_like_pattern_escapes_special_characters():
    assert like_pattern("50%") == "%50\\%%"
    assert like_pattern("a_b") == "%a\\_b%"
    assert like_pattern("C:\\Temp") == "%c:\\\\temp%"


# --- wyniki AI -------------------------------------------------------------------------


def test_save_ai_result_with_model_and_date(repo, clock):
    note_id = repo.add("Notatka", "treść")
    clock.advance()

    repo.save_ai_result(note_id, "summary", "  Krótkie streszczenie.  ", "llama3.2:3b")

    result = repo.get_ai_results(note_id)["summary"]
    assert result.content == "Krótkie streszczenie."
    assert result.model == "llama3.2:3b"
    assert result.generated_at == "2026-12-01 10:01:00"


def test_save_ai_result_replaces_previous_result_of_same_kind(repo):
    note_id = repo.add("Notatka", "treść")
    repo.save_ai_result(note_id, "tags", "stare, tagi", "model-a")
    repo.save_ai_result(note_id, "summary", "streszczenie", "model-a")

    repo.save_ai_result(note_id, "tags", "nowe, tagi", "model-b")

    results = repo.get_ai_results(note_id)
    assert set(results) == {"tags", "summary"}
    assert results["tags"].content == "nowe, tagi"
    assert results["tags"].model == "model-b"


@pytest.mark.parametrize(
    ("kind", "content", "model"),
    [("wiersz", "x", "m"), ("tags", "   ", "m"), ("tags", "a, b", " ")],
)
def test_save_ai_result_rejects_invalid_result(repo, kind, content, model):
    note_id = repo.add("Notatka", "treść")

    with pytest.raises(NoteValidationError):
        repo.save_ai_result(note_id, kind, content, model)

    assert repo.get_ai_results(note_id) == {}


def test_save_ai_result_for_missing_note_raises(repo):
    with pytest.raises(NoteNotFoundError):
        repo.save_ai_result(999, "summary", "tekst", "model")


def test_ai_result_never_changes_note_content(repo):
    note_id = repo.add("Notatka", "oryginalna treść")

    repo.save_ai_result(note_id, "summary", "streszczenie", "model")
    repo.delete_ai_result(note_id, "summary")

    assert repo.get(note_id).content == "oryginalna treść"
    assert repo.get_ai_results(note_id) == {}


def test_deleting_note_deletes_its_ai_results(repo, db_path):
    note_id = repo.add("Notatka", "treść")
    repo.save_ai_result(note_id, "summary", "streszczenie", "model")

    repo.delete(note_id)

    connection = sqlite3.connect(db_path)
    left = connection.execute("SELECT COUNT(*) FROM ai_results").fetchone()[0]
    connection.close()
    assert left == 0


# --- transakcje, trwałość, połączenia, logi --------------------------------------------


def test_transaction_rolls_back_everything_after_error(repo):
    with pytest.raises(RuntimeError):
        with repo._transaction() as connection:
            connection.execute(
                "INSERT INTO notes (title, content, created_at, updated_at) VALUES (?, ?, ?, ?)",
                ("Pół zapisu", "treść", "2026-01-01", "2026-01-01"),
            )
            raise RuntimeError("awaria w połowie operacji")

    assert repo.count() == 0


def test_data_survives_restart(db_path, clock):
    first_run = NoteRepository(db_path, clock=clock)
    first_run.initialize()
    note_id = first_run.add("Trwała", "zostanie po restarcie")
    first_run.save_ai_result(note_id, "tags", "trwałość, sqlite", "model")

    second_run = NoteRepository(db_path)  # „nowe uruchomienie programu”
    second_run.initialize()

    assert second_run.get(note_id).content == "zostanie po restarcie"
    assert second_run.get_ai_results(note_id)["tags"].content == "trwałość, sqlite"


def test_connections_are_closed_after_operations(repo, db_path):
    note_id = repo.add("Notatka", "treść")
    repo.search("treść")
    repo.update(note_id, "Notatka", "inna")
    repo.delete(note_id)

    # na Windows otwartego pliku bazy nie da się usunąć — więc to sprawdza zamykanie
    db_path.unlink()

    assert not db_path.exists()


def test_logs_contain_ids_but_no_note_text(repo, caplog):
    caplog.set_level(logging.INFO, logger="notatnik")

    note_id = repo.add("Tajny tytuł", "Tajna treść z hasłem")
    repo.update(note_id, "Tajny tytuł 2", "Tajna treść 2")
    repo.search("Tajna")
    repo.save_ai_result(note_id, "summary", "Tajne streszczenie", "model")
    repo.delete(note_id)

    assert f"id={note_id}" in caplog.text
    assert "Tajn" not in caplog.text
