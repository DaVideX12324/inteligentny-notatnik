"""Okna komunikatów. Osobna klasa, żeby w testach podmienić ją na wersję bez okien."""

import tkinter as tk
from tkinter import messagebox


class Dialogs:
    def __init__(self, parent: tk.Misc):
        self.parent = parent

    def ask_yes_no(self, title: str, message: str) -> bool:
        return messagebox.askyesno(title, message, icon="warning", parent=self.parent)

    def warning(self, title: str, message: str) -> None:
        messagebox.showwarning(title, message, parent=self.parent)

    def error(self, title: str, message: str) -> None:
        messagebox.showerror(title, message, parent=self.parent)

    def info(self, title: str, message: str) -> None:
        messagebox.showinfo(title, message, parent=self.parent)
