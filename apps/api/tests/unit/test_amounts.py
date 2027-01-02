"""Reports write numbers as the screens do. The web's tests read the same list."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.reports.amounts import between, change, day, plural, written

AMOUNTS = json.loads(
    (Path(__file__).parents[3] / "web/src/lib/amounts.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("item", AMOUNTS, ids=lambda item: f"{item['value']} {item['currency']}")
def test_the_same_text_as_on_the_screens(item):
    assert written(Decimal(item["value"]), item["kind"], item["currency"] or "USD") == item["text"]


def test_counts_are_grouped_as_the_company_does():
    assert written(1234567, "count", "INR") == "12,34,567"
    assert written(1234567, "count", "EUR") == "1,234,567"


def test_a_share_without_decimals():
    assert written(Decimal("0.125"), "whole_ratio", "USD") == "13%"


def test_changes_have_a_sign():
    assert change(Decimal("0.1234"), "ratio", "USD") == "+12.3%"
    assert change(Decimal("-0.1234"), "ratio", "USD") == "-12.3%"
    assert change(Decimal("0"), "ratio", "USD") == "0.0%"
    assert change(Decimal("0.05"), "points", "USD") == "+5.0 points"


@pytest.mark.parametrize("value", ["0.0004", "-0.0004"])
def test_a_change_too_small_to_write_has_no_sign(value):
    assert change(Decimal(value), "ratio", "USD") == "0.0%"
    assert change(Decimal(value), "points", "USD") == "0.0 points"


def test_days():
    assert day(date(2026, 3, 1)) == "1 Mar 2026"
    assert between(date(2026, 3, 1), date(2026, 3, 31)) == "1 Mar 2026 to 31 Mar 2026"
    assert between(date(2026, 3, 1), date(2026, 3, 1)) == "1 Mar 2026"


def test_words():
    assert plural(1, "week", "weeks", "USD") == "1 week"
    assert plural(1200, "week", "weeks", "USD") == "1,200 weeks"
