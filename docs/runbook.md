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
| `The process of the analyses ended with code …` in the log | Forecasts and other analyses run in a process of their own, and it broke down. Code `-9` means that the server ran out of memory. Imports go on, and the analysis is tried again, up to 3 times in all | Nothing, if it happens once. If a page keeps saying that its analysis failed, start the container again and press "Try again" there. If that does not help, the company is too large for this server |
| People see "This took too long" | A query took more than 30 seconds | See the load test below. A longer period or a larger company needs a larger server |
| People see "Other files are being read right now" | Several large files arrived at once | Normal for a moment. If it stays, look at the memory and raise `UPLOADS_AT_ONCE` on a larger server |
| "The email could not be sent" next to an invitation | The mail server refused it, or was away for more than an hour | Look for `An invitation was not mailed` in the log. The invitation works anyway. Withdraw it and invite again to send a new mail |
| The AI says this server's key is not accepted | `GEMINI_API_KEY` (or `ANTHROPIC_API_KEY`) is wrong or was deleted, or its account has no money left. A new key from Google can need a minute | Look at the keys in [Google AI Studio](https://aistudio.google.com/apikey), or at the account with Anthropic |
| The AI says its provider is busy | Google had no room for a free key at that moment, on any of the models. The log says which model rests, and for how long | Wait a minute. If it happens often, add another model to `GEMINI_BACKUP_MODELS`, or use a paid key |
| The AI says its provider allows no more requests today | The free key has used up its day on every model | Wait until tomorrow, look at [the limits](https://aistudio.google.com/rate-limit), or turn on billing and set `GEMINI_PAID=true` |
| The AI is off in every company after a change of its key | Another provider or other terms apply, and owners agreed only to the earlier ones | An owner reads what is sent and turns it on again |

## The load test

`python ops/load/load.py` fills a company with 200,000 order lines and lets 20 people open screens for 45 seconds. The target is that 95 of 100 visits to a screen are complete within 2 seconds.

| 1 January 2027, local copy (16 processors), 30 seconds | 95 of 100 within | Slowest |
|---|---|---|
| Overview | 0.11 s | 2.39 s |
| Sales | 0.06 s | 1.28 s |
| Orders | 0.25 s | 0.73 s |
| Customers | 0.37 s | 0.95 s |
| Products | 0.16 s | 1.08 s |
| Forecast | 0.17 s | 0.27 s |
| Your data | 0.11 s | 0.11 s |

The file was imported in 46 seconds, and all analyses were done 10 seconds later.

**What makes it fast:** an answer is calculated once and kept in memory until an import, an undone import or a changed setting. The slowest visits are the first ones. Without that, Overview took 4 seconds, because each figure reads all 200,000 lines, which takes 0.3 to 1 second for each request.

### On the live server

The free server has a tenth of a processor, so it was measured with a smaller load on 1 January 2027: the demo company, and five people opening screens at once.

| What | Time |
|---|---|
| Demo company ready | 31 s |
| Forecast and the other analyses of the demo ready | less than 102 s |
| First visit to a screen, while the analyses still ran | 0.2 to 4.2 s (Overview 1.7 s) |
| The same screens again | 0.3 to 1.1 s (Overview 1.0 s) |
| Five people at once, 27 visits: 95 of 100 within | 3.4 s |
| Slowest of these visits | 3.7 s |

No request failed. **The target of 2 seconds is not met there.** It needs a server with more processor. How much was not measured. 200,000 order lines were never tried on the live server, because it accepts files of 50,000 rows only.

## The log

It is on Render under Logs. It holds the time, kind and place of each error, never its text, because that could quote a customer's file. To find the reason, use the same file in a copy of the product on your computer.

Requests are logged with their path and without what comes after `?`.

## Backups

See the [restore drill](restore-drill.md). Make one before each change to the database, and every day as soon as real data is in it.

## A new version

See [deployment](deployment.md). It also says how to go back.
