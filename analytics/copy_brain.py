"""Copy_Brain (B6, C7). One job: learn which copy angles earn replies, and pick the next angle.

Source of truth is the sending history (never counters that can drift): first-touch sends per angle, the
replies they earned, opt-outs and pipeline dollars. Ranking = Positive_Reply_Rate % with at least 30 sends.
An angle whose opt-out rate is above 3% is retired. Pick weights: 70% winner / 20% variation / 10% explore.
"""
import random

MIN_SENDS = 30
RETIRE_OPT_OUT = 0.03
WEIGHTS = (("winner", 70), ("variation", 20), ("explore", 10))

_STATS = """
SELECT m.copy_angle_id, coalesce(l.country_iso2, ''), coalesce(l.industry_tag, ''),
       coalesce(l.department_track, ''), coalesce(l.signal_category, ''),
       count(*) FILTER (WHERE m.status IN ('SENT', 'BOUNCED')),
       count(*) FILTER (WHERE EXISTS (SELECT 1 FROM approval_queue a WHERE a.lead_id = l.id
                        AND a.intent_class IN ('POSITIVE', 'QUESTION', 'REFERRAL_HOT'))),
       count(*) FILTER (WHERE l.status = 'UNSUBSCRIBED'),
       count(*) FILTER (WHERE l.deal_stage IS NOT NULL),
       coalesce(sum(l.deal_value_usd) FILTER (WHERE upper(coalesce(l.deal_stage, '')) <> 'LOST'), 0)
FROM outreach_messages m JOIN leads l ON l.id = m.lead_id
WHERE m.tenant_id = %s AND m.touch_number = 1 AND m.copy_angle_id IS NOT NULL
GROUP BY 1, 2, 3, 4, 5"""

_UPSERT = """
INSERT INTO copy_brain_stats (tenant_id, angle_id, region, industry_tag, department_track, signal_category,
    sent_count, positive_replies, negative_optouts, booked_calls, pipeline_usd, status, updated_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
ON CONFLICT (tenant_id, angle_id, (COALESCE(region, '')), (COALESCE(industry_tag, '')),
   (COALESCE(department_track, '')), (COALESCE(signal_category, ''))) DO UPDATE SET
   sent_count = EXCLUDED.sent_count, positive_replies = EXCLUDED.positive_replies,
   negative_optouts = EXCLUDED.negative_optouts, booked_calls = EXCLUDED.booked_calls,
   pipeline_usd = EXCLUDED.pipeline_usd, status = EXCLUDED.status, updated_at = now()"""


def status_for(sent, optouts):
    return "RETIRED" if sent >= MIN_SENDS and optouts / sent > RETIRE_OPT_OUT else "ACTIVE"


def refresh(conn, tenant_id):
    """Rebuild copy_brain_stats from history. Returns the number of rows written."""
    rows = conn.execute(_STATS, (tenant_id,)).fetchall()
    for angle, region, industry, dept, signal, sent, pos, opt, booked, usd in rows:
        conn.execute(_UPSERT, (tenant_id, angle, region or None, industry or None, dept or None, signal or None,
                               sent, pos, opt, booked, usd, status_for(sent, opt)))
    return len(rows)


def by_angle(conn, tenant_id):
    """{angle: {sent, positive, optouts, rate, pipeline_usd, status}} summed over every segment."""
    rows = conn.execute(
        "SELECT angle_id, sum(sent_count), sum(positive_replies), sum(negative_optouts), sum(pipeline_usd), "
        "bool_or(status = 'RETIRED') FROM copy_brain_stats WHERE tenant_id = %s GROUP BY angle_id", (tenant_id,)).fetchall()
    out = {}
    for angle, sent, pos, opt, usd, retired in rows:
        sent = int(sent or 0)
        out[angle] = {"sent": sent, "positive": int(pos or 0), "optouts": int(opt or 0),
                      "rate": round(100.0 * (pos or 0) / sent, 2) if sent else 0.0,
                      "pipeline_usd": float(usd or 0), "status": "RETIRED" if retired or
                      status_for(sent, int(opt or 0)) == "RETIRED" else "ACTIVE"}
    return out


def ranked(stats):
    """Angles with enough data, best Positive_Reply_Rate % first (ties: more sends first)."""
    ok = [(a, s) for a, s in stats.items() if s["status"] == "ACTIVE" and s["sent"] >= MIN_SENDS]
    return [a for a, s in sorted(ok, key=lambda x: (-x[1]["rate"], -x[1]["sent"], x[0]))]


def choose_angle(stats, universe, rng=None):
    """70% winner / 20% next-best variation / 10% explore an under-tested angle. Retired angles never return."""
    rng = rng or random.Random()
    live = [a for a in universe if stats.get(a, {}).get("status") != "RETIRED"]
    top = [a for a in ranked(stats) if a in live]          # winners must also match the lead's signal
    groups = {"winner": top[:1], "variation": top[1:],
              "explore": [a for a in live if stats.get(a, {}).get("sent", 0) < MIN_SENDS]}
    usable = [(name, w) for name, w in WEIGHTS if groups[name]]
    if not usable:
        return rng.choice(live) if live else None
    name = rng.choices([n for n, _ in usable], weights=[w for _, w in usable])[0]
    return rng.choice(groups[name]) if name != "winner" else groups["winner"][0]


def make_chooser(stats):
    """Chooser for copy_engine: (eligible offer keys, rng) -> key, or None while no angle has data yet."""
    def chooser(eligible, rng):
        return choose_angle(stats, eligible, rng) if ranked(stats) else None
    return chooser
