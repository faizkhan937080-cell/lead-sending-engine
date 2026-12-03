"""Email 1 formula (CQ4-CQ7, IP4, C4, Q1, F1). One job: the first-touch text, as spintax.

Five parts: (1) concrete observation in the first 12 words (F1), (2) why it matters,
(3) ONE micro-offer (IP4), (4) honest proof, (5) Gong-style soft CTA that asks permission
instead of asking for a meeting (CQ7). Two tone pools (Q1): US_UK and INDIA.
Placeholders: %observation% %offer% %proof% %company% %sender%. Plain text only.
"""
TONES = {
    "US_UK": {
        "why": "{Gaps like that|Gaps like this} {can quietly cost|often cost} {businesses|teams} "
               "{real enquiries|leads} each month.",
        "ask": "{Would it be useful if I sent it over|Mind if I send it over|Want me to send it over}?",
        "cta": "{Would it help if I sent it over|Is it worth a quick look|Want me to send it over}?",
        "signoff": "{Best|Thanks|Regards}",
    },
    "INDIA": {
        "why": "{Such gaps can quietly cost|Gaps of this kind often cost} {businesses|teams} "
               "{genuine enquiries|leads} every month.",
        "ask": "{May I share it with you|Would you be open to me sharing it|"
               "Would it be alright if I sent it across}?",
        "cta": "{Would you like me to send it across|May I share it with you}?",
        "signoff": "{Warm regards|Kind regards|Thanks and regards}",
    },
}
FIRST_TOUCHES = (
    "%observation%. %why%\n\nI can {send over|put together} %offer%. %proof%\n\n%ask%",
    "%observation%.\n\n%why% I can {share|send over} %offer%. %proof%\n\n%ask%",
    "%observation%. %why%\n\nI can {put together|send over} %offer% for you. %proof%\n\n%ask%",
)
FIRST_TOUCH = FIRST_TOUCHES[0]
# Subject = 2-4 plain words per offer key (CQ3): never "quick question", never a pitch word.
SUBJECTS = {
    "tracking": ("meta tracking on %company%", "%company% site tracking", "tracking on %company%"),
    "speed": ("%company% site speed", "load time on %company%", "speed on %company%"),
    "hiring": ("%company% hiring", "enquiries while hiring", "%company% new hires"),
    "funding": ("%company% growth plans", "after the funding", "%company% next phase"),
    "default": ("quick note on %company%", "%company% website note", "a note on %company%"),
}
SUBJECTS_GENERIC = ("quick note", "website note", "{a thought|a note} for you")


def subjects_for(key, has_company):
    return SUBJECTS.get(key, SUBJECTS["default"]) if has_company else SUBJECTS_GENERIC


def tone_for(country_iso2):
    return "INDIA" if str(country_iso2 or "").upper() == "IN" else "US_UK"
