"""Copy pipeline (MA5). One job: lead -> Draft, in strict order:
(1) sanitize scraped fields  ->  (2) resolve spintax + substitute variables  ->  (3) L6 guard.

Hybrid modes: AUTO_ENGINE writes from templates; SHEET_CLAUDE uses text pre-written in the
Sheet ({"subject", "body"}) but still passes through stages 2 and 3. Touch 1 sets the
subject; touches 2-4 reuse it as 'Re: <exact subject>' (E5).
"""
import random
from dataclasses import dataclass, field

from copy_engine import followups, footers, offers, overrides, render_guard, sanitizer, spintax, subseq, templates

AUTO, SHEET = "AUTO_ENGINE", "SHEET_CLAUDE"


@dataclass(frozen=True)
class Draft:
    touch: int
    subject: str = ""
    body: str = ""
    footer: str = ""
    errors: tuple = field(default_factory=tuple)
    angle: str = ""                      # B6: offer key, used by Copy_Brain

    @property
    def ok(self):
        return not self.errors

    @property
    def text(self):
        return f"{self.body}\n\n{self.footer}"


def _middle(touch, clean, mode, prewritten, rng, studies, chooser, custom=None):
    """Template text for the middle of the email, with fixed parts already inserted."""
    kind, sentence, key = offers.pick_observation(clean)
    if chooser and touch == 1:                          # B6: Copy_Brain 70/20/10 among angles that fit the signal
        key = chooser(offers.eligible_keys(clean), rng) or key
    offer, area = offers.offer_text(key)
    tone = templates.TONES[templates.tone_for(clean["country"])]
    if mode == SHEET and prewritten and prewritten.get("body"):
        raw = str(prewritten["body"])
    elif touch == 1:
        pool = overrides.pick(custom, key, "email1") or templates.FIRST_TOUCHES
        raw = rng.choice(pool).replace("%why%", tone["why"]).replace("%ask%", tone["ask"])
    else:
        edited = overrides.pick(custom, key, {2: "followup1", 3: "followup2"}.get(touch, ""))
        raw = (edited[0] if edited else subseq.TEXTS.get(touch) or followups.FOLLOWUPS[touch]).replace("%cta%", tone["cta"])
    proof = offers.proof_line(clean["industry"], studies, rng)
    raw = raw.replace("%proof%", proof)
    sentence = spintax.render(sentence, {}, rng.random())     # C4: observation lead-ins may rotate
    values = {"observation": sentence[0].upper() + sentence[1:], "offer": offer, "area": area,
              "company": clean["company"] or "your team", "first_name": clean["first_name"] or "there"}
    return raw, values, tone, key


def compose(lead, touch, sender_name, *, first_subject=None, mode=AUTO, prewritten=None,
            studies=None, env=None, seed=None, chooser=None, custom=None):
    """Build one email. Never raises on bad lead data: problems come back in Draft.errors."""
    if touch not in followups.FOLLOWUPS and touch not in subseq.TEXTS and touch != 1:
        return Draft(touch, errors=("UNKNOWN_TOUCH",))
    rng = random.Random(seed if seed is not None else f"{lead.get('email_lower')}|{touch}")
    clean = sanitizer.sanitize_lead(lead)                                   # stage 1
    raw, values, tone, angle = _middle(touch, clean, mode, prewritten, rng, studies, chooser, custom)
    middle = spintax.render(raw, values, rng.random())                       # stage 2
    name = sanitizer.clean_text(sender_name, 60) or "Faiz"
    body = f"{clean['greeting']}\n\n{middle}\n\n{spintax.render(tone['signoff'], {}, rng.random())},\n{name}"
    if touch == 1:
        pool = (clean["company"] and overrides.pick(custom, angle, "subject")) or templates.subjects_for(angle, bool(clean["company"]))
        base = mode == SHEET and prewritten and prewritten.get("subject") or rng.choice(pool)
        subject = spintax.render(str(base), values, rng.random())
    else:
        subject = f"Re: {first_subject}" if first_subject else ""
    footer = spintax.render(footers.footer_template(rng, env, overrides.pick(custom, angle, "footer") or None), {}, rng.random())
    errors = render_guard.check(subject, body, footer, touch)               # stage 3 (last)
    return Draft(touch, subject, body, footer, tuple(errors), angle)
