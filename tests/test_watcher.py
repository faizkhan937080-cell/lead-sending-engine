from inbox import imap_watcher
from ops import event_bus
from tests import sender_kit
from tests.helpers import Tracker, add_lead, add_sender
from tests.imap_fake import FakeImap
from tests.inbox_kit import NOW, sent, one
from tests.mail_kit import dsn, quoted_reply, raw

KEY = sender_kit.KEY


def setup(pg, n=1):
    sid = add_sender(pg, "faiz@gmail.example", key=KEY, daily_limit=15, auto_saves_sent=True)
    for i in range(1, n + 1):
        lid = add_lead(pg, f"p{i}@co{i}.example", full_name=f"Person Number{i}", company_name=f"Zeta Corp{i}",
                       company_domain=f"co{i}.example", status="CONTACTED", sequence_step=1, sticky_sender_id=sid)
        sent(pg, sid, lid, 1, f"<o{i}@gmail.example>", "Quick question")
    return sid


def watch(pg, sid, imap, alerts=None, **kw):
    log = [] if alerts is None else alerts
    out = imap_watcher.watch_sender(Tracker(pg), sid,
                                    imap_factory=imap, now_fn=lambda: NOW, key=KEY,
                                    notifier=lambda t, m, p, env=None, **kw: log.append((t, m, p)), **kw)
    return out, log


def reply(frm="p1@co1.example", body="Yes, sounds good.", **h):
    return raw(frm, "faiz@gmail.example", "Re: Quick question", body, In_Reply_To="<o1@gmail.example>",
               Message_ID=f"<r{abs(hash(body)) % 10**8}@co1.example>", **h)


def test_r4_only_new_uids_are_fetched_and_the_watermark_moves(pg):
    sid = setup(pg)
    imap = FakeImap({"INBOX": [(1, reply(body="Yes please."), ())], "[Gmail]/Drafts": []})
    out, _ = watch(pg, sid, imap)
    assert out == {"POSITIVE": 1} and one(pg, "SELECT last_seen_uid FROM sender_accounts") == 1
    imap.fetches.clear()
    imap.add("INBOX", 2, reply(body="Also, what is the cost?"))
    out, _ = watch(pg, sid, imap)
    assert out == {"QUESTION": 1}
    assert {u for _, u, _ in imap.fetches} == {2}                      # uid 1 is never fetched again
    assert one(pg, "SELECT last_seen_uid FROM sender_accounts") == 2


def test_r4_headers_come_first_and_the_body_fetch_is_capped_at_20kb(pg):
    sid = setup(pg)
    imap = FakeImap({"INBOX": [(1, reply(body="Yes. " + "x" * 50000), ())], "[Gmail]/Drafts": []})
    watch(pg, sid, imap)
    kinds = [k for _, _, k in imap.fetches]
    assert kinds[:2] == ["HEADER", "BODY"] and set(imap.max_body) == {20480}


def test_cheap_skip_never_downloads_the_body_of_our_own_or_bulk_mail(pg):
    sid = setup(pg)
    imap = FakeImap({"INBOX": [(1, raw("faiz@gmail.example", "x@y.example", "mine", "hi"), ()),
                               (2, raw("news@brand.example", "faiz@gmail.example", "Sale", "hi", List_Unsubscribe="<x>"), ())],
                     "[Gmail]/Drafts": []})
    out, _ = watch(pg, sid, imap)
    assert out == {} and {k for _, _, k in imap.fetches} == {"HEADER"}


def test_os2_hard_bounce_in_the_inbox_is_processed_first_class(pg):
    sid = setup(pg)
    imap = FakeImap({"INBOX": [(1, dsn(original_id="<o1@gmail.example>"), ())], "[Gmail]/Drafts": []})
    assert watch(pg, sid, imap)[0] == {"BOUNCE_HARD": 1}
    assert one(pg, "SELECT count(*) FROM suppression_list WHERE suppression_tier = 'GLOBAL'") == 1


def test_os3_archived_reply_is_recovered_from_all_mail_and_never_double_counted(pg):
    sid = setup(pg)
    body = reply(body="Yes, let's talk.")
    imap = FakeImap({"INBOX": [(1, body, ())], "[Gmail]/All Mail": [(7, body, ())], "[Gmail]/Drafts": []})
    out, _ = watch(pg, sid, imap)
    assert out == {"POSITIVE": 1, "DUPLICATE": 1}
    assert one(pg, "SELECT count(*) FROM approval_queue") == 1
    imap.add("[Gmail]/All Mail", 9, reply(body="Skipped my inbox filter, but yes."))      # only in All Mail
    assert watch(pg, sid, imap)[0] == {"POSITIVE": 1}


def test_os3_spam_folder_checked_once_a_day_for_contacted_senders_only(pg):
    sid = setup(pg)
    spam = [(1, reply(body="Interested!"), ()), (2, raw("stranger@pills.example", "faiz@gmail.example", "Buy", "cheap"), ())]
    imap = FakeImap({"INBOX": [], "[Gmail]/Spam": spam, "[Gmail]/Drafts": []})
    out, _ = watch(pg, sid, imap)
    assert out == {"POSITIVE": 1}                                          # the stranger was never even downloaded
    assert all(u == 1 or k == "HEADER" for f, u, k in imap.fetches if f == "[Gmail]/Spam")
    imap.add("[Gmail]/Spam", 3, reply(body="Another yes, sure."))
    assert watch(pg, sid, imap)[0] == {}                                   # same UTC day: not looked at again
    assert one(pg, "SELECT last_spam_check_utc_date FROM sender_accounts") == NOW.date()


def test_b2_draft_is_appended_to_gmail_drafts_with_two_slots_and_the_uid_is_saved(pg):
    sid = setup(pg)
    imap = FakeImap({"INBOX": [(1, reply(), ())], "[Gmail]/Drafts": []})
    watch(pg, sid, imap)
    folder, flags, rawdraft = imap.appended[0]
    assert folder == "[Gmail]/Drafts" and "Draft" in flags
    text = rawdraft.decode()
    assert "Wednesday 11 March, 11:00 AM EDT" in text and "Thursday 12 March, 03:00 PM EDT" in text
    assert "In-Reply-To: <r" in text and "Subject: Re: Re" not in text
    assert one(pg, "SELECT gmail_draft_uid FROM approval_queue") == "101"


def test_b2_alerts_are_priority_5_and_carry_no_address_or_reply_text(pg):
    sid = setup(pg)
    imap = FakeImap({"INBOX": [(1, reply(), ())], "[Gmail]/Drafts": []})
    _, alerts = watch(pg, sid, imap)
    assert alerts and all(p == 5 for _, _, p in alerts)
    blob = " ".join(t + m for t, m, _ in alerts)
    assert "@" not in blob and "sounds good" not in blob and "Reply within 30 min" in blob   # PR #27: lead name / company allowed


def test_each_message_is_processed_once_even_if_the_watermark_is_lost(pg):
    sid = setup(pg)
    imap = FakeImap({"INBOX": [(1, reply(), ())], "[Gmail]/Drafts": []})
    watch(pg, sid, imap)
    pg.execute("UPDATE sender_accounts SET folder_uids = '{}'::jsonb")
    assert watch(pg, sid, imap)[0] == {"DUPLICATE": 1} and one(pg, "SELECT count(*) FROM approval_queue") == 1


def test_uidvalidity_change_resets_the_watermark_safely(pg):
    sid = setup(pg)
    imap = FakeImap({"INBOX": [(1, reply(), ())], "[Gmail]/Drafts": []})
    watch(pg, sid, imap)
    imap.validity = 2
    imap.fetches.clear()
    assert watch(pg, sid, imap)[0] == {"DUPLICATE": 1}


def test_quoted_footer_in_a_real_reply_is_not_an_opt_out_end_to_end(pg):
    sid = setup(pg)
    body = reply(body=quoted_reply("Yes, call me.", "Hi\n\nTo stop receiving emails, reply stop."))
    imap = FakeImap({"INBOX": [(1, body, ())], "[Gmail]/Drafts": []})
    assert watch(pg, sid, imap)[0] == {"POSITIVE": 1}
