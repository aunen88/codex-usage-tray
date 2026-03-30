"""Codex CLI session log scanner — reads ~/.codex/sessions/YYYY/MM/DD/*.jsonl."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

SESSIONS_DIR = Path.home() / ".codex" / "sessions"


@dataclass
class RateLimitWindow:
    used_percent: float
    window_minutes: int
    resets_at: int  # Unix timestamp


@dataclass
class SessionData:
    today_input_tokens: int
    today_output_tokens: int
    today_cached_tokens: int
    today_reasoning_tokens: int
    today_total_tokens: int
    primary: Optional[RateLimitWindow]    # 5-hour window
    secondary: Optional[RateLimitWindow]  # 7-day window
    model: Optional[str]
    plan_type: Optional[str]
    scanned_at: datetime


def scan_today() -> SessionData:
    """Scan today's Codex session files and return aggregated token + rate-limit data."""
    today = date.today()
    session_dir = (
        SESSIONS_DIR
        / str(today.year)
        / f"{today.month:02d}"
        / f"{today.day:02d}"
    )

    total_input = total_output = total_cached = total_reasoning = total_tokens = 0
    latest_ts = ""
    latest_rate: Optional[dict] = None
    latest_model: Optional[str] = None
    latest_plan: Optional[str] = None

    if session_dir.exists():
        for path in sorted(session_dir.glob("*.jsonl")):
            try:
                with path.open(encoding="utf-8", errors="replace") as fh:
                    for raw in fh:
                        raw = raw.strip()
                        if not raw:
                            continue
                        try:
                            obj = json.loads(raw)
                        except json.JSONDecodeError:
                            continue

                        ts = obj.get("timestamp", "")
                        event_type = obj.get("type")
                        payload = obj.get("payload", {})

                        if event_type == "turn_context":
                            model = payload.get("model")
                            if model:
                                latest_model = model

                        elif (
                            event_type == "event_msg"
                            and payload.get("type") == "token_count"
                        ):
                            info = payload.get("info") or {}
                            usage = info.get("last_token_usage") or {}
                            total_input    += usage.get("input_tokens", 0)
                            total_output   += usage.get("output_tokens", 0)
                            total_cached   += usage.get("cached_input_tokens", 0)
                            total_reasoning += usage.get("reasoning_output_tokens", 0)
                            total_tokens   += usage.get("total_tokens", 0)

                            rate = payload.get("rate_limits")
                            if rate and ts >= latest_ts:
                                latest_ts = ts
                                latest_rate = rate
                                plan = rate.get("plan_type")
                                if plan:
                                    latest_plan = plan

            except Exception:
                log.exception("Error reading %s", path)

    primary = secondary = None
    if latest_rate:
        p = latest_rate.get("primary") or {}
        if p:
            primary = RateLimitWindow(
                used_percent=float(p.get("used_percent", 0.0)),
                window_minutes=int(p.get("window_minutes", 300)),
                resets_at=int(p.get("resets_at", 0)),
            )
        s = latest_rate.get("secondary") or {}
        if s:
            secondary = RateLimitWindow(
                used_percent=float(s.get("used_percent", 0.0)),
                window_minutes=int(s.get("window_minutes", 10080)),
                resets_at=int(s.get("resets_at", 0)),
            )

    return SessionData(
        today_input_tokens=total_input,
        today_output_tokens=total_output,
        today_cached_tokens=total_cached,
        today_reasoning_tokens=total_reasoning,
        today_total_tokens=total_tokens,
        primary=primary,
        secondary=secondary,
        model=latest_model,
        plan_type=latest_plan,
        scanned_at=datetime.now(),
    )
