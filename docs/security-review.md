# Security review

Done on 31 December 2026, by the same party that wrote the code. **It does not replace a test by somebody outside the project**, which has to happen before a real company uses the product.

What was read: every API route, the row rules of the database, sign-in, the reading of files, the export, the assistant, the web server, the container, the live settings, and the packages.

## Found and fixed

| Finding | What could happen | Now |
|---|---|---|
| The hourly limit counted the uploads that still exist | Somebody could upload and discard without end | The limit counts from the audit log. Adding and discarding a file is in the company's activity |
| Every limit was for one company, and nobody limited the companies | Ten companies had ten times the limits. Deleting a company and making a new one reset them | A person can own 10 companies and make 20 a day. Invitations are counted for the person, in all companies |
| Nothing limited what one company stores | One company could fill the database | 500 MB for each company, 60 MB on the live server |
| Every upload is held in memory while it is read | Some large files at once could stop a small server | Only a few are read at once, also when somebody chooses a layout or exports. Others wait 5 seconds and are then asked to try again |
| Files that arrived together were each measured against the same free space | A company could store several times its limit | The files of one company are added one after the other |
| A crafted Excel file of 24 KB unpacked to 1,500 MB of memory. Another of 30 KB kept the server busy for 8 seconds | One signed-in person could stop the product for everybody | What a file unpacks to is counted while it is read, and reading stops. The same files now need up to 100 MB and are refused with a reason. A damaged file gets a message too, where it caused a server error before |
| No query had a time limit | One slow question could occupy a connection for ever | 30 seconds for a person, 15 minutes in the worker |
| Errors were logged with their text | A log could contain a cell of a customer's file, or what was sent to the model | Errors are logged with their kind and their place in the code only |
| The web server accepted 27 MB on every address, before sign-in | More work for the server than needed | 1 MB, except on the address for files |
| `/.env` and other hidden names returned the start page with "200 OK" | Nothing leaked, but it looks like a hit to every scanner | 404 |
| Nobody looked for known weaknesses in the packages, or for keys in the history | A known weakness could stay for months | Checked on each pull request, and weekly once this is in `main` |
| `/health` stayed green when the worker had stopped | Imports would wait for ever, and nobody would know | `/status` turns red. See the [runbook](runbook.md) |

## Looked at, and in order

- **Every route is covered by a test.** The tests read the API's own description. Each route of a company answers 404 to outsiders and 401 without a sign-in. Changes answer 403 to viewers. A new route without a company fails the tests until somebody adds it to a short list.
- **The database checks again.** A query that forgets its company returns nothing. The API and the worker use roles that cannot switch this off.
- **Sign-in tokens** are accepted only with the algorithm from our settings, the right issuer and audience, and a confirmed address. Tokens with an unknown key number make the server fetch the keys at most once in 30 seconds.
- **Exports** put a quote in front of cells that a spreadsheet would run as a formula.
- **Formulas** in Excel files are never run, and files that define their own XML entities are refused.
- **Answers kept in memory** belong to one company, one state of its imports and one question. Whether the person is a member is checked before that, on each request. Deleting a company removes its answers.
- **The AI** gets totals, not customer records. Text from files and notes is marked as data. A number that the app did not look up is never shown. The key stays on the server and goes to Google in a header, never in an address or the log. Google is asked not to keep the requests in the project's log. An owner agrees to one provider and its terms, and the AI goes off when these change.
- **The page** runs only its own scripts, and no other site can show it in a frame.
- **Keys:** the whole history was searched. The only hit is a list of reviewer numbers in the example data of the first version. It is listed in `.gitleaksignore`.

## Known and accepted for now

| Point | Why it is like this | What would change it |
|---|---|---|
| Pillow 13.0.0 can crash on certain calculations with images ([GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)). No fixed version exists | It only comes with the library that writes PDF reports. We never open an image | Take the fixed version, then remove the exception in `.github/workflows/security.yml` |
| Somebody who signed out keeps a valid token for up to an hour | Tokens are checked without asking the sign-in service. Removing a person from a company works at once | Shorter tokens |
| Nobody can delete their own account in the product. A company can be deleted with all its data | The sign-in service holds the account | A button that calls the sign-in service with an administrator's key |
| When a company is deleted, the email addresses of its people stay in the table of users, and the log keeps what they did | Somebody has to be able to see who deleted it | A rule for how long the log is kept. This needs the privacy policy |
| Sign-in works without a second factor | The free sign-in service supports one, but the screens do not offer it yet | Screens to set it up |
| Files are kept in the database as they were uploaded | Every figure must be traceable to its file | Undoing an import keeps the file. Deleting the company deletes it |
| On the free server, a crafted Excel file can keep the only place for reading files busy for about half a minute. Until then, other uploads are asked to try again | A tenth of a processor needs that long to refuse it. It takes a signed-in account, uploads are limited per hour, and everything else keeps working | A server with a whole processor, which needs 6 seconds at most |
| With a free key for Gemini, Google may use what the AI gets, and people there may read it: totals and the names of products, campaigns and salespeople | The trial runs without costs. The AI is off until an owner has read this and turned it on | A paid key. An app for people in the European Economic Area, Switzerland or the United Kingdom needs one anyway |
| The live container accepts the visitor's address from a header | Only Render's own network reaches the container, and Cloudflare writes the header | Nothing, while it runs there |

## Before a real company uses it

1. A test by somebody outside the project.
2. A privacy policy and terms, and a qualified person's answer to which data-protection law applies.
3. Paid plans with daily backups, an own domain and an own email service.
