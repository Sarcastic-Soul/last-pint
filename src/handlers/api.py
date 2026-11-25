"""HTTP API (API Gateway HTTP API, payload v2).

  GET  /                  coordinator page
  GET  /n/{id}            live board for a need
  GET  /r/{inviteId}      invite page (buttons only; a GET never books anything,
                          so email link scanners cannot say yes for someone)
  POST /r/{inviteId}      record yes/no
  POST /api/needs         create a need from one sentence
  GET  /api/needs/{id}    board data

Every route is rate limited per IP before any other work happens. Creating a
need also spends from global daily budgets and fails closed if the limiter errors.
"""

from __future__ import annotations

import base64
import json
import logging
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

import boto3

from lastpint import ai, bedrock, clock, config, limits, mailer, store
from lastpint.respond import respond

log = logging.getLogger()
log.setLevel(logging.INFO)

WEB = Path(__file__).resolve().parent.parent / "lastpint" / "web"
ID_RE = re.compile(r"^[A-Za-z0-9]{6,20}$")
INVITE_RE = re.compile(r"^([A-Za-z0-9]{6,20})\.([A-Za-z0-9_-]{16,40})$")
SFN_PRICE_PER_TRANSITION = 0.000025
TRANSITIONS_PER_WAVE = 8
MAX_BODY_BYTES = 2048
_sfn = None

SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
    "content-security-policy": "default-src 'self'; script-src 'self' 'unsafe-inline' https://unpkg.com; "
                               "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://unpkg.com; "
                               "font-src https://fonts.gstatic.com https://unpkg.com; img-src 'self' data:; connect-src 'self'; "
                               "form-action 'self'; frame-ancestors 'none'",
}


# ---------- responses ----------

def _resp(status: int, body: str, ctype: str, extra: dict | None = None) -> dict:
    headers = {"content-type": ctype, "cache-control": "no-store", **SECURITY_HEADERS, **(extra or {})}
    return {"statusCode": status, "headers": headers, "body": body}


def _json(status: int, data, extra: dict | None = None) -> dict:
    return _resp(status, json.dumps(data, default=str), "application/json", extra)


def _html(status: int, body: str) -> dict:
    return _resp(status, body, "text/html; charset=utf-8")


def _too_many(retry_after: int, html: bool = False) -> dict:
    extra = {"retry-after": str(max(1, retry_after))}
    if html:
        return _resp(429, _page("result.html", title="Slow down", heading="Too many requests",
                                body="Please wait a minute and try again."), "text/html; charset=utf-8", extra)
    return _json(429, {"error": "rate_limited", "retryAfter": retry_after}, extra)


_SLOT = re.compile(r"\{\{(\w+)\}\}")


def _page(name: str, **values) -> str:
    # One pass, so a value that itself contains "{{x}}" is never filled in again.
    text = (WEB / name).read_text()
    return _SLOT.sub(lambda m: _esc(str(values[m.group(1)])) if m.group(1) in values else m.group(0), text)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;")


# ---------- helpers ----------

def _ip(event) -> str:
    return event.get("requestContext", {}).get("http", {}).get("sourceIp", "unknown")


def _body(event) -> str:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8", "replace")
    return raw


def _limit(event, action: str) -> tuple[bool, int]:
    try:
        return limits.per_ip(store.table(), action, _ip(event))
    except Exception:  # noqa: BLE001
        log.exception("rate limiter error")
        # Creating a need costs money: fail closed. Reads and replies are cheap: fail open.
        return (action != "create"), 60


def _sfn_client():
    global _sfn
    if _sfn is None:
        _sfn = boto3.client("stepfunctions", region_name=config.REGION)
    return _sfn


# ---------- create a need ----------

def validate_parsed(p: dict, now: datetime) -> tuple[dict | None, str | None]:
    """Turn model output into a need, or return a question for the coordinator."""
    if p.get("needs_clarification"):
        return None, p.get("clarification_question") or "How many people do you need, and by when?"
    kind = p.get("kind")
    if kind not in ("blood", "volunteer"):
        return None, "Is this for blood donors or for volunteers?"
    count = p.get("count")
    # Models sometimes return 12.0 or "12" instead of 12.
    if isinstance(count, float) and count.is_integer():
        count = int(count)
    elif isinstance(count, str) and count.strip().isdigit():
        count = int(count.strip())
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        return None, "How many people do you need?"
    if count > config.MAX_COUNT:
        return None, f"This demo handles up to {config.MAX_COUNT} people per need. Can you ask for {config.MAX_COUNT} or fewer?"
    if kind == "blood" and p.get("blood_type") not in ai.BLOOD_TYPES:
        return None, "Which blood type do you need?"
    try:
        deadline = datetime.fromisoformat(p.get("deadline_local") or "").replace(tzinfo=ZoneInfo(config.TZ_NAME))
    except ValueError:
        return None, "By when do you need them? (a day and time)"
    if deadline <= now + timedelta(minutes=30):
        return None, "That deadline is too close or already past. What is the latest time that still works?"
    if deadline > now + timedelta(days=config.MAX_DEADLINE_DAYS):
        return None, f"This demo plans up to {config.MAX_DEADLINE_DAYS} days ahead. Can you give a nearer deadline?"
    skills = [re.sub(r"[^a-z0-9_]", "", str(s).lower())[:20] for s in (p.get("skills") or [])][:5]
    if kind == "volunteer":
        skills = [s for s in skills if s]
    return {
        "kind": kind,
        "bloodType": p.get("blood_type") if kind == "blood" else None,
        "component": (p.get("component") or "whole_blood") if kind == "blood" else None,
        "skills": skills if kind == "volunteer" else [],
        "count": count,
        "deadlineLocal": deadline.strftime("%Y-%m-%dT%H:%M"),
        "deadlineEpoch": int(deadline.timestamp()),
        "location": (p.get("location") or "")[:80] or None,
    }, None


def create_need(event) -> dict:
    ok, retry = _limit(event, "create")
    if not ok:
        return _too_many(retry)
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if config.CREATE_KEY and headers.get("x-create-key") != config.CREATE_KEY:
        return _json(403, {"error": "forbidden", "message": "This deployment needs a create key."})
    raw = _body(event)
    if len(raw) > MAX_BODY_BYTES:
        return _json(413, {"error": "too_large"})
    try:
        text = str(json.loads(raw).get("text", "")).strip()
    except (ValueError, AttributeError):
        return _json(400, {"error": "bad_json"})
    if not text:
        return _json(400, {"error": "empty", "message": "Describe what you need in one sentence."})
    if len(text) > config.MAX_TEXT_CHARS:
        return _json(400, {"error": "too_long", "message": f"Keep it under {config.MAX_TEXT_CHARS} characters."})
    try:
        if not limits.daily(store.table(), "needs"):
            return _json(429, {"error": "daily_budget", "message": "The demo's daily limit is used up. Try again tomorrow."})
    except Exception:  # noqa: BLE001
        log.exception("budget check failed")
        return _json(503, {"error": "unavailable"})

    now = datetime.now(ZoneInfo(config.TZ_NAME))
    try:
        parsed, usage = bedrock.call(ai.parse_need, text, now)
    except bedrock.AiUnavailable as e:
        log.warning("parse unavailable: %s", e)
        return _json(503, {"error": "ai_unavailable", "message": "The AI is busy or the daily AI budget is used up. Try later."})

    fields, question = validate_parsed(parsed, now)
    if question:
        return _json(422, {"error": "clarify", "question": question, "parsed": parsed})

    need_id = store.new_need_id()
    need = {
        "id": need_id, **fields, "text": text, "filled": 0, "status": "OPEN", "waveNo": 0,
        "createdAt": round(time.time(), 3), "scale": config.DEMO_SCALE,
        "tokensIn": usage["input_tokens"], "tokensOut": usage["output_tokens"], "aiCalls": 1,
        "model": usage["model"],
    }
    store.put_need(need)
    store.add_event(need_id, f"Need created: {mailer.need_label(need)} by {mailer.when_text(need)}"
                             f"{' at ' + need['location'] if need.get('location') else ''}. Read by {usage['model']}.", "info")
    try:
        _sfn_client().start_execution(stateMachineArn=config.STATE_MACHINE_ARN, name=need_id,
                                      input=json.dumps({"needId": need_id}))
    except Exception:  # noqa: BLE001
        # Without a workflow the board would say "planning wave 1" forever. Mark the need FAILED
        # (a system fault, not a shortage). The 503 below counts toward the API 5xx alarm.
        log.exception("start_execution failed for %s", need_id)
        store.table().update_item(
            Key={"pk": f"NEED#{need_id}", "sk": "META"},
            UpdateExpression="SET #s = :failed, finishedAt = :t, failedStep = :step",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":failed": "FAILED", ":t": int(time.time()), ":step": "StartExecution"},
        )
        store.add_event(need_id, "The workflow could not start, so no one was asked.", "fail")
        return _json(503, {"error": "unavailable", "message": "Could not start the workflow. Try again in a minute."})
    return _json(201, {"id": need_id, "url": f"/n/{need_id}", "need": fields})


# ---------- board data ----------

def board(need_id: str, event) -> dict:
    ok, retry = _limit(event, "read")
    if not ok:
        return _too_many(retry)
    if not ID_RE.match(need_id):
        return _json(404, {"error": "not_found"})
    part = store.load_partition(need_id)
    need = part["meta"]
    if not need:
        return _json(404, {"error": "not_found"})

    bedrock_cost = (need.get("tokensIn", 0) * config.PRICE_IN_PER_M + need.get("tokensOut", 0) * config.PRICE_OUT_PER_M) / 1e6
    sfn_cost = len(part["waves"]) * TRANSITIONS_PER_WAVE * SFN_PRICE_PER_TRANSITION
    invites = []
    for inv in sorted(part["invites"], key=lambda i: (i["wave"], i.get("sentAt", 0), i["name"])):
        row = {k: inv.get(k) for k in ("name", "wave", "status", "hero", "simulated", "channel", "subject",
                                        "message", "recentlyAsked", "yesRate", "replyMinutes")}
        if inv.get("hero") and inv["status"] == "SENT":
            row["link"] = f"/r/{need_id}.{inv['key']}"  # demo: hero invites can be answered from the board
        invites.append(row)
    waves = [{k: w.get(k) for k in ("wave", "policy", "notes", "source", "expectedYes", "waitSeconds", "slotsLeft",
                                    "startedAt")} | {"invited": len(w.get("invited", []))} for w in part["waves"]]
    meta = {k: need.get(k) for k in ("id", "kind", "bloodType", "component", "skills", "count", "filled", "status",
                                     "deadlineLocal", "location", "text", "waveNo", "model", "aiCalls", "scale", "finishedAt",
                                     "failedStep")}
    meta["label"] = mailer.need_label(need)
    meta["when"] = mailer.when_text(need)
    meta["demoNow"] = clock.demo_datetime(need).strftime("%a %d %b, %H:%M")
    meta["hoursLeft"] = round(clock.hours_left(need), 1)
    meta["maxWaves"] = config.MAX_WAVES
    events = sorted(part["events"], key=lambda e: e["sk"])[-80:]
    return _json(200, {
        "need": meta, "waves": waves, "invites": invites,
        "events": [{"text": e["text"], "kind": e["kind"], "at": e["at"]} for e in events],
        "cost": {"bedrock": round(bedrock_cost, 6), "stepFunctions": round(sfn_cost, 6),
                 "total": round(bedrock_cost + sfn_cost, 6), "tokensIn": need.get("tokensIn", 0),
                 "tokensOut": need.get("tokensOut", 0)},
    })


# ---------- invite pages ----------

def invite_page(invite_id: str, event) -> dict:
    ok, retry = _limit(event, "read")
    if not ok:
        return _too_many(retry, html=True)
    m = INVITE_RE.match(invite_id)
    inv = store.get_invite(m.group(1), m.group(2)) if m else None
    need = store.get_need(m.group(1)) if inv else None
    if not inv or not need:
        return _html(404, _page("result.html", title="Not found", heading="This link is not valid",
                                body="It may have expired. Invites are deleted after 3 days."))
    if inv["status"] != "SENT" or need["status"] != "OPEN":
        return _html(200, _result_page(inv["status"] if inv["status"] != "SENT" else "CLOSED", need))
    blood = need["kind"] == "blood"
    where = need.get("location") or config.ORG_NAME
    note = "Our records say you can give again." if blood else "You have the skills they asked for."
    return _html(200, _page("invite.html", first=inv["name"].split()[0], label=mailer.need_label(need),
                            when=mailer.when_text(need), where=where, note=note,
                            org=config.ORG_NAME if blood else where, invite=invite_id))


def _result_page(status: str, need: dict) -> str:
    text = {
        "CONFIRMED": ("You're booked", f"Thank you. See you by {mailer.when_text(need)}. "
                      + ("Bring a photo ID and eat a good meal before you come." if need["kind"] == "blood" else "Bring a photo ID.")),
        "DECLINED": ("Thanks for letting us know", "We will not ask you again for this need."),
        "TOO_LATE": ("All slots are filled", "Others said yes first, so you do not need to come this time. Thank you for being ready."),
        "CLOSED": ("No longer needed", "This need is already handled. Thank you."),
        "SENT": ("Busy right now", "Many people are answering at once. Please go back and tap again."),
    }.get(status, ("Done", ""))
    return _page("result.html", title=text[0], heading=text[0], body=text[1])


def invite_answer(invite_id: str, event) -> dict:
    ok, retry = _limit(event, "respond")
    if not ok:
        return _too_many(retry, html=True)
    m = INVITE_RE.match(invite_id)
    if not m:
        return _html(404, _page("result.html", title="Not found", heading="This link is not valid", body=""))
    raw = _body(event)
    if len(raw) > MAX_BODY_BYTES:
        return _html(413, _page("result.html", title="Too large", heading="Request too large", body=""))
    answer = (parse_qs(raw).get("answer") or [""])[0]
    if answer not in ("yes", "no"):
        return _html(400, _page("result.html", title="Bad request", heading="Please use the buttons", body=""))
    result = respond(m.group(1), m.group(2), answer)
    if result["status"] == "NOT_FOUND":
        return _html(404, _page("result.html", title="Not found", heading="This link is not valid", body=""))
    return _html(200, _result_page(result["status"], store.get_need(m.group(1))))


# ---------- router ----------

def handler(event, _context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    try:
        if method == "GET" and path == "/":
            ok, retry = _limit(event, "read")
            return _html(200, _page("index.html", max=config.MAX_COUNT)) if ok else _too_many(retry, html=True)
        if method == "GET" and path.startswith("/n/"):
            ok, retry = _limit(event, "read")
            return _html(200, _page("board.html")) if ok else _too_many(retry, html=True)
        if path.startswith("/r/"):
            invite_id = path[3:]
            if method == "GET":
                return invite_page(invite_id, event)
            if method == "POST":
                return invite_answer(invite_id, event)
        if method == "POST" and path == "/api/needs":
            return create_need(event)
        if method == "GET" and path.startswith("/api/needs/"):
            return board(path.rsplit("/", 1)[-1], event)
        return _json(404, {"error": "not_found"})
    except Exception:  # noqa: BLE001
        log.exception("unhandled error")
        return _json(500, {"error": "internal"})
