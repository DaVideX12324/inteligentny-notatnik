"""Lewa część okna: pole wyszukiwania i lista notatek."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from notatnik.models import Note


class NoteList:
    def __init__(
        self,
        parent: tk.Misc,
        on_select: Callable[[int], None],
        on_search: Callable[[], None],
        on_new: Callable[[], None],
    ):
        self.on_select = on_select
        self.on_search = on_search
        self.frame = ttk.Frame(parent, padding=6)
        self.search_text = tk.StringVar()
        self.count_text = tk.StringVar()

        self._build_search_row()
        self._build_tree()
        self._build_bottom_row(on_new)

        self.frame.rowconfigure(1, weight=1)
        self.frame.columnconfigure(0, weight=1)
        # każda zmiana w polu wyszukiwania od razu filtruje listę
        self.search_text.trace_add("write", self._search_changed)

    def _build_search_row(self) -> None:
        row = ttk.Frame(self.frame)
        ttk.Label(row, text="Szukaj:").pack(side="left")
        self.search_entry = ttk.Entry(row, textvariable=self.search_text, width=24)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(row, text="Wyczyść", command=self.clear_search).pack(side="left")
        row.grid(row=0, column=0, sticky="ew", pady=(0, 6))

    def _build_bottom_row(self, on_new: Callable[[], None]) -> None:
        row = ttk.Frame(self.frame)
        ttk.Label(row, textvariable=self.count_text).pack(side="left")
        ttk.Button(row, text="Nowa notatka (Ctrl+N)", command=on_new).pack(side="right")
        row.grid(row=2, column=0, sticky="ew", pady=(6, 0))

    def _build_tree(self) -> None:
        box = ttk.Frame(self.frame)
        self.tree = ttk.Treeview(
            box, columns=("title", "updated"), show="headings", selectmode="browse"
        )
        self.tree.heading("title", text="Tytuł", anchor="w")
        self.tree.heading("updated", text="Zmieniona", anchor="w")
        self.tree.column("title", width=230, minwidth=120, anchor="w")
        self.tree.column("updated", width=125, minwidth=125, stretch=False, anchor="w")
        scrollbar = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        box.grid(row=1, column=0, sticky="nsew")
        self.tree.bind("<<TreeviewSelect>>", self._selection_changed)

    # --- wyświetlanie ----------------------------------------------------------------

    def show(self, notes: list[Note], selected_id: int | None) -> None:
        """Wypełnia listę od nowa i zaznacza otwartą notatkę (jeśli jest na liście)."""
        self.tree.delete(*self.tree.get_children())
        for note in notes:
            self.tree.insert("", "end", iid=str(note.id), values=(note.title, note.updated_at))
        self.select(selected_id)

        if self.search_text.get().strip():
            self.count_text.set(f"Znalezione notatki: {len(notes)}")
        else:
            self.count_text.set(f"Wszystkie notatki: {len(notes)}")

    def select(self, note_id: int | None) -> None:
        """Zaznacza notatkę na liście bez otwierania jej (otwarcie robi aplikacja)."""
        if note_id is not None and self.tree.exists(str(note_id)):
            self.tree.selection_set(str(note_id))
            self.tree.see(str(note_id))
        else:
            self.tree.selection_set(())

    def shown_ids(self) -> list[int]:
        ids = []
        for item in self.tree.get_children():
            ids.append(int(item))
        return ids

    def clear_search(self) -> None:
        self.search_text.set("")

    # --- zdarzenia ---------------------------------------------------------------------

    def _selection_changed(self, _event: tk.Event) -> None:
        selection = self.tree.selection()
        if selection:
            self.on_select(int(selection[0]))

    def _search_changed(self, *_args: object) -> None:
        self.on_search()
