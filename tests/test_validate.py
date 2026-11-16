from datetime import datetime
from zoneinfo import ZoneInfo

from handlers.api import validate_parsed

NOW = datetime(2026, 11, 15, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))


def parsed(**kw):
    base = {"kind": "blood", "blood_type": "O-", "component": None, "count": 12, "deadline_local": "2026-11-20T18:00",
            "location": None, "skills": [], "needs_clarification": False, "clarification_question": None}
    return base | kw


def test_ok():
    need, q = validate_parsed(parsed(), NOW)
    assert q is None and need["count"] == 12 and need["component"] == "whole_blood"


def test_count_cap():
    _, q = validate_parsed(parsed(count=500), NOW)
    assert "up to" in q


def test_past_deadline():
    _, q = validate_parsed(parsed(deadline_local="2026-11-14T18:00"), NOW)
    assert q


def test_far_deadline():
    _, q = validate_parsed(parsed(deadline_local="2027-01-14T18:00"), NOW)
    assert q


def test_clarify_passthrough():
    _, q = validate_parsed(parsed(needs_clarification=True, clarification_question="How many?"), NOW)
    assert q == "How many?"


def test_blood_needs_type():
    _, q = validate_parsed(parsed(blood_type=None), NOW)
    assert q


def test_volunteer_skills_cleaned():
    need, q = validate_parsed(parsed(kind="volunteer", blood_type=None, skills=["Spanish", "truck!!", "<b>"]), NOW)
    assert q is None and need["skills"] == ["spanish", "truck", "b"]


def test_count_as_float_or_string():
    for c in (12.0, "12", " 12 "):
        need, q = validate_parsed(parsed(count=c), NOW)
        assert q is None and need["count"] == 12


def test_count_rejects_bool_and_fraction():
    for c in (True, 2.5, "a few"):
        _, q = validate_parsed(parsed(count=c), NOW)
        assert q
