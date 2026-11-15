"""The people we can ask: synthetic blood donors and volunteers.

Eligibility is fixed code, never the model:
- blood: same blood type as the need (inventory recruitment), and enough days
  since the last donation (whole blood: ELIGIBILITY_DAYS, platelets: 7).
- volunteers: has every required skill tag.
"""

from __future__ import annotations

import json
import os
from datetime import date
from functools import lru_cache
from pathlib import Path

from . import config

DATA = Path(__file__).parent / "data"


@lru_cache(maxsize=2)
def load(kind: str) -> list[dict]:
    rows = json.loads((DATA / ("donors.json" if kind == "blood" else "volunteers.json")).read_text())
    emails = [e.strip() for e in os.environ.get("HERO_EMAILS", "").split(",") if e.strip()]
    heroes = [r for r in rows if r.get("hero")]
    for r, e in zip(heroes, emails):
        r["email"] = e
    return rows


def by_id(kind: str) -> dict[str, dict]:
    return {r["id"]: r for r in load(kind)}


def eligible(need: dict, exclude_ids: set[str], today: date | None = None) -> list[dict]:
    today = today or date.today()
    out = []
    if need["kind"] == "blood":
        gap = 7 if need.get("component") == "platelets" else config.ELIGIBILITY_DAYS
        for d in load("blood"):
            if d["id"] in exclude_ids or d["blood_type"] != need["bloodType"]:
                continue
            if (today - date.fromisoformat(d["last_donation"])).days < gap:
                continue
            out.append(d)
    else:
        wanted = {s.lower() for s in need.get("skills") or []}
        for v in load("volunteer"):
            if v["id"] in exclude_ids:
                continue
            if wanted and not wanted <= set(v["skills"]):
                continue
            out.append(v)
    return out
