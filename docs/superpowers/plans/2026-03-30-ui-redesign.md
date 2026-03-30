# Codex Usage Tray UI Redesign — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the plain pystray tray with a claude_tray-style dark glass popup flyout, two-line icon, DWM acrylic blur, and rounded corners.

**Architecture:** Copy `win32_ui.py` and `icon_renderer.py` directly from `claude_tray` (minor threshold tweak), write a new `popup.py` with a `DetailWindow` flyout for Codex session data (layout A: rate-limit bars + token grid), and restructure `main.py` so left-click toggles the popup and right-click shows a 3-item menu.

**Tech Stack:** Python, tkinter, pystray, Pillow, ctypes (Win32 DWM API)

---

### Task 1: Copy win32_ui.py

**Files:**
- Create: `codex_usage_tray/win32_ui.py`

- [ ] **Step 1: Copy the file**

```bash
cp F:/Claude/claude_tray/win32_ui.py F:/Claude/codex_usage_tray/win32_ui.py
```

- [ ] **Step 2: Verify import works**

```bash
cd F:/Claude/codex_usage_tray
py -c "import win32_ui; print('taskbar height:', win32_ui.taskbar_height()); print('light theme:', win32_ui.is_light_theme())"
```

Expected: prints two values without error.

- [ ] **Step 3: Commit**

```bash
git -C F:/Claude/codex_usage_tray add win32_ui.py
git -C F:/Claude/codex_usage_tray commit -m "feat: add win32_ui from claude_tray"
```

---

### Task 2: Create icon_renderer.py

**Files:**
- Create: `codex_usage_tray/icon_renderer.py`

The icon renders at 128×128 then downscales to 64×64 (LANCZOS). It shows 5-hour rate-limit % on top and 7-day % on the bottom, separated by a divider line. Thresholds: green < 70 %, orange 70–89 %, red ≥ 90 %.

- [ ] **Step 1: Write tests**

Create `codex_usage_tray/tests/test_icon_renderer.py`:

```python
from PIL import Image
from icon_renderer import render_icon

def test_returns_64x64_rgba():
    img = render_icon(5.0, 1.0)
    assert img.size == (64, 64)
    assert img.mode == "RGBA"

def test_no_data_returns_grey_question():
    img = render_icon(None, None, status="error")
    assert img.size == (64, 64)

def test_ok_status_returns_dark_bg():
    img = render_icon(50.0, 20.0)
    # Top-left pixel should be close to dark slate (not transparent)
    r, g, b, a = img.getpixel((0, 0))
    assert a > 200  # not transparent

def test_relogin_status():
    img = render_icon(None, None, status="relogin")
    assert img.size == (64, 64)
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd F:/Claude/codex_usage_tray
py -m pytest tests/test_icon_renderer.py -v
```

Expected: `ModuleNotFoundError: No module named 'icon_renderer'`

- [ ] **Step 3: Create icon_renderer.py**

Copy from claude_tray then change the default thresholds from `warning=80` to `warning=70`:

```bash
cp F:/Claude/claude_tray/icon_renderer.py F:/Claude/codex_usage_tray/icon_renderer.py
```

Open `codex_usage_tray/icon_renderer.py` and change line:

```python
# Before
def render_icon(
    five_hour: Optional[float],
    seven_day: Optional[float],
    *,
    warning: int = 80,
    critical: int = 90,
    status: str = "ok",
) -> Image.Image:

# After
def render_icon(
    five_hour: Optional[float],
    seven_day: Optional[float],
    *,
    warning: int = 70,
    critical: int = 90,
    status: str = "ok",
) -> Image.Image:
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd F:/Claude/codex_usage_tray
py -m pytest tests/test_icon_renderer.py -v
```

Expected: 4 tests PASS.

- [ ] **Step 5: Commit**

```bash
git -C F:/Claude/codex_usage_tray add icon_renderer.py tests/test_icon_renderer.py
git -C F:/Claude/codex_usage_tray commit -m "feat: add icon_renderer (5hr%/7d%, thresholds 70/90)"
```

---

### Task 3: Create popup.py

**Files:**
- Create: `codex_usage_tray/popup.py`

`DetailWindow` is a borderless `tk.Toplevel` anchored bottom-right above the taskbar. It shows rate-limit progress bars (layout A) then a 2×2 token grid. It opens on left-click, closes on focus-out or second left-click.

- [ ] **Step 1: Write tests for helper functions**

Create `codex_usage_tray/tests/test_popup_helpers.py`:

```python
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from popup import _fmt_tokens, _fmt_resets, _threshold_color

def test_fmt_tokens_millions():
    assert _fmt_tokens(6_734_871) == "6.7M"

def test_fmt_tokens_thousands():
    assert _fmt_tokens(26_073) == "26.1K"

def test_fmt_tokens_small():
    assert _fmt_tokens(500) == "500"

def test_fmt_resets_hours():
    assert _fmt_resets(15072) == "4h 11m"

def test_fmt_resets_minutes():
    assert _fmt_resets(720) == "12m"

def test_fmt_resets_under_minute():
    assert _fmt_resets(30) == "< 1m"

def test_threshold_color_green():
    p = {"GREEN": "#4ade80", "ORANGE": "#fb923c", "RED": "#f87171"}
    assert _threshold_color(5.0, p) == "#4ade80"

def test_threshold_color_orange():
    p = {"GREEN": "#4ade80", "ORANGE": "#fb923c", "RED": "#f87171"}
    assert _threshold_color(75.0, p) == "#fb923c"

def test_threshold_color_red():
    p = {"GREEN": "#4ade80", "ORANGE": "#fb923c", "RED": "#f87171"}
    assert _threshold_color(91.0, p) == "#f87171"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd F:/Claude/codex_usage_tray
py -m pytest tests/test_popup_helpers.py -v
```

Expected: `ModuleNotFoundError: No module named 'popup'`

- [ ] **Step 3: Create popup.py**

Create `codex_usage_tray/popup.py`:

```python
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

        win.bind("<FocusOut>", lambda _e: self.hide())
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
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd F:/Claude/codex_usage_tray
py -m pytest tests/test_popup_helpers.py -v
```

Expected: 9 tests PASS.

- [ ] **Step 5: Commit**

```bash
git -C F:/Claude/codex_usage_tray add popup.py tests/test_popup_helpers.py
git -C F:/Claude/codex_usage_tray commit -m "feat: add DetailWindow popup flyout"
```

---

### Task 4: Restructure main.py

**Files:**
- Modify: `codex_usage_tray/main.py`

Replace the whole file. Key changes from the old version:
- Import `render_icon` from `icon_renderer` and `DetailWindow` from `popup`
- Right-click menu: Open / Refresh / Quit (3 items, `Open` is `default=True` so left-click triggers it)
- `_on_open` toggles the `DetailWindow`
- `_drain_queue` calls `self._popup.refresh(payload)` when new data arrives (to update popup if open)
- Icon built with `render_icon(primary_pct, secondary_pct)` instead of a plain circle

- [ ] **Step 1: Replace main.py**

```python
"""CodexUsageTray — Windows system tray app for Codex CLI session usage.

Architecture
------------
• main thread  : hidden tkinter root + event loop (all GUI ops here)
• pystray      : runs detached in its own thread; left-click default → open popup
• polling      : daemon thread fires every POLL_INTERVAL seconds
• GUI queue    : queue.Queue drained by root.after() every 200 ms
"""
from __future__ import annotations

import logging
import queue
import sys
import threading
import tkinter as tk
from typing import Optional

import pystray

from icon_renderer import render_icon
from popup import DetailWindow
from scanner import SessionData, scan_today

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)

POLL_INTERVAL = 30  # seconds


class App:
    """Owns all state; GUI mutations happen only on the main thread via _gui_q."""

    def __init__(self) -> None:
        self._data:   Optional[SessionData] = None
        self._status: str = "loading"
        self._gui_q:  queue.Queue = queue.Queue()

        self._root = tk.Tk()
        self._root.withdraw()

        self._popup = DetailWindow(self._root)

        self._icon = pystray.Icon(
            "codex_usage",
            render_icon(None, None, status="error"),
            "Codex Usage — scanning…",
            menu=self._build_menu(),
        )

    # ── Menu ──────────────────────────────────────────────────────────────────

    def _build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem("Open", self._on_open, default=True),
            pystray.MenuItem("Refresh", self._on_refresh),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self._on_quit),
        )

    # ── Callbacks (pystray thread → post to gui_q) ────────────────────────────

    def _on_open(self, _icon, _item) -> None:
        self._gui_q.put(("toggle_popup", None))

    def _on_refresh(self, _icon, _item) -> None:
        threading.Thread(target=self._fetch, daemon=True).start()

    def _on_quit(self, _icon, _item) -> None:
        self._gui_q.put(("quit", None))

    # ── Background fetch ──────────────────────────────────────────────────────

    def _fetch(self) -> None:
        try:
            data = scan_today()
            self._gui_q.put(("data", data))
            log.info(
                "Scanned: %d tokens, 5hr=%.0f%%, 7d=%.0f%%",
                data.today_total_tokens,
                data.primary.used_percent   if data.primary   else 0.0,
                data.secondary.used_percent if data.secondary else 0.0,
            )
        except Exception:
            log.exception("Scan failed")

    # ── GUI queue drain (main thread) ─────────────────────────────────────────

    def _drain_queue(self) -> None:
        try:
            while True:
                msg, payload = self._gui_q.get_nowait()

                if msg == "data":
                    self._data   = payload
                    self._status = "ok"
                    five  = payload.primary.used_percent   if payload.primary   else None
                    seven = payload.secondary.used_percent if payload.secondary else None
                    self._icon.icon  = render_icon(five, seven, status="ok")
                    self._icon.menu  = self._build_menu()
                    label = (
                        f"Codex — 5hr {five:.0f}%  7d {seven:.0f}%"
                        if five is not None else "Codex Usage"
                    )
                    self._icon.title = label
                    self._popup.refresh(payload)

                elif msg == "toggle_popup":
                    self._popup.toggle(self._data)

                elif msg == "quit":
                    self._popup.hide()
                    self._icon.stop()
                    self._root.quit()
                    return

        except queue.Empty:
            pass
        self._root.after(200, self._drain_queue)

    # ── Polling ───────────────────────────────────────────────────────────────

    def _schedule_poll(self) -> None:
        threading.Thread(target=self._fetch, daemon=True).start()
        self._root.after(POLL_INTERVAL * 1000, self._schedule_poll)

    # ── Entry point ───────────────────────────────────────────────────────────

    def run(self) -> None:
        self._icon.run_detached()
        self._root.after(0, self._schedule_poll)
        self._root.after(200, self._drain_queue)
        self._root.mainloop()


def main() -> None:
    App().run()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run the app and verify**

```bash
cd F:/Claude/codex_usage_tray
py main.py
```

Expected:
- Tray icon appears with dark background showing two percentage numbers
- Left-click opens the dark glass popup flyout bottom-right
- Second left-click closes it
- Popup shows: header with green dot + "Codex Usage" + model, rate-limit bars with % and reset time, 2×2 token grid, updated timestamp
- Right-click shows: Open / Refresh / Quit
- Refresh rescans files and updates icon + popup if open

- [ ] **Step 3: Commit**

```bash
git -C F:/Claude/codex_usage_tray add main.py
git -C F:/Claude/codex_usage_tray commit -m "feat: wire up popup flyout and icon_renderer in main"
```

---

## Self-Review

**Spec coverage:**
- ✅ `win32_ui.py` copied (Task 1)
- ✅ `icon_renderer.py` adapted with 70/90 thresholds (Task 2)
- ✅ `popup.py` DetailWindow with layout A — rate-limit bars + token grid (Task 3)
- ✅ `main.py` restructured — left-click popup, 3-item right-click menu (Task 4)
- ✅ Dark/light theme detection via `win32_ui.is_light_theme()` (in `_palette()`)
- ✅ Acrylic blur + rounded corners applied in `DetailWindow._build()`
- ✅ Popup closes on focus-out (Task 3, `win.bind("<FocusOut>", ...)`)
- ✅ `render_icon` called with correct `five_hour`/`seven_day` values (Task 4)

**Placeholder scan:** No TBDs, all code is complete.

**Type consistency:**
- `render_icon(five_hour, seven_day, *, warning, critical, status)` — used consistently in Task 2 tests and Task 4 main.py
- `DetailWindow.toggle(data)`, `.show(data)`, `.hide()`, `.refresh(data)` — consistent across popup.py and main.py
- `_fmt_tokens`, `_fmt_resets`, `_threshold_color` — defined in popup.py, tested in test_popup_helpers.py
