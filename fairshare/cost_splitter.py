"""CostSplitter: exact money in whole agorot. It knows nothing about cases and saves nothing."""

import re
from collections.abc import Collection, Mapping

from fairshare.model import MAX_PRICE

PRICE = re.compile(r"(?P<whole>[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.(?P<cents>[0-9]{1,2}))?")


class SplitProblem(Exception):
    """The shares would not be right, so nothing may be saved (BR9.3)."""


def parse_price(text: str) -> int | None:
    """The typed price in agorot, or None if the format is not accepted (BR9.1)."""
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
    price = int(whole) * 100 + int((match["cents"] or "0").ljust(2, "0"))
    return price if 0 < price <= MAX_PRICE else None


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
