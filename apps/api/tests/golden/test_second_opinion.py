"""The demo company worked out a second time, in plain Python and straight from
its files. It shares no code with the product, so a mistake would have to be
made twice, in two languages, to go unnoticed.
"""

import csv
import io
import itertools
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from math import ceil
from zoneinfo import ZoneInfo

import pytest
from demo.generator import generate

from app.core.jobs import run_all

ALL = {"preset": "all"}


def nth(values, share: Fraction):
    """The smallest value that at least this share of the values do not exceed."""
    ordered = sorted(values)
    return ordered[ceil(share * len(ordered)) - 1]


@pytest.fixture
def demo(asha):
    company = asha.send("POST", "/demo-company", 201)["id"]
    run_all()
    end = datetime.now(ZoneInfo("Asia/Kolkata")).date() - timedelta(days=1)
    files = {
        dataset: list(csv.DictReader(io.StringIO(content.decode())))
        for dataset, _, content in generate(end)
    }
    return asha, company, files


def everything(person, path, key, **params):
    found = []
    while True:
        page = person.get(path, **ALL, **params, limit=200, offset=len(found))
        found += page[key]
        if len(found) >= page["total"]:
            return found


class Books:
    """The sales file, added up by order and by customer."""

    def __init__(self, files) -> None:
        self.orders = {}
        self.baskets = defaultdict(set)
        for row in files["sales"]:
            order = self.orders.setdefault(
                row["Order ID"],
                [row["Customer ID"], date.fromisoformat(row["Order date"]), Decimal(0)],
            )
            order[2] += Decimal(row["Line amount"])
            if int(row["Quantity"]) > 0:
                self.baskets[row["Order ID"]].add(row["Product ID"])
        self.until = max(day for _, day, _ in self.orders.values())
        self.revenue = defaultdict(Decimal)
        self.visits = defaultdict(list)
        for who, day, amount in self.orders.values():
            if who:
                self.revenue[who] += amount
                if amount > 0:
                    self.visits[who].append(day)

    def quiet(self, who) -> int:
        return (self.until - max(self.visits[who])).days

    def gaps(self, who) -> list[int]:
        days = sorted(set(self.visits[who]))
        return [(after - before).days for before, after in itertools.pairwise(days)]


def test_segment_of_every_customer(demo):
    asha, company, files = demo
    books = Books(files)
    people = list(books.visits)
    third, two_thirds = Fraction(1, 3), Fraction(2, 3)
    quiet = [books.quiet(who) for who in people]
    often = [len(books.visits[who]) for who in people]
    worth = [books.revenue[who] for who in people]
    expected = {}
    for who in people:
        recency = 3 - sum(books.quiet(who) > nth(quiet, share) for share in (third, two_thirds))
        frequency = 1 + sum(
            len(books.visits[who]) > nth(often, share) for share in (third, two_thirds)
        )
        value = 1 + sum(books.revenue[who] > nth(worth, share) for share in (third, two_thirds))
        if (books.until - min(books.visits[who])).days <= nth(quiet, third):
            segment = "new"
        elif recency == frequency == value == 3:
            segment = "best"
        elif recency == 1:
            segment = "slipping" if frequency > 1 or value == 3 else "quiet"
        else:
            segment = "regular" if frequency > 1 else "occasional"
        expected[who] = (segment, len(books.visits[who]), books.revenue[who])

    path = f"/organisations/{company}/customers"
    found = {
        row["customer_id"]: (row["segment"], row["purchases"], Decimal(row["revenue"]))
        for row in everything(asha, f"{path}/list", "customers")
    }
    assert len(found) > 500
    assert found == expected
    counts = {
        row["key"]: row["customers"] for row in asha.get(f"{path}/segments", **ALL)["segments"]
    }
    assert counts == Counter(segment for segment, _, _ in expected.values())
    assert min(counts.values()) > 0


def test_every_lapsing_customer(demo):
    asha, company, files = demo
    books = Books(files)
    kind = {row["Customer ID"]: row["Segment"] for row in files["customers"]}
    subscribed = {
        row["Customer ID"]
        for row in files["subscriptions"]
        if row["Start date"] <= books.until.isoformat()
        and (not row["End date"] or row["End date"] >= books.until.isoformat())
    }
    by_kind = defaultdict(list)
    for who in books.visits:
        by_kind[kind[who]] += books.gaps(who)
    everyone = nth(itertools.chain(*by_kind.values()), Fraction(9, 10))
    expected = {}
    for who in books.visits:
        own, group = books.gaps(who), by_kind[kind[who]]
        if len(own) >= 3:
            usual = max(own)
        else:
            usual = nth(group, Fraction(9, 10)) if len(group) >= 20 else everyone
        if books.quiet(who) > usual and who not in subscribed:
            expected[who] = (books.quiet(who), usual)
    path = f"/organisations/{company}/customers/lapsing"
    found = {
        row["customer_id"]: (row["quiet_days"], row["usual_gap"])
        for row in everything(asha, path, "customers")
    }
    assert len(found) > 50
    assert found == expected


def test_every_cohort(demo):
    asha, company, files = demo
    books = Books(files)
    months = defaultdict(list)
    for who, days in books.visits.items():
        months[min(days).replace(day=1)].append(who)
    expected = []
    for month in sorted(months, reverse=True)[:12]:
        shares = []
        for window in (30, 90, 180, 365):
            first = {who: min(books.visits[who]) for who in months[month]}
            if max(first.values()) + timedelta(days=window) > books.until:
                shares.append(None)
                continue
            back = sum(
                any(0 < (day - first[who]).days <= window for day in books.visits[who])
                for who in first
            )
            shares.append(round(back / len(first), 6))
        expected.append((month.isoformat(), len(months[month]), shares))
    found = asha.get(f"/organisations/{company}/customers/cohorts", **ALL)["months"]
    assert [
        (row["month"], row["customers"], [share and float(share) for share in row["came_back"]])
        for row in found
    ] == [
        (month, count, [None if share is None else share or "0" for share in shares])
        if 0 in shares
        else (month, count, shares)
        for month, count, shares in expected
    ]


def test_every_pair(demo):
    asha, company, files = demo
    baskets = [basket for basket in Books(files).baskets.values() if basket]
    alone = Counter(product for basket in baskets for product in basket)
    together = Counter(
        pair for basket in baskets for pair in itertools.combinations(sorted(basket), 2)
    )
    expected = {
        pair: count
        for pair, count in together.items()
        if count >= 10 and count > Fraction(alone[pair[0]] * alone[pair[1]], len(baskets))
    }
    found = asha.get(f"/organisations/{company}/analyses/pairs", **ALL, limit=100)
    assert {(row["first"], row["second"]): row["together"] for row in found["pairs"]} == expected
    # The generator puts these together on purpose.
    top = {(row["first"], row["second"]) for row in found["pairs"][:4]}
    assert ("HP-102", "HP-301") in top


def test_churn_of_every_month(demo):
    asha, company, files = demo
    spans = defaultdict(list)
    for row in files["subscriptions"]:
        spans[row["Customer ID"]].append((row["Start date"], row["End date"] or "9999"))

    def subscribers(day: date) -> set[str]:
        return {
            who
            for who, own in spans.items()
            if any(start <= day.isoformat() <= end for start, end in own)
        }

    rows = asha.get(f"/organisations/{company}/customers/churn")["months"]
    assert len(rows) == 12
    for row in rows:
        month = date.fromisoformat(row["month"])
        there = subscribers(month)
        left = there - subscribers((month + timedelta(days=32)).replace(day=1))
        assert (row["subscribers"], row["cancelled"]) == (len(there), len(left))
