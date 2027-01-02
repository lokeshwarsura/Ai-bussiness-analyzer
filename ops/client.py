"""Visits the product that runs on this computer (`docker compose up --wait`), for the
backup drill and the load test. Only Python itself is needed."""

import base64
import hashlib
import hmac
import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Not "localhost": Windows would wait for an answer over IPv6 first.
SITE = "http://127.0.0.1:5173"
SECRET = "local-only-sign-in-secret-change-me-please"
started = time.perf_counter()


def say(text: str) -> None:
    print(f"{time.perf_counter() - started:5.0f} s  {text}", flush=True)


def run(*command: str, **options) -> str:
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, **options)
    if done.returncode:
        sys.exit(f"{' '.join(command[:4])} failed:\n{done.stdout[-1500:]}{done.stderr[-3000:]}")
    return done.stdout.strip()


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
                (
                    f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="sales.csv"'
                    "\r\n\r\n"
                ).encode()
                + file
                + f"\r\n--{edge}--\r\n".encode()
            )
        request = urllib.request.Request(self.site + path, data, headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                text = response.read()
        except urllib.error.HTTPError as problem:
            problem.msg = f"{problem.msg} {problem.read()[:300].decode()}"
            raise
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

    def pack(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode()

    claims = {"role": "service_role", "aud": "authenticated", "exp": int(time.time()) + 300}
    text = f"{pack(b'{"alg":"HS256","typ":"JWT"}')}.{pack(json.dumps(claims).encode())}"
    signed = pack(hmac.new(SECRET.encode(), text.encode(), hashlib.sha256).digest())
    request = urllib.request.Request(
        f"{SITE}/auth/v1/admin/{path}",
        None if body is None else json.dumps(body).encode(),
        {"Authorization": f"Bearer {text}.{signed}", "Content-Type": "application/json"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read() or b"null")


def add_file(person: Person, company: str, file: bytes) -> None:
    """Uploads, checks and imports a file, as a person does in the browser."""
    upload = person.api("POST", f"/organisations/{company}/uploads", file=file)
    path = f"/organisations/{company}/uploads/{upload['id']}"
    choices = ("dataset", "sheet", "heading_row", "mapping", "currency")
    person.api("POST", f"{path}/check", {key: upload[key] for key in choices})
    person.wait(path, "ready")
    person.api("POST", f"{path}/commit", {"skip_rejected": False})
    person.wait(path, "committed")


def add_company(person: Person, name: str) -> str:
    body = {
        "name": name,
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "financial_year_start_month": 4,
    }
    return person.api("POST", "/organisations", body)["id"]


def new_person() -> tuple[str, str, str]:
    """The number, address and password of an account that needs no confirmation."""
    email, password = f"visit-{secrets.token_hex(4)}@example.test", secrets.token_urlsafe(20)
    body = {"email": email, "password": password, "email_confirm": True}
    return admin("POST", "users", body)["id"], email, password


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
