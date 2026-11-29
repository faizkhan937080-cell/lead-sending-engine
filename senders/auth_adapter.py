"""Stage-0 mailbox auth (G1-G4, E1, R2). One job: SMTP/IMAP profiles, login, error classes.

APP_PASSWORD only: SMTP 587 + STARTTLS, IMAP 993 SSL, for Gmail, Workspace, Zoho and Yahoo.
@outlook.com-style mailboxes are refused here (E1); Microsoft waits for XOAUTH2 (G6, Wave 2).
EHLO uses the sender's own domain so the runner's hostname never leaks (IP2).
"""
import imaplib
import smtplib

SOCKET_TIMEOUT_S = 20            # R2
THROTTLE_HOURS = 6               # MA3
PROFILES = {
    "gmail": ("smtp.gmail.com", "imap.gmail.com"),
    "google_workspace": ("smtp.gmail.com", "imap.gmail.com"),
    "zoho": ("smtp.zoho.com", "imap.zoho.com"),
    "yahoo": ("smtp.mail.yahoo.com", "imap.mail.yahoo.com"),
}
MICROSOFT_DOMAINS = ("outlook.com", "hotmail.com", "live.com", "msn.com", "office365.com")


class AuthConfigError(ValueError):
    """The mailbox cannot be used in APP_PASSWORD mode."""


def domain_of(address):
    return str(address).rsplit("@", 1)[-1].strip().lower()


def profile_for(provider, email, auth_type="APP_PASSWORD"):
    """(smtp_host, imap_host); raises AuthConfigError for Microsoft or unknown providers."""
    key = str(provider or "").strip().lower()
    if auth_type != "APP_PASSWORD":
        raise AuthConfigError("only APP_PASSWORD is supported in Stage 0")
    if key in ("microsoft365", "outlook") or domain_of(email) in MICROSOFT_DOMAINS:
        raise AuthConfigError("Microsoft mailboxes need XOAUTH2 (Wave 2), not APP_PASSWORD")
    if key not in PROFILES:
        raise AuthConfigError(f"unsupported provider: {key or 'none'}")
    return PROFILES[key]


def connect_smtp(sender_email, provider, password, factory=smtplib.SMTP, auth_type="APP_PASSWORD"):
    """Logged-in SMTP connection (587, TLS, 20 s timeout). Caller must .quit()."""
    host, _ = profile_for(provider, sender_email, auth_type)
    server = factory(host, 587, timeout=SOCKET_TIMEOUT_S, local_hostname=domain_of(sender_email))
    try:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(sender_email, password)
    except Exception:
        try:
            server.close()
        except Exception:
            pass
        raise
    return server


def classify(exc):
    """'AUTH' (534/535), 'THROTTLE' (421/454), 'RECIPIENT' (550-554), 'TRANSIENT' or 'UNKNOWN'."""
    code = getattr(exc, "smtp_code", None)
    if isinstance(exc, smtplib.SMTPAuthenticationError) or code in (534, 535):
        return "AUTH"
    if code in (421, 454):
        return "THROTTLE"
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "RECIPIENT"
    if code in (550, 551, 552, 553, 554):
        return "RECIPIENT"
    if isinstance(exc, (smtplib.SMTPServerDisconnected, TimeoutError, OSError)) or \
            (isinstance(code, int) and 400 <= code < 500):
        return "TRANSIENT"
    return "UNKNOWN"


def imap_append_sent(sender_email, provider, password, raw_bytes, factory=imaplib.IMAP4_SSL,
                     folder="Sent"):
    """E5: copy a sent message into the Sent folder (only for mailboxes that do not auto-save)."""
    _, host = profile_for(provider, sender_email)
    box = factory(host, 993, timeout=SOCKET_TIMEOUT_S)
    try:
        box.login(sender_email, password)
        box.append(folder, "\\Seen", None, raw_bytes)
    finally:
        try:
            box.logout()
        except Exception:
            pass
