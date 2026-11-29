"""CQ4 + B1: opt-out footers and the plain-text business address. One job: the footer text.

Eight to ten spintaxed opt-out lines (reply-based, valid under CAN-SPAM) and a 2-line postal
address. Set BUSINESS_ADDRESS="Line one|Line two" to override the default.
"""
import os

OPT_OUTS = (
    "{If this is not relevant|If this is not for you}, just reply stop and I will not write again.",
    "{Not interested|Not a fit}? Reply with the word stop and I will {remove you|take you off my list}.",
    "{If you would rather not hear from me|If you prefer no more emails}, reply stop and {that is it|I will stop emailing}.",
    "{Reply stop|Reply with stop} at any time and I will {leave you alone|not email you again}.",
    "{Want me to stop|Prefer I stop} writing? {Reply stop|Just reply stop} and it is done.",
    "{This is a one-to-one note|I only write when it seems relevant}, and a reply of stop {ends it|opts you out}.",
    "{No hard feelings if not|No worries if not} - reply stop and I will {remove your address|close your file}.",
    "{To opt out|To be removed}, {reply stop|reply with stop} and I will {honour it|act on it} {today|right away}.",
    "{If now is not the time|If this missed the mark}, reply stop and I {will not follow up|will drop it}.",
    "{Reply stop|Send me a one-word stop} if you do not want these, and I will {respect that|honour that}.",
)
DEFAULT_ADDRESS = ("IT COD LAB, Sitabuldi, Opposite Fortune Mall", "Nagpur, Maharashtra, India")


def address_lines(env=None):
    """Exactly two plain-text lines."""
    env = os.environ if env is None else env
    parts = [p.strip() for p in (env.get("BUSINESS_ADDRESS") or "").split("|") if p.strip()]
    return tuple(parts[:2]) if len(parts) >= 2 else DEFAULT_ADDRESS


def footer_template(rng, env=None):
    """Spintax footer: one random opt-out line, a blank line, then the 2-line address."""
    line1, line2 = address_lines(env)
    return f"{rng.choice(OPT_OUTS)}\n\n{line1}\n{line2}"
