import pytest

from safety import suppression as sup
from tests.helpers import add_sender  # noqa: F401  (keeps helpers importable)


def test_email_sha256_is_normalized_and_irreversible_shape():
    a = sup.email_sha256("  Jane@Acme.Example ")
    assert a == sup.email_sha256("jane@acme.example") and len(a) == 64
    assert "jane" not in a


@pytest.mark.parametrize("reason,tier", [
    ("HARD_BOUNCE", "GLOBAL"), ("spam_trap", "GLOBAL"), ("LEGAL", "GLOBAL"),
    ("UNSUBSCRIBE", "TENANT_SCOPED"), ("VIP", "TENANT_SCOPED"), ("INBOUND", "TENANT_SCOPED"),
    (None, "TENANT_SCOPED"), ("", "TENANT_SCOPED")])
def test_tier_for_reason(reason, tier):
    assert sup.tier_for_reason(reason) == tier


def test_global_row_blocks_every_tenant(pg):
    assert sup.add_suppression(pg, "t1", "EMAIL", "HARD_BOUNCE", email="Bad@Corp.example")
    for tenant in ("t1", "t2", "agency_self"):
        hit = sup.check_suppressed(pg, tenant, "bad@corp.example")
        assert hit and hit.tier == "GLOBAL" and hit.scope == "EMAIL"


def test_tenant_row_blocks_only_that_tenant(pg):
    assert sup.add_suppression(pg, "t1", "EMAIL", "UNSUBSCRIBE", email="x@corp.example")
    assert sup.check_suppressed(pg, "t1", "x@corp.example").tier == "TENANT_SCOPED"
    assert sup.check_suppressed(pg, "t2", "x@corp.example") is None


def test_global_wins_over_tenant_row(pg):
    sup.add_suppression(pg, "t1", "EMAIL", "UNSUBSCRIBE", email="x@corp.example")
    sup.add_suppression(pg, "t1", "EMAIL", "SPAM_TRAP", email="x@corp.example")
    assert sup.check_suppressed(pg, "t1", "x@corp.example").tier == "GLOBAL"


def test_duplicate_insert_is_ignored(pg):
    assert sup.add_suppression(pg, "t1", "EMAIL", "UNSUBSCRIBE", email="x@corp.example") is True
    assert sup.add_suppression(pg, "t1", "EMAIL", "UNSUBSCRIBE", email="X@corp.example") is False


def test_domain_suppression_blocks_whole_company(pg):
    sup.add_suppression(pg, "t1", "DOMAIN", "VIP", domain="@Acme.Example")
    assert sup.check_suppressed(pg, "t1", "anyone@acme.example")
    assert sup.check_suppressed(pg, "t1", "anyone@other.example", company_domain="acme.example")
    assert sup.check_suppressed(pg, "t1", "anyone@other.example") is None
    assert sup.check_suppressed(pg, "t2", "anyone@acme.example") is None


@pytest.mark.parametrize("domain", ["gmail.com", "yahoo.com", "hotmail.com", "btinternet.com"])
def test_free_mail_domain_can_never_be_suppressed(pg, domain):
    with pytest.raises(ValueError, match="free-mail"):
        sup.add_suppression(pg, "t1", "DOMAIN", "SPAM_TRAP", domain=domain)


def test_free_mail_address_suppressed_without_hitting_neighbours(pg):
    sup.add_suppression(pg, "t1", "EMAIL", "HARD_BOUNCE", email="bad@gmail.com")
    assert sup.check_suppressed(pg, "t1", "bad@gmail.com")
    assert sup.check_suppressed(pg, "t1", "good@gmail.com") is None
    assert sup.check_suppressed(pg, "t1", "good@gmail.com", company_domain="gmail.com") is None


def test_sha_only_row_still_matches(pg):
    pg.execute("INSERT INTO suppression_list (tenant_id, suppression_tier, scope, email_sha256, reason)"
               " VALUES ('t1', 'TENANT_SCOPED', 'EMAIL', %s, 'ERASED')", (sup.email_sha256("gone@corp.example"),))
    assert sup.check_suppressed(pg, "t1", "Gone@Corp.example").reason == "ERASED"


def test_bad_scope_arguments():
    with pytest.raises(ValueError):
        sup.add_suppression(None, "t1", "EMAIL", "VIP")
    with pytest.raises(ValueError):
        sup.add_suppression(None, "t1", "DOMAIN", "VIP")


@pytest.mark.parametrize("hosts,provider", [
    (["mx1.pphosted.com."], "proofpoint"), (["x.eu-west.mimecast.com"], "mimecast"),
    (["MX.barracudanetworks.com"], "barracuda"), (["aspmx.l.google.com"], None),
    (["evilpphosted.com"], None), ([], None), (None, None), (["a.example", "b.mimecast.com"], "mimecast")])
def test_detect_seg(hosts, provider):
    assert sup.detect_seg(hosts) == provider


def test_seg_blocks_only_free_gmail_senders():
    seg = ["mx.pphosted.com"]
    assert sup.seg_blocked("me@gmail.com", seg) is True
    assert sup.seg_blocked("me@googlemail.com", seg) is True
    assert sup.seg_blocked("me@mydomain.example", seg) is False
    assert sup.seg_blocked("me@gmail.com", ["aspmx.l.google.com"]) is False
    assert sup.seg_blocked("me@gmail.com", is_seg=True) is True
    assert sup.seg_blocked("me@gmail.com") is False
