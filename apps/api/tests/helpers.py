"""Small helpers that read like what a person does in the product."""

import os
import time
import uuid
from typing import Any

import jwt

from app.core.jobs import run_all

API = "/api/v1"


def make_token(
    email: str, /, *, secret: str | None = None, algorithm: str = "HS256", **changes
) -> str:
    now = int(time.time())
    claims = {
        "sub": str(uuid.uuid5(uuid.NAMESPACE_URL, email)),
        "email": email,
        "role": "authenticated",
        "aud": "authenticated",
        "iss": os.environ["AUTH_ISSUER"],
        "iat": now,
        "exp": now + 600,
        "session_id": f"session-{email}",
        **changes,
    }
    claims = {key: value for key, value in claims.items() if value is not None}
    return jwt.encode(claims, secret or os.environ["AUTH_JWT_SECRET"], algorithm=algorithm)


class Person:
    def __init__(self, client: Any, email: str) -> None:
        self.client = client
        self.email = email
        self.id = str(uuid.uuid5(uuid.NAMESPACE_URL, email))
        self.headers = {"Authorization": f"Bearer {make_token(email)}"}

    def request(self, method: str, path: str, **options) -> Any:
        return self.client.request(method, API + path, headers=self.headers, **options)

    def get(self, path: str, status: int = 200, **params) -> Any:
        response = self.request("GET", path, params=params)
        assert response.status_code == status, response.text
        return response.json() if "json" in response.headers.get("content-type", "") else response

    def send(self, method: str, path: str, status: int = 200, **options) -> Any:
        response = self.request(method, path, **options)
        assert response.status_code == status, response.text
        return response.json() if response.content else None

    def create_company(self, name: str, **changes) -> str:
        body = {
            "name": name,
            "currency": "INR",
            "timezone": "Asia/Kolkata",
            "financial_year_start_month": 4,
            **changes,
        }
        return self.send("POST", "/organisations", 201, json=body)["id"]

    def add_member(self, company: str, member: "Person", role: str) -> None:
        self.send(
            "POST",
            f"/organisations/{company}/invitations",
            201,
            json={"email": member.email, "role": role},
        )
        invitation = member.get("/me")["invitations"][0]
        member.send("POST", f"/invitations/{invitation['id']}/accept")

    def upload(
        self,
        company: str,
        dataset: str | None,
        content: str | bytes,
        filename: str = "file.csv",
        status: int = 201,
    ) -> dict:
        data = content.encode() if isinstance(content, str) else content
        return self.send(
            "POST",
            f"/organisations/{company}/uploads",
            status,
            data={"dataset": dataset} if dataset else {},
            files={"file": (filename, data)},
        )

    def check(self, company: str, upload: dict, **choices) -> dict:
        path = f"/organisations/{company}/uploads/{upload['id']}"
        self.send("POST", f"{path}/check", json=check_body(upload, **choices))
        run_all()
        return self.get(path)

    def commit(self, company: str, upload: dict, skip_rejected: bool = False) -> dict:
        path = f"/organisations/{company}/uploads/{upload['id']}"
        self.send("POST", f"{path}/commit", json={"skip_rejected": skip_rejected})
        run_all()
        return self.get(path)

    def import_file(
        self,
        company: str,
        dataset: str | None,
        content: str | bytes,
        filename: str = "file.csv",
        skip_rejected: bool = False,
        **choices,
    ) -> dict:
        checked = self.check(company, self.upload(company, dataset, content, filename), **choices)
        assert checked["status"] == "ready", (checked["failure"], checked["questions"])
        done = self.commit(company, checked, skip_rejected)
        assert done["status"] == "committed", done["failure"]
        return done

    def undo(self, company: str, upload: dict) -> dict:
        return self.send("POST", f"/organisations/{company}/uploads/{upload['id']}/undo")

    def figures(self, company: str, **params) -> dict[str, dict]:
        params.setdefault("preset", "all")
        summary = self.get(f"/organisations/{company}/metrics/summary", **params)
        return {figure["key"]: figure for figure in summary["figures"]}

    def revenue(self, company: str, **params) -> str | None:
        return self.figures(company, **params)["revenue"]["value"]


def check_body(upload: dict, **choices) -> dict:
    """The choices for a file, with the layout that the person has on the screen."""
    seen = {name: upload[name] for name in ("dataset", "sheet", "heading_row")}
    return seen | {"mapping": upload["mapping"], "currency": upload["currency"]} | choices


SALES_HEADER = "Order ID,Line number,Product ID,Order date,Quantity,Line amount"


def sales_csv(*rows: str, header: str = SALES_HEADER) -> str:
    return "\n".join([header, *rows]) + "\n"
