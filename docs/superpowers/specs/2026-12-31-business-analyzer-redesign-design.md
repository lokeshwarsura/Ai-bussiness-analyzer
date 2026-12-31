# Business Analyzer: redesign and rebuild

Date: 2026-12-31
Repository: `lokeshwarsura/Ai-bussiness-analyzer`
Status: draft, waiting for approval

## 1. Intent

A hosted product where a company signs up, uploads its own business data, and gets analysis it can trust enough to act on.

**Success means:** an owner or manager can trace any number on screen to their own data, and the number matches what they would get by calculating it themselves.

## 2. Where the app stands today

Read from the code on 2026-12-31 (front-end screens only partly). The app was not run.

- React front end (one 1,208-line `App.jsx`), FastAPI back end, SQLite.
- Six unrelated sample datasets (retail, telecom, Walmart, Amazon products, social ads, customer demographics). Together they describe no real company.
- Typed-in or invented values:
  - monthly sales trend: total split by made-up percentages
  - chat answers on churn and forecast: fixed text (average weekly sales given as $1.17M; the Walmart data averages about $47.1M company-wide)
  - Suggestions screen: three fixed paragraphs
  - PDF and Excel reports: several fixed totals, fallback values and action items
  - marketing: one fixed "25% higher CTR" recommendation
  - campaign upload: random ROI when the column is missing
- No sign-in. An upload replaces a whole table, with very little validation.
- No automated tests or Python dependency file seen.

## 3. Goals, non-goals, anti-goals

**Goals**
- Many companies, each seeing only its own data.
- One connected data model per company.
- Every figure computed, explained and traceable.
- A professional, consistent, accessible interface.

**Non-goals (first release)**
- Billing and subscriptions.
- Live connectors (Shopify, QuickBooks and so on). CSV and Excel upload only.
- Mobile apps.
- Accounting, tax or financial advice.

**Anti-goals** (any of these is a failure)
- A number that is invented, typed in, or filled with a default.
- One company seeing anything of another's.
- A confident prediction from too little data.

## 4. Approaches

**Product shape**

| Option | Trade-off |
|---|---|
| A. One business's tool | Trustworthy and smaller, but no accounts or hosting |
| B. Polish the current app | Quick, but still not usable by a real company |
| C. Hosted product | Usable by many companies, most work |

**Chosen by the owner: A and C together.** A's connected data and honest figures, delivered as C's hosted multi-company product.

**Architecture**

| Option | Trade-off |
|---|---|
| One back end split into modules, plus Postgres | Simple to run and test; scales far enough |
| Mostly Supabase, with a small Python service | Less code, but business rules end up split across two places |
| Microservices | Independent scaling, far too much overhead now |

**Proposed: one modular back end.** It keeps every calculation in one tested place.

## 5. Trust rules

These override every feature. Each needs an automated test.

1. **No fabricated values.** Missing input shows "Not available" and what to upload to get it. No fallbacks, random fill or sample figures.
2. **Provenance.** Every figure can show: definition, date range, records used, records excluded, source uploads, time calculated.
3. **One definition per metric,** written once in the back end. Screens, reports and the assistant all call it.
4. **Minimum data.** Each analysis states its requirement and refuses below it.
5. **Predictions show their accuracy** on data the model did not see. If it does not beat a simple baseline, say so and show the baseline.
6. **Money** is stored as exact decimals with a currency. Currencies are never silently mixed.
7. **The assistant never does arithmetic or invents figures.** It calls the metric functions and quotes their results. A check rejects any reply containing a number that no function returned.
8. **Demo data** lives only in a separate demo company, labelled on every screen and report.

## 6. Users and roles

| Role | Can |
|---|---|
| Owner | Everything, including members and deleting the company |
| Analyst | Upload data, run analyses, export reports |
| Viewer | Read dashboards and reports |

Target business (assumption): companies that sell products or subscriptions to identifiable customers.

## 7. Data

**Tables:** organisation, user, membership, upload, upload_error, customer, product, order, order_line, subscription, marketing_spend, review, analysis_run, audit_log. Every business table carries `organisation_id`.

| Upload | Required columns | Optional | Unlocks |
|---|---|---|---|
| Sales | order id, line number or product, date, quantity, amount | customer id, unit cost, discount, region, channel, campaign | Overview, Sales, Forecast, Products |
| Customers | customer id | signup date, region, segment | Customer detail |
| Products | product id, name | category, unit cost | Profit and category views |
| Subscriptions | customer id, start date | end date, plan, price | Subscription churn |
| Marketing | date, channel, spend | campaign, impressions, clicks, conversions, attributed revenue | Marketing |
| Reviews | product, text | rating, date | Review themes |

**Import flow:** choose type → upload CSV or Excel → map columns → validation report (row, column, reason) → preview totals → confirm → commit in one transaction.

- Each import is a versioned batch that can be undone.
- Re-uploading the same order line updates it and never double counts.
- Ambiguous dates require the user to pick the format.
- Currency, timezone and financial-year start are set per company.
- Limit file size and rows. Escape spreadsheet formulas on export.

## 8. Metrics and analyses

| Item | Definition or method | Minimum |
|---|---|---|
| Revenue | Sum of line amounts, which are net of discounts; returns are negative lines | 1 order |
| Orders, average order value | Distinct orders; revenue ÷ orders | 1 order |
| Gross profit, margin | Revenue − quantity × unit cost, over lines that have a cost. Shows the share of revenue covered | cost present |
| Growth | Against the previous equal period and the same period last year | both periods |
| Segments | Recency, frequency, value scoring with visible rules (replaces K-means) | 100 customers |
| Churn, subscription | Subscribers at period start who cancelled during it ÷ subscribers at period start | 2 full periods |
| Churn risk, subscription | Classifier tested on a later time period; no columns that reveal the outcome | 500 subscribers, 50 cancellations |
| Lapsing customers, non-subscription | No purchase for longer than that customer's or segment's usual gap | 6 months |
| Forecast | Compare seasonal-naive, exponential smoothing and ARIMA by rolling backtest; show winner, error and range | 26 weeks; yearly seasonality needs 104 |
| Product pairs | Items bought together in the same order (replaces text similarity) | 500 multi-item orders |
| Return on ad spend | Attributed revenue ÷ spend. Without attributed revenue, show spend and clicks only | spend and revenue |
| Review themes | Sentiment and common terms, marked as estimates | 50 reviews |

The minimums are proposed starting values. Keep them in one config file.

## 9. Screens

| Screen | Content |
|---|---|
| Sign in, sign up, invite | Email verification, password reset |
| Setup | Company details, first upload, what each upload unlocks |
| Overview | Key figures with change, revenue trend, what needs attention |
| Data | Uploads, history, errors, completeness, undo |
| Sales | By time, product, category, region, channel; drill to orders |
| Forecast | History, forecast, range, accuracy |
| Customers | Segments, retention, at-risk list with reasons |
| Products | Performance, margin, pairs, review themes |
| Marketing | Spend and return by channel |
| Actions | Suggestions, each with the evidence behind it |
| Reports | PDF and Excel built from the same metric functions |
| Assistant | Questions answered from computed results, with sources |
| Settings | Members, roles, currency, export and delete data |

**Suggestions** come from written rules (example: a sub-category with negative margin and discount above the company average). Each shows the figures that triggered it. No match means no suggestion.

**Design direction:** calm and data-first. Neutral surfaces, one accent colour, no glowing orbs or cursor effects. Shared components for figure cards, charts and tables. Every screen has loading, empty, partial and error states. Desktop first, usable on tablet and phone, keyboard accessible (WCAG 2.2 AA).

### What happens to each current feature

| Current feature | In the rebuild |
|---|---|
| Executive dashboard | Overview and Sales; trend uses real order dates |
| K-means segments and scatter plot | Kept as Customers segments; rules replace K-means, scatter plot and income-based grouping dropped |
| Sales forecast | Kept; method chosen by accuracy testing |
| Churn prediction and at-risk list | Kept; lapsing-customer list added for non-subscription businesses |
| Single customer lookup and retention actions | Kept in Customers: search, reasons, rule-based actions with no invented effect sizes |
| Marketing analysis | Kept; return shown only with attributed revenue |
| Product search and similar products | Search kept in Products; similarity replaced by items bought together |
| Review sentiment | Kept as review themes in Products |
| Suggestions | Kept as Actions, worked out from the company's data |
| Chat assistant | Kept; answers from calculated results |
| PDF and Excel reports | Kept; same figures as the screens |
| Dataset upload and CSV templates | Replaced by the import flow; a template download for each upload type is kept |
| Summary of any uploaded sheet | Dropped; the import preview covers checking a file |

## 10. Structure

```
apps/
  web/                React + TypeScript + Vite
    src/{app, features/<screen>, components, lib/api}
  api/                FastAPI
    app/{core, auth, organisations, imports, metrics,
         analytics, insights, assistant, reports}
    migrations/       Alembic
    tests/{unit, integration, isolation, golden}
demo/                 generator for one consistent fictional company
docs/
docker-compose.yml    Postgres, api, worker, web
```

- Postgres with SQLAlchemy and Alembic. Row-level security as a second barrier between companies.
- A managed sign-in service (Supabase Auth proposed). Do not write password handling.
- A worker process runs imports, forecasts and reports from a job table.
- Front-end API types generated from the back end's OpenAPI schema.
- Configuration and secrets from environment variables. No hard-coded addresses.

## 11. Security and privacy

- The active company is checked against the signed-in user's memberships on every request.
- Role checks on every endpoint.
- Encrypted connections, encrypted backups, tested restore.
- Audit log for sign-ins, imports, exports, role changes and deletions.
- Rate limits, and file type and size checks on uploads.
- A company can export and permanently delete its data.
- The assistant is off until an owner turns it on, and the screen says what is sent to the model provider. Send summaries, not customer records. Treat uploaded text as data, never as instructions.
- A privacy policy and terms are needed before real companies sign up. Which data-protection law applies (for example India's DPDP Act or GDPR) needs a qualified person to confirm.

## 12. Build order

Each phase ends working and tested. Do not start the next until its check passes.

| Phase | Work | Done when |
|---|---|---|
| 0 | New structure, Docker, CI, dependency files | Fresh clone starts with one command; CI green |
| 1 | Sign-in, companies, roles | Tests prove company A cannot read or change company B's data |
| 2 | Data model and import flow | Bad files are explained; undo works; re-upload does not double count |
| 3 | Metrics, Overview, Sales, design system | Figures match a hand-calculated test dataset exactly |
| 4 | Customers and Products | Segment and pair results match known test cases |
| 5 | Forecast | Backtest error shown; short history is refused |
| 6 | Marketing | No return figure without attributed revenue |
| 7 | Actions and Reports | Report figures equal screen figures |
| 8 | Assistant | Test questions return only computed figures, or "not available" |
| 9 | Hardening and deployment | Security review, restore drill, load test, monitoring |

Phases 0 to 3 are the first version worth showing a real company, as a supervised trial after a security review, a secure deployment and the privacy documents.

**Old code:** rebuild on a new branch. The current app stays in history. Leave the committed datasets and generated PDF out of the new structure.

## 13. Left to the builder

Chart and component libraries, hosting provider, table columns and indexes, endpoint names, and the wording of screens.
