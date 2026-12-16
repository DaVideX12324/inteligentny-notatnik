"""Główne okno: łączy listę, formularz i repozytorium.

Zasada: każda operacja kończy się odświeżeniem listy i formularza na podstawie bazy,
więc widok zawsze pokazuje to, co naprawdę jest zapisane.
"""

import logging
import sqlite3
import tkinter as tk
from tkinter import ttk

from notatnik.gui.dialogs import Dialogs
from notatnik.gui.note_form import NoteForm
from notatnik.gui.note_list import NoteList
from notatnik.models import NoteNotFoundError, NoteValidationError
from notatnik.repository import NoteRepository

logger = logging.getLogger(__name__)


class NotesApp:
    def __init__(self, root: tk.Tk | tk.Toplevel, repo: NoteRepository, dialogs=None):
        self.root = root
        self.repo = repo
        self.dialogs = dialogs if dialogs is not None else Dialogs(root)
        # id notatki otwartej w formularzu; None = nowa, jeszcze niezapisana notatka
        self.current_id: int | None = None
        self.status_text = tk.StringVar()

        root.title("Inteligentny notatnik")
        root.geometry("980x600")
        root.minsize(700, 400)
        self._build_layout()
        self._bind_keys()
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.form.show_note(None)
        self.refresh_list()
        self.set_status("Gotowe. Wybierz notatkę z listy albo utwórz nową.")

    def _build_layout(self) -> None:
        panes = ttk.PanedWindow(self.root, orient="horizontal")
        self.note_list = NoteList(
            panes, on_select=self.select_note, on_search=self.refresh_list, on_new=self.new_note
        )
        self.form = NoteForm(
            panes, on_save=self.save_note, on_cancel=self.cancel_changes, on_delete=self.delete_note
        )
        panes.add(self.note_list.frame, weight=2)
        panes.add(self.form.frame, weight=3)
        panes.pack(fill="both", expand=True, padx=6, pady=6)
        self.panes = panes
        self.root.after_idle(self._set_list_width)

        status_bar = ttk.Label(self.root, textvariable=self.status_text, anchor="w", padding=(8, 2))
        status_bar.pack(fill="x", side="bottom")

    def _set_list_width(self) -> None:
        """Lista na tyle szeroka, żeby mieściła tytuł i datę zmiany."""
        if self.panes.winfo_exists():
            self.panes.sashpos(0, 400)

    def _bind_keys(self) -> None:
        self.root.bind("<Control-s>", lambda _event: self.save_note())
        self.root.bind("<Control-n>", lambda _event: self.new_note())

    def set_status(self, message: str) -> None:
        self.status_text.set(message)

    # --- lista i wybór notatki ---------------------------------------------------------

    def refresh_list(self) -> None:
        """Pobiera z bazy notatki pasujące do frazy z pola wyszukiwania."""
        phrase = self.note_list.search_text.get()
        try:
            notes = self.repo.search(phrase)
        except sqlite3.Error as error:
            self.show_database_error(error)
            return
        self.note_list.show(notes, self.current_id)

    def select_note(self, note_id: int) -> None:
        """Użytkownik kliknął notatkę na liście."""
        if note_id == self.current_id:
            return
        if not self.confirm_discard_changes():
            self.note_list.select(self.current_id)  # zaznaczenie wraca na otwartą notatkę
            return
        self.open_note(note_id)

    def open_note(self, note_id: int) -> None:
        try:
            note = self.repo.get(note_id)
        except sqlite3.Error as error:
            self.show_database_error(error)
            return
        if note is None:
            self.dialogs.info("Brak notatki", "Ta notatka została już usunięta.")
            self.show_empty_form()
            self.refresh_list()
            return
        self.current_id = note.id
        self.form.show_note(note)
        self.set_status(f"Otwarto notatkę nr {note.id}.")

    def show_empty_form(self) -> None:
        self.current_id = None
        self.form.show_note(None)
        self.note_list.select(None)

    # --- operacje na notatce -------------------------------------------------------------

    def new_note(self) -> None:
        if not self.confirm_discard_changes():
            return
        self.show_empty_form()
        self.form.focus_title()
        self.set_status("Nowa notatka: wpisz tytuł i treść, potem Zapisz.")

    def save_note(self) -> bool:
        title, content = self.form.values()
        try:
            if self.current_id is None:
                self.current_id = self.repo.add(title, content)
                message = f"Dodano notatkę nr {self.current_id}."
            else:
                self.repo.update(self.current_id, title, content)
                message = f"Zapisano zmiany w notatce nr {self.current_id}."
        except NoteValidationError as error:
            self.dialogs.warning("Nie zapisano", str(error))
            return False
        except NoteNotFoundError:
            # ktoś usunął notatkę w międzyczasie — tekst zostaje w formularzu
            self.current_id = None
            self.dialogs.warning(
                "Nie zapisano",
                "Tej notatki nie ma już w bazie. Tekst został w formularzu; "
                "kliknij Zapisz jeszcze raz, aby zapisać go jako nową notatkę.",
            )
            self.refresh_list()
            return False
        except sqlite3.Error as error:
            self.show_database_error(error)
            return False

        self.open_note(self.current_id)
        self.refresh_list()
        self.set_status(message)
        return True

    def cancel_changes(self) -> None:
        if not self.form.has_unsaved_changes():
            self.set_status("Brak zmian do anulowania.")
            return
        if not self.dialogs.ask_yes_no("Anulować zmiany?", "Odrzucić zmiany wprowadzone w formularzu?"):
            return
        if self.current_id is None:
            self.form.show_note(None)
        else:
            self.open_note(self.current_id)
        self.set_status("Przywrócono zapisaną wersję.")

    def delete_note(self) -> None:
        if self.current_id is None:
            return
        title = self.form.loaded_title
        question = f"Usunąć notatkę „{title}”?\n\nTej operacji nie da się cofnąć."
        if not self.dialogs.ask_yes_no("Usunąć notatkę?", question):
            return
        deleted_id = self.current_id
        try:
            self.repo.delete(deleted_id)
        except NoteNotFoundError:
            pass  # już jej nie ma — efekt taki sam, jak po usunięciu
        except sqlite3.Error as error:
            self.show_database_error(error)
            return
        self.show_empty_form()
        self.refresh_list()
        self.set_status(f"Usunięto notatkę nr {deleted_id}.")

    # --- pomocnicze ----------------------------------------------------------------------

    def confirm_discard_changes(self) -> bool:
        """True, jeśli można porzucić formularz (brak zmian albo użytkownik się zgodził)."""
        if not self.form.has_unsaved_changes():
            return True
        return self.dialogs.ask_yes_no(
            "Niezapisane zmiany", "Masz niezapisane zmiany w notatce. Odrzucić je?"
        )

    def show_database_error(self, error: sqlite3.Error) -> None:
        # do logu tylko typ błędu (bez treści notatek); użytkownik dostaje opis
        logger.error("Błąd bazy danych: %s", type(error).__name__)
        self.dialogs.error(
            "Błąd bazy danych",
            f"Operacja na bazie się nie udała:\n{error}\n\nDane w formularzu nie zostały utracone.",
        )
        self.set_status("Błąd bazy danych — operacja nie została wykonana.")

    def close(self) -> None:
        if self.confirm_discard_changes():
            self.root.destroy()
