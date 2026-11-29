import pytest

from adapters import reverify_client as rc
from ops import health_digest
from tests.helpers import FakeResolver, add_lead, add_sender
from tests.test_adapters_ops import URL, Opener


def test_reverify_runs_end_to_end_with_the_adapter(pg):
    from datetime import datetime, timedelta, timezone
    from sync import reverify
    from tests.helpers import Tracker
    now = datetime(2026, 3, 10, tzinfo=timezone.utc)
    add_lead(pg, "a@good.example", status="STALE_REVERIFY_REQUIRED", next_send_at_utc=now + timedelta(days=1))
    out = reverify.run_reverify(Tracker(pg), "agency_self", rc.HttpVerifier(URL, opener=Opener({"status": "valid"})),
                                {"REVERIFY_API_KEY": "k"}, resolver=FakeResolver({"good.example": ["m."]}), now=now)
    assert out["valid"] == 1


def test_health_digest_counts_only_no_pii(pg):
    sid = add_sender(pg, "faiz@gmail.com")
    add_sender(pg, "paused@gmail.com", status="AUTH_PAUSED")
    lead = add_lead(pg, "secret.person@x.example")
    pg.execute("INSERT INTO outreach_messages (lead_id, sender_id, status, counted_utc_date) "
               "VALUES (%s, %s, 'SENT', (now() AT TIME ZONE 'utc')::date)", (lead, sid))
    digest = health_digest.build_digest(pg)
    assert digest == {"sent_today": 1, "bounced_today": 0, "senders_active": 1, "senders_paused": 1,
                      "copy_errors": 0, "sending_on": False}
    text = health_digest.digest_text(digest)
    assert "Sending OFF" in text and "@" not in text and "secret" not in text


def test_heartbeat_main_pushes_and_failure_raises_urgent_alert(pg):
    from tests.helpers import Tracker
    pushed = []
    code = health_digest.main({"NTFY_TOPIC": "a" * 24}, Tracker(pg), lambda t, m, env=None: pushed.append((t, m)) or True)
    assert code == 0 and pushed[0][0] == "Daily heartbeat" and "Alive" in pushed[0][1]

    def broken():
        raise RuntimeError("db down")

    assert health_digest.main({}, broken, lambda *a, **k: True) == 1
