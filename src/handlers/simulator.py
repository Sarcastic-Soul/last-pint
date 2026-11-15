"""Simulated donors for one wave.

Each simulated invitee answers based on their own history:
- replies at all with probability REPLY_RATE,
- says yes with probability yes_rate x SIM_MOOD ("busy weekend": fewer yeses than usual),
- replies after reply_minutes x random(0.2..1.1) demo minutes (reply_minutes is a typical, not a worst-case, reply time).

Answers go through the same respond() code as a real click, so the
simulator gets no shortcut past the booking transaction.
Seeded per need, so a rerun of the same need behaves the same way.
"""

from __future__ import annotations

import logging
import random
import time

from boto3.dynamodb.conditions import Key

from lastpint import clock, config, pool, store
from lastpint.respond import respond

log = logging.getLogger()
log.setLevel(logging.INFO)

REPLY_RATE = 0.9
SAFETY_MS = 8000


def plan_replies(need: dict, invites: list[dict], people: dict, mood: float) -> list[tuple[float, str, str]]:
    """Return [(real seconds after start, invite key, "yes"|"no")], sorted by time."""
    out = []
    for inv in invites:
        person = people.get(inv["donorId"])
        if not person:
            continue
        rng = random.Random(f"{need['id']}:{inv['donorId']}")
        if rng.random() > REPLY_RATE:
            continue
        answer = "yes" if rng.random() < person["yes_rate"] * mood else "no"
        demo_minutes = person["reply_minutes"] * rng.uniform(0.2, 1.1)
        out.append((clock.real_seconds(need, demo_minutes), inv["key"], answer))
    out.sort()
    return out


def handler(event, context):
    need_id, wave = event["needId"], event["wave"]
    need = store.get_need(need_id)
    if not need or need["status"] != "OPEN":
        return {"replies": 0}
    items = store.table().query(
        KeyConditionExpression=Key("pk").eq(f"NEED#{need_id}") & Key("sk").begins_with("INV#"),
        ConsistentRead=True,
    )["Items"]
    invites = [i for i in store.to_plain(items) if i["wave"] == wave and i.get("simulated") and i["status"] == "SENT"]
    schedule = plan_replies(need, invites, pool.by_id(need["kind"]), config.SIM_MOOD)

    start, sent = time.monotonic(), 0
    for at, key, answer in schedule:
        delay = at - (time.monotonic() - start)
        if delay * 1000 > context.get_remaining_time_in_millis() - SAFETY_MS:
            break
        if delay > 0:
            time.sleep(delay)
        result = respond(need_id, key, answer, simulated=True)
        sent += 1
        if result["status"] in ("CLOSED", "TOO_LATE") or (result.get("filled", 0) >= result.get("count", 1)):
            break
    log.info("need=%s wave=%s scheduled=%d sent=%d", need_id, wave, len(schedule), sent)
    return {"replies": sent}
