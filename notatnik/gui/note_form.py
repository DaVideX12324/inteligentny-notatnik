"""Prawa część okna: formularz edycji jednej notatki."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from notatnik.models import Note


class NoteForm:
    def __init__(
        self,
        parent: tk.Misc,
        on_save: Callable[[], None],
        on_cancel: Callable[[], None],
        on_delete: Callable[[], None],
    ):
        self.frame = ttk.LabelFrame(parent, text="Notatka", padding=8)
        self.title_text = tk.StringVar()
        self.dates_text = tk.StringVar()
        # tekst wczytany z bazy — porównujemy z nim, żeby wykryć niezapisane zmiany
        self.loaded_title = ""
        self.loaded_content = ""

        ttk.Label(self.frame, text="Tytuł:").grid(row=0, column=0, sticky="w")
        self.title_entry = ttk.Entry(self.frame, textvariable=self.title_text)
        self.title_entry.grid(row=1, column=0, sticky="ew", pady=(0, 6))

        ttk.Label(self.frame, text="Treść:").grid(row=2, column=0, sticky="w")
        self._build_content(row=3)

        ttk.Label(self.frame, textvariable=self.dates_text, foreground="gray").grid(
            row=4, column=0, sticky="w", pady=(4, 0)
        )
        self._build_buttons(row=5, on_save=on_save, on_cancel=on_cancel, on_delete=on_delete)

        self.frame.rowconfigure(3, weight=1)
        self.frame.columnconfigure(0, weight=1)

    def _build_content(self, row: int) -> None:
        box = ttk.Frame(self.frame)
        self.content = tk.Text(
            box, wrap="word", undo=True, height=16, font="TkTextFont", padx=4, pady=4
        )
        scrollbar = ttk.Scrollbar(box, orient="vertical", command=self.content.yview)
        self.content.configure(yscrollcommand=scrollbar.set)
        self.content.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        box.grid(row=row, column=0, sticky="nsew")

    def _build_buttons(
        self,
        row: int,
        on_save: Callable[[], None],
        on_cancel: Callable[[], None],
        on_delete: Callable[[], None],
    ) -> None:
        buttons = ttk.Frame(self.frame)
        self.save_button = ttk.Button(buttons, text="Zapisz (Ctrl+S)", command=on_save)
        self.cancel_button = ttk.Button(buttons, text="Anuluj zmiany", command=on_cancel)
        self.delete_button = ttk.Button(buttons, text="Usuń notatkę", command=on_delete)
        self.save_button.pack(side="left")
        self.cancel_button.pack(side="left", padx=6)
        self.delete_button.pack(side="right")
        buttons.grid(row=row, column=0, sticky="ew", pady=(8, 0))

    # --- dane formularza ---------------------------------------------------------------

    def show_note(self, note: Note | None) -> None:
        """Wyświetla notatkę z bazy albo pusty formularz nowej notatki (note=None)."""
        if note is None:
            self.frame.configure(text="Nowa notatka")
            self.dates_text.set("Jeszcze niezapisana.")
            self.delete_button.state(["disabled"])
            self.loaded_title = ""
            self.loaded_content = ""
        else:
            self.frame.configure(text=f"Notatka nr {note.id}")
            self.dates_text.set(f"Utworzona: {note.created_at}    Zmieniona: {note.updated_at}")
            self.delete_button.state(["!disabled"])
            self.loaded_title = note.title
            self.loaded_content = note.content
        self.set_values(self.loaded_title, self.loaded_content)

    def set_values(self, title: str, content: str) -> None:
        self.title_text.set(title)
        self.content.delete("1.0", "end")
        self.content.insert("1.0", content)
        self.content.edit_reset()  # Ctrl+Z nie cofa do poprzedniej notatki

    def values(self) -> tuple[str, str]:
        # "end-1c": widżet Text zawsze dokleja na końcu znak nowej linii, którego nikt nie wpisał
        return self.title_text.get(), self.content.get("1.0", "end-1c")

    def has_unsaved_changes(self) -> bool:
        title, content = self.values()
        return title != self.loaded_title or content != self.loaded_content

    def focus_title(self) -> None:
        self.title_entry.focus_set()
