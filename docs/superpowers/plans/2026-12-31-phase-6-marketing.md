# Business Analyzer, phase 6: Marketing

**Goal:** a manager sees what each marketing channel cost and, only when their file says so, what it brought in.

**Architecture:** one new module, `metrics/marketing.py`, defines every marketing figure in SQL. The routes and the screen only show them. Later phases (Actions, Reports, Assistant) call the same functions.

**Added libraries:** none

**Spec:** [2026-12-31-business-analyzer-redesign-design.md](../specs/2026-12-31-business-analyzer-redesign-design.md), sections 5, 8 and 9

## Global constraints

The constraints of [phases 0 to 3](2026-12-31-phases-0-to-3.md) apply, and:

- Return on ad spend = attributed revenue ÷ spend. Without attributed revenue, the screen shows spend and clicks only.
- An empty cell is not a zero. It is left out and counted.

## Decisions the spec left open

| Question | Decision | Why |
|---|---|---|
| Some rows have attributed revenue and others do not | The return is worked out from the rows that have it, and the screen says how much of the spend that is | Dividing by all spend would make a channel look worse only because a cell is empty |
| How the return is written | 3.24×, explained as "each 1 spent brought in 3.24" | Its usual form. A percentage is easily read as profit |
| Which dates "last 12 months" means | The 12 months up to the last day of marketing data | A company can have marketing and no sales, and the two files can end on different days. The screen shows the dates |
| Comparison with an earlier period | Only when both periods are complete: every row has the cell the figure needs | Otherwise the change may only show which cells were filled in |
| Whether attributed revenue is true | The screen says that it comes from the file, and that channels can each count the same order | The file does not say which orders it is about |
| More credited than sold | When the orders cover the whole period and bring in less than the files credit to marketing, the screen says so with both amounts | Found on the demo company, whose ads brought in twice its sales. The demo is corrected too |
| Colour of a change in spend | None | Spending less can be a saving or a lost chance |

## Tasks

### 1. Figures
- [x] `metrics/marketing.py`: `data_range(db, organisation) -> Period | None`, `summary(db, organisation, period, data) -> list[Figure]` with the keys `spend`, `clicks`, `attributed_revenue`, `return_on_ad_spend`, and `channels(db, organisation, period, data, limit, offset) -> ChannelList`.
- [x] `metrics/figure.py`: unit `multiple`, and `coverage_of` (`revenue` or `spend`).
- [x] `GET /metrics/marketing/summary` and `GET /metrics/marketing/channels`, with the same dates as the other figures.
- [x] **Check:** `tests/golden/test_marketing.py`, worked out by hand: no attributed revenue gives no return anywhere; partly filled in; zero spend; another currency; comparisons. The demo company is recalculated in plain Python. Other companies get 404.

### 2. Screen
- [x] Marketing after Forecast in the menu; four figures; a table by channel with spend, share, clicks, attributed revenue and return.
- [x] Without attributed revenue: two figures and three columns, and what to add to the file.
- [x] `NoSales` becomes one form of a general `NoData`, so a first marketing import updates the screen by itself too.
- [x] The Data screen no longer says that Marketing comes later.
- [x] **Check:** loading, empty, partial and error states; 390 px; keyboard; accessibility audit; 60,000 rows.

## Review focus

Inputs the spec implies but does not list, each with a test:

1. A channel with attributed revenue of 0 has a return of 0, which is not the same as no return.
2. A free channel: clicks and revenue with a spend of 0.
3. One channel with attributed revenue and one without, in the same period.
4. Negative attributed revenue, from refunds.
5. A marketing file in another currency than the company's.
