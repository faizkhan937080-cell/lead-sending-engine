"""SMTP send + result handling (G4, MA3, E5). One job: send one message and record the outcome."""
from copy_engine import schedule, subseq
from engine import outbox
from senders import auth_adapter, sender_state


def smtp_send(sender, password, msg, smtp_factory, to_addrs=None):
    """(outcome, error). outcome is 'sent', a classify() kind, or 'NOT_SENT_<kind>' if login failed."""
    try:
        server = auth_adapter.connect_smtp(sender["email"], sender["provider"], password, smtp_factory)
    except Exception as exc:
        return "NOT_SENT_" + auth_adapter.classify(exc), exc
    try:
        server.send_message(msg, to_addrs=to_addrs) if to_addrs else server.send_message(msg)
        return "sent", None
    except Exception as exc:
        return auth_adapter.classify(exc), exc
    finally:
        try:
            server.quit()
        except Exception:
            pass


def record(conn, outcome, sender, lead, row_id, touch, now, rng, counts, env=None, notifier=None):
    """Save the result. Returns a stop reason when this mailbox must stop, else None."""
    if outcome == "sent":
        outbox.mark_sent(conn, row_id, now)
        if subseq.active(lead):                       # SD12: its own cadence, the main sequence is untouched
            outbox.advance_subsequence(conn, lead["id"], subseq.next_due(lead, now))
            counts["sent"] += 1
            return None
        first = now if touch == 1 else outbox.thread_info(conn, sender["tenant_id"], lead["id"])[2]
        outbox.advance_lead(conn, lead["id"], touch, sender["id"],
                            schedule.next_send_at(first, touch + 1, lead["lead_score"], rng))
        counts["sent"] += 1
        return None
    kind = outcome.removeprefix("NOT_SENT_")
    if outcome.startswith("NOT_SENT_") or kind in ("AUTH", "THROTTLE"):
        outbox.release(conn, row_id)                    # it provably never left
        sender_state.bump_count(conn, sender["id"], -1)
    if kind == "AUTH":
        extra = {"notifier": notifier} if notifier else {}
        sender_state.pause_auth(conn, sender["id"], env, **extra)
        return "auth_paused"
    if kind == "THROTTLE":
        sender_state.cool_down(conn, sender["id"], now)
        return "throttled"
    if kind == "RECIPIENT":
        outbox.mark_bounced(conn, row_id, lead["id"])
        counts["recipient_refused"] += 1
        return None
    counts["ambiguous"] += 1                            # maybe delivered: keep the lock, never resend
    return "transient_error"
