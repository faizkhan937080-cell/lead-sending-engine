"""Stage 2 helpers (C4, MA5). One job: resolve nested {a|b|c} spintax and fill %variables%.

Spintax is resolved first, variables are substituted afterwards, so lead data is never
interpreted as spintax. Anything unbalanced is left in place for the L6 render guard to block.
"""
import random
import re

_INNER = re.compile(r"\{([^{}]*)\}")
_VAR = re.compile(r"%([a-z_]+)%")


def resolve(template, rng):
    """Innermost-first resolution, so {a|{b|c}} works. Bounded to stop pathological input."""
    text = str(template)
    for _ in range(200):
        text, hits = _INNER.subn(lambda m: rng.choice(m.group(1).split("|")), text, count=1)
        if not hits:
            break
    return text


def substitute(text, values):
    """Replace %name% with values[name]; unknown names stay so the guard can flag them."""
    return _VAR.sub(lambda m: str(values[m.group(1)]) if values.get(m.group(1)) is not None
                    else m.group(0), text)


def render(template, values, seed=None):
    rng = random.Random(seed)
    return substitute(resolve(template, rng), values)
