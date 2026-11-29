import pytest

from inbox import classifier
from inbox.reply_text import parse_reply
from tests.mail_kit import FOOTER, quoted_reply


def test_os1_quoted_footer_never_reaches_the_visible_reply():
    visible = parse_reply(quoted_reply("Sounds good, send it over."))
    assert visible == "Sounds good, send it over."
    assert "stop receiving" not in visible.lower()


def test_os1_quoted_optout_sentence_does_not_cause_false_opt_out():
    body = quoted_reply("Yes please, let's talk Thursday.", f"Hi,\n\n{FOOTER}\nUnsubscribe any time.")
    assert classifier.classify(parse_reply(body)) == "POSITIVE"
    assert classifier.classify(body) == "OPT_OUT"            # proves the full text WOULD have misfired


@pytest.mark.parametrize("body,expected", [
    ("Thanks!\n\n-----Original Message-----\nFrom: x\nSent: Monday\nSubject: Hi\n\nold text", "Thanks!"),
    ("Okay.\n\nFrom: Faiz <f@gmail.example>\nSent: Monday, March 9\nTo: me\nSubject: Re: Hi\n\nold", "Okay."),
    ("Count me in.\n-- \nJane Doe\nCMO", "Count me in."),
    ("Interested.\n\nSent from my iPhone", "Interested."),
    ("Yes.\n\nOn Tue, Mar 10, 2026 at 3:00 PM Faiz Khan <f@gmail.example>\nwrote:\n> hello\n> there", "Yes."),
    ("Sure.\n________________________________\nFrom: Faiz\nSent: x\nTo: y\nSubject: z", "Sure."),
    ("", ""), (None, ""),
])
def test_other_quote_styles_are_cut(body, expected):
    assert parse_reply(body) == expected


def test_bottom_posted_reply_keeps_the_text_after_the_quote():
    body = "On Tue, 10 Mar 2026, Faiz <f@gmail.example> wrote:\n> Are you free?\n> Soon?\n\nYes, Friday works.\n"
    assert parse_reply(body) == "Yes, Friday works."


def test_plain_quote_lines_are_dropped_inline():
    assert parse_reply("> old line\nreal answer\n> another") == "real answer"
