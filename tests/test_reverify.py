from datetime import datetime, timedelta, timezone

import pytest

from sync import reverify as rv
from tests.helpers import FakeResolver, Tracker, add_lead

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
TOMORROW = NOW + timedelta(days=1)
ENV = {"REVERIFY_API_KEY": "k"}
RES = FakeResolver({"ok.example": ["aspmx.l.google.com."]}, broken={"slow.example"})


class Verifier:
    def __init__(self, verdicts=None, boom=()):
        self.calls, self.verdicts, self.boom = [], verdicts or {}, set(boom)

    def __call__(self, email, key):
        self.calls.append((email, key))
        if email in self.boom:
            raise RuntimeError("api down")
        return self.verdicts.get(email, "valid")


def run(pg, verifier, **kw):
    return rv.run_reverify(Tracker(pg), "agency_self", verifier, ENV, resolver=RES, now=NOW, **kw)


def stale(pg, email, when=TOMORROW, **cols):
    return add_lead(pg, email, status="STALE_REVERIFY_REQUIRED", next_send_at_utc=when, **cols)


def status(pg, email):
    return pg.execute("SELECT status FROM leads WHERE email_lower = %s", (email,)).fetchone()[0]


def test_missing_api_key_is_a_clear_error(pg):
    with pytest.raises(rv.ReverifyConfigError):
        rv.run_reverify(Tracker(pg), "agency_self", Verifier(), {}, resolver=RES, now=NOW)


def test_only_tomorrows_stale_leads_are_checked(pg):
    stale(pg, "t@ok.example")
    stale(pg, "today@ok.example", when=NOW)
    stale(pg, "later@ok.example", when=NOW + timedelta(days=3))
    add_lead(pg, "new@ok.example", status="NEW", next_send_at_utc=TOMORROW)
    v = Verifier()
    out = run(pg, v)
    assert [c[0] for c in v.calls] == ["t@ok.example"] and out["valid"] == 1
    assert status(pg, "t@ok.example") == "NEW"
    assert status(pg, "today@ok.example") == "STALE_REVERIFY_REQUIRED"


def test_valid_refreshes_verified_at_and_invalid_is_marked(pg):
    stale(pg, "good@ok.example"); stale(pg, "bad@ok.example")
    out = run(pg, Verifier({"bad@ok.example": "invalid"}))
    assert (out["valid"], out["invalid"]) == (1, 1)
    assert status(pg, "bad@ok.example") == "INVALID_EMAIL"
    age = pg.execute("SELECT now() - verified_at FROM leads WHERE email_lower = 'good@ok.example'").fetchone()[0]
    assert age < timedelta(minutes=1)


def test_no_mx_is_invalid_without_spending_an_api_call(pg):
    stale(pg, "x@nomx.example")
    v = Verifier()
    assert run(pg, v)["invalid"] == 1 and v.calls == []


def test_dns_trouble_and_api_errors_leave_the_lead_for_later(pg):
    stale(pg, "a@slow.example"); stale(pg, "b@ok.example"); stale(pg, "c@ok.example")
    out = run(pg, Verifier({"c@ok.example": "maybe"}, boom={"b@ok.example"}))
    assert out["skip"] == 3 and out["valid"] == 0
    assert {status(pg, e) for e in ("a@slow.example", "b@ok.example", "c@ok.example")} == {"STALE_REVERIFY_REQUIRED"}


def test_api_receives_the_separate_key(pg):
    stale(pg, "a@ok.example")
    v = Verifier()
    run(pg, v)
    assert v.calls == [("a@ok.example", "k")]


def test_batch_is_capped_and_best_score_first(pg, monkeypatch):
    monkeypatch.setattr(rv, "BATCH_MAX", 2)
    for i, score in enumerate((10, 90, 50)):
        stale(pg, f"s{i}@ok.example", lead_score=score)
    v = Verifier()
    run(pg, v)
    assert [c[0] for c in v.calls] == ["s1@ok.example", "s2@ok.example"]


def test_new_leads_older_than_twenty_one_days_get_flagged(pg):
    add_lead(pg, "old@ok.example", status="NEW", verified_at=NOW - timedelta(days=1) - timedelta(days=22))
    add_lead(pg, "young@ok.example", status="NEW", verified_at=datetime.now(timezone.utc) - timedelta(days=5))
    pg.execute("UPDATE leads SET verified_at = now() - interval '22 days' WHERE email_lower = 'old@ok.example'")
    out = run(pg, Verifier())
    assert out["flagged"] == 1 and status(pg, "old@ok.example") == "STALE_REVERIFY_REQUIRED"
    assert status(pg, "young@ok.example") == "NEW"


def test_stale_untouched_for_ninety_days_is_expired(pg):
    stale(pg, "ancient@ok.example", when=None)
    pg.execute("UPDATE leads SET verified_at = now() - interval '91 days'")
    stale(pg, "recent@ok.example", when=None)
    pg.execute("UPDATE leads SET verified_at = now() - interval '40 days' WHERE email_lower = 'recent@ok.example'")
    out = run(pg, Verifier())
    assert out["expired"] == 1
    assert status(pg, "ancient@ok.example") == "EXPIRED_STALE"
    assert status(pg, "recent@ok.example") == "STALE_REVERIFY_REQUIRED"


def test_cooldown_holds_for_ninety_days_then_needs_reverify(pg):
    add_lead(pg, "cool@ok.example", status="EXHAUSTED_COOLDOWN")
    add_lead(pg, "done@ok.example", status="EXHAUSTED_COOLDOWN")
    pg.execute("UPDATE leads SET updated_at = now() - interval '89 days' WHERE email_lower = 'cool@ok.example'")
    pg.execute("UPDATE leads SET updated_at = now() - interval '91 days' WHERE email_lower = 'done@ok.example'")
    out = run(pg, Verifier())
    assert out["released"] == 1
    assert status(pg, "cool@ok.example") == "EXHAUSTED_COOLDOWN"
    assert status(pg, "done@ok.example") == "STALE_REVERIFY_REQUIRED"      # never straight back to NEW


def test_no_db_session_is_open_during_dns_or_api_calls(pg):
    stale(pg, "a@ok.example")
    tracker = Tracker(pg)

    def verifier(email, key):
        assert tracker.open == 0
        return "valid"

    rv.run_reverify(tracker, "agency_self", verifier, ENV, resolver=RES, now=NOW)
    assert tracker.opened == 2 and tracker.open == 0
