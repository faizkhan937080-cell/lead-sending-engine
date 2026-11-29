"""Clean primary-inbox MIME (IP2, E5). One job: Draft -> a pure text/plain EmailMessage.

Domain-aligned Message-ID <uuid4hex@sender_domain> (no runner hostname anywhere), no X-Mailer,
no List-Unsubscribe. Follow-ups MUST thread: 'Re: <exact email-1 subject>' + In-Reply-To +
References, or ThreadingError is raised and nothing is built.
"""
import uuid
from email.message import EmailMessage
from email.utils import formataddr, formatdate


class ThreadingError(ValueError):
    """A follow-up was built without correct threading."""


def sender_domain(address):
    return address.rsplit("@", 1)[-1].strip().lower()


def new_message_id(from_address):
    """IP2: planned before sending so it can be written ahead (L7)."""
    return f"<{uuid.uuid4().hex}@{sender_domain(from_address)}>"


def build_message(from_address, from_name, to_address, subject, body_text, message_id,
                  first_subject=None, parent_ids=(), extra_headers=None):
    """parent_ids = Message-IDs of earlier touches, oldest first (empty for Email 1)."""
    if parent_ids or first_subject:
        if not (first_subject and parent_ids):
            raise ThreadingError("follow-up needs first_subject and parent_ids")
        if subject != f"Re: {first_subject}":
            raise ThreadingError("follow-up subject must be 'Re: ' + exact Email 1 subject")
    elif str(subject).lower().lstrip().startswith(("re:", "fwd:")):
        raise ThreadingError("Email 1 must not start with Re:/Fwd:")
    msg = EmailMessage()
    msg["From"] = formataddr((from_name, from_address)) if from_name else from_address
    msg["To"] = to_address
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = message_id
    if parent_ids:
        msg["In-Reply-To"] = parent_ids[-1]
        msg["References"] = " ".join(parent_ids)
    for key, value in (extra_headers or {}).items():
        msg[key] = value
    msg.set_content(body_text, subtype="plain", charset="utf-8")
    return msg
