"""Follow-up texts for touches 2-4 (CQ8, CQ6). One job: the spintax for each follow-up.

Touch 2 may carry the bare brand domain (itcodlab.com, no https or www): the only place a
domain is allowed. Touch 4 exists only for lead_score >= 85. Placeholders as in templates.py,
plus %area% (what the offer is about) and %cta% (tone-specific soft question).
"""
BRAND_DOMAIN = "itcodlab.com"
FOLLOWUPS = {
    2: ("{Quick follow-up|Circling back} on my note about %company%. I can still send over %offer%, "
        "and it is free whether or not we ever work together. "
        "{Our recent work is at itcodlab.com|You can see how we work at itcodlab.com}. %cta%"),
    3: ("{Closing the loop|Last note from me} on %company%. If %area% is not a priority right now, "
        "no problem at all, and I will stop writing. If it is, reply with one word and I will send "
        "over %offer% within a day. {Either way, wishing you a strong quarter|Either way, all the best}."),
    4: ("{One last idea|A final thought} for %company%. {Teams like yours often see the quickest win|"
        "The quickest win for teams like yours is often} from fixing %area% first. "
        "{I can send a short written walkthrough|I can put together a short walkthrough} of how I would "
        "approach it, free of charge. %cta%"),
}
