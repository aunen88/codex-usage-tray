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
                        if five is not None and seven is not None
                        else f"Codex — 5hr {five:.0f}%" if five is not None
                        else "Codex Usage"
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
