"""Lead Sending Mirror export (SD20). One job: write 4 zero-PII summary tabs in ONE batchUpdate call.

Tabs: Overview_KPIs, Mailbox_Health, Copy_Brain_Stats, System_Problems_Log. Each tab is padded to a fixed
block so old rows are blanked by the same call. Nothing that looks like an email address may leave here.
`spreadsheet` is a gspread Spreadsheet (needs worksheets(), add_worksheet(), values_batch_update()).
"""
import re

TABS = ("Overview_KPIs", "Mailbox_Health", "Copy_Brain_Stats", "System_Problems_Log")
ROWS, COLS = 60, 12                                 # PR #42: Mailbox_Health has 12 columns
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[A-Za-z]{2,}")


class PiiError(ValueError):
    """A cell looked like an email address."""


def overview(m, now):
    rows = [["Metric", "Value"], ["Updated (UTC)", now.strftime("%Y-%m-%d %H:%M")],
            ["Cold Sent Today", m["emails_sent_today"]], ["Warm-Up Sent Today", m.get("warmup_sent_today", 0)],
            ["Peer Replies Today", m.get("warmup_replies_today", 0)], ["Sent in last 60 min", m["emails_sent_last_60m"]],
            ["Average gap (seconds)", m["avg_gap_seconds"] if m["avg_gap_seconds"] is not None else ""],
            ["Leads still due", m["leads_still_due"]], ["ETA to finish (IST)", m["eta_completion_ist"] or ""]]
    rows += [[f"Sent today: {c}", n] for c, n in m["country_split"].items()]
    rows += [[f"Industry: {k}", n] for k, n in m["industry_breakdown"].items()]
    rep = m["replies"]
    rows += [["Replies waiting for approval", rep["approvals_pending"]], ["Approvals past SLA", rep["approvals_overdue"]],
             ["Opt-outs today", rep["opt_outs_today"]]]
    rows += [[f"Replies today: {k}", n] for k, n in sorted(rep["by_intent_today"].items())]
    return rows


def mailbox_rows(boxes):
    head = ["Sender", "Status", "Provider", "Pool", "Cold sent today", "Daily cap", "Warm-up day", "Bounce % (14d)",
            "Warm-Up Sent Today", "Peer Replies Sent Today", "Pending Reply Queue", "Spam Rescues"]
    return [head] + [[b["sender"], b["status"], b["provider"], b["pool"], b["sent_today"], b["daily_cap"],
                      b["warmup_day"], b["bounce_rate_14d_pct"], b["warmup_sent"], b["peer_replies"], b["pending_queue"],
                      b["spam_rescues"]] for b in boxes]


def brain_rows(angles):
    head = ["Angle", "Sends", "Positive replies", "Positive rate %", "Opt-outs", "Pipeline USD", "Status"]
    return [head] + [[a, s["sent"], s["positive"], s["rate"], s["optouts"], s["pipeline_usd"], s["status"]]
                     for a, s in sorted(angles.items(), key=lambda x: (-x[1]["rate"], x[0]))]


def problem_rows(problems):
    return [["Code", "Count", "What to do"]] + ([[c, n, h] for c, n, h in problems] or [["ALL_CLEAR", 0, ""]])


def build_tabs(m, now):
    return {TABS[0]: overview(m, now), TABS[1]: mailbox_rows(m["mailboxes"]), TABS[2]: brain_rows(m["copy_brain"]),
            TABS[3]: problem_rows(m["problems"])}


def assert_zero_pii(tabs):
    for rows in tabs.values():
        for row in rows:
            if any(_EMAIL.search(str(cell)) for cell in row):
                raise PiiError("an email-like value was about to be exported")


def _block(rows):
    cut = [list(r)[:COLS] + [""] * (COLS - len(r)) for r in rows[:ROWS]]
    return cut + [[""] * COLS for _ in range(ROWS - len(cut))]


def export(spreadsheet, tabs):
    """Create missing tabs, then ONE values_batch_update. Returns the number of write calls (1)."""
    assert_zero_pii(tabs)
    have = {ws.title for ws in spreadsheet.worksheets()}
    for name in tabs:
        if name not in have:
            spreadsheet.add_worksheet(title=name, rows=ROWS + 5, cols=COLS)
    data = [{"range": f"{name}!A1:{chr(64 + COLS)}{ROWS}", "values": _block(rows)} for name, rows in tabs.items()]
    spreadsheet.values_batch_update({"valueInputOption": "RAW", "data": data})
    return 1
