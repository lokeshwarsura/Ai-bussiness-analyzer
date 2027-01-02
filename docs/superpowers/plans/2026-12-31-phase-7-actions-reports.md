# Business Analyzer, phase 7: Actions and Reports

**Goal:** a manager sees what is worth doing, with the figures that say so, and can hand the figures of a period to somebody as a PDF or a spreadsheet.

**Architecture:** the answers that the screens get come from route functions that take a company, its database session and a period. Actions and reports call those same functions, so they have no calculations of their own that could differ. `insights/actions.py` holds the written rules. `reports/` puts the answers into sections once, and two writers turn the sections into a PDF and a workbook. The worker makes both files and stores them.

**Added libraries:** fpdf2 with uharfbuzz (PDF), Babel (amounts written as browsers write them), pypdf (only to read the PDF in tests). IBM Plex Sans font files, under the SIL Open Font License.

**Spec:** [2026-12-31-business-analyzer-redesign-design.md](../specs/2026-12-31-business-analyzer-redesign-design.md), sections 4, 6, 8, 9 and 12

## Global constraints

The constraints of [phases 0 to 3](2026-12-31-phases-0-to-3.md) apply, and:

- A suggestion comes from a written rule and shows the figures that triggered it. No match means no suggestion. It never promises an effect.
- Report figures equal screen figures. Reports call the same functions.
- Demo data is labelled on every page and every sheet.
- Owners and analysts make reports. Viewers read them. Making, downloading and deleting one is in the audit log.
- Text in a spreadsheet can never run as a formula.
- The web process never loads the PDF library.

## Decisions the spec left open

| Question | Decision | Why |
|---|---|---|
| Rules | 1. A category or product sold below cost with a discount above the company's. 2. A product sold below cost without that. 3. A channel that brought in less than was spent on it. 4. Customers who are past their usual gap. 5. Subscribers likely to cancel. 6. A product with more unhappy reviews than the others. 7. Products bought together | Each uses a figure that already has a definition and a minimum |
| How many | At most 3 for each rule, the largest first | A long list is not a priority |
| Least data | 10 orders for rules 1 and 2, 28 days of marketing for rule 3, 10 judged reviews for rule 6 | One bad order is not a pattern |
| Discount | Discounts ÷ what the goods would have cost without them, for lines that are not returns. A line without a discount counts as none, once any line has one | The spec's example rule needs it. Files leave the cell empty when there was no discount |
| Rules without a match | Listed, with what they looked for or what they still need | So an empty screen is not mistaken for a broken one |
| Dates of a report | Chosen when it is asked for, from the sales data. Marketing uses the same dates. Forecast, churn and reviews have no period and say which days they cover | One report, one period |
| One report, two files | Both are written from the same sections | They cannot disagree |
| After a new import | The report stays as it was. The list says that the figures may have changed since | A report that somebody already has must not change |
| Long tables | The PDF shows a table of up to 14 rows whole, and of a longer one the first 10 with how many there are. The workbook has up to 5,000 rows | A PDF is for reading, a workbook for the rest |
| Analyses that are still running | The report waits for them, for about a minute at most | Otherwise a report asked for right after an import would lack the forecast |
| How many reports | 30 an hour for each company | Each takes the worker a few seconds |
| Who can download | Everybody in the company, also viewers | The spec lets viewers read reports |
| An earlier value of zero or less | Shown as it was, without a percentage, on the screens and in the reports | "No earlier period" would not be true |
| A rule whose analysis has not run | Says so and can be started from there | Happens after an update that changes a method |
| Letters the PDF font lacks | Shown as a box, with a line that the workbook has the full text | Latin, Greek, Cyrillic and Devanagari are covered |

## Tasks

### 1. Actions
- [x] `metrics/sales.py`: `discount_rate(db, organisation, period, filters) -> Figure`. `metrics/marketing.py`: `summary(…, channel=None)`.
- [x] `insights/actions.py`: `actions(chosen: Dates) -> Actions`, and `GET /organisations/{id}/actions`.
- [x] **Check:** `tests/golden/test_actions.py`: every rule with a match, without a match and with too little data; the evidence equals the screens.
- [x] Actions screen.

### 2. Reports
- [x] Migration 0006 and `Report` in `core/models.py`.
- [x] `reports/sections.py`: `sections(context, period) -> Document`; `reports/workbook.py` and `reports/pdf.py`: `write(document) -> bytes`; `reports/amounts.py`.
- [x] `reports/tasks.py` (job), `reports/routes.py`: list, make, download, delete.
- [x] **Check:** `tests/integration/test_reports.py`: every number of the workbook and the PDF equals what the screens get from the API; roles; audit log; formulas; demo label; other companies get 404; failure.
- [x] Reports screen.

### 3. Together
- [x] **Check:** loading, empty, partial and error states; 390 px; keyboard; accessibility audit; 60,000 rows.

## Review focus

Inputs the spec implies but does not list, each with a test:

1. A product called `=HYPERLINK(...)` in the workbook, and one with control characters.
2. A product name in Hindi, and one in a script that the font lacks.
3. A company with marketing or subscriptions and no sales.
4. An import that finishes while a report is waiting.
5. A period without any order.
