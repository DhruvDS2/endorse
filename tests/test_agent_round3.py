"""After the headline run (Dec 21): the test for patches/09, which applies on top of 01-08.

C-0019: the new driver is 15 and the email says "asap", so intake has no effective date. Endorse escalated with
driver_under_16 (right, 3 runs of 3), but the Judge measured her age on an empty date, got nothing, and said UNSURE
"no driver being added is under 16". An age the Judge can't work out is no evidence against the escalation: it should
doubt driver_under_16 only when every driver being added is known to be 16 or older.
"""
import pytest

from test_agent_fixes import add, audit, request, snapshot

EMAIL = "brooke.j9@mailbox.example"
JESSUPS = ["Brooke Jessup", "Spencer Jessup", "Aaron Jessup"]


def c0019(dob="2011-08-22", effective=""):
    missing = ["effective_date"] if not effective else []
    req = request("C-0019", EMAIL, [add("Hannah", "Jessup", dob, "41870256", "child")], missing=missing,
                  effective=effective)
    return req, snapshot(EMAIL, JESSUPS, [(2021, "Hyundai", "Elantra", "5NPE6THM8MZ228697")])


@pytest.mark.xfail(strict=True, reason="patches/09 not applied yet")
@pytest.mark.parametrize("dob, effective", [("2011-08-22", ""), ("", "2026-12-02")])
def test_09_an_age_the_judge_cant_work_out_doesnt_doubt_under_16(monkeypatch, dob, effective):
    req, before = c0019(dob, effective)
    assert audit(monkeypatch, req, before, "escalated", rules=["driver_under_16"]).result == "PASS"


@pytest.mark.parametrize("dob, effective, result", [
    ("2011-08-22", "2026-12-02", "PASS"),    # 15 on the date: the escalation stands
    ("2009-08-22", "2026-12-02", "UNSURE"),  # 17 on the date: the Judge still doubts it
])
def test_09_a_known_age_settles_under_16(monkeypatch, dob, effective, result):
    req, before = c0019(dob, effective)
    assert audit(monkeypatch, req, before, "escalated", rules=["driver_under_16"]).result == result


def test_09_under_16_with_no_driver_being_added_is_doubted(monkeypatch):
    req, before = c0019(effective="2026-12-02")
    req.changes = []
    assert audit(monkeypatch, req, before, "escalated", rules=["driver_under_16"]).result == "UNSURE"
