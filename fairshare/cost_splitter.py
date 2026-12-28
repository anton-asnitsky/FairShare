"""CostSplitter: exact money in whole agorot. It knows nothing about cases and saves nothing."""

import re
from collections.abc import Collection, Mapping
from enum import StrEnum

from fairshare.model import MAX_PRICE

PRICE = re.compile(r"(?P<whole>[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.(?P<cents>[0-9]{1,2}))?")
SHARE_LINE = re.compile(r"(?P<apartment>[0-9]{1,9})\s*:\s*(?P<amount>.+)")


class SplitProblem(Exception):
    """The shares would not be right, so nothing may be saved (BR9.3)."""


class LineProblem(StrEnum):
    NOT_READ = "notRead"
    NO_SUCH_APARTMENT = "noSuchApartment"
    TWICE = "twice"


class UnreadableShares(Exception):
    """A typed line of changed shares cannot be used (BR9.8)."""

    def __init__(self, problem: LineProblem, line: str) -> None:
        super().__init__(problem)
        self.problem = problem
        self.line = line


def parse_price(text: str) -> int | None:
    """The typed price in agorot, or None if the format is not accepted (BR9.1). A price is never 0."""
    return parse_amount(text) or None


def parse_shares(text: str) -> dict[int, int]:
    """Lines such as "3: 500.00", one for each apartment that changes (BR9.8). 0 is allowed."""
    changed: dict[int, int] = {}
    for line in filter(None, map(str.strip, text.splitlines())):
        match = SHARE_LINE.fullmatch(line)
        amount = parse_amount(match["amount"]) if match else None
        if match is None or amount is None:
            raise UnreadableShares(LineProblem.NOT_READ, line)
        apartment = int(match["apartment"])
        if not 1 <= apartment <= 10:
            raise UnreadableShares(LineProblem.NO_SUCH_APARTMENT, line)
        if apartment in changed:
            raise UnreadableShares(LineProblem.TWICE, line)
        changed[apartment] = amount
    if not changed:
        raise UnreadableShares(LineProblem.NOT_READ, "")
    return changed


def parse_amount(text: str) -> int | None:
    """An amount from 0 to the highest price, in agorot."""
    typed = text.strip()
    if typed.startswith("₪"):
        typed = typed[1:].lstrip()
    elif typed.endswith("₪"):
        typed = typed[:-1].rstrip()
    match = PRICE.fullmatch(typed)
    if not match:
        return None
    whole = match["whole"].replace(",", "")
    if len(whole) > 12:
        return None
    amount = int(whole) * 100 + int((match["cents"] or "0").ljust(2, "0"))
    return amount if amount <= MAX_PRICE else None


def format_money(agorot: int) -> str:
    return f"₪{agorot // 100:,}.{agorot % 100:02d}"


def split_price(price: int, areas: Mapping[int, int], exempt: Collection[int] = ()) -> dict[int, int]:
    """Divides a price by floor area (BR9.2, BR9.3). Exempt apartments get 0."""
    taking_part = {apartment: area for apartment, area in areas.items() if apartment not in exempt}
    total = sum(taking_part.values())
    if price <= 0 or total <= 0:
        raise SplitProblem("There is no price or no apartment to divide it among.")
    shares = {apartment: 0 for apartment in sorted(areas)}
    lost: dict[int, int] = {}  # the fraction that rounding down took, in parts of `total`
    for apartment, area in taking_part.items():
        shares[apartment], lost[apartment] = divmod(price * area, total)
    left = price - sum(shares.values())
    for apartment in sorted(lost, key=lambda number: (-lost[number], number))[:left]:
        shares[apartment] += 1
    if sum(shares.values()) != price:
        raise SplitProblem("The shares do not add up to the price.")
    return shares
