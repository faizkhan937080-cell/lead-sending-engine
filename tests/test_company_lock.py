import threading

import psycopg
import pytest

from safety import company_lock as cl
from tests.helpers import add_lead


@pytest.mark.parametrize("asked,days", [(None, 7), (1, 7), (7, 7), (9, 9), (10, 10), (30, 10), ("x", 7)])
def test_lock_days_clamped_to_seven_to_ten(asked, days):
    assert cl.lock_days(asked) == days


def test_first_lead_wins_second_is_blocked(pg):
    a, b = add_lead(pg, "a@acme.example"), add_lead(pg, "b@acme.example")
    assert cl.acquire_company_lock(pg, "t", "Acme.Example", a) is True
    assert cl.acquire_company_lock(pg, "t", "acme.example", b) is False
    assert cl.acquire_company_lock(pg, "t", "acme.example", a) is True    # holder may continue


def test_lock_is_per_tenant(pg):
    a, b = add_lead(pg, "a@acme.example", tenant="t1"), add_lead(pg, "b@acme.example", tenant="t2")
    assert cl.acquire_company_lock(pg, "t1", "acme.example", a)
    assert cl.acquire_company_lock(pg, "t2", "acme.example", b)


def test_lock_length_is_between_seven_and_ten_days(pg):
    a = add_lead(pg, "a@acme.example")
    cl.acquire_company_lock(pg, "t", "acme.example", a, days=99)
    days = pg.execute("SELECT extract(epoch FROM locked_until_utc - now()) / 86400 FROM company_locks").fetchone()[0]
    assert 9.9 < days <= 10.0


def test_expired_lock_is_taken_over(pg):
    a, b = add_lead(pg, "a@acme.example"), add_lead(pg, "b@acme.example")
    cl.acquire_company_lock(pg, "t", "acme.example", a)
    pg.execute("UPDATE company_locks SET locked_until_utc = now() - interval '1 minute'")
    assert cl.acquire_company_lock(pg, "t", "acme.example", b) is True
    assert pg.execute("SELECT locked_by_lead_id FROM company_locks").fetchone()[0] == b


def test_release_only_by_holder(pg):
    a, b = add_lead(pg, "a@acme.example"), add_lead(pg, "b@acme.example")
    cl.acquire_company_lock(pg, "t", "acme.example", a)
    assert cl.release_company_lock(pg, "t", "acme.example", b) is False
    assert cl.release_company_lock(pg, "t", "acme.example", a) is True
    assert cl.acquire_company_lock(pg, "t", "acme.example", b) is True


@pytest.mark.parametrize("domain", ["gmail.com", "yahoo.com", "", None])
def test_free_mail_and_empty_domains_are_never_locked(pg, domain):
    a, b = add_lead(pg, "a@x.example"), add_lead(pg, "b@x.example")
    assert cl.acquire_company_lock(pg, "t", domain, a) is True
    assert cl.acquire_company_lock(pg, "t", domain, b) is True
    assert pg.execute("SELECT count(*) FROM company_locks").fetchone()[0] == 0


def test_race_exactly_one_winner(pg):
    """Twelve connections race for one company: the atomic INSERT lets exactly one through."""
    from tests.conftest import URL
    ids = [add_lead(pg, f"p{i}@race.example") for i in range(12)]
    pg.execute("ALTER TABLE company_locks DISABLE ROW LEVEL SECURITY")
    results, barrier = [], threading.Barrier(12)

    def worker(lead_id):
        with psycopg.connect(URL, autocommit=True, options=f"-c search_path={pg.schema}") as c:
            barrier.wait()
            results.append(cl.acquire_company_lock(c, "agency_self", "race.example", lead_id))

    threads = [threading.Thread(target=worker, args=(i,)) for i in ids]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count(True) == 1 and results.count(False) == 11
    assert pg.execute("SELECT count(*) FROM company_locks").fetchone()[0] == 1
