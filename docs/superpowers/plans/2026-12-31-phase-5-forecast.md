# Business Analyzer, phase 5: Forecast

**Goal:** a manager sees what the coming weeks are likely to bring in, how far off such forecasts were in the past, and which simple rule they beat.

**Architecture:** the worker works out the forecast after each sales import and stores it as an `analysis_run`, like churn risk. The weekly figures come from the same query as "Revenue over time" on Sales, so history and screens cannot disagree.

**Added library:** statsmodels (exponential smoothing, ARIMA). Only the worker loads it.

**Spec:** [2026-12-31-business-analyzer-redesign-design.md](../specs/2026-12-31-business-analyzer-redesign-design.md), sections 5, 8 and 9

## Global constraints

The constraints of [phases 0 to 3](2026-12-31-phases-0-to-3.md) and [phase 4](2026-12-31-phase-4-customers-products.md) apply, and:

- Fewer than 26 full weeks in a row: no forecast, only the reason.
- Every accuracy figure comes from weeks the method had not seen.
- A method replaces a simple rule only when the tests show that it is better. Otherwise the screen says so and shows the simple rule.
- A yearly season is used only from 104 weeks.

## Decisions the spec left open

| Question | Decision | Why |
|---|---|---|
| What is forecast | Revenue per calendar week, Monday to Sunday, for the whole company | The one figure every company has |
| Weeks used | Full weeks only. The first and last week are left out and counted when the data covers part of them. A week that only lacks weekdays without any order in half a year, such as Sundays, is full | A half week looks like a fall |
| Weeks without orders | Up to 3 in a row count as zero. After 4 or more, only the weeks since then are used, and the screen says so | A gap that long is more often a missing file than a closed shop |
| How far ahead | A sixth of the history, at most 13 weeks | 26 weeks cannot say much about the next 13 |
| Tests | 10 rounds. Each stands at an earlier week, forecasts the same number of weeks with only the weeks before it, and is compared with what happened | This is how the forecast will be used |
| Simple rules | The average of the last 8 weeks, and the last week again. From 104 weeks, instead of the last week: the same week last year, as it was and with the growth since | The last week alone is too easy to beat. Repeating last year was too low in all 10 tests of the growing demo company. With the growth, the error on made-up growing companies fell from 20% to 8% |
| When methods disagree | The comparison shows what each of them expects | On the demo company two rules with almost the same error expect 30 and 45 lakh |
| Always wrong in the same direction | The screen counts the tests that were too low and too high | An error says how far off a forecast is, not which way |
| Better than a simple rule | At least 10% less error over all rounds, and closer in at least 9 of 10 rounds | Measured on made-up companies. With 8 of 10 and no least saving, 19 of 60 without any pattern were told that a method was better. With this rule 9 of 190 were, and 18 of 20 real trends and seasons were still found |
| Error | What the forecasts were off by, added up, as a share of what was sold in those weeks | Works with weeks of zero, and can be checked with a calculator |
| Range | Wide enough to have held 8 in 10 of the errors made that many weeks ahead. The rounds are also used to check it: each is compared with the range from the other rounds | No assumption about how errors are spread |
| Total of the weeks ahead | Has its own range, from the errors of the totals | Errors of single weeks partly cancel out, so adding up ranges would exaggerate |
| Yearly season | Two smooth waves a year, fitted on the weeks before the forecast | 52 separate weekly values cannot be learned from two years |

## Tasks

### 1. The method
- [x] `metrics/sales.py`: `by_week(db, organisation, data) -> list[Bucket]`, sharing its query with `over_time`.
- [x] `analytics/forecast.py`: `predict(weeks: list[Bucket]) -> dict`, pure, and `analyse(session, organisation)`.
- [x] **Check:** `tests/unit/test_forecast.py`: a planted trend and a planted yearly season are found; noise stays with a simple rule; later weeks change no earlier test; errors and ranges match values worked out by hand; 25 weeks are refused and 26 are not.

### 2. Stored and served
- [x] Migration 0005: `analysis_run` accepts `forecast`.
- [x] `runs.ANALYSES["forecast"]`, `GET /analyses/forecast`.
- [x] **Check:** history equals the Sales figures week by week; the demo company's simple rules and errors are worked out a second time in plain Python; other companies get 404.

### 3. Screen
- [x] Phone navigation: four screens and "More", because phases 5 to 8 add more than fit.
- [x] Forecast: the total ahead with its range, a chart of history and forecast, how accurate it was, the test rounds, and all methods compared.
- [x] **Check:** loading, empty, partial and error states; keyboard; 390 px; accessibility audit; 60,000 rows.

## Review focus

Inputs the spec implies but does not list, each with a test:

1. Two years of sales with three months missing in the middle.
2. Weeks in which returns outweigh sales, so revenue is negative.
3. The same revenue every week, so every method is exactly right.
4. A company that sells a few times a month, so most weeks are zero.
5. A method that cannot be fitted to some weeks.
