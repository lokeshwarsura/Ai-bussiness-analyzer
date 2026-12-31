# Built from the repository root, because it also needs demo/.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.21 /uv /usr/local/bin/uv

WORKDIR /srv
ENV PYTHONPATH=/srv PYTHONUNBUFFERED=1 PATH="/srv/.venv/bin:$PATH" UV_LINK_MODE=copy

COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --locked --no-dev --no-cache

COPY apps/api/alembic.ini ./
COPY apps/api/migrations ./migrations
COPY apps/api/app ./app
COPY demo ./demo

RUN useradd --system --uid 10001 analyzer
USER analyzer

EXPOSE 8000
# The web server in front logs requests, without query strings.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", "--no-access-log"]
