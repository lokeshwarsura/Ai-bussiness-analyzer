# Business Analyzer

Shows a company its sales figures, and lets an owner or manager trace every number back to the files and rows it came from.

Phases 0 to 7 of the [specification](docs/superpowers/specs/2026-12-31-business-analyzer-redesign-design.md) are built: sign-in, companies and roles, file import with undo, and the Overview, Sales, Customers, Products, Forecast, Marketing, Actions and Reports screens. The assistant is not. The plans for [phase 4](docs/superpowers/plans/2026-12-31-phase-4-customers-products.md), [phase 5](docs/superpowers/plans/2026-12-31-phase-5-forecast.md), [phase 6](docs/superpowers/plans/2026-12-31-phase-6-marketing.md) and [phase 7](docs/superpowers/plans/2026-12-31-phase-7-actions-reports.md) list how segments, usual gaps, churn risk, review themes, the forecast, the return on ad spend and the suggestions are worked out. See [Before real companies use it](#before-real-companies-use-it).

## Start it

You need Docker.

```
docker compose up --build --wait
```

| Address | What it is |
|---|---|
| http://localhost:5173 | The product |
| http://localhost:8025 | Every email it sends, caught locally |

Create an account, open the confirmation link from the caught email, then choose **Open a demo company** or create your own and add a sales file.

`docker compose down` stops it and keeps the data. Adding `--volumes` deletes the data too. To change ports or passwords, copy `.env.example` to `.env`.

## Work on it

| Folder | Contents |
|---|---|
| `apps/api` | Python API and background worker |
| `apps/web` | React screens |
| `demo` | Generator for the invented demo company |

**API.** You need [uv](https://docs.astral.sh/uv/) and the database from `docker compose up`.

```
cd apps/api
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Tests drop and recreate their own database, never the one with your data. To run groups side by side, set `TEST_DB_NAME` to a different name for each, such as `analyzer_test_golden`. It must start with `analyzer_test`.

**Web.** You need Node 22 or later. The development server uses the API of the running stack.

```
cd apps/web
npm ci
npm run dev        # http://localhost:5174
npm test
npm run lint
```

After changing an API route or its types, update the description that the screens are built against:

```
cd apps/api
uv run python -m scripts.export_openapi
cd ../web
npm run api:types
```

On Windows, if `npm test` fails with "Vitest failed to find the current suite", the terminal opened the folder with a lower-case drive letter. Run `cd C:\...` with a capital C and try again.

## Rules that must not break

| Rule | Where it is checked |
|---|---|
| A company cannot read or change another company's data. Postgres enforces this as well as the API. | `apps/api/tests/isolation` |
| Figures equal a dataset calculated by hand, and equal the sum of the orders behind them. | `apps/api/tests/golden` |
| A missing figure says "Not available" and why. It is never zero or a guess. | `apps/api/tests/golden`, `apps/web/src/components/working.test.tsx` |
| Every figure names its definition, dates, rows used, rows left out, and files. | Same two places |
| The same file twice does not count twice, and an import can be undone. | `apps/api/tests/integration/test_imports.py` |
| Every screen of the demo company says its data is invented. | `apps/web/src/app/screens.test.tsx` |

Sales figures are defined only in `apps/api/app/metrics/sales.py`. Use it for any new screen or report; do not calculate a figure anywhere else.

## Before real companies use it

The specification allows a supervised trial only after a security review, a secure deployment, and a privacy policy and terms. None of these is done. For the deployment:

- Set `ENVIRONMENT=production` on the API and worker. They then refuse to start with the local passwords. `docker-compose.yml` is for local use and sets `development`.
- Use Postgres 17 or later. The worker needs its `MAINTAIN` permission.
- Serve everything over HTTPS.
- Behind a load balancer, set nginx's `real_ip`. Without it all visitors share one rate limit.
- With a hosted Supabase project, build the web image with `VITE_AUTH_URL` and `VITE_AUTH_KEY`, set `AUTH_ORIGIN` on the web container, and set `AUTH_ISSUER` and `AUTH_JWKS_URL` on the API.
- Connect a real email service. Invitations send no email yet: the invited person sees them after signing in with that address.
- Set up database backups and test restoring one.
