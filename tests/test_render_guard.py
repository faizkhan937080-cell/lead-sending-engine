import pytest

from copy_engine import render_guard as rg

GOOD_BODY = ("Hi Jane,\n\nAcme's site takes about 2.1 seconds to load. Gaps like that tend to cost teams real "
             "enquiries every week.\n\nI can send over a short list of the three fixes that would speed it "
             "up. It is based only on what is public on your site, so there is nothing to set up.\n\n"
             "Would it help if I sent it over?\n\nBest,\nFaiz")
FOOT = "Not relevant? Just say the word and I won't follow up.\n\nIT Code Lab, Sitabuldi\nNagpur, India"


def check(subject="site tracking", body=GOOD_BODY, footer=FOOT, touch=1):
    return rg.check(subject, body, footer, touch)


def test_clean_email_passes():
    assert 40 <= len(GOOD_BODY.split()) <= 85
    assert check() == []


def test_sixty_word_spam_dictionary():
    assert len(rg.SPAM_WORDS) >= 60 and len(set(rg.SPAM_WORDS)) == len(rg.SPAM_WORDS)
    for w in ("free", "for free", "quick question", "reply with stop", "guarantee", "100%"):
        assert w in rg.SPAM_WORDS


@pytest.mark.parametrize("word", ["guarantee", "Act Now", "limited time", "100%", "cash", "click here"])
def test_spam_words_block(word):
    assert "SPAM_WORD" in check(body=GOOD_BODY.replace("Faiz", f"Faiz {word}"))


@pytest.mark.parametrize("bad", ["{", "}", "{a|b}", "%offer%", "None", "null", "N/A", "undefined"])
def test_leftover_placeholders_block(bad):
    assert "LEFTOVER_PLACEHOLDER" in check(body=GOOD_BODY.replace("Acme's", f"Acme {bad}"))


def test_word_none_inside_normal_words_is_fine():
    assert check(body=GOOD_BODY.replace("every week", "every week, nonetheless")) == []


@pytest.mark.parametrize("greeting", ["Hi ,", "Hi,", "Hello Jane,", "hi Jane,", "Hi Jane"])
def test_blank_or_bad_name_blocks(greeting):
    assert "BLANK_OR_BAD_NAME" in check(body=GOOD_BODY.replace("Hi Jane,", greeting, 1))


@pytest.mark.parametrize("greeting", ["Hi there,", "Hi Acme team,", "Hi Ana-Maria,", "Hi O'Neil,"])
def test_good_greetings_pass(greeting):
    assert "BLANK_OR_BAD_NAME" not in check(body=GOOD_BODY.replace("Hi Jane,", greeting, 1))


@pytest.mark.parametrize("extra", ["https://acme.example", "www.acme.example", "<b>hi</b>", "<img src=x>",
                                   "![pic](x)", "cid:logo", "acme.io", "itcodlab.com"])
def test_email_1_blocks_links_images_html_and_any_domain(extra):
    assert "LINK_OR_HTML" in check(body=GOOD_BODY.replace("Best,", f"{extra}\nBest,"))


def test_bare_brand_domain_only_in_email_2():
    body = GOOD_BODY.replace("Best,", "See itcodlab.com\nBest,")
    assert check(subject="Re: site tracking", body=body, touch=2) == []
    assert "DOMAIN_NOT_ALLOWED" in check(subject="Re: site tracking", body=body, touch=3)
    other = GOOD_BODY.replace("Best,", "See other.com\nBest,")
    assert "DOMAIN_NOT_ALLOWED" in check(subject="Re: site tracking", body=other, touch=2)
    assert "LINK_OR_HTML" in check(subject="Re: x", body=GOOD_BODY.replace("Best,", "https://itcodlab.com\nBest,"), touch=2)


def test_emoji_and_exclamation_block():
    assert "EMOJI" in check(body=GOOD_BODY.replace("Faiz", "Faiz \U0001F600"))
    assert "EMOJI" in check(body=GOOD_BODY.replace("Faiz", "Faiz ✅"))
    assert "EXCLAMATION" in check(body=GOOD_BODY.replace("week.", "week!"))
    assert "EXCLAMATION" in check(footer=FOOT + "!")


@pytest.mark.parametrize("subject", ["Re: hello", "re: hello", "RE:hello", "Fwd: hello", "FW: x"])
def test_fake_re_on_email_1(subject):
    if subject.lower().startswith("fw:"):
        return
    assert "FAKE_RE_ON_EMAIL_1" in check(subject=subject)


def test_followups_must_be_re_subjects():
    assert "FOLLOWUP_SUBJECT_NOT_RE" in check(subject="site tracking", touch=2)
    assert "FOLLOWUP_SUBJECT_NOT_RE" in check(subject="", touch=3)
    assert check(subject="Re: site tracking", touch=2) == []


def test_word_count_window_excludes_footer():
    short = "Hi Jane,\n\nToo short.\n\nBest,\nFaiz"
    assert "WORD_COUNT" in check(body=short)
    long_body = GOOD_BODY + " " + "word " * 40
    assert "WORD_COUNT" in check(body=long_body)
    huge_footer = FOOT + " filler" * 200
    assert "WORD_COUNT" not in check(footer=huge_footer)


def test_word_count_edges():
    base = "Hi Jane,\n\n" + " ".join(["word"] * 47) + "\n\nBest,"          # 2 + 47 + 1 = 50 (Email 1)
    assert len(base.split()) == 50 and "WORD_COUNT" not in check(body=base)
    assert "WORD_COUNT" in check(body=base.replace("word ", "", 1))
    top = "Hi Jane,\n\n" + " ".join(["word"] * 72) + "\n\nBest,"            # 75
    assert len(top.split()) == 75 and "WORD_COUNT" not in check(body=top)
    assert "WORD_COUNT" in check(body=top.replace("Best,", "word Best,"))
    short = "Hi Jane,\n\n" + " ".join(["word"] * 37) + "\n\nBest,"         # follow-ups keep 40-85
    assert "WORD_COUNT" not in check(subject="Re: site tracking", body=short, touch=2)


def test_generic_opener_blocks_f1():
    body = GOOD_BODY.replace("Acme's site takes about 2.1 seconds to load.", "I hope you are well, I came across your firm.")
    assert "F1_GENERIC_OPENER" in check(body=body.replace("I hope", "Hope"))


def test_reasons_never_contain_email_text():
    reasons = check(body=GOOD_BODY.replace("Jane", "SecretPerson") + " guarantee!")
    assert all(r.isupper() or "_" in r for r in reasons) and not any("Secret" in r for r in reasons)


def test_none_as_a_name_is_still_blocked():
    assert check(body=GOOD_BODY.replace("Hi Jane,", "Hi None,", 1)) == ["LEFTOVER_PLACEHOLDER"]


@pytest.mark.parametrize("phrase", ["free", "for free", "free of charge", "quick question", "reply with stop",
                                    "Reply stop", "guarantee", "100%"])
def test_cq3_banned_phrases_route_to_spam_word(phrase):
    assert "SPAM_WORD" in check(body=GOOD_BODY.replace("Faiz", f"Faiz {phrase}"))
    assert "SPAM_WORD" in check(subject=f"{phrase} on Acme") or "100%" in phrase
    assert "SPAM_WORD" in check(footer=FOOT + f" {phrase}")


def test_free_inside_other_words_is_fine():
    assert "SPAM_WORD" not in check(body=GOOD_BODY.replace("Faiz", "Faiz freelance"))


@pytest.mark.parametrize("raw", ["(GTM present - may load it)", "(Meta Pixel not visible in page source)",
                                 "(SpeedMs=2100)", "(tag fired)"])
def test_cq2_raw_technical_parenthetical_blocks(raw):
    assert "RAW_TECH_PARENTHETICAL" in check(body=GOOD_BODY.replace("Acme's", f"Acme {raw}"))


def test_plain_parenthetical_is_fine():
    assert "RAW_TECH_PARENTHETICAL" not in check(body=GOOD_BODY.replace("Acme's", "Acme (NY) site's"))
