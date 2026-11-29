"""Email 1 formula (CQ4-CQ7, IP4, C4, Q1, F1). One job: the first-touch text, as spintax.

Five parts: (1) concrete observation in the first 12 words (F1), (2) why it matters,
(3) ONE micro-offer (IP4), (4) honest proof, (5) Gong-style soft CTA that asks permission
instead of asking for a meeting (CQ7). Two tone pools (Q1): US_UK and INDIA.
Placeholders: %observation% %offer% %proof% %company% %sender%. Plain text only.
"""
TONES = {
    "US_UK": {
        "why": "{That kind of gap often costs|Gaps like that tend to cost|That usually costs} "
               "{businesses|teams} {real enquiries|leads} {every week|each month}, "
               "{often without anyone noticing|usually unnoticed}.",
        "ask": "{Would it be a bad idea|Any objection|Would you be against} "
               "{if I sent it over|to me sending it over}?",
        "cta": "{Would it help if I sent it over|Is it worth a quick look}?",
        "signoff": "{Best|Thanks|Regards}",
    },
    "INDIA": {
        "why": "{Such gaps can quietly cost|Gaps of this kind often cost|This usually costs} "
               "{businesses|teams} {genuine enquiries|leads} {every month|each week}, "
               "{often without being noticed|usually unnoticed}.",
        "ask": "{May I share it with you|Would you be open to me sharing it|"
               "Would it be alright if I sent it across}?",
        "cta": "{Would you like me to send it across|May I share it with you}?",
        "signoff": "{Warm regards|Kind regards|Thanks and regards}",
    },
}
FIRST_TOUCH = (
    "%observation%. %why%\n\n"
    "I can {send over|put together} %offer%. %proof%\n\n"
    "%ask%"
)
SUBJECTS_WITH_COMPANY = (
    "quick question about %company%", "an idea for %company%", "{a thought|a note} on %company%",
    "%company% {enquiries|lead flow}", "question about %company%'s site",
)
SUBJECTS_GENERIC = ("quick question", "a quick idea", "{a thought|a note} for you")


def tone_for(country_iso2):
    return "INDIA" if str(country_iso2 or "").upper() == "IN" else "US_UK"
