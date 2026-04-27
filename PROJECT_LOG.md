# Project Log

## 2026-04-24 - Handoff Setup

Created this log so future sessions can resume work without relying on chat history.

### Current Project

Salesforce Export Search App in `C:\Users\rspielm2\codex\Salesforce`.

The app is a FastAPI web service that can:

- Import Salesforce Data Loader CSV exports.
- Pull Salesforce Knowledge article data through the Salesforce REST API.
- Store imported articles and chunks in SQLite.
- Search article bodies with SQLite FTS5.
- Answer questions using imported article chunks as grounding context when `OPENAI_API_KEY` is configured.
- Deploy to Render with a persistent disk for the `data` directory.

### Reconstructed Previous Session

On 2026-04-23, the project appears to have been scaffolded and expanded in one work session.

Likely sequence:

- Created the FastAPI app structure.
- Added CSV import support for Salesforce Knowledge article exports.
- Added HTML-to-text cleanup for `Body__c` / `body__c`.
- Added SQLite tables for imports, articles, chunks, OAuth tokens, and FTS indexes.
- Added body/article search endpoints.
- Added Q&A endpoint backed by OpenAI when configured.
- Added Salesforce OAuth authorization-code flow.
- Added Salesforce export support through REST API / SOQL.
- Added browser UI for Salesforce sign-in, export/import, upload, search, and Q&A.
- Added `.env.example`, `requirements.txt`, `render.yaml`, and `README.md`.

### Important Files

- `app/main.py`: FastAPI app, routes, dashboard context.
- `app/config.py`: environment-driven settings.
- `app/db.py`: SQLite schema and token storage.
- `app/importer.py`: CSV import, field matching, HTML cleanup, chunking.
- `app/search.py`: article and chunk search.
- `app/qa.py`: OpenAI-grounded answer generation.
- `app/salesforce_exporter.py`: Salesforce auth, SOQL query, CSV export.
- `templates/index.html`: web UI.
- `static/styles.css`: UI styling.
- `render.yaml`: Render deployment config.
- `.env.example`: local and hosted configuration template.

### Known State

- GitHub repo for this project: `https://github.com/rspielm2/Salesforce.git`.
- Local git repo is connected to `origin/main`.
- Initial checkpoint commit: `c898fb0 Initial Salesforce search app`.
- No real exported Salesforce CSV was present in `data/exports`.
- The `data/exports/.gitkeep` placeholder exists.
- Python `__pycache__` files suggest the app was run or imported successfully on 2026-04-23.
- No automated tests are present yet.

### Suggested Next Steps

- Upload a real Salesforce Data Loader CSV export.
- Search for a known phrase from `Body__c`.
- Ask a question that should be answerable from the imported articles.
- If manual CSV works, configure Salesforce OAuth/API export.
- Add basic tests for CSV import, search, and SOQL/export helpers.

### Daily Handoff Template

Use this section format at the end of future work sessions.

```markdown
## YYYY-MM-DD - Short Session Title

### Changed

- ...

### Decisions

- ...

### Verified

- ...

### Open Issues

- ...

### Next

- ...
``` 

## 2026-04-24 - Local Smoke Test

### Changed

- Added `.venv/`, `.tmp/`, local SQLite databases, and Salesforce export CSVs to `.gitignore`.
- Added automatic `.env` loading in `app/config.py`.
- Added explicit `python-dotenv==1.2.2` dependency.
- Created local `.env` from `.env.example`.
- Created local `.venv` and installed Python dependencies.

### Verified

- `from app.main import app` imports successfully.
- In-memory sample CSV import works for `Body__c`.
- Search finds a sample article by phrase.
- Q&A fallback returns retrieved excerpts when `OPENAI_API_KEY` is not configured.
- Local uvicorn server starts successfully.
- `GET /healthz` returns `{"status": "ok"}`.
- Home page returns HTTP 200 at `http://127.0.0.1:8000/`.

### Open Issues

- No real Salesforce Data Loader CSV has been imported yet.
- Salesforce OAuth/API export has not been tested with real connected-app credentials.
- OpenAI answers have not been tested with a real `OPENAI_API_KEY`.
- No automated tests exist yet.

### Next

- Open `http://127.0.0.1:8000/`.
- Upload a real Salesforce Data Loader CSV export.
- Search for a known phrase from `Body__c`.
- Ask a question that should be answerable from the imported articles.
- If manual CSV works, configure Salesforce OAuth/API export next.

## 2026-04-24 - Search Link Fix

### Changed

- Made article search more forgiving for single-word and partial-word queries.
- Added generated Salesforce Lightning Knowledge article links using `https://datasite.lightning.force.com/lightning/articles/Knowledge/` plus the CSV `UrlName` value.
- Updated search results so the article title links to the generated article URL.
- Updated Q&A citations to use the same generated article URL.

### Verified

- Sample CSV search for `billing` returns a linked article.
- Sample CSV search for partial single term `bill` returns a linked article.
- Existing local database search for single term `a` returns results.
- Generated links were present for live local search results.
- Restarted the local server at `http://127.0.0.1:8000/`.

### Next

- Refresh the browser and retry the one-word search that previously failed.
- Click a result title or `Open article` link to confirm the Salesforce URL opens the expected article.

## 2026-04-24 - Phrase Search Fix

### Changed

- Tightened multi-word article search so `time card` is treated as a phrase search in `Body__c`, not `time OR card`.
- Kept single-word search permissive, including partial-word/prefix FTS matching.
- Limited article search matching to imported `body_text` so the `Search body__c` panel does not return hits from title, summary, keywords, or URL fields alone.
- Adjusted snippets for non-FTS matches so they are built around the matched body text.

### Verified

- A sample article containing `time card` is returned for `time card`.
- A sample article containing `time` and `card` separately is not returned for `time card`.
- Single-word searches like `time` still return results.
- Live local API now returns 0 for `time card` against the current imported database.
- Local server restarted at `http://127.0.0.1:8000/`.

### Notes

- The current imported dataset does not appear to contain the exact phrase `time card` in `Body__c`.
- Browser automation could not be used for the final UI check because the in-app browser automation runtime returned an access-denied error; the HTTP endpoints were verified directly.

## 2026-04-24 - Comma OR Search

### Changed

- Added comma-separated OR semantics for `Search body__c`.
- Search with no comma remains one search term:
  - `time` searches for the word/prefix `time`.
  - `time card` searches for the exact phrase `time card`.
- Search with commas splits into OR terms:
  - `time,card` searches for either `time` or `card`.
  - `time card,payroll` searches for the phrase `time card` or the word/prefix `payroll`.
- Updated the search field placeholder to mention comma-separated terms.

### Verified

- Fixture search for `time` returns articles containing `time`.
- Fixture search for `time card` returns only the exact phrase article.
- Fixture search for `time,card` returns articles containing either term.
- Fixture search for `time card,payroll` returns the phrase article and the payroll article.
- Live local API returns 0 for `time card` and results for `time,card`.
- Local server restarted at `http://127.0.0.1:8000/`.

## 2026-04-24 - Search URL CSV Export

### Changed

- Added a `Download result URLs CSV` button that appears after a search returns article URLs.
- The CSV contains only the complete Salesforce article URLs from the current visible search results.
- The download filename is based on the current search query, such as `time-card-article-urls.csv`.
- The button is hidden while searching, after errors, and when there are no matching article URLs.

### Verified

- Home page renders the new download button and CSV logic.
- Search API still returns generated article URLs for `time,card`.
- Local server restarted at `http://127.0.0.1:8000/`.

## 2026-04-24 - Unlimited Search Results

### Changed

- Removed the default 10-result search cap.
- `MAX_SEARCH_RESULTS=0` now means return every matching article.
- Updated `.env.example` and the local `.env` to use `MAX_SEARCH_RESULTS=0`.
- Search results now show the total matching article count.
- The CSV download button now shows how many URLs it will export.
- Updated `README.md` with search behavior and result-limit notes.

### Verified

- Fixture search returns all 15 matches with no limit.
- Fixture search still returns 10 matches when `limit=10`.
- Existing local database returns 955 results for `time` with no limit.
- Existing local API returns 955 results for `time`.
- Existing local API returns 1043 results for `time,card`.
- Local server restarted at `http://127.0.0.1:8000/`.

## 2026-04-24 - Q&A Fallback Validation

### Changed

- Updated OpenAI Q&A context so generated answers will receive the full Datasite Salesforce article URL, not the raw CSV URL field.

### Verified

- `OPENAI_API_KEY` is not configured in the local `.env`.
- Imported local database has 3316 articles and 7680 chunks.
- Ask endpoint returns relevant excerpt fallback results when OpenAI is not configured.
- `How do I close a project?` returned 8 citations.
- `How do I download documents?` returned 8 citations, including the article `How do I download documents?`.

### Next

- Add `OPENAI_API_KEY` to local `.env`.
- Restart the local server.
- Ask a question again and verify `used_model` is `true`.
- Review the generated answer quality and citation links.

## 2026-04-24 - OpenAI Key Detected

### Changed

- Local `.env` now has an `OPENAI_API_KEY` configured. The key value was not recorded.
- Restarted the local server so the app reloads `.env`.

### Verified

- `load_settings()` reports OpenAI is configured.
- Home page now displays `OpenAI is configured for grounded answers.`
- Local server is running at `http://127.0.0.1:8000/`.

### Next

- Test the Ask flow with a real question. This will send the question and selected Salesforce article excerpts to OpenAI for answer generation.
- Confirm the API response has `used_model: true`.

## 2026-04-24 - Unlimited Q&A Sources

### Changed

- Removed the 8-result cap from Q&A source article citations.
- Q&A now retrieves all matching chunks, collapses them into unique article citations, and returns every matching source article.
- `MAX_ASK_CONTEXT_CHUNKS` now only controls how many excerpts are sent to OpenAI as answer-writing context.
- Q&A retrieval now ignores common question words such as `how`, `do`, `i`, and `the` so broad natural-language questions do not match almost every article.
- Ask results now display the total source article count in the `Sources` heading.
- Updated `README.md` with the Q&A source/context distinction.

### Verified

- Tested without sending data to OpenAI by disabling the key in-process.
- `How do I download documents?` returns 330 matching chunks and 208 unique source articles.
- `How do I close a project?` returns 511 matching chunks and 330 unique source articles.
- `MAX_ASK_CONTEXT_CHUNKS=8` still limits the answer-writing context to 8 chunks.
- Fixture test confirmed 12 matching articles are all returned as citations while only 3 context chunks are used when configured.

### Next

- Refresh the browser.
- Ask a question and confirm the `Sources (N)` heading lists the full source count.
- If source lists feel too broad, tune Q&A retrieval rules further rather than adding a cap.

## 2026-04-24 - Q&A Source URL CSV Export

### Changed

- Added a `Download source URLs CSV` button to the Ask section.
- The button appears after an Ask response returns source citations.
- The downloaded CSV contains only complete Salesforce article URLs from the Ask source citations.
- The filename is based on the question, such as `how-do-i-download-documents-source-article-urls.csv`.
- Reused the same one-column URL-only CSV export helper as search results.

### Verified

- App imports successfully.
- Home page renders the new Ask source CSV button and JavaScript state.
- Local server restarted at `http://127.0.0.1:8000/`.

## 2026-04-24 - Q&A Source Limit Check

### Changed

- Added `about` to Q&A stop words so questions like `What articles are about project closure?` search for the meaningful terms `project closure`.

### Verified

- No live OpenAI Ask request was made during this verification.
- Offline Q&A retrieval for `What articles are about project closure?` returns 341 matching chunks.
- Those chunks collapse to 171 unique source articles.
- `MAX_ASK_CONTEXT_CHUNKS=8` still limits only the answer-writing context, not the returned source article list.
- Local server restarted at `http://127.0.0.1:8000/`.

### Notes

- If the generated answer itself mentions only a handful of articles, that is the model summarizing from the top context chunks. The `Sources (N)` section and CSV download are the full matching source article set.

## 2026-04-24 - Automated Test Coverage

### Changed

- Added a standard-library `unittest` suite for CSV import, Salesforce article URL generation, article search grammar, Q&A stop-word parsing, and unlimited Q&A source citations.
- Added the test command to `README.md`.

### Verified

- `.venv\Scripts\python.exe -m unittest discover -s tests` passes.

### Next

- Add Salesforce API/export tests once real Salesforce connected-app settings and expected SOQL behavior are finalized.

## 2026-04-24 - Salesforce API Setup Readiness

### Changed

- Added shared Salesforce setup-status logic for missing settings, callback URL, connected state, and export readiness.
- Updated the dashboard to show the exact connected-app callback URL and a missing setup checklist.
- Disabled Salesforce sign-in/export/disconnect controls when the matching setup state is not ready.
- Added unit tests for Salesforce setup status, default SOQL, and mocked CSV export.
- Expanded `README.md` with the local Salesforce connected-app setup steps.

### Verified

- `.venv\Scripts\python.exe -m unittest discover -s tests` passes with 10 tests.
- Local `.env` has no Salesforce connected-app client ID yet, so live Salesforce sign-in/export was not attempted.

### Next

- Create or edit the Salesforce connected app.
- Add `http://127.0.0.1:8000/auth/salesforce/callback` as the local callback URL.
- Set `SALESFORCE_CLIENT_ID` and, if required, `SALESFORCE_CLIENT_SECRET` in `.env`.
- Restart the app, sign in with Salesforce, then run `Export from Salesforce API`.

## 2026-04-24 - Salesforce Diagnostics

### Changed

- Added `GET /api/salesforce/status` for Salesforce setup diagnostics.
- Added a `Check Salesforce setup` button that prints the diagnostics JSON in the Sync Content output panel.
- The diagnostics payload reports missing settings, callback URL, SOQL, and readiness booleans without exposing client secrets, usernames, passwords, access tokens, or refresh tokens.
- Added a unit test that verifies secret values are not echoed in the status payload.
- Documented the status endpoint in `README.md`.

### Verified

- `.venv\Scripts\python.exe -m unittest discover -s tests` passes with 11 tests.
- `GET /healthz` returns `ok`.
- `GET /api/salesforce/status` returns missing setup items: `SALESFORCE_CLIENT_ID` and `Sign in with Salesforce`.
- Home page renders the new setup-check button.
- Local server restarted at `http://127.0.0.1:8000/`.

### Next

- Add the Salesforce connected-app consumer key to `SALESFORCE_CLIENT_ID`.
- Restart the app and use `Check Salesforce setup`; the remaining item should become `Sign in with Salesforce`.
- Sign in, then run the Salesforce API export/import.

## 2026-04-24 - Data Loader SOAP Auth Path

### Changed

- Added `SALESFORCE_AUTH_METHOD=soap` for Data Loader-style SOAP API login without a connected-app client ID.
- SOAP mode logs in through Salesforce's SOAP Partner endpoint using `SALESFORCE_USERNAME`, `SALESFORCE_PASSWORD`, and `SALESFORCE_SECURITY_TOKEN`, then reuses the existing REST query/export/import pipeline.
- Updated the dashboard messaging so SOAP mode explains that no browser sign-in or connected app is required.
- Changed the local ignored `.env` auth method from `auth_code` to `soap` to match the user's Data Loader settings screenshot.
- Updated `.env.example` and `README.md` with SOAP mode setup notes.
- Added unit tests for SOAP readiness and SOAP login XML parsing.

### Verified

- `.venv\Scripts\python.exe -m unittest discover -s tests` passes with 13 tests.
- `GET /healthz` returns `ok`.
- `GET /api/salesforce/status` now reports `auth_method: soap`.
- Current missing setup items are `SALESFORCE_USERNAME`, `SALESFORCE_PASSWORD`, and `SALESFORCE_SECURITY_TOKEN`.
- Home page renders SOAP-specific setup text.
- Local server restarted at `http://127.0.0.1:8000/`.

### Next

- Add Salesforce username, password, and security token to the local `.env`.
- Restart the app.
- Click `Check Salesforce setup`; `export_ready` should become `true`.
- Click `Export from Salesforce API` and verify the CSV export/import succeeds.

## 2026-04-24 - Optional SOAP Security Token

### Changed

- Made `SALESFORCE_SECURITY_TOKEN` optional for `SALESFORCE_AUTH_METHOD=soap`.
- Updated the dashboard and docs to explain that the token should be left blank first if Data Loader works without one.
- Added test coverage for SOAP readiness with and without a security token.

### Verified

- `.venv\Scripts\python.exe -m unittest discover -s tests` passes.

### Next

- Add `SALESFORCE_USERNAME` and `SALESFORCE_PASSWORD` to local `.env`; leave `SALESFORCE_SECURITY_TOKEN` blank first.
- Restart the app and run `Check Salesforce setup`.
- Try `Export from Salesforce API`; if Salesforce rejects the login with a token-related message, then reset/add the security token.

## 2026-04-24 - SOAP Login Test

### Changed

- Added cleaner SOAP fault parsing so Salesforce login errors display the specific `faultstring`.
- Added test coverage for clean SOAP invalid-login errors.

### Verified

- Local `.env` has SOAP mode plus Salesforce username/password set; security token is blank.
- `GET /api/salesforce/status` reports `export_ready: true` with no missing settings.
- A live `POST /api/salesforce/export` reached Salesforce but failed with `INVALID_LOGIN: Invalid username, password, security token; or user locked out.`
- `.venv\Scripts\python.exe -m unittest discover -s tests` passes with 15 tests.
- Local server restarted at `http://127.0.0.1:8000/`.

### Notes

- Data Loader is using OAuth, so it can log in without a security token even if SOAP username/password login needs one or is blocked.
- Avoid repeated SOAP login attempts until the auth path is chosen, because Salesforce can lock users after repeated invalid logins.

### Next

- Either add/reset a Salesforce security token and retry SOAP export once, or get a connected-app OAuth client ID from an admin.
- If neither auth path is available, keep Data Loader as the export mechanism and use this app's upload/import-newest-CSV workflow.

## 2026-04-24 - End-of-Day Handoff

### Changed

- Added automated tests covering CSV import, search grammar, URL generation, Q&A source counts, Salesforce setup diagnostics, mocked Salesforce export, SOAP auth, and SOAP fault parsing.
- Added Salesforce setup diagnostics at `GET /api/salesforce/status` and a dashboard button for it.
- Added `SALESFORCE_AUTH_METHOD=soap` as a no-client-ID fallback and made `SALESFORCE_SECURITY_TOKEN` optional.
- Updated docs and dashboard messaging for OAuth/connected-app setup, SOAP mode, and diagnostics.
- Kept local `.env` ignored; it now contains OpenAI settings plus Salesforce username/password in SOAP mode. Do not print or commit `.env`.

### Verified

- Latest test run: `.venv\Scripts\python.exe -m unittest discover -s tests` passed with 15 tests.
- Local app was running at `http://127.0.0.1:8000/`.
- `GET /api/salesforce/status` reported `auth_method: soap`, `export_ready: true`, and no missing settings.
- Live `POST /api/salesforce/export` reached Salesforce but failed with `INVALID_LOGIN: Invalid username, password, security token; or user locked out.`

### Decisions

- Data Loader is using browser OAuth, so it can log in without a security token because it has its own Salesforce OAuth client behind the scenes.
- The app cannot do browser OAuth by itself without a connected app/client ID.
- The likely best next auth path is Salesforce CLI browser login, because Salesforce CLI can open a browser and store an OAuth token without storing the Salesforce password in this app.
- `sf` / `sfdx` were not installed on this machine when checked.

### Open Issues

- Many files are modified and uncommitted. Current work should be reviewed and committed when ready.
- SOAP/password auth is not succeeding against Salesforce. Avoid repeated retries to prevent possible user lockout.
- Salesforce CLI integration has not been implemented yet.

### Next

- Install Salesforce CLI.
- Run `sf org login web --alias datasite --instance-url https://login.salesforce.com` and complete the browser login.
- Verify with `sf org list`.
- Add `SALESFORCE_AUTH_METHOD=cli` support so the app can use the CLI-authorized org token for export.
- If CLI OAuth is blocked by org policy, continue using Data Loader exports plus this app's CSV upload/import workflow.

## 2026-04-27 - Salesforce CLI Auth Mode

### Changed

- Added `SALESFORCE_AUTH_METHOD=cli`.
- Added `SALESFORCE_CLI_PATH` and `SALESFORCE_CLI_TARGET_ORG` settings.
- CLI mode calls `sf org display --target-org <alias> --json --verbose` to get the current OAuth access token and instance URL, then reuses the existing REST export/import path.
- Updated the dashboard to explain CLI browser OAuth mode.
- Updated `.env.example` and `README.md` with CLI setup instructions.
- Changed local ignored `.env` from SOAP mode to CLI mode with `SALESFORCE_CLI_TARGET_ORG=datasite`.
- Added unit tests for CLI readiness, CLI access-token parsing, and CLI auth error handling.

### Verified

- `sf` / `sfdx` are still not installed on this machine.
- `winget search --query "Salesforce CLI"` only found `OpenCLICollective.salesforce-cli`, so it was not installed.
- `.venv\Scripts\python.exe -m unittest discover -s tests` passes with 19 tests.
- Local app starts at `http://127.0.0.1:8000/`.
- `GET /api/salesforce/status` reports `auth_method: cli`, `cli.target_org: datasite`, and missing item `Salesforce CLI (sf)`.

### Next

- Install Salesforce CLI from the official Salesforce installer or official npm package.
- Run `sf org login web --alias datasite --instance-url https://login.salesforce.com`.
- Verify with `sf org list`.
- Refresh the app and click `Check Salesforce setup`; the missing `Salesforce CLI (sf)` item should clear.
- Try `Export from Salesforce API`.

## 2026-04-27 - Local Salesforce CLI Installed

### Changed

- Added `.tools/` to `.gitignore`.
- Installed portable Node.js 24.15.0 under `.tools/node-v24.15.0-win-x64` after the system Node installer was cancelled at the admin prompt.
- Installed the official npm package `@salesforce/cli` locally under `.tools/sf-cli-local`.
- Copied portable `node.exe` next to the local `sf.cmd` wrapper so the CLI runs without a global Node/npm PATH change.
- Updated local ignored `.env` so `SALESFORCE_CLI_PATH` points to `.tools/sf-cli-local/node_modules/.bin/sf.cmd`.

### Verified

- Local Salesforce CLI reports `@salesforce/cli/2.131.7 win32-x64 node-v24.15.0`.
- The app now sees CLI mode as `export_ready: true` because the local `sf.cmd` exists.
- The app is running at `http://127.0.0.1:8000/`.
- `sf org login web --alias datasite --instance-url https://login.salesforce.com` was attempted once but timed out before browser authentication completed.

### Next

- In a normal PowerShell window, run:
  `.\\.tools\\sf-cli-local\\node_modules\\.bin\\sf.cmd org login web --alias datasite --instance-url https://login.salesforce.com --browser edge`
- Complete the Salesforce browser login.
- Verify with:
  `.\\.tools\\sf-cli-local\\node_modules\\.bin\\sf.cmd org list`
- Refresh the app, click `Check Salesforce setup`, then try `Export from Salesforce API`.

## 2026-04-27 - Windows Startup Launcher

### Changed

- Added `scripts/start_app.py`, a small Python launcher that checks `/healthz`, starts uvicorn only if needed, writes logs to `.tmp`, and exits immediately.
- Simplified `scripts/start_app.cmd` so the Windows Startup shortcut launches the Python launcher in the background and returns immediately.
- Simplified `scripts/start_app.ps1` so it delegates to the same Python launcher instead of maintaining a second launch path.
- Created a per-user Startup-folder shortcut named `Salesforce Article Search App.lnk`.
- Documented the startup launcher in `README.md`.

### Verified

- The old `.cmd` launch approach could hang and leave extra shell processes during tests, so it was replaced.
- From a stopped state, `scripts/start_app.py` started the app successfully.
- `GET /healthz` returned `ok` after launcher start.
- Running `scripts/start_app.cmd` while the app is already running exits quickly and does not create another listener.
- Only one process is listening on `127.0.0.1:8000` after verification.

### Next

- On the next Windows sign-in, confirm `http://127.0.0.1:8000/` opens without manually starting uvicorn.

## 2026-04-27 - Salesforce SOQL Record Type Filter

### Changed

- Set local ignored `.env` `SALESFORCE_SOQL` override to match the Data Loader query with `RecordTypeId = '0120h000000i7jfAAA'`.
- Restarted the local app so the override is loaded.

### Verified

- Before the change, the app was using the default query: `WHERE PublishStatus = 'Online' ORDER BY LastModifiedDate DESC`.
- That default query explained why the app exported 3385 records while Data Loader exported the expected 1475 records.
- `GET /api/salesforce/status` now reports the filtered query with `WHERE PublishStatus = 'Online' AND RecordTypeId = '0120h000000i7jfAAA'`.
- App remains in CLI auth mode and reports `export_ready: true`.

### Next

- Re-run `Export from Salesforce API`; expected export count should now align with Data Loader's 1475 records.
