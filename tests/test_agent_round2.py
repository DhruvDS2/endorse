"""Fix-loop round 2 (Dec 21): the test for patches/08, which applies on top of 01-07.

C-0023: job 1 replaced the Highlander, then Endorse paused for the new driver's DOB. After the answer it re-ran the
gates against the policy it had just changed, found no Highlander, and escalated target_not_found with a write on
the policy. The gates are about the request as sent, so they must see the policy as it was before any write.
"""
import pytest

from agent import loop, planner, recover, verify
from agent.reader import Plan, Reader
from test_agent_fixes import PANEL, FakeLLM, FakeTrace, c0023


@pytest.mark.xfail(strict=True, reason="needs patches/08-recheck-against-the-original-policy.patch")
def test_08_a_pause_after_a_bound_job_rechecks_the_original_policy(monkeypatch):
    req, before = c0023()
    monkeypatch.setattr(recover, "open_session", lambda browser, panel: (None, None))
    monkeypatch.setattr(Reader, "read", lambda self: Plan("proceed", before=before, gates=planner.gates(req, before),
                                                          review_paths=["changes.1.dob"]))
    jobs = []

    def endorse(self, job, writer, changes, state, notes):
        jobs.append([c.type for c in changes])
        self.bound.append((f"END-{1203 + job}", "BOUND"))
        return verify.predict(state, changes)

    monkeypatch.setattr(loop.Endorse, "endorse", endorse)
    monkeypatch.setattr(loop.Endorse, "finish", lambda self, status, reason, state, rules=(): (status, reason))
    answers = {"changes.1.dob": "2006-05-17"}
    status, reason = loop.Endorse(req, PANEL, FakeLLM(), FakeTrace(), lambda paths: answers, None).run()
    assert jobs == [["replace_vehicle"], ["add_driver"]]
    assert (status, reason) == ("done", "END-1204 BOUND, END-1205 BOUND")
