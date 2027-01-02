# Business Analyzer: plan for the remaining work

**Status:** every phase of this plan is built. The owner tests the result now. What needs somebody else is in [section 9](#9-phase-9b-deployment-with-your-accounts), point 5.

**Goal:** a company that sells products or subscriptions can upload the file its own system exports. The product recognises it, or says exactly what is missing. It never shows a wrong figure from a file that it accepted.

**Design:** [2026-12-31-business-analyzer-redesign-design.md](superpowers/specs/2026-12-31-business-analyzer-redesign-design.md)

**Where we are:** phases 0 to 8, 2A to 2C, 9A and a new design of all screens are built, and the app is [live on free plans](deployment.md). Each finished part had its own pull request, and all of them are merged into `main`.

**Order of the remaining work**

| Phase | Work | Done when |
|---|---|---|
| 2A | No wrong figure from an accepted file | The five files that give wrong figures today give the figures calculated by hand, or stop and ask |
| 2B | Recognise the file | Every file in the test set gets the right type and columns, with no wrong suggestion |
| 2C | One row for each order | Such a file gives correct revenue and orders, and product figures say "Not available" |
| 9A | Hardening, on this computer | Security review, restore drill, load test and monitoring pass locally |
| 9B | Deployment, with your accounts | The same checks pass on the real server |

2A to 2C finish the import work of the design's phase 2. They come before phase 9, because a safe server does not help if the figures are wrong.

## 1. What the test showed

On 31 December 2026 I put 14 data files of the old project and 19 made-up files through the current import code. The made-up files copy the layouts of shop, accounting and advert systems. Only the Shopify column names are confirmed by an [official page](https://help.shopify.com/en/manual/fulfillment/managing-orders/exporting-orders). The others are typical layouts and need real samples.

**What works:** CSV and Excel, commas, semicolons and tabs, Indian and European numbers, dates with time zones, and refusing bad rows with a reason. A file with Hindi headings imports correctly when a person chooses the columns.

**Accepted, but the figure is wrong.** Nothing warns the person. In the first case one row is refused as empty, and the rest is still wrong. These break the first rule of the design, so they come first.

| File | The app shows | Correct | Why |
|---|---|---|---|
| Shopify orders, suggested column kept | Revenue 1,570 | 1,100 | "Total" is the whole order with tax and shipping. A cancelled order counts |
| Shopify orders, "Lineitem price" chosen | Revenue 1,000 | 1,100 | This is the price of one unit. The app cannot multiply it by the quantity |
| Amazon-style orders | Revenue ₹725 | ₹400 | ₹300 was cancelled, and 25 US dollars were added as rupees |
| A sales file with rupees and dollars | Revenue ₹200 | ₹100, and one order in another currency | The Currency column is ignored |
| A cost column for the whole line | Gross profit −240 | 220 | "COGS" is read as the cost of one unit |
| Superstore-style discount of 0.2 | Discounts of 0.3 in all | 300 in all | A share is read as an amount |

A list of purchases uploaded as sales is also accepted without a warning.

**Not recognised**

| File | What happens |
|---|---|
| The type of any file | The person must choose it. The app never says "this looks like customers" |
| Names such as `InvoiceNo`, `customerID`, `Bill No`, `Order Dt`, `Total Price (INR)` | No suggestion, because only exact names match |
| Title rows above the headings, as accounting reports often have | The company name is read as the only column. The file cannot be used |
| A cover sheet before the data sheet | The cover sheet is used until the person changes it |
| Advert exports of one platform | Cannot be used, because there is no Channel column |
| Quantity and rate without an amount | Cannot be used |
| One row for each invoice, without products | Cannot be used |
| Daily totals | Cannot be used |

**The old project's 14 files:** 5 can be imported (`amazon.csv`, the three `marketing_campaign` files and the Telco file, all as product, review or customer lists). `Social_Media_Advertising.csv` can be matched by hand but is too large (39 MB and 300,000 rows; the limits are 25 MB and 200,000). The other 8 cannot be used. They have no order numbers, no dates or no amounts, or they are survey answers. Refusing them is right, except perhaps `walmart/train.csv`, which has weekly totals (see decision 5).

## 2. Where the design is unclear, wrong or risky

| Design | Problem | What I would change |
|---|---|---|
| 7, import flow: "choose type → upload" | **Wrong way round.** The person must know our six types before the app has seen the file | Upload first. The app proposes the type and columns, and the person confirms |
| 7, Sales: an amount is required | **Wrong for common exports.** Many files have only quantity and unit price | Accept unit price, and calculate the amount from the two columns |
| 7, Sales: no order status | **Risky.** Cancelled orders count as revenue | Add a status column. The person says which values count |
| 7: currency is set per company | **Risky.** One file can hold several currencies. I built one choice for each file, and that is not enough | Read the Currency column when there is one |
| 8, Revenue: "net of discounts" | **Unclear.** It does not say whether GST, VAT or shipping is included | Ask once for each file, keep the answer, and warn when files differ |
| 7, Sales: every row is an order line | **Unclear.** Many small companies have only one row for each invoice | Accept it, with product figures "Not available" |
| 12, phase 2: "Bad files are explained" | **Too weak.** Our tests used tidy files, so these gaps were not noticed | Test with the layouts that real systems export |
| 7: "Limit file size and rows" | **Unclear.** No number is given. 200,000 rows can be less than a year for a busy shop | Measure in phase 9A, then set the limit |
| 12, phase 9: "Security review, restore drill, load test, monitoring" | **Unclear.** No targets, server, region or budget | See decisions 8 and 9 |

**"Every company" is more than any product can promise.** The design is for companies that sell products or subscriptions to customers they can identify. I suggest keeping that limit, and refusing other files clearly.

## 3. Decisions for you

| | Question | My suggestion |
|---|---|---|
| 1 | Which orders count as sales? | Show the status values found in the file. The person ticks the ones that count |
| 2 | May the amount be calculated as quantity × unit price? | Yes, and the definition of the figure says so |
| 3 | Is tax part of revenue? | Ask for each file, and warn when files differ. The app does not work out tax itself |
| 4 | Accept one row for each order? | Yes (phase 2C) |
| 5 | Accept daily totals without orders? | Not now. They could count the same sale twice next to an order file |
| 6 | Use the AI model to recognise columns? | No. It would send customers' data outside the company, and written rules can be tested |
| 7 | Headings in other languages? | English first. Add a language when a person who speaks it has checked the word list |
| 8 | Phase 9 targets | Pages within 2 seconds with 200,000 order lines and 20 people at once. At most 24 hours of data lost and 4 hours to restore |
| 9 | Server, region, domain, email service and monthly budget | Needed before phase 9B, not now |

**Answers:** decisions 1 to 3 and 6 to 8 follow the suggestions. Decision 4 is yes and decision 5 is not now. For decision 9, the app runs on Render and Supabase on their free plans.

**Still open from phase 2B:** one or two real exports from each system that the first companies use, with names, phone numbers and addresses removed. Without them only Shopify's headings are confirmed.

## 4. Rules for every task

- Never show a typed-in, invented, random or default figure. If data is missing, show "Not available" and say what to upload.
- Every figure must be traceable to the uploaded data behind it.
- Each company sees only its own data, proven by automated tests.
- The app suggests, and the person confirms. When two readings are possible, it asks and shows an example from the file.
- Write the test first and see it fail. Then write the code, and run all tests.
- One new branch and one pull request for each phase.
- After an API change, update `apps/web/openapi.json` and `apps/web/src/lib/api-types.ts`.

Paths below start at `apps/api/` or `apps/web/`. "All tests" means the API tests, web tests, type check, lint and build that CI runs.

## 5. Phase 2A: no wrong figure from an accepted file

Branch: `rebuild/phase-2a-safe-imports`, on top of phase 8.

**Built, with four differences from the tasks below:**

- The status, and whether a line counts, is stored on each order line and not on the order. Some systems cancel one line and ship the rest. A cancellation date still counts for the whole order.
- A line that does not count may have no amount, because some systems empty it when they cancel.
- Tax is a required choice next to the currency, not a question after the check. It is asked for every file with amounts, so that costs before tax next to sales with tax are noticed too.
- The preview shows costs and discounts, not gross profit. Gross profit also uses costs from the Products file, so a preview from one file could differ from the figure.

### Task 1: Test files with answers calculated by hand

- **Files:** new `api/tests/files/*.csv`, new `api/tests/golden/test_real_files.py`
- **Do:** save the files of the first table in section 1 as small test files with invented rows. For each, write down the correct figures and the calculation.
- **Tests:** `test_shopify_orders` (revenue 1,100, 2 orders), `test_amazon_orders` (₹400, with 1 cancelled order and 1 line in another currency left out), `test_two_currencies` (₹100, 1 line left out), `test_cost_of_the_whole_line` (gross profit 220), `test_discount_as_a_share` (discount rate 0.15).
- **Check:** all five fail today, with the wrong figures shown in section 1.

### Task 2: Currency of each row

- **Files:** `api/app/imports/{datasets,parsing,validate}.py`
- **Do:** add an optional `currency` field to Sales, Products, Subscriptions and Marketing, and `parsing.as_currency(cell) -> str | None`. A row's own currency wins over the choice for the file. Sales already leaves other currencies out of revenue and says how many lines that is.
- **Tests:** `test_two_currencies`; an order with two currencies is refused with a reason; "Rupees" is refused as "This is not a currency code".
- **Check:** the preview shows one total for each currency.

### Task 3: Orders that do not count

- **Files:** new `api/migrations/versions/0008_import_answers.py`, `api/app/core/models.py`, `api/app/imports/{datasets,validate,routes,tasks}.py`, `api/app/metrics/{sales,routes,customer_routes}.py`, `web/src/features/data/matching.tsx`
- **Do:** add the optional fields `status` and `cancelled_on` to Sales. Add `customer_order.status`, `customer_order.counts` (default true) and `upload.answers` (JSON). The check asks which status values count, with the number of orders for each. Orders that do not count are stored and marked, because an order that was sent before and is cancelled now must replace the earlier version. Every figure leaves them out and says so.
- **Tests:** `test_amazon_orders`; an order imported as "Shipped" and later as "Cancelled" leaves revenue, and undo brings it back; `api/tests/golden/test_second_opinion.py` gets a cancelled order, so that every figure is checked against a separate calculation.
- **Check:** the source panel of Revenue says "Orders with a status that does not count: 1".

### Task 4: Amount from quantity and unit price

- **Files:** `api/app/imports/{datasets,validate}.py`, `api/app/metrics/sales.py` (definition text), `web/src/features/data/matching.tsx`
- **Do:** add the optional field `unit_price`. Sales needs a line amount or a unit price. Without a line amount, amount = quantity × unit price, minus the line's discount if the person says that it is not yet taken off.
- **Tests:** `test_shopify_orders`; 3 × 0.1 gives exactly 0.3; a file with both columns uses the line amount; a file with neither says "Choose the column for Line amount or Unit price".
- **Check:** the preview says "Amounts were calculated as quantity × unit price".

### Task 5: Ask what a column means

- **Files:** new `api/app/imports/doubts.py`, `api/app/imports/{validate,tasks,routes}.py`, `api/app/core/models.py`, `api/app/metrics/sales.py`, migration `0008`, `web/src/features/data/matching.tsx`
- **Do:** `find_doubts(dataset, rows, mapping, answers) -> list[dict]` returns questions in the form that the date question already uses. Each shows an example from the file.

| Asked when | Question | Effect |
|---|---|---|
| The cost column is not clearly for one unit (`Cost`, `COGS`, `Total cost`) | Cost of one unit, or of the whole line? | The whole line goes to a new column, `order_line.total_cost`, so that nothing is rounded |
| All discounts are between 0 and 1, or have a % sign | An amount, or a share of the price? | Share s of net amount a: discount = a × s ÷ (1 − s) |
| Every order with several rows has its amount only on the first row, or the same amount on each | The line, or the whole order? | For the whole order, the person must choose another column |
| Sales has amounts | Is tax included? Yes, no, or I do not know | Stored. Overview warns when files differ |

- **Tests:** `test_cost_of_the_whole_line`, `test_discount_as_a_share`; no question for a column named "Unit cost"; a share of 1 is refused with a reason; two files with different tax answers show the warning.
- **Check:** the five tests of task 1 pass.

### Task 6: Warnings and a fuller preview

- **Files:** `api/app/imports/{doubts,tasks,routes}.py`, `web/src/features/data/upload.tsx`
- **Do:** before the import, name the columns that are left out and could matter (currency, status, tax, refunds). Warn when the headings look like purchases (`Supplier`, `Purchase`). Add gross profit and discounts to the preview, so that the person can compare them with their own system.
- **Tests:** a file with an unmatched "Refunded Amount" column shows its name; a purchases file shows the warning; a tidy file shows none.
- **Check:** all tests pass. I show you the five files of section 1 again, with the new figures.

## 6. Phase 2B: recognise the file

Branch: `rebuild/phase-2b-recognise-files`

**Built, with these differences from the tasks below:**

- All 28 layouts of the test set are recognised or refused as intended. They are copied from descriptions, not from real exports, except for Shopify.
- A suggestion is dropped when under half of the filled cells can be read, not under 90%. With 90%, one bad cell in a small file hid the right column. Bad cells are listed with their reasons in the check.
- A heading may contain a year or a word such as "NA", and the width is not measured against the single widest row, because commas without quotes make single rows too wide.
- One address, `POST …/uploads/{id}/layout`, changes the type, the sheet and the heading row. The check says which of them the person had on the screen, and is refused if another window has changed them.
- A clear type is set at once, and the person confirms it by checking the file. An unclear one is asked for.
- A Shopify shop that uses no SKUs gets "Lineitem name" as its product.
- "Total" next to "Net Total" is a question. "Value per conversion" and "Conversion value" are different names.
- A file with the same columns as an earlier import also starts with its currency. Changing the type, sheet or heading row goes back to the company's currency.

### Task 1: The test set

- **Files:** `api/tests/files/`, new `api/tests/golden/test_recognition.py`
- **Do:** add your real samples and the layouts of section 1. For each, write down the type, heading row, sheet and columns.
- **Tests:** one test for each file. A wrong suggestion fails. A missing suggestion fails only if the file is marked as "must be found".
- **Check:** the first run shows how many files are recognised today. That is the number to improve.

### Task 2: Find the headings and the sheet

- **Files:** `api/app/imports/{reader,routes,tasks}.py`, `api/app/core/models.py`, migration `0009_recognition.py`, `web/src/features/data/matching.tsx`
- **Do:** `heading_row(first: list[Row]) -> int` returns the first of the top 50 rows that is filled at least 60% as wide as the widest row, holds only text, and has a row of data below it. `Upload.heading_row` keeps it, and the person can change it. For Excel, start with the sheet that fits a type best.
- **Tests:** a register with four title rows finds row 5, and its errors still name the real row numbers; a tidy file finds row 1; a cover sheet is passed over; a "Grand Total" row is refused as a total.
- **Check:** the screen shows "Column names are in row 5", with a way to change it.

### Task 3: Understand more names

- **Files:** new `api/app/imports/names.py`, `api/app/imports/datasets.py`
- **Do:** `words(header: str) -> tuple[str, ...]` splits `InvoiceNo` and `customerID`, reads short forms (No, Dt, Amt, Qty), takes the currency out of "(INR)", and keeps letters of every script. A field matches by the same words, not by similar spelling. If two columns fit one field, suggest neither and show both. "Total" is no longer suggested when the file also has a line or item price.
- **Tests:** the names listed in section 1; "Order Date" and "Ship Date" are not mixed up; a Hindi heading keeps its text.
- **Check:** no wrong suggestion in the test set.

### Task 4: Look at the values

- **Files:** new `api/app/imports/values.py`, `api/app/imports/datasets.py`
- **Do:** `fits(kind: Kind, cells: list[Cell]) -> bool` reads up to 1,000 rows. A suggestion is dropped when under 90% of its filled cells can be read as that kind. Values only remove a suggestion. They never decide between two amounts.
- **Tests:** a "Date" column with words is not suggested; an "Amount" column with "n/a" in some cells still is.
- **Check:** all of `test_recognition.py` passes.

### Task 5: Upload first, then say what it is

- **Files:** new `api/app/imports/recognise.py`, `api/app/imports/{routes,service}.py`, `api/app/core/models.py`, migration `0009`, `web/src/features/data/{new-upload,upload,matching}.tsx`
- **Do:** `recognise(table: Table) -> list[Guess]`, best first, where a guess has `dataset`, `mapping` and `missing`. The type becomes optional when uploading, and `POST …/uploads/{id}/dataset` sets it. The screen says "This looks like Sales" with the reasons, and the person confirms or changes it. If nothing fits, it says what the file has, what each type needs, and that nothing was imported.
- **Tests:** each file of the set gets the right type; the survey files get "We do not recognise this file"; viewers cannot set the type; company B cannot set it on company A's file (`api/tests/isolation`).
- **Check:** I show you the screen with a good, an unclear and an unknown file, on a computer and a phone.

### Task 6: One value for all rows

- **Files:** `api/app/imports/{validate,routes}.py`, `api/app/core/models.py`, migration `0009`, `web/src/features/data/matching.tsx`
- **Do:** for text fields such as Channel, the person can type one value for the whole file. `Upload.fixed_values` keeps it, and the source panel says "Set by hand for this file".
- **Tests:** an advert export of one platform imports with "Facebook" as its channel; a field cannot have a column and a fixed value; dates and amounts cannot be set this way.
- **Check:** Marketing shows the channel and where it came from.

### Task 7: Remember the last matching

- **Files:** `api/app/imports/service.py`, `web/src/features/data/matching.tsx`
- **Do:** `last_layout(session, organisation_id, columns) -> Upload | None` finds the company's newest import with the same headings, and starts from its choices. The screen says from which import. Questions about meaning are shown again with the earlier answer.
- **Tests:** the second monthly file needs no new choice; one changed heading starts afresh; company B never gets company A's choices.
- **Check:** all tests pass, and I show the number from task 1 before and after.

### Task 8: Long product names

- **Files:** `api/app/imports/{parsing,datasets}.py`, screens that show names
- **Do:** allow 500 characters for product names. The limit of 200 refuses 38 rows of `amazon.csv`, whose longest name has 485.
- **Tests:** a name of 485 characters is stored whole; tables and reports stay readable with it.
- **Check:** no row of `amazon.csv` is refused for its name. Its repeated products are still refused.

## 7. Phase 2C: one row for each order

Branch: `rebuild/phase-2c-order-rows`. Built.

What is different from the plan below:

- The question is "What is one row of this file?", with "One line of an order" and "One whole order" as answers. It is only answered beforehand when the file has a product or a line number. A quantity does not decide it, because it can be how many items an order has.
- The amount of a whole order is asked for as "Order amount". When the file also has a tax column or a second total, the app shows both and lets the person choose.
- A bank statement or a list of bills to pay also has a number, a date and an amount. The app does not call such a file sales by itself.
- An order without products may hold any product. So the growth of a product or category is not shown when such orders are in one of the two periods, and the app says why.
- A cost column of a whole order is not read. The profit of such orders is "Not available".

### Task 1: Import whole orders

- **Files:** `api/app/imports/{datasets,validate,store}.py`, `api/app/core/models.py`, migration `0010_whole_orders.py` (`order_line.quantity` may be empty)
- **Do:** without a product, line number and quantity, the person confirms "One row for each order". Such a row is stored as one line without product or quantity. An order cannot be stored both as a whole and by line.
- **Tests:** two invoices of ₹400 and ₹300 give revenue 700 and 2 orders; the same order sent again by line is refused with a reason; a repeated invoice number is refused; undo works.
- **Check:** `check_line_identity` in `store.py` covers all three ways to store an order.

### Task 2: Figures without products

- **Files:** `api/app/metrics/{sales,pairs,routes}.py`, `api/app/reports/sections.py`, `api/app/assistant/lookups.py`, `web/src/features/{sales,products}`
- **Do:** revenue, orders, average order value, customers and forecast work as before. Units, profit, categories and pairs leave these orders out and say so. If nothing remains, they say "Not available. Upload sales with products".
- **Tests:** a company with only whole orders; one with both kinds; report and assistant give the same figures as the screens.
- **Check:** all tests pass, and every screen has been opened with such a company.

### Added after the owner's first test: sales without order numbers

Branch: `rebuild/sales-without-order-numbers`. Built.

The first file that the owner tried has one row for each sale, with a product, a date and an amount, but no order number. The app asked for an Order ID that the file does not have, so there was no way on. Now "What is one row of this file?" has a third answer, "One sale, no order number".

- **What counts as an order:** each row counts as one order. The app says before the import that the number of orders is too high, and the average order value too low, if somebody bought several rows together.
- **How the app knows a sale again:** by its date, product, quantity, amount, currency, customer, region, channel and campaign. Equal rows in one file all count. The same rows in a later file replace the stored ones, and the app says how many it found again.
- **What it cannot know:** a corrected amount makes a new sale. So the app warns when other sales of the same days are already stored, and also when a file with order numbers covers days that have sales without them.
- **When it chooses this answer itself:** the file has no column with an order number, it has everything that a single sale needs, and a heading speaks of selling. Bought or moved goods look the same, so the app does not call them sales by itself.
- **Columns that do not fit each other:** the app warns when, in more than half of the rows, the amount is not quantity × unit price, or the goods cost more than they were sold for. It does not change or refuse those rows, because it cannot know which column is wrong.

Decision 5 stays as it is: totals of a day are still not sales.

### Added after the owner's second request: more of each file, and a new Overview

Branch: `rebuild/detection-and-dashboard`. Built.

**More of each file is used.** A sales file can now also give the product name, the category, the salesperson, the payment method and the type of customer. Migration `0012` stores them with each order line.

- **More names are understood.** The test set has 35 more layouts, such as those of tills, marketplaces and practice files, and says for each one what must be found. Eleven of them are something else or cannot be read safely, such as stock movements and orders to suppliers, and the app must leave those to the person.
- **A category is enough.** A file that names only the kind of product can be imported. Without a quantity the person can type one for all rows, such as 1.
- **Costs that cannot be right are asked about.** If more than half of the sales would lose money, and the goods cost more than twice what they were sold for, the app asks what the cost column means. "I am not sure" leaves the costs out, and then no profit is shown.
- **Earlier imports are not lost.** The app keeps every file, so it says when it can use more columns of one, and "Read this file again" starts from the same choices. The old figures count until the new reading is imported.
- **Which one wins:** for the category the sales line, for the name the Products upload, and then the other one.

**The Overview** shows where the revenue came from, in lists that each add up to it. Pressing a line shows only those sales everywhere on the page. [design.md](design.md#the-overview) has the plan and the reasons. `GET metrics/splits` answers all lists with one look at the sales. A test adds up the demo company's file a second time in plain Python and compares every line.

### Added after the owner's third request: files that were read wrongly in silence

| File | Before | Now |
|---|---|---|
| A quotation mark that is never closed | The rows below it became one cell. They were lost, and nothing said so | The import stops and names the row |
| Text, a web page or XML with the name `.xls` | Refused as "an old Excel file" | Text is read. A page is refused with the way to save it properly |
| A web page or PDF with the name `.csv` | Opened as a table of nonsense | Refused, with what it is and what to do |
| Every whole row in quotation marks | One column | Read as the table it is |
| `~` or `^` between the columns, UTF-16 without a mark at its start | One column, or refused | Read |
| Russian, Greek or Chinese text in an old encoding | Wrong letters were shown and stored | Refused, with the way to save it. The encoding is not guessed |
| A first row that is data | Used as the column names and lost | The preview warns that this row is not imported |
| A newer export without a line that an older one had | The old line kept counting, and nothing said so | The preview names how many lines stay, and in which order |

Later the real Excel saved one invented workbook in all its formats. That showed four more:

| File | Before | Now |
|---|---|---|
| "CSV (Comma delimited)", the usual CSV of Excel, with amounts in ₹. It has no rupee sign and writes `? 120.50` | Every row was refused | Read in the currency that was chosen for the file. The preview says so and gives an example. For a currency whose sign that format has, such as $ or €, the amount is refused, because another sign was lost |
| Names in the same format, in letters that it does not have: `???? ???` | Two names of the same length counted as one, and nothing said so | The preview names the column and how many cells |
| UTF-8 that was opened in Excel without its mark and saved again: `Ã‰va` for `Éva` | Shown and stored like that | Put right, which is exact, and the preview shows the first place |
| Workbooks as `.xlsb`, `.ods` or Strict Open XML | "Could not be opened", or "no visible sheets" | Refused with what they are and how to save them |

All 20 text tables in this repository, among them reviews with line breaks inside a cell, give the same rows with the new reader as with the old one, except for two garbled dashes that are right now. Comparing a file of 200,000 lines with what is stored takes about half a second.

## 8. Phase 9A: hardening on this computer

Branch: `rebuild/phase-9a-hardening`

| Task | Files | Do | Tests and check |
|---|---|---|---|
| 1. Security review | `api/app/**`, `web/nginx.conf.template`, `.github/workflows/ci.yml`, new `docs/security-review.md` | Go through every endpoint for sign-in, role and company checks. Scan libraries and secrets in CI. Turn the API's own documentation page off in production. Send the HTTPS-only header. Add `robots.txt` | A test lists all endpoints and fails for one without a role check. Every finding is fixed or written down with a reason |
| 2. Backups and restore | new `ops/{backup,restore}.sh`, new `docs/restore-drill.md`, CI | Encrypted backup of both databases. Restore into an empty server | CI makes a backup, restores it, and compares the row counts and figures of two companies. The drill is timed |
| 3. Load test | new `ops/load/`, `api/app/core/config.py` | One company with 200,000 order lines and 20 people at once, then a larger file | The targets of decision 8 are met, or the slow parts are named. The file limit is set from the result |
| 4. Monitoring | `api/app/{main,worker}.py`, `api/app/core/jobs.py`, new `docs/runbook.md` | Logs without personal data. A health page that also reports a stuck worker and waiting jobs. Alerts for errors, a full disk and a failed backup | Stopping the worker turns the health check red. A test checks that logs hold no e-mail address or file content |
| 5. Invitations by e-mail | `api/app/organisations/routes.py`, `api/app/worker.py` | Send the invitation. Today a person sees it only after signing in | The mail arrives in the local mailbox. A failed mail is retried and does not block the invitation |
| 6. Shared database time | `api/app/assistant/tasks.py` | Do not keep a database transaction open while waiting for the AI model | A test with a slow stand-in model finds no open transaction |

**Built**, with these results:

| Task | Result |
|---|---|
| 1. Security review | 12 points fixed, 8 accepted with a reason: [security review](security-review.md) |
| 2. Backups and restore | One encrypted file, restored in 21 seconds in the [drill](restore-drill.md), which runs on each pull request. Nothing makes the backups by itself on free plans |
| 3. Load test | The target is met with 200,000 order lines and 20 people on this computer. It is not met on the free live server: 95 of 100 visits within 3.9 seconds with five people. See the [runbook](runbook.md#the-load-test). The limits stay at 200,000 rows and 25 MB, and at 50,000 rows and 10 MB on the live server |
| 4. Monitoring | `/status` turns red when the worker is silent or jobs wait too long. A free service can call it and send a mail; that needs an account of yours |
| 5. Invitations by e-mail | They are mailed, and tried again when the mail server is away. The live server sends none until it has a mail service |
| 6. Shared database time | No transaction is open while the model writes |

**Found while going live:** the first import on the live server worked, and the next one failed. The worker had loaded the libraries for the forecasts and kept them, and with 512 MB there was no room left for a second file. The analyses now run in a process of their own, which ends when they are done. A container with the same 512 MB then took 50,000 subscriptions, the demo and 50,000 sales rows, in this order, and the live server fills the demo right after another import. If the 50,000 sales rows come first, the analysis of the subscriptions can still run out of memory. The page then offers "Try again".

## 9. Phase 9B: deployment with your accounts

Branch: `rebuild/phase-9b-deployment`. Needs decision 9.

1. **Server set-up:** new `ops/production/` and `docs/deployment.md`. HTTPS, secrets outside the code, encrypted disks, three separate database users. *Check:* a new server can be built from the document alone.
2. **Sign-in and e-mail:** a hosted Supabase project and a real e-mail service. *Check:* sign-up, invitation and password reset work with a real address.
3. **The assistant with the real model:** tried with a free key for Gemini and the demo company. Google is often too busy for a free key, so other Gemini models step in. A paid key needs a spending limit from you. *Check:* the test questions return only calculated figures or "not available".
4. **Drills on the real server:** restore, load test, and an alert that reaches a person. *Check:* the results are in `docs/restore-drill.md`.
5. **Before the first company:** a security review by somebody who did not build this, and a privacy policy and terms from a qualified person. I can prepare the facts for them, but I cannot replace them.

## 10. What could still go wrong

- **Refunds:** Shopify gives a refunded amount for the whole order. Phase 2A warns about it. How to count it needs a real export.
- **Discount on the whole order:** it cannot be split over the lines without a rule. The app will warn, not guess.
- **A changed export:** a system can rename its columns. The app then asks again, and never uses an old matching for new headings.
- **Column names that lie:** if "Amount" holds something else, no rule can notice. The preview is there so that a person can compare the totals.
- **Your own systems:** the test set proves only the layouts in it. Each new system needs one sample file.
