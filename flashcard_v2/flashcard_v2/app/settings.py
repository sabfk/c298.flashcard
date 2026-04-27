"""
settings.py — Persistent user settings stored in data/settings.json
"""
import json, os

SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "settings.json")

DEFAULTS = {
    "theme": "dark",
    "font_size": "medium",
    "daily_goal": 20,
    "show_timer": True,
    "auto_reveal": False,
}

def load():
    try:
        with open(SETTINGS_PATH) as f:
            data = json.load(f)
        return {**DEFAULTS, **data}
    except:
        return dict(DEFAULTS)

def save(settings):
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    with open(SETTINGS_PATH, "w") as f:
        json.dump(settings, f, indent=2)

def get(key):
    return load().get(key, DEFAULTS.get(key))

def set_key(key, value):
    s = load()
    s[key] = value
    save(s)


# ── Theme palettes ────────────────────────────────────────────────────────────

DECK_COLORS = ["#58a6ff","#3fb950","#bc8cff","#ffa657","#f85149","#d29922","#53d8fb","#ff7b72"]

THEMES = {
    "dark": {
        "BG":       "#0d1117",
        "SURFACE":  "#161b22",
        "SURFACE2": "#21262d",
        "SURFACE3": "#2d333b",
        "BORDER":   "#30363d",
        "CARD_BG":  "#1c2128",
        "TEXT":     "#e6edf3",
        "TEXT2":    "#c9d1d9",
        "MUTED":    "#8b949e",
        "ACCENT":   "#58a6ff",
        "ACCENT2":  "#3fb950",
        "DANGER":   "#f85149",
        "WARNING":  "#d29922",
        "PURPLE":   "#bc8cff",
        "ORANGE":   "#ffa657",
        "WHITE":    "#ffffff",
    },
    "light": {
        "BG":       "#f6f8fa",
        "SURFACE":  "#ffffff",
        "SURFACE2": "#f0f2f5",
        "SURFACE3": "#e8eaed",
        "BORDER":   "#d0d7de",
        "CARD_BG":  "#ffffff",
        "TEXT":     "#1f2328",
        "TEXT2":    "#36393d",
        "MUTED":    "#656d76",
        "ACCENT":   "#0969da",
        "ACCENT2":  "#1a7f37",
        "DANGER":   "#cf222e",
        "WARNING":  "#9a6700",
        "PURPLE":   "#8250df",
        "ORANGE":   "#bc4c00",
        "WHITE":    "#ffffff",
    },
}

def get_theme():
    name = get("theme")
    return THEMES.get(name, THEMES["dark"]), name
