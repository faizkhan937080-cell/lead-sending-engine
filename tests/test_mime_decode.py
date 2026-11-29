import base64
from email.message import EmailMessage

from inbox.mime_decode import MAX_BODY_BYTES, decode, all_addresses
from tests.mail_kit import quoted_reply, raw


def test_ma6_two_strings_are_different():
    body = quoted_reply("Thanks, forwarding this to my colleague at Zeta Corp.")
    inbound = decode(raw("jane@co1.example", "faiz@gmail.example", "Re: Hi", body))
    assert inbound.visible_reply == "Thanks, forwarding this to my colleague at Zeta Corp."
    assert "stop" in inbound.full_body.lower() and "wrote:" in inbound.full_body


def test_headers_threading_ids_and_subject_are_read():
    inbound = decode(raw("Jane <Jane@Co1.example>", "f@x.example", "Re:  Hi\n there".replace("\n", ""), "ok",
                         Message_ID="<m1@co1.example>", In_Reply_To="<o1@gmail.example>",
                         References="<a@x.example> <o1@gmail.example>"))
    assert inbound.from_addr == "jane@co1.example" and inbound.message_id == "<m1@co1.example>"
    assert inbound.in_reply_to == "<o1@gmail.example>" and inbound.references == ("<a@x.example>", "<o1@gmail.example>")


def test_os2_quoted_printable_and_base64_decode():
    qp = b"From: a@b.example\nSubject: x\nContent-Type: text/plain; charset=utf-8\n" \
         b"Content-Transfer-Encoding: quoted-printable\n\nCaf=C3=A9 sounds good\n"
    assert "Café sounds good" in decode(qp).visible_reply
    b64 = base64.b64encode("Interested — yes".encode()).decode()
    raw64 = ("From: a@b.example\nSubject: x\nContent-Type: text/plain; charset=utf-8\n"
             f"Content-Transfer-Encoding: base64\n\n{b64}\n").encode()
    assert "Interested — yes" in decode(raw64).visible_reply


def test_os2_non_utf8_and_unknown_charsets_never_crash():
    latin = b"From: a@b.example\nSubject: x\nContent-Type: text/plain; charset=iso-8859-1\n\nCaf\xe9 ok\n"
    assert "Caf" in decode(latin).visible_reply
    odd = b"From: a@b.example\nSubject: x\nContent-Type: text/plain; charset=x-no-such-charset\n\nHello \xff there\n"
    assert "Hello" in decode(odd).visible_reply
    assert decode(b"garbage without headers").visible_reply is not None


def test_html_only_mail_is_converted_to_text():
    msg = EmailMessage()
    msg["From"], msg["Subject"] = "a@b.example", "x"
    msg.set_content("<html><body><p>Yes <b>please</b></p></body></html>", subtype="html")
    assert "Yes" in decode(msg.as_bytes()).visible_reply and "<" not in decode(msg.as_bytes()).visible_reply


def test_body_is_capped_at_20kb():
    inbound = decode(raw("a@b.example", "c@d.example", "x", "word " * 20000))
    assert len(inbound.full_body) <= MAX_BODY_BYTES


def test_all_addresses_includes_cc_and_reply_to():
    inbound = decode(raw("a@b.example", "c@d.example", "x", "hi", Cc="Boss <boss@co9.example>", Reply_To="r@z.example"))
    assert {"a@b.example", "c@d.example", "boss@co9.example", "r@z.example"} <= all_addresses(inbound)
