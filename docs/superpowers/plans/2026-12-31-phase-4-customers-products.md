# Business Analyzer, phase 4: Customers and Products

**Goal:** a manager sees who their customers are, who is slipping away and why, which products earn money, what is bought together, and what reviews say.

**Architecture:** figures and lists that SQL can answer in well under a second are calculated on request from the same order lines as Sales (`sales._facts`). The two analyses that need a model or a word list run in the worker after an import and are stored in `analysis_run`, tagged with the uploads they used, so an outdated result is never shown.

**Added libraries:** scikit-learn (churn risk), vaderSentiment (review text). Only the worker loads them.

**Spec:** [2026-12-31-business-analyzer-redesign-design.md](../specs/2026-12-31-business-analyzer-redesign-design.md), sections 5, 8 and 9

## Global constraints

The constraints of [phases 0 to 3](2026-12-31-phases-0-to-3.md) apply, and:

- Below its minimum an analysis gives a reason and what to upload, and no result.
- Churn risk shows how it did on a later period it was not trained on. If it does not beat the baseline, it says so, shows the baseline and lists nobody.
- Churn risk never sees a fact from after the date it predicts from, nor the customer's current segment.
- Review sentiment from text is marked as an estimate.
- Suggested actions quote the facts behind them and promise no effect.

## Decisions the spec left open

| Question | Decision | Why |
|---|---|---|
| What is a purchase | An order whose lines add up to more than zero | A return is not a visit |
| "Now" | The end of the chosen period, or the latest order if that is earlier. Segments, lapsing and retention use every order up to then | Same rule as phase 3; old states can be looked up |
| Recency, frequency, value scores | 1 to 3, cut at the values below which a third and two thirds of customers fall. Equal values always get equal scores | Splitting into equal groups would score identical customers differently |
| Segments, first match wins | **New:** first purchase was recent. **Best:** 3, 3, 3. **Slipping away:** recency 1 with frequency 2+ or value 3. **Quiet:** recency 1. **Regular:** frequency 2+. **Occasional:** the rest | Every customer is in exactly one, and each rule can be shown in a sentence |
| Retention | Customers of the period before who bought again in this one. Table: by month of first purchase, share who came back within 30, 90, 180 and 365 days | A share is shown only when every customer in the row has had that many days |
| New customers | "Not available" when the period starts with the data | Everybody looks new on the first day |
| Usual gap | A customer's own longest gap once they have 3 gaps. Otherwise the gap that covers 9 in 10 repeat purchases of their segment in the Customers file (needs 20 gaps), else of everyone | "Longer than ever before" is easy to check by hand |
| Lapsing and subscriptions | People with a running subscription are left out and counted | They are still customers |
| Subscription churn | By calendar month: had a subscription on the first day, had none on the first day of the next month | Changing plan is not cancelling |
| How far subscriptions are known | To the last start or end date in the file that is not after its import | Later months would look like perfect retention |
| Churn risk outcome | No subscription 90 days later. Trained on earlier dates, tested on the latest date whose 90 days have passed | A test on the same period would flatter it |
| Beats the baseline | Lower Brier score than giving everyone the average rate, and more cancellations in its top tenth than picking at random, by a lead that luck gives less than 1 time in 20 | Both the odds and the ranking must be useful, and one lucky hit is no proof |
| Purchases in the prediction | Used only when sales cover all the days it learns from and end at most 7 days before the subscriptions | A gap in the sales data looks like a customer who stopped buying |
| Subscribed since | The start of the current unbroken stretch. A new plan the day after the old one goes on | Somebody who came back is a new subscriber again |
| "Than most" in a reason | Said only when it is true of more than half of the subscribers | An average is pulled away from most people by a few high values |
| Pairs | Both products bought in one order, at least 10 orders together, more often than chance. Ranked by orders above chance | Ranking by lift alone puts flukes on top |
| Sentiment | The rating where there is one, otherwise the text. Shows how often the text estimate agrees with ratings | The rating is a fact, the text estimate is not |
| Rating scale | Each file is out of 5 or out of 10. Ratings that could be either are left out and counted | A 4 is good out of 5 and bad out of 10 |
| Language of a review | Only texts that look English are judged by their words. Themes are found in every language written with spaces | The word list is English, and reads German "die" and "war" as very negative |

## Tasks

### 1. Shared pieces
- [x] `minimums.toml`: `pairs_min_orders = 10`, `lapsing_own_gaps = 3`, `lapsing_group_gaps = 20`, `churn_risk_test_cancellations = 10`.
- [x] `metrics/figure.py`: `compare(...)` moves out of `sales.py`, so customer figures are compared by the same rules.
- [x] `SalesFilter.customer`, so every sales figure can be shown for one customer.

### 2. Customers
- [x] `metrics/customers.py`: `summary`, `segments`, `customer_list`, `lapsing`, `cohorts`, `customer_detail`.
- [x] `metrics/subscriptions.py`: `known_until`, `churn`.
- [x] **Check:** `tests/golden/test_customers.py` compares cut-offs, segments, gaps, cohorts and churn with values worked out by hand, and a second, plain-Python calculation of the demo company agrees for every customer.

### 3. Products
- [x] `sales.breakdown`: search, sort, change on the period before.
- [x] `metrics/pairs.py`: `pairs`.
- [x] **Check:** `tests/golden/test_products.py`: 499 multi-item orders are refused, 500 give the counts worked out by hand.

### 4. Analyses in the worker
- [x] Migration 0004: `analysis_run` with row-level security.
- [x] `analytics/runs.py`: `refresh` after each import and undo, `latest` for the screens, one retry route for analysts.
- [x] `analytics/churn_risk.py`, `analytics/review_themes.py`.
- [x] **Check:** a pattern planted in made-up subscriptions is found and beats the baseline; pure noise does not and lists nobody; changing facts after the prediction date changes no input of the model.

### 5. Screens
- [x] Customers: figures, segments with their rules, retention, lapsing list, subscriptions, search. One page per customer with reasons, a suggestion and their orders.
- [x] Products: search, performance, bought together, reviews.
- [x] Demo company: a subscription club, added after the existing files so those stay the same.
- [x] **Check:** loading, empty, partial and error states; keyboard; 390 px; accessibility audit; 60,000 rows.

## Review focus

Inputs the spec implies but does not list, each with a test:

1. Most customers bought exactly once, so two of the cut-offs are the same number.
2. A customer with only returns, or whose returns outweigh their purchases.
3. One order ID shared by thousands of products, which would make millions of pairs.
4. An import undone while its analysis is still running.
5. Reviews in another language, or with ratings out of 10.
