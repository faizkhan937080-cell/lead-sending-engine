"""PR #21: warm-up emails differ from each other and use the peer's name."""
import random
import re

from engine import warmup_text as wt
from engine.warmup import build_warm_message

A = {"email": "a@gmail.com", "display_name": "Tanu Sharma"}
B = {"email": "b@gmail.com", "display_name": "joni"}
BAD = re.compile(r"\bfree\b|%|\{|\}|\||https?://|!", re.I)


def test_one_hundred_sends_are_almost_all_different_and_clean():
    rng, used, seen = random.Random(1), set(), set()
    for _ in range(100):
        subject, body = wt.compose(rng, A["display_name"], B["display_name"], used)
        assert not BAD.search(subject + body) and body.startswith(("Hi", "Hello", "Hey", "Joni", "Good")), body
        assert "Joni" in body.split("\n")[0] and body.rstrip().endswith("Tanu")
        seen.add(body)
    assert len(seen) == 100                      # `used` rejects any exact repeat
    assert len({s for s, _ in used}) >= 15       # many different subjects


def test_without_names_greeting_is_still_natural():
    _, body = wt.compose(random.Random(2), "", "")
    assert "there" in body.split("\n")[0]


def test_build_warm_message_carries_token_and_personal_text():
    msg = build_warm_message(A, B, random.Random(3), {"WARMUP_HMAC_KEY": "k" * 32}, set())
    assert msg["X-Warmup-Token"] and msg["To"] == "b@gmail.com"
    assert "Joni" in msg.get_content().split("\n")[0]
