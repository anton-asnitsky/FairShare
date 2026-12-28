"""CostSplitter and the price format."""

import random
from fractions import Fraction

import pytest

from fairshare.cost_splitter import SplitProblem, format_money, parse_price, split_price
from fairshare.load import FLOOR_AREAS


def test_ac1_br9_2_roof_leak_for_4400():
    shares = split_price(440000, FLOOR_AREAS)
    assert [shares[n] for n in range(1, 11)] == [35000] * 4 + [45000] * 4 + [60000] * 2


def test_ac2_br9_2_lift_repair_for_3700_without_the_ground_floor():
    shares = split_price(370000, FLOOR_AREAS, exempt=(1, 2))
    assert [shares[n] for n in range(1, 11)] == [0, 0, 35000, 35000] + [45000] * 4 + [60000] * 2


def test_ac3_br9_3_a_remainder_goes_to_those_who_lost_most():
    shares = split_price(10000, FLOOR_AREAS)
    assert [shares[n] for n in range(1, 11)] == [795] * 4 + [1023] * 4 + [1364] * 2
    # Rounded down, the shares are 795, 1022 and 1363 agorot: apartments 5 to 10 got one more.


def test_br9_3_ties_go_to_the_lowest_apartment():
    assert split_price(2, {3: 50, 1: 50, 2: 50}) == {1: 1, 2: 1, 3: 0}
    assert split_price(1, FLOOR_AREAS)[9] == 1


def test_ac3_1000_prices_add_up_and_no_share_is_more_than_one_agora_off():
    source = random.Random(20261228)  # noqa: S311
    prices = [source.randint(1, 999_999_999) for _ in range(490)] + [*range(1, 11)]
    checked = 0
    for exempt in ((), (1, 2)):
        total = sum(area for number, area in FLOOR_AREAS.items() if number not in exempt)
        for price in prices:
            shares = split_price(price, FLOOR_AREAS, exempt)
            assert sum(shares.values()) == price
            for number, share in shares.items():
                exact = Fraction(0) if number in exempt else Fraction(price * FLOOR_AREAS[number], total)
                assert abs(share - exact) < 1
            checked += 1
    assert checked == 1000


@pytest.mark.parametrize(("price", "exempt"), [(0, ()), (-1, ()), (100, tuple(range(1, 11)))])
def test_br9_3_nothing_is_divided_without_a_price_or_an_apartment(price, exempt):
    with pytest.raises(SplitProblem):
        split_price(price, FLOOR_AREAS, exempt)


@pytest.mark.parametrize(
    ("typed", "agorot"),
    [
        ("4400", 440000), ("4,400.50", 440050), ("₪4400", 440000), ("4400₪", 440000), (" ₪ 4,400 ", 440000),
        ("0.5", 50), ("0.05", 5), ("1,234,567.89", 123456789), ("9,999,999.99", 999999999),
    ],
)  # fmt: skip
def test_br9_1_accepted_prices(typed, agorot):
    assert parse_price(typed) == agorot


@pytest.mark.parametrize(
    "typed",
    [
        "0", "0.00", "-5", "4,4", "4400.505", "four thousand", "", "₪", "4400.", ".50", "44,00", "4 400", "+5", "4e3",
        "₪4400₪", "4400 shekels", "10,000,000", "9999999.995", "٤٤٠٠", "4400\n5", "1" * 5000,
    ],
)  # fmt: skip
def test_br9_1_refused_prices(typed):
    assert parse_price(typed) is None


def test_prices_are_shown_with_two_decimals():
    assert [format_money(n) for n in (5, 440050, 123456789)] == ["₪0.05", "₪4,400.50", "₪1,234,567.89"]
