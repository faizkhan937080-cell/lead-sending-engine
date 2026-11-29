"""Intent classifier (OS1). One job: POSITIVE / QUESTION / OPT_OUT / UNCERTAIN from visible_reply.

Only the text the person typed is ever passed in, so our own quoted footer cannot look like an opt-out.
Opt-out is checked first and always wins. No email text is logged.
"""
import re

_OPT_OUT = re.compile(
    r"\b(unsubscribe|opt[- ]?out|remove me|take me off|stop (emailing|contacting|sending|messaging)|"
    r"do not (contact|email)|don'?t (contact|email)|not interested|no longer interested|no,? thanks?|"
    r"leave me alone|never contact|delete my (data|email|details)|stop\s*(please|now)?\s*[.!]?$)", re.I | re.M)
_POSITIVE = re.compile(
    r"\b(interested|sounds good|sounds great|let'?s (talk|chat|connect|do it|schedule)|happy to|"
    r"send (me|it|over)|book|schedule|yes\b|sure\b|go ahead|tell me more|i'?d like|would love|works for me|"
    r"free (on|at|this|next)|available|call me|lets connect)", re.I)
_QUESTION = re.compile(r"\?|\b(how much|what is|what are|pricing|price|cost|how does|how do|can you|could you|"
                       r"do you (offer|have|work)|which|who are you)\b", re.I)


def classify(visible_reply):
    text = " ".join(str(visible_reply or "").split())
    if len(text) < 2:
        return "UNCERTAIN"
    if _OPT_OUT.search(visible_reply):
        return "OPT_OUT"
    if _POSITIVE.search(text):
        return "POSITIVE"
    if _QUESTION.search(text):
        return "QUESTION"
    return "UNCERTAIN"
