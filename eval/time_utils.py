"""Timezone helpers for evaluation reports."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


BEIJING_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def now_beijing() -> datetime:
    """Return current time in Asia/Shanghai timezone."""
    return datetime.now(BEIJING_TZ)


def beijing_isoformat() -> str:
    """Return ISO-8601 timestamp in Asia/Shanghai timezone."""
    return now_beijing().isoformat()


def beijing_file_timestamp() -> str:
    """Return compact timestamp for report filenames."""
    return now_beijing().strftime("%Y%m%d_%H%M%S")
