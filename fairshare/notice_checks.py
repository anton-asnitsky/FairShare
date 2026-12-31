"""What the program itself checks in the words of a notice (BR17.6, BR17.14, BR17.15).

A draft of the AI is refused rather than repaired. The list is sometimes too strict, and that is safe:
the committee head can always write their own text, which only gets warnings.
"""

import re
import unicodedata
from collections.abc import Iterable

from fairshare.ai_assistant import NUMBER_WORDS
from fairshare.model import NoticeWarning
from fairshare.texts import units

MAX_DRAFT = 1000  # characters of a draft of the AI
MAX_NOTICE = 3000  # characters of an own text (BR17.14)

REFUSED_WORDS = (
    *("pay", "pays", "paid", "payer", "payment", "cost", "costs", "price", "share", "shares", "shared"),
    *("charge", "charges", "charged", "owner", "owners", "covered", "contract", "warranty", "clause", "bylaws"),
    *("paying", "bill", "bills", "billed", "billing", "fee", "fees", "money", "fund", "funds", "funded", "budget"),
    *("expense", "expenses", "insurance", "insured", "insurer", "tenant", "tenants", "landlord", "landlords"),
    *("reimburse", "reimbursed", "reimbursement", "hundred", "hundreds", "thousand", "thousands"),
)
REFUSED = re.compile(rf"\b(?:{'|'.join(REFUSED_WORDS)})\b", re.IGNORECASE)
CURRENCY = re.compile(
    r"\b(?:nis|ils|shekels?|agorot|agora|dollars?|euros?|pounds?|cents?|usd|eur|gbp)\b", re.IGNORECASE
)
# Also "evil.example/x" without its beginning, which Telegram shows as a link all the same.
LINK = re.compile(r"://|\bwww\b|\bhttps?\b|\w\.\w", re.IGNORECASE)

ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")
APARTMENT = r"(?:apartments?|flats?|apts?\.?)"
IN_WORDS = "|".join(NUMBER_WORDS)
# Between the word and its number, but never from one sentence into the next.
BETWEEN = r"[^\w.!?;\n]*(?:(?:numbers?|no|nr)\b\.?[^\w.!?;\n]*)?"
NUMBER_AFTER = rf"(?<!\w){APARTMENT}(?!\w){BETWEEN}(?:[0-9]{{1,2}}|{IN_WORDS})(?!\w)"
NTH_APARTMENT = rf"(?<!\w)(?:[0-9]{{1,2}}(?:st|nd|rd|th)|{'|'.join(ORDINALS)})\s+{APARTMENT}(?!\w)"
NAMED_APARTMENT = re.compile(f"{NUMBER_AFTER}|{NTH_APARTMENT}", re.IGNORECASE)
COUNTED_APARTMENT = re.compile(rf"(?<!\w)(?:{IN_WORDS})\s+{APARTMENT}(?!\w)", re.IGNORECASE)


def draft_problem(text: str, names: Iterable[str]) -> str | None:
    """Why a draft of the AI cannot be shown (BR17.6), in fixed words that may be logged. None if it can."""
    if not text.strip():
        return "it is empty"
    if units(text) > MAX_DRAFT:
        return "it is too long"
    # Other ways to write the same signs, and signs that nobody sees, must not hide a word.
    plain = "".join(sign for sign in unicodedata.normalize("NFKC", text) if unicodedata.category(sign) != "Cf")
    if any(sign.isnumeric() for sign in plain):
        return "it has a digit"
    if CURRENCY.search(plain) or any(unicodedata.category(sign) == "Sc" for sign in plain):
        return "it names money"
    if "@" in plain:
        return "it has an @ sign"
    if LINK.search(plain):
        return "it has a link"
    if NAMED_APARTMENT.search(plain) or COUNTED_APARTMENT.search(plain):
        return "it names an apartment"
    if _names_a_resident(plain, names):
        return "it names a resident"
    if REFUSED.search(plain):
        return "it has a word about who pays"
    return None


def _names_a_resident(text: str, names: Iterable[str]) -> bool:
    """Every part of a name counts, as a whole word with the same capitals: "sample" is not Ben Sample."""
    parts = {part for name in names for part in name.split()}
    return any(re.search(rf"(?<!\w){re.escape(part)}(?!\w)", text) for part in parts)


def warnings_for(text: str, has_emergency_word: bool) -> tuple[str, ...]:
    """What the committee head should know before sending their own text (BR17.15). Only the flows look for
    emergency words, before anything else (BR5.9), so they say whether there is one."""
    found = [
        (NoticeWarning.APARTMENT_NUMBER, NAMED_APARTMENT.search(text) is not None),
        (NoticeWarning.EMERGENCY_WORD, has_emergency_word),
    ]
    return tuple(str(warning) for warning, applies in found if applies)
