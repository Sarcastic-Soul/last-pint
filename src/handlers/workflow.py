"""Step Functions task handler. One Lambda, five actions:

  plan    ask the model for a wave policy, pick donors, write the invites
  send    deliver invites (SES for allow-listed hero inboxes, outbox for the rest),
          then start the simulator for simulated donors
  arm     store the wave's task token on the need, so the last "yes" can wake the workflow
  check   after a wave: filled, try another wave, or stop
  finish  mark the need FILLED or SHORT and close any open invites
  fail    a step broke: mark the need FAILED (not SHORT) and close any open invites.
          The state machine then ends in a Fail state, so the execution counts as
          failed and the ExecutionsFailed alarm fires.
"""

from __future__ import annotations

import json
import logging
import time

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from lastpint import bedrock, clock, config, limits, mailer, metrics, planner, pool, store
from lastpint import ai
from lastpint.respond import wake_workflow

log = logging.getLogger()
log.setLevel(logging.INFO)

_lambda = None
MIN_WAVE_REAL_SECONDS = 8


def handler(event, _context):
    action = event["action"]
    need_id = event["needId"]
    log.info("action=%s need=%s", action, need_id)
    return {"plan": plan, "send": send, "arm": arm, "check": check, "finish": finish,
            "fail": fail}[action](need_id, event)


def _wave_results(part: dict) -> list[dict]:
    """Per wave: invited, expected yes, actual yes so far."""
    yes_by_wave: dict[int, int] = {}
    for inv in part["invites"]:
        if inv["status"] in ("CONFIRMED", "TOO_LATE"):
            yes_by_wave[inv["wave"]] = yes_by_wave.get(inv["wave"], 0) + 1
    return [{"wave": w["wave"], "invited": len(w["invited"]), "expected_yes": w["expectedYes"],
             "actual_yes": yes_by_wave.get(w["wave"], 0)} for w in part["waves"]]


def plan(need_id: str, _event) -> dict:
    need = store.get_need(need_id)
    stop = {"needId": need_id, "inviteCount": 0}
    if not need or need["status"] != "OPEN" or need["filled"] >= need["count"]:
        return stop
    wave_no = int(need.get("waveNo", 0)) + 1
    if wave_no > config.MAX_WAVES:
        return stop
    hours = clock.hours_left(need)
    if hours <= 0:
        store.add_event(need_id, "Deadline reached.", "info")
        return stop

    part = store.load_partition(need_id)
    asked = {inv["donorId"] for inv in part["invites"]}
    today = clock.demo_datetime(need).date()
    candidates = pool.eligible(need, asked, today)
    slots_left = need["count"] - need["filled"]
    situation = planner.build_situation(mailer.need_label(need), slots_left, hours, wave_no,
                                        _wave_results(part), candidates)

    source = "model"
    try:
        proposed, usage = bedrock.call(ai.plan_wave, situation)
        store.add_usage(need_id, usage["input_tokens"], usage["output_tokens"])
        source = usage["model"]
    except bedrock.AiUnavailable as e:
        log.warning("plan fallback: %s", e)
        proposed, source = planner.rule_policy(situation), "rules"
    policy, notes = planner.guard_policy(proposed, situation)

    chosen, expected = planner.select_donors(candidates, slots_left, policy, config.MAX_WAVE_SIZE)
    if not chosen:
        store.add_event(need_id, "No eligible people left to ask.", "info")
        return stop

    real_wait = clock.real_seconds(need, policy["wait_minutes"])
    real_to_deadline = hours * 3600 / clock.scale(need)
    wait_s = int(max(MIN_WAVE_REAL_SECONDS, min(real_wait, config.MAX_WAVE_REAL_SECONDS, real_to_deadline)))

    base = config.API_URL
    invites = []
    for c in chosen:
        key = store.new_invite_key()
        link = f"{base}/r/{need_id}.{key}"
        msg = mailer.render_invite(need, c, link)
        invites.append({"key": key, "donorId": c["id"], "name": c["name"], "wave": wave_no, "status": "SENT",
                        "hero": bool(c.get("hero")), "simulated": not c.get("hero"),
                        "subject": msg["subject"], "message": msg["text"], "channel": "pending",
                        "yesRate": c["yes_rate"], "replyMinutes": c["reply_minutes"],
                        "recentlyAsked": c.get("asks_30d", 0) >= planner.TIRED_ASKS, "sentAt": int(time.time())})
    store.put_invites(need_id, invites)
    store.put_wave(need_id, {
        "wave": wave_no, "policy": policy, "notes": notes, "source": source, "situation": situation,
        "invited": [c["id"] for c in chosen], "expectedYes": expected, "waitSeconds": wait_s,
        "slotsLeft": slots_left, "startedAt": int(time.time()),
    })
    store.table().update_item(
        Key={"pk": f"NEED#{need_id}", "sk": "META"},
        UpdateExpression="SET waveNo = :w",
        ExpressionAttributeValues={":w": wave_no},
    )
    tired = sum(1 for i in invites if i["recentlyAsked"])
    extra = f", including {tired} asked recently" if tired else ""
    store.add_event(need_id, f"Wave {wave_no}: asking {len(chosen)} people{extra} for {slots_left} open slots "
                             f"(about {expected:.1f} yes expected). {policy['reasoning']}", "wave")
    for n in notes:
        store.add_event(need_id, f"Safety check: {n}.", "guard")
    return {"needId": need_id, "wave": wave_no, "inviteCount": len(chosen), "waitSeconds": wait_s}


def send(need_id: str, event) -> dict:
    wave_no = event["wave"]
    need = store.get_need(need_id)
    people = pool.by_id(need["kind"])
    items = store.table().query(
        KeyConditionExpression=Key("pk").eq(f"NEED#{need_id}") & Key("sk").begins_with("INV#"),
        ConsistentRead=True,
    )["Items"]
    emailed, failed = 0, []
    for inv in (store.to_plain(i) for i in items):
        if inv["wave"] != wave_no or inv["channel"] != "pending":
            continue
        channel = "outbox"
        person = people.get(inv["donorId"], {})
        if inv["hero"] and mailer.can_email(person) and limits.daily(store.table(), "emails"):
            try:
                link = f"{config.API_URL}/r/{need_id}.{inv['key']}"
                mailer.send_email(person["email"], mailer.render_invite(need, person, link))
                channel, emailed = "email", emailed + 1
            except ClientError as e:
                log.warning("SES send failed for %s: %s", inv["donorId"], e)
                metrics.count("EmailSendFailed")
                failed.append(inv["name"])
        store.table().update_item(
            Key={"pk": f"NEED#{need_id}", "sk": f"INV#{inv['key']}"},
            UpdateExpression="SET channel = :c",
            ExpressionAttributeValues={":c": channel},
        )
    if emailed:
        store.add_event(need_id, f"Emailed {emailed} real inbox{'es' if emailed > 1 else ''}; the rest went to the outbox.", "info")
    if failed:
        who = ", ".join(failed)
        store.add_event(need_id, f"Email could not be sent to {who}{'' if who.endswith('.') else '.'} "
                                 f"{'Their invites are' if len(failed) > 1 else 'The invite is'} in the outbox instead.", "guard")
    if config.SIMULATE and config.SIMULATOR_FN:
        global _lambda
        if _lambda is None:
            _lambda = boto3.client("lambda", region_name=config.REGION)
        _lambda.invoke(FunctionName=config.SIMULATOR_FN, InvocationType="Event",
                       Payload=json.dumps({"needId": need_id, "wave": wave_no}).encode())
    return {"needId": need_id, "wave": wave_no, "waitSeconds": event["waitSeconds"]}


def arm(need_id: str, event) -> dict:
    """Store the task token. If the need filled before we got here, wake right away."""
    try:
        need = store.to_plain(store.table().update_item(
            Key={"pk": f"NEED#{need_id}", "sk": "META"},
            UpdateExpression="SET waveToken = :t",
            ConditionExpression="#s = :open",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":t": event["taskToken"], ":open": "OPEN"},
            ReturnValues="ALL_NEW",
        )["Attributes"])
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        need = {"waveToken": event["taskToken"], "filled": 1, "count": 0}
    if need["filled"] >= need["count"]:
        wake_workflow(need, "already filled")
    return {"armed": True}


def check(need_id: str, _event) -> dict:
    need = store.get_need(need_id)
    part = store.load_partition(need_id)
    results = _wave_results(part)
    if results:
        last = results[-1]
        store.add_event(need_id, f"Wave {last['wave']} result so far: {last['actual_yes']} yes "
                                 f"(expected {last['expected_yes']:.1f}). {need['filled']}/{need['count']} booked.", "info")
    if need["status"] != "OPEN" or need["filled"] >= need["count"]:
        decision = "filled"
    elif int(need.get("waveNo", 0)) >= config.MAX_WAVES:
        decision = "stop"
    elif clock.hours_left(need) <= 0:
        decision = "stop"
    else:
        decision = "next"
    return {"needId": need_id, "decision": decision}


def finish(need_id: str, event) -> dict:
    need = store.get_need(need_id)
    if not need:
        return {"needId": need_id, "status": "MISSING"}
    status = "FILLED" if need["filled"] >= need["count"] else "SHORT"
    try:
        store.table().update_item(
            Key={"pk": f"NEED#{need_id}", "sk": "META"},
            UpdateExpression="SET #s = :st, finishedAt = :t REMOVE waveToken",
            ConditionExpression="#s = :open",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":st": status, ":t": int(time.time()), ":open": "OPEN"},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return {"needId": need_id, "status": need["status"]}

    part = store.load_partition(need_id)
    closed = _close_open_invites(need_id, part)
    asked = len(part["invites"])
    waves = len(part["waves"])
    if event.get("error"):
        # Only executions started on the old state machine definition still route errors here.
        store.add_event(need_id, "The workflow hit an error and stopped safely.", "guard")
    if status == "FILLED":
        store.add_event(need_id, f"Filled {need['count']}/{need['count']} after asking {asked} people in "
                                 f"{waves} wave{'s' if waves != 1 else ''}. {closed} open invites closed: "
                                 f"those people get a 'no longer needed' note.", "done")
    else:
        store.add_event(need_id, f"Stopped at {need['filled']}/{need['count']} after {waves} waves. "
                                 f"The coordinator should widen the search (nearby banks, other blood types).", "short")
    return {"needId": need_id, "status": status}


def fail(need_id: str, event) -> dict:
    """A step failed after its retries. Say so on the board instead of reporting a shortage.

    The board is public, so it gets the step name and the error type only. The
    full cause goes to the log for the operator.
    """
    step = str(event.get("failedState") or "unknown step")[:40]
    error = str(event.get("error") or "unknown error")[:80]
    log.error("need=%s failed in %s: %s: %s", need_id, step, error, str(event.get("cause") or "")[:1000])
    need = store.get_need(need_id)
    if not need:
        return {"needId": need_id, "status": "MISSING"}
    try:
        store.table().update_item(
            Key={"pk": f"NEED#{need_id}", "sk": "META"},
            UpdateExpression="SET #s = :failed, finishedAt = :t, failedStep = :step, failedError = :err REMOVE waveToken",
            ConditionExpression="#s = :open",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":failed": "FAILED", ":t": int(time.time()), ":step": step, ":err": error,
                                       ":open": "OPEN"},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        # Already FILLED or closed by another path. Keep that outcome; the alarm still fires.
        return {"needId": need_id, "status": need["status"]}
    closed = _close_open_invites(need_id, store.load_partition(need_id))
    store.add_event(need_id, f"Stopped by a system fault in {step} ({error}) at {need['filled']}/{need['count']} booked. "
                             f"This is not a donor shortage. An alarm was raised for the operator and "
                             f"{closed} open invite{'s were' if closed != 1 else ' was'} closed.", "fail")
    return {"needId": need_id, "status": "FAILED", "failedStep": step}


def _close_open_invites(need_id: str, part: dict) -> int:
    """Close every invite still waiting for an answer. Returns how many were closed."""
    closed = 0
    for inv in part["invites"]:
        if inv["status"] != "SENT":
            continue
        try:
            store.table().update_item(
                Key={"pk": f"NEED#{need_id}", "sk": f"INV#{inv['key']}"},
                UpdateExpression="SET #s = :c",
                ConditionExpression="#s = :sent",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":c": "CLOSED", ":sent": "SENT"},
            )
            closed += 1
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
    return closed
