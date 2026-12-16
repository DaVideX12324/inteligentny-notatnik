"""Uruchomienie okna notatnika.

    python run_gui.py                 # baza data/notatki.db
    python run_gui.py --db inna.db    # inny plik bazy
"""

import argparse
import logging
import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from notatnik.gui.app import NotesApp
from notatnik.repository import NoteRepository

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_DB = PROJECT_ROOT / "data" / "notatki.db"


def main() -> None:
    parser = argparse.ArgumentParser(description="Inteligentny notatnik lokalny.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"plik bazy (domyślnie {DEFAULT_DB})")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    root = tk.Tk()
    repo = NoteRepository(args.db)
    try:
        repo.initialize()
    except sqlite3.Error as error:
        root.withdraw()
        messagebox.showerror("Błąd bazy danych", f"Nie można otworzyć bazy {args.db}:\n{error}")
        root.destroy()
        return

    NotesApp(root, repo)
    root.mainloop()


if __name__ == "__main__":
    main()
