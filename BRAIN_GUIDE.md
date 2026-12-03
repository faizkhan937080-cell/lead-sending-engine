# BRAIN_GUIDE.md - how the brain is kept, and how the owner starts a chat

## The brain (only these three; nothing else)
1. `STATE.md` (repo): the truth. Keep under 80 lines. Newest facts go in "Live state".
2. `CHANGELOG.md` (repo): append-only, one entry per PR (what was added / changed / fixed). Never edit old entries.
3. Drive file `sending_current_state.md` (Drive Brain folder): a short mirror. Same file and ID always, never trash and recreate.

## How Claude updates the brain (every time something changes)
1. Code, workflow or config change -> same PR updates STATE.md and appends CHANGELOG.md (check_pr_rules.py enforces it).
2. Change that is not code (mailboxes added, flags changed in Neon, workflow run, decision) -> small docs-only PR: refresh the "Live state" lines in STATE.md (replace old lines, do not pile up), append one CHANGELOG.md entry.
3. Write facts only: date + IST time, what is true now, what is pending. No secrets, no passwords, no email bodies.
4. Keep STATE.md under 80 lines: merge or replace old lines; move long history to CHANGELOG.md.
5. Drive `sending_current_state.md`: update ONLY after the owner says so (R09). Update in place; its description line carries the newest summary (the file text can only be changed with a Drive file editor).
6. After the update, give the owner a fresh "new chat" prompt (template below) with the latest state filled in.
7. Never record: passwords, app passwords, tokens, or the owner's personal details beyond what STATE.md already holds.

## How the owner should write the first message in a new chat
Paste the prompt Claude gave at the end of the last chat (it holds the latest state). Then add ONE line saying today's job, in this shape:
`Aaj ka kaam: <ek kaam>. Ruko mat / Pehle poochho.` Examples: "Aaj ka kaam: warm-up ka result dekho aur report do. Ruko mat." or "Aaj ka kaam: 10 real leads APPROVED karne ka plan batao. Pehle poochho."
Tips that save time: give passwords only in the dashboard box, one mailbox per line with `|`; say "ruko mat" when you want Claude to finish in one go; say "pehle batao" when you want a plan first.

## New-chat prompt template (Claude refreshes the numbers each time)
Who/how: Faiz, "Sir", Hinglish, short, links as plain URLs, copy-values in code boxes. Project: lead-sending-engine (repo faizkhan937080-cell/lead-sending-engine, Neon, dashboard https://send.itcodlab.com).
Read first: STATE.md (Live state), tail of CHANGELOG.md, CLAUDE.md, BRAIN_GUIDE.md. Do not update Drive brain docs without the owner's yes (R09).
Then: current state (PRs merged, mailboxes + statuses, Neon flags, pending list), rules (do only what is asked; never touch safety/, tools/check_pr_rules.py, ci_gate.yml; code never flips DRY_RUN / GLOBAL_SEND_ENABLED / APPROVAL_MODE; Claude never types passwords; commit/PR trailers), and "read STATE.md, say in 3 lines what you understood, ask what to do today".
