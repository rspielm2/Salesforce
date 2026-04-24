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

- No git repository existed in this folder when this log was created.
- GitHub repo for this project: `https://github.com/rspielm2/Salesforce.git`.
- As of this update, the local `C:\Users\rspielm2\codex\Salesforce` folder still did not contain `.git` metadata.
- No real exported Salesforce CSV was present in `data/exports`.
- The `data/exports/.gitkeep` placeholder exists.
- Python `__pycache__` files suggest the app was run or imported successfully on 2026-04-23.
- No automated tests are present yet.

### Suggested Next Steps

- Connect the local folder to `https://github.com/rspielm2/Salesforce.git` and make an initial checkpoint commit.
- Create a local `.env` from `.env.example`.
- Confirm Salesforce connected-app settings and callback URL.
- Run the app locally with `uvicorn app.main:app --reload`.
- Test CSV upload with a sample Salesforce export.
- Test Salesforce OAuth sign-in and API export.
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
