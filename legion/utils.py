"""Small shared helpers for the legion cog."""

import re
from datetime import date, datetime, timedelta

from maki.cogs.legion.constants import PATCH_ETA_MINUTES, PATCH_FREEZE_MINUTES
from maki.cogs.legion.strings import DEFAULT_LEGION_NAME, DEFAULT_PLAYER_NAME

PLAYER_NAME_MAX = 16
LEGION_NAME_MAX = 24

# Keep English letters, digits, spaces, and CJK (unified ideographs +
# extension A). Everything else is stripped.
_ALLOWED = re.compile(r"[^a-zA-Z0-9 一-鿿㐀-䶿]+")


def clean_name(raw: str, max_len: int, default: str) -> str:
    """Sanitize a display name: allowed charset only, collapsed whitespace,
    capped length; falls back to ``default`` if nothing survives."""
    cleaned = _ALLOWED.sub("", raw or "")
    cleaned = " ".join(cleaned.split())[:max_len].strip()
    return cleaned or default


def clean_player_name(raw: str) -> str:
    return clean_name(raw, PLAYER_NAME_MAX, DEFAULT_PLAYER_NAME)


def clean_legion_name(raw: str) -> str:
    return clean_name(raw, LEGION_NAME_MAX, DEFAULT_LEGION_NAME)


def week_start(now: datetime) -> date:
    """The Monday of ``now``'s week (pass UTC)."""
    return now.date() - timedelta(days=now.weekday())


def month_start(now: datetime) -> date:
    """The first day of ``now``'s month (pass UTC): a duel season's name."""
    return now.date().replace(day=1)


def add_months(first: date, months: int) -> date:
    """``first`` (a month's first day) moved by whole months."""
    index = first.year * 12 + first.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month


# --- patch timeline ----------------------------------------------------------


def next_hour(now: datetime) -> datetime:
    """Start of the next full hour."""
    return (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)


def patch_timeline(now: datetime) -> tuple[datetime, datetime]:
    """``(lock_at, apply_at)`` for an update scheduled right now."""
    lock_at = next_hour(now)
    return lock_at, lock_at + timedelta(minutes=PATCH_ETA_MINUTES)


def patch_phase(lock_at: datetime, apply_at: datetime, now: datetime) -> str:
    """'scheduled' (nothing blocked) | 'locked' (session commands blocked) |
    'frozen' (ALL commands blocked) | 'due' (apply now)."""
    if now >= apply_at:
        return "due"
    if now >= apply_at - timedelta(minutes=PATCH_FREEZE_MINUTES):
        return "frozen"
    if now >= lock_at:
        return "locked"
    return "scheduled"
