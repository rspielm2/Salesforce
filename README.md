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

## Running Tests

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
```

## Start on Windows Sign-In

This project includes a startup launcher:

```powershell
scripts\start_app.cmd
```

The launcher checks `http://127.0.0.1:8000/healthz`; if the app is already running, it exits. If not, it starts uvicorn in the background and writes logs to `.tmp/uvicorn.out.log` and `.tmp/uvicorn.err.log`.

The current machine has a Startup-folder shortcut named `Salesforce Article Search App.lnk` pointing to that launcher, so the app starts when the user signs in.

## Salesforce API Setup

The app supports four authentication modes:

- `auth_code`:
  Best fit when you can sign in with Salesforce in the browser and want refresh-token based access without storing your username and password.
- `cli`:
  Best fit when you can use Salesforce CLI browser login but cannot create a connected app. The CLI opens Salesforce in a browser and stores the OAuth token outside this app.
- `soap`:
  Best fit when you do not have access to App Manager or a connected-app client ID. This uses your Salesforce username and password from `.env`; a security token can be added if Salesforce requires it.
- `client_credentials`:
  Best fit for Render and server-to-server automation when you have full connected-app access.
- `password`:
  Practical fallback when your org is not ready for client credentials yet.

If you are matching Data Loader's SOAP API setting, use:

```env
SALESFORCE_AUTH_METHOD=soap
SALESFORCE_USERNAME=your.salesforce.username@example.com
SALESFORCE_PASSWORD=your_password
SALESFORCE_SECURITY_TOKEN=
```

In SOAP mode, `SALESFORCE_CLIENT_ID` and `SALESFORCE_CLIENT_SECRET` are not required. Leave `SALESFORCE_SECURITY_TOKEN` blank first if you normally log in to Data Loader without one. If Salesforce rejects the login and asks for a security token, add it later.

If you are using Salesforce CLI browser OAuth, install Salesforce CLI and run:

```powershell
sf org login web --alias datasite --instance-url https://login.salesforce.com
sf org list
```

Then set:

```env
SALESFORCE_AUTH_METHOD=cli
SALESFORCE_CLI_PATH=sf
SALESFORCE_CLI_TARGET_ORG=datasite
```

In CLI mode, this app asks Salesforce CLI for the current OAuth access token and instance URL, then uses those for the export. It does not need your Salesforce password, security token, or a connected-app client ID in `.env`.

For the recommended local `auth_code` setup:

1. Create or edit a Salesforce connected app.
2. Enable OAuth settings for the connected app.
3. Add this local callback URL:

   ```text
   http://127.0.0.1:8000/auth/salesforce/callback
   ```

4. Add OAuth scopes that include API access and refresh-token/offline access.
5. Copy the connected app consumer key into `SALESFORCE_CLIENT_ID`.
6. Copy the connected app consumer secret into `SALESFORCE_CLIENT_SECRET` if your connected app requires it.
7. Restart the local app.
8. Click `Sign in with Salesforce` in the app.
9. After the app shows Salesforce connected, click `Export from Salesforce API`.

The dashboard shows the exact callback URL, missing setup items, the current SOQL, and whether the export button is ready.
You can also inspect the setup state as JSON at `GET /api/salesforce/status`; it reports configured/missing settings without returning secret values or OAuth tokens.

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

## Search Behavior

By default, search returns every matching article. Set `MAX_SEARCH_RESULTS` to a positive number if you want to cap results; leave it as `0` for unlimited results.

Search examples:

- `time` searches for the word or prefix `time`.
- `time card` searches for the exact phrase `time card`.
- `time,card` searches for either `time` or `card`.

The Q&A flow ignores common question words such as `how`, `do`, and `the`, then returns every matching source article in its citations list. `MAX_ASK_CONTEXT_CHUNKS` only controls how many retrieved excerpts are sent to OpenAI as answer-writing context; set it to `0` to send every matching chunk.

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
