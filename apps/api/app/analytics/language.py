"""Words in review texts, and whether a text is English.

The list that judges opinions knows English words only, and some of them are
everyday words elsewhere: German "die" and "war" (the, was) count as very
negative. So a text must look English before that list may judge it. Small words
decide, because nearly every sentence has some and few languages share them.
"""

import re
import unicodedata

# English words that say nothing about a theme on their own.
ENGLISH = frozenset(
    """a about after again all also am an and any are as at be because been before being but by can
    could did do does doing don down each even ever every few for from further get gets getting go
    goes going got had has have having he her here hers him his how i if in into is it its itself
    just like made make many me more most much my myself no nor not now of off on once one only or
    other our ours out over own really same she should so some such than that the their theirs them
    then there these they thing things this those through to too under until up us use used using
    very was way we well were what when where which while who whom why will with would you your
    yours i'm i've i'd it's that's don't didn't doesn't isn't wasn't won't can't couldn't wouldn't
    im ive bit lot two product item bought buy order ordered""".split()  # noqa: SIM905
)
# Small words of other languages, without those that English also uses a lot.
OTHER = (
    frozenset(
        """der die das den dem ist sind war und nicht sehr ein eine einen mit für auf ich wir auch
    aber nach bei von wie nur noch leider gut habe wurde zu zum zur
    le la les des est et très tres une pas avec je ce cette qui que dans mais sur mon
    el los las muy pero por para es está esta como hay todo bien un una del lo mi se
    il di che non sono molto questo della sono anche ma
    não nao muito uma com mais bem os
    het een niet zeer erg goed maar voor ook heel dit
    hai hain tha thi nahi nahin bahut bohot accha acha achha koi kuch aur mein bhi kya yeh ye wala
    kharab ekdum bilkul ka ke ki ko
    है हैं का के की को में और यह ये था थी नहीं बहुत से पर भी""".split()  # noqa: SIM905
    )
    - ENGLISH
)

# Vowel signs in Indian scripts are marks, not letters, but belong to the word.
_MARKS = "".join(
    chr(code) for code in range(0x300, 0x10000) if unicodedata.category(chr(code)) in ("Mn", "Mc")
)
_LETTERS = rf"(?:[^\W\d_][{_MARKS}\u200c\u200d]*)+"
_WORD = re.compile(rf"{_LETTERS}(?:['’]{_LETTERS})?")


def words(text: str) -> list[str]:
    return [word.lower().replace("’", "'") for word in _WORD.findall(text)]


def is_english(text: str) -> bool | None:
    """None when no word tells, as in "Great mug"."""
    letters = [letter for letter in text if letter.isalpha()]
    latin = sum(ord(letter) < 0x250 for letter in letters)
    if 2 * latin < len(letters):
        return False
    found = words(text)
    english = sum(word in ENGLISH for word in found)
    other = sum(word in OTHER for word in found)
    return None if english == other == 0 else english > other


def terms(text: str) -> set[str]:
    """Words and pairs of neighbouring words, without the ones that say nothing."""
    found = words(text)
    ignored = ENGLISH | OTHER if is_english(text) is False else ENGLISH
    useful = [len(word) > (2 if word.isascii() else 1) and word not in ignored for word in found]
    single = {word for word, ok in zip(found, useful, strict=True) if ok}
    pairs = {
        f"{found[at]} {found[at + 1]}"
        for at in range(len(found) - 1)
        if useful[at] and useful[at + 1]
    }
    return single | pairs
