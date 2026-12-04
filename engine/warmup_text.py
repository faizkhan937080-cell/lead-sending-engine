"""Warm-up email text (G3, IP3). One job: a different, personal-sounding short note for every warm-up send.

Greeting uses the peer's first name; subject, opener, middle, closer and sign-off are each drawn from a pool,
so two sends are almost never alike. `used` (a set kept for one warm-up round) rejects an exact repeat.
Plain text only, no links, no sales words.
"""
SUBJECTS = (
    "notes from today", "quick update", "{checking in|following up}", "{this week|next week}", "that file",
    "re the plan", "small update", "tomorrow's schedule", "one thing to confirm", "{thanks|thank you}",
    "after our chat", "{quick|short} note", "on my side", "agenda for {tomorrow|friday}", "just a heads up",
    "update on the draft", "{lunch|call} timing", "got your message", "next steps", "a small change",
)
GREETINGS = ("Hi %n%,", "Hello %n%,", "Hey %n%,", "%n%,", "Hi %n% -", "{Good morning|Good afternoon} %n%,")
OPENERS = (
    "{Thanks for the update earlier|Appreciate the quick reply|Thanks for getting back to me}.",
    "{Just confirming|Quick note to confirm} that I received the {file|details|notes} you sent.",
    "I read through your message and {it all makes sense|the plan looks fine to me|I have no concerns}.",
    "{Hope your day is going well|Hope the week is going smoothly}.",
    "Following up on what we talked about {earlier|yesterday|this morning}.",
    "I went through the {draft|document|list} {last night|this morning|just now}.",
    "A short note so it does not get lost.",
    "{Good news|Quick update}: I finished my part.",
)
MIDDLES = (
    "{No changes needed|Everything looks right} from my side.",
    "I made one small edit and {left a note|marked it} where it changed.",
    "{The timing works for me|Your timing works for me}, {so we can go ahead|so no need to move anything}.",
    "I will {look at it again|double check it} {tomorrow|later today} and {tell you|let you know} if I find anything.",
    "{Nothing urgent|No rush at all}, {whenever it suits you is fine|take your time}.",
    "If {anything changes|something comes up}, just {say so|tell me} and I will adjust.",
    "I think {we are in good shape|we are on track}.",
)
CLOSERS = (
    "Let me know {if anything changes|when you have a minute}.", "Talk soon.", "Have a good {day|evening|week}.",
    "We can {pick it up from there|continue tomorrow}.", "That is all from me for now.", "Thanks again.", "",
)
SIGNOFFS = ("Thanks", "Best", "Regards", "Cheers", "Thank you", "Warm regards")


def _first(name):
    word = str(name or "").strip().split(" ")[0]
    return word[:1].upper() + word[1:] if word else ""


def compose(rng, sender_name, peer_name, used=None):
    """(subject, body). Never the same text twice while `used` holds the earlier ones."""
    from copy_engine.spintax import render
    pick = lambda pool: render(rng.choice(pool), {}, rng.random())
    for _ in range(20):
        parts = [pick(OPENERS), *(pick(MIDDLES) for _ in range(rng.choice((0, 1, 1, 2)))), pick(CLOSERS)]
        text = " ".join(p for p in parts if p)
        greeting = render(rng.choice(GREETINGS), {"n": _first(peer_name) or "there"}, rng.random())
        body = f"{greeting}\n\n{text}\n\n{pick(SIGNOFFS)},\n{_first(sender_name)}".rstrip()
        subject = pick(SUBJECTS)
        if used is None or (subject, body) not in used and body not in {b for _, b in used}:
            if used is not None:
                used.add((subject, body))
            return subject, body
    return subject, body


REPLIES = (
    "{Thanks|Thank you}, {got it|received}. {Sounds good|That works for me}.",
    "{Appreciate it|Thanks for sending this}. I will {take a look|go through it} {today|shortly}.",
    "{Noted|Understood}. {Talk soon|Speak soon}.",
    "{Got your note|Read your message}. {All fine on my side|No issues from me}.",
    "Thanks, that {helps|is clear}. {Will confirm tomorrow|Let me know if anything changes}.",
)


def reply_body(rng, sender_name):
    """1-2 short lines, a different mix each time."""
    from copy_engine.spintax import render
    lines = [render(rng.choice(REPLIES), {}, rng.random())]
    if rng.random() < 0.4:
        lines.append(render(rng.choice(CLOSERS), {}, rng.random()))
    return f"{' '.join(lines)}\n\n{_first(sender_name)}"


FOLLOWUPS = (
    "{Perfect|Great}, {thanks for confirming|that settles it}.", "{Good to hear|Glad that works}. {Talk soon|Speak soon}.",
    "{Thanks again|Appreciate it}. {Will update you if anything changes|Nothing more from me for now}.",
    "{Sounds good|All good}, {let us leave it there|that is all I needed}.",
)


def followup_body(rng, sender_name):
    """One short closing line for the second turn of a thread."""
    from copy_engine.spintax import render
    return f"{render(rng.choice(FOLLOWUPS), {}, rng.random())}\n\n{_first(sender_name)}"
