"""How fast is the product with a large company and 20 people at once?

    python ops/load/load.py [lines] [people] [seconds]

It needs the product running on this computer (`docker compose up --wait`). It
imports one company with 200,000 order lines, lets 20 people open its screens
at the same time, and says how long each screen took. Then it removes the company.
"""

import random
import statistics
import sys
import threading
import time
import urllib.error
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from client import SITE, Person, add_company, add_file, admin, new_person, nothing_waits, say

TARGET = 2.0
"""Seconds in which 95 of 100 visits to a screen are complete."""
READS = 4.0
"""Seconds that somebody looks at a screen before opening the next one."""
ALL = "?preset=all"
SCREENS = {
    "Overview": (
        f"metrics/summary{ALL}",
        f"metrics/over-time{ALL}",
        f"metrics/attention{ALL}",
        f"metrics/breakdown/product{ALL}&limit=5",
        f"metrics/splits{ALL}",
    ),
    "Sales": (
        f"metrics/summary{ALL}",
        f"metrics/over-time{ALL}",
        f"metrics/breakdown/region{ALL}",
        "metrics/filters",
    ),
    "Orders": (f"metrics/orders{ALL}", "metrics/filters"),
    "Customers": (
        f"customers/summary{ALL}",
        "customers/segments",
        "customers/list",
        "customers/lapsing",
        "customers/cohorts",
    ),
    "Products": (f"metrics/breakdown/product{ALL}", "analyses/pairs"),
    "Forecast": ("analyses/forecast",),
    "Data": ("uploads", "completeness"),
}


def large_file(lines: int) -> bytes:
    """Orders of two lines, over three years, from 30,000 customers for 800 products."""
    chance = random.Random(1)  # noqa: S311 (the same file each time)
    rows = [
        "Order ID,Line,Date,Customer Email,SKU,Product,Category,Quantity,Line Total,Unit Cost,Region"
    ]
    for i in range(lines):
        order = i // 2
        rows.append(
            f"A{order},{i % 2 + 1},{2024 + order % 3}-{order // 3 % 12 + 1:02}-{order // 36 % 28 + 1:02},"
            f"person{order * 7919 % 30000}@example.test,P{(p := chance.randrange(800))},Item {p},"
            f"Kind {p % 12},{i % 5 + 1},{chance.randrange(10, 900)}.50,{i % 9 + 1},"
            f"{('North', 'South', 'East', 'West')[order % 4]}"
        )
    return "\n".join(rows).encode()


def main(lines: int = 200_000, people: int = 20, seconds: int = 45) -> int:
    account, email, password = new_person()
    person = Person(SITE, email, password)
    took: dict[str, list[float]] = defaultdict(list)
    slowest: dict[str, list[float]] = defaultdict(list)
    problems: list[str] = []
    company = add_company(person, "Load test")
    try:
        file = large_file(lines)
        begun = time.perf_counter()
        add_file(person, company, file)
        size, spent = len(file) / 2**20, time.perf_counter() - begun
        say(f"{lines} lines, {size:.0f} MB, imported in {spent:.0f} s")
        nothing_waits()
        say(f"every analysis is done {time.perf_counter() - begun:.0f} s after the upload")
        end = time.perf_counter() + seconds

        def ask(path: str) -> None:
            begun = time.perf_counter()
            try:
                person.api("GET", f"/organisations/{company}/{path}")
            except (urllib.error.URLError, TimeoutError) as problem:
                problems.append(f"{path}: {problem}")
            slowest[path].append(time.perf_counter() - begun)

        def visit(number: int) -> None:
            chance = random.Random(number)  # noqa: S311
            time.sleep(chance.random() * READS)
            with ThreadPoolExecutor(6) as requests:
                while time.perf_counter() < end:
                    screen = chance.choice(list(SCREENS))
                    begun = time.perf_counter()
                    list(requests.map(ask, SCREENS[screen]))
                    took[screen].append(time.perf_counter() - begun)
                    time.sleep(READS * (0.5 + chance.random()))

        threads = [threading.Thread(target=visit, args=(n,)) for n in range(people)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        say(f"{people} people opened {sum(map(len, took.values()))} screens in {seconds} s")
    finally:
        nothing_waits()
        person.api("POST", f"/organisations/{company}/delete", {"confirm_name": "Load test"})
        admin("DELETE", f"users/{account}")

    def line(name: str, times: list[float]) -> float:
        late = (
            statistics.quantiles(times, n=20, method="inclusive")[-1]
            if len(times) > 1
            else times[0]
        )
        middle, longest = statistics.median(times), max(times)
        print(f"{name:40} {len(times):5} {middle:8.2f} {late:8.2f} {longest:8.2f}")
        return late

    print(f"\n{'':40} times   median  95 of 100  slowest")
    late = [name for name, times in took.items() if line(name, times) > TARGET]
    print("\nThe slowest requests")
    for path, times in sorted(slowest.items(), key=lambda item: -statistics.median(item[1]))[:6]:
        line(path, times)
    print()
    for problem in problems[:10]:
        say(f"BAD: {problem}")
    if late:
        say(f"BAD: longer than {TARGET} s: {', '.join(late)}")
    say("The target is missed." if late or problems else "The target is met.")
    return bool(late or problems)


if __name__ == "__main__":
    sys.exit(main(*map(int, sys.argv[1:])))
