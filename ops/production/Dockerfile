# The whole product in one container, for a host that runs a single one:
# the web server in front, the API and the worker behind it.
# Built from the repository root. See docs/deployment.md.

FROM node:24-alpine AS web
WORKDIR /web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY apps/web/ ./
# Both are public: the address of the sign-in service and its publishable key.
ARG VITE_AUTH_URL
ARG VITE_AUTH_KEY
RUN test -n "$VITE_AUTH_URL" && test -n "$VITE_AUTH_KEY"
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.21 /uv /usr/local/bin/uv
RUN apt-get update \
    && apt-get install --yes --no-install-recommends nginx-light gettext-base tini \
    && rm -rf /var/lib/apt/lists/* /etc/nginx/sites-enabled /etc/nginx/conf.d

WORKDIR /srv
# Compiled beforehand, because the host starts the container on a slow processor.
ENV PYTHONPATH=/srv PYTHONUNBUFFERED=1 PATH="/srv/.venv/bin:$PATH" \
    UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY apps/api/app ./app
COPY demo ./demo
RUN python -m compileall -q app demo

COPY ops/production/database-ca.crt ops/production/nginx.conf ops/production/start.sh ./ops/
COPY apps/web/nginx.conf.template ./ops/site.conf.template
COPY --from=web /web/dist /usr/share/nginx/html

RUN useradd --system --uid 10001 analyzer
USER analyzer

ENV ENVIRONMENT=production PORT=10000
EXPOSE 10000
ENTRYPOINT ["tini", "--"]
CMD ["bash", "/srv/ops/start.sh"]
