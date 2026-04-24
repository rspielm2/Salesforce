from __future__ import annotations

import csv
import io
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

from .config import Settings
from .db import get_oauth_token, upsert_oauth_token


DEFAULT_FIELDS = [
    "ArchivedDate",
    "ArticleMasterLanguage",
    "ArticleNumber",
    "ArticleTotalViewCount",
    "Body__c",
    "Datasite_Assist_Community_Link__c",
    "Id",
    "IsLatestVersion",
    "Keyword__c",
    "KnowledgeArticleId",
    "Knowledge_Link__c",
    "Knowledge_Status__c",
    "Language",
    "LargeLanguageModel",
    "LastModifiedById",
    "LastModifiedDate",
    "LastPublishedDate",
    "Notes__c",
    "OwnerId",
    "Product__c",
    "PublishStatus",
    "RecordTypeId",
    "Resolution__c",
    "SFDC_ID__c",
    "Salesforce_Link__c",
    "Service_Team__c",
    "Share_Link__c",
    "SourceId",
    "Summary",
    "SystemModstamp",
    "Title",
    "TranslationCompletedDate",
    "TranslationExportedDate",
    "TranslationImportedDate",
    "UrlName",
    "ValidationStatus",
    "VersionNumber",
]


class SalesforceExportError(RuntimeError):
    pass


@dataclass
class SalesforceExportResult:
    csv_path: Path
    row_count: int
    source_name: str
    soql: str


def build_default_soql(settings: Settings) -> str:
    fields = ", ".join(DEFAULT_FIELDS)
    return (
        f"SELECT {fields} FROM {settings.salesforce_object} "
        "WHERE PublishStatus = 'Online' ORDER BY LastModifiedDate DESC"
    )


def _token_endpoint(login_url: str) -> str:
    return login_url.rstrip("/") + "/services/oauth2/token"


def _authorize_endpoint(login_url: str) -> str:
    return login_url.rstrip("/") + "/services/oauth2/authorize"


def oauth_redirect_uri(settings: Settings) -> str:
    return settings.public_base_url.rstrip("/") + settings.salesforce_redirect_path


def build_salesforce_login_url(settings: Settings, state: str) -> str:
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.salesforce_client_id,
            "redirect_uri": oauth_redirect_uri(settings),
            "scope": settings.salesforce_oauth_scopes,
            "state": state,
        }
    )
    return f"{_authorize_endpoint(settings.salesforce_login_url)}?{query}"


def new_oauth_state() -> str:
    return secrets.token_urlsafe(24)


def salesforce_is_configured(settings: Settings, connection: sqlite3.Connection | None = None) -> bool:
    auth_method = settings.salesforce_auth_method.lower()
    if auth_method == "auth_code":
        if not (settings.salesforce_login_url and settings.salesforce_client_id):
            return False
        if connection is None:
            return False
        token = get_oauth_token(connection, "salesforce")
        return bool(token and token["refresh_token"])
    if auth_method == "client_credentials":
        return bool(
            settings.salesforce_login_url
            and settings.salesforce_client_id
            and settings.salesforce_client_secret
        )
    if auth_method == "password":
        return bool(
            settings.salesforce_login_url
            and settings.salesforce_client_id
            and settings.salesforce_client_secret
            and settings.salesforce_username
            and settings.salesforce_password
        )
    return False


def oauth_client_ready(settings: Settings) -> bool:
    return bool(settings.salesforce_login_url and settings.salesforce_client_id)


def handle_oauth_callback(
    connection: sqlite3.Connection, settings: Settings, code: str
) -> dict[str, str]:
    payload = {
        "grant_type": "authorization_code",
        "client_id": settings.salesforce_client_id,
        "redirect_uri": oauth_redirect_uri(settings),
        "code": code,
    }
    if settings.salesforce_client_secret:
        payload["client_secret"] = settings.salesforce_client_secret

    response = requests.post(_token_endpoint(settings.salesforce_login_url), data=payload, timeout=30)
    if not response.ok:
        raise SalesforceExportError(
            f"Salesforce OAuth code exchange failed: {response.status_code} {response.text}"
        )

    token_payload = response.json()
    access_token = token_payload.get("access_token", "").strip()
    refresh_token = token_payload.get("refresh_token", "").strip()
    instance_url = token_payload.get("instance_url", "").strip()
    scope = token_payload.get("scope", "").strip()
    issued_at = datetime.now(timezone.utc).isoformat()

    if not access_token:
        raise SalesforceExportError("Salesforce OAuth succeeded but returned no access token.")
    if not refresh_token:
        raise SalesforceExportError(
            "Salesforce OAuth did not return a refresh token. Ensure the connected app includes refresh token access."
        )

    upsert_oauth_token(
        connection,
        provider="salesforce",
        access_token=access_token,
        refresh_token=refresh_token,
        instance_url=instance_url,
        scope=scope,
        issued_at=issued_at,
    )
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "instance_url": instance_url,
        "scope": scope,
        "issued_at": issued_at,
    }


def _get_access_token(
    connection: sqlite3.Connection | None, settings: Settings
) -> tuple[str, str]:
    auth_method = settings.salesforce_auth_method.lower()
    payload: dict[str, str]

    if auth_method == "auth_code":
        if connection is None:
            raise SalesforceExportError("Database connection is required for OAuth token refresh.")
        token_row = get_oauth_token(connection, "salesforce")
        if not token_row or not token_row["refresh_token"]:
            raise SalesforceExportError("Salesforce is not connected yet. Use Sign in with Salesforce first.")

        payload = {
            "grant_type": "refresh_token",
            "client_id": settings.salesforce_client_id,
            "refresh_token": token_row["refresh_token"],
        }
        if settings.salesforce_client_secret:
            payload["client_secret"] = settings.salesforce_client_secret

        response = requests.post(_token_endpoint(settings.salesforce_login_url), data=payload, timeout=30)
        if not response.ok:
            raise SalesforceExportError(
                f"Salesforce token refresh failed: {response.status_code} {response.text}"
            )
        token_payload = response.json()
        access_token = token_payload.get("access_token", "").strip()
        instance_url = (
            token_payload.get("instance_url", "").strip()
            or token_row["instance_url"]
            or settings.salesforce_instance_url
            or settings.salesforce_login_url
        )
        if not access_token:
            raise SalesforceExportError("Salesforce token refresh returned no access token.")
        upsert_oauth_token(
            connection,
            provider="salesforce",
            access_token=access_token,
            refresh_token=token_row["refresh_token"],
            instance_url=instance_url,
            scope=token_row["scope"] or "",
            issued_at=datetime.now(timezone.utc).isoformat(),
        )
        return access_token, instance_url.rstrip("/")

    if auth_method == "client_credentials":
        payload = {
            "grant_type": "client_credentials",
            "client_id": settings.salesforce_client_id,
            "client_secret": settings.salesforce_client_secret,
        }
    elif auth_method == "password":
        payload = {
            "grant_type": "password",
            "client_id": settings.salesforce_client_id,
            "client_secret": settings.salesforce_client_secret,
            "username": settings.salesforce_username,
            "password": settings.salesforce_password + settings.salesforce_security_token,
        }
    else:
        raise SalesforceExportError(
            "SALESFORCE_AUTH_METHOD must be 'auth_code', 'client_credentials', or 'password'."
        )

    response = requests.post(_token_endpoint(settings.salesforce_login_url), data=payload, timeout=30)
    if not response.ok:
        raise SalesforceExportError(
            f"Salesforce authentication failed: {response.status_code} {response.text}"
        )

    token_payload = response.json()
    access_token = token_payload.get("access_token", "").strip()
    instance_url = (
        token_payload.get("instance_url", "").strip()
        or settings.salesforce_instance_url
        or settings.salesforce_login_url
    )
    if not access_token:
        raise SalesforceExportError("Salesforce authentication succeeded but returned no access token.")
    return access_token, instance_url.rstrip("/")


def _flatten_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _query_records(access_token: str, instance_url: str, settings: Settings, soql: str) -> list[dict[str, Any]]:
    api_version = settings.salesforce_api_version
    next_url = f"{instance_url}/services/data/v{api_version}/query"
    params: dict[str, str] | None = {"q": soql}
    records: list[dict[str, Any]] = []
    headers = {"Authorization": f"Bearer {access_token}"}

    while next_url:
        response = requests.get(next_url, headers=headers, params=params, timeout=60)
        if not response.ok:
            raise SalesforceExportError(
                f"Salesforce query failed: {response.status_code} {response.text}"
            )
        payload = response.json()
        records.extend(payload.get("records", []))
        next_records_url = payload.get("nextRecordsUrl")
        next_url = f"{instance_url}{next_records_url}" if next_records_url else ""
        params = None

    return records


def _records_to_csv_bytes(records: list[dict[str, Any]]) -> bytes:
    headers = DEFAULT_FIELDS
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=headers, extrasaction="ignore", quoting=csv.QUOTE_ALL)
    writer.writeheader()

    for record in records:
        row = {field: _flatten_value(record.get(field)) for field in headers}
        writer.writerow(row)

    return buffer.getvalue().encode("utf-8")


def export_salesforce_csv(
    settings: Settings, connection: sqlite3.Connection | None = None
) -> SalesforceExportResult:
    if not salesforce_is_configured(settings, connection):
        raise SalesforceExportError("Salesforce export is not configured or connected yet.")

    soql = settings.salesforce_soql or build_default_soql(settings)
    access_token, instance_url = _get_access_token(connection, settings)
    records = _query_records(access_token, instance_url, settings, soql)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    file_name = f"salesforce_export_{timestamp}.csv"
    csv_path = settings.exports_dir / file_name
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.write_bytes(_records_to_csv_bytes(records))

    return SalesforceExportResult(
        csv_path=csv_path,
        row_count=len(records),
        source_name=file_name,
        soql=soql,
    )
