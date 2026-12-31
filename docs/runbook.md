# Runbook

For whoever keeps the service running: how to see that something is wrong, and what to do.

## Is it working?

| Address | Answers | Use it for |
|---|---|---|
| `/api/v1/health` | 200 when the API reaches the database | The host's own check. When it fails, the host starts the container again |
| `/api/v1/status` | 200, or 503 with the reason | Your alarm |

`bash ops/check-site.sh https://your-address` checks both, and whether the site is closed where it should be. It changes nothing.

**Set an alarm.** Let a monitoring service open `/api/v1/status` every few minutes and write to you when it is not 200. On Render's free plan this also keeps the container awake, which uses up its free hours.

## What to do

| What you see | What it means | What to do |
|---|---|---|
| `worker_silent` | The worker gave no sign of life for 2 minutes. Imports, reports and answers wait | Right after a start, wait a minute. Otherwise look at the log and start the container again. Nothing is lost: waiting jobs go on |
| `queue_stuck` | A job has waited for more than 15 minutes, although the worker is there | One company has a very large import, or many at once. Look in the log for the same job again and again. After 3 attempts it is stopped and the person sees a message |
| `/health` fails, `/status` too | The database cannot be reached | On Supabase's dashboard: is the project paused, or its disk full? A project on the free plan is paused after about a week without use |
| People see "This took too long" | A query took more than 30 seconds | See the load test below. A longer period or a larger company needs a larger server |
| People see "Other files are being read right now" | Several large files arrived at once | Normal for a moment. If it stays, look at the memory and raise `UPLOADS_AT_ONCE` on a larger server |
| "The email could not be sent" next to an invitation | The mail server refused it, or was away for more than an hour | Look for `An invitation was not mailed` in the log. The invitation works anyway. Withdraw it and invite again to send a new mail |
| The assistant says its key is not accepted | `ANTHROPIC_API_KEY` is wrong, or its account has no money left | Look at the account of the model provider |

## The load test

`python ops/load/load.py` fills a company with 200,000 order lines and lets 20 people open screens for 45 seconds. The target is that 95 of 100 visits to a screen are complete within 2 seconds.

| 31 December 2026, local copy (16 processors) | 95 of 100 within | Slowest |
|---|---|---|
| Overview | 0.19 s | 1.96 s |
| Sales | 0.07 s | 1.13 s |
| Orders | 0.07 s | 0.72 s |
| Customers | 0.58 s | 1.23 s |
| Products | 0.85 s | 1.29 s |
| Forecast | 0.22 s | 0.36 s |
| Your data | 0.11 s | 0.13 s |

The file was imported in 44 seconds, and all analyses were done 10 seconds later.

**What makes it fast:** an answer is calculated once and kept in memory until an import, an undone import or a changed setting. The slowest visits are the first ones. Without that, Overview took 4 seconds, because each figure reads all 200,000 lines, which takes 0.3 to 1 second for each request.

**What it does not show:** the live server has one small processor and was not tested with this load. It accepts files of 50,000 rows, and the first visit after an import takes longer there.

## The log

It is on Render under Logs. It holds the time, kind and place of each error, never its text, because that could quote a customer's file. To find the reason, use the same file in a copy of the product on your computer.

Requests are logged with their path and without what comes after `?`.

## Backups

See the [restore drill](restore-drill.md). Make one before each change to the database, and every day as soon as real data is in it.

## A new version

See [deployment](deployment.md). It also says how to go back.
