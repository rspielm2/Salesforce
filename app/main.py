from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from .config import load_settings
from .db import delete_oauth_token, get_connection, get_oauth_token, initialize_database
from .importer import import_csv_file, import_csv_bytes
from .qa import answer_question
from .salesforce_exporter import (
    SalesforceExportError,
    build_default_soql,
    build_salesforce_login_url,
    export_salesforce_csv,
    handle_oauth_callback,
    new_oauth_state,
    oauth_client_ready,
    salesforce_setup_status,
    salesforce_status_payload,
)
from .search import search_articles


settings = load_settings()
connection = get_connection(settings.database_path)
initialize_database(connection)
settings.exports_dir.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Salesforce Export Search")
app.add_middleware(SessionMiddleware, secret_key=settings.app_secret_key)
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))
app.mount("/static", StaticFiles(directory=str(Path(__file__).parent.parent / "static")), name="static")


def get_dashboard_context() -> dict:
    latest_import = connection.execute(
        """
        SELECT source_name, imported_at, row_count
        FROM imports
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()
    article_count = connection.execute("SELECT COUNT(*) AS count FROM articles").fetchone()["count"]
    salesforce_status = salesforce_setup_status(settings, connection)
    return {
        "latest_import": dict(latest_import) if latest_import else None,
        "article_count": article_count,
        "exports_dir": str(settings.exports_dir),
        "openai_enabled": bool(settings.openai_api_key),
        "salesforce_enabled": salesforce_status.export_ready,
        "salesforce_client_ready": salesforce_status.client_ready,
        "salesforce_connected": salesforce_status.connected,
        "salesforce_export_ready": salesforce_status.export_ready,
        "salesforce_callback_url": salesforce_status.callback_url,
        "salesforce_missing_settings": salesforce_status.missing_settings,
        "salesforce_auth_method": settings.salesforce_auth_method,
        "salesforce_object": settings.salesforce_object,
        "salesforce_soql": settings.salesforce_soql or build_default_soql(settings),
        "salesforce_token": dict(get_oauth_token(connection, "salesforce") or {}) or None,
    }


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context=get_dashboard_context(),
    )


@app.get("/healthz")
async def healthcheck() -> dict:
    return {"status": "ok"}


@app.get("/auth/salesforce/login")
async def salesforce_login(request: Request) -> RedirectResponse:
    if not oauth_client_ready(settings):
        raise HTTPException(
            status_code=400,
            detail="Salesforce OAuth is not configured yet. Set SALESFORCE_CLIENT_ID first.",
        )
    state = new_oauth_state()
    request.session["salesforce_oauth_state"] = state
    return RedirectResponse(build_salesforce_login_url(settings, state), status_code=302)


@app.get("/auth/salesforce/callback")
async def salesforce_callback(request: Request, code: str | None = None, state: str | None = None) -> RedirectResponse:
    expected_state = request.session.get("salesforce_oauth_state")
    request.session.pop("salesforce_oauth_state", None)

    if not code:
        raise HTTPException(status_code=400, detail="Salesforce did not return an authorization code.")
    if not state or state != expected_state:
        raise HTTPException(status_code=400, detail="Salesforce OAuth state validation failed.")

    try:
        handle_oauth_callback(connection, settings, code)
    except SalesforceExportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return RedirectResponse("/", status_code=302)


@app.post("/auth/salesforce/logout")
async def salesforce_logout() -> dict:
    delete_oauth_token(connection, "salesforce")
    return {"message": "Disconnected Salesforce from this app."}


@app.post("/api/import/upload")
async def upload_import(file: UploadFile = File(...)) -> dict:
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a CSV file.")
    contents = await file.read()
    result = import_csv_bytes(connection, contents, file.filename)
    return {
        "message": f"Imported {result.row_count} rows from {result.source_name}.",
        "import": result.__dict__,
    }


@app.post("/api/import/latest")
async def import_latest_export() -> dict:
    csv_files = sorted(settings.exports_dir.glob("*.csv"), key=lambda path: path.stat().st_mtime, reverse=True)
    if not csv_files:
        raise HTTPException(
            status_code=404,
            detail=f"No CSV files were found in {settings.exports_dir}.",
        )
    result = import_csv_file(connection, csv_files[0])
    return {
        "message": f"Imported {result.row_count} rows from {result.source_name}.",
        "import": result.__dict__,
    }


@app.post("/api/salesforce/export")
async def export_from_salesforce() -> dict:
    try:
        export_result = export_salesforce_csv(settings, connection)
        import_result = import_csv_file(connection, export_result.csv_path)
    except SalesforceExportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "message": (
            f"Exported {export_result.row_count} Salesforce rows to {export_result.source_name} "
            f"and imported {import_result.row_count} searchable articles."
        ),
        "export": {
            "csv_path": str(export_result.csv_path),
            "row_count": export_result.row_count,
            "source_name": export_result.source_name,
            "soql": export_result.soql,
        },
        "import": import_result.__dict__,
    }


@app.get("/api/salesforce/status")
async def salesforce_status() -> dict:
    return salesforce_status_payload(settings, connection)


@app.get("/api/search")
async def run_search(q: str) -> dict:
    query = q.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty.")
    results = search_articles(connection, query, limit=settings.max_search_results)
    return {"query": query, "count": len(results), "results": results}


@app.post("/api/ask")
async def ask_question(payload: dict) -> dict:
    question = (payload.get("question") or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    return answer_question(connection, settings, question)
