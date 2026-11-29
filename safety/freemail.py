"""Free-mail domain list (MA4). One job: load config/freemail_domains.txt and answer lookups."""
from functools import lru_cache
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config" / "freemail_domains.txt"


@lru_cache(maxsize=4)
def load_freemail(path=None):
    """Frozenset of lowercase domains. A missing file raises: never fail open."""
    lines = Path(path or DEFAULT_PATH).read_text(encoding="utf-8").splitlines()
    return frozenset(ln.strip().lower() for ln in lines if ln.strip() and not ln.startswith("#"))


def domain_of(value):
    """Domain part of an email, or the cleaned domain itself."""
    text = str(value or "").strip().lower()
    return text.rsplit("@", 1)[-1].strip(".")


def is_free_mail(value, path=None):
    """True for a free-mail address/domain (exact match or subdomain of a listed domain)."""
    domain = domain_of(value)
    if not domain:
        return False
    listed = load_freemail(path)
    return domain in listed or any(domain.endswith("." + d) for d in listed)
