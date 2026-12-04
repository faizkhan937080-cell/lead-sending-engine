"""Lead status vocabulary shared by sync and re-verification (S3, X3, X19)."""

NEW = "NEW"
STALE = "STALE_REVERIFY_REQUIRED"       # X3: verified more than 21 days ago
EXPIRED = "EXPIRED_STALE"               # X19: untouched for more than 90 days
COOLDOWN = "EXHAUSTED_COOLDOWN"         # X19: sequence finished, 90 days off
INVALID = "INVALID_EMAIL"
DNC = "DNC"

# S3: a sheet re-sync must never overwrite a lead in one of these states.
REPLIED = "REPLIED"                     # PR #4: a human answered; follow-ups stopped
UNSUBSCRIBED = "UNSUBSCRIBED"           # PR #4: opted out
PAUSED_REFERRAL = "PAUSED_REFERRAL"     # SD21: someone else wrote about this lead
HUMAN_HANDOFF = "HUMAN_HANDOFF"         # PR #27: the owner replied by hand; no automated mail ever again
SOFT_EXHAUSTED = "SOFT_BOUNCE_EXHAUSTED"
SENDER_HOLD = "PAUSED_SENDER_HOLD"      # X11: sticky sender is down, follow-up on hold
SENDER_ABORTED = "SENDER_ABORTED_COOLDOWN"
CHALLENGE_SKIPPED = "CHALLENGE_SKIPPED"   # PR #38: an anti-spam challenge bot answered; its link is never opened

PROTECTED_STATUSES = frozenset({"CONTACTED", REPLIED, HUMAN_HANDOFF, "BOUNCED", UNSUBSCRIBED, DNC, COOLDOWN,
                                PAUSED_REFERRAL, SOFT_EXHAUSTED, SENDER_HOLD, SENDER_ABORTED, CHALLENGE_SKIPPED})

STALE_AFTER_DAYS = 21
EXPIRE_AFTER_DAYS = 90
COOLDOWN_DAYS = 90

# PR #3: sending lifecycle
APPROVED = "APPROVED"       # owner/dashboard approved this lead for a first email (APPROVAL_MODE)
CONTACTED = "CONTACTED"     # touch 1 or later sent; the sequence continues
