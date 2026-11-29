"""Fernet credential vault (G5/X10). One job: encrypt/decrypt stored secrets.

Fernet = AES-128-CBC + HMAC-SHA256. The key is the FERNET_MASTER_KEY env var;
it is never logged or stored. Plaintext is rejected before any DB write.
"""
import base64
import os

from cryptography.fernet import Fernet, InvalidToken

ENV_KEY = "FERNET_MASTER_KEY"
TOKEN_PREFIX = "gAAAAA"  # every Fernet token starts with this (version byte 0x80)
_MIN_TOKEN_BYTES = 73    # version(1) + timestamp(8) + iv(16) + block(16) + hmac(32)


class VaultError(Exception):
    """Vault failure. Messages never contain keys or plaintext."""


def generate_key():
    """Return a new random master key (store it as a GitHub Secret)."""
    return Fernet.generate_key().decode()


def _fernet(key=None):
    key = key or os.environ.get(ENV_KEY)
    if not key:
        raise VaultError(f"{ENV_KEY} is missing")
    try:
        return Fernet(key)
    except (ValueError, TypeError):
        raise VaultError(f"{ENV_KEY} is not a valid Fernet key") from None


def encrypt(plaintext, *, key=None):
    """Encrypt a non-empty string; returns a URL-safe token string."""
    if not isinstance(plaintext, str) or not plaintext:
        raise VaultError("plaintext must be a non-empty string")
    return _fernet(key).encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt(token, *, key=None):
    """Decrypt a token made by encrypt(); a wrong key or bad token fails cleanly."""
    if not is_encrypted(token):
        raise VaultError("value is not an encrypted token")
    try:
        return _fernet(key).decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken:
        raise VaultError("decryption failed: wrong key or corrupted token") from None


def is_encrypted(value):
    """True if value is shaped like a Fernet token (not proof it decrypts)."""
    if not isinstance(value, str) or not value.startswith(TOKEN_PREFIX):
        return False
    try:
        raw = base64.urlsafe_b64decode(value.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return False
    return len(raw) >= _MIN_TOKEN_BYTES and raw[0] == 0x80


def require_encrypted(value, field="credentials"):
    """Guard for DB writes: refuse anything that is not an encrypted token."""
    if not is_encrypted(value):
        raise VaultError(f"plaintext write rejected for {field}")
    return value
