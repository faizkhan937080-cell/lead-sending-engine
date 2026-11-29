"""Tiny internal event bus (OS4). One job: let one module announce something and others react.

In-process only. Payloads are counts and codes - never addresses or message text (zero PII).
"""
from collections import defaultdict

_handlers = defaultdict(list)


def subscribe(event, handler):
    _handlers[event].append(handler)
    return handler


def unsubscribe(event, handler):
    if handler in _handlers[event]:
        _handlers[event].remove(handler)


def publish(event, **payload):
    """Call every handler; one failing handler never blocks the others. Returns how many ran OK."""
    ok = 0
    for handler in list(_handlers[event]):
        try:
            handler(event, payload)
            ok += 1
        except Exception:
            continue
    return ok
