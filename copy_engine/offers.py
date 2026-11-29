"""IP4 + CQ9: one signal = one micro-offer, and honest proof. One job: the offer and proof text.

Proof is read ONLY from config/case_studies.json (owner-verified entries). With no verified
entry for the lead's industry we use the free 1-screenshot audit line: no invented results.
"""
import json
import os
import random
from pathlib import Path

from copy_engine.sanitizer import clean_text

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config" / "case_studies.json"
OFFERS = {
    "speed": ("a one-page list of the three fixes that would speed it up", "page speed"),
    "tracking": ("a short checklist to close the tracking gap", "tracking"),
    "hiring": ("a one-page plan to keep enquiries flowing while you hire", "lead capture"),
    "funding": ("a one-page plan to turn new funding into qualified enquiries", "lead capture"),
    "default": ("a one-page markup of what I would fix first", "the first-visit experience"),
}
FREE_AUDIT = ("{No pitch|No strings}: {send me|share} one screenshot of your {analytics|ad account|"
              "homepage} and I will mark up what I would fix, {free of charge|for free}.")


def pick_observation(clean):
    """(kind, sentence, offer key) for the strongest observation; a safe fallback if none."""
    for kind, sentence in clean["observations"]:
        if kind in ("speed", "tracking"):
            return kind, sentence, kind
        text = f"{clean['signal']} {sentence}".lower()
        key = "hiring" if any(w in text for w in ("hiring", "job", "recruit")) else \
              "funding" if any(w in text for w in ("funding", "raised", "series")) else "default"
        return kind, sentence, key
    who = clean["company"] or "your company"
    topic = clean["industry"] or "your space"
    return "none", f"{who} came up while I was researching {topic}", "default"


def eligible_keys(clean):
    """Offer keys that honestly fit this lead's signal (IP4): its own key, plus the generic markup."""
    key = pick_observation(clean)[2]
    return (key,) if key == "default" else (key, "default")


def offer_text(key):
    return OFFERS.get(key, OFFERS["default"])


def load_case_studies(env=None):
    env = os.environ if env is None else env
    path = Path(env.get("CASE_STUDIES_PATH") or DEFAULT_PATH)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def proof_line(industry, studies, rng):
    """Spintax text for the proof sentence: a verified peer result, else the free audit."""
    rows = [r for r in (studies or {}).get(industry, []) if isinstance(r, dict)
            and r.get("verified") is True and r.get("peer") and r.get("result")]
    if not rows:
        return FREE_AUDIT
    row = rng.choice(rows)
    return f"We helped {clean_text(row['peer'], 80)} {clean_text(row['result'], 100)}."
