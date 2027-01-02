# Business Analyzer

Shows a company its sales figures, and lets an owner or manager trace every number back to the files and rows it came from.

Phases 0 to 8 of the [specification](docs/superpowers/specs/2026-12-31-business-analyzer-redesign-design.md) are built: sign-in, companies and roles, file import with undo, and the Overview, Sales, Customers, Products, Forecast, Marketing, Actions, Assistant and Reports screens. It also recognises the files of other systems, and it is [online on free plans](docs/deployment.md) for a trial. The plans for [phase 4](docs/superpowers/plans/2026-12-31-phase-4-customers-products.md), [phase 5](docs/superpowers/plans/2026-12-31-phase-5-forecast.md), [phase 6](docs/superpowers/plans/2026-12-31-phase-6-marketing.md), [phase 7](docs/superpowers/plans/2026-12-31-phase-7-actions-reports.md) and [phase 8](docs/superpowers/plans/2026-12-31-phase-8-assistant.md) list how segments, usual gaps, churn risk, review themes, the forecast, the return on ad spend and the suggestions are worked out, and how the assistant's answers are checked. See [Before real companies use it](#before-real-companies-use-it).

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

### Turn on the assistant

The assistant needs an API key from [Anthropic](https://platform.claude.com). Everything else works without one.

1. Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`. Questions are billed to that key, at most 60 an hour for each company.
2. Run `docker compose up --build --wait` again.
3. As an owner, open **Assistant** and choose **Turn on**. It is off for every company until an owner does this.

The model picks figures that the app has looked up. It cannot write one: an answer with any other number is thrown away. Anthropic gets the question, up to six earlier questions and answers of the same person, today's date, the currency, totals, the names and totals of products, categories, regions, channels and campaigns, and words that stand out in reviews. It does not get customer IDs, single orders, whole reviews, file names, or the company's name, unless somebody types them into a question.

The default model, Claude Opus 5.6, works only for Anthropic accounts that allow data to be kept for 30 days. For others, set `ASSISTANT_MODEL=claude-opus-5-5`. Older models may refuse the settings that the app sends.

## Work on it

| Folder | Contents |
|---|---|
| `apps/api` | Python API and background worker |
| `apps/web` | React screens |
| `demo` | Generator for the invented demo company |
| `ops` | The live container, backups, and checks of the whole product |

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

**The whole product.** These use the running stack and need only Python.

```
python ops/backup/drill.py     # makes a backup and restores it into an empty copy
python ops/load/load.py        # 200,000 order lines, 20 people at once
bash ops/check-site.sh http://localhost:5173
```

## Rules that must not break

| Rule | Where it is checked |
|---|---|
| A company cannot read or change another company's data. Postgres enforces this as well as the API. | `apps/api/tests/isolation` |
| Figures equal a dataset calculated by hand, and equal the sum of the orders behind them. | `apps/api/tests/golden` |
| A missing figure says "Not available" and why. It is never zero or a guess. | `apps/api/tests/golden`, `apps/web/src/components/working.test.tsx` |
| Every figure names its definition, dates, rows used, rows left out, and files. | Same two places |
| The same file twice does not count twice, and an import can be undone. | `apps/api/tests/integration/test_imports.py` |
| The assistant shows no number that a look-up did not return, and sends no customer records. | `apps/api/tests/golden/test_assistant.py`, `apps/api/tests/unit/test_assistant.py` |
| Every screen of the demo company says its data is invented. | `apps/web/src/app/screens.test.tsx` |

Sales figures are defined only in `apps/api/app/metrics/sales.py`. Use it for any new screen or report; do not calculate a figure anywhere else.

## Before real companies use it

The specification allows a supervised trial only after a security review, a secure deployment, and a privacy policy and terms. There is [our own review](docs/security-review.md) and a [deployment on free plans](docs/deployment.md). A test by somebody outside the project, a privacy policy and terms are missing. For your own deployment:

- Set `ENVIRONMENT=production` on the API and worker. They then refuse to start with the local passwords. `docker-compose.yml` is for local use and sets `development`.
- Use Postgres 17 or later. The worker needs its `MAINTAIN` permission.
- Serve everything over HTTPS.
- Behind a load balancer, set nginx's `real_ip`. Without it all visitors share one rate limit.
- With a hosted Supabase project, build the web image with `VITE_AUTH_URL` and `VITE_AUTH_KEY`, set `AUTH_ORIGIN` on the web container, and set `AUTH_ISSUER` and `AUTH_JWKS_URL` on the API.
- Connect a real email service, for the sign-in emails and for invitations (`MAIL_SERVER` and the settings beside it). Without it, the invited person sees the invitation after signing in with that address.
- Make a [backup](docs/restore-drill.md) every day, and practise restoring one.
- Set an alarm on `/api/v1/status`. The [runbook](docs/runbook.md) says what to do when it goes off.
