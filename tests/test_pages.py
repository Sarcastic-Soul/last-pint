"""Page templates are filled in one pass and every value is escaped."""

import os

os.environ.setdefault("TABLE_NAME", "test")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")

from handlers import api  # noqa: E402

VOL = {"kind": "volunteer", "count": 5, "skills": ["spanish"], "deadlineLocal": "2026-11-21T08:00", "location": "Food bank"}
BLOOD = {"kind": "blood", "count": 3, "bloodType": "O-", "deadlineLocal": "2026-11-21T08:00"}


def test_values_are_escaped():
    html = api._page("result.html", title="x", heading="<script>alert(1)</script>", body="a & b")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html and "a &amp; b" in html


def test_value_with_placeholder_is_not_filled_again():
    html = api._page("invite.html", first="Sam", label="5 volunteers", when="Sat", where="{{org}}",
                     note="n", org="SECRET", invite="abc.def")
    assert "{{org}} needs" in html


def test_unknown_placeholder_left_alone():
    assert "{{heading}}" in api._page("result.html", title="t", body="b")


def test_booked_copy_matches_kind():
    assert "good meal" in api._result_page("CONFIRMED", BLOOD)
    assert "good meal" not in api._result_page("CONFIRMED", VOL)
