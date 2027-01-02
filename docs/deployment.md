# Deployment

How the live version is set up, how to put a new version online, and what its free plans cannot do.

| Part | Where |
|---|---|
| Web pages | Files on [Vercel](https://vercel.com), Hobby plan |
| API and worker | One container on [Render](https://render.com), free plan, Singapore |
| Database and sign-in | One [Supabase](https://supabase.com) project, free plan, Singapore |
| Address for people | https://ai-business-analyzer.vercel.app |
| Address of the API | https://business-analyzer-y0io.onrender.com. Who opens it in a browser is sent to the pages |

```
browser ──HTTPS──► Vercel: pages and scripts only
   ├────HTTPS──► Render container: nginx ─► API ─┐
   │                               worker ───────┤ encrypted, certificate checked
   └────HTTPS──► Supabase sign-in                └─► Supabase Postgres 17
```

The browser calls the API directly and not through Vercel. So Vercel never sees a company's files or figures, the limits on requests still count each visitor's real address, and a large file needs to fit one host only. nginx allows these calls for one address, `WEB_ORIGIN`. Nothing is sent in a cookie, so another site cannot use somebody's sign-in.

The free server sleeps after 15 minutes without visits and then needs about a minute. The pages are there at once, wake it up while the person signs in, and say so when it takes longer.

The container is built from [ops/production/Dockerfile](../ops/production/Dockerfile). It starts the API and the worker, waits until the API answers, and only then opens the door. If one of the three programs stops, the container stops and Render starts it again.

The worker runs forecasts and the other analyses in a process of their own, which ends when they are done. Their libraries need about 170 MB. Kept in the worker, they left too little memory for the next import. If memory runs out, only that process is stopped.

## What protects the data

- **Three database roles.** The container knows only `analyzer_app` and `analyzer_worker`, which cannot get around the row rules of a company. The owner's password is not on the server. It is used only for database changes, from a trusted computer.
- **Supabase's own web interface to the tables is off**, and its roles have no rights on them. `python -m app.core.setup_db` takes those rights away again on every run.
- **Encryption everywhere.** The API refuses to start unless both database addresses use `sslmode=verify-full`, and the database refuses connections without encryption.
- **Passwords never reach our code.** Supabase checks them. Sign-in needs a confirmed email address and at least 10 characters.
- **The browser** may load scripts from the pages' own address only, and call the API and the sign-in service only. Vercel sends the same protecting headers as nginx, and a test compares the two.
- **Requests are limited** for each visitor's real address, which Cloudflare writes in `CF-Connecting-IP` in front of Render.

## Settings of the container

Set these on Render as environment variables. Never write the values into the repository.

| Name | Value |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://analyzer_app.<project>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=verify-full&sslrootcert=/srv/ops/database-ca.crt` |
| `WORKER_DATABASE_URL` | The same with `analyzer_worker` and its own password |
| `REQUIRE_DATABASE_TLS` | `true` |
| `DATABASE_CONNECTIONS` | `4`. Supabase's session pooler allows 15 for each role |
| `AUTH_ISSUER` | `https://<project>.supabase.co/auth/v1` |
| `AUTH_JWKS_URL` | `https://<project>.supabase.co/auth/v1/.well-known/jwks.json` |
| `AUTH_ORIGIN` | `https://<project>.supabase.co` |
| `WEB_ORIGIN` | The address of the pages, `https://ai-business-analyzer.vercel.app`. Empty when this container serves them itself |
| `VITE_AUTH_URL` | `https://<project>.supabase.co/auth/v1`. Used while building |
| `VITE_AUTH_KEY` | The project's publishable key. It is public, and used while building |
| `TRUSTED_PROXIES` | `0.0.0.0/0`, because only Render's own network reaches the container |
| `REAL_IP_HEADER` | `CF-Connecting-IP` |
| `STRICT_TRANSPORT_SECURITY` | `max-age=31536000` |
| `MAX_UPLOAD_ROWS`, `MAX_UPLOAD_BYTES` | `50000`, `10485760` for 512 MB of memory |
| `WORKER_MEMORY_MB` | `340` for 512 MB of memory. It counts for the worker, and again for the process that runs the analyses |
| `MAX_COMPANY_BYTES` | `62914560`, so that one company cannot fill the 500 MB of the free database |
| `UPLOADS_AT_ONCE` | `1` for 512 MB of memory |
| `QUESTIONS_AT_ONCE` | `1` |
| `PUBLIC_URL`, `MAIL_SERVER`, `MAIL_USER`, `MAIL_PASSWORD`, `MAIL_FROM` | Optional, for invitations by email. The server as `host:port`. Mail is encrypted with STARTTLS; set `MAIL_SECURITY` to `tls` when the provider wants that. Render's free plan closes the usual ports 25, 465 and 587, so choose a provider that also offers 2525 |
| `GEMINI_API_KEY` | Optional. Without it the AI says that it is not set up. The README says [what is sent](../README.md#turn-on-the-ai) |
| `GEMINI_MODEL` | `gemini-3.8-flash`, unless set. Needs Gemini 3 or later |
| `GEMINI_BACKUP_MODELS` | `gemini-3.5-flash-lite,gemini-3.6-flash`, unless set. They are asked in this order while the first is busy, slow or used up. Each has its own daily limit. The small one is first, because it still answers when the others are overloaded. Empty for none |
| `GEMINI_PAID` | `true` only if the key belongs to a Google project with billing. Owners then have to agree again, because other terms apply |
| `ANTHROPIC_API_KEY` | Optional, and used only without a key for Gemini. Everything is billed to this key |

## Putting a new version online

1. All checks on GitHub are green. Make a [backup](restore-drill.md).
2. **Database first.** From a trusted computer, in `apps/api`, with the settings above plus `OWNER_DATABASE_URL` (the role `postgres.<project>`): `python -m app.core.setup_db`. It is safe to run again. Migrations must keep working with the version that is still online.
3. **Sign-in settings**, when [supabase/config.jsonc](../supabase/config.jsonc) changed: `npx supabase config diff --remote=<project>`, then `npx supabase config push --remote=<project>`.
4. Start a deployment of the branch on Render. The old version stays online until the new one answers at `/api/v1/health`.
5. **The pages.** In `apps/web`, with `VITE_API_URL` (the address of the API), `VITE_AUTH_URL` and `VITE_AUTH_KEY` set: `npm run build:vercel`, then `npx vercel deploy --prebuilt --prod`. The first time, `npx vercel link` connects the folder with the project. All three values are public.
6. Run `bash ops/check-site.sh https://ai-business-analyzer.vercel.app https://business-analyzer-y0io.onrender.com`. Then sign in and open one figure's source.

**Going back:** choose the earlier deployment on Render and "Rollback", and the same on Vercel. Database changes stay, which is why they must fit both versions. Without Vercel, empty `WEB_ORIGIN` and the container serves the pages itself again.

Two changes do not fit once they are used.

**Sales without order numbers** (added after phase 9A, no migration). The versions before it cannot open an upload that was answered with "One sale, no order number". The stored sales themselves stay readable. Before the rollback, run this as the owner: `update upload set answers = answers - 'row_is' where answers->>'row_is' = 'sale'`.

**More columns of a sales file** (migration `0012`). The versions before it do not know the category, salesperson, payment method and type of customer. They cannot show figures from a file with a typed salesperson, payment method or type of customer, or open one that was answered with "I am not sure" about its costs. The downgrade below cleans this up. To go back past it:

1. See how many such sales there are, as the owner: `select organisation_id, count(*) from order_line where quantity is not null and num_nonnulls(line_number, product_ref) = 0 and is_current group by 1`.
2. Make a backup. In `apps/api`, still with the newer code and with `OWNER_DATABASE_URL` set, run `python -m alembic downgrade 0011`. **This deletes these sales and the five new columns.** The files stay stored, so "Read this file again" brings them back after the next update.
3. Roll back on Render.

**Orders without products** (migration `0010`). The versions before it cannot read such an order. To go back past it when companies have already uploaded some:

1. See how many there are, as the owner: `select organisation_id, count(*) from order_line where quantity is null and is_current group by 1`. With none, only the rollback is needed.
2. Make a backup. In `apps/api`, still with the newer code and with `OWNER_DATABASE_URL` set, run `python -m alembic downgrade 0009`. **This deletes these orders**, and the revenue of those companies falls by them.
3. Roll back on Render, and tell the companies to upload those files again after the next update.

## Limits of the free plans

| Limit | What people notice |
|---|---|
| Render stops the container after 15 minutes without visits | The pages open at once, the first figures take about a minute |
| Vercel's Hobby plan is for personal projects that earn nothing | Fine for testing. A company that uses the product needs the Pro plan, or the pages go back into the container |
| A tenth of a processor | The first visit to a page after an import takes up to 4 seconds, later ones about a second. A large import takes some minutes. The [runbook](runbook.md#on-the-live-server) has the measurements |
| 512 MB of memory | Files up to 50,000 rows and 10 MB. The analysis of 50,000 subscriptions can fail right after another very large import. The page then says so and offers "Try again" |
| Supabase sends sign-in emails only to members of the project's team, two an hour | **Other people cannot sign up yet.** Connect an email service under Authentication, Emails, SMTP |
| Supabase pauses a project after about a week without use | Start it again on its dashboard |
| The free plan does not include backups | [Make your own](restore-drill.md) before real data goes in, and every day after that |
| Without an email service, invitations are not mailed | The screen asks the owner to tell people themselves |

## Before a real company uses it

- A paid plan on both services, an own domain and an own email service.
- A security test by somebody outside the project. The [review](security-review.md) so far is our own.
- An alarm on `/api/v1/status`. See the [runbook](runbook.md).
- A privacy policy and terms. A qualified person has to say which data-protection law applies.
