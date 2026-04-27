"""
Flashcard Study App v2 — Entry Point
Run with: python main.py
"""
import tkinter as tk
from app.gui import FlashcardApp

if __name__ == "__main__":
    root = tk.Tk()
    app = FlashcardApp(root)
    root.mainloop()
