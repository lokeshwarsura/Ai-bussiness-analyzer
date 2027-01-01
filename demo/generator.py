"""Invents one consistent company: Harbour & Pine, a homeware shop.

Every value here is made up. It is only ever imported into a company marked as
a demo, which the product labels on every screen. The same end date always
gives the same files.

    python -m demo.generator ./somewhere
"""

import csv
import io
import random
import sys
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

DAYS = 760
SEED = 20_260

# id, name, category, price, unit cost, popularity
PRODUCTS = [
    ("HP-101", "Oak serving board", "Kitchen", 1890, 820, 9),
    ("HP-102", "Stoneware mug, set of 2", "Kitchen", 990, 410, 14),
    ("HP-103", "Linen apron", "Kitchen", 1450, 610, 6),
    ("HP-104", "Cast iron skillet", "Kitchen", 3290, 1780, 5),
    ("HP-201", "Wool throw", "Living", 4290, 2050, 7),
    ("HP-202", "Cotton cushion cover", "Living", 790, 290, 12),
    ("HP-203", "Rattan side table", "Living", 6990, 4100, 3),
    ("HP-204", "Ceramic vase", "Living", 1690, 640, 6),
    ("HP-301", "Beeswax candle", "Scent", 590, 210, 15),
    ("HP-302", "Reed diffuser", "Scent", 1290, 450, 8),
    ("HP-401", "Cotton sheet set", "Bedroom", 5490, 2780, 5),
    ("HP-402", "Down pillow", "Bedroom", 2890, 2310, 5),
    ("HP-501", "Terracotta planter", "Garden", 1190, 520, 7),
    ("HP-502", "Folding garden chair", "Garden", 4790, 3390, 3),
]
OFTEN_TOGETHER = {"HP-102": "HP-301", "HP-201": "HP-202", "HP-401": "HP-402", "HP-101": "HP-103"}
REGIONS = [("South", 40), ("West", 28), ("North", 22), ("East", 10)]
CHANNELS = [("Online store", 58), ("Shop", 30), ("Marketplace", 12)]
PAYMENTS = {
    "Online store": [("UPI", 46), ("Card", 38), ("Net banking", 16)],
    "Shop": [("UPI", 44), ("Cash", 30), ("Card", 26)],
    "Marketplace": [("Marketplace payout", 1)],
}
SALESPEOPLE = [("Meera Nair", 38), ("Ravi Shah", 30), ("Daniel Pinto", 20), ("Leela Bose", 12)]
AD_CHANNELS = [("Search", 3200, 0.031), ("Social", 2600, 0.012), ("Email", 350, 0.045)]
MONTH_DEMAND = [0.85, 0.85, 0.92, 0.95, 0.98, 0.95, 0.94, 1.02, 1.08, 1.42, 1.36, 1.18]
GOOD = ["Lovely quality and well packed.", "Exactly as pictured.", "Bought a second one as a gift.",
        "Feels solid, very happy with it.", "Arrived quickly and looks great."]
MIXED = ["Nice, but smaller than I expected.", "Good, though delivery took a while.",
         "Colour is a little different from the photo."]
BAD = ["Arrived chipped.", "Went flat after two weeks.", "Not worth the price."]

File = tuple[str, str, bytes]


def _csv(headers: list[str], rows: list[list]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows(rows)
    return buffer.getvalue().encode()


def _pick(rng: random.Random, weighted: list[tuple[str, int]]) -> str:
    names, weights = zip(*weighted, strict=True)
    return rng.choices(names, weights)[0]


def _money(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def generate(end: date) -> Iterator[File]:
    rng = random.Random(SEED)
    start = end - timedelta(days=DAYS - 1)

    yield "products", "products.csv", _csv(
        ["Product ID", "Name", "Category", "Unit cost"],
        [[ref, name, category, cost] for ref, name, category, _, cost, _ in PRODUCTS],
    )

    customers = []
    for number in range(1, 1201):
        signup = start + timedelta(days=int(DAYS * rng.random() ** 1.4))
        customers.append((f"C{number:05d}", signup, _pick(rng, REGIONS),
                          rng.choices(["Retail", "Trade"], [92, 8])[0]))
    yield "customers", "customers.csv", _csv(
        ["Customer ID", "Sign-up date", "Region", "Segment"], [list(item) for item in customers]
    )

    yield "sales", "sales.csv", _csv(
        ["Order ID", "Line number", "Product ID", "Order date", "Quantity", "Line amount",
         "Customer ID", "Discount amount", "Region", "Channel", "Campaign",
         "Salesperson", "Payment method", "Customer type"],
        _sales(rng, start, customers),
    )
    yield "marketing", "marketing.csv", _csv(
        ["Date", "Channel", "Campaign", "Spend", "Impressions", "Clicks", "Conversions",
         "Attributed revenue"],
        _marketing(rng, start),
    )
    yield "reviews", "reviews.csv", _csv(
        ["Product ID", "Rating", "Date", "Review text"], _reviews(rng, start)
    )
    # Last, so that it does not change the files above.
    yield "subscriptions", "candle club.csv", _csv(
        ["Customer ID", "Start date", "End date", "Plan", "Price"], _club(rng, end, customers)
    )


def _sales(rng: random.Random, start: date, customers: list[tuple]) -> list[list]:
    catalogue = {item[0]: item for item in PRODUCTS}
    favourites = [item[5] for item in PRODUCTS]
    # Its own draws, so that the rest of the demo stays as it was before these columns.
    desk = random.Random(SEED + 1)
    rows, order_number, joined = [], 10_000, 0
    by_signup = sorted(customers, key=lambda item: item[1])
    for offset in range(DAYS):
        day = start + timedelta(days=offset)
        while joined < len(by_signup) and by_signup[joined][1] <= day:
            joined += 1
        weekend = 1.25 if day.weekday() >= 5 else 1.0
        demand = 7.5 * MONTH_DEMAND[day.month - 1] * weekend * (1 + 0.22 * offset / DAYS)
        sale = day.month in (1, 7) and day.day <= 14
        for _ in range(max(0, round(rng.gauss(demand, demand**0.5)))):
            order_number += 1
            channel = _pick(rng, CHANNELS)
            # Shop sales are often made without taking the customer's details.
            named = joined > 0 and not (channel == "Shop" and rng.random() < 0.35)
            customer = by_signup[int(joined * rng.random() ** 1.3)] if named else None
            region = customer[2] if customer else _pick(rng, REGIONS)
            payment = _pick(desk, PAYMENTS[channel])
            # Nobody serves the customer online, except companies that buy to sell again.
            served = channel == "Shop" or (customer and customer[3] == "Trade")
            seller = _pick(desk, SALESPEOPLE) if served else ""
            basket = {rng.choices(PRODUCTS, favourites)[0][0]}
            for ref in list(basket):
                if ref in OFTEN_TOGETHER and rng.random() < 0.38:
                    basket.add(OFTEN_TOGETHER[ref])
            while rng.random() < 0.3 and len(basket) < 5:
                basket.add(rng.choices(PRODUCTS, favourites)[0][0])
            returned = rng.random() < 0.025
            for line, ref in enumerate(sorted(basket), start=1):
                price = catalogue[ref][3]
                quantity = rng.choices([1, 2, 3, 4], [70, 20, 7, 3])[0]
                rate = 0.0
                if sale:
                    rate = 0.15
                if ref == "HP-402":  # cleared below cost, so the demo has a real problem to find
                    rate = 0.25
                full = Decimal(price * quantity)
                discount = _money(full * Decimal(str(rate)))
                sign = -1 if returned else 1
                rows.append([
                    f"HP{order_number}", line, ref, day.isoformat(), sign * quantity,
                    sign * (full - discount), customer[0] if customer else "", discount or "",
                    region, channel, "Seasonal sale" if sale else "",
                    seller, payment, customer[3] if customer else "",
                ])
    return rows


def _marketing(rng: random.Random, start: date) -> list[list]:
    rows = []
    for offset in range(DAYS):
        day = start + timedelta(days=offset)
        for channel, budget, click_rate in AD_CHANNELS:
            if channel == "Email" and day.weekday() != 2:
                continue
            spend = _money(budget * MONTH_DEMAND[day.month - 1] * rng.uniform(0.8, 1.2))
            impressions = int(float(spend) * rng.uniform(6, 9))
            clicks = int(impressions * click_rate * rng.uniform(0.8, 1.2))
            conversions = sum(rng.random() < 0.005 for _ in range(clicks))
            revenue = _money(sum(rng.uniform(900, 3600) for _ in range(conversions)))
            rows.append([day.isoformat(), channel, "Always on", spend, impressions, clicks,
                         conversions, revenue])
    return rows


def _reviews(rng: random.Random, start: date) -> list[list]:
    rows = []
    for _ in range(420):
        product = rng.choices(PRODUCTS, [item[5] for item in PRODUCTS])[0]
        unhappy = 0.45 if product[0] == "HP-402" else 0.08
        roll = rng.random()
        if roll < unhappy:
            rating, text = rng.choice([1, 2]), rng.choice(BAD)
        elif roll < unhappy + 0.17:
            rating, text = 3, rng.choice(MIXED)
        else:
            rating, text = rng.choice([4, 5, 5]), rng.choice(GOOD)
        day = start + timedelta(days=rng.randrange(DAYS))
        rows.append([product[0], rating, day.isoformat(), text])
    return rows


def _club(rng: random.Random, end: date, customers: list[tuple]) -> list[list]:
    """A candle by post. Most people who leave do so in their first months."""
    rows = []
    for ref, signup, *_ in customers:
        if rng.random() > 0.65:
            continue
        joined = signup + timedelta(days=rng.randrange(45))
        if joined > end:
            continue
        yearly = rng.random() < 0.25
        left, day, months = None, joined, 0
        while (day := day + timedelta(days=30)) <= end and left is None:
            months += 1
            if yearly:
                chance = 0.3 if months % 12 == 0 else 0
            else:
                chance = 0.16 if months <= 3 else 0.04
            if rng.random() < chance:
                left = day
        rows.append([ref, joined.isoformat(), left.isoformat() if left else "",
                     "Yearly" if yearly else "Monthly", 4900 if yearly else 490])
    return rows


def main() -> None:
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "demo-files")
    target.mkdir(parents=True, exist_ok=True)
    for _, filename, content in generate(end=date.today() - timedelta(days=1)):
        (target / filename).write_bytes(content)
        print(target / filename)


if __name__ == "__main__":
    main()
