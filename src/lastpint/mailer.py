"""Invite messages. Real email goes only to allow-listed hero inboxes; everything
else is written to the outbox shown on the board."""

from __future__ import annotations

import html
from datetime import datetime
from zoneinfo import ZoneInfo

import boto3

from . import config

_ses = None


def need_label(need: dict) -> str:
    if need["kind"] == "blood":
        comp = {"platelets": " platelet", "plasma": " plasma"}.get(need.get("component") or "", "")
        return f"{need['count']} {need['bloodType']}{comp} donors"
    skills = ", ".join(need.get("skills") or []) or "volunteers"
    return f"{need['count']} volunteers ({skills})"


def when_text(need: dict) -> str:
    dt = datetime.fromisoformat(need["deadlineLocal"]).replace(tzinfo=ZoneInfo(config.TZ_NAME))
    return dt.strftime("%a %d %b, %H:%M")


def render_invite(need: dict, person: dict, link: str) -> dict:
    first = person["name"].split()[0]
    where = need.get("location") or config.ORG_NAME
    if need["kind"] == "blood":
        subject = f"{need['bloodType']} donors needed by {when_text(need)}"
        body = (f"Hi {first},\n\n{where} is short on {need['bloodType']} blood and needs donors by {when_text(need)}. "
                f"Our records say you are eligible to give again.\n\n"
                f"Can you come? Answer here: {link}\n\n"
                f"If enough people say yes before you, we will tell you and you do not need to come. Thank you.")
    else:
        subject = f"Can you help {when_text(need)}?"
        body = (f"Hi {first},\n\n{where} needs {need_label(need)} on {when_text(need)}.\n\n"
                f"Can you come? Answer here: {link}\n\n"
                f"If the spots fill before you answer, we will tell you. Thank you.")
    page = html.escape(body).replace("\n", "<br>").replace(html.escape(link), f'<a href="{html.escape(link)}">{html.escape(link)}</a>')
    return {"subject": subject, "text": body, "html": f"<div style='font-family:sans-serif;font-size:15px'>{page}</div>"}


def send_email(to: str, msg: dict) -> str:
    global _ses
    if _ses is None:
        _ses = boto3.client("sesv2", region_name=config.REGION)
    resp = _ses.send_email(
        FromEmailAddress=f"Last Pint <{config.SENDER_EMAIL}>",
        Destination={"ToAddresses": [to]},
        Content={"Simple": {
            "Subject": {"Data": msg["subject"]},
            "Body": {"Text": {"Data": msg["text"]}, "Html": {"Data": msg["html"]}},
        }},
    )
    return resp["MessageId"]


def can_email(person: dict) -> bool:
    email = (person.get("email") or "").lower()
    return config.MAIL_MODE == "ses" and bool(config.SENDER_EMAIL) and email in config.MAIL_ALLOWLIST
