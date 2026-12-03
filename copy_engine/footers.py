"""CQ4 + B1: opt-out footers and the plain-text business address. One job: the footer text.

Eight to ten spintaxed opt-out lines (reply-based, natural wording, valid under CAN-SPAM) and a 2-line postal
address. Set BUSINESS_ADDRESS="Line one|Line two" to override the default.
"""
import os

OPT_OUTS = (
    "{Not relevant|Not a fit}? Just say the word and I {won't|will not} follow up.",
    "If this {isn't|is not} on your radar right now, let me know and I'll close the loop.",
    "{No worries|No hard feelings} if the timing is off. A short no is all I need and I'll {leave it there|drop it}.",
    "If you'd rather not hear from me, tell me and I'll {take you off my list|remove you} {today|right away}.",
    "{Not the right person|Wrong person}? Say so and I'll {stop writing|leave you be}.",
    "If this missed the mark, a one-line reply is enough and I won't {write again|follow up}.",
    "Prefer no more notes like this? {Let me know|Tell me} and {that's it|consider it done}.",
    "{Happy to step back|Glad to step back} if now isn't the time. Just let me know.",
)
DEFAULT_ADDRESS = ("IT Code Lab, Sitabuldi, Opposite Fortune Mall", "Nagpur, Maharashtra, India")


def address_lines(env=None):
    """Exactly two plain-text lines."""
    env = os.environ if env is None else env
    parts = [p.strip() for p in (env.get("BUSINESS_ADDRESS") or "").split("|") if p.strip()]
    return tuple(parts[:2]) if len(parts) >= 2 else DEFAULT_ADDRESS


def footer_template(rng, env=None, opt_outs=None):
    """Spintax footer: one random opt-out line, a blank line, then the 2-line address."""
    line1, line2 = address_lines(env)
    return f"{rng.choice(opt_outs or OPT_OUTS)}\n\n{line1}\n{line2}"
