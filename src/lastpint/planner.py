"""Wave planning: the deterministic half.

The model (ai.plan_wave) proposes a policy. This module:
- builds the situation the model sees (aggregates only, no names or emails),
- clamps the model's policy to hard limits,
- picks the actual donors that match the policy,
- provides a rule-based policy used when Bedrock is unavailable.
"""

from __future__ import annotations

import math
from statistics import median

MAX_WAVE_SIZE = 40
TIRED_ASKS = 2  # asked this many times in 30 days = "recently asked"
PRIORITIES = ("fast_reply", "reliable_show", "balanced")


def _is_tired(c: dict) -> bool:
    return c.get("asks_30d", 0) >= TIRED_ASKS


def build_situation(need_label: str, slots_left: int, hours_to_deadline: float, wave_number: int,
                    previous_waves: list[dict], pool: list[dict]) -> dict:
    fresh = [c for c in pool if not _is_tired(c)]
    tired = [c for c in pool if _is_tired(c)]
    replies = [c["reply_minutes"] for c in pool] or [60]
    return {
        "need": need_label,
        "slots_left": slots_left,
        "hours_to_deadline": round(hours_to_deadline, 1),
        "wave_number": wave_number,
        "previous_waves": [
            {
                "invited": w["invited"],
                "expected_yes": round(w["expected_yes"], 1),
                "actual_yes": w["actual_yes"],
                "yield_ratio": round(w["actual_yes"] / w["expected_yes"], 2) if w["expected_yes"] else None,
            }
            for w in previous_waves
        ],
        "pool": {
            "fresh_donors": len(fresh),
            "fresh_expected_yes": round(sum(c["yes_rate"] for c in fresh), 1),
            "recently_asked_donors": len(tired),
            "recently_asked_expected_yes": round(sum(c["yes_rate"] for c in tired), 1),
            "median_reply_minutes": int(median(replies)),
            "avg_yes_rate": round(sum(c["yes_rate"] for c in pool) / len(pool), 2) if pool else 0,
        },
    }


def guard_policy(policy: dict, situation: dict) -> tuple[dict, list[str]]:
    """Clamp a model policy to hard limits. Returns (policy, notes about what was changed)."""
    notes = []
    out = {}
    try:
        f = float(policy.get("safety_factor"))
        if math.isnan(f):
            raise ValueError
    except (TypeError, ValueError):
        f = 1.3
        notes.append("safety_factor missing, used 1.3")
    if not 1.0 <= f <= 2.5:
        notes.append(f"safety_factor {f} clamped")
        f = min(2.5, max(1.0, f))
    out["safety_factor"] = round(f, 2)

    allow = policy.get("allow_recently_asked")
    out["allow_recently_asked"] = allow if isinstance(allow, bool) else False
    fresh_covers = situation["pool"]["fresh_expected_yes"] >= situation["slots_left"] * f
    if not out["allow_recently_asked"] and not fresh_covers:
        out["allow_recently_asked"] = True
        notes.append("fresh donors cannot reach the target, so recently asked donors are included")
    elif out["allow_recently_asked"] and fresh_covers:
        # select_donors takes fresh donors first, so the flag would change nothing here.
        # Turn it off so the board does not claim recently asked donors were included.
        out["allow_recently_asked"] = False
        notes.append("fresh donors already cover the target, so recently asked donors stay protected")

    pr = policy.get("priority")
    out["priority"] = pr if pr in PRIORITIES else "balanced"

    max_wait = max(15, int(situation["hours_to_deadline"] * 60 / 2))
    try:
        w = int(policy.get("wait_minutes"))
    except (TypeError, ValueError):
        w = min(max_wait, max(15, situation["pool"]["median_reply_minutes"] * 2))
        notes.append("wait_minutes missing, used default")
    if not 15 <= w <= max_wait:
        notes.append(f"wait {w} clamped to [15,{max_wait}]")
        w = min(max_wait, max(15, w))
    out["wait_minutes"] = w

    reasoning = str(policy.get("reasoning") or "").strip()
    if len(reasoning) > 240:
        cut = reasoning[:240]
        end = cut.rfind(". ")
        reasoning = cut[: end + 1] if end > 80 else cut[:237].rstrip() + "..."
    out["reasoning"] = reasoning or "No reasoning given."
    return out, notes


def rule_policy(situation: dict) -> dict:
    """Fallback policy when Bedrock is down or over budget."""
    f = 1.3
    for w in situation["previous_waves"]:
        if w["yield_ratio"] is not None and w["yield_ratio"] < 0.8:
            f += 0.4
    hours = situation["hours_to_deadline"]
    med = situation["pool"]["median_reply_minutes"]
    if hours * 60 < med * 4:
        f += 0.3
    f = min(2.5, f)
    target = situation["slots_left"] * f
    allow = situation["pool"]["fresh_expected_yes"] < target
    return {
        "safety_factor": round(f, 2),
        "allow_recently_asked": allow,
        "priority": "fast_reply" if hours * 60 < med * 4 else "balanced",
        "wait_minutes": min(max(15, int(hours * 60 / 2)), max(15, med * 2)),
        "reasoning": f"Rule-based plan (AI unavailable): aiming for {target:.1f} expected yeses for {situation['slots_left']} slots.",
    }


def _sort_key(priority: str):
    if priority == "fast_reply":
        return lambda c: (c["reply_minutes"], -c["yes_rate"])
    if priority == "reliable_show":
        return lambda c: -(c["yes_rate"] * c["show_rate"])
    return lambda c: -(c["yes_rate"] * c["show_rate"]) / (1 + c["reply_minutes"] / 120)


def select_donors(pool: list[dict], slots_left: int, policy: dict, max_size: int = MAX_WAVE_SIZE):
    """Pick donors best-first until expected yes >= slots_left * safety_factor.

    Returns (chosen candidates, expected_yes).
    """
    key = _sort_key(policy["priority"])
    fresh = sorted((c for c in pool if not _is_tired(c)), key=key)
    tired = sorted((c for c in pool if _is_tired(c)), key=key) if policy["allow_recently_asked"] else []
    target = slots_left * policy["safety_factor"]
    chosen, expected = [], 0.0
    for c in fresh + tired:
        if expected >= target or len(chosen) >= max_size:
            break
        chosen.append(c)
        expected += c["yes_rate"]
    return chosen, round(expected, 2)
