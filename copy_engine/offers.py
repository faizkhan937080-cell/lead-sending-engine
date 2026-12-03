"""IP4 + CQ9: one signal = one micro-offer, and honest proof. One job: the offer and proof text.

Proof is read ONLY from config/case_studies.json (owner-verified entries). With no verified
entry for the lead's industry we use the plain 'public info only' line: no invented results.
"""
import json
import os
import random
import re
from pathlib import Path

from copy_engine.sanitizer import clean_text

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config" / "case_studies.json"
OFFERS = {
    "speed": ("a short list of the three fixes that would speed it up", "page speed"),
    "tracking": ("a short checklist to close the tracking gap", "tracking"),
    "hiring": ("a one-page plan to keep enquiries flowing while you hire", "lead capture"),
    "funding": ("a one-page plan to turn new funding into qualified enquiries", "lead capture"),
    "default": ("a one-page markup of what I would fix first", "the first-visit experience"),
}
FREE_AUDIT = ("{It is based only on what is public on your site|"
              "It only uses what is publicly visible on your site}, so there is nothing to set up.")
_TRACK = re.compile(r"\b(?:pixel|gtm|capi|tracking|analytics|tag manager)\b", re.I)
_HIRE = re.compile(r"\b(?:hiring|hires?|job|jobs|recruit\w*)\b", re.I)
_FUND = re.compile(r"\b(?:funding|raised|series [a-d])\b", re.I)


def pick_observation(clean):
    """(kind, sentence, offer key). IP4: the key comes from the observation sentence ONLY, so a
    Pixel/GTM signal can never get a hiring pitch because the lead's category says 'hiring'."""
    for kind, sentence in clean["observations"]:
        if kind in ("speed", "tracking"):
            return kind, sentence, kind
        key = "tracking" if _TRACK.search(sentence) else "hiring" if _HIRE.search(sentence) else \
              "funding" if _FUND.search(sentence) else "default"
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
    """Spintax text for the proof sentence: a verified peer result, else the plain line."""
    rows = [r for r in (studies or {}).get(industry, []) if isinstance(r, dict)
            and r.get("verified") is True and r.get("peer") and r.get("result")]
    if not rows:
        return FREE_AUDIT
    row = rng.choice(rows)
    return f"We helped {clean_text(row['peer'], 80)} {clean_text(row['result'], 100)}."
