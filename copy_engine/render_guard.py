"""L6 Render Guard (L6, CQ3, IP3, MA5). One job: block any email that is not clean. Runs LAST.

check() returns a list of reason codes; an empty list means the email may go out. Any code
routes the message to COPY_ERROR. Codes never contain email text (zero PII).
"""
import re

from copy_engine.followups import BRAND_DOMAIN

MIN_WORDS, MAX_WORDS = 40, 85
FIRST_MIN, FIRST_MAX = 50, 75          # CQ6: Email 1 is 50-75 words
SPAM_WORDS = (
    "act now", "limited time", "click here", "buy now", "order now", "guarantee", "guaranteed",
    "risk free", "risk-free", "no obligation", "winner", "congratulations", "cash", "earn money",
    "make money", "extra income", "double your", "100%", "urgent", "exclusive deal",
    "special promotion", "once in a lifetime", "dear friend", "lowest price", "best price",
    "cheap", "discount", "bargain", "credit card", "no credit check", "apply now", "call now",
    "do not delete", "not spam", "increase sales", "increase traffic", "viagra", "lottery",
    "prize", "miracle", "amazing", "incredible", "unbeatable", "instant", "no fees", "no cost",
    "web traffic", "visit our website", "order today", "while supplies last", "save big",
    "clearance", "hurry", "expires", "what are you waiting for", "you have been selected",
    "bonus", "giveaway", "fantastic", "lowest rate",
    "free", "for free", "free of charge", "quick question", "reply with stop", "reply stop",
    "just reply stop", "reply with the word stop", "100% free",
)
_SPAM_RE = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in SPAM_WORDS) + r")(?!\w)", re.I)
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⭐⭕️‍]")
_HTML = re.compile(r"<\s*/?\s*[a-z!][^>]*>", re.I)
_LINK = re.compile(r"https?://|www\.|\bcid:|!\[|\[[^\]]*\]\(", re.I)
_DOMAIN = re.compile(r"\b[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|io|in|co|uk|ai|app|dev|biz|info)\b", re.I)
_PLACEHOLDER = re.compile(r"[{}]|%[a-z_]+%|\b(?-i:None)\b|\b(?:N/A|null|undefined)\b", re.I)
_GREETING = re.compile(r"^Hi (?:there|[A-Z][\w'’-]+(?: [\w'’&-]+)* team|[A-Z][\w'’-]+),$")
_GENERIC_OPENER = re.compile(
    r"\b(?:hope you|my name is|i wanted to|i am reaching out|i'm reaching out|i came across)\b", re.I)
_TECH_PAREN = re.compile(r"\([^)]*(?:gtm|pixel|capi|source|tag|=|>|<|\bmay\b)[^)]*\)", re.I)
_FAKE_RE = re.compile(r"^\s*(?:re|fwd?)\s*:", re.I)


def _domains_ok(text, touch):
    found = [d.lower() for d in _DOMAIN.findall(text)]
    if touch == 2:
        found = [d for d in found if d != BRAND_DOMAIN]
    return not found


def check(subject, body, footer, touch):
    """Reason codes for everything wrong with this email (empty list = clean)."""
    problems = []
    full = f"{subject}\n{body}\n{footer}"
    if _PLACEHOLDER.search(full):
        problems.append("LEFTOVER_PLACEHOLDER")
    first_line = str(body).strip().split("\n", 1)[0].strip()
    if not _GREETING.match(first_line) or str(body).strip().startswith("Hi ,"):
        problems.append("BLANK_OR_BAD_NAME")
    if _HTML.search(full) or _LINK.search(full):
        problems.append("LINK_OR_HTML")
    if not _domains_ok(full, touch):
        problems.append("LINK_OR_HTML" if touch == 1 else "DOMAIN_NOT_ALLOWED")
    if _SPAM_RE.search(full):
        problems.append("SPAM_WORD")
    if _EMOJI.search(full):
        problems.append("EMOJI")
    if "!" in full:
        problems.append("EXCLAMATION")
    if touch == 1 and _FAKE_RE.match(str(subject)):
        problems.append("FAKE_RE_ON_EMAIL_1")
    if touch > 1 and not str(subject).startswith("Re: "):
        problems.append("FOLLOWUP_SUBJECT_NOT_RE")
    if not str(subject).strip():
        problems.append("EMPTY_SUBJECT")
    words = len(str(body).split())
    low, high = (FIRST_MIN, FIRST_MAX) if touch == 1 else (MIN_WORDS, MAX_WORDS)
    if not low <= words <= high:
        problems.append("WORD_COUNT")
    if _TECH_PAREN.search(full):
        problems.append("RAW_TECH_PARENTHETICAL")
    if touch == 1 and _GENERIC_OPENER.search(" ".join(str(body).split()[2:16])):
        problems.append("F1_GENERIC_OPENER")
    return sorted(set(problems))
