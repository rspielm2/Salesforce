# Salesforce Export Search App

This app can either ingest Salesforce Data Loader CSV exports or pull article data directly from Salesforce's API, index the `Body__c` or `body__c` content in SQLite, let you search for text, and answer questions using the imported article text as grounding context.

## What It Does

- Imports a CSV export from Salesforce Data Loader.
- Lets a user sign in with Salesforce using OAuth authorization code flow.
- Exports article data directly from Salesforce through the REST API.
- Finds the article body column even if the header casing varies (`body__c`, `Body__c`, etc.).
- Converts exported HTML in the body field into clean searchable text.
- Stores articles in SQLite.
- Builds full-text search indexes for article bodies and chunks.
- Provides a browser UI for import, search, and Q&A.
- Uses OpenAI for grounded answers when `OPENAI_API_KEY` is set.

## Important Assumption

This app no longer has to depend on desktop Data Loader. The recommended hosted workflow is:

1. Authenticate to Salesforce from the app.
2. Export the target article object through the Salesforce REST API.
3. Save the export CSV to the app's persistent disk.
4. Import it into SQLite for search and Q&A.

Manual CSV upload is still available as a fallback.

## Local Setup

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`.

## Salesforce API Setup

The app supports three authentication modes:

- `auth_code`:
  Best fit when you can sign in with Salesforce in the browser and want refresh-token based access without storing your username and password.
- `client_credentials`:
  Best fit for Render and server-to-server automation when you have full connected-app access.
- `password`:
  Practical fallback when your org is not ready for client credentials yet.

Set these variables in `.env` or Render:

- `APP_SECRET_KEY`
- `PUBLIC_BASE_URL`
- `SALESFORCE_AUTH_METHOD`
- `SALESFORCE_LOGIN_URL`
- `SALESFORCE_API_VERSION`
- `SALESFORCE_CLIENT_ID`
- `SALESFORCE_OBJECT`
- `SALESFORCE_SOQL` optional override

For `auth_code` mode, the Salesforce connected app callback URL should be:

- local: `http://127.0.0.1:8000/auth/salesforce/callback`
- Render: `https://your-app-name.onrender.com/auth/salesforce/callback`

For `auth_code`, include refresh-token access in the connected app so the app can reconnect after the first sign-in. Salesforce's OAuth docs describe using the authorization code to obtain access and refresh tokens, and the refresh token to get new access tokens later.

For `auth_code` and most server-side connected apps, you will usually still need:

- `SALESFORCE_CLIENT_SECRET`

For `password` mode also set:

- `SALESFORCE_USERNAME`
- `SALESFORCE_PASSWORD`
- `SALESFORCE_SECURITY_TOKEN` if your org requires it

For `client_credentials`, configure a Salesforce connected app with API scope and enable the client credentials flow. Salesforce's developer docs describe setting up a connected app, enabling client credentials, and assigning a Run As user for server-to-server access.

## CSV Expectations

The importer matches the sample export structure you shared, including:

- `Body__c`
- `Title`
- `UrlName`
- `KnowledgeArticleId`
- `ArticleNumber`
- `Summary`
- `Keyword__c`
- `IsLatestVersion`

At minimum, the CSV needs a body column. Everything else is optional. When `IsLatestVersion` exists, search and Q&A focus on the latest article version only.

## Default API Query

By default the app queries `Knowledge__kav` and requests the same fields as your sample export. You can override that completely with `SALESFORCE_SOQL`.

## Render Deployment

The included [render.yaml](C:\Users\rspielm2\codex\Salesforce\render.yaml) defines a basic Python web service.

Because this app stores its index and Salesforce refresh token in SQLite, the Render config also mounts a persistent disk for the `data` directory. Render's docs note that the default filesystem is ephemeral, so without a disk the database would be lost on restart.

Set these environment variables in Render:

- `OPENAI_API_KEY` if you want AI answers.
- `OPENAI_MODEL` if you want a different model.
- the `SALESFORCE_*` variables for automatic exports
- `PUBLIC_BASE_URL` for the deployed callback URL
- `APP_SECRET_KEY` for session security

## Suggested Next Step

Useful next steps we can add:

- scheduled recurring Salesforce sync
- article metadata filters
- richer source citations in answers
