import pytest

from db import vault
from db.vault import VaultError


@pytest.fixture
def key():
    return vault.generate_key()


def test_round_trip(key):
    token = vault.encrypt("app-password-123", key=key)
    assert token != "app-password-123"
    assert vault.decrypt(token, key=key) == "app-password-123"


def test_round_trip_unicode(key):
    assert vault.decrypt(vault.encrypt("pässwörd-✓", key=key), key=key) == "pässwörd-✓"


def test_same_plaintext_gives_different_tokens(key):
    assert vault.encrypt("x1", key=key) != vault.encrypt("x1", key=key)


def test_wrong_key_fails_cleanly(key):
    token = vault.encrypt("secret-value", key=key)
    with pytest.raises(VaultError, match="wrong key"):
        vault.decrypt(token, key=vault.generate_key())


def test_missing_key_fails_for_encrypt_and_decrypt(monkeypatch, key):
    token = vault.encrypt("secret-value", key=key)
    monkeypatch.delenv("FERNET_MASTER_KEY", raising=False)
    with pytest.raises(VaultError, match="missing"):
        vault.encrypt("secret-value")
    with pytest.raises(VaultError, match="missing"):
        vault.decrypt(token)


def test_invalid_key_fails_without_leaking_it():
    with pytest.raises(VaultError) as err:
        vault.encrypt("secret-value", key="not-a-real-key")
    assert "not-a-real-key" not in str(err.value)


def test_key_is_read_from_env(monkeypatch, key):
    monkeypatch.setenv("FERNET_MASTER_KEY", key)
    assert vault.decrypt(vault.encrypt("from-env")) == "from-env"


@pytest.mark.parametrize("bad", ["", None, 123, b"bytes"])
def test_encrypt_rejects_empty_or_non_string(bad, key):
    with pytest.raises(VaultError):
        vault.encrypt(bad, key=key)


def test_decrypt_rejects_plaintext_and_corrupt_tokens(key):
    with pytest.raises(VaultError, match="not an encrypted token"):
        vault.decrypt("plain-text-password", key=key)
    token = vault.encrypt("secret-value", key=key)
    with pytest.raises(VaultError):
        vault.decrypt(token[:-4] + "AAAA", key=key)


def test_require_encrypted_rejects_plaintext_and_accepts_token(key):
    token = vault.encrypt("secret-value", key=key)
    assert vault.require_encrypted(token) == token
    for bad in ("hunter2", "", None, "gAAAAA-too-short"):
        with pytest.raises(VaultError, match="plaintext write rejected"):
            vault.require_encrypted(bad, field="sender_credentials_enc")


def test_error_messages_never_contain_plaintext(key):
    with pytest.raises(VaultError) as err:
        vault.decrypt(vault.encrypt("topsecret-value", key=key), key=vault.generate_key())
    assert "topsecret-value" not in str(err.value)
