"""SD12 subsequences (Pricing Chase +3/+7d, Q2 Nurture 30/60/90d). One job: cadence, touch numbers, copy.

Subsequence emails use touch numbers 211+ so they never collide with touches 1-4 or the archived
threads (touch + 100). They go through the normal sender path, so L1-L9 (warm-up limits, send window,
suppression, kill-switch, render guard) apply exactly as for any other email. Day counts are measured
from the moment the owner started the subsequence in the dashboard (same numbers as inbox-people.ts).
"""
from datetime import timedelta

PLAN = {"PRICING_CHASE": (210, (3, 7)), "NURTURE": (220, (30, 60, 90))}
FIRST_SUB_TOUCH = 211
TEXTS = {
    211: ("{Following up|Circling back} on the pricing question for %company%. I can put the numbers for "
          "%offer% into a short written note that is easy to share inside your team. If you tell me the "
          "budget range you have in mind, I will shape the scope around it. %cta%"),
    212: ("{One more note|A last note} on pricing for %company%. If the numbers did not fit, I can suggest a "
          "smaller first step on %area% that keeps the cost low and shows results early. If the timing is "
          "wrong, just say so and I will leave it with you."),
    221: ("It has been about a month since we spoke about %area% at %company%. If priorities have moved, "
          "I am glad to share %offer% whenever it is useful, and there is no pressure either way. %cta%"),
    222: ("{Checking in|A quick check-in} after a couple of months. If %area% is back on the list for "
          "%company%, I can send over %offer% in a day. If it is not, no worries at all and I will stay "
          "out of your inbox. %cta%"),
    223: ("Last check-in from me for now on %area% at %company%. Whenever the timing suits you, a reply "
          "with one word is enough and I will send over %offer% within a day. Until then, wishing you "
          "and the team a strong quarter."),
}


def active(lead):
    return lead.get("subsequence") in PLAN


def touch_of(lead):
    """Touch number for this lead's next email: the sequence touch, or the next subsequence touch."""
    if active(lead):
        return PLAN[lead["subsequence"]][0] + int(lead.get("subsequence_step") or 0) + 1
    return lead["sequence_step"] + 1


def next_due(lead, now):
    """When the step after this one is due (days between steps), or None when this was the last."""
    days = PLAN[lead["subsequence"]][1]
    done = int(lead.get("subsequence_step") or 0) + 1
    return now + timedelta(days=days[done] - days[done - 1]) if done < len(days) else None
