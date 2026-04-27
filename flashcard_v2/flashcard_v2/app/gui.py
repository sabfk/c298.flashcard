"""
gui.py — Flashcard Study App v2 — Complete Modern GUI
Features: sidebar nav, toast notifications, theme toggle, heatmap,
          forecast chart, card timer, hint system, tag filtering,
          daily goal tracker, search, animated progress ring, settings
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import os, time, math
from app import database as db
from app.study import StudySession
from app.settings import load as load_settings, save as save_settings, get_theme, DECK_COLORS

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    import matplotlib
    matplotlib.use("TkAgg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from datetime import datetime as mdt
    MPL_AVAILABLE = True
except ImportError:
    MPL_AVAILABLE = False

from datetime import datetime, timedelta


# ── Theme helpers ─────────────────────────────────────────────────────────────

T = {}  # active theme dict — populated on init


def apply_theme(theme_dict):
    global T
    T = theme_dict


def _mix(hex1, hex2, t=0.15):
    h1, h2 = hex1.lstrip("#"), hex2.lstrip("#")
    r = int(int(h1[0:2],16)*(1-t) + int(h2[0:2],16)*t)
    g = int(int(h1[2:4],16)*(1-t) + int(h2[2:4],16)*t)
    b_ = int(int(h1[4:6],16)*(1-t) + int(h2[4:6],16)*t)
    return f"#{r:02x}{g:02x}{b_:02x}"


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2],16) for i in (0,2,4))


def btn(parent, text, cmd, color=None, fg=None, w=None, font=None, pad=(12,7)):
    color = color or T["ACCENT"]
    fg = fg or T["BG"] if color not in (T.get("SURFACE2",""), T.get("SURFACE","")) else T["TEXT"]
    font = font or ("Segoe UI", 11)
    kw = {"width": w} if w else {}
    b = tk.Button(parent, text=text, command=cmd, bg=color, fg=fg,
                  activebackground=_mix(color, "#ffffff"), activeforeground=fg,
                  relief="flat", cursor="hand2", font=font,
                  padx=pad[0], pady=pad[1], bd=0, **kw)
    b.bind("<Enter>", lambda e: b.config(bg=_mix(color, "#ffffff")))
    b.bind("<Leave>", lambda e: b.config(bg=color))
    return b


def lbl(parent, text, font=None, fg=None, bg=None, **kw):
    font = font or ("Segoe UI", 11)
    fg = fg or T.get("TEXT", "#e6edf3")
    bg = bg or T.get("BG", "#0d1117")
    return tk.Label(parent, text=text, font=font, fg=fg, bg=bg, **kw)


def sep(parent):
    return tk.Frame(parent, bg=T.get("BORDER","#30363d"), height=1)


def entry(parent, **kw):
    return tk.Entry(parent, bg=T["SURFACE2"], fg=T["TEXT"],
                    insertbackground=T["TEXT"], relief="flat",
                    highlightthickness=1, highlightbackground=T["BORDER"],
                    highlightcolor=T["ACCENT"], **kw)


def scrollable(parent):
    outer = tk.Frame(parent, bg=T["BG"])
    canvas = tk.Canvas(outer, bg=T["BG"], highlightthickness=0)
    sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    inner = tk.Frame(canvas, bg=T["BG"])
    inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0,0), window=inner, anchor="nw")
    canvas.configure(yscrollcommand=sb.set)
    canvas.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    for w in (canvas, inner, outer):
        w.bind("<MouseWheel>", lambda e, c=canvas: c.yview_scroll(int(-1*(e.delta/120)), "units"))
    return outer, inner, canvas


def stat_pill(parent, label_text, value, color=None, bg=None):
    color = color or T["ACCENT"]
    bg = bg or T["SURFACE2"]
    f = tk.Frame(parent, bg=bg, padx=18, pady=14)
    tk.Label(f, text=str(value), font=("Segoe UI", 22, "bold"), fg=color, bg=bg).pack()
    tk.Label(f, text=label_text, font=("Segoe UI", 9), fg=T["MUTED"], bg=bg).pack()
    return f


def dialog(parent, title, w=460, h=300):
    win = tk.Toplevel(parent)
    win.title(title)
    win.configure(bg=T["BG"])
    win.geometry(f"{w}x{h}")
    win.resizable(True, True)
    win.grab_set()
    win.focus_set()
    return win


class Toast:
    """Non-blocking notification that fades in the corner."""
    def __init__(self, root, message, kind="info"):
        colors = {"info": T["ACCENT"], "success": T["ACCENT2"], "error": T["DANGER"], "warn": T["WARNING"]}
        color = colors.get(kind, T["ACCENT"])
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=T["SURFACE2"])
        bar = tk.Frame(self.win, bg=color, width=4)
        bar.pack(side="left", fill="y")
        tk.Label(self.win, text=message, bg=T["SURFACE2"], fg=T["TEXT"],
                 font=("Segoe UI", 11), padx=14, pady=10).pack(side="left")
        root.update_idletasks()
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        self.win.update_idletasks()
        tw, th = self.win.winfo_width(), self.win.winfo_height()
        self.win.geometry(f"+{sw - tw - 20}+{sh - th - 60}")
        self.win.after(2500, self.win.destroy)


# ── App Shell ─────────────────────────────────────────────────────────────────

class FlashcardApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Flashcard Study App")
        self.root.geometry("1060x720")
        self.root.minsize(860, 580)

        self.settings = load_settings()
        theme_dict, theme_name = get_theme()
        apply_theme(theme_dict)
        self.root.configure(bg=T["BG"])

        db.init_db()
        self._seed()

        self.current_deck = None
        self._build_layout()
        self._build_frames()

        self.root.bind("<Control-f>", lambda e: self.show("search"))
        self.root.bind("<Control-h>", lambda e: self.show("home"))
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.show("home")

    def _seed(self):
        if not db.get_all_decks():
            db.create_deck("Python Basics", "Core Python concepts", "python,programming", "#58a6ff")
            decks = db.get_all_decks()
            did = decks[0]["id"]
            sample = [
                ("What does `len()` do?", "Returns the number of items in an object.", "Count items in a list, string, dict, etc.", "builtins"),
                ("What is a list comprehension?", "[expr for item in iterable if condition]", "Think: new list from old list with a filter.", "syntax"),
                ("How do you open a file safely?", "Use `with open(path) as f:` — auto-closes on exit.", "The 'with' keyword is a context manager.", "files"),
                ("What is a decorator?", "A function that wraps another to add behavior.", "Think: @login_required wrapping a view.", "advanced"),
                ("What does `*args` mean?", "Collects extra positional arguments into a tuple.", "Used in function definitions.", "syntax"),
                ("What is a lambda?", "An anonymous one-line function: `lambda x: x + 1`", "Lambda = one expression only, no statements.", "syntax"),
                ("What does `enumerate()` do?", "Returns (index, value) pairs when iterating.", "for i, val in enumerate(my_list)", "builtins"),
                ("What is `None` in Python?", "Python's null value — represents absence of a value.", "Equivalent to null/nil in other languages.", "basics"),
                ("What does `zip()` do?", "Combines multiple iterables element-by-element into tuples.", "zip([1,2],[3,4]) → [(1,3),(2,4)]", "builtins"),
                ("What is a generator?", "A function using `yield` to produce values lazily.", "Saves memory — values computed on demand.", "advanced"),
            ]
            for q, a, h, t in sample:
                db.add_card(did, q, a, hint=h, tags=t)

    def _build_layout(self):
        # Sidebar
        self.sidebar = tk.Frame(self.root, bg=T["SURFACE"], width=180)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # Logo
        logo = tk.Frame(self.sidebar, bg=T["SURFACE"], pady=20)
        logo.pack(fill="x")
        tk.Label(logo, text="🃏", bg=T["SURFACE"], font=("Segoe UI", 28)).pack()
        tk.Label(logo, text="Flashcard", bg=T["SURFACE"], fg=T["ACCENT"],
                 font=("Segoe UI", 13, "bold")).pack()

        sep(self.sidebar).pack(fill="x", padx=12, pady=4)

        # Nav buttons
        self._nav_btns = {}
        nav_items = [
            ("🏠  Home", "home"),
            ("📚  Decks", "decks"),
            ("✏️  Cards", "cards"),
            ("📖  Study", "study"),
            ("📊  Stats", "stats"),
            ("🔍  Search", "search"),
            ("⚙️  Settings", "settings_screen"),
        ]
        for label_text, screen in nav_items:
            b = tk.Button(self.sidebar, text=label_text, anchor="w",
                          bg=T["SURFACE"], fg=T["MUTED"],
                          activebackground=T["SURFACE2"], activeforeground=T["TEXT"],
                          relief="flat", font=("Segoe UI", 11), cursor="hand2",
                          padx=20, pady=10, bd=0,
                          command=lambda s=screen: self.show(s))
            b.pack(fill="x")
            self._nav_btns[screen] = b

        sep(self.sidebar).pack(fill="x", padx=12, pady=8)

        # Streak display
        self.streak_frame = tk.Frame(self.sidebar, bg=T["SURFACE"])
        self.streak_frame.pack(fill="x", padx=12)
        self.streak_lbl = tk.Label(self.streak_frame, text="", bg=T["SURFACE"],
                                    fg=T["ORANGE"] if "ORANGE" in T else "#ffa657",
                                    font=("Segoe UI", 11, "bold"))
        self.streak_lbl.pack()

        # Daily goal bar
        self.goal_frame = tk.Frame(self.sidebar, bg=T["SURFACE"], pady=10, padx=12)
        self.goal_frame.pack(fill="x", side="bottom")
        self.goal_lbl = tk.Label(self.goal_frame, text="", bg=T["SURFACE"],
                                  fg=T["MUTED"], font=("Segoe UI", 9))
        self.goal_lbl.pack(anchor="w")
        self.goal_canvas = tk.Canvas(self.goal_frame, bg=T["SURFACE2"], height=6,
                                      highlightthickness=0)
        self.goal_canvas.pack(fill="x", pady=4)
        self.goal_fill = None

        # Theme toggle at bottom of sidebar
        self.theme_btn = tk.Button(self.sidebar, text="☀️ Light Mode",
                                    bg=T["SURFACE"], fg=T["MUTED"],
                                    activebackground=T["SURFACE2"], relief="flat",
                                    font=("Segoe UI", 9), cursor="hand2", pady=6,
                                    command=self._toggle_theme)
        self.theme_btn.pack(side="bottom", fill="x", padx=12, pady=8)

        # Main content area
        self.content = tk.Frame(self.root, bg=T["BG"])
        self.content.pack(side="left", fill="both", expand=True)

        # Top bar
        self.topbar = tk.Frame(self.content, bg=T["SURFACE"], pady=10, padx=20)
        self.topbar.pack(fill="x")
        self.breadcrumb = tk.Label(self.topbar, text="Home", bg=T["SURFACE"],
                                    fg=T["MUTED"], font=("Segoe UI", 10))
        self.breadcrumb.pack(side="left")

        sep(self.content).pack(fill="x")

        # Frame container
        self.container = tk.Frame(self.content, bg=T["BG"])
        self.container.pack(fill="both", expand=True)

    def _build_frames(self):
        self.frames = {}
        for name, cls in [
            ("home", HomeScreen), ("decks", DeckScreen), ("cards", CardScreen),
            ("study", StudyScreen), ("stats", StatsScreen),
            ("search", SearchScreen), ("settings_screen", SettingsScreen)
        ]:
            f = cls(self.container, self)
            self.frames[name] = f
            f.place(relx=0, rely=0, relwidth=1, relheight=1)

    def show(self, name, **kwargs):
        for screen, b in self._nav_btns.items():
            active = screen == name
            b.config(bg=T["SURFACE2"] if active else T["SURFACE"],
                     fg=T["TEXT"] if active else T["MUTED"],
                     font=("Segoe UI", 11, "bold") if active else ("Segoe UI", 11))
        crumbs = {"home":"Home","decks":"Decks","cards":"Cards — " + (self.current_deck["name"] if self.current_deck else ""),
                  "study":"Study","stats":"Statistics","search":"Search","settings_screen":"Settings"}
        self.breadcrumb.config(text=crumbs.get(name, name.title()))
        f = self.frames[name]
        if hasattr(f, "refresh"):
            f.refresh(**kwargs)
        f.tkraise()
        self._refresh_sidebar()

    def _refresh_sidebar(self):
        s = db.get_streak()
        streak = s["current_streak"]
        self.streak_lbl.config(text=f"🔥 {streak} day streak" if streak > 0 else "")
        goal = self.settings.get("daily_goal", 20)
        done = db.get_daily_progress()
        pct = min(done / goal, 1.0) if goal > 0 else 0
        self.goal_lbl.config(text=f"Daily goal: {done}/{goal}")
        self.goal_canvas.update_idletasks()
        w = self.goal_canvas.winfo_width()
        self.goal_canvas.delete("all")
        self.goal_canvas.create_rectangle(0, 0, w, 6, fill=T["SURFACE2"], outline="")
        fill_w = int(w * pct)
        if fill_w > 0:
            col = T["ACCENT2"] if pct >= 1.0 else T["ACCENT"]
            self.goal_canvas.create_rectangle(0, 0, fill_w, 6, fill=col, outline="")

    def toast(self, msg, kind="info"):
        Toast(self.root, msg, kind)

    def _toggle_theme(self):
        current = self.settings.get("theme", "dark")
        new_theme = "light" if current == "dark" else "dark"
        self.settings["theme"] = new_theme
        save_settings(self.settings)
        self.toast("Restart the app to apply the new theme.", "info")
        self.theme_btn.config(text="🌙 Dark Mode" if new_theme == "light" else "☀️ Light Mode")

    def _on_close(self):
        study = self.frames.get("study")
        if study and study.session:
            study.session.finish()
        self.root.destroy()


# ── Home ──────────────────────────────────────────────────────────────────────

class HomeScreen(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["BG"])
        self.app = app
        self._build()

    def _build(self):
        wrap = tk.Frame(self, bg=T["BG"])
        wrap.place(relx=0.5, rely=0.45, anchor="center")

        tk.Label(wrap, text="🃏", bg=T["BG"], font=("Segoe UI", 60)).pack()
        tk.Label(wrap, text="Flashcard Study App", bg=T["BG"], fg=T["TEXT"],
                 font=("Segoe UI", 28, "bold")).pack(pady=(8,4))
        tk.Label(wrap, text="Spaced repetition · Smart scheduling · Track everything",
                 bg=T["BG"], fg=T["MUTED"], font=("Segoe UI", 12)).pack()

        self.stat_row = tk.Frame(wrap, bg=T["BG"])
        self.stat_row.pack(pady=28)

        brow = tk.Frame(wrap, bg=T["BG"])
        brow.pack()
        btn(brow, "Browse Decks →", lambda: self.app.show("decks")).pack(side="left", padx=6)
        btn(brow, "📊  Stats", lambda: self.app.show("stats"),
            T["SURFACE2"], T["TEXT"]).pack(side="left", padx=6)
        btn(brow, "🔍  Search", lambda: self.app.show("search"),
            T["SURFACE2"], T["TEXT"]).pack(side="left", padx=6)

        tk.Label(self, text="Ctrl+F: Search  ·  Ctrl+H: Home",
                 bg=T["BG"], fg=T["BORDER"], font=("Segoe UI", 9)
                 ).place(relx=1.0, rely=1.0, anchor="se", x=-12, y=-8)

    def refresh(self, **kw):
        for w in self.stat_row.winfo_children():
            w.destroy()
        g = db.get_global_stats()
        streak = db.get_streak()
        items = [("Decks", g["total_decks"], T["ACCENT"]),
                 ("Cards", g["total_cards"], T["ACCENT2"]),
                 ("Sessions", g["total_sessions"], T["PURPLE"]),
                 ("Accuracy", f"{g['accuracy']}%", T["ORANGE"]),
                 ("Best Streak", f"{streak['longest_streak']}d", T["WARNING"])]
        for ltxt, val, col in items:
            stat_pill(self.stat_row, ltxt, val, col).pack(side="left", padx=5)

        # Due today callout
        today = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = db.get_connection()
        due = conn.execute("SELECT COUNT(*) FROM cards WHERE next_review<=?", (today,)).fetchone()[0]
        conn.close()
        if due > 0:
            self._due_banner(due)

    def _due_banner(self, due):
        banner = tk.Frame(self.stat_row.master, bg=T["SURFACE2"], padx=16, pady=10)
        banner.pack(pady=(12,0))
        tk.Label(banner, text=f"🔔  {due} cards are due for review today!",
                 bg=T["SURFACE2"], fg=T["WARNING"], font=("Segoe UI", 11, "bold")).pack(side="left")
        btn(banner, "Study Now →", lambda: self.app.show("decks"),
            T["WARNING"], T["BG"]).pack(side="left", padx=12)


# ── Decks ─────────────────────────────────────────────────────────────────────

class DeckScreen(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["BG"])
        self.app = app
        self._build()

    def _build(self):
        top = tk.Frame(self, bg=T["BG"], padx=24, pady=16)
        top.pack(fill="x")
        lbl(top, "Your Decks", ("Segoe UI", 18, "bold")).pack(side="left")
        rb = tk.Frame(top, bg=T["BG"])
        rb.pack(side="right")
        btn(rb, "+ New Deck", self._new_deck).pack(side="left", padx=4)
        btn(rb, "Import CSV", self._import_csv, T["SURFACE2"], T["TEXT"]).pack(side="left", padx=4)
        btn(rb, "💾 Backup", self._backup, T["SURFACE2"], T["TEXT"]).pack(side="left", padx=4)
        btn(rb, "📂 Restore", self._restore, T["SURFACE2"], T["TEXT"]).pack(side="left", padx=4)
        sep(self).pack(fill="x", padx=24)

        sf = tk.Frame(self, bg=T["BG"], padx=24, pady=10)
        sf.pack(fill="x")
        self.search_e = entry(sf, font=("Segoe UI",11))
        self.search_e.pack(fill="x", ipady=6)
        self.search_e.insert(0, "🔍  Filter decks...")
        self.search_e.bind("<FocusIn>", lambda e: (self.search_e.delete(0,"end") if "Filter" in self.search_e.get() else None))
        self.search_e.bind("<FocusOut>", lambda e: (self.search_e.insert(0,"🔍  Filter decks...") if not self.search_e.get() else None))
        self.search_e.bind("<KeyRelease>", lambda e: self._render())

        outer, self.inner, _ = scrollable(self)
        outer.pack(fill="both", expand=True, padx=24, pady=4)

    def refresh(self, **kw):
        self._render()

    def _render(self):
        for w in self.inner.winfo_children():
            w.destroy()
        q = self.search_e.get().replace("🔍  Filter decks...","").strip().lower()
        decks = [d for d in db.get_all_decks()
                 if not q or q in d["name"].lower() or q in d.get("tags","").lower()]
        if not decks:
            lbl(self.inner, "No decks found.", fg=T["MUTED"]).pack(pady=40)
            return
        for deck in decks:
            self._deck_tile(deck)

    def _deck_tile(self, deck):
        color = deck.get("color", T["ACCENT"])
        tile = tk.Frame(self.inner, bg=T["SURFACE"], pady=0)
        tile.pack(fill="x", pady=6)

        # Color stripe
        stripe = tk.Frame(tile, bg=color, width=5)
        stripe.pack(side="left", fill="y")

        body = tk.Frame(tile, bg=T["SURFACE"], padx=16, pady=14)
        body.pack(side="left", fill="x", expand=True)

        due = len(db.get_due_cards(deck["id"]))
        due_badge = f"  🔔 {due} due" if due else ""
        tags = deck.get("tags","")

        name_row = tk.Frame(body, bg=T["SURFACE"])
        name_row.pack(fill="x")
        tk.Label(name_row, text=deck["name"], bg=T["SURFACE"], fg=T["TEXT"],
                 font=("Segoe UI", 13, "bold")).pack(side="left")
        if due:
            tk.Label(name_row, text=f" {due} due", bg=color, fg=T["BG"],
                     font=("Segoe UI", 9, "bold"), padx=6, pady=2).pack(side="left", padx=6)

        meta = f"{deck['card_count']} cards"
        if tags:
            meta += f"   🏷 {tags}"
        tk.Label(body, text=meta, bg=T["SURFACE"], fg=T["MUTED"],
                 font=("Segoe UI", 10)).pack(anchor="w")

        right = tk.Frame(tile, bg=T["SURFACE"], padx=12, pady=14)
        right.pack(side="right")

        actions = [
            ("▶ Study", lambda d=deck: self._study(d), T["ACCENT2"]),
            ("✏ Edit",  lambda d=deck: self._edit(d),  T["ACCENT"]),
            ("⧉ Dupe",  lambda d=deck: self._dupe(d),  T["SURFACE2"]),
            ("↓ Export",lambda d=deck: self._export(d), T["SURFACE2"]),
            ("✕ Delete",lambda d=deck: self._delete(d), T["DANGER"]),
        ]
        for txt, cmd, col in actions:
            fg = T["BG"] if col not in (T["SURFACE2"],) else T["TEXT"]
            btn(right, txt, cmd, col, fg, font=("Segoe UI",9)).pack(side="left", padx=3)

    def _new_deck(self):
        win = dialog(self, "New Deck", 420, 300)
        lbl(win, "Deck name", ("Segoe UI",9), T["MUTED"]).pack(anchor="w", padx=20, pady=(16,2))
        name_e = entry(win, font=("Segoe UI",11)); name_e.pack(fill="x", padx=20, ipady=6)
        lbl(win, "Description (optional)", ("Segoe UI",9), T["MUTED"]).pack(anchor="w", padx=20, pady=(10,2))
        desc_e = entry(win, font=("Segoe UI",11)); desc_e.pack(fill="x", padx=20, ipady=6)
        lbl(win, "Tags (comma-separated)", ("Segoe UI",9), T["MUTED"]).pack(anchor="w", padx=20, pady=(10,2))
        tags_e = entry(win, font=("Segoe UI",11)); tags_e.pack(fill="x", padx=20, ipady=6)

        # Color picker
        color_frame = tk.Frame(win, bg=T["BG"], padx=20, pady=8)
        color_frame.pack(fill="x")
        lbl(color_frame, "Color:", ("Segoe UI",9), T["MUTED"]).pack(side="left")
        chosen = tk.StringVar(value=DECK_COLORS[0])
        for col in DECK_COLORS:
            c = tk.Frame(color_frame, bg=col, width=18, height=18, cursor="hand2")
            c.pack(side="left", padx=3)
            c.bind("<Button-1>", lambda e, v=col, f=color_frame: [chosen.set(v),
                   [x.config(relief="sunken" if x.cget("bg")==v else "flat") for x in f.winfo_children() if isinstance(x, tk.Frame)]])

        def save():
            n = name_e.get().strip()
            if not n: return
            ok, msg = db.create_deck(n, desc_e.get().strip(), tags_e.get().strip(), chosen.get())
            if ok:
                win.destroy(); self._render()
                self.app.toast(f"Deck '{n}' created!", "success")
            else:
                self.app.toast(msg, "error")
        btn(win, "Create Deck", save).pack(pady=10)
        name_e.focus_set()
        win.bind("<Return>", lambda e: save())

    def _study(self, deck):
        self.app.current_deck = deck; self.app.show("study")

    def _edit(self, deck):
        self.app.current_deck = deck; self.app.show("cards")

    def _dupe(self, deck):
        db.duplicate_deck(deck["id"]); self._render()
        self.app.toast(f"'{deck['name']}' duplicated.", "success")

    def _delete(self, deck):
        if messagebox.askyesno("Delete", f"Delete '{deck['name']}' and all its cards?", parent=self):
            db.delete_deck(deck["id"]); self._render()
            self.app.toast("Deck deleted.", "warn")

    def _export(self, deck):
        path = filedialog.asksaveasfilename(defaultextension=".csv",
            filetypes=[("CSV","*.csv")], initialfile=f"{deck['name']}.csv", parent=self)
        if path:
            db.export_deck_csv(deck["id"], path)
            self.app.toast(f"Exported to {os.path.basename(path)}", "success")

    def _import_csv(self):
        decks = db.get_all_decks()
        if not decks:
            self.app.toast("Create a deck first.", "warn"); return
        win = dialog(self, "Import CSV", 360, 170)
        lbl(win, "Import into:", ("Segoe UI",9), T["MUTED"]).pack(pady=(16,4))
        var = tk.StringVar(value=decks[0]["name"])
        ttk.Combobox(win, values=[d["name"] for d in decks], textvariable=var, state="readonly").pack()
        def do():
            path = filedialog.askopenfilename(filetypes=[("CSV","*.csv")], parent=win)
            if not path: return
            did = next(d["id"] for d in decks if d["name"]==var.get())
            n = db.import_deck_csv(did, path)
            win.destroy(); self._render()
            self.app.toast(f"{n} cards imported.", "success")
        btn(win, "Choose File…", do).pack(pady=14)

    def _backup(self):
        path = filedialog.asksaveasfilename(defaultextension=".zip",
            filetypes=[("Zip","*.zip")], initialfile="flashcard_backup.zip", parent=self)
        if path:
            db.backup_database(path)
            self.app.toast("Backup saved.", "success")

    def _restore(self):
        path = filedialog.askopenfilename(filetypes=[("Zip","*.zip")], parent=self)
        if path and messagebox.askyesno("Restore", "Overwrite current data?", parent=self):
            db.restore_database(path)
            self.app.toast("Restored — please restart the app.", "info")


# ── Cards ─────────────────────────────────────────────────────────────────────

class CardScreen(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["BG"])
        self.app = app
        self.tag_filter = None
        self._build()

    def _build(self):
        top = tk.Frame(self, bg=T["BG"], padx=24, pady=14)
        top.pack(fill="x")
        self.title_lbl = lbl(top, "Cards", ("Segoe UI", 18, "bold"))
        self.title_lbl.pack(side="left")
        rb = tk.Frame(top, bg=T["BG"]); rb.pack(side="right")
        btn(rb, "← Back", lambda: self.app.show("decks"), T["SURFACE2"], T["TEXT"]).pack(side="left", padx=3)
        btn(rb, "+ Card", self._add_card).pack(side="left", padx=3)
        btn(rb, "Export CSV", self._export, T["SURFACE2"], T["TEXT"]).pack(side="left", padx=3)
        btn(rb, "📄 Report", self._report, T["SURFACE2"], T["TEXT"]).pack(side="left", padx=3)
        sep(self).pack(fill="x", padx=24)

        self.tag_bar = tk.Frame(self, bg=T["BG"], padx=24, pady=8)
        self.tag_bar.pack(fill="x")

        outer, self.inner, _ = scrollable(self)
        outer.pack(fill="both", expand=True, padx=24)

    def refresh(self, **kw):
        deck = self.app.current_deck
        if not deck: return
        self.title_lbl.config(text=f"Cards — {deck['name']}")
        self.tag_filter = None
        self._refresh_tags()
        self._render_cards()

    def _refresh_tags(self):
        for w in self.tag_bar.winfo_children(): w.destroy()
        deck = self.app.current_deck
        if not deck: return
        tags = db.get_deck_tags(deck["id"])
        if not tags: return
        lbl(self.tag_bar, "Filter:", ("Segoe UI",9), T["MUTED"]).pack(side="left", padx=(0,6))
        for label_text, tag_val in [("All", None)] + [(t, t) for t in tags]:
            active = self.tag_filter == tag_val
            col = T["ACCENT"] if active else T["SURFACE2"]
            fg = T["BG"] if active else T["TEXT"]
            b = btn(self.tag_bar, label_text, lambda v=tag_val: self._set_tag(v), col, fg, font=("Segoe UI",9))
            b.pack(side="left", padx=2)

    def _set_tag(self, tag):
        self.tag_filter = tag
        self._refresh_tags()
        self._render_cards()

    def _render_cards(self):
        for w in self.inner.winfo_children(): w.destroy()
        deck = self.app.current_deck
        if not deck: return
        cards = db.get_cards(deck["id"], self.tag_filter)
        if not cards:
            lbl(self.inner, "No cards here yet. Add one above!", fg=T["MUTED"]).pack(pady=40)
            return
        for i, card in enumerate(cards):
            self._card_row(i, card)

    def _card_row(self, i, card):
        row = tk.Frame(self.inner, bg=T["SURFACE"], pady=10, padx=16)
        row.pack(fill="x", pady=3)
        lbl(row, f"{i+1}", ("Segoe UI",10), T["MUTED"], T["SURFACE"], width=3).pack(side="left")
        mid = tk.Frame(row, bg=T["SURFACE"]); mid.pack(side="left", fill="x", expand=True)
        tk.Label(mid, text=card["question"][:100], bg=T["SURFACE"], fg=T["TEXT"],
                 font=("Segoe UI",11), anchor="w").pack(fill="x")
        tk.Label(mid, text=card["answer"][:100], bg=T["SURFACE"], fg=T["MUTED"],
                 font=("Segoe UI",10), anchor="w").pack(fill="x")
        if card.get("hint"):
            tk.Label(mid, text=f"💡 {card['hint'][:80]}", bg=T["SURFACE"], fg=T["WARNING"],
                     font=("Segoe UI",9), anchor="w").pack(fill="x")
        if card.get("tags"):
            tk.Label(mid, text=f"🏷 {card['tags']}", bg=T["SURFACE"], fg=T["PURPLE"],
                     font=("Segoe UI",9), anchor="w").pack(fill="x")
        total = card["times_correct"] + card["times_wrong"]
        if total > 0:
            wr = round(card["times_wrong"]/total*100)
            col = T["DANGER"] if wr > 60 else T["WARNING"] if wr > 30 else T["ACCENT2"]
            tk.Label(mid, text=f"✗ {wr}% wrong  ({total} attempts)",
                     bg=T["SURFACE"], fg=col, font=("Segoe UI",9), anchor="w").pack(fill="x")
        right = tk.Frame(row, bg=T["SURFACE"]); right.pack(side="right")
        btn(right, "Edit", lambda c=card: self._edit_card(c), T["SURFACE2"], T["TEXT"], font=("Segoe UI",9)).pack(side="left", padx=2)
        btn(right, "Del",  lambda c=card: self._del_card(c),  T["DANGER"],   T["BG"],   font=("Segoe UI",9)).pack(side="left", padx=2)

    def _add_card(self):
        deck = self.app.current_deck
        if deck: self._card_dialog(deck["id"])

    def _edit_card(self, card):
        self._card_dialog(card["deck_id"], card)

    def _card_dialog(self, deck_id, card=None):
        win = dialog(self, "Edit Card" if card else "New Card", 540, 560)
        fields = [("Question *", 4, "question"), ("Answer *", 4, "answer"),
                  ("Hint (optional)", 2, "hint")]
        widgets = {}
        for label_text, h, key in fields:
            lbl(win, label_text, ("Segoe UI",9), T["MUTED"]).pack(anchor="w", padx=20, pady=(10,2))
            t = tk.Text(win, height=h, font=("Segoe UI",11), bg=T["SURFACE2"], fg=T["TEXT"],
                        insertbackground=T["TEXT"], relief="flat", padx=8, pady=6)
            t.pack(fill="x", padx=20)
            if card and card.get(key): t.insert("1.0", card[key])
            widgets[key] = t

        lbl(win, "Tags", ("Segoe UI",9), T["MUTED"]).pack(anchor="w", padx=20, pady=(8,2))
        tags_e = entry(win, font=("Segoe UI",11)); tags_e.pack(fill="x", padx=20, ipady=5)
        if card: tags_e.insert(0, card.get("tags",""))

        img_var = tk.StringVar(value=card.get("image_path","") if card else "")
        img_row = tk.Frame(win, bg=T["BG"]); img_row.pack(fill="x", padx=20, pady=6)
        lbl(img_row, "Image:", ("Segoe UI",9), T["MUTED"]).pack(side="left")
        img_name = lbl(img_row, os.path.basename(img_var.get()) or "None", ("Segoe UI",9), T["MUTED"])
        img_name.pack(side="left", padx=6)
        def pick():
            p = filedialog.askopenfilename(filetypes=[("Images","*.png *.jpg *.jpeg")], parent=win)
            if p: img_var.set(p); img_name.config(text=os.path.basename(p))
        btn(img_row, "Browse", pick, T["SURFACE2"], T["TEXT"], font=("Segoe UI",9)).pack(side="left")

        def save():
            q = widgets["question"].get("1.0","end").strip()
            a = widgets["answer"].get("1.0","end").strip()
            if not q or not a:
                self.app.toast("Question and answer are required.", "error"); return
            hint = widgets["hint"].get("1.0","end").strip()
            if card:
                db.update_card(card["id"], q, a, hint, img_var.get(), tags_e.get().strip())
            else:
                db.add_card(deck_id, q, a, hint, img_var.get(), tags_e.get().strip())
            win.destroy(); self._render_cards()
            self.app.toast("Card saved.", "success")
        btn(win, "Save Card", save).pack(pady=10)
        widgets["question"].focus_set()

    def _del_card(self, card):
        if messagebox.askyesno("Delete", "Delete this card?", parent=self):
            db.delete_card(card["id"]); self._render_cards()
            self.app.toast("Card deleted.", "warn")

    def _export(self):
        deck = self.app.current_deck
        if not deck: return
        path = filedialog.asksaveasfilename(defaultextension=".csv",
            filetypes=[("CSV","*.csv")], initialfile=f"{deck['name']}.csv", parent=self)
        if path:
            db.export_deck_csv(deck["id"], path)
            self.app.toast(f"Exported to {os.path.basename(path)}", "success")

    def _report(self):
        deck = self.app.current_deck
        if not deck: return
        path = filedialog.asksaveasfilename(defaultextension=".txt",
            filetypes=[("Text","*.txt")], initialfile=f"{deck['name']}_report.txt", parent=self)
        if path:
            db.export_report(deck["id"], path)
            self.app.toast("Report saved.", "success")


# ── Study ─────────────────────────────────────────────────────────────────────

class StudyScreen(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["BG"])
        self.app = app
        self.session = None
        self.revealed = False
        self._timer_id = None
        self._card_start = None
        self._elapsed = 0
        self._build()
        self._bind_keys()

    def _bind_keys(self):
        self.bind_all("<space>",  lambda e: self._space_pressed())
        self.bind_all("<Key-1>",  lambda e: self._key_rate(0))
        self.bind_all("<Key-2>",  lambda e: self._key_rate(2))
        self.bind_all("<Key-3>",  lambda e: self._key_rate(3))
        self.bind_all("<Key-4>",  lambda e: self._key_rate(5))
        self.bind_all("<Escape>", lambda e: self._quit())

    def _space_pressed(self):
        if self.session and not self.session.is_done and not self.revealed:
            self._reveal()

    def _key_rate(self, q):
        if self.revealed and self.session and not self.session.is_done:
            self._rate(q)

    def _build(self):
        # ── Config panel ──
        self.config_panel = tk.Frame(self, bg=T["BG"])

        lbl(self.config_panel, "Study Mode", ("Segoe UI",10), T["MUTED"]).pack(pady=(30,6))
        self.mode_var = tk.StringVar(value="due")
        mode_row = tk.Frame(self.config_panel, bg=T["BG"]); mode_row.pack()
        for txt, val in [("Due Only","due"),("All Cards","all"),("Random 20","random")]:
            tk.Radiobutton(mode_row, text=txt, variable=self.mode_var, value=val,
                           bg=T["BG"], fg=T["TEXT"], selectcolor=T["SURFACE2"],
                           activebackground=T["BG"], font=("Segoe UI",11)).pack(side="left", padx=10)

        opt_row = tk.Frame(self.config_panel, bg=T["BG"]); opt_row.pack(pady=10)
        self.shuffle_var = tk.BooleanVar()
        tk.Checkbutton(opt_row, text="Shuffle cards", variable=self.shuffle_var,
                       bg=T["BG"], fg=T["TEXT"], selectcolor=T["SURFACE2"],
                       activebackground=T["BG"], font=("Segoe UI",11)).pack(side="left", padx=10)

        self.tag_var = tk.StringVar(value="All Tags")
        self.tag_btn = btn(self.config_panel, "🏷 Tag: All ▾", self._tag_menu, T["SURFACE2"], T["TEXT"])
        self.tag_btn.pack(pady=6)
        self.selected_tag = None

        btn(self.config_panel, "▶  Start Studying", self._start, w=24).pack(pady=20)

        # ── Active study area ──
        self.study_area = tk.Frame(self, bg=T["BG"])

        # Progress strip
        prog_strip = tk.Frame(self.study_area, bg=T["BG"], padx=40, pady=8)
        prog_strip.pack(fill="x")
        self.prog_var = tk.DoubleVar()
        style = ttk.Style(); style.theme_use("clam")
        style.configure("study.Horizontal.TProgressbar", troughcolor=T["SURFACE2"],
                         background=T["ACCENT2"], bordercolor=T["BG"],
                         lightcolor=T["ACCENT2"], darkcolor=T["ACCENT2"])
        self.prog_bar = ttk.Progressbar(prog_strip, variable=self.prog_var,
                                         maximum=100, style="study.Horizontal.TProgressbar")
        self.prog_bar.pack(fill="x")
        meta_row = tk.Frame(prog_strip, bg=T["BG"]); meta_row.pack(fill="x", pady=4)
        self.prog_lbl    = lbl(meta_row, "", ("Segoe UI",9), T["MUTED"])
        self.correct_lbl = lbl(meta_row, "", ("Segoe UI",9), T["ACCENT2"])
        self.timer_lbl   = lbl(meta_row, "", ("Segoe UI",9), T["PURPLE"])
        self.prog_lbl.pack(side="left")
        self.correct_lbl.pack(side="left", padx=16)
        self.timer_lbl.pack(side="right")

        # Card
        self.card_outer = tk.Frame(self.study_area, bg=T["BG"], padx=60)
        self.card_outer.pack(fill="x", pady=8)
        self.card_box = tk.Frame(self.card_outer, bg=T["SURFACE"], padx=40, pady=30)
        self.card_box.pack(fill="x")

        self.q_lbl = tk.Label(self.card_box, text="", bg=T["SURFACE"], fg=T["TEXT"],
                               font=("Segoe UI", 20), wraplength=680, justify="center")
        self.q_lbl.pack()

        self.img_lbl = tk.Label(self.card_box, bg=T["SURFACE"])
        self.hint_lbl = tk.Label(self.card_box, text="", bg=T["SURFACE"], fg=T["WARNING"],
                                  font=("Segoe UI",11), wraplength=680)

        self.flip_btn = btn(self.card_box, "▼   Flip Card   (Space)", self._reveal,
                             w=28, font=("Segoe UI", 13, "bold"), pad=(16, 12))
        self.hint_btn = btn(self.card_box, "💡 Show Hint", self._show_hint,
                             T["SURFACE2"], T["TEXT"], font=("Segoe UI",10))

        self.ans_sep = tk.Frame(self.card_box, bg=T["BORDER"], height=1)
        self.a_lbl = tk.Label(self.card_box, text="", bg=T["SURFACE"], fg=T["ACCENT2"],
                               font=("Segoe UI",16), wraplength=680, justify="center")

        # Rating buttons
        self.rating_frame = tk.Frame(self.study_area, bg=T["BG"], pady=10)
        rating_labels = [
            ("✗  Forgot", 0, T["DANGER"]),
            ("Hard", 2, T["WARNING"]),
            ("Good", 3, T["ACCENT"]),
            ("✓  Easy", 5, T["ACCENT2"]),
        ]
        for txt, q, col in rating_labels:
            b = btn(self.rating_frame, txt, lambda x=q: self._rate(x), col, T["BG"], w=16,
                    font=("Segoe UI", 13, "bold"), pad=(16, 12))
            b.pack(side="left", padx=8)

        # Summary
        self.summary_area = tk.Frame(self, bg=T["BG"])

    def _tag_menu(self):
        deck = self.app.current_deck
        if not deck: return
        tags = ["All Tags"] + db.get_deck_tags(deck["id"])
        menu = tk.Menu(self, tearoff=0, bg=T["SURFACE2"], fg=T["TEXT"],
                        activebackground=T["ACCENT"], font=("Segoe UI",10))
        for tag in tags:
            def pick(t=tag):
                self.selected_tag = None if t=="All Tags" else t
                self.tag_btn.config(text=f"🏷 Tag: {t} ▾")
            menu.add_command(label=tag, command=pick)
        try:
            menu.tk_popup(self.tag_btn.winfo_rootx(),
                          self.tag_btn.winfo_rooty() + self.tag_btn.winfo_height())
        finally:
            menu.grab_release()

    def refresh(self, **kw):
        deck = self.app.current_deck
        self.selected_tag = None
        if deck:
            self.tag_btn.config(text="🏷 Tag: All ▾")
        self._show_config()

    def _show_config(self):
        self._stop_timer()
        self.study_area.pack_forget()
        self.summary_area.pack_forget()
        self.config_panel.pack(expand=True)

    def _start(self):
        deck = self.app.current_deck
        if not deck: return
        self.session = StudySession(deck["id"], self.mode_var.get(),
                                    self.selected_tag, self.shuffle_var.get())
        if self.session.total == 0:
            self.app.toast("No cards to study right now. Try 'All Cards' mode.", "info"); return
        self.config_panel.pack_forget()
        self.study_area.pack(fill="both", expand=True)
        self.prog_bar.pack(fill="x")
        self._next_card()

    def _next_card(self):
        self._stop_timer()
        if self.session.is_done:
            self._show_summary(); return
        self.revealed = False
        card = self.session.current_card
        idx, total = self.session.progress
        self.prog_var.set(idx/total*100)
        self.prog_lbl.config(text=f"Card {idx+1} of {total}")
        self.correct_lbl.config(text=f"✓ {self.session.correct}  ✗ {idx - self.session.correct}")

        self.q_lbl.config(text=card["question"])
        self.img_lbl.pack_forget()
        self.hint_lbl.config(text=""); self.hint_lbl.pack_forget()
        self.ans_sep.pack_forget()
        self.a_lbl.config(text=""); self.a_lbl.pack_forget()
        self.rating_frame.pack_forget()
        self.flip_btn.pack(pady=16)
        if card.get("hint"):
            self.hint_btn.pack(pady=4)
        else:
            self.hint_btn.pack_forget()

        if PIL_AVAILABLE and card.get("image_path") and os.path.exists(card["image_path"]):
            try:
                img = Image.open(card["image_path"])
                img.thumbnail((360, 180))
                photo = ImageTk.PhotoImage(img)
                self.img_lbl.config(image=photo); self.img_lbl._photo = photo
                self.img_lbl.pack(pady=8)
            except: pass

        # Start timer
        self.session.start_timer()
        self._card_start = time.time()
        self._elapsed = 0
        self._tick_timer()

    def _show_hint(self):
        card = self.session.current_card
        if card and card.get("hint"):
            self.hint_lbl.config(text=f"💡 {card['hint']}")
            self.hint_lbl.pack(pady=6)
            self.hint_btn.pack_forget()

    def _tick_timer(self):
        if self._card_start and not self.revealed:
            self._elapsed = time.time() - self._card_start
            self.timer_lbl.config(text=f"⏱ {self._elapsed:.1f}s")
            self._timer_id = self.after(100, self._tick_timer)

    def _stop_timer(self):
        if self._timer_id:
            self.after_cancel(self._timer_id)
            self._timer_id = None
        self._card_start = None

    def _reveal(self):
        if self.revealed: return
        self._stop_timer()
        self.revealed = True
        card = self.session.current_card
        self.flip_btn.pack_forget()
        self.hint_btn.pack_forget()
        self.ans_sep.pack(fill="x", pady=16)
        self.a_lbl.config(text=card["answer"]); self.a_lbl.pack()
        self.rating_frame.pack(pady=16)

    def _rate(self, quality):
        if not self.revealed: return
        self.session.answer(quality)
        self.rating_frame.pack_forget()
        self._next_card()

    def _show_summary(self):
        self._stop_timer()
        self.session.finish()
        self.app._refresh_sidebar()
        self.study_area.pack_forget()
        for w in self.summary_area.winfo_children(): w.destroy()
        self.summary_area.pack(expand=True)

        s = self.session.summary()
        icon = "🎉" if s["accuracy"] >= 80 else "💪" if s["accuracy"] >= 50 else "📚"
        tk.Label(self.summary_area, text=f"{icon} Session Complete!",
                 bg=T["BG"], fg=T["ACCENT2"], font=("Segoe UI",26,"bold")).pack(pady=(10,4))
        tk.Label(self.summary_area,
                 text=f"{s['correct']} / {s['total']} correct  ·  {s['accuracy']}% accuracy",
                 bg=T["BG"], fg=T["TEXT"], font=("Segoe UI",14)).pack()

        srow = tk.Frame(self.summary_area, bg=T["BG"]); srow.pack(pady=20)
        stat_pill(srow, "Correct", s["correct"], T["ACCENT2"]).pack(side="left", padx=8)
        stat_pill(srow, "Wrong",   s["wrong"],   T["DANGER"]).pack(side="left", padx=8)
        stat_pill(srow, "Accuracy",f"{s['accuracy']}%", T["ACCENT"]).pack(side="left", padx=8)

        if s["wrong_cards"]:
            tk.Label(self.summary_area, text="Cards to review:",
                     bg=T["BG"], fg=T["WARNING"], font=("Segoe UI",12,"bold")).pack(pady=(8,4))
            for card in s["wrong_cards"][:5]:
                tk.Label(self.summary_area, text=f"• {card['question'][:80]}",
                         bg=T["BG"], fg=T["MUTED"], font=("Segoe UI",10)).pack()

        brow = tk.Frame(self.summary_area, bg=T["BG"]); brow.pack(pady=20)
        if s["wrong_cards"]:
            btn(brow, "Retry Wrong Cards", self._retry_wrong, T["WARNING"], T["BG"]).pack(side="left", padx=6)
        btn(brow, "Study Again", self._show_config, T["ACCENT2"], T["BG"]).pack(side="left", padx=6)
        btn(brow, "Back to Decks", lambda: self.app.show("decks"), T["SURFACE2"], T["TEXT"]).pack(side="left", padx=6)

    def _retry_wrong(self):
        if self.session.restart_wrong():
            for w in self.summary_area.winfo_children(): w.destroy()
            self.summary_area.pack_forget()
            self.study_area.pack(fill="both", expand=True)
            self._next_card()

    def _quit(self):
        if self.session:
            if messagebox.askyesno("Quit", "End this session?", parent=self):
                self.session.finish(); self.session = None
                self.app._refresh_sidebar()
                self._show_config()
                self.app.show("decks")
        else:
            self.app.show("decks")


# ── Stats ─────────────────────────────────────────────────────────────────────

class StatsScreen(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["BG"])
        self.app = app
        self._decks = {}
        self._build()

    def _build(self):
        # Top global stats
        self.global_row = tk.Frame(self, bg=T["BG"], padx=24, pady=14)
        self.global_row.pack(fill="x")

        self.streak_row = tk.Frame(self, bg=T["SURFACE"], padx=24, pady=10)
        self.streak_row.pack(fill="x")

        sep(self).pack(fill="x", padx=24, pady=4)

        # Two column layout
        cols = tk.Frame(self, bg=T["BG"])
        cols.pack(fill="both", expand=True, padx=24, pady=8)

        left = tk.Frame(cols, bg=T["BG"])
        left.pack(side="left", fill="both", expand=True, padx=(0,8))

        right = tk.Frame(cols, bg=T["BG"])
        right.pack(side="right", fill="both", expand=True, padx=(8,0))

        # Deck selector + chart
        sel_row = tk.Frame(left, bg=T["BG"]); sel_row.pack(fill="x", pady=(0,8))
        lbl(sel_row, "Deck:", ("Segoe UI",9), T["MUTED"]).pack(side="left")
        self.deck_var = tk.StringVar()
        self.deck_combo = ttk.Combobox(sel_row, textvariable=self.deck_var, state="readonly", width=28)
        self.deck_combo.pack(side="left", padx=8)
        self.deck_combo.bind("<<ComboboxSelected>>", lambda e: self._show_deck_stats())

        self.chart_frame = tk.Frame(left, bg=T["BG"])
        self.chart_frame.pack(fill="both", expand=True)

        # Right: forecast + hardest cards
        lbl(right, "Due in next 14 days", ("Segoe UI",12,"bold"), T["TEXT"]).pack(anchor="w", pady=(0,6))
        self.forecast_frame = tk.Frame(right, bg=T["BG"])
        self.forecast_frame.pack(fill="x")

        sep(right).pack(fill="x", pady=10)
        lbl(right, "Hardest Cards", ("Segoe UI",12,"bold"), T["TEXT"]).pack(anchor="w", pady=(0,6))
        self.hard_frame = tk.Frame(right, bg=T["BG"])
        self.hard_frame.pack(fill="both", expand=True)

        # Heatmap
        sep(self).pack(fill="x", padx=24, pady=4)
        lbl(self, "Study Activity (last 12 weeks)", ("Segoe UI",11,"bold"), T["TEXT"]).pack(anchor="w", padx=24)
        self.heatmap_canvas = tk.Canvas(self, bg=T["BG"], height=100, highlightthickness=0)
        self.heatmap_canvas.pack(fill="x", padx=24, pady=8)

    def refresh(self, **kw):
        for w in self.global_row.winfo_children(): w.destroy()
        for w in self.streak_row.winfo_children(): w.destroy()

        g = db.get_global_stats()
        streak = db.get_streak()
        items = [("Decks", g["total_decks"], T["ACCENT"]),
                 ("Cards", g["total_cards"], T["ACCENT2"]),
                 ("Sessions", g["total_sessions"], T["PURPLE"]),
                 ("Studied", g["total_studied"], T["WARNING"]),
                 ("Accuracy", f"{g['accuracy']}%", T["ORANGE"])]
        for ltxt, val, col in items:
            stat_pill(self.global_row, ltxt, val, col).pack(side="left", padx=5)

        lbl(self.streak_row, f"🔥 Current streak: {streak['current_streak']} days",
            ("Segoe UI",11,"bold"), T["ORANGE"] if "ORANGE" in T else "#ffa657", T["SURFACE"]).pack(side="left")
        lbl(self.streak_row, f"   Best ever: {streak['longest_streak']} days",
            ("Segoe UI",10), T["MUTED"], T["SURFACE"]).pack(side="left", padx=12)

        decks = db.get_all_decks()
        self._decks = {d["name"]: d for d in decks}
        self.deck_combo["values"] = list(self._decks.keys())
        if decks:
            self.deck_combo.set(decks[0]["name"])
            self._show_deck_stats()

        self._draw_forecast()
        self._draw_heatmap()

    def _show_deck_stats(self):
        name = self.deck_var.get()
        if not name or name not in self._decks: return
        deck = self._decks[name]
        stats = db.get_deck_stats(deck["id"])
        hardest = db.get_hardest_cards(deck["id"], 6)

        for w in self.chart_frame.winfo_children(): w.destroy()
        for w in self.hard_frame.winfo_children(): w.destroy()

        if MPL_AVAILABLE and stats["daily"]:
            self._draw_accuracy_chart(stats["daily"])
        else:
            lbl(self.chart_frame, "No study data for this deck yet.", fg=T["MUTED"]).pack(pady=16)

        for card in hardest:
            total = card["times_correct"] + card["times_wrong"]
            wr = round(card["times_wrong"]/max(total,1)*100)
            col = T["DANGER"] if wr>60 else T["WARNING"] if wr>30 else T["ACCENT2"]
            row = tk.Frame(self.hard_frame, bg=T["SURFACE"], pady=6, padx=10)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=f"{wr}%", bg=T["SURFACE"], fg=col,
                     font=("Segoe UI",10,"bold"), width=4).pack(side="left")
            tk.Label(row, text=card["question"][:55], bg=T["SURFACE"], fg=T["TEXT"],
                     font=("Segoe UI",9), anchor="w").pack(side="left", fill="x")

    def _draw_accuracy_chart(self, daily_data):
        daily = list(reversed(daily_data))
        dates = [mdt.strptime(d["day"], "%Y-%m-%d") for d in daily]
        accs  = [round(d["correct"]/d["total"]*100) if d["total"] else 0 for d in daily]
        totals = [d["total"] for d in daily]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7, 2.6), facecolor=T["BG"])
        fig.subplots_adjust(left=0.08, right=0.97, top=0.85, bottom=0.25, wspace=0.38)

        for ax in (ax1, ax2):
            ax.set_facecolor(T["SURFACE"])
            ax.tick_params(colors=T["MUTED"], labelsize=7)
            for sp in ax.spines.values(): sp.set_edgecolor(T["BORDER"])

        ax1.plot(dates, accs, color=T["ACCENT2"], lw=2, marker="o", ms=3)
        ax1.fill_between(dates, accs, alpha=0.12, color=T["ACCENT2"])
        ax1.set_title("Accuracy %", color=T["TEXT"], fontsize=9, pad=4)
        ax1.set_ylim(0, 105)
        ax1.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
        ax1.xaxis.set_major_locator(mdates.AutoDateLocator())

        ax2.bar(dates, totals, color=T["ACCENT"], width=0.6)
        ax2.set_title("Cards/Day", color=T["TEXT"], fontsize=9, pad=4)
        ax2.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))

        fig.autofmt_xdate(rotation=30)
        canvas_widget = FigureCanvasTkAgg(fig, self.chart_frame)
        canvas_widget.draw()
        canvas_widget.get_tk_widget().pack(fill="both", expand=True)
        plt.close(fig)

    def _draw_forecast(self):
        for w in self.forecast_frame.winfo_children(): w.destroy()
        forecast = db.get_forecast(14)
        if not forecast or not MPL_AVAILABLE:
            lbl(self.forecast_frame, "No data.", fg=T["MUTED"]).pack()
            return
        dates = [mdt.strptime(d, "%Y-%m-%d") for d, _ in forecast]
        counts = [c for _, c in forecast]
        fig, ax = plt.subplots(figsize=(4, 1.8), facecolor=T["BG"])
        fig.subplots_adjust(left=0.1, right=0.97, top=0.85, bottom=0.3)
        ax.set_facecolor(T["SURFACE"])
        ax.bar(dates, counts, color=T["PURPLE"], width=0.7)
        ax.set_title("Cards Due (next 14 days)", color=T["TEXT"], fontsize=9, pad=4)
        ax.tick_params(colors=T["MUTED"], labelsize=7)
        for sp in ax.spines.values(): sp.set_edgecolor(T["BORDER"])
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
        ax.xaxis.set_major_locator(mdates.WeekdayLocator())
        fig.autofmt_xdate(rotation=30)
        cw = FigureCanvasTkAgg(fig, self.forecast_frame)
        cw.draw(); cw.get_tk_widget().pack(fill="both", expand=True)
        plt.close(fig)

    def _draw_heatmap(self):
        self.heatmap_canvas.delete("all")
        self.heatmap_canvas.update_idletasks()
        data = db.get_heatmap_data(84)  # 12 weeks

        cell = 12; gap = 2; pad_left = 28; pad_top = 18
        today = datetime.now().date()
        start = today - timedelta(days=83)
        days_of_week = ["M","T","W","T","F","S","S"]

        for i, d in enumerate(days_of_week):
            self.heatmap_canvas.create_text(pad_left-14, pad_top + i*(cell+gap) + cell//2,
                                             text=d, fill=T["MUTED"], font=("Segoe UI",7), anchor="e")

        max_val = max(data.values()) if data else 1
        for week in range(12):
            for dow in range(7):
                day = start + timedelta(days=week*7+dow)
                ds = day.strftime("%Y-%m-%d")
                val = data.get(ds, 0)
                if val == 0:
                    color = T["SURFACE2"]
                else:
                    intensity = val / max(max_val, 1)
                    r, g, b = _hex_to_rgb(T["ACCENT2"])
                    r = int(r * intensity + _hex_to_rgb(T["SURFACE"])[0] * (1-intensity))
                    g = int(g * intensity + _hex_to_rgb(T["SURFACE"])[1] * (1-intensity))
                    b_ = int(b * intensity + _hex_to_rgb(T["SURFACE"])[2] * (1-intensity))
                    color = f"#{r:02x}{g:02x}{b_:02x}"
                x = pad_left + week*(cell+gap)
                y = pad_top + dow*(cell+gap)
                self.heatmap_canvas.create_rectangle(x, y, x+cell, y+cell, fill=color, outline="")


# ── Search ────────────────────────────────────────────────────────────────────

class SearchScreen(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["BG"])
        self.app = app
        self._build()

    def _build(self):
        top = tk.Frame(self, bg=T["BG"], padx=24, pady=14); top.pack(fill="x")
        lbl(top, "Search All Cards", ("Segoe UI",18,"bold")).pack(side="left")
        sep(self).pack(fill="x", padx=24)

        sf = tk.Frame(self, bg=T["BG"], padx=24, pady=14); sf.pack(fill="x")
        self.search_e = entry(sf, font=("Segoe UI",14))
        self.search_e.pack(fill="x", ipady=9)
        self.search_e.bind("<KeyRelease>", lambda e: self._search())

        self.count_lbl = lbl(sf, "", ("Segoe UI",9), T["MUTED"])
        self.count_lbl.pack(anchor="w", pady=(4,0))

        outer, self.inner, _ = scrollable(self)
        outer.pack(fill="both", expand=True, padx=24)

    def refresh(self, **kw):
        self.search_e.focus_set()
        self._search()

    def _search(self):
        for w in self.inner.winfo_children(): w.destroy()
        q = self.search_e.get().strip()
        if not q:
            self.count_lbl.config(text=""); return
        results = db.search_cards(q)
        self.count_lbl.config(text=f"{len(results)} result{'s' if len(results)!=1 else ''}")
        if not results:
            lbl(self.inner, "No cards match your search.", fg=T["MUTED"]).pack(pady=30)
            return
        for card in results:
            row = tk.Frame(self.inner, bg=T["SURFACE"], pady=10, padx=16)
            row.pack(fill="x", pady=3)
            color = card.get("deck_color", T["ACCENT"])
            tk.Frame(row, bg=color, width=4).pack(side="left", fill="y")
            body = tk.Frame(row, bg=T["SURFACE"], padx=12); body.pack(side="left", fill="x", expand=True)
            tk.Label(body, text=f"📁 {card['deck_name']}", bg=T["SURFACE"], fg=T["PURPLE"],
                     font=("Segoe UI",9), anchor="w").pack(fill="x")
            tk.Label(body, text=card["question"], bg=T["SURFACE"], fg=T["TEXT"],
                     font=("Segoe UI",11), anchor="w").pack(fill="x")
            tk.Label(body, text=card["answer"], bg=T["SURFACE"], fg=T["MUTED"],
                     font=("Segoe UI",10), anchor="w").pack(fill="x")
            if card.get("tags"):
                tk.Label(body, text=f"🏷 {card['tags']}", bg=T["SURFACE"], fg=T["PURPLE"],
                         font=("Segoe UI",9), anchor="w").pack(fill="x")


# ── Settings ──────────────────────────────────────────────────────────────────

class SettingsScreen(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["BG"])
        self.app = app
        self._build()

    def _build(self):
        top = tk.Frame(self, bg=T["BG"], padx=24, pady=14); top.pack(fill="x")
        lbl(top, "Settings", ("Segoe UI",18,"bold")).pack(side="left")
        sep(self).pack(fill="x", padx=24)

        wrap = tk.Frame(self, bg=T["BG"], padx=40); wrap.pack(fill="x", pady=20)

        def section(title):
            lbl(wrap, title, ("Segoe UI",12,"bold"), T["TEXT"]).pack(anchor="w", pady=(16,6))
            sep(wrap).pack(fill="x")

        # Daily goal
        section("Study Goals")
        row = tk.Frame(wrap, bg=T["BG"]); row.pack(fill="x", pady=8)
        lbl(row, "Daily card goal:", ("Segoe UI",11), T["TEXT"]).pack(side="left")
        self.goal_var = tk.StringVar(value=str(self.app.settings.get("daily_goal",20)))
        e = entry(row, font=("Segoe UI",11), width=6)
        e.insert(0, self.goal_var.get()); e.pack(side="left", padx=10, ipady=4)
        self.goal_entry = e
        lbl(row, "cards per day", ("Segoe UI",10), T["MUTED"]).pack(side="left")

        # Theme
        section("Appearance")
        row2 = tk.Frame(wrap, bg=T["BG"]); row2.pack(fill="x", pady=8)
        lbl(row2, "Theme:", ("Segoe UI",11), T["TEXT"]).pack(side="left")
        self.theme_var = tk.StringVar(value=self.app.settings.get("theme","dark"))
        for val, ltext in [("dark","🌙 Dark"), ("light","☀️ Light")]:
            tk.Radiobutton(row2, text=ltext, variable=self.theme_var, value=val,
                           bg=T["BG"], fg=T["TEXT"], selectcolor=T["SURFACE2"],
                           activebackground=T["BG"], font=("Segoe UI",11)).pack(side="left", padx=10)

        # Timer
        section("Study Options")
        row3 = tk.Frame(wrap, bg=T["BG"]); row3.pack(fill="x", pady=8)
        self.timer_var = tk.BooleanVar(value=self.app.settings.get("show_timer", True))
        tk.Checkbutton(row3, text="Show card timer during study sessions",
                       variable=self.timer_var, bg=T["BG"], fg=T["TEXT"],
                       selectcolor=T["SURFACE2"], activebackground=T["BG"],
                       font=("Segoe UI",11)).pack(side="left")

        # Save
        def save():
            try:
                goal = int(self.goal_entry.get())
                assert goal > 0
            except:
                self.app.toast("Daily goal must be a positive number.", "error"); return
            self.app.settings["daily_goal"] = goal
            self.app.settings["theme"] = self.theme_var.get()
            self.app.settings["show_timer"] = self.timer_var.get()
            save_settings(self.app.settings)
            self.app._refresh_sidebar()
            self.app.toast("Settings saved. Restart for theme changes.", "success")

        btn(wrap, "Save Settings", save, w=20).pack(pady=24, anchor="w")

    def refresh(self, **kw):
        self.goal_entry.delete(0,"end")
        self.goal_entry.insert(0, str(self.app.settings.get("daily_goal",20)))
        self.theme_var.set(self.app.settings.get("theme","dark"))
        self.timer_var.set(self.app.settings.get("show_timer",True))
