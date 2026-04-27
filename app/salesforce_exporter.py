from __future__ import annotations

import csv
import io
import json
import secrets
import shutil
import sqlite3
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse
from xml.sax.saxutils import escape as xml_escape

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
SUPPORTED_AUTH_METHODS = {"auth_code", "client_credentials", "password", "soap", "cli"}


class SalesforceExportError(RuntimeError):
    pass


@dataclass
class SalesforceExportResult:
    csv_path: Path
    row_count: int
    source_name: str
    soql: str


@dataclass
class SalesforceSetupStatus:
    auth_method: str
    callback_url: str
    missing_settings: list[str]
    client_ready: bool
    connected: bool
    export_ready: bool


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


def _soap_login_endpoint(settings: Settings) -> str:
    return (
        settings.salesforce_login_url.rstrip("/")
        + f"/services/Soap/u/{settings.salesforce_api_version}"
    )


def _instance_url_from_server_url(server_url: str) -> str:
    parsed = urlparse(server_url)
    if not parsed.scheme or not parsed.netloc:
        raise SalesforceExportError("Salesforce SOAP login returned an invalid server URL.")
    return f"{parsed.scheme}://{parsed.netloc}"


def _cli_command_path(settings: Settings) -> str:
    return shutil.which(settings.salesforce_cli_path) or ""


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


def _has_refresh_token(connection: sqlite3.Connection | None) -> bool:
    if connection is None:
        return False
    token = get_oauth_token(connection, "salesforce")
    return bool(token and token["refresh_token"])


def salesforce_missing_settings(
    settings: Settings, connection: sqlite3.Connection | None = None
) -> list[str]:
    auth_method = settings.salesforce_auth_method.lower()
    missing = []

    if auth_method not in SUPPORTED_AUTH_METHODS:
        return ["SALESFORCE_AUTH_METHOD"]

    if not settings.salesforce_login_url:
        missing.append("SALESFORCE_LOGIN_URL")
    if auth_method not in {"soap", "cli"} and not settings.salesforce_client_id:
        missing.append("SALESFORCE_CLIENT_ID")
    if not settings.salesforce_object:
        missing.append("SALESFORCE_OBJECT")

    if auth_method == "auth_code":
        if not _has_refresh_token(connection):
            missing.append("Sign in with Salesforce")
    elif auth_method == "client_credentials":
        if not settings.salesforce_client_secret:
            missing.append("SALESFORCE_CLIENT_SECRET")
    elif auth_method == "password":
        if not settings.salesforce_client_secret:
            missing.append("SALESFORCE_CLIENT_SECRET")
        if not settings.salesforce_username:
            missing.append("SALESFORCE_USERNAME")
        if not settings.salesforce_password:
            missing.append("SALESFORCE_PASSWORD")
    elif auth_method == "soap":
        if not settings.salesforce_username:
            missing.append("SALESFORCE_USERNAME")
        if not settings.salesforce_password:
            missing.append("SALESFORCE_PASSWORD")
    elif auth_method == "cli":
        if not settings.salesforce_cli_target_org:
            missing.append("SALESFORCE_CLI_TARGET_ORG")
        if not _cli_command_path(settings):
            missing.append("Salesforce CLI (sf)")

    return missing


def salesforce_setup_status(
    settings: Settings, connection: sqlite3.Connection | None = None
) -> SalesforceSetupStatus:
    missing_settings = salesforce_missing_settings(settings, connection)
    auth_method = settings.salesforce_auth_method.lower()
    return SalesforceSetupStatus(
        auth_method=auth_method,
        callback_url=oauth_redirect_uri(settings),
        missing_settings=missing_settings,
        client_ready=oauth_client_ready(settings) if auth_method == "auth_code" else False,
        connected=_has_refresh_token(connection) if auth_method == "auth_code" else False,
        export_ready=not missing_settings,
    )


def salesforce_is_configured(settings: Settings, connection: sqlite3.Connection | None = None) -> bool:
    return salesforce_setup_status(settings, connection).export_ready


def salesforce_status_payload(
    settings: Settings, connection: sqlite3.Connection | None = None
) -> dict[str, Any]:
    status = salesforce_setup_status(settings, connection)
    token = get_oauth_token(connection, "salesforce") if connection is not None else None
    return {
        "auth_method": status.auth_method,
        "login_url": settings.salesforce_login_url,
        "api_version": settings.salesforce_api_version,
        "object": settings.salesforce_object,
        "callback_url": status.callback_url,
        "soql": settings.salesforce_soql or build_default_soql(settings),
        "missing_settings": status.missing_settings,
        "client_ready": status.client_ready,
        "connected": status.connected,
        "export_ready": status.export_ready,
        "configured": {
            "client_id": bool(settings.salesforce_client_id),
            "client_secret": bool(settings.salesforce_client_secret),
            "username": bool(settings.salesforce_username),
            "password": bool(settings.salesforce_password),
            "security_token": bool(settings.salesforce_security_token),
            "cli_available": bool(_cli_command_path(settings)),
            "cli_target_org": bool(settings.salesforce_cli_target_org),
            "custom_soql": bool(settings.salesforce_soql),
        },
        "cli": {
            "path": settings.salesforce_cli_path,
            "target_org": settings.salesforce_cli_target_org,
            "available": bool(_cli_command_path(settings)),
        },
        "token": {
            "issued_at": token["issued_at"] if token else "",
            "instance_url": token["instance_url"] if token else "",
            "scope": token["scope"] if token else "",
        },
    }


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


def _xml_text(root: ET.Element, tag_name: str) -> str:
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] == tag_name and element.text:
            return element.text.strip()
    return ""


def _soap_fault_message(response_text: str) -> str:
    try:
        root = ET.fromstring(response_text)
    except ET.ParseError:
        return ""
    return _xml_text(root, "faultstring")


def _soap_login(settings: Settings) -> tuple[str, str]:
    password_with_token = settings.salesforce_password + settings.salesforce_security_token
    envelope = f"""<?xml version="1.0" encoding="utf-8"?>
<env:Envelope xmlns:xsd="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xmlns:env="http://schemas.xmlsoap.org/soap/envelope/">
  <env:Body>
    <n1:login xmlns:n1="urn:partner.soap.sforce.com">
      <n1:username>{xml_escape(settings.salesforce_username)}</n1:username>
      <n1:password>{xml_escape(password_with_token)}</n1:password>
    </n1:login>
  </env:Body>
</env:Envelope>"""
    response = requests.post(
        _soap_login_endpoint(settings),
        data=envelope.encode("utf-8"),
        headers={
            "Content-Type": "text/xml; charset=UTF-8",
            "SOAPAction": "login",
        },
        timeout=30,
    )

    if not response.ok:
        fault = _soap_fault_message(response.text)
        if fault:
            raise SalesforceExportError(f"Salesforce SOAP login failed: {fault}")
        raise SalesforceExportError(
            f"Salesforce SOAP login failed: {response.status_code} {response.text}"
        )

    try:
        root = ET.fromstring(response.text)
    except ET.ParseError as exc:
        raise SalesforceExportError("Salesforce SOAP login returned invalid XML.") from exc

    fault = _xml_text(root, "faultstring")
    if fault:
        raise SalesforceExportError(f"Salesforce SOAP login failed: {fault}")

    session_id = _xml_text(root, "sessionId")
    server_url = _xml_text(root, "serverUrl")
    if not session_id:
        raise SalesforceExportError("Salesforce SOAP login returned no session ID.")
    if not server_url:
        raise SalesforceExportError("Salesforce SOAP login returned no server URL.")

    return session_id, _instance_url_from_server_url(server_url)


def _get_cli_access_token(settings: Settings) -> tuple[str, str]:
    cli_path = _cli_command_path(settings)
    if not cli_path:
        raise SalesforceExportError(
            "Salesforce CLI was not found. Install it, then run "
            "`sf org login web --alias datasite --instance-url https://login.salesforce.com`."
        )

    command = [
        cli_path,
        "org",
        "display",
        "--target-org",
        settings.salesforce_cli_target_org,
        "--json",
        "--verbose",
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SalesforceExportError("Salesforce CLI org display timed out.") from exc

    output = completed.stdout.strip()
    if completed.returncode != 0:
        message = completed.stderr.strip() or output or "Salesforce CLI command failed."
        raise SalesforceExportError(f"Salesforce CLI auth failed: {message}")

    try:
        payload = json.loads(output)
    except json.JSONDecodeError as exc:
        raise SalesforceExportError("Salesforce CLI returned invalid JSON.") from exc

    result = payload.get("result") or {}
    access_token = (result.get("accessToken") or "").strip()
    instance_url = (result.get("instanceUrl") or "").strip()
    if not access_token:
        raise SalesforceExportError(
            "Salesforce CLI did not return an access token. "
            "Run `sf org display --target-org datasite --verbose` to verify the org is authenticated."
        )
    if not instance_url:
        raise SalesforceExportError("Salesforce CLI did not return an instance URL.")
    return access_token, instance_url.rstrip("/")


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

    if auth_method == "soap":
        return _soap_login(settings)

    if auth_method == "cli":
        return _get_cli_access_token(settings)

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
            "SALESFORCE_AUTH_METHOD must be 'auth_code', 'client_credentials', 'password', 'soap', or 'cli'."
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
