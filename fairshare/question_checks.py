"""What the program itself reads in a question: the price (BR13.11) and other apartments (BR13.13).

The AI model only copies the words of a price. The number is read here, and anything that is not
clearly one price in shekels is refused, because a wrong price would give a wrong share.
"""

import re

from fairshare.ai_assistant import NUMBER_WORDS
from fairshare.cost_splitter import parse_price

NUMBER = re.compile(r"[0-9](?:[0-9.,]*[0-9])?")
CURRENCY = re.compile(r"₪|(?<![a-z])(?:nis|ils|shekels?)(?![a-z])", re.IGNORECASE)
CALLED = r"\s*(?:numbers?|no\.?|#)?\s*"
# Numbers that name something. An apartment has at most two digits, so "my apartment 4400" stays a price.
NOT_A_PRICE = re.compile(
    rf"\b(?:(?:apartments?|apts?\.?|flats?|units?){CALLED}[0-9]{{1,2}}(?![0-9]|[.,][0-9])"
    rf"|cases{CALLED}[0-9]{{1,9}}(?:\s*(?:,|and|or|&)\s*[0-9]{{1,9}})+(?![0-9]|[.,][0-9])"
    rf"|cases?{CALLED}[0-9]{{1,9}}(?![0-9]|[.,][0-9])"
    rf"|(?:clauses?|versions?){CALLED}[0-9]{{1,3}}(?:\.[0-9]{{1,3}})*(?![0-9]))",
    re.IGNORECASE,
)
# The number after "case" may be an amount after all, such as "in this case 500". Another amount is not used then.
MAYBE_A_PRICE = re.compile(
    rf"\bin\s+(?:\w+\s+)?case\s*[0-9]{{3,}}|\bcases?{CALLED}(?:[0-9]{{4,}}|[0-9]+\s*(?:{CURRENCY.pattern}))",
    re.IGNORECASE,
)
# Words and signs that change a number, or name other money.
ANOTHER_AMOUNT = re.compile(
    r"[$€£¥%]|\b(?:dollars?|euros?|pounds?|usd|eur|gbp|cents?|agorot|percent|hundreds?|thousands?|millions?|grand)\b",
    re.IGNORECASE,
)
CHANGES_A_NUMBER = "-\u2212\u2013\u2014+/*"
# Words that make a number a price for one apartment or one month, or one that is still to change. They count
# anywhere in the text: refusing too often is safe, and a wrong share is not.
NOT_THE_WHOLE_PRICE = re.compile(
    r"\b(?:per|each|every|apiece|vat|tax(?:es)?|plus|minus|twice|double|triple|half|times"
    r"|daily|weekly|monthly|quarterly|yearly|annual(?:ly)?"
    r"|(?:an?|one|the)\s+(?:day|week|month|quarter|year|piece)(?!\s+ago))\b"
    r"|[0-9]\s*(?:k|m|mln|pm|p/m)\b"
    rf"|[0-9]\s*(?:{CURRENCY.pattern})?\s*(?:for\s+|from\s+)?(?:an?|one)\s+"
    r"(?:apartment|flat|unit|resident|owner|person|head)\b",
    re.IGNORECASE,
)
# The one safe use: "every apartment pays, what is my part if the roof costs 4400?"
EVERYONE_PAYS = re.compile(
    r"\b(?:every|each)\s+(?:apartment|flat|unit|resident|owner)\s+pays\s*[,.;]"
    r"(?=\s*(?:so\s+)?(?:what|how\s+much)\b[^0-9]*\bif\b[^0-9]*\bcosts?\b)",
    re.IGNORECASE,
)

APARTMENT = r"(?:apartments?|apts?|flats?|units?|דירה|דירות)"
ONE_NUMBER = rf"(?:[0-9]{{1,2}}|{'|'.join(NUMBER_WORDS)})(?!\w)"
AFTER = re.compile(
    rf"(?<!\w){APARTMENT}\W*(?:(?:number|no|nr)\W*)?({ONE_NUMBER}(?:\s*(?:,|and|or|&|\+|to|-)\s*{ONE_NUMBER})*)",
    re.IGNORECASE,
)
BEFORE = re.compile(rf"(?<!\w)([0-9]{{1,2}})(?:st|nd|rd|th)\s+{APARTMENT}(?!\w)", re.IGNORECASE)


class UnclearPrice(Exception):
    """The text names something like a price that cannot be used safely."""


def read_price(text: str, copied: str | None) -> int | None:
    """The one price of the text in agorot, or None if it names none."""
    is_doubtful, text = MAYBE_A_PRICE.search(text), NOT_A_PRICE.sub(" ", text)
    if any(sign.isnumeric() and sign not in "0123456789" for sign in text):
        raise UnclearPrice
    amounts = _amounts(text)
    if amounts and is_doubtful:
        raise UnclearPrice
    if not amounts and copied is None and not ANOTHER_AMOUNT.search(text):
        return None
    price = parse_price(CURRENCY.sub(" ", copied or "").strip())
    if price is None or amounts != {price}:
        raise UnclearPrice  # not copied, copied in part, or two different ones
    return price


def _amounts(text: str) -> set[int]:
    changes = ANOTHER_AMOUNT.search(text) or NOT_THE_WHOLE_PRICE.search(EVERYONE_PAYS.sub(" ", text))
    if changes and NUMBER.search(text):
        raise UnclearPrice
    text, found = CURRENCY.sub(" ", text), set()
    for match in NUMBER.finditer(text):
        around = text[: match.start()][-1:], text[match.end() :][:1]
        amount = parse_price(match[0])
        if amount is None or any(sign in CHANGES_A_NUMBER or sign.isalnum() for sign in around if sign):
            raise UnclearPrice  # such as 4k, -4400 or 3x4400
        found.add(amount)
    return found


def names_another_apartment(text: str, own: int, place: int | None) -> bool:
    """Whether a text names an apartment that is neither the resident's own nor the place of the fault."""
    named = [number for match in AFTER.finditer(text) for number in re.findall(ONE_NUMBER, match[1], re.IGNORECASE)]
    named += BEFORE.findall(text)
    return any(_as_number(name) not in (own, place) for name in named)


def _as_number(name: str) -> int:
    return int(name) if name.isdigit() else NUMBER_WORDS.index(name.lower()) + 1
