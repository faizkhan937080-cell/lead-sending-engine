"""Builders for inbound test emails (no real addresses: *.example only)."""
from email.message import EmailMessage

FOOTER = "To stop receiving emails, reply stop and I will remove you."


def mail(from_addr, to, subject, body, **headers):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = from_addr, to, subject
    for name, value in headers.items():
        msg[name.replace("_", "-")] = value
    msg.set_content(body)
    return msg


def raw(from_addr, to, subject, body, **headers):
    return mail(from_addr, to, subject, body, **headers).as_bytes()


def quoted_reply(text, original_body="Hello there.\n\n" + FOOTER):
    quoted = "\n".join("> " + line for line in original_body.splitlines())
    return f"{text}\n\nOn Tue, 10 Mar 2026 at 15:00, Faiz <faiz@gmail.example> wrote:\n{quoted}\n"


def dsn(status="5.1.1", original_id="<orig1@gmail.example>", recipient="p1@co1.example", action="failed",
        sender="mailer-daemon@googlemail.example"):
    """A multipart/report delivery-status notice written out by hand (like Gmail sends)."""
    return (f"From: {sender}\nTo: faiz@gmail.example\nSubject: Delivery Status Notification (Failure)\n"
            "MIME-Version: 1.0\nContent-Type: multipart/report; report-type=delivery-status; boundary=BND\n\n"
            "--BND\nContent-Type: text/plain; charset=utf-8\n\nYour message could not be delivered.\n\n"
            f"--BND\nContent-Type: message/delivery-status\n\nReporting-MTA: dns; x.example\n\n"
            f"Final-Recipient: rfc822; {recipient}\nAction: {action}\nStatus: {status}\n"
            f"Diagnostic-Code: smtp; {status[0]}50 problem\n\n"
            f"--BND\nContent-Type: text/rfc822-headers\n\nMessage-ID: {original_id}\nFrom: faiz@gmail.example\n"
            f"To: {recipient}\nSubject: Hi\n\n--BND--\n").encode()
