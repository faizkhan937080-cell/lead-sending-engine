import smtplib

import pytest

from ops import ntfy_client
from senders import auth_adapter as aa
from smoke_test.fakes import FakeSMTPServer


@pytest.mark.parametrize("provider,email,smtp", [
    ("gmail", "a@gmail.com", "smtp.gmail.com"), ("google_workspace", "a@corp.example", "smtp.gmail.com"),
    ("zoho", "a@corp.example", "smtp.zoho.com"), ("yahoo", "a@yahoo.com", "smtp.mail.yahoo.com")])
def test_profiles(provider, email, smtp):
    assert aa.profile_for(provider, email)[0] == smtp


@pytest.mark.parametrize("email", ["a@outlook.com", "a@hotmail.com", "a@live.com", "A@OUTLOOK.COM"])
def test_outlook_is_refused_in_app_password_mode(email):
    with pytest.raises(aa.AuthConfigError, match="XOAUTH2"):
        aa.profile_for("gmail", email)


def test_microsoft365_provider_and_xoauth2_are_reserved_for_wave_2():
    with pytest.raises(aa.AuthConfigError):
        aa.profile_for("microsoft365", "a@corp.example")
    with pytest.raises(aa.AuthConfigError):
        aa.profile_for("gmail", "a@gmail.com", auth_type="XOAUTH2")
    with pytest.raises(aa.AuthConfigError):
        aa.profile_for("mystery", "a@corp.example")


def test_connect_uses_587_tls_20s_and_sender_domain_as_ehlo_name():
    seen = {}

    def factory(host, port, timeout=None, local_hostname=None):
        seen.update(host=host, port=port, timeout=timeout, hello=local_hostname)
        return FakeSMTPServer()(host, port, timeout, local_hostname)

    aa.connect_smtp("faiz@gmail.com", "gmail", "pw", factory)
    assert seen == {"host": "smtp.gmail.com", "port": 587, "timeout": 20, "hello": "gmail.com"}


def test_connect_refuses_outlook_before_touching_the_network():
    def boom(*a, **k):
        raise AssertionError("must not connect")

    with pytest.raises(aa.AuthConfigError):
        aa.connect_smtp("a@outlook.com", "gmail", "pw", boom)


@pytest.mark.parametrize("exc,kind", [
    (smtplib.SMTPAuthenticationError(535, b"bad"), "AUTH"), (smtplib.SMTPAuthenticationError(534, b"x"), "AUTH"),
    (smtplib.SMTPResponseException(421, b"slow"), "THROTTLE"), (smtplib.SMTPResponseException(454, b"x"), "THROTTLE"),
    (smtplib.SMTPRecipientsRefused({"a": (550, b"no")}), "RECIPIENT"), (smtplib.SMTPResponseException(553, b"x"), "RECIPIENT"),
    (smtplib.SMTPServerDisconnected("gone"), "TRANSIENT"), (TimeoutError(), "TRANSIENT"),
    (smtplib.SMTPResponseException(451, b"try later"), "TRANSIENT"), (ValueError("x"), "UNKNOWN")])
def test_classify(exc, kind):
    assert aa.classify(exc) == kind


def test_login_failure_closes_the_connection_and_reraises():
    closed = []
    server = FakeSMTPServer(fail_with=("login", smtplib.SMTPAuthenticationError(535, b"bad")))
    server.close = lambda: closed.append(1)
    with pytest.raises(smtplib.SMTPAuthenticationError):
        aa.connect_smtp("faiz@gmail.com", "gmail", "pw", server)
    assert closed == [1]


def test_imap_append_uses_993_ssl_and_always_logs_out():
    calls = []

    class Box:
        def __init__(self, host, port, timeout=None):
            calls.append(("open", host, port, timeout))

        def login(self, u, p):
            calls.append("login")

        def append(self, folder, flags, date, raw):
            calls.append(("append", folder, raw))

        def logout(self):
            calls.append("logout")

    aa.imap_append_sent("a@corp.example", "zoho", "pw", b"raw", factory=Box)
    assert calls[0] == ("open", "imap.zoho.com", 993, 20) and calls[-1] == "logout"
    assert ("append", "Sent", b"raw") in calls


class Reply:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_ntfy_is_zero_pii_with_valid_topic_and_15s_timeout():
    sent = {}

    def opener(request, timeout):
        sent.update(url=request.full_url, timeout=timeout, headers=dict(request.header_items()), body=request.data)
        return Reply()

    topic = "a1B2c3D4e5F6g7H8i9J0k1L2"
    assert ntfy_client.urgent("Sender paused", "Sender 3 login refused", env={"NTFY_TOPIC": topic}, opener=opener)
    assert sent["url"] == "https://ntfy.sh/" + topic and sent["timeout"] == 15
    assert sent["headers"]["Priority"] == "5"


@pytest.mark.parametrize("topic", [None, "", "short", "has-dash-24-chars-long-xx", "a" * 25])
def test_ntfy_needs_a_random_24_char_topic(topic):
    assert ntfy_client.notify("t", "m", env={"NTFY_TOPIC": topic}, opener=lambda *a, **k: Reply()) is False


def test_ntfy_failure_never_raises():
    def opener(request, timeout):
        raise OSError("down")

    assert ntfy_client.notify("t", "m", env={"NTFY_TOPIC": "a" * 24}, opener=opener) is False
