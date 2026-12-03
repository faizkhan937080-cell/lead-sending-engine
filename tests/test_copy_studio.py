"""PR #31 Copy Studio runtime: owner templates win, bad ones are skipped, defaults still work."""
from copy_engine import composer, overrides
from tests.test_copy_pipeline import LEAD

TENANT = "agency_self"
GOOD = "%observation%. I can put together %offer% for %company%. My own Studio line. %proof% %ask%"


def _add(pg, angle, kind, body, enabled=True):
    pg.execute("SELECT set_config('app.current_tenant_id', %s, false)", (TENANT,))
    pg.execute("INSERT INTO copy_templates (tenant_id, angle_key, kind, body, enabled) VALUES (%s, %s, %s, %s, %s)",
               (TENANT, angle, kind, body, enabled))


def test_migration_seeds_every_code_default(pg):
    custom = overrides.load(pg, TENANT)
    assert len(custom[("default", "email1")]) == 3 and len(custom[("default", "footer")]) == 8
    assert len(custom[("tracking", "subject")]) == 3 and ("default", "followup2") in custom


def test_seeded_database_composes_a_clean_email(pg):
    custom = overrides.load(pg, TENANT)
    for seed in range(15):
        assert composer.compose(LEAD, 1, "Faiz", seed=seed, custom=custom).ok


def test_owner_template_is_used_and_still_guarded(pg):
    pg.execute("SELECT set_config('app.current_tenant_id', %s, false)", (TENANT,))
    pg.execute("DELETE FROM copy_templates WHERE kind = 'email1'")
    _add(pg, "default", "email1", GOOD)
    draft = composer.compose(LEAD, 1, "Faiz", seed=3, custom=overrides.load(pg, TENANT))
    assert "My own Studio line" in draft.body and draft.ok, draft.errors
    _add(pg, "default", "email1", "%observation% act now, free for you! %offer%")
    assert any("act now" in t for t in overrides.load(pg, TENANT)[("default", "email1")])
    assert not composer.compose(LEAD, 1, "Faiz", seed=3, custom={("default", "email1"): ["act now free %offer%"]}).ok


def test_broken_templates_are_skipped_not_sent(pg):
    _add(pg, "default", "email1", "Hello %nope% {a|b")
    _add(pg, "default", "email1", "   ")
    assert all("%nope%" not in b for b in overrides.load(pg, TENANT)[("default", "email1")])
    assert overrides.problems("x %nope%") == ["UNKNOWN_PLACEHOLDER"] and overrides.problems("{a|b") == ["BROKEN_BRACES"]


def test_disabled_angle_or_template_falls_back_to_code(pg):
    pg.execute("SELECT set_config('app.current_tenant_id', %s, false)", (TENANT,))
    pg.execute("UPDATE copy_angles SET enabled = false WHERE angle_key = 'tracking'")
    pg.execute("UPDATE copy_templates SET enabled = false WHERE kind = 'footer'")
    custom = overrides.load(pg, TENANT)
    assert ("tracking", "subject") not in custom and ("default", "footer") not in custom
    assert composer.compose(LEAD, 1, "Faiz", seed=1, custom=custom).ok


def test_followups_and_footer_use_studio_text(pg):
    custom = {("default", "followup1"): ["Studio follow-up for %company%. %cta%"], ("default", "footer"): ["Studio opt out line."]}
    d = composer.compose(LEAD, 2, "Faiz", first_subject="hello", custom=custom, seed=2)
    assert "Studio follow-up" in d.body and "Studio opt out line." in d.footer


def test_without_studio_rows_output_is_identical_to_before():
    assert composer.compose(LEAD, 1, "Faiz", seed=5).text == composer.compose(LEAD, 1, "Faiz", seed=5, custom={}).text


def test_dashboard_linter_uses_the_same_spam_words_and_placeholders():
    import re
    from pathlib import Path
    from copy_engine.render_guard import SPAM_WORDS
    ts = Path("apps/dashboard/src/lib/copy-lint.ts").read_text(encoding="utf-8")
    block = ts.split("SPAM_WORDS = [", 1)[1].split("];", 1)[0]
    assert re.findall(r'"([^"]+)"', block) == list(SPAM_WORDS)
    assert re.findall(r'"(\w+)"', ts.split("PLACEHOLDERS = [", 1)[1].split("]", 1)[0]) == sorted(overrides.PLACEHOLDERS, key=lambda p: ["observation", "why", "offer", "proof", "ask", "company", "area", "cta"].index(p))
