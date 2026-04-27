from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    base_dir: Path
    database_path: Path
    exports_dir: Path
    app_secret_key: str
    public_base_url: str
    openai_api_key: str
    openai_model: str
    max_search_results: int
    max_ask_context_chunks: int
    salesforce_auth_method: str
    salesforce_login_url: str
    salesforce_api_version: str
    salesforce_instance_url: str
    salesforce_client_id: str
    salesforce_client_secret: str
    salesforce_username: str
    salesforce_password: str
    salesforce_security_token: str
    salesforce_cli_path: str
    salesforce_cli_target_org: str
    salesforce_object: str
    salesforce_soql: str
    salesforce_redirect_path: str
    salesforce_oauth_scopes: str


def load_settings() -> Settings:
    base_dir = Path(__file__).resolve().parent.parent
    load_dotenv(base_dir / ".env")

    database_path = base_dir / os.getenv("DATABASE_PATH", "data/app.db")
    exports_dir = base_dir / os.getenv("EXPORTS_DIR", "data/exports")

    return Settings(
        base_dir=base_dir,
        database_path=database_path,
        exports_dir=exports_dir,
        app_secret_key=os.getenv("APP_SECRET_KEY", "change-me").strip(),
        public_base_url=os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000").strip(),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip(),
        max_search_results=int(os.getenv("MAX_SEARCH_RESULTS", "0")),
        max_ask_context_chunks=int(os.getenv("MAX_ASK_CONTEXT_CHUNKS", "8")),
        salesforce_auth_method=os.getenv("SALESFORCE_AUTH_METHOD", "auth_code").strip(),
        salesforce_login_url=os.getenv("SALESFORCE_LOGIN_URL", "https://login.salesforce.com").strip(),
        salesforce_api_version=os.getenv("SALESFORCE_API_VERSION", "61.0").strip(),
        salesforce_instance_url=os.getenv("SALESFORCE_INSTANCE_URL", "").strip(),
        salesforce_client_id=os.getenv("SALESFORCE_CLIENT_ID", "").strip(),
        salesforce_client_secret=os.getenv("SALESFORCE_CLIENT_SECRET", "").strip(),
        salesforce_username=os.getenv("SALESFORCE_USERNAME", "").strip(),
        salesforce_password=os.getenv("SALESFORCE_PASSWORD", "").strip(),
        salesforce_security_token=os.getenv("SALESFORCE_SECURITY_TOKEN", "").strip(),
        salesforce_cli_path=os.getenv("SALESFORCE_CLI_PATH", "sf").strip(),
        salesforce_cli_target_org=os.getenv("SALESFORCE_CLI_TARGET_ORG", "datasite").strip(),
        salesforce_object=os.getenv("SALESFORCE_OBJECT", "Knowledge__kav").strip(),
        salesforce_soql=os.getenv("SALESFORCE_SOQL", "").strip(),
        salesforce_redirect_path=os.getenv("SALESFORCE_REDIRECT_PATH", "/auth/salesforce/callback").strip(),
        salesforce_oauth_scopes=os.getenv("SALESFORCE_OAUTH_SCOPES", "api refresh_token offline_access").strip(),
    )
