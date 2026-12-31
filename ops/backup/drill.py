"""Proves that a backup can be restored: `python ops/backup/drill.py`.

It needs the product running on this computer (`docker compose up --wait`). It
fills two companies, makes an encrypted backup, restores it into a second,
empty copy of the product, and asks both the same questions. Then it removes
the copy and the two companies.
"""

import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Not "localhost": Windows would wait for an answer over IPv6 first.
SITE = "http://127.0.0.1:5173"
COPY = "http://127.0.0.1:5193"
COPY_PORTS = {"DB_PORT": "55493", "WEB_PORT": "5193", "MAIL_PORT": "8093"}
PROJECT = "business-analyzer-drill"
IMAGE = "business-analyzer-backup"
OWNER = "postgresql://postgres:local-only-owner@db:5432"
SECRET = "local-only-sign-in-secret-change-me-please"
COUNTS = (
    "organisation app_user membership upload upload_file upload_error customer product"
    " customer_order order_line subscription marketing_spend review analysis_run audit_log"
).split()
PAGES = (
    "metrics/summary?preset=all",
    "metrics/over-time?preset=all",
    "metrics/breakdown/product?preset=all",
    "uploads",
    "activity",
)
started = time.perf_counter()


def say(text: str) -> None:
    print(f"{time.perf_counter() - started:5.0f} s  {text}", flush=True)


def run(*command: str, **options) -> str:
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, **options)
    if done.returncode:
        sys.exit(f"{' '.join(command[:4])} failed:\n{done.stdout[-1500:]}{done.stderr[-3000:]}")
    return done.stdout.strip()


def compose(*command: str) -> str:
    return run(
        "docker", "compose", "-p", PROJECT, *command, env={**os.environ, **COPY_PORTS}
    )


def tool(network: str, folder: Path, *command: str, **settings: str) -> str:
    given = [part for key, value in settings.items() for part in ("-e", f"{key}={value}")]
    return run(
        *("docker", "run", "--rm", "--network", f"{network}_default", *given),
        *("-v", f"{folder / 'backups'}:/backups", "-v", f"{folder / 'key'}:/key:ro"),
        *(IMAGE, *command),
    )


def count(project: tuple[str, ...]) -> dict[str, int]:
    query = " union all ".join(f"select '{name}', count(*) from {name}" for name in COUNTS)
    lines = run(
        *("docker", "compose", *project, "exec", "-T", "db"),
        *("psql", "-U", "postgres", "-d", "analyzer", "-AtF", " ", "-c", query),
    )
    return {name: int(number) for name, number in (line.split() for line in lines.splitlines())}


class Person:
    """Signs in with a password, like in the browser."""

    def __init__(self, site: str, email: str, password: str) -> None:
        self.site, self.token = site, ""
        given = {"email": email, "password": password}
        self.token = self.ask("POST", "/auth/v1/token?grant_type=password", given)["access_token"]

    def ask(self, method: str, path: str, body: object = None, file: bytes | None = None):
        headers, data = {}, None
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        if file is not None:
            edge = uuid.uuid4().hex
            headers["Content-Type"] = f"multipart/form-data; boundary={edge}"
            data = (
                f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="sales.csv"'
                "\r\n\r\n"
            ).encode() + file + f"\r\n--{edge}--\r\n".encode()
        request = urllib.request.Request(self.site + path, data, headers, method=method)
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read()
        return json.loads(text) if text else None

    def api(self, method: str, path: str, *rest, **options):
        return self.ask(method, f"/api/v1{path}", *rest, **options)

    def wait(self, path: str, *ends: str) -> dict:
        for _ in range(180):
            found = self.api("GET", path)
            if found["status"] in ends:
                return found
            time.sleep(1)
        sys.exit(f"{path} did not finish: {found['status']}")


def admin(method: str, path: str, body: object = None):
    """The sign-in service's own administration, with the key of this computer."""
    import base64
    import hashlib
    import hmac

    def pack(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode()

    claims = {"role": "service_role", "aud": "authenticated", "exp": int(time.time()) + 300}
    text = f"{pack(b'{\"alg\":\"HS256\",\"typ\":\"JWT\"}')}.{pack(json.dumps(claims).encode())}"
    signed = pack(hmac.new(SECRET.encode(), text.encode(), hashlib.sha256).digest())
    request = urllib.request.Request(
        f"{SITE}/auth/v1/admin/{path}",
        None if body is None else json.dumps(body).encode(),
        {"Authorization": f"Bearer {text}.{signed}", "Content-Type": "application/json"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read() or b"null")


def fill(person: Person, name: str, rows: int, price: int) -> str:
    company = person.api(
        "POST",
        "/organisations",
        {
            "name": name,
            "currency": "INR",
            "timezone": "Asia/Kolkata",
            "financial_year_start_month": 4,
        },
    )["id"]
    lines = ["Order ID,Line number,Product ID,Order date,Quantity,Line amount"]
    lines += [
        f"{name}-{i},1,P{i % 7},2026-{i % 12 + 1:02}-{i % 28 + 1:02},1,{price}.25"
        for i in range(rows)
    ]
    file = "\n".join(lines).encode()
    upload = person.api("POST", f"/organisations/{company}/uploads", file=file)
    path = f"/organisations/{company}/uploads/{upload['id']}"
    choices = ("dataset", "sheet", "heading_row", "mapping", "currency")
    person.api("POST", f"{path}/check", {key: upload[key] for key in choices})
    person.wait(path, "ready")
    person.api("POST", f"{path}/commit", {"skip_rejected": False})
    person.wait(path, "committed")
    return company


def timeless(answer: object) -> object:
    """Without the moment at which the question was asked."""
    if isinstance(answer, dict):
        return {k: timeless(v) for k, v in answer.items() if k != "calculated_at"}
    return [timeless(item) for item in answer] if isinstance(answer, list) else answer


def difference(was: object, now: object, place: str = "") -> str:
    """The first place where two answers are not the same."""
    if isinstance(was, dict) and isinstance(now, dict) and was.keys() == now.keys():
        pairs = [(key, was[key], now[key]) for key in was]
    elif isinstance(was, list) and isinstance(now, list) and len(was) == len(now):
        pairs = [(index, *pair) for index, pair in enumerate(zip(was, now, strict=True))]
    else:
        return f"{place} was {str(was)[:200]} and is {str(now)[:200]}"
    key, one, other = next(pair for pair in pairs if pair[1] != pair[2])
    return difference(one, other, f"{place}/{key}")


def nothing_waits() -> None:
    for _ in range(180):
        waiting = run(
            *("docker", "compose", "exec", "-T", "db", "psql", "-U", "postgres", "-d", "analyzer"),
            *("-Atc", "select count(*) from job where status = 'queued'"),
        )
        if waiting == "0":
            return
        time.sleep(1)
    sys.exit("The worker did not finish its jobs.")


def main() -> int:
    password = secrets.token_urlsafe(20)
    email = f"drill-{secrets.token_hex(4)}@example.test"
    account = admin("POST", "users", {"email": email, "password": password, "email_confirm": True})
    person = Person(SITE, email, password)
    companies: dict[str, str] = {}
    problems: list[str] = []
    try:
        companies = {
            "Drill A": fill(person, "Drill A", 3000, 100),
            "Drill B": fill(person, "Drill B", 500, 7),
        }
        nothing_waits()
        before = count(())
        say("two companies are filled")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            folder = Path(place)
            (folder / "backups").mkdir()
            run("docker", "build", "-q", "-t", IMAGE, "ops/backup")
            key = run("docker", "run", "--rm", IMAGE, "age-keygen")
            (folder / "key").write_text(key + "\n")
            public = next(line.split()[-1] for line in key.splitlines() if "public key" in line)
            made = tool(
                "business-analyzer",
                folder,
                "backup",
                DATABASE_URL=f"{OWNER}/analyzer",
                ACCOUNTS_DATABASE_URL=f"{OWNER}/analyzer_auth",
                RECIPIENT=public,
                NAME="drill",
            )
            say(f"backup: {made}")
            content = (folder / "backups" / "drill.tar.age").read_bytes()
            if not content.startswith(b"age-encryption.org/v1") or b"Drill A" in content:
                problems.append("the backup is not encrypted")

            begun = time.perf_counter()
            compose("down", "--volumes")
            compose("up", "--detach", "--wait", "db")
            file = {"BACKUP": "drill.tar.age"}
            tool(PROJECT, folder, "restore", "data", DATABASE_URL=f"{OWNER}/analyzer", **file)
            compose("up", "--detach", "--wait")
            tool(
                *(PROJECT, folder, "restore", "accounts"),
                DATABASE_URL=f"{OWNER}/analyzer_auth",
                **file,
            )
            say(f"restored in {time.perf_counter() - begun:.0f} s, into an empty copy")

        after = count(("-p", PROJECT))
        problems += [
            f"{name}: {before[name]} before, {after[name]} after"
            for name in COUNTS
            if before[name] != after[name]
        ]
        say(f"{sum(before.values())} rows in {len(COUNTS)} tables compared")

        again = Person(COPY, email, password)
        for name, company in companies.items():
            for page in PAGES:
                path = f"/organisations/{company}/{page}"
                was, now = (timeless(who.api("GET", path)) for who in (person, again))
                if not was or was != now:
                    problems.append(f"{name}, {page}: {difference(was, now)}")
        summary = again.api("GET", f"/organisations/{companies['Drill A']}/metrics/summary?preset=all")
        revenue = next(f["value"] for f in summary["figures"] if f["key"] == "revenue")
        if float(revenue) != 3000 * 100.25:
            problems.append(f"revenue is {revenue}, calculated by hand {3000 * 100.25}")
        say(f"same password, same answers; revenue {revenue}, by hand {3000 * 100.25}")
        new = fill(again, "Drill C", 10, 5)
        if any(item["id"] == new for item in person.api("GET", "/me")["companies"]):
            problems.append("the copy shares its data with the original")
        say("the copy takes new files too")
    except urllib.error.HTTPError as problem:
        problems.append(f"{problem.url}: {problem.code} {problem.read()[:300]!r}")
    finally:
        compose("down", "--volumes")
        nothing_waits()
        for name, company in companies.items():
            person.api("POST", f"/organisations/{company}/delete", {"confirm_name": name})
        admin("DELETE", f"users/{account['id']}")
    for problem in problems:
        say(f"BAD: {problem}")
    say("The drill failed." if problems else "The drill passed.")
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main())
