"""Zero-PII structured logger. One job: emit masked log lines.

Everything printed passes through mask(): emails, URL credentials, bearer
tokens, key=value secrets and long token-like strings never reach output.
Failures print one 3-field diagnostic:  [FAIL] module | error | line
"""
import json
import re
import sys
import time

_KV_SECRET = re.compile(
    r"(?i)\b(password|passwd|pwd|token|secret|api[_-]?key|access[_-]?key|"
    r"authorization|fernet_master_key|database_url)\b(\s*[=:]\s*)\S+")
_URL_CREDS = re.compile(r"(\w+://)[^/\s:@]+:[^@\s]+@")
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]{8,}")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_LONG_TOKEN = re.compile(r"(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-]{24,}={0,2}")
_SECRET_KEY = re.compile(r"(?i)pass|secret|token|key|auth|cred|dsn|url|email")


def _token_repl(match):
    text = match.group(0)
    has_digit = any(c.isdigit() for c in text)
    has_alpha = any(c.isalpha() for c in text)
    return "[token]" if has_digit and has_alpha else text


def mask(text):
    """Return text with emails, credentials and token-like strings removed."""
    text = _BEARER.sub(r"\1 ***", str(text))  # before key=value, or "Authorization: Bearer x" leaks x
    text = _KV_SECRET.sub(r"\1\2***", text)
    text = _URL_CREDS.sub(r"\1***@", text)
    text = _EMAIL.sub("[email]", text)
    return _LONG_TOKEN.sub(_token_repl, text)


def _emit(level, module, msg, fields, stream):
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "level": level, "module": module, "msg": mask(msg)}
    for key, value in fields.items():
        if _SECRET_KEY.search(key):
            record[key] = "***"
        elif isinstance(value, (int, float, bool)) or value is None:
            record[key] = value
        else:
            record[key] = mask(value)
    print(json.dumps(record), file=stream or sys.stderr)


class Logger:
    """Structured logger bound to one module name."""

    def __init__(self, module, stream=None):
        self.module = module
        self.stream = stream

    def info(self, msg, **fields):
        _emit("INFO", self.module, msg, fields, self.stream)

    def warning(self, msg, **fields):
        _emit("WARNING", self.module, msg, fields, self.stream)

    def error(self, msg, **fields):
        _emit("ERROR", self.module, msg, fields, self.stream)


def get_logger(module, stream=None):
    return Logger(module, stream)


def fail(module, error, line=None, stream=None):
    """Print one masked diagnostic: [FAIL] module | error | line."""
    if isinstance(error, BaseException):
        tb = error.__traceback__
        while tb is not None and tb.tb_next is not None:
            tb = tb.tb_next
        if line is None and tb is not None:
            line = tb.tb_lineno
        error = f"{type(error).__name__}: {error}"
    clean = " ".join(mask(error).split())[:200]
    print(f"[FAIL] {module} | {clean} | {line if line is not None else '?'}",
          file=stream or sys.stderr)
