"""PR #42: post-deploy verdict codes and the zero-PII risk push text."""
from tools import health_verdict, risk_push

GOOD = {"db_ok": True, "safety_guard_ok": True, "v_live_senders_clean": True, "gemini_configured": True,
        "gemini_model_live_ok": True, "approved_leads_count": 0, "latest_migration": "022_x.sql"}


def test_verdicts():
    assert health_verdict.verdict(GOOD, "200", "022_x.sql") == "OK"
    assert health_verdict.verdict(GOOD, "401", "022_x.sql") == "http_401"
    assert health_verdict.verdict({**GOOD, "gemini_model_live_ok": False}, "200", "022_x.sql") == "gemini_model_404"
    assert health_verdict.verdict({**GOOD, "gemini_configured": False, "gemini_model_live_ok": None}, "200", "022_x.sql") == "OK"
    assert health_verdict.verdict({**GOOD, "approved_leads_count": 1}, "200", "022_x.sql") == "approved_leads_nonzero"
    assert health_verdict.verdict(GOOD, "200", "023_y.sql") == "migration_pending"
    assert health_verdict.verdict(None, "200") == "bad_json"


def test_push_only_for_critical_or_high_and_never_names_files():
    assert risk_push.message({"critical": 0, "level": "LOW"}, 5) is None
    text = risk_push.message({"critical": 2, "level": "MEDIUM", "risk_score": 40, "findings": [{"file": "ops/x.py"}]}, "45")
    assert text == "PR 45: risk MEDIUM (40/100), critical findings 2" and "ops/x.py" not in text
