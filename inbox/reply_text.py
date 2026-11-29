"""Visible reply extractor (OS1, MA6). One job: the text the human actually typed.

Cuts "On ... wrote:" blocks, '>' quotes, Outlook "From/Sent/To/Subject" blocks, forwarded text,
signatures and "Sent from my phone" lines. Used ONLY to classify intent, so our own quoted footer
(with its opt-out sentence) can never look like an opt-out. Equivalent of EmailReplyParser.parse_reply.
"""
import re

_WROTE = re.compile(r"^\s*(on|le|el|am)\b.{0,200}\b(wrote|a écrit|escribió|schrieb):?\s*$", re.I)
_ON_START = re.compile(r"^\s*(on|le|el|am)\s.{5,200}[,\d].*$", re.I)
_WRAPPED = re.compile(r"^\s*(wrote|a écrit|escribió|schrieb):?\s*$", re.I)
_CUT = (
    re.compile(r"^\s*-{2,}\s*(original message|forwarded message|reply above)", re.I),
    re.compile(r"^\s*_{5,}\s*$"),
    re.compile(r"^\s*begin forwarded message", re.I),
    re.compile(r"^\s*-- ?$"),
    re.compile(r"^\s*sent from my \w+", re.I),
    re.compile(r"^\s*get outlook for \w+", re.I),
)
_HEADER = re.compile(r"^\s*(from|de|von):\s+\S", re.I)
_HEADER_NEXT = re.compile(r"^\s*(sent|date|to|subject|cc|envoy|gesendet):", re.I)


def _is_header_block(lines, i):
    return bool(_HEADER.match(lines[i])) and any(_HEADER_NEXT.match(x) for x in lines[i + 1:i + 5])


def _wrote_marker(lines, i):
    line = lines[i]
    if _WROTE.match(line):
        return 1
    if _ON_START.match(line) and i + 1 < len(lines) and _WRAPPED.match(lines[i + 1]):
        return 2
    return 0


def parse_reply(body):
    """Visible part of an email body (plain text)."""
    lines, kept, i = str(body or "").replace("\r\n", "\n").split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        if any(p.match(line) for p in _CUT) or _is_header_block(lines, i):
            break
        span = _wrote_marker(lines, i)
        if span:
            i += span
            while i < len(lines) and not lines[i].strip():
                i += 1
            if i < len(lines) and lines[i].lstrip().startswith(">"):    # bottom-posted: keep text after quote
                while i < len(lines) and (not lines[i].strip() or lines[i].lstrip().startswith(">")):
                    i += 1
                continue
            break                                                        # everything after is the quote
        if not line.lstrip().startswith(">"):
            kept.append(line)
        i += 1
    return "\n".join(kept).strip()
