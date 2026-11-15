"""Demo clock.

A real need runs for days. The demo runs the same logic on a fast clock:
DEMO_SCALE demo seconds pass per real second (180 = 1 real second is 3 demo minutes).
Each need stores its own scale and creation time, so changing the setting
never breaks a need that is already running.
"""

from __future__ import annotations

import time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config


def scale(need: dict) -> float:
    return float(need.get("scale") or 1)


def demo_now(need: dict, real_now: float | None = None) -> float:
    """Current demo time for this need, as an epoch timestamp."""
    real_now = real_now or time.time()
    if need.get("finishedAt"):  # the clock stops when the need is done
        real_now = min(real_now, float(need["finishedAt"]))
    created = float(need["createdAt"])
    return created + (real_now - created) * scale(need)


def demo_datetime(need: dict) -> datetime:
    return datetime.fromtimestamp(demo_now(need), ZoneInfo(config.TZ_NAME))


def hours_left(need: dict) -> float:
    return (float(need["deadlineEpoch"]) - demo_now(need)) / 3600


def real_seconds(need: dict, demo_minutes: float) -> float:
    return demo_minutes * 60 / scale(need)
