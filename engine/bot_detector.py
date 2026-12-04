"""Bot detector (PR #38, BOT1-BOT3). One job: a deterministic 0-100 bot_probability for ONE inbound email.

BOT1: reply SPEED is never an input. Nothing here sees a clock, so a human who answers in 5 seconds scores 0.
The score comes only from headers (RFC 3834 and helpdesk/CRM markers) and the full body text:
  technical points: header proofs.  body points: out-of-office, ticket acknowledgement, challenge, job change.
BOT3: 95-100 only with hard technical proof AND body confirmation, or the RFC pair Auto-Submitted + null Return-Path.
Anything else is capped at 94, so a possible bot stays in the human inbox. Evidence holds header names and generic
proof labels only, never an address or a sentence.
"""
import hashlib
import re

from inbox import ooo

CONFIRMED, POSSIBLE = 95, 50
HELPDESK = ("x-zendesk-ticket", "x-freshdesk", "x-hubspot-mid", "x-intercom", "x-jira", "x-salesforce")
_SENDER = re.compile(r"^(auto-?reply|autoresponder|no-?reply|do-?not-?reply|mailer-daemon|postmaster)\b", re.I)
BODY = {   # type -> [(proof label, pattern)]
    "BOT_OOO": [("out of office", r"out of (the )?office"), ("automatic reply", r"automatic reply|auto-?reply"),
                ("away/leave notice", r"on (annual )?leave|on vacation|i am away|currently away|away from (my )?(desk|email)"),
                ("return date", r"(will )?(be )?(back|return(ing)?)\b.{0,25}(on|in|by|after|until)\b")],
    "BOT_TICKET_ACK": [("ticket number", r"ticket\s*(#|no\.?|number|id)\s*\w+|case\s*(#|no\.?|number|id)\s*\w+"),
                       ("request received", r"(your )?(request|message|inquiry|enquiry) has been (received|logged|created)"),
                       ("support will respond", r"(our )?(support )?team will (get back|respond|reply)")],
    "BOT_CHALLENGE": [("verify you are human", r"verify (that )?you(?:'re| are) (a )?human|confirm you(?:'re| are) not a (bot|robot)"),
                      ("challenge link", r"click (the )?(link|button) (below )?to (verify|confirm|deliver|release)"),
                      ("sender verification", r"sender verification|whitelist request|approve your (message|email)")],
    "BOT_JOB_CHANGE_REFERRAL": [("no longer with", r"no longer (with|works? (at|for)|employed)|has left the (company|organi[sz]ation)|i have left"),
                                ("please contact", r"please (contact|reach out to|direct)\b")],
}
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_NAME = re.compile(r"(?:contact|reach out to|email)\s+([A-Z][a-z]+(?: [A-Z][a-z]+)?)\s*(?:at|on|via|\(|<|:)?\s*<?[A-Za-z0-9._%+-]+@")


def header_proofs(inbound):
    """[(label, weight, shown value)] from technical headers only."""
    h, out = inbound.headers, []
    sub = h.get("auto-submitted", "no").strip().lower()
    if sub not in ("", "no"):
        out.append(("Auto-Submitted", 60, sub[:20]))
    if h.get("return-path", "").strip() == "<>":
        out.append(("Return-Path: <>", 40, "null"))
    if "x-auto-response-suppress" in h:
        out.append(("X-Auto-Response-Suppress", 30, "present"))
    for name in ("x-autoreply", "x-autorespond"):
        if name in h:
            out.append((name.upper().replace("X-AUTO", "X-Auto"), 40, "present"))
    prec = h.get("precedence", "").strip().lower()
    if prec in ("auto_reply", "bulk", "list"):
        out.append(("Precedence", 30, prec))
    out += [(k.title() if k != "x-hubspot-mid" else "X-HubSpot-MID", 45, "present") for k in HELPDESK if k in h]
    if "x-ms-exchange-inbox-rules-loop" in h:
        out.append(("X-MS-Exchange-Inbox-Rules-Loop", 40, "present"))
    if _SENDER.match(inbound.from_addr.split("@")[0]):
        out.append(("Automated sender name", 25, "pattern"))
    return out


def body_proofs(inbound):
    """(best type, [(type, proof label)]) from subject + full body. One job-change phrase alone is not enough."""
    text = f"{inbound.subject}\n{inbound.full_body or inbound.visible_reply}"[:20000]
    hits = [(t, label) for t, pats in BODY.items() for label, rx in pats if re.search(rx, text, re.I | re.S)]
    count = lambda t: sum(1 for x, _ in hits if x == t)
    if count("BOT_JOB_CHANGE_REFERRAL") < 2:
        hits = [h for h in hits if h[0] != "BOT_JOB_CHANGE_REFERRAL"]
    return (max(BODY, key=count) if hits else "NONE"), hits


def fingerprint(inbound):
    """Stable hash of the technical shape (automation headers + sender domain), the key the owner's feedback teaches."""
    parts = sorted(f"{lab}={val}" for lab, _, val in header_proofs(inbound)) + [inbound.from_addr.rsplit("@", 1)[-1]]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:20]


def referral_of(inbound):
    """{'email', 'name'} the sender points us to (first address in the body that is not theirs), or None."""
    body = inbound.full_body or inbound.visible_reply
    for m in _EMAIL.finditer(body):
        if m.group(0).lower() != inbound.from_addr.lower():
            name = _NAME.search(body)
            return {"email": m.group(0).lower(), "name": name.group(1) if name else ""}
    return None


def analyze(inbound, learned=None, today=None):
    """{probability, type, confirmed, evidence, fingerprint, return_date}. learned = 'BOT' | 'HUMAN' | None (owner feedback)."""
    fp = fingerprint(inbound)
    if learned == "HUMAN":
        return {"probability": 0, "type": "NONE", "confirmed": False, "fingerprint": fp, "return_date": None,
                "evidence": {"headers": [], "body": [], "rule": "OWNER_MARKED_HUMAN"}}
    heads, (kind, hits) = header_proofs(inbound), body_proofs(inbound)
    tech = sum(w for _, w, _ in heads) + (60 if learned == "BOT" else 0)
    body = 35 if hits else 0
    labels = {l for l, _, _ in heads}
    rfc = {"Auto-Submitted", "Return-Path: <>"} <= labels
    confirmed = rfc or (tech >= 60 and body >= 35 and tech + body >= CONFIRMED)
    prob = min(100, tech + body) if confirmed else min(94, tech + body)
    if confirmed and prob < CONFIRMED:
        prob = CONFIRMED
    if confirmed and kind == "NONE":
        kind = "BOT_TICKET_ACK"            # a pure RFC auto-reply with no special body: log it, sequence continues
    when = ooo.return_date(f"{inbound.subject}\n{inbound.full_body}", today) if (kind == "BOT_OOO" and today) else None
    return {"probability": int(prob), "type": kind if prob >= POSSIBLE else "NONE", "confirmed": bool(confirmed),
            "fingerprint": fp, "return_date": when,
            "evidence": {"headers": [{"name": l, "value": v, "points": w} for l, w, v in heads],
                         "body": [{"type": t, "proof": l} for t, l in hits], "technical_points": tech, "body_points": body,
                         "rule": "RFC_AUTO_SUBMITTED_NULL_RETURN_PATH" if rfc else
                                 "TECHNICAL_PLUS_BODY" if confirmed else "BELOW_CONFIRMATION"}}
