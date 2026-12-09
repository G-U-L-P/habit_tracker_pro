"""
G.U.L.P  HABIT TRACKER
======================
Run:      python gulp_habit_tracker.py
Install:  pip install PyQt5

FEATURES
  * Today / Week / Stats views (streaks, heatmap, 12-week trend)
  * PRESETS  - ready-made habits and one-click packs, recommended from your profile
  * PROFILE  - name, age, occupation, goal, photo (photo is optional)
  * SETTINGS - themes, any colour, any font, UI scale, background picture
               (opacity / blur / fit), panel transparency, corner roundness, ...
  * Everything is saved next to this file (gulp_habits.db + gulp_settings.json)

The file is split into numbered sections. Search for "# ===" to jump around.
"""

import os
import sys
import json
import time
import shutil
import base64
import sqlite3
import subprocess
from copy import deepcopy
from datetime import date, datetime, timedelta

from PyQt5.QtCore import Qt, QRectF, QPointF, QSize, QTimer, QTime, QUrl, pyqtSignal
from PyQt5.QtGui import (
    QColor, QDesktopServices, QFont, QIcon, QImage, QPainter, QPainterPath,
    QFontMetricsF, QPen, QPixmap,
)
from PyQt5.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog,
    QFileDialog, QFontComboBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton,
    QScrollArea, QSlider, QSpinBox, QStackedWidget, QTableWidget,
    QTableWidgetItem, QTextEdit, QTimeEdit, QToolButton, QToolTip,
    QVBoxLayout, QWidget,
)

APP_NAME = "G.U.L.P Habit Tracker"
BASE_PT = 11            # base font size (points) - use Settings > UI scale for bigger/smaller

# ======================================================================
# 1. FILE LOCATIONS
# ======================================================================
if getattr(sys, "frozen", False):                       # running as a packaged .exe
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

DB_PATH = os.path.join(APP_DIR, "gulp_habits.db")
SETTINGS_PATH = os.path.join(APP_DIR, "gulp_settings.json")
ASSETS_DIR = os.path.join(APP_DIR, "gulp_assets")       # copies of your photo / background
OLD_NEON_DB = os.path.join(APP_DIR, "neon_habits.db")   # previous version of this app
LEGACY_DB = os.path.join(APP_DIR, "habits.db")          # your very first app


# ======================================================================
# 2. SETTINGS  (saved as JSON; loaded BEFORE Qt starts so UI scale works)
# ======================================================================
# Fonts offered in Settings:  (name shown, real font family, bold?)
FONT_CHOICES = [
    ("Times New Roman",      "Times New Roman", False),
    ("Times New Roman Bold", "Times New Roman", True),
    ("Georgia",              "Georgia",         False),
    ("Cambria",              "Cambria",         False),
    ("Segoe UI",             "Segoe UI",        False),
    ("Calibri",              "Calibri",         False),
    ("Trebuchet MS",         "Trebuchet MS",    False),
    ("Verdana",              "Verdana",         False),
    ("Consolas",             "Consolas",        False),
]
FONT_LOOKUP = {name: (fam, bold) for name, fam, bold in FONT_CHOICES}
UI_SCALES = (80, 90, 100, 110, 125)


def font_label():
    """The saved font name, or the default if it is not in the list above."""
    return S["font"] if S["font"] in FONT_LOOKUP else "Times New Roman"


DEFAULT_SETTINGS = {
    "theme": "Obsidian Gold",
    "colors": {},               # your own colour overrides: bg / panel / text / accent
    "font": "Times New Roman",
    "ui_scale": 100,            # % - text size / sidebar width
    "radius": 14,               # corner roundness
    "panel_opacity": 88,        # % - lower = more see-through panels
    "bg_mode": "color",         # "color" or "image"
    "bg_image": "",
    "bg_fit": "cover",          # cover / contain / stretch / tile
    "bg_opacity": 55,           # % picture strength
    "bg_blur": 0,               # 0 - 20
    "show_emoji": True,
    "show_quote": True,
    "week_start": "Monday",
    "profile": {"name": "", "age": 0, "occupation": "", "goal": "",
                "activity": "", "wake": "07:00", "about": "", "avatar": ""},
}


class Settings:
    """Tiny wrapper around a dict that saves itself to disk on every change."""

    def __init__(self):
        self.data = deepcopy(DEFAULT_SETTINGS)
        try:
            with open(SETTINGS_PATH, encoding="utf-8") as f:
                saved = json.load(f)
            for k, v in saved.items():
                if k in ("profile", "colors") and isinstance(v, dict):
                    self.data[k].update(v)
                elif k in self.data:
                    self.data[k] = v
        except Exception:
            pass                                       # first run / broken file -> defaults
        if self.data.get("ui_scale") not in UI_SCALES:
            self.data["ui_scale"] = 100

    def save(self):
        try:
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
        except Exception as err:
            print("Could not save settings:", err)

    def __getitem__(self, key):
        return self.data[key]

    def __setitem__(self, key, value):
        self.data[key] = value
        self.save()

    def reset_appearance(self):
        """Back to default look (keeps profile and UI scale)."""
        for k, v in DEFAULT_SETTINGS.items():
            if k not in ("profile", "ui_scale"):
                self.data[k] = deepcopy(v)
        self.save()


S = Settings()      # <- the one global settings object


# ======================================================================
# 3. THEMES  (colour sets + the style-sheet builder)
# ======================================================================
THEMES = {
    "Obsidian Gold":  dict(bg="#0b0b0d", panel="#141417", panel2="#1c1c21", border="#2b2b32",
                           text="#ece7dc", muted="#8f897a", accent="#c9a45c"),
    "Midnight Neon":  dict(bg="#07090f", panel="#0e121b", panel2="#141a26", border="#1d2536",
                           text="#e8ecf5", muted="#7d879c", accent="#00e5ff"),
    "Ivory Light":    dict(bg="#f4efe4", panel="#fffdf8", panel2="#eee7d8", border="#d8cfbb",
                           text="#2a2620", muted="#7b7364", accent="#8a5a14"),
    "Forest Emerald": dict(bg="#08100d", panel="#101b16", panel2="#17251e", border="#24392f",
                           text="#e4efe8", muted="#82998d", accent="#3fbf8a"),
    "Royal Amethyst": dict(bg="#0d0a14", panel="#161122", panel2="#1f192e", border="#32294a",
                           text="#ece8f7", muted="#8d86a5", accent="#b48cff"),
    "Crimson Noir":   dict(bg="#0c0809", panel="#171011", panel2="#201618", border="#36242b",
                           text="#f1e6e8", muted="#9b8489", accent="#d64550"),
    "Slate Blue":     dict(bg="#0c1016", panel="#141a23", panel2="#1b2330", border="#273245",
                           text="#e6ebf2", muted="#8592a6", accent="#5b9bd5"),
}
DEFAULT_THEME = "Obsidian Gold"

# colours offered in the habit dialog and the accent quick-pick
PALETTE = ["#c9a45c", "#d64550", "#5b9bd5", "#3fbf8a",
           "#b48cff", "#e08a4b", "#4cc2c9", "#d96fa8"]
EMOJIS = ["✅", "💪", "📚", "🧘", "💧", "🏃", "😴", "🥗",
          "🎯", "✍️", "🎸", "🧹", "💊", "🌱"]


def qcolor(hex_or_color, alpha=255):
    c = QColor(hex_or_color)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


def rgba(hex_color, pct):
    """'#aabbcc', 80  ->  'rgba(170,187,204,204)'  (for style sheets)"""
    c = QColor(hex_color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{int(255 * pct / 100)})"


def blend(c1, c2, t):
    """Mix two QColors. t=0 -> c1, t=1 -> c2."""
    return QColor(int(c1.red() + (c2.red() - c1.red()) * t),
                  int(c1.green() + (c2.green() - c1.green()) * t),
                  int(c1.blue() + (c2.blue() - c1.blue()) * t))


def contrast_text(hex_color):
    """Black or white - whichever is readable on top of this colour."""
    c = QColor(hex_color)
    lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    return "#111111" if lum > 150 else "#ffffff"


class Theme:
    """The CURRENT colours. Painted widgets read from here every time they draw."""

    def reload(self):
        base = dict(THEMES.get(S["theme"], THEMES[DEFAULT_THEME]))
        ov = {k: v for k, v in S["colors"].items() if v}
        base.update(ov)
        # if you customised bg / panel / text, derive the in-between colours
        if any(k in ov for k in ("bg", "panel", "text")):
            dark = QColor(base["bg"]).lightness() < 128
            if "panel" in ov:
                pc = QColor(base["panel"])
                base["panel2"] = (pc.lighter(125) if dark else pc.darker(106)).name()
            base["border"] = blend(QColor(base["panel"]), QColor(base["text"]), 0.14).name()
            base["muted"] = blend(QColor(base["bg"]), QColor(base["text"]), 0.55).name()
        for k, v in base.items():
            setattr(self, k, v)
        self.on_accent = contrast_text(self.accent)
        self.accent_hover = QColor(self.accent).lighter(115).name()
        self.font_label = font_label()
        self.font, self.bold = FONT_LOOKUP[self.font_label]
        self.fit = 1.0                       # evens out fonts that run big (set in refit)
        self.k = self.fit * S["ui_scale"] / 100.0

    def refit(self):
        """Measure the chosen font against Times New Roman so no font looks bigger.
        Needs the QApplication to exist, so it runs from apply_theme."""
        sample = "The quick brown fox jumps over the lazy dog 0123456789 Habit Tracker"

        def width(family, bold):
            f = QFont(family)
            f.setPixelSize(100)
            f.setBold(bold)
            return QFontMetricsF(f).horizontalAdvance(sample)

        ref, mine = width("Times New Roman", False), width(self.font, self.bold)
        self.fit = max(0.8, min(1.1, (ref / mine) ** 0.7)) if mine > 0 else 1.0
        self.k = self.fit * S["ui_scale"] / 100.0


T = Theme()
T.reload()


def sz(points):
    """A point size, adjusted for the chosen font and the UI size setting."""
    return points * T.k


def build_qss():
    """One style sheet for the whole app, built from the current theme + settings."""
    r = S["radius"]
    r_small = max(r - 6, 2)
    pa = S["panel_opacity"]
    panel, panel2 = rgba(T.panel, pa), rgba(T.panel2, min(100, pa + 8))
    p = lambda n: f"{n * T.k:.1f}pt"
    bold_css = "font-weight: 700;" if T.bold else ""
    return f"""
* {{ outline: 0; }}
QWidget {{ background: transparent; color: {T.text};
    font-family: '{T.font}', 'Times New Roman', 'Georgia', serif; font-size: {p(BASE_PT)}; {bold_css} }}
QDialog, QMessageBox {{ background: {T.bg}; }}

QLabel#h1 {{ font-size: {p(28)}; font-weight: 600; }}
QLabel#h2 {{ font-size: {p(16)}; font-weight: 600; }}
QLabel#h3 {{ font-size: {p(12.5)}; font-weight: 600; }}
QLabel#muted {{ color: {T.muted}; }}
QLabel#eyebrow {{ color: {T.accent}; font-size: {p(9)}; }}
QLabel#wordmark {{ font-size: {p(22)}; font-weight: 600; }}
QLabel#accentnum {{ color: {T.accent}; font-size: {p(24)}; font-weight: 600; }}
QLabel#quote {{ color: {T.muted}; font-style: italic; }}

QFrame#sidebar {{ background: {panel}; border-right: 1px solid {T.border}; }}
QFrame#card {{ background: {panel}; border: 1px solid {T.border}; border-radius: {r}px; }}
QFrame#card QLabel {{ background: transparent; border: none; }}
QFrame#line {{ background: {T.border}; max-height: 1px; border: none; }}

QPushButton {{ background: {panel2}; border: 1px solid {T.border}; border-radius: {r_small}px;
    padding: 8px 16px; }}
QPushButton:hover {{ border: 1px solid {T.accent}; color: {T.accent}; }}
QPushButton:disabled {{ color: {T.muted}; border: 1px solid {T.border}; }}
QPushButton#accent {{ background: {T.accent}; color: {T.on_accent}; border: none; font-weight: 600; }}
QPushButton#accent:hover {{ background: {T.accent_hover}; color: {T.on_accent}; }}
QPushButton#accent:disabled {{ background: {T.border}; color: {T.muted}; }}
QPushButton#nav {{ background: transparent; border: none; border-left: 3px solid transparent;
    border-radius: 0; text-align: left; padding: 11px 16px; font-size: {p(12.5)}; }}
QPushButton#nav:hover {{ background: {panel2}; color: {T.text}; }}
QPushButton#nav:checked {{ background: {panel2}; color: {T.accent}; border-left: 3px solid {T.accent};
    font-weight: 600; }}
QPushButton#chip {{ background: transparent; border: 1px solid {T.border}; text-align: left;
    padding: 6px 10px; }}
QPushButton#pack {{ text-align: left; padding: 10px 14px; }}
QToolButton {{ background: transparent; border: none; color: {T.muted}; font-size: {p(16)}; }}
QToolButton:hover {{ color: {T.accent}; }}
QToolButton::menu-indicator {{ image: none; }}

QLineEdit, QSpinBox, QTimeEdit, QComboBox, QTextEdit, QFontComboBox {{
    background: {T.panel2}; border: 1px solid {T.border}; border-radius: {r_small}px;
    padding: 6px 9px; selection-background-color: {T.accent}; selection-color: {T.on_accent}; }}
QLineEdit:focus, QSpinBox:focus, QTimeEdit:focus, QComboBox:focus, QTextEdit:focus {{
    border: 1px solid {T.accent}; }}
QComboBox QAbstractItemView {{ background: {T.panel2}; border: 1px solid {T.border};
    selection-background-color: {T.accent}; selection-color: {T.on_accent}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid {T.muted};
    border-radius: 4px; background: {T.panel2}; }}
QCheckBox::indicator:checked {{ background: {T.accent}; border: 1px solid {T.accent}; }}
QCheckBox::indicator:disabled {{ border: 1px solid {T.border}; }}

QSlider::groove:horizontal {{ height: 4px; background: {T.border}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {T.accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {T.accent}; width: 16px; height: 16px;
    margin: -6px 0; border-radius: 8px; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {T.border}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {T.muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ height: 0; }}

QMenu {{ background: {T.panel2}; border: 1px solid {T.border}; padding: 4px; }}
QMenu::item {{ padding: 7px 24px; border-radius: 6px; }}
QMenu::item:selected {{ background: {T.accent}; color: {T.on_accent}; }}
QToolTip {{ background: {T.panel2}; color: {T.text}; border: 1px solid {T.accent}; padding: 4px; }}

QTableWidget {{ background: {panel}; border: 1px solid {T.border}; border-radius: {r_small}px;
    gridline-color: {T.border}; }}
QTableWidget::item {{ padding: 6px; }}
QHeaderView::section {{ background: {T.panel2}; color: {T.muted}; border: none;
    border-bottom: 1px solid {T.border}; padding: 8px; font-weight: 600; }}
QTableCornerButton::section {{ background: {T.panel2}; border: none; }}
"""


def spaced(label, px):
    """Add letter-spacing to a label (style sheets can't do this)."""
    f = label.font()
    f.setLetterSpacing(QFont.AbsoluteSpacing, px)
    label.setFont(f)
    return label


def make_label(text, obj=None, spacing=0, wrap=False):
    lbl = QLabel(text)
    if obj:
        lbl.setObjectName(obj)
    if spacing:
        spaced(lbl, spacing)
    lbl.setWordWrap(wrap)
    return lbl


def make_card():
    """A rounded panel. Returns (frame, its vertical layout)."""
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(20, 16, 20, 18)
    lay.setSpacing(10)
    return f, lay


# ======================================================================
# 4. LOGO + ICONS  (your logo is embedded in this file as base64)
# ======================================================================
LOGO_B64 = (
    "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"
)


def logo_pixmap(color, size):
    """The G.U.L.P logo, tinted to any colour."""
    base = QPixmap()
    base.loadFromData(base64.b64decode(LOGO_B64))
    out = QPixmap(base.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.drawPixmap(0, 0, base)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QColor(color))
    p.end()
    return out.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def app_icon():
    """Window / taskbar icon: gold logo on a dark rounded square."""
    icon = QIcon()
    for size in (32, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#0b0b0d"))
        p.setPen(QPen(QColor("#c9a45c"), max(1, size / 40)))
        m = size / 40
        p.drawRoundedRect(QRectF(m, m, size - 2 * m, size - 2 * m), size * 0.22, size * 0.22)
        lg = logo_pixmap("#c9a45c", int(size * 0.64))
        p.drawPixmap(int((size - lg.width()) / 2), int((size - lg.height()) / 2), lg)
        p.end()
        icon.addPixmap(pm)
    return icon


def avatar_pixmap(size, path, name):
    """Round profile picture. Falls back to an initial letter or a silhouette."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    clip = QPainterPath()
    clip.addEllipse(QRectF(1, 1, size - 2, size - 2))
    p.setClipPath(clip)
    img = QPixmap(path) if path and os.path.exists(path) else QPixmap()
    if not img.isNull():
        s = img.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawPixmap(int((size - s.width()) / 2), int((size - s.height()) / 2), s)
    else:
        p.fillRect(pm.rect(), QColor(T.panel2))
        p.setPen(Qt.NoPen)
        if name.strip():                                   # initial letter
            p.setPen(QColor(T.accent))
            f = QFont(T.font)
            f.setPixelSize(int(size * 0.46))
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, name.strip()[0].upper())
        else:                                              # silhouette
            p.setBrush(qcolor(T.accent, 150))
            p.drawEllipse(QPointF(size / 2, size * 0.40), size * 0.16, size * 0.16)
            p.drawEllipse(QPointF(size / 2, size * 0.98), size * 0.31, size * 0.30)
    p.setClipping(False)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(T.accent), max(2, size / 50)))
    p.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    p.end()
    return pm


# ======================================================================
# 5. DATABASE  (all SQL lives here)
# ======================================================================
class Database:
    """habits  = what you track.   logs = one row per (habit, day) that was done."""

    def __init__(self, path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS habits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                color TEXT NOT NULL DEFAULT '#c9a45c',
                emoji TEXT NOT NULL DEFAULT '✅',
                created TEXT NOT NULL
            )""")
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                habit_id INTEGER NOT NULL,
                day TEXT NOT NULL,
                PRIMARY KEY (habit_id, day)
            )""")
        self.conn.commit()

    # ---- habits ----
    def habits(self):
        out = []
        for r in self.conn.execute("SELECT * FROM habits ORDER BY id").fetchall():
            h = dict(r)
            h["created"] = date.fromisoformat(h["created"])
            out.append(h)
        return out

    def add_habit(self, name, color, emoji):
        self.conn.execute(
            "INSERT INTO habits(name, color, emoji, created) VALUES (?,?,?,?)",
            (name, color, emoji, date.today().isoformat()))
        self.conn.commit()

    def update_habit(self, hid, name, color, emoji):
        self.conn.execute("UPDATE habits SET name=?, color=?, emoji=? WHERE id=?",
                          (name, color, emoji, hid))
        self.conn.commit()

    def delete_habit(self, hid):
        self.conn.execute("DELETE FROM logs WHERE habit_id=?", (hid,))
        self.conn.execute("DELETE FROM habits WHERE id=?", (hid,))
        self.conn.commit()

    # ---- check-ins ----
    def toggle(self, hid, day):
        """Flip a habit on/off for a day. Returns the new state."""
        iso = day.isoformat()
        exists = self.conn.execute(
            "SELECT 1 FROM logs WHERE habit_id=? AND day=?", (hid, iso)).fetchone()
        if exists:
            self.conn.execute("DELETE FROM logs WHERE habit_id=? AND day=?", (hid, iso))
        else:
            self.conn.execute("INSERT INTO logs(habit_id, day) VALUES (?,?)", (hid, iso))
            # ticking a day BEFORE the habit was created? move its start date back
            self.conn.execute("UPDATE habits SET created=? WHERE id=? AND created>?",
                              (iso, hid, iso))
        self.conn.commit()
        return not exists

    def logs_between(self, start, end):
        rows = self.conn.execute(
            "SELECT habit_id, day FROM logs WHERE day BETWEEN ? AND ?",
            (start.isoformat(), end.isoformat())).fetchall()
        return {(r["habit_id"], date.fromisoformat(r["day"])) for r in rows}

    def done_days(self, hid):
        rows = self.conn.execute("SELECT day FROM logs WHERE habit_id=?", (hid,)).fetchall()
        return {date.fromisoformat(r["day"]) for r in rows}

    def total_checkins(self):
        return self.conn.execute("SELECT COUNT(*) FROM logs").fetchone()[0]

    # ---- import from the very first (week-based) app ----
    def import_legacy(self, path):
        old = sqlite3.connect(path)
        try:
            weeks = {wid: s for wid, s in old.execute("SELECT id, start_date FROM weeks")}
            id_map, earliest, count = {}, {}, 0
            for i, (oid, name) in enumerate(old.execute("SELECT id, name FROM habits")):
                found = self.conn.execute("SELECT id FROM habits WHERE name=?", (name,)).fetchone()
                if found:
                    id_map[oid] = found["id"]
                else:
                    cur = self.conn.execute(
                        "INSERT INTO habits(name, color, emoji, created) VALUES (?,?,?,?)",
                        (name, PALETTE[i % len(PALETTE)], "✅", date.today().isoformat()))
                    id_map[oid] = cur.lastrowid
            for oh, ow, di in old.execute(
                    "SELECT habit_id, week_id, day_index FROM checks WHERE done=1"):
                if oh in id_map and ow in weeks:
                    d = date.fromisoformat(weeks[ow]) + timedelta(days=di)
                    cur = self.conn.execute(
                        "INSERT OR IGNORE INTO logs(habit_id, day) VALUES (?,?)",
                        (id_map[oh], d.isoformat()))
                    count += cur.rowcount
                    nh = id_map[oh]
                    earliest[nh] = min(earliest.get(nh, d), d)
            for nh, d in earliest.items():
                self.conn.execute("UPDATE habits SET created=? WHERE id=? AND created>?",
                                  (d.isoformat(), nh, d.isoformat()))
            self.conn.commit()
            return count
        finally:
            old.close()


# ======================================================================
# 6. HELPER MATH  (weeks, streaks, percentages)
# ======================================================================
def week_start_of(d):
    """First day of the week containing d (Monday or Sunday, from Settings)."""
    if S["week_start"] == "Sunday":
        return d - timedelta(days=(d.weekday() + 1) % 7)
    return d - timedelta(days=d.weekday())


def current_streak(days):
    """Consecutive days ending today (or yesterday if today isn't done yet)."""
    d = date.today()
    if d not in days:
        d -= timedelta(days=1)
    n = 0
    while d in days:
        n += 1
        d -= timedelta(days=1)
    return n


def best_streak(days):
    best = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev and (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    return best


def day_ratio(habits, logs, d):
    """Fraction (0-1) of habits done on day d; None if no habit existed yet."""
    eligible = [h for h in habits if h["created"] <= d]
    if not eligible:
        return None
    return sum(1 for h in eligible if (h["id"], d) in logs) / len(eligible)


def week_percent(habits, logs, week_start):
    today = date.today()
    ratios = []
    for i in range(7):
        d = week_start + timedelta(days=i)
        if d > today:
            break
        r = day_ratio(habits, logs, d)
        if r is not None:
            ratios.append(r)
    return 100 * sum(ratios) / len(ratios) if ratios else 0


# ======================================================================
# 7. PRESET HABITS  (the library + recommendation engine)
# ======================================================================
AGE_GROUPS = [          # key, label, min age, max age
    ("teen",   "Teenager (13–17)",    0, 17),
    ("young",  "Young adult (18–25)", 18, 25),
    ("adult",  "Adult (26–45)",       26, 45),
    ("mid",    "Mid-life (46–60)",    46, 60),
    ("senior", "Senior (61+)",        61, 200),
]
AGE_LABEL = {k: label for k, label, _, _ in AGE_GROUPS}


def age_group(age):
    if not age:
        return None
    for key, _, lo, hi in AGE_GROUPS:
        if lo <= age <= hi:
            return key
    return None


CAT_COLORS = {
    "Fitness": "#d64550", "Study & Work": "#5b9bd5", "Health": "#3fbf8a",
    "Sleep": "#8b7fd6", "Mind": "#c78bd9", "Home": "#e08a4b",
    "Social": "#d96fa8", "Finance": "#4cc2c9",
}
CATEGORIES = list(CAT_COLORS)

# name, emoji, category, who it suits (teen young adult mid senior | all), description
_RAW_PRESETS = [
    # --- Fitness
    ("Workout 45 minutes", "💪", "Fitness", "young adult mid", "Strength or cardio - the cornerstone of any reset."),
    ("Morning stretch, 10 min", "🤸", "Fitness", "all", "Loosen up the body before the day begins."),
    ("Walk 30 minutes", "🚶", "Fitness", "all", "A daily walk lifts mood, energy and focus."),
    ("Walk 10,000 steps", "👟", "Fitness", "young adult mid", "A simple, measurable activity target."),
    ("Play a sport", "⚽", "Fitness", "teen young", "Football, basketball, badminton - anything active."),
    ("Bodyweight circuit", "🏋️", "Fitness", "teen young adult", "Push-ups, squats and planks. No gym needed."),
    ("Yoga or mobility", "🧘", "Fitness", "young adult mid senior", "Flexibility and calm in one session."),
    ("Gentle exercise, 20 min", "🌿", "Fitness", "mid senior", "Low-impact movement: chair exercises, light cycling."),
    ("Balance exercises", "⚖️", "Fitness", "senior", "Keeps you steady and independent."),
    # --- Study & Work
    ("Study 5 hours", "📚", "Study & Work", "teen young", "Deep study in focused blocks with short breaks."),
    ("Study 2 hours", "📖", "Study & Work", "teen", "A realistic daily study block."),
    ("Homework first", "✏️", "Study & Work", "teen", "Finish homework before games or phone time."),
    ("Deep work, 3 hours", "🎯", "Study & Work", "young adult mid", "Distraction-free work on your most important task."),
    ("Read 20 pages", "📕", "Study & Work", "all", "A page habit compounds faster than you think."),
    ("Learn a new skill, 30 min", "💡", "Study & Work", "all", "Language, instrument, coding or craft."),
    ("Practise a language, 15 min", "🗣️", "Study & Work", "all", "Little and often beats long and rare."),
    ("Plan tomorrow", "📝", "Study & Work", "young adult mid", "Write your top three priorities before bed."),
    ("Brain games or crosswords", "🧩", "Study & Work", "mid senior", "Keeps the mind sharp and curious."),
    # --- Health
    ("Drink 8 glasses of water", "💧", "Health", "all", "Simple hydration target."),
    ("Take a bath or shower", "🛁", "Health", "all", "A fresh start, every single day."),
    ("Brush teeth, morning and night", "🪥", "Health", "all", "Basic care, twice daily."),
    ("Eat breakfast", "🍳", "Health", "all", "Start the day with real food."),
    ("Eat lunch on time", "🥪", "Health", "all", "Regular meals keep energy steady."),
    ("Eat dinner before 8 pm", "🍽️", "Health", "all", "An earlier dinner helps sleep and digestion."),
    ("Cook a meal at home", "🍲", "Health", "young adult mid senior", "Cheaper, healthier and quietly satisfying."),
    ("Fruit or vegetables, 5 servings", "🥗", "Health", "all", "Colour on the plate."),
    ("Skip junk food and sugar", "🚫", "Health", "teen young adult", "One day at a time."),
    ("Take medication or vitamins", "💊", "Health", "adult mid senior", "Never miss a dose."),
    ("Check blood pressure", "🩺", "Health", "mid senior", "Log it daily and share trends with your doctor."),
    ("Skincare routine", "🧴", "Health", "teen young adult", "Cleanse and moisturise."),
    # --- Sleep
    ("Sleep by 11 pm", "🌙", "Sleep", "all", "A consistent bedtime is a superpower."),
    ("Wake up at 6:30", "⏰", "Sleep", "young adult mid", "Win the morning, win the day."),
    ("No screens before bed", "📵", "Sleep", "all", "Switch off one hour before sleeping."),
    ("Sleep 8–9 hours", "😴", "Sleep", "teen", "Growing minds and bodies need it."),
    ("Afternoon rest, 20 min", "🛋️", "Sleep", "senior", "A short, restful break."),
    # --- Mind
    ("Meditate 10 minutes", "🧠", "Mind", "all", "Sit quietly and breathe."),
    ("Journal", "📔", "Mind", "all", "Empty your head onto paper."),
    ("Gratitude: three things", "🙏", "Mind", "all", "Notice what is already good."),
    ("Limit social media to 1 hour", "📱", "Mind", "teen young adult", "Take your attention back."),
    ("Digital detox hour", "🔕", "Mind", "adult mid", "One hour, phone away."),
    ("Quiet reflection or prayer", "🕯️", "Mind", "all", "A few minutes of stillness."),
    # --- Home
    ("Make the bed", "🛏️", "Home", "all", "The smallest win, first thing."),
    ("Tidy your room, 15 min", "🧹", "Home", "teen", "A clear space for a clear head."),
    ("Laundry and tidying", "🧺", "Home", "young adult mid", "Keep the household running."),
    ("Declutter 10 minutes", "📦", "Home", "adult mid", "One drawer at a time."),
    ("Tend the garden", "🌱", "Home", "mid senior", "Fresh air and something growing."),
    ("Help with chores", "🏠", "Home", "teen", "Do your part at home."),
    # --- Social
    ("Call family or a friend", "📞", "Social", "all", "Stay connected."),
    ("Quality time with family", "👪", "Social", "adult mid", "Fully present, no phones."),
    ("One act of kindness", "🤝", "Social", "all", "Small, genuine, daily."),
    ("Hobby time, 30 min", "🎨", "Social", "all", "Something purely for joy."),
    ("Meet a friend or neighbour", "☕", "Social", "senior", "A chat over tea."),
    # --- Finance
    ("Track your spending", "🧾", "Finance", "young adult mid", "Know where it goes."),
    ("Save a little today", "🏦", "Finance", "teen young adult", "Even a small amount builds the habit."),
    ("Review your budget", "📊", "Finance", "adult mid", "A two-minute check-in."),
]
PRESETS = [dict(name=n, emoji=e, cat=c, groups=g.split(), desc=d, color=CAT_COLORS[c])
           for n, e, c, g, d in _RAW_PRESETS]

# one-click bundles
PACKS = [
    ("Life Reset", "Rebuilding from scratch? Start here.",
     ["Wake up at 6:30", "Make the bed", "Take a bath or shower", "Eat breakfast",
      "Workout 45 minutes", "Study 5 hours", "Eat lunch on time", "Cook a meal at home",
      "Eat dinner before 8 pm", "Sleep by 11 pm"]),
    ("Student Focus", "Grades, rest and fewer distractions.",
     ["Study 2 hours", "Homework first", "Read 20 pages", "Plan tomorrow",
      "Drink 8 glasses of water", "Sleep 8–9 hours", "Limit social media to 1 hour"]),
    ("Fit & Strong", "Train, eat well, recover.",
     ["Workout 45 minutes", "Walk 10,000 steps", "Morning stretch, 10 min",
      "Drink 8 glasses of water", "Fruit or vegetables, 5 servings",
      "Skip junk food and sugar", "Sleep by 11 pm"]),
    ("Calm Mind", "Quieter head, better days.",
     ["Meditate 10 minutes", "Journal", "Gratitude: three things", "No screens before bed",
      "Walk 30 minutes", "Quiet reflection or prayer"]),
    ("Busy Professional", "Focus, health and tomorrow's plan.",
     ["Wake up at 6:30", "Deep work, 3 hours", "Walk 30 minutes", "Plan tomorrow",
      "Track your spending", "Sleep by 11 pm"]),
    ("Teen Starter", "A strong base for school life.",
     ["Make the bed", "Homework first", "Play a sport", "Brush teeth, morning and night",
      "Tidy your room, 15 min", "Sleep 8–9 hours"]),
    ("Golden Years", "Gentle, social and steady.",
     ["Gentle exercise, 20 min", "Balance exercises", "Take medication or vitamins",
      "Call family or a friend", "Brain games or crosswords", "Tend the garden",
      "Eat lunch on time", "Afternoon rest, 20 min"]),
]

GOALS = ["", "Turn my life around", "Get fit", "Study better", "Be more productive",
         "Mental wellbeing", "Build healthy routines", "Save money"]
GOAL_CATS = {
    "Turn my life around": ["Sleep", "Health", "Fitness", "Home", "Study & Work"],
    "Get fit": ["Fitness", "Health", "Sleep"],
    "Study better": ["Study & Work", "Sleep", "Mind"],
    "Be more productive": ["Study & Work", "Home", "Finance", "Sleep"],
    "Mental wellbeing": ["Mind", "Sleep", "Social", "Health"],
    "Build healthy routines": ["Health", "Sleep", "Home", "Fitness"],
    "Save money": ["Finance", "Home"],
}
OCCUPATIONS = ["", "Student", "Employee", "Self-employed", "Homemaker", "Retired",
               "Between jobs", "Other"]
ACTIVITY = ["", "Low", "Moderate", "High"]
INTENSE = {"Workout 45 minutes", "Play a sport", "Bodyweight circuit", "Walk 10,000 steps"}


def preset_fits(p, grp):
    return grp is None or "all" in p["groups"] or grp in p["groups"]


def recommend(profile, limit=10):
    """Rank presets for this profile. Returns 5-10 suggestions (never more than 3 per category)."""
    grp = age_group(profile.get("age", 0))
    goal = profile.get("goal", "")
    occ = (profile.get("occupation") or "").lower()
    act = profile.get("activity", "")
    goal_cats = GOAL_CATS.get(goal, [])
    scored = []
    for p in PRESETS:
        if not preset_fits(p, grp):
            continue
        if act == "Low" and p["name"] in INTENSE:
            continue
        s = 0
        if grp and grp in p["groups"]:
            s += 3                                  # made specifically for this age
        elif "all" in p["groups"]:
            s += 1
        if p["cat"] in goal_cats:
            s += 3 - min(2, goal_cats.index(p["cat"]) * 0.5)
        if "student" in occ and p["cat"] == "Study & Work":
            s += 1.5
        if ("retired" in occ or "homemaker" in occ) and p["cat"] in ("Social", "Home", "Health"):
            s += 1
        if any(w in occ for w in ("employee", "self")) and p["name"] in (
                "Deep work, 3 hours", "Plan tomorrow", "Walk 30 minutes"):
            s += 1.5
        if act == "High" and p["cat"] == "Fitness":
            s += 1
        scored.append((s, p))
    scored.sort(key=lambda t: -t[0])
    picked, per_cat = [], {}
    for s, p in scored:
        if per_cat.get(p["cat"], 0) >= 3:
            continue
        picked.append(p)
        per_cat[p["cat"]] = per_cat.get(p["cat"], 0) + 1
        if len(picked) >= limit:
            break
    return picked


QUOTES = [
    "Small steps, taken daily, move mountains.",
    "Consistency is quiet, and it wins.",
    "You do not rise to your goals; you fall to your habits.",
    "Begin where you are. Use what you have.",
    "Discipline is a form of self-respect.",
    "One good day is a start. Ten is a pattern.",
    "Make it easy. Make it daily. Make it yours.",
    "Progress, not perfection.",
    "The best time to start was yesterday. The next best is now.",
    "Your future is built in today's ordinary hours.",
]


# ======================================================================
# 8. BASIC REUSABLE WIDGETS
# ======================================================================
class Backdrop(QWidget):
    """The window background: a solid colour, optionally with a picture on top."""

    def __init__(self):
        super().__init__()
        self._key = None
        self._pm = None
        self._src = (None, None)

    def invalidate(self):
        self._key = None
        self.update()

    def _build(self):
        path = S["bg_image"]
        self._pm = None
        if S["bg_mode"] != "image" or not path or not os.path.exists(path):
            return
        if self._src[0] != path:
            self._src = (path, QImage(path))
        img = self._src[1]
        if img.isNull():
            return
        w, h, fit = max(1, self.width()), max(1, self.height()), S["bg_fit"]
        canvas = QPixmap(w, h)
        canvas.fill(Qt.transparent)
        p = QPainter(canvas)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if fit == "cover":
            s = img.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawImage((w - s.width()) // 2, (h - s.height()) // 2, s)
        elif fit == "contain":
            s = img.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawImage((w - s.width()) // 2, (h - s.height()) // 2, s)
        elif fit == "stretch":
            p.drawImage(0, 0, img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
        else:                                               # tile
            p.drawTiledPixmap(0, 0, w, h, QPixmap.fromImage(img))
        p.end()
        blur = S["bg_blur"]
        if blur > 0:                                        # cheap blur: shrink, then enlarge
            f = 1 + blur
            small = canvas.scaled(max(1, int(w / f)), max(1, int(h / f)),
                                  Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            canvas = small.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self._pm = canvas

    def paintEvent(self, _):
        key = (self.width(), self.height(), S["bg_mode"], S["bg_image"], S["bg_fit"], S["bg_blur"])
        if key != self._key:
            self._key = key
            self._build()
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(T.bg))
        if self._pm:
            p.setOpacity(S["bg_opacity"] / 100)
            p.drawPixmap(0, 0, self._pm)


class RingWidget(QWidget):
    """Circular progress shown on the Today page."""

    def __init__(self):
        super().__init__()
        self.done, self.total = 0, 0
        self.setFixedSize(150, 150)

    def set_progress(self, done, total):
        self.done, self.total = done, total
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(14, 14, self.width() - 28, self.height() - 28)
        p.setPen(QPen(QColor(T.border), 8, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(rect, 0, 360 * 16)
        ratio = self.done / self.total if self.total else 0
        if ratio > 0:
            p.setPen(QPen(QColor(T.accent), 8, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rect, 90 * 16, -int(360 * 16 * min(ratio, 0.9999)))
        p.setPen(QColor(T.text))
        f = QFont(self.font())
        f.setPointSizeF(sz(24))
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(0, 40, self.width(), 44), Qt.AlignCenter, f"{int(ratio * 100)}%")
        f.setPointSizeF(sz(10))
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(T.muted))
        p.drawText(QRectF(0, 84, self.width(), 24), Qt.AlignCenter, f"{self.done} of {self.total}")


class AvatarWidget(QWidget):
    clicked = pyqtSignal()

    def __init__(self, size=140):
        super().__init__()
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, _):
        pr = S["profile"]
        QPainter(self).drawPixmap(0, 0, avatar_pixmap(self.width(), pr["avatar"], pr["name"]))

    def mousePressEvent(self, _):
        self.clicked.emit()


class HabitDialog(QDialog):
    """Popup to create or edit a habit (name, emoji, colour)."""

    def __init__(self, parent, habit=None):
        super().__init__(parent)
        self.setWindowTitle("Edit habit" if habit else "New habit")
        self.setMinimumWidth(420)
        self.color = habit["color"] if habit else PALETTE[0]

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(10)
        lay.addWidget(make_label("Edit habit" if habit else "New habit", "h2"))

        lay.addWidget(make_label("Name", "muted"))
        self.name_edit = QLineEdit(habit["name"] if habit else "")
        self.name_edit.setPlaceholderText("e.g. Read 20 pages")
        lay.addWidget(self.name_edit)

        lay.addWidget(make_label("Emoji (optional - type your own if you like)", "muted"))
        self.emoji_box = QComboBox()
        self.emoji_box.setEditable(True)
        self.emoji_box.addItems(EMOJIS)
        self.emoji_box.setCurrentText(habit["emoji"] if habit else EMOJIS[0])
        lay.addWidget(self.emoji_box)

        lay.addWidget(make_label("Colour", "muted"))
        row = QHBoxLayout()
        self.swatches = []
        for c in PALETTE:
            b = QPushButton()
            b.setFixedSize(30, 30)
            b.clicked.connect(lambda _, col=c: self.set_color(col))
            row.addWidget(b)
            self.swatches.append((b, c))
        custom = QPushButton("Custom…")
        custom.clicked.connect(self.pick_custom)
        row.addWidget(custom)
        lay.addLayout(row)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setObjectName("accent")
        save.clicked.connect(self.try_accept)
        btns.addWidget(cancel)
        btns.addWidget(save)
        lay.addSpacing(6)
        lay.addLayout(btns)
        self.set_color(self.color)

    def set_color(self, col):
        self.color = col
        for b, c in self.swatches:
            border = f"3px solid {T.text}" if c.lower() == col.lower() else "none"
            b.setStyleSheet(f"background:{c}; border:{border}; border-radius:15px; padding:0;")

    def pick_custom(self):
        c = QColorDialog.getColor(QColor(self.color), self)
        if c.isValid():
            self.set_color(c.name())

    def try_accept(self):
        if not self.name_edit.text().strip():
            QMessageBox.information(self, "Name needed", "Give your habit a name.")
            return
        self.accept()

    def values(self):
        return (self.name_edit.text().strip(), self.color,
                self.emoji_box.currentText().strip() or "✅")


# ======================================================================
# 9. TODAY PAGE
# ======================================================================
class HabitCard(QFrame):
    """One habit row on the Today page."""
    toggled = pyqtSignal(int)
    edit = pyqtSignal(int)
    delete = pyqtSignal(int)

    def __init__(self, habit, done, streak):
        super().__init__()
        hid, color = habit["id"], habit["color"]
        self.setObjectName("card")
        self.setMinimumHeight(74)                          # never get squashed - the list scrolls instead
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 10, 12)
        lay.setSpacing(14)

        strip = QFrame()                                   # coloured edge = habit colour
        strip.setFixedWidth(4)
        strip.setStyleSheet(f"background:{color}; border:none; border-radius:2px;")
        lay.addWidget(strip)

        if S["show_emoji"]:
            emoji = QLabel(habit["emoji"])
            emoji.setStyleSheet(f"font-size:{sz(20):.1f}pt;")
            emoji.setFixedWidth(38)
            emoji.setAlignment(Qt.AlignCenter)
            lay.addWidget(emoji)

        text = QVBoxLayout()
        text.setSpacing(1)
        name = QLabel(habit["name"])
        name.setStyleSheet(f"font-size:{sz(14):.1f}pt; font-weight:600;" +
                           (f"color:{T.muted}; text-decoration:line-through;" if done else ""))
        sub = QLabel(f"{streak} day streak" if streak else "No streak yet")
        sub.setObjectName("muted")
        text.addWidget(name)
        text.addWidget(sub)
        lay.addLayout(text, 1)

        tick = QPushButton("✓" if done else "")
        tick.setFixedSize(46, 46)
        tick.setCursor(Qt.PointingHandCursor)
        if done:
            tick.setStyleSheet(f"background:{color}; color:{contrast_text(color)}; font-size:{sz(18):.1f}pt;"
                               f"font-weight:bold; border:none; border-radius:23px; padding:0;")
        else:
            tick.setStyleSheet(f"background:transparent; border:2px solid {color};"
                               f"border-radius:23px; padding:0;")
        tick.clicked.connect(lambda: self.toggled.emit(hid))
        lay.addWidget(tick)

        menu_btn = QToolButton()
        menu_btn.setText("⋯")
        menu_btn.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(menu_btn)
        menu.addAction("Edit").triggered.connect(lambda: self.edit.emit(hid))
        menu.addAction("Delete").triggered.connect(lambda: self.delete.emit(hid))
        menu_btn.setMenu(menu)
        lay.addWidget(menu_btn)


class TodayPage(QWidget):
    changed = pyqtSignal()
    edit_requested = pyqtSignal(int)
    delete_requested = pyqtSignal(int)
    presets_requested = pyqtSignal()

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.day = date.today()

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 28, 36, 20)

        head = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(2)
        nav = QHBoxLayout()
        nav.setSpacing(6)
        prev_b, next_b = QPushButton("◀"), QPushButton("▶")
        for b in (prev_b, next_b):
            b.setFixedSize(36, 32)
            b.setStyleSheet("padding:0;")
        prev_b.clicked.connect(lambda: self.shift(-1))
        next_b.clicked.connect(lambda: self.shift(1))
        self.today_b = QPushButton("Today")
        self.today_b.clicked.connect(self.go_today)
        nav.addWidget(prev_b)
        nav.addWidget(next_b)
        nav.addWidget(self.today_b)
        nav.addStretch()
        left.addLayout(nav)
        left.addSpacing(8)
        self.eyebrow = make_label("", "eyebrow", spacing=3, wrap=True)
        left.addWidget(self.eyebrow)
        self.title = make_label("", "h1", wrap=True)
        left.addWidget(self.title)
        self.quote = make_label("", "quote", wrap=True)
        left.addWidget(self.quote)
        left.addStretch()
        head.addLayout(left, 1)
        self.ring = RingWidget()
        head.addWidget(self.ring)
        root.addLayout(head)
        root.addSpacing(6)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.holder = QWidget()
        self.list_layout = QVBoxLayout(self.holder)
        self.list_layout.setSpacing(10)
        self.list_layout.setContentsMargins(0, 8, 8, 8)
        self.scroll.setWidget(self.holder)
        root.addWidget(self.scroll, 1)

    def shift(self, n):
        new = self.day + timedelta(days=n)
        if new <= date.today():
            self.day = new
            self.refresh()

    def go_today(self):
        self.day = date.today()
        self.refresh()

    def refresh(self):
        while self.list_layout.count():
            wdg = self.list_layout.takeAt(0).widget()
            if wdg:
                wdg.setParent(None)                        # vanish immediately
                wdg.deleteLater()

        logs = self.db.logs_between(self.day, self.day)
        habits = [h for h in self.db.habits()
                  if h["created"] <= self.day or (h["id"], self.day) in logs]

        name = S["profile"]["name"].strip().split(" ")[0] if S["profile"]["name"].strip() else ""
        if self.day == date.today():
            hr = datetime.now().hour
            greet = "Good morning" if hr < 12 else "Good afternoon" if hr < 18 else "Good evening"
            self.title.setText(f"{greet}, {name}" if name else greet)
            self.quote.setText(QUOTES[date.today().toordinal() % len(QUOTES)]
                               if S["show_quote"] else "")
        else:
            self.title.setText("Yesterday" if self.day == date.today() - timedelta(days=1)
                               else self.day.strftime("%A"))
            self.quote.setText("")
        self.quote.setVisible(bool(self.quote.text()))
        self.eyebrow.setText(self.day.strftime("%A, %d %B %Y").upper())
        self.today_b.setVisible(self.day != date.today())

        done_count = 0
        for h in habits:
            done = (h["id"], self.day) in logs
            done_count += done
            card = HabitCard(h, done, current_streak(self.db.done_days(h["id"])))
            card.toggled.connect(self.on_toggle)
            card.edit.connect(self.edit_requested)
            card.delete.connect(self.delete_requested)
            self.list_layout.addWidget(card)

        if not habits:
            box, lay = make_card()
            lay.setAlignment(Qt.AlignCenter)
            t = make_label("Nothing here yet", "h2")
            t.setAlignment(Qt.AlignCenter)
            s = make_label("Create your own habit with “New Habit”,\nor start from a ready-made list.",
                           "muted")
            s.setAlignment(Qt.AlignCenter)
            b = QPushButton("Browse presets")
            b.setObjectName("accent")
            b.clicked.connect(self.presets_requested)
            lay.addWidget(t)
            lay.addWidget(s)
            lay.addWidget(b, 0, Qt.AlignCenter)
            self.list_layout.addWidget(box)
        self.list_layout.addStretch()
        self.ring.set_progress(done_count, len(habits))

    def on_toggle(self, hid):
        self.db.toggle(hid, self.day)
        self.changed.emit()


# ======================================================================
# 10. WEEK PAGE  (clickable grid)
# ======================================================================
class WeekGrid(QWidget):
    changed = pyqtSignal()
    edit_requested = pyqtSignal(int)
    delete_requested = pyqtSignal(int)

    LABEL_W, HEADER_H, ROW_H = 240, 64, 56

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.week_start = week_start_of(date.today())
        self.habits, self.done = [], set()

    def reload(self):
        self.habits = self.db.habits()
        self.done = self.db.logs_between(self.week_start, self.week_start + timedelta(days=6))
        self.setMinimumHeight(self.HEADER_H + self.ROW_H * max(1, len(self.habits)) + 10)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        cell = (w - self.LABEL_W) / 7
        today = date.today()
        base = QFont(self.font())

        for i in range(7):                                     # day headers
            d = self.week_start + timedelta(days=i)
            x = self.LABEL_W + cell * i
            p.setPen(QColor(T.accent if d == today else T.muted))
            f = QFont(base)
            f.setPointSizeF(sz(9))
            f.setLetterSpacing(QFont.AbsoluteSpacing, 2)
            p.setFont(f)
            p.drawText(QRectF(x, 8, cell, 20), Qt.AlignCenter, d.strftime("%a").upper())
            f = QFont(base)
            f.setPointSizeF(sz(16))
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(T.accent if d == today else T.text))
            p.drawText(QRectF(x, 28, cell, 30), Qt.AlignCenter, str(d.day))

        if not self.habits:
            p.setPen(QColor(T.muted))
            p.setFont(base)
            p.drawText(QRectF(0, self.HEADER_H, w, 80), Qt.AlignCenter,
                       "No habits yet - add some from the sidebar or from Presets.")
        for r, h in enumerate(self.habits):                    # one row per habit
            y = self.HEADER_H + r * self.ROW_H
            p.setPen(QPen(QColor(T.border), 1))
            p.setBrush(qcolor(T.panel, 255 * S["panel_opacity"] / 100))
            p.drawRoundedRect(QRectF(0.5, y + 4.5, w - 1, self.ROW_H - 9), S["radius"] * 0.8, S["radius"] * 0.8)
            p.setFont(base)
            p.setPen(QColor(T.text))
            label = f"{h['emoji']}  {h['name']}" if S["show_emoji"] else h["name"]
            label = p.fontMetrics().elidedText(label, Qt.ElideRight, self.LABEL_W - 36)
            p.drawText(QRectF(18, y, self.LABEL_W - 24, self.ROW_H), Qt.AlignVCenter | Qt.AlignLeft, label)

            color = QColor(h["color"])
            for i in range(7):
                d = self.week_start + timedelta(days=i)
                cx, cy = self.LABEL_W + cell * i + cell / 2, y + self.ROW_H / 2
                if (h["id"], d) in self.done:
                    p.setPen(Qt.NoPen)
                    p.setBrush(color)
                    p.drawEllipse(QPointF(cx, cy), 15, 15)
                    path = QPainterPath(QPointF(cx - 6, cy))
                    path.lineTo(cx - 1.5, cy + 5)
                    path.lineTo(cx + 6, cy - 5)
                    p.setPen(QPen(QColor(contrast_text(h["color"])), 2.6, Qt.SolidLine,
                                  Qt.RoundCap, Qt.RoundJoin))
                    p.setBrush(Qt.NoBrush)
                    p.drawPath(path)
                else:
                    c = QColor(color)
                    c.setAlpha(55 if d > today else 170)
                    p.setPen(QPen(c, 1.8))
                    p.setBrush(Qt.NoBrush)
                    p.drawEllipse(QPointF(cx, cy), 14, 14)

    def _row_at(self, y):
        r = int((y - self.HEADER_H) // self.ROW_H)
        return r if y >= self.HEADER_H and 0 <= r < len(self.habits) else None

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        r = self._row_at(e.y())
        if r is None or e.x() < self.LABEL_W:
            return
        cell = (self.width() - self.LABEL_W) / 7
        d = self.week_start + timedelta(days=int((e.x() - self.LABEL_W) // cell))
        if d > date.today():
            return
        self.db.toggle(self.habits[r]["id"], d)
        self.changed.emit()

    def contextMenuEvent(self, e):
        r = self._row_at(e.y())
        if r is None:
            return
        hid = self.habits[r]["id"]
        menu = QMenu(self)
        menu.addAction("Edit habit").triggered.connect(lambda: self.edit_requested.emit(hid))
        menu.addAction("Delete habit").triggered.connect(lambda: self.delete_requested.emit(hid))
        menu.exec_(e.globalPos())


class WeekPage(QWidget):
    changed = pyqtSignal()
    edit_requested = pyqtSignal(int)
    delete_requested = pyqtSignal(int)

    def __init__(self, db):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 28, 36, 20)
        self.eyebrow = make_label("WEEKLY OVERVIEW", "eyebrow", spacing=3)
        root.addWidget(self.eyebrow)

        nav = QHBoxLayout()
        nav.setSpacing(6)
        prev_b, next_b = QPushButton("◀"), QPushButton("▶")
        for b in (prev_b, next_b):
            b.setFixedSize(36, 32)
            b.setStyleSheet("padding:0;")
        this_b = QPushButton("This week")
        prev_b.clicked.connect(lambda: self.shift(-7))
        next_b.clicked.connect(lambda: self.shift(7))
        this_b.clicked.connect(self.go_this_week)
        self.title = make_label("", "h1")
        nav.addWidget(self.title, 1)
        nav.addWidget(prev_b)
        nav.addWidget(next_b)
        nav.addWidget(this_b)
        root.addLayout(nav)
        self.pct = make_label("", "muted")
        root.addWidget(self.pct)

        self.grid = WeekGrid(db)
        self.grid.changed.connect(self.changed)
        self.grid.edit_requested.connect(self.edit_requested)
        self.grid.delete_requested.connect(self.delete_requested)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(self.grid)
        root.addWidget(scroll, 1)

    def shift(self, days):
        self.grid.week_start += timedelta(days=days)
        self.refresh()

    def go_this_week(self):
        self.grid.week_start = week_start_of(date.today())
        self.refresh()

    def refresh(self):
        ws = self.grid.week_start
        if ws.weekday() != (6 if S["week_start"] == "Sunday" else 0):   # week-start setting changed
            ws = self.grid.week_start = week_start_of(ws)
        self.grid.reload()
        we = ws + timedelta(days=6)
        self.title.setText(f"{ws.strftime('%d %b')} – {we.strftime('%d %b %Y')}")
        pct = week_percent(self.grid.habits, self.grid.done, ws)
        self.pct.setText(f"Completion this week: {pct:.0f}%     ·     right-click a habit to edit or delete it")


# ======================================================================
# 11. STATS PAGE
# ======================================================================
class Heatmap(QWidget):
    """Six months of days. Brighter square = more habits done that day."""
    WEEKS = 26

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.habits, self.logs, self.start = [], set(), date.today()
        self.setFixedHeight(7 * 20 + 34)
        self.setMouseTracking(True)

    def refresh(self):
        self.habits = self.db.habits()
        self.start = week_start_of(date.today()) - timedelta(weeks=self.WEEKS - 1)
        self.logs = self.db.logs_between(self.start, date.today())
        self.update()

    def _size(self):
        return min(20, (self.width() - 44) / self.WEEKS)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s, today = self._size(), date.today()
        empty, full = blend(QColor(T.panel2), QColor(T.border), 0.5), QColor(T.accent)
        f = QFont(self.font())
        f.setPointSizeF(sz(8))
        p.setFont(f)
        p.setPen(QColor(T.muted))
        for i in (0, 2, 4):
            p.drawText(QRectF(0, 24 + i * s, 38, s), Qt.AlignVCenter,
                       (self.start + timedelta(days=i)).strftime("%a"))
        last_month = None
        for w in range(self.WEEKS):
            for dow in range(7):
                d = self.start + timedelta(weeks=w, days=dow)
                if d > today:
                    continue
                if dow == 0 and d.month != last_month:
                    last_month = d.month
                    p.setPen(QColor(T.muted))
                    p.drawText(QRectF(40 + w * s, 2, 44, 16), Qt.AlignLeft, d.strftime("%b"))
                r = day_ratio(self.habits, self.logs, d)
                col = blend(empty, full, r) if r else empty
                p.setPen(Qt.NoPen)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(40 + w * s + 1.5, 22 + dow * s + 1.5, s - 3, s - 3), 3, 3)

    def mouseMoveEvent(self, e):
        s = self._size()
        w, dow = int((e.x() - 40) // s), int((e.y() - 22) // s)
        if 0 <= w < self.WEEKS and 0 <= dow < 7:
            d = self.start + timedelta(weeks=w, days=dow)
            if d <= date.today():
                r = day_ratio(self.habits, self.logs, d)
                txt = "no habits yet" if r is None else f"{r * 100:.0f}% done"
                QToolTip.showText(e.globalPos(), f"{d.strftime('%a %d %b %Y')}: {txt}")
                return
        QToolTip.hideText()


class TrendChart(QWidget):
    """Weekly completion for the last 12 weeks."""
    WEEKS = 12

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.data = []
        self.setMinimumHeight(230)

    def refresh(self):
        habits = self.db.habits()
        first = week_start_of(date.today()) - timedelta(weeks=self.WEEKS - 1)
        logs = self.db.logs_between(first, date.today())
        self.data = [(first + timedelta(weeks=i),
                      week_percent(habits, logs, first + timedelta(weeks=i)))
                     for i in range(self.WEEKS)]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        left, top, bottom = 44, 12, 30
        w, h = self.width() - left - 10, self.height() - top - bottom
        f = QFont(self.font())
        f.setPointSizeF(sz(9))
        p.setFont(f)
        for v in (0, 50, 100):
            y = top + h - h * v / 100
            p.setPen(QPen(QColor(T.border), 1))
            p.drawLine(left, int(y), left + w, int(y))
            p.setPen(QColor(T.muted))
            p.drawText(QRectF(0, y - 9, left - 8, 18), Qt.AlignRight | Qt.AlignVCenter, f"{v}%")
        if not self.data:
            return
        slot, points = w / len(self.data), []
        for i, (ws, pct) in enumerate(self.data):
            bw = slot * 0.5
            x = left + slot * i + (slot - bw) / 2
            bh = h * pct / 100
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(T.accent, 70))
            p.drawRoundedRect(QRectF(x, top + h - bh, bw, max(bh, 2)), 4, 4)
            points.append(QPointF(x + bw / 2, top + h - bh))
            p.setPen(QColor(T.muted))
            p.drawText(QRectF(left + slot * i, top + h + 6, slot, 18), Qt.AlignCenter, ws.strftime("%d %b"))
        p.setPen(QPen(QColor(T.accent), 2.2))
        for a, b in zip(points, points[1:]):
            p.drawLine(a, b)
        p.setBrush(QColor(T.accent))
        for pt in points:
            p.drawEllipse(pt, 3.8, 3.8)


class StatsPage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 28, 36, 20)
        outer.addWidget(make_label("INSIGHTS", "eyebrow", spacing=3))
        outer.addWidget(make_label("Your progress", "h1"))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setSpacing(14)
        lay.setContentsMargins(0, 10, 8, 8)

        row = QHBoxLayout()
        self.lbl_total = self._stat_card(row, "Total check-ins")
        self.lbl_streak = self._stat_card(row, "Best current streak")
        self.lbl_week = self._stat_card(row, "This week")
        self.lbl_rate = self._stat_card(row, "Last 30 days")
        lay.addLayout(row)

        lay.addWidget(make_label("Last six months", "h3"))
        card, cl = make_card()
        self.heat = Heatmap(db)
        cl.addWidget(self.heat)
        lay.addWidget(card)

        lay.addWidget(make_label("Weekly completion · last 12 weeks", "h3"))
        card, cl = make_card()
        self.trend = TrendChart(db)
        cl.addWidget(self.trend)
        lay.addWidget(card)

        lay.addWidget(make_label("By habit", "h3"))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Habit", "Streak", "Best", "30 days", "Total"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 5):
            self.table.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(220)
        lay.addWidget(self.table)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

    def _stat_card(self, row, title):
        card = QFrame()
        card.setObjectName("card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(0)
        v.addWidget(make_label(title, "muted"))
        val = make_label("0", "accentnum")
        v.addWidget(val)
        row.addWidget(card)
        return val

    def refresh(self):
        habits = self.db.habits()
        today = date.today()
        thirty_ago = today - timedelta(days=29)
        logs30 = self.db.logs_between(thirty_ago, today)
        ws = week_start_of(today)
        logs_week = self.db.logs_between(ws, ws + timedelta(days=6))

        self.lbl_total.setText(str(self.db.total_checkins()))
        self.lbl_week.setText(f"{week_percent(habits, logs_week, ws):.0f}%")
        best_now, rates = 0, []
        self.table.setRowCount(len(habits))
        for r, h in enumerate(habits):
            days = self.db.done_days(h["id"])
            cs = current_streak(days)
            best_now = max(best_now, cs)
            span = [d for d in (thirty_ago + timedelta(days=i) for i in range(30)) if d >= h["created"]]
            rate = 100 * sum((h["id"], d) in logs30 for d in span) / len(span) if span else 0
            rates.append(rate)
            label = f"{h['emoji']}  {h['name']}" if S["show_emoji"] else h["name"]
            for c, v in enumerate([label, f"{cs} days", f"{best_streak(days)} days", f"{rate:.0f}%", str(len(days))]):
                item = QTableWidgetItem(v)
                if c:
                    item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(r, c, item)
            self.table.setRowHeight(r, 38)
        self.lbl_streak.setText(f"{best_now} days")
        self.lbl_rate.setText(f"{sum(rates) / len(rates):.0f}%" if rates else "0%")
        self.heat.refresh()
        self.trend.refresh()


# ======================================================================
# 12. PRESETS PAGE
# ======================================================================
class PresetRow(QFrame):
    """One suggested habit with a checkbox."""
    toggled = pyqtSignal()

    def __init__(self, preset, added):
        super().__init__()
        self.preset = preset
        self.setObjectName("card")
        self.setMinimumHeight(66)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 16, 10)
        lay.setSpacing(12)
        self.check = QCheckBox()
        self.check.setEnabled(not added)
        self.check.stateChanged.connect(lambda _: self.toggled.emit())
        lay.addWidget(self.check)
        strip = QFrame()
        strip.setFixedWidth(4)
        strip.setStyleSheet(f"background:{preset['color']}; border:none; border-radius:2px;")
        lay.addWidget(strip)
        if S["show_emoji"]:
            e = QLabel(preset["emoji"])
            e.setStyleSheet(f"font-size:{sz(18):.1f}pt;")
            e.setFixedWidth(38)
            e.setAlignment(Qt.AlignCenter)
            lay.addWidget(e)
        col = QVBoxLayout()
        col.setSpacing(0)
        n = QLabel(preset["name"])
        n.setStyleSheet(f"font-size:{sz(13):.1f}pt; font-weight:600;")
        d = make_label(preset["desc"], "muted")
        col.addWidget(n)
        col.addWidget(d)
        lay.addLayout(col, 1)
        who = "All ages" if "all" in preset["groups"] else " · ".join(
            k.capitalize() if k != "mid" else "Mid-life" for k in preset["groups"])
        tag = make_label(f"{preset['cat']}   |   {who}", "muted")
        lay.addWidget(tag)
        if added:
            lay.addWidget(make_label("✓ Added", "eyebrow"))

    def is_selected(self):
        return self.check.isEnabled() and self.check.isChecked()


class PresetsPage(QWidget):
    habits_added = pyqtSignal()
    profile_requested = pyqtSignal()

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.rows = []
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 28, 36, 20)
        root.addWidget(make_label("HABIT LIBRARY", "eyebrow", spacing=3))
        root.addWidget(make_label("Presets", "h1"))

        # banner: what the suggestions are based on
        self.banner, bl = make_card()
        row = QHBoxLayout()
        self.banner_text = make_label("", "", wrap=True)
        row.addWidget(self.banner_text, 1)
        pb = QPushButton("Edit profile")
        pb.clicked.connect(self.profile_requested)
        row.addWidget(pb)
        bl.addLayout(row)
        root.addWidget(self.banner)

        # quick-start packs
        root.addWidget(make_label("Quick-start packs  ·  add a whole routine in one click", "h3"))
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, (title, sub, names) in enumerate(PACKS):
            b = QPushButton(f"{title}   ·   {len(names)} habits".replace("&", "&&"))
            b.setObjectName("pack")
            b.setToolTip(sub + "\n\n" + "\n".join("• " + n for n in names))
            b.clicked.connect(lambda _, t=title, n=names: self.add_pack(t, n))
            grid.addWidget(b, i // 4, i % 4)
        root.addLayout(grid)

        # filters
        f = QHBoxLayout()
        self.view_combo = QComboBox()
        self.view_combo.addItems(["Recommended for me", "Browse all presets"])
        self.age_combo = QComboBox()
        self.age_combo.addItem("All ages", None)
        for key, label, _, _ in AGE_GROUPS:
            self.age_combo.addItem(label, key)
        self.cat_combo = QComboBox()
        self.cat_combo.addItem("All categories", None)
        for c in CATEGORIES:
            self.cat_combo.addItem(c, c)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search…")
        for w in (self.view_combo, self.age_combo, self.cat_combo):
            f.addWidget(w)
        f.addWidget(self.search, 1)
        root.addLayout(f)
        self.view_combo.currentIndexChanged.connect(self.rebuild)
        self.age_combo.currentIndexChanged.connect(self.rebuild)
        self.cat_combo.currentIndexChanged.connect(self.rebuild)
        self.search.textChanged.connect(self.rebuild)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.holder = QWidget()
        self.list_layout = QVBoxLayout(self.holder)
        self.list_layout.setSpacing(8)
        self.list_layout.setContentsMargins(0, 6, 8, 6)
        self.scroll.setWidget(self.holder)
        root.addWidget(self.scroll, 1)

        bar = QHBoxLayout()
        self.count_lbl = make_label("", "muted")
        bar.addWidget(self.count_lbl, 1)
        sel = QPushButton("Select all")
        sel.clicked.connect(lambda: self.set_all(True))
        clr = QPushButton("Clear")
        clr.clicked.connect(lambda: self.set_all(False))
        self.add_btn = QPushButton("Add selected to my habits")
        self.add_btn.setObjectName("accent")
        self.add_btn.clicked.connect(self.add_selected)
        for b in (sel, clr, self.add_btn):
            bar.addWidget(b)
        root.addLayout(bar)

    def refresh(self):
        pr = S["profile"]
        grp = age_group(pr["age"])
        who = pr["name"].split(" ")[0] if pr["name"].strip() else "you"
        if grp:
            bits = [AGE_LABEL[grp]]
            if pr["occupation"]:
                bits.append(pr["occupation"])
            if pr["goal"]:
                bits.append("goal: " + pr["goal"])
            self.banner_text.setText(f"Hand-picked for {who}   ·   " + "   ·   ".join(bits))
        else:
            self.banner_text.setText("Add your age and goal in your profile and these suggestions "
                                     "will be tailored to you. Until then, here is a general starter list.")
        self.rebuild()

    def rebuild(self, *_):
        while self.list_layout.count():
            wdg = self.list_layout.takeAt(0).widget()
            if wdg:
                wdg.setParent(None)
                wdg.deleteLater()
        self.rows = []
        existing = {h["name"].lower() for h in self.db.habits()}
        recommended = self.view_combo.currentIndex() == 0
        for w in (self.age_combo, self.cat_combo, self.search):
            w.setEnabled(not recommended)
        if recommended:
            items = recommend(S["profile"])
        else:
            grp, cat = self.age_combo.currentData(), self.cat_combo.currentData()
            q = self.search.text().strip().lower()
            items = [p for p in PRESETS
                     if (not grp or preset_fits(p, grp)) and (not cat or p["cat"] == cat)
                     and (not q or q in p["name"].lower() or q in p["desc"].lower())]
        for p in items:
            row = PresetRow(p, p["name"].lower() in existing)
            row.toggled.connect(self.update_count)
            self.list_layout.addWidget(row)
            self.rows.append(row)
        if not items:
            self.list_layout.addWidget(make_label("Nothing matches those filters.", "muted"))
        self.list_layout.addStretch()
        self.update_count()

    def set_all(self, state):
        for r in self.rows:
            if r.check.isEnabled():
                r.check.setChecked(state)

    def update_count(self):
        n = sum(1 for r in self.rows if r.is_selected())
        self.count_lbl.setText(f"{len(self.rows)} shown   ·   {n} selected")
        self.add_btn.setEnabled(n > 0)

    def _add_presets(self, presets):
        existing = {h["name"].lower() for h in self.db.habits()}
        n = 0
        for p in presets:
            if p["name"].lower() not in existing:
                self.db.add_habit(p["name"], p["color"], p["emoji"])
                existing.add(p["name"].lower())
                n += 1
        return n

    def add_selected(self):
        n = self._add_presets([r.preset for r in self.rows if r.is_selected()])
        self.habits_added.emit()
        QMessageBox.information(self, "Habits added",
                                f"Added {n} habit{'s' if n != 1 else ''}. Find them on the Today page.")

    def add_pack(self, title, names):
        by_name = {p["name"]: p for p in PRESETS}
        presets = [by_name[n] for n in names if n in by_name]
        ok = QMessageBox.question(
            self, f"Add “{title}”?",
            f"This adds {len(presets)} habits (anything you already have is skipped):\n\n" +
            "\n".join("•  " + p["name"] for p in presets),
            QMessageBox.Yes | QMessageBox.No)
        if ok == QMessageBox.Yes:
            n = self._add_presets(presets)
            self.habits_added.emit()
            QMessageBox.information(self, "Pack added", f"Added {n} new habit{'s' if n != 1 else ''}.")


# ======================================================================
# 13. PROFILE PAGE
# ======================================================================
class ProfilePage(QWidget):
    saved = pyqtSignal()

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 28, 36, 20)
        outer.addWidget(make_label("ABOUT YOU", "eyebrow", spacing=3))
        outer.addWidget(make_label("Profile", "h1"))
        sub = make_label("Everything here is optional. Your details stay on this computer and are only "
                         "used to suggest habits in Presets.", "muted", wrap=True)
        outer.addWidget(sub)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        row = QHBoxLayout(body)
        row.setAlignment(Qt.AlignTop)
        row.setSpacing(18)
        row.setContentsMargins(0, 12, 8, 8)

        # ---- left: photo
        left, ll = make_card()
        left.setFixedWidth(250)
        ll.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        self.avatar = AvatarWidget(150)
        self.avatar.clicked.connect(self.choose_photo)
        ll.addWidget(self.avatar, 0, Qt.AlignHCenter)
        self.name_lbl = make_label("", "h2")
        self.name_lbl.setAlignment(Qt.AlignCenter)
        self.group_lbl = make_label("", "muted", wrap=True)
        self.group_lbl.setAlignment(Qt.AlignCenter)
        ll.addWidget(self.name_lbl)
        ll.addWidget(self.group_lbl)
        pb = QPushButton("Choose photo")
        pb.clicked.connect(self.choose_photo)
        rb = QPushButton("Remove photo")
        rb.clicked.connect(self.remove_photo)
        ll.addWidget(pb)
        ll.addWidget(rb)
        ll.addWidget(make_label("Photo is optional.", "muted"), 0, Qt.AlignHCenter)
        row.addWidget(left)

        # ---- right: details form
        right, rl = make_card()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Your name")
        self.age_spin = QSpinBox()
        self.age_spin.setRange(0, 120)
        self.age_spin.setSpecialValueText("Not set")
        self.occ_combo = QComboBox()
        self.occ_combo.setEditable(True)
        self.occ_combo.addItems(OCCUPATIONS)
        self.goal_combo = QComboBox()
        self.goal_combo.addItems(GOALS)
        self.act_combo = QComboBox()
        self.act_combo.addItems(ACTIVITY)
        self.wake_edit = QTimeEdit()
        self.wake_edit.setDisplayFormat("HH:mm")
        self.about_edit = QTextEdit()
        self.about_edit.setFixedHeight(90)
        self.about_edit.setPlaceholderText("Anything you'd like to remember about your goals…")
        for label, w in [("Name", self.name_edit), ("Age", self.age_spin),
                         ("Occupation", self.occ_combo), ("Main goal", self.goal_combo),
                         ("Activity level", self.act_combo), ("Usual wake-up time", self.wake_edit),
                         ("About me", self.about_edit)]:
            rl.addWidget(make_label(label, "muted"))
            rl.addWidget(w)
        self.age_spin.valueChanged.connect(self.update_group_label)
        save = QPushButton("Save profile")
        save.setObjectName("accent")
        save.clicked.connect(self.save)
        rl.addSpacing(6)
        rl.addWidget(save, 0, Qt.AlignRight)
        row.addWidget(right, 1)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        self.load()

    def load(self):
        pr = S["profile"]
        self.name_edit.setText(pr["name"])
        self.age_spin.setValue(int(pr["age"] or 0))
        self.occ_combo.setCurrentText(pr["occupation"])
        self.goal_combo.setCurrentText(pr["goal"])
        self.act_combo.setCurrentText(pr["activity"])
        self.wake_edit.setTime(QTime.fromString(pr["wake"] or "07:00", "HH:mm"))
        self.about_edit.setPlainText(pr["about"])
        self.update_group_label()

    def update_group_label(self):
        g = age_group(self.age_spin.value())
        self.group_lbl.setText(AGE_LABEL[g] if g else "Add your age for tailored presets")
        self.name_lbl.setText(self.name_edit.text().strip() or "Welcome")

    def save(self):
        pr = S["profile"]
        pr["name"] = self.name_edit.text().strip()
        pr["age"] = self.age_spin.value()
        pr["occupation"] = self.occ_combo.currentText().strip()
        pr["goal"] = self.goal_combo.currentText()
        pr["activity"] = self.act_combo.currentText()
        pr["wake"] = self.wake_edit.time().toString("HH:mm")
        pr["about"] = self.about_edit.toPlainText().strip()
        S.save()
        self.update_group_label()
        self.saved.emit()
        QMessageBox.information(self, "Saved", "Profile saved. Check Presets for suggestions made for you.")

    def choose_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a profile photo", "",
                                              "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            QMessageBox.warning(self, "Photo", "That image could not be opened.")
            return
        side = min(img.width(), img.height())                    # centre-crop to a square
        img = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side)
        img = img.scaled(512, 512, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        os.makedirs(ASSETS_DIR, exist_ok=True)
        dest = os.path.join(ASSETS_DIR, f"avatar_{int(time.time())}.png")
        img.save(dest, "PNG")
        self._drop_old(S["profile"]["avatar"])
        S["profile"]["avatar"] = dest
        S.save()
        self.saved.emit()

    def remove_photo(self):
        self._drop_old(S["profile"]["avatar"])
        S["profile"]["avatar"] = ""
        S.save()
        self.saved.emit()

    @staticmethod
    def _drop_old(path):
        try:
            if path and os.path.dirname(path) == ASSETS_DIR:
                os.remove(path)
        except OSError:
            pass

    def refresh(self):
        self.avatar.update()
        self.update_group_label()


# ======================================================================
# 14. SETTINGS PAGE  (theme, colours, font, scale, background, data)
# ======================================================================
class SettingsPage(QWidget):
    changed = pyqtSignal()               # any appearance change -> main window re-themes
    import_requested = pyqtSignal()
    restart_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 28, 36, 20)
        outer.addWidget(make_label("PERSONALISE", "eyebrow", spacing=3))
        outer.addWidget(make_label("Settings", "h1"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setSpacing(16)
        lay.setContentsMargins(0, 10, 8, 10)

        # ---------------- Appearance ----------------
        card, cl = make_card()
        cl.addWidget(make_label("Appearance", "h2"))

        self.theme_combo = QComboBox()
        self.theme_combo.addItems(list(THEMES))
        self.theme_combo.setCurrentText(S["theme"])
        self.theme_combo.currentTextChanged.connect(self.on_theme)
        self._row(cl, "Theme", self.theme_combo)

        # accent quick-picks
        holder = QWidget()
        h = QHBoxLayout(holder)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        for c in PALETTE:
            b = QPushButton()
            b.setFixedSize(26, 26)
            b.setStyleSheet(f"background:{c}; border:2px solid transparent; border-radius:13px; padding:0;")
            b.clicked.connect(lambda _, col=c: self.set_color("accent", col))
            h.addWidget(b)
        h.addStretch()
        self._row(cl, "Quick accent", holder)

        self.color_btns = {}
        for key, label in [("accent", "Accent colour"), ("bg", "Background colour"),
                           ("panel", "Panel colour"), ("text", "Text colour")]:
            b = QPushButton()
            b.setMinimumWidth(200)
            b.clicked.connect(lambda _, k=key: self.pick_color(k))
            self.color_btns[key] = b
            self._row(cl, label, b)

        self.font_combo = QComboBox()
        for name, fam, bold in FONT_CHOICES:
            self.font_combo.addItem(name)
            preview = QFont(fam)
            preview.setBold(bold)
            self.font_combo.setItemData(self.font_combo.count() - 1, preview, Qt.FontRole)
        self.font_combo.setCurrentText(font_label())
        self.font_combo.currentTextChanged.connect(self.on_font)
        self._row(cl, "Font", self.font_combo)

        self._row(cl, "Corner roundness", self._slider("radius", 0, 30, "px"))
        self._row(cl, "Panel opacity", self._slider("panel_opacity", 15, 100, "%"))

        self.scale_combo = QComboBox()
        for v in UI_SCALES:
            self.scale_combo.addItem(f"{v}%", v)
        self.scale_combo.setCurrentIndex(max(0, self.scale_combo.findData(S["ui_scale"])))
        self.scale_btn = QPushButton("Apply")
        self.scale_btn.clicked.connect(self.on_scale)
        sw = QWidget()
        sh = QHBoxLayout(sw)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.addWidget(self.scale_combo)
        sh.addWidget(self.scale_btn)
        self._row(cl, "UI size", sw)
        cl.addWidget(make_label("UI size changes text size and sidebar width. It applies "
                                "straight away - no restart.", "muted", wrap=True))
        lay.addWidget(card)

        # ---------------- Background ----------------
        card, cl = make_card()
        cl.addWidget(make_label("Background", "h2"))
        self.bg_mode = QComboBox()
        self.bg_mode.addItem("Solid colour", "color")
        self.bg_mode.addItem("Picture", "image")
        self.bg_mode.setCurrentIndex(0 if S["bg_mode"] == "color" else 1)
        self.bg_mode.currentIndexChanged.connect(self.on_bg_mode)
        self._row(cl, "Style", self.bg_mode)

        pw = QWidget()
        ph = QHBoxLayout(pw)
        ph.setContentsMargins(0, 0, 0, 0)
        choose = QPushButton("Choose picture…")
        choose.clicked.connect(self.choose_bg)
        remove = QPushButton("Remove")
        remove.clicked.connect(self.remove_bg)
        ph.addWidget(choose)
        ph.addWidget(remove)
        self._row(cl, "Picture", pw)

        self.bg_fit = QComboBox()
        for label, key in [("Fill (crop to fit)", "cover"), ("Fit (show whole picture)", "contain"),
                           ("Stretch", "stretch"), ("Tile", "tile")]:
            self.bg_fit.addItem(label, key)
        self.bg_fit.setCurrentIndex(max(0, self.bg_fit.findData(S["bg_fit"])))
        self.bg_fit.currentIndexChanged.connect(
            lambda: self.set_val("bg_fit", self.bg_fit.currentData()))
        self._row(cl, "Picture fit", self.bg_fit)
        self._row(cl, "Picture opacity", self._slider("bg_opacity", 5, 100, "%"))
        self._row(cl, "Picture blur", self._slider("bg_blur", 0, 20, ""))
        cl.addWidget(make_label("Tip: lower the picture opacity and panel opacity together for a "
                                "frosted-glass look.", "muted", wrap=True))
        lay.addWidget(card)

        # ---------------- Preferences ----------------
        card, cl = make_card()
        cl.addWidget(make_label("Preferences", "h2"))
        self.week_combo = QComboBox()
        self.week_combo.addItems(["Monday", "Sunday"])
        self.week_combo.setCurrentText(S["week_start"])
        self.week_combo.currentTextChanged.connect(lambda v: self.set_val("week_start", v))
        self._row(cl, "Week starts on", self.week_combo)
        self.emoji_chk = QCheckBox("Show emoji next to habits")
        self.emoji_chk.setChecked(S["show_emoji"])
        self.emoji_chk.toggled.connect(lambda v: self.set_val("show_emoji", v))
        cl.addWidget(self.emoji_chk)
        self.quote_chk = QCheckBox("Show a daily line of motivation on the Today page")
        self.quote_chk.setChecked(S["show_quote"])
        self.quote_chk.toggled.connect(lambda v: self.set_val("show_quote", v))
        cl.addWidget(self.quote_chk)
        lay.addWidget(card)

        # ---------------- Data ----------------
        card, cl = make_card()
        cl.addWidget(make_label("Data", "h2"))
        dw = QWidget()
        dh = QHBoxLayout(dw)
        dh.setContentsMargins(0, 0, 0, 0)
        for text, fn in [("Back up database…", self.backup),
                         ("Import old tracker data…", self.import_requested.emit),
                         ("Open data folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(APP_DIR))),
                         ("Reset appearance", self.reset)]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            dh.addWidget(b)
        dh.addStretch()
        cl.addWidget(dw)
        cl.addWidget(make_label(f"{APP_NAME}   ·   data folder: {APP_DIR}", "muted", wrap=True))
        lay.addWidget(card)
        lay.addStretch()
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        self.refresh()

    # ---- small builders ----
    def _row(self, layout, label, widget):
        row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setMinimumWidth(180)
        row.addWidget(lbl)
        row.addWidget(widget)
        row.addStretch()
        layout.addLayout(row)

    def _slider(self, key, lo, hi, suffix):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        s = QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        s.setValue(S[key])
        s.setFixedWidth(260)
        val = QLabel(f"{S[key]}{suffix}")
        val.setMinimumWidth(48)
        s.valueChanged.connect(lambda v: (val.setText(f"{v}{suffix}"), self.set_val(key, v)))
        h.addWidget(s)
        h.addWidget(val)
        setattr(self, f"_sl_{key}", (s, val, suffix))
        return w

    # ---- handlers ----
    def set_val(self, key, value):
        S[key] = value
        self.changed.emit()

    def on_theme(self, name):
        S["theme"] = name
        S["colors"] = {}                       # a fresh theme clears your colour overrides
        S.save()
        self.changed.emit()

    def set_color(self, key, hex_color):
        cols = dict(S["colors"])
        cols[key] = hex_color
        S["colors"] = cols
        self.changed.emit()

    def pick_color(self, key):
        c = QColorDialog.getColor(QColor(getattr(T, key)), self, "Choose colour")
        if c.isValid():
            self.set_color(key, c.name())

    def on_font(self, name):
        self.set_val("font", name)

    def on_scale(self):
        v = self.scale_combo.currentData()
        if v != S["ui_scale"]:
            self.set_val("ui_scale", v)

    def on_bg_mode(self):
        self.set_val("bg_mode", self.bg_mode.currentData())

    def choose_bg(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a background picture", "",
                                              "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            QMessageBox.warning(self, "Background", "That image could not be opened.")
            return
        if img.width() > 2560:                                   # keep it light
            img = img.scaledToWidth(2560, Qt.SmoothTransformation)
        os.makedirs(ASSETS_DIR, exist_ok=True)
        dest = os.path.join(ASSETS_DIR, f"background_{int(time.time())}.jpg")
        img.save(dest, "JPG", 92)
        ProfilePage._drop_old(S["bg_image"])
        S["bg_image"] = dest
        S["bg_mode"] = "image"
        self.bg_mode.blockSignals(True)
        self.bg_mode.setCurrentIndex(1)
        self.bg_mode.blockSignals(False)
        self.changed.emit()

    def remove_bg(self):
        ProfilePage._drop_old(S["bg_image"])
        S["bg_image"] = ""
        S["bg_mode"] = "color"
        self.bg_mode.blockSignals(True)
        self.bg_mode.setCurrentIndex(0)
        self.bg_mode.blockSignals(False)
        self.changed.emit()

    def backup(self):
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        dest, _ = QFileDialog.getSaveFileName(self, "Save backup", f"gulp_backup_{stamp}.db", "Database (*.db)")
        if dest:
            try:
                shutil.copy(DB_PATH, dest)
                QMessageBox.information(self, "Backup", "Backup saved.")
            except OSError as err:
                QMessageBox.warning(self, "Backup failed", str(err))

    def reset(self):
        ok = QMessageBox.question(self, "Reset appearance",
                                  "Reset theme, colours, font, background and preferences to defaults?\n"
                                  "(Your habits and profile are not touched.)",
                                  QMessageBox.Yes | QMessageBox.No)
        if ok == QMessageBox.Yes:
            S.reset_appearance()
            self.sync_controls()
            self.changed.emit()

    def sync_controls(self):
        """Push the saved values back into the widgets (after a reset)."""
        for w, v in [(self.theme_combo, S["theme"]), (self.week_combo, S["week_start"])]:
            w.blockSignals(True)
            w.setCurrentText(v)
            w.blockSignals(False)
        self.font_combo.blockSignals(True)
        self.font_combo.setCurrentText(font_label())
        self.font_combo.blockSignals(False)
        self.bg_mode.blockSignals(True)
        self.bg_mode.setCurrentIndex(0 if S["bg_mode"] == "color" else 1)
        self.bg_mode.blockSignals(False)
        self.bg_fit.blockSignals(True)
        self.bg_fit.setCurrentIndex(max(0, self.bg_fit.findData(S["bg_fit"])))
        self.bg_fit.blockSignals(False)
        for key in ("radius", "panel_opacity", "bg_opacity", "bg_blur"):
            s, val, suf = getattr(self, f"_sl_{key}")
            s.blockSignals(True)
            s.setValue(S[key])
            s.blockSignals(False)
            val.setText(f"{S[key]}{suf}")
        self.emoji_chk.setChecked(S["show_emoji"])
        self.quote_chk.setChecked(S["show_quote"])

    def refresh(self):
        """Show the CURRENT colour on each colour button."""
        for key, b in self.color_btns.items():
            col = getattr(T, key)
            b.setText(col.upper())
            b.setStyleSheet(f"background:{col}; color:{contrast_text(col)}; "
                            f"border:1px solid {T.border}; padding:8px 16px;")


# ======================================================================
# 15. MAIN WINDOW  (sidebar + pages; connects everything together)
# ======================================================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Database(DB_PATH)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        scr = QApplication.primaryScreen().availableGeometry()
        w, h = min(1260, scr.width() - 40), min(800, scr.height() - 60)
        self.resize(w, h)
        self.setMinimumSize(min(1000, w), min(640, h))

        self.backdrop = Backdrop()
        self.setCentralWidget(self.backdrop)
        root = QHBoxLayout(self.backdrop)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---------- sidebar ----------
        side = QFrame()
        side.setObjectName("sidebar")
        self.side = side
        side.setFixedWidth(250)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 26, 0, 18)
        sl.setSpacing(2)

        brand = QHBoxLayout()
        brand.setContentsMargins(20, 0, 16, 0)
        brand.setSpacing(12)
        self.logo_lbl = QLabel()
        brand.addWidget(self.logo_lbl)
        self.names_w = QWidget()
        names = QVBoxLayout(self.names_w)
        names.setContentsMargins(0, 0, 0, 0)
        names.setSpacing(0)
        names.addWidget(make_label("G.U.L.P", "wordmark", spacing=3))
        names.addWidget(make_label("HABIT TRACKER", "eyebrow", spacing=2.5))
        brand.addWidget(self.names_w)
        brand.addStretch()
        sl.addLayout(brand)
        sl.addSpacing(26)

        self.stack = QStackedWidget()
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.nav_buttons = []
        for i, label in enumerate(["Today", "Week", "Insights", "Presets", "Profile", "Settings"]):
            b = QPushButton(label)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _, i=i: self.go_page(i))
            self.group.addButton(b)
            self.nav_buttons.append(b)
            sl.addWidget(b)
        sl.addStretch()

        bottom = QVBoxLayout()
        bottom.setContentsMargins(16, 0, 16, 0)
        add_b = QPushButton("＋  New Habit")
        add_b.setObjectName("accent")
        add_b.clicked.connect(self.add_habit)
        bottom.addWidget(add_b)
        self.chip = QPushButton()
        self.chip.setObjectName("chip")
        self.chip.setIconSize(QSize(34, 34))
        self.chip.clicked.connect(lambda: self.nav_buttons[4].click())
        bottom.addWidget(self.chip)
        sl.addLayout(bottom)
        root.addWidget(side)

        # ---------- pages ----------
        self.today = TodayPage(self.db)
        self.week = WeekPage(self.db)
        self.stats = StatsPage(self.db)
        self.presets = PresetsPage(self.db)
        self.profile = ProfilePage()
        self.settings = SettingsPage()
        for page in (self.today, self.week, self.stats, self.presets, self.profile, self.settings):
            self.stack.addWidget(page)
        root.addWidget(self.stack, 1)

        for page in (self.today, self.week):
            page.changed.connect(self.refresh_all)
            page.edit_requested.connect(self.edit_habit)
            page.delete_requested.connect(self.delete_habit)
        self.today.presets_requested.connect(lambda: self.nav_buttons[3].click())
        self.presets.habits_added.connect(self.refresh_all)
        self.presets.profile_requested.connect(lambda: self.nav_buttons[4].click())
        self.profile.saved.connect(self.refresh_all)
        self.settings.import_requested.connect(self.import_old)
        self.settings.restart_requested.connect(self.restart)
        # re-theme a moment after the last change (so dragging a slider stays smooth)
        self.apply_timer = QTimer(self)
        self.apply_timer.setSingleShot(True)
        self.apply_timer.setInterval(70)
        self.apply_timer.timeout.connect(self.apply_theme)
        self.settings.changed.connect(lambda: self.apply_timer.start())

        self.apply_theme()

    # ---------- navigation / refresh ----------
    def go_page(self, i):
        self.stack.setCurrentIndex(i)
        self.refresh_all()

    def refresh_all(self):
        """Redraw every page so they always agree with the database."""
        self.today.refresh()
        self.week.refresh()
        self.stats.refresh()
        self.presets.refresh()
        self.profile.refresh()
        self.settings.refresh()
        pr = S["profile"]
        self.chip.setIcon(QIcon(avatar_pixmap(34, pr["avatar"], pr["name"])))
        self.chip.setText("  " + (pr["name"].strip().split(" ")[0] if pr["name"].strip() else "Set up profile"))

    def fit_sidebar(self):
        """Keep the sidebar wide enough for the G.U.L.P title in any font / size."""
        base = int(250 * S["ui_scale"] / 100)
        need = 20 + 56 + 12 + self.names_w.sizeHint().width() + 16
        self.side.setFixedWidth(max(base, need))

    def apply_theme(self):
        """Re-apply colours / font / background after any appearance change."""
        T.reload()
        T.refit()
        app = QApplication.instance()
        base = QFont(T.font)
        base.setPointSizeF(sz(BASE_PT))
        base.setBold(T.bold)
        app.setFont(base)
        app.setStyleSheet(build_qss())
        self.logo_lbl.setPixmap(logo_pixmap(T.accent, 56))
        QTimer.singleShot(0, self.fit_sidebar)
        self.backdrop.invalidate()
        self.refresh_all()

    # ---------- habit actions ----------
    def add_habit(self):
        dlg = HabitDialog(self)
        if dlg.exec_():
            self.db.add_habit(*dlg.values())
            self.refresh_all()

    def edit_habit(self, hid):
        habit = next((h for h in self.db.habits() if h["id"] == hid), None)
        if habit:
            dlg = HabitDialog(self, habit)
            if dlg.exec_():
                self.db.update_habit(hid, *dlg.values())
                self.refresh_all()

    def delete_habit(self, hid):
        ok = QMessageBox.question(self, "Delete habit", "Delete this habit and all its history?",
                                  QMessageBox.Yes | QMessageBox.No)
        if ok == QMessageBox.Yes:
            self.db.delete_habit(hid)
            self.refresh_all()

    # ---------- import from older versions ----------
    def import_old(self, path=None):
        if not isinstance(path, str) or not path:
            path, _ = QFileDialog.getOpenFileName(self, "Choose your old habits.db", APP_DIR,
                                                  "Database (*.db)")
        if not path:
            return
        try:
            n = self.db.import_legacy(path)
        except Exception as err:
            QMessageBox.warning(self, "Import failed",
                                f"That doesn't look like an old habit tracker file.\n\n{err}")
            return
        QMessageBox.information(self, "Import done", f"Imported {n} check-ins.")
        self.refresh_all()

    def offer_import_on_first_run(self):
        if not self.db.habits() and os.path.exists(LEGACY_DB):
            ok = QMessageBox.question(self, "Old data found",
                                      "Found habits.db from your first tracker.\nImport it now?",
                                      QMessageBox.Yes | QMessageBox.No)
            if ok == QMessageBox.Yes:
                self.import_old(LEGACY_DB)

    # ---------- restart (needed to change UI size) ----------
    def restart(self):
        args = [sys.executable] + ([] if getattr(sys, "frozen", False) else sys.argv)
        try:
            subprocess.Popen(args)
        except OSError as err:
            QMessageBox.warning(self, "Restart", f"Please restart the app manually.\n\n{err}")
            return
        QApplication.quit()


# ======================================================================
# 16. START THE APP
# ======================================================================
if __name__ == "__main__":
    # keep your data when upgrading from the previous "Neon Habits" version
    if not os.path.exists(DB_PATH) and os.path.exists(OLD_NEON_DB):
        shutil.copy(OLD_NEON_DB, DB_PATH)

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")                  # same look on every OS
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(app_icon())
    win = MainWindow()
    win.show()
    win.offer_import_on_first_run()
    sys.exit(app.exec_())
