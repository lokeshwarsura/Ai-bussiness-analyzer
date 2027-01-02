"""Writes the API description that the web app's types are generated from.

uv run python -m scripts.export_openapi
"""

import json
import os
from pathlib import Path

TARGET = Path(__file__).resolve().parents[2] / "web" / "openapi.json"

# The description does not depend on settings, but importing the app needs some.
for name, value in {
    "DATABASE_URL": "postgresql+psycopg://unused",
    "WORKER_DATABASE_URL": "postgresql+psycopg://unused",
    "AUTH_ISSUER": "unused",
    "AUTH_JWT_SECRET": "unused-unused-unused-unused-unused",
}.items():
    os.environ.setdefault(name, value)


def main() -> None:
    from app.main import app

    text = json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    print("Wrote apps/web/openapi.json")


if __name__ == "__main__":
    main()
