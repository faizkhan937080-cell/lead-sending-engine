import re

import pytest

from copy_engine.mime_builder import ThreadingError, build_message, new_message_id, sender_domain

ARGS = ("faiz@gmail.com", "Faiz Khan", "jane@acme.example")


def test_email_1_is_pure_text_plain_with_aligned_message_id():
    mid = new_message_id("faiz@gmail.com")
    assert re.fullmatch(r"<[0-9a-f]{32}@gmail\.com>", mid) and new_message_id("a@b.example") != mid
    msg = build_message(*ARGS, "quick question", "Hi Jane,\n\nHello.\n\nBest,\nFaiz", mid)
    assert msg.get_content_type() == "text/plain" and not msg.is_multipart()
    assert msg["Message-ID"] == mid and msg["In-Reply-To"] is None and msg["References"] is None
    assert msg["From"] == "Faiz Khan <faiz@gmail.com>" and msg["To"] == "jane@acme.example"


def test_no_x_mailer_no_list_unsubscribe_no_runner_hostname():
    msg = build_message(*ARGS, "quick question", "Hi Jane,\n\nHello.", new_message_id("faiz@gmail.com"))
    raw = msg.as_string().lower()
    for header in ("x-mailer", "list-unsubscribe", "user-agent", "x-originating-ip"):
        assert header not in raw
    for leak in ("azure", "github", "runner", "vsts", "localhost"):
        assert leak not in raw
    assert msg["Date"] is not None


def test_followup_threads_with_exact_subject_in_reply_to_and_references():
    m1, m2 = new_message_id("faiz@gmail.com"), new_message_id("faiz@gmail.com")
    msg = build_message(*ARGS, "Re: quick question", "body", new_message_id("faiz@gmail.com"),
                        first_subject="quick question", parent_ids=[m1])
    assert msg["Subject"] == "Re: quick question" and msg["In-Reply-To"] == m1 and msg["References"] == m1
    third = build_message(*ARGS, "Re: quick question", "body", new_message_id("faiz@gmail.com"),
                          first_subject="quick question", parent_ids=[m1, m2])
    assert third["In-Reply-To"] == m2 and third["References"] == f"{m1} {m2}"


@pytest.mark.parametrize("subject,first,parents", [
    ("quick question", "quick question", ["<a@b>"]),               # follow-up without Re:
    ("Re: other", "quick question", ["<a@b>"]),                    # not the exact Email 1 subject
    ("Re: Quick question", "quick question", ["<a@b>"]),           # case matters
    ("Re: quick question", None, ["<a@b>"]), ("Re: quick question", "quick question", []),
])
def test_bad_threading_is_refused(subject, first, parents):
    with pytest.raises(ThreadingError):
        build_message(*ARGS, subject, "body", "<x@gmail.com>", first_subject=first, parent_ids=parents)


@pytest.mark.parametrize("subject", ["Re: hi", "re: hi", "Fwd: hi"])
def test_email_1_cannot_pretend_to_be_a_reply(subject):
    with pytest.raises(ThreadingError):
        build_message(*ARGS, subject, "body", "<x@gmail.com>")


def test_extra_headers_and_domain_helper():
    msg = build_message(*ARGS, "s", "b", "<x@gmail.com>", extra_headers={"X-Warmup-Token": "abc"})
    assert msg["X-Warmup-Token"] == "abc" and sender_domain("A@Mail.Example.COM ") == "mail.example.com"
