"""Stage 1 of the copy pipeline (CQ1, CQ2, MA5). One job: turn scraped lead fields into safe text.

Runs BEFORE spintax so a stray { } or | in a scraped field can never become spintax or leak
into the email. Output fields are plain strings (or None) that templates can substitute.
"""
import re

TITLE_WORDS = {"dr", "mr", "mrs", "ms", "miss", "prof", "sir", "ceo", "cto", "cfo", "coo", "cmo",
               "founder", "cofounder", "co-founder", "md", "president", "director"}
NON_HUMAN = {"team", "info", "admin", "sales", "support", "founders", "hello", "contact", "office",
             "marketing", "hr", "careers", "mail", "enquiries", "inquiries", "service", "help"}
_TLD = r"(?:com|net|org|io|in|co|uk|ai|app|dev|biz|info)"
_DOMAIN_RE = re.compile(rf"\b[\w-]+\.{_TLD}\b", re.I)
_FLAGS_RE = re.compile(r"\[([^\]]*=[^\]]*)\]")
_COMPANY_SUFFIX = re.compile(r"\b(?:pvt|ltd|llc|inc|limited|private|corp|co)\b\.?", re.I)


def clean_text(value, limit=200):
    """Strip { } | and control characters, collapse spaces."""
    text = re.sub(r"[{}|\x00-\x1f]", " ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()[:limit]


def first_name(full_name):
    """A human first name, or None for titles-only, role mailboxes and team names."""
    words = [w for w in clean_text(full_name, 80).replace(",", " ").split() if w]
    words = [w for w in words if w.strip(".").lower() not in TITLE_WORDS]
    if not words:
        return None
    name = re.sub(r"[^A-Za-z'À-ɏ-]", "", words[0])
    if len(name) < 2 or name.lower() in NON_HUMAN or any(w.lower().strip(".") in NON_HUMAN for w in words):
        return None
    return name.capitalize() if name.isupper() or name.islower() else name


def clean_company(company):
    text = _COMPANY_SUFFIX.sub("", _DOMAIN_RE.sub(" ", clean_text(company, 80)))
    text = re.sub(r"\s+", " ", text).strip(" ,.-")
    if text.isupper() and len(text) > 3:
        text = text.title()
    return text or None


def greeting(name, company):
    """CQ1: 'Hi Jane,' else 'Hi Acme team,' else 'Hi there,'."""
    if name:
        return f"Hi {name},"
    return f"Hi {company} team," if company else "Hi there,"


def split_facts(audit_fact):
    """(plain text, {flag: value}) from 'text [MetaPixel=Y|CAPI=N|SpeedMs=2100]'."""
    raw = str(audit_fact or "")
    flags = {}
    for chunk in _FLAGS_RE.findall(raw):
        for part in chunk.split("|"):
            key, _, value = part.partition("=")
            flags[key.strip()] = value.strip()
    return clean_text(_FLAGS_RE.sub(" ", raw), 160), flags


_PAREN = re.compile(r"\([^)]*\)")


def translate_fact(who, text):
    """CQ2: (kind, natural English) from audit-tool wording. Never passes raw tool strings or parentheticals."""
    low = text.lower()
    if "gtm" in low or "tag manager" in low:
        return "tracking", f"{{I noticed|I spotted}} {who}'s site loads GTM without a confirmed browser-to-server Meta CAPI setup"
    if "pixel" in low:
        return "tracking", f"{{I noticed|I spotted}} {who}'s site shows no confirmed Meta Pixel in the page source"
    if "capi" in low:
        return "tracking", f"{{I noticed|I spotted}} {who}'s site has no confirmed server-side Meta CAPI setup"
    return "fact", re.sub(r"\s+", " ", _PAREN.sub(" ", text)).strip(" -,;")


def humanize(company, fact_text, flags, evidence=""):
    """CQ2: [(kind, natural-English sentence)], strongest first. Never raw 'Key=Value' text."""
    who = company or "your company"
    seen = []
    speed = flags.get("SpeedMs", "")
    if speed.isdigit() and int(speed) >= 1800:
        seen.append(("speed", f"{who}'s site takes about {int(speed) / 1000:.1f} seconds to load"))
    if flags.get("MetaPixel") == "Y" and flags.get("CAPI") == "N":
        seen.append(("tracking", f"{who} runs a Meta Pixel but has no server-side (CAPI) tracking"))
    elif flags.get("MetaPixel") == "N":
        seen.append(("tracking", f"{who} has no Meta Pixel installed on the site"))
    if fact_text:
        kind, fact = translate_fact(who, fact_text)
        if fact.rstrip(". "):
            seen.append((kind, fact.rstrip(". ")))
    if evidence:
        seen.append(("evidence", f"{who} posted: {' '.join(evidence.split()[:12]).rstrip('. ')}"))
    return seen


def sanitize_lead(lead):
    """The only lead fields the templates may use, all cleaned (MA5 stage 1)."""
    company = clean_company(lead.get("company_name"))
    fact_text, flags = split_facts(lead.get("audit_fact"))
    return {
        "first_name": first_name(lead.get("full_name")), "company": company,
        "greeting": greeting(first_name(lead.get("full_name")), company),
        "observations": humanize(company, fact_text, flags, clean_text(lead.get("evidence_snippet"), 160)),
        "flags": flags,
        "signal": clean_text(lead.get("signal_category"), 60).lower(),
        "industry": clean_text(lead.get("industry_tag"), 60).lower(),
        "evidence": clean_text(lead.get("evidence_snippet"), 160),
        "country": str(lead.get("country_iso2") or "").upper(),
        "score": int(lead.get("lead_score") or 0)}
