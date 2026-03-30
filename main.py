"""CodexUsageTray — Windows system tray app for Codex CLI session usage.

Architecture
------------
• main thread  : hidden tkinter root + event loop (all GUI ops here)
• pystray      : runs detached in its own thread
• polling      : daemon thread fires every POLL_INTERVAL seconds
• GUI queue    : queue.Queue drained by root.after() every 200 ms
"""
from __future__ import annotations

import logging
import queue
import sys
import threading
import tkinter as tk
from datetime import datetime
from typing import Optional

import pystray
from PIL import Image, ImageDraw, ImageFont

from scanner import SessionData, scan_today

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)

POLL_INTERVAL = 30  # seconds


# ── Icon renderer ─────────────────────────────────────────────────────────────

def _render_icon(used_pct: Optional[float]) -> Image.Image:
    """Draw a 64×64 circle coloured by rate-limit usage."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if used_pct is None:
        fill = (140, 140, 140, 255)   # grey — no data
    elif used_pct >= 80:
        fill = (220, 50, 50, 255)     # red
    elif used_pct >= 50:
        fill = (230, 160, 30, 255)    # amber
    else:
        fill = (50, 190, 80, 255)     # green

    margin = 4
    draw.ellipse([margin, margin, size - margin, size - margin], fill=fill)

    # Overlay percentage text if we have data
    if used_pct is not None:
        text = f"{used_pct:.0f}%"
        try:
            font = ImageFont.truetype("arial.ttf", 18)
        except OSError:
            font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(
            ((size - tw) / 2, (size - th) / 2 - 1),
            text,
            font=font,
            fill=(255, 255, 255, 255),
        )

    return img


# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _fmt_resets(resets_at: int) -> str:
    remaining = max(0, resets_at - int(datetime.now().timestamp()))
    if remaining < 60:
        return "< 1m"
    mins = remaining // 60
    if mins < 60:
        return f"{mins}m"
    h, m = divmod(mins, 60)
    return f"{h}h {m}m" if m else f"{h}h"


# ── App ───────────────────────────────────────────────────────────────────────

class App:
    """Owns all state; GUI mutations happen only on the main thread via _gui_q."""

    def __init__(self) -> None:
        self._data: Optional[SessionData] = None
        self._gui_q: queue.Queue = queue.Queue()

        self._root = tk.Tk()
        self._root.withdraw()

        self._icon = pystray.Icon(
            "codex_usage",
            _render_icon(None),
            "Codex Usage — scanning…",
            menu=self._build_menu(),
        )

    # ── Menu ──────────────────────────────────────────────────────────────────

    def _build_menu(self) -> pystray.Menu:
        d = self._data
        items: list = []

        if d is None:
            items.append(pystray.MenuItem("Scanning…", None, enabled=False))
        else:
            if d.today_total_tokens == 0:
                items.append(pystray.MenuItem("No sessions today", None, enabled=False))
            else:
                items.append(pystray.MenuItem(
                    f"Today: {_fmt_tokens(d.today_total_tokens)} tokens"
                    f"  ({_fmt_tokens(d.today_input_tokens)} in"
                    f" / {_fmt_tokens(d.today_output_tokens)} out)",
                    None, enabled=False,
                ))
                if d.today_cached_tokens:
                    items.append(pystray.MenuItem(
                        f"  Cached: {_fmt_tokens(d.today_cached_tokens)}"
                        f"  Reasoning: {_fmt_tokens(d.today_reasoning_tokens)}",
                        None, enabled=False,
                    ))

            if d.model:
                items.append(pystray.MenuItem(f"Model: {d.model}", None, enabled=False))

            items.append(pystray.Menu.SEPARATOR)

            if d.primary:
                items.append(pystray.MenuItem(
                    f"5-hr limit:   {d.primary.used_percent:.0f}%"
                    f"  (resets in {_fmt_resets(d.primary.resets_at)})",
                    None, enabled=False,
                ))
            if d.secondary:
                items.append(pystray.MenuItem(
                    f"7-day limit:  {d.secondary.used_percent:.0f}%"
                    f"  (resets in {_fmt_resets(d.secondary.resets_at)})",
                    None, enabled=False,
                ))
            if not d.primary and not d.secondary:
                items.append(pystray.MenuItem("Rate limits: n/a", None, enabled=False))

            items.append(pystray.Menu.SEPARATOR)
            items.append(pystray.MenuItem(
                f"Updated {d.scanned_at.strftime('%H:%M:%S')}",
                None, enabled=False,
            ))

        items.append(pystray.Menu.SEPARATOR)
        items.append(pystray.MenuItem("Refresh", self._on_refresh))
        items.append(pystray.MenuItem("Quit", self._on_quit))
        return pystray.Menu(*items)

    # ── Callbacks (pystray thread) ────────────────────────────────────────────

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
                "Scanned: %d tokens today, 5hr=%.0f%%, 7d=%.0f%%",
                data.today_total_tokens,
                data.primary.used_percent if data.primary else 0,
                data.secondary.used_percent if data.secondary else 0,
            )
        except Exception:
            log.exception("Scan failed")

    # ── GUI queue drain (main thread) ─────────────────────────────────────────

    def _drain_queue(self) -> None:
        try:
            while True:
                msg, payload = self._gui_q.get_nowait()
                if msg == "data":
                    self._data = payload
                    used_pct = payload.primary.used_percent if payload.primary else None
                    self._icon.icon = _render_icon(used_pct)
                    self._icon.menu = self._build_menu()
                    if used_pct is not None:
                        self._icon.title = (
                            f"Codex — {used_pct:.0f}% rate limit used"
                            f"  |  {_fmt_tokens(payload.today_total_tokens)} tokens today"
                        )
                    else:
                        self._icon.title = "Codex Usage"
                elif msg == "quit":
                    self._icon.stop()
                    self._root.quit()
                    return
        except queue.Empty:
            pass
        self._root.after(200, self._drain_queue)

    # ── Polling (main thread via root.after) ──────────────────────────────────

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
