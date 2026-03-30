"""Codex Usage Tray — detail window flyout."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from typing import Optional

import win32_ui
from scanner import RateLimitWindow, SessionData

# ── Palette ───────────────────────────────────────────────────────────────────

def _palette() -> dict:
    light = win32_ui.is_light_theme()
    if light:
        return {
            "BG":       "#f8fafc", "BG_CARD":  "#ffffff",
            "FG":       "#0f172a", "FG_DIM":   "#475569",
            "FG_MUTED": "#94a3b8", "DIVIDER":  "#e2e8f0",
            "GREEN":    "#16a34a", "ORANGE":   "#ea580c",
            "RED":      "#dc2626", "BAR_BG":   "#e2e8f0",
            "ACRYLIC":  0xF0F8FAFC,
        }
    return {
        "BG":       "#0f172a", "BG_CARD":  "#1b2336",
        "FG":       "#f8fafc", "FG_DIM":   "#94a3b8",
        "FG_MUTED": "#64748b", "DIVIDER":  "#1e293b",
        "GREEN":    "#4ade80", "ORANGE":   "#fb923c",
        "RED":      "#f87171", "BAR_BG":   "#1e293b",
        "ACRYLIC":  0xF00F172A,
    }

# ── Typography ────────────────────────────────────────────────────────────────

_FONT_BODY_B = ("Segoe UI Variable", 10, "bold")
_FONT_LABEL  = ("Segoe UI Variable", 9)
_FONT_SMALL  = ("Segoe UI Variable", 8)
_FONT_NUM    = ("Consolas", 17, "bold")

WIN_W  = 280
BAR_W  = WIN_W - 32   # usable bar pixel width

# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _fmt_resets(remaining_secs: int) -> str:
    if remaining_secs < 60:
        return "< 1m"
    mins = remaining_secs // 60
    if mins < 60:
        return f"{mins}m"
    h, m = divmod(mins, 60)
    return f"{h}h {m}m" if m else f"{h}h"


def _threshold_color(pct: float, p: dict) -> str:
    if pct >= 90:
        return p["RED"]
    if pct >= 70:
        return p["ORANGE"]
    return p["GREEN"]

# ── DetailWindow ──────────────────────────────────────────────────────────────

class DetailWindow:
    """Borderless flyout anchored bottom-right above the taskbar."""

    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        self._win: Optional[tk.Toplevel] = None

    @property
    def visible(self) -> bool:
        return self._win is not None

    def toggle(self, data: Optional[SessionData]) -> None:
        if self.visible:
            self.hide()
        else:
            self.show(data)

    def show(self, data: Optional[SessionData]) -> None:
        if self._win:
            self._win.destroy()
            self._win = None
        if data is None:
            return
        self._build(data)

    def hide(self) -> None:
        if self._win:
            self._win.destroy()
            self._win = None

    def refresh(self, data: Optional[SessionData]) -> None:
        """Rebuild in-place if currently visible."""
        if self.visible and data is not None:
            self.show(data)

    # ── Build ─────────────────────────────────────────────────────────────────

    def _build(self, data: SessionData) -> None:
        p = _palette()
        win = tk.Toplevel(self._root)
        self._win = win
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=p["BG"])

        self._fill(win, data, p)

        # Measure required height, then position
        win.update_idletasks()
        wh = win.winfo_reqheight()
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        th = win32_ui.taskbar_height()
        x  = sw - WIN_W - 12
        y  = sh - th - wh - 8
        win.geometry(f"{WIN_W}x{wh}+{x}+{y}")

        # Win32 effects
        hwnd = win.winfo_id()
        win32_ui.apply_rounded_corners(hwnd)
        win32_ui.apply_acrylic(hwnd, p["ACRYLIC"])

        win.bind("<FocusOut>", self._on_focus_out)
        win.after(100, win.focus_force)

    def _fill(self, win: tk.Toplevel, data: SessionData, p: dict) -> None:
        pad = 14
        f = tk.Frame(win, bg=p["BG"], padx=pad, pady=pad)
        f.pack(fill="both", expand=True)

        # ── Header ────────────────────────────────────────────────────────────
        hdr = tk.Frame(f, bg=p["BG"])
        hdr.pack(fill="x", pady=(0, 12))

        dot = tk.Canvas(hdr, width=20, height=20, bg=p["BG"], highlightthickness=0)
        dot.pack(side="left")
        dot.create_oval(2, 2, 18, 18, fill="#10b981", outline="")

        tk.Label(hdr, text="Codex Usage", font=_FONT_BODY_B,
                 bg=p["BG"], fg=p["FG"]).pack(side="left", padx=(6, 0))
        tk.Label(hdr, text=data.model or "—", font=_FONT_LABEL,
                 bg=p["BG"], fg=p["FG_MUTED"]).pack(side="right")

        # ── Rate limits ───────────────────────────────────────────────────────
        self._rate_row(f, data.primary,   "5-hr limit",  p)
        self._rate_row(f, data.secondary, "7-day limit", p)

        # ── Divider ───────────────────────────────────────────────────────────
        tk.Frame(f, height=1, bg=p["DIVIDER"]).pack(fill="x", pady=(4, 12))

        # ── Token grid (2×2) ─────────────────────────────────────────────────
        grid = tk.Frame(f, bg=p["BG"])
        grid.pack(fill="x", pady=(0, 10))
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        cells = [
            ("INPUT",     data.today_input_tokens,     p["FG"]),
            ("OUTPUT",    data.today_output_tokens,     p["FG"]),
            ("CACHED",    data.today_cached_tokens,     p["FG_MUTED"]),
            ("REASONING", data.today_reasoning_tokens,  p["FG_MUTED"]),
        ]
        for i, (label, val, color) in enumerate(cells):
            r, c = divmod(i, 2)
            px = (0, 3) if c == 0 else (3, 0)
            py = (0, 4)
            cell = tk.Frame(grid, bg=p["BG_CARD"], padx=8, pady=6)
            cell.grid(row=r, column=c, padx=px, pady=py, sticky="nsew")
            tk.Label(cell, text=label, font=_FONT_LABEL,
                     bg=p["BG_CARD"], fg=p["FG_MUTED"]).pack(anchor="w")
            tk.Label(cell, text=_fmt_tokens(val), font=_FONT_NUM,
                     bg=p["BG_CARD"], fg=color).pack(anchor="w")

        # ── Footer ────────────────────────────────────────────────────────────
        ts = data.scanned_at.strftime("%H:%M:%S")
        tk.Label(f, text=f"Updated {ts}", font=_FONT_SMALL,
                 bg=p["BG"], fg=p["FG_MUTED"]).pack()

    def _rate_row(self, parent: tk.Frame, rl: Optional[RateLimitWindow],
                  label: str, p: dict) -> None:
        f = tk.Frame(parent, bg=p["BG"])
        f.pack(fill="x", pady=(0, 8))

        top = tk.Frame(f, bg=p["BG"])
        top.pack(fill="x")
        tk.Label(top, text=label.upper(), font=_FONT_LABEL,
                 bg=p["BG"], fg=p["FG_MUTED"]).pack(side="left")

        if rl is None:
            tk.Label(top, text="n/a", font=_FONT_LABEL,
                     bg=p["BG"], fg=p["FG_MUTED"]).pack(side="right")
            return

        color = _threshold_color(rl.used_percent, p)
        tk.Label(top, text=f"{rl.used_percent:.0f}%",
                 font=("Consolas", 10, "bold"),
                 bg=p["BG"], fg=color).pack(side="right")

        # Progress bar (background container + fill)
        bar_bg = tk.Frame(f, bg=p["BAR_BG"], width=BAR_W, height=4)
        bar_bg.pack_propagate(False)
        bar_bg.pack(anchor="w", pady=(3, 2))
        fill_px = max(2, int(rl.used_percent / 100 * BAR_W))
        tk.Frame(bar_bg, bg=color, width=fill_px, height=4).pack(side="left", fill="y")

        # Reset countdown
        remaining = max(0, rl.resets_at - int(datetime.now().timestamp()))
        tk.Label(f, text=f"resets in {_fmt_resets(remaining)}", font=_FONT_SMALL,
                 bg=p["BG"], fg=p["FG_MUTED"]).pack(anchor="e")

    def _on_focus_out(self, _event) -> None:
        if self._win:
            self._win.after(50, self._check_focus)

    def _check_focus(self) -> None:
        if self._win is None:
            return
        try:
            focused = self._win.focus_displayof()
        except tk.TclError:
            return
        if focused is None or not str(focused).startswith(str(self._win)):
            self.hide()
