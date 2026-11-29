import pytest

from inbox.classifier import classify


@pytest.mark.parametrize("text,intent", [
    ("Please unsubscribe me", "OPT_OUT"), ("Remove me from your list.", "OPT_OUT"),
    ("Not interested, thanks", "OPT_OUT"), ("STOP", "OPT_OUT"), ("Do not contact me again", "OPT_OUT"),
    ("Please delete my data", "OPT_OUT"), ("No thanks", "OPT_OUT"),
    ("Sounds good, let's talk Thursday", "POSITIVE"), ("Yes, I'm interested", "POSITIVE"),
    ("Happy to chat, send me details", "POSITIVE"), ("Book a call next week", "POSITIVE"),
    ("How much does this cost?", "QUESTION"), ("What do you actually do?", "QUESTION"),
    ("Do you work with Shopify stores", "QUESTION"),
    ("ok", "UNCERTAIN"), ("hmm", "UNCERTAIN"), ("", "UNCERTAIN"), (None, "UNCERTAIN"), ("Received.", "UNCERTAIN"),
])
def test_intent_classes(text, intent):
    assert classify(text) == intent


def test_opt_out_beats_positive_words():
    assert classify("Interested? No. Please remove me.") == "OPT_OUT"


def test_not_interested_is_not_mistaken_for_interested():
    assert classify("We are not interested right now") == "OPT_OUT"
