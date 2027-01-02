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
    asha.import_file(
        company, "sales", cancelled(files["sales"]), answers={"statuses": {"Cancelled": False}}
    )
    return asha, company, files


def cancelled(rows) -> str:
    """The last 300 lines again, as other orders that were all cancelled. They are
    not in `files`, so a figure that counts any of them differs from its check."""
    text = io.StringIO()
    writer = csv.DictWriter(text, [*rows[0], "Status"])
    writer.writeheader()
    for row in rows[-300:]:
        writer.writerow({**row, "Order ID": f"X-{row['Order ID']}", "Status": "Cancelled"})
    return text.getvalue()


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


def test_the_forecast(demo):
    """The history, the tests on the past, and both simple rules."""
    asha, company, files = demo
    books = Books(files)
    days = [day for _, day, _ in books.orders.values()]
    first, last = min(days), books.until
    monday = first + timedelta(days=-first.weekday() % 7)
    weeks = []
    while monday + timedelta(days=6) <= last:
        weeks.append(monday)
        monday += timedelta(days=7)
    sold = defaultdict(Decimal)
    for _, day, amount in books.orders.values():
        sold[day - timedelta(days=day.weekday())] += amount
    revenue = [sold[week] for week in weeks]

    found = asha.get(f"/organisations/{company}/analyses/forecast")
    assert (found["state"], found["reason"], found["gap"]) == ("ready", None, None)
    assert [(row["start"], Decimal(row["revenue"])) for row in found["history"]] == [
        (week.isoformat(), amount) for week, amount in zip(weeks, revenue, strict=True)
    ]

    assert len(weeks) >= 104
    ahead = 13
    begin = max(60, len(weeks) // 2)
    wide = len(weeks) - ahead - begin
    starts = [round(begin + wide * number / 9) for number in range(10)]
    actual = [revenue[start : start + ahead] for start in starts]
    total = sum(map(sum, actual))
    said = {
        "last_year": [revenue[start - 52 : start - 52 + ahead] for start in starts],
        "average": [[sum(revenue[start - 8 : start]) / 8] * ahead for start in starts],
    }
    said["last_year_grown"] = [
        [
            week * sum(revenue[start - 8 : start]) / sum(revenue[start - 60 : start - 52])
            for week in past
        ]
        for start, past in zip(starts, said["last_year"], strict=True)
    ]
    shares = {item["key"]: float(item["error"]) for item in found["test"]["methods"]}
    assert len(shares) == 7
    for key, rounds in said.items():
        off = sum(
            abs(guess - real)
            for guesses, reals in zip(rounds, actual, strict=True)
            for guess, real in zip(guesses, reals, strict=True)
        )
        assert shares[key] == pytest.approx(float(off / total), abs=2e-6), key
    test = found["test"]
    assert [(row["start"], row["end"], Decimal(row["actual"])) for row in test["rounds"]] == [
        (
            weeks[start].isoformat(),
            (weeks[start] + timedelta(days=7 * ahead - 1)).isoformat(),
            sum(real),
        )
        for start, real in zip(starts, actual, strict=True)
    ]
    assert test["simple"] == min(said, key=lambda key: shares[key])
    assert float(test["error"]) == shares[found["method"]]
    if found["method"] in said:
        totals = zip(map(sum, said[found["method"]]), map(sum, actual), strict=True)
        assert test["too_low"] == sum(guess < real for guess, real in totals)
    assert found["better"] == (found["method"] not in said)
    growth = sum(revenue[-8:]) / sum(revenue[-60:-52])
    expects = {item["key"]: float(item["expects"]) for item in test["methods"]}
    assert expects["last_year"] == pytest.approx(float(sum(revenue[-52:-39])), abs=0.1)
    assert expects["average"] == pytest.approx(float(sum(revenue[-8:]) / 8 * ahead), abs=0.1)
    assert expects["last_year_grown"] == pytest.approx(
        float(sum(revenue[-52:-39]) * growth), abs=0.1
    )
    expected = [Decimal(row["expected"]) for row in found["weeks"]]
    assert (len(expected), sum(expected)) == (ahead, Decimal(found["total"]["expected"]))


def test_where_the_revenue_came_from(demo):
    asha, company, files = demo
    category = {row["Product ID"]: row["Category"] for row in files["products"]}
    column = {
        "category": lambda row: category[row["Product ID"]],
        "region": lambda row: row["Region"],
        "channel": lambda row: row["Channel"],
        "salesperson": lambda row: row["Salesperson"],
        "payment_method": lambda row: row["Payment method"],
        "customer_type": lambda row: row["Customer type"],
        "campaign": lambda row: row["Campaign"],
    }
    found = asha.get(f"/organisations/{company}/metrics/splits", **ALL, limit=25)
    assert found["not_recorded"] == []
    assert {split["dimension"] for split in found["splits"]} == set(column)
    for split in found["splits"]:
        revenue, orders = defaultdict(Decimal), defaultdict(set)
        for row in files["sales"]:
            name = column[split["dimension"]](row) or None
            revenue[name] += Decimal(row["Line amount"])
            orders[name].add(row["Order ID"])
        assert len(revenue) >= 2, split["dimension"]
        assert {
            row["key"]: (Decimal(row["revenue"]), row["orders"]) for row in split["groups"]
        } == {name: (revenue[name], len(orders[name])) for name in revenue}
        assert Decimal(split["total"]) == sum(revenue.values())


def test_the_marketing_of_every_channel(demo):
    asha, company, files = demo
    channels = defaultdict(lambda: [Fraction(0), 0, Fraction(0)])
    for row in files["marketing"]:
        for name in (row["Channel"], "all"):
            channels[name][0] += Fraction(row["Spend"])
            channels[name][1] += int(row["Clicks"])
            channels[name][2] += Fraction(row["Attributed revenue"])
    total = channels.pop("all")
    rounding = Fraction(1, 2_000_000)

    path = f"/organisations/{company}/metrics/marketing"
    figures = asha.get(f"{path}/summary", **ALL)["figures"]
    spend, clicks, revenue, returned = (Fraction(item["value"]) for item in figures)
    assert [spend, clicks, revenue] == total
    assert abs(returned - total[2] / total[0]) <= rounding

    found = everything(asha, f"{path}/channels", "channels")
    assert {row["channel"] for row in found} == set(channels)
    for row in found:
        spend, clicks, revenue = channels[row["channel"]]
        assert Fraction(row["spend"]) == spend
        assert int(row["clicks"]) == clicks
        assert Fraction(row["attributed_revenue"]) == revenue
        assert abs(Fraction(row["return_on_ad_spend"]) - revenue / spend) <= rounding
        assert abs(Fraction(row["share"]) - spend / total[0]) <= rounding
