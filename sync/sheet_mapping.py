"""Sheet row -> canonical lead (S1, X3, X8, E2, Z1, MA2). One job: map by header NAME only.

Column positions are never used: a row is read as {normalized header: cell}, so reordering
or adding sheet columns cannot shift data into the wrong field.
"""
import hashlib
import re
from datetime import datetime, timedelta, timezone

from safety.country_rules import normalize_country
from safety.freemail import domain_of
from sync.statuses import STALE, STALE_AFTER_DAYS

TIER_1, TIER_2, TIER_3 = "TIER_1_DIRECT", "TIER_2_PATTERN", "TIER_3_CATCHALL"
EXTRA_KEYS = ("Region", "MX", "MetaPixel", "CAPI", "SpeedMs")  # E2
FIELD_HEADERS = {
    "lead_id_ext": ("lead_id",), "industry_tag": ("industry_tag",),
    "full_name": ("full_name", "name"), "role_title": ("role_title", "title"),
    "department_track": ("department_track",), "company_name": ("company_name", "company"),
    "company_domain": ("website_domain", "company_domain", "domain"),
    "email": ("email", "normalized_email"), "email_source": ("email_source",),
    "email_status": ("email_status",), "phone": ("phone_number", "phone"),
    "country": ("location_country", "country"), "extra": ("other_extra_info",),
    "source_platform": ("source_platform",), "signal_category": ("signal_category",),
    "evidence_snippet": ("exact_evidence_snippet", "evidence_snippet"),
    "audit_fact": ("website_audit_fact", "audit_fact"), "source_url": ("source_url",),
    "person_fingerprint": ("person_fingerprint",), "lead_score": ("lead_score",),
    "verified_at": ("verified_at", "email_verified_at"), "extracted_at": ("extracted_at",),
}
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}")
_EXTRA_RE = re.compile(r"^\s*([A-Za-z]+)\s*[=:]\s*(.*?)\s*$")


class RowError(ValueError):
    """The row cannot be imported. Messages never contain row data."""


def normalize_header(header):
    return re.sub(r"[^a-z0-9]+", "_", str(header or "").strip().lower()).strip("_")


def parse_extra(text):
    """E2: pipe-delimited 'Key=Value' pairs; only Region, MX, MetaPixel, CAPI, SpeedMs are kept."""
    wanted = {k.lower(): k for k in EXTRA_KEYS}
    out = {}
    for part in str(text or "").split("|"):
        match = _EXTRA_RE.match(part)
        if match and match.group(1).lower() in wanted:
            out[wanted[match.group(1).lower()]] = match.group(2)
    if "SpeedMs" in out and not out["SpeedMs"].isdigit():
        del out["SpeedMs"]
    return out


def email_of(headers, values):
    """Just the lowercased email cell of a row (by header name), or None."""
    cells = {normalize_header(h): str(v).strip() for h, v in zip(headers, values)}
    return next((cells[a].lower() for a in FIELD_HEADERS["email"] if cells.get(a)), None)


def map_tier(email_source, email_status):
    """X8: TIER_1_DIRECT / TIER_2_PATTERN / TIER_3_CATCHALL; the most cautious signal wins."""
    blob = f"{normalize_header(email_source)} {normalize_header(email_status)}"
    if re.search(r"unverified|not_verified|invalid|bounce|risky", blob):
        return None
    if re.search(r"catch|accept_all|tier_3", blob):
        return TIER_3
    if re.search(r"pattern|guess|tier_2", blob):
        return TIER_2
    if re.search(r"direct|smtp_safe|verified|tier_1", blob):
        return TIER_1
    return None


def compute_fingerprint(full_name, company_domain):
    """MA2: same human + same company -> same fingerprint, whatever email they use."""
    name = re.sub(r"[^a-z0-9]", "", str(full_name or "").lower())
    domain = domain_of(company_domain)
    if not name or not domain:
        return None
    return hashlib.sha256(f"{name}|{domain}".encode("utf-8")).hexdigest()


def parse_timestamp(text):
    try:
        value = datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def is_stale(verified_at, now):
    """X3: verified more than 21 days ago."""
    return verified_at is not None and now - verified_at > timedelta(days=STALE_AFTER_DAYS)


def map_row(headers, values):
    """Header-name mapping (S1). Raises RowError for rows that must go to the dead letter."""
    cells = {normalize_header(h): str(v).strip() for h, v in zip(headers, values)}
    lead = {}
    for field, aliases in FIELD_HEADERS.items():
        lead[field] = next((cells[a] for a in aliases if cells.get(a)), None)
    email = (lead["email"] or "").lower()
    if not email:
        raise RowError("missing email")
    if not _EMAIL_RE.fullmatch(email):
        raise RowError("invalid email format")
    tier = map_tier(lead["email_source"], lead["email_status"])
    if tier is None:
        raise RowError("unknown verification tier")
    extra = parse_extra(lead["extra"])
    signals = "|".join(f"{k}={extra[k]}" for k in ("MetaPixel", "CAPI", "SpeedMs") if k in extra)
    domain = domain_of(lead["company_domain"]) or None
    lead.update(
        email_lower=email, company_domain=domain, verification_tier=tier,
        country_iso2=normalize_country(lead["country"]), state_or_city=extra.get("Region"),
        mx_hint=extra.get("MX"),
        audit_fact=" ".join(p for p in (lead["audit_fact"], f"[{signals}]" if signals else "") if p) or None,
        person_fingerprint=lead["person_fingerprint"] or compute_fingerprint(lead["full_name"], domain),
        lead_score=int(lead["lead_score"]) if str(lead["lead_score"] or "").isdigit() else 0,
        verified_at=parse_timestamp(lead["verified_at"]) if lead["verified_at"] else None,
        extracted_at=parse_timestamp(lead["extracted_at"]) if lead["extracted_at"] else None)
    return lead


def initial_status(verified_at, now):
    """X3: STALE_REVERIFY_REQUIRED when the sheet says it was verified > 21 days ago."""
    return STALE if is_stale(verified_at, now) else "NEW"
