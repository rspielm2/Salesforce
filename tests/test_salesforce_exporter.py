from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from app.config import Settings
from app.db import initialize_database, upsert_oauth_token
from app.salesforce_exporter import (
    _get_access_token,
    SalesforceExportError,
    build_default_soql,
    export_salesforce_csv,
    salesforce_setup_status,
    salesforce_status_payload,
)


def make_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON;")
    initialize_database(connection)
    return connection


def make_settings(
    *,
    auth_method: str = "auth_code",
    client_id: str = "",
    client_secret: str = "",
    username: str = "",
    password: str = "",
    security_token: str = "",
    cli_path: str = "sf",
    cli_target_org: str = "datasite",
    exports_dir: Path | None = None,
    soql: str = "",
) -> Settings:
    base_dir = Path(".")
    return Settings(
        base_dir=base_dir,
        database_path=base_dir / "data" / "test.db",
        exports_dir=exports_dir or base_dir / "data" / "exports",
        app_secret_key="test-secret",
        public_base_url="http://127.0.0.1:8000",
        openai_api_key="",
        openai_model="gpt-test",
        max_search_results=0,
        max_ask_context_chunks=8,
        salesforce_auth_method=auth_method,
        salesforce_login_url="https://login.salesforce.com",
        salesforce_api_version="61.0",
        salesforce_instance_url="",
        salesforce_client_id=client_id,
        salesforce_client_secret=client_secret,
        salesforce_username=username,
        salesforce_password=password,
        salesforce_security_token=security_token,
        salesforce_cli_path=cli_path,
        salesforce_cli_target_org=cli_target_org,
        salesforce_object="Knowledge__kav",
        salesforce_soql=soql,
        salesforce_redirect_path="/auth/salesforce/callback",
        salesforce_oauth_scopes="api refresh_token offline_access",
    )


class SalesforceSetupStatusTests(unittest.TestCase):
    def test_auth_code_status_reports_missing_client_and_sign_in(self) -> None:
        connection = make_connection()
        self.addCleanup(connection.close)

        status = salesforce_setup_status(make_settings(), connection)

        self.assertFalse(status.client_ready)
        self.assertFalse(status.connected)
        self.assertFalse(status.export_ready)
        self.assertEqual(status.callback_url, "http://127.0.0.1:8000/auth/salesforce/callback")
        self.assertIn("SALESFORCE_CLIENT_ID", status.missing_settings)
        self.assertIn("Sign in with Salesforce", status.missing_settings)

    def test_auth_code_status_is_export_ready_after_token_exists(self) -> None:
        connection = make_connection()
        self.addCleanup(connection.close)
        upsert_oauth_token(
            connection,
            provider="salesforce",
            access_token="access-token",
            refresh_token="refresh-token",
            instance_url="https://example.my.salesforce.com",
            scope="api refresh_token",
            issued_at="2026-04-24T00:00:00+00:00",
        )

        status = salesforce_setup_status(make_settings(client_id="client-id"), connection)

        self.assertTrue(status.client_ready)
        self.assertTrue(status.connected)
        self.assertTrue(status.export_ready)
        self.assertEqual(status.missing_settings, [])

    def test_client_credentials_status_requires_client_secret(self) -> None:
        status = salesforce_setup_status(
            make_settings(auth_method="client_credentials", client_id="client-id")
        )

        self.assertFalse(status.export_ready)
        self.assertEqual(status.missing_settings, ["SALESFORCE_CLIENT_SECRET"])

    def test_soap_status_does_not_require_client_id(self) -> None:
        status = salesforce_setup_status(
            make_settings(
                auth_method="soap",
                username="user@example.test",
                password="password",
            )
        )

        self.assertFalse(status.client_ready)
        self.assertFalse(status.connected)
        self.assertTrue(status.export_ready)
        self.assertEqual(status.missing_settings, [])

    def test_soap_status_allows_optional_security_token(self) -> None:
        status = salesforce_setup_status(
            make_settings(
                auth_method="soap",
                username="user@example.test",
                password="password",
                security_token="security-token",
            )
        )

        self.assertTrue(status.export_ready)
        self.assertEqual(status.missing_settings, [])

    def test_cli_status_requires_salesforce_cli_and_target_org(self) -> None:
        with patch("app.salesforce_exporter.shutil.which", return_value=""):
            status = salesforce_setup_status(
                make_settings(
                    auth_method="cli",
                    cli_path="missing-sf",
                    cli_target_org="",
                )
            )

        self.assertFalse(status.export_ready)
        self.assertEqual(
            status.missing_settings,
            ["SALESFORCE_CLI_TARGET_ORG", "Salesforce CLI (sf)"],
        )

    def test_cli_status_is_ready_when_cli_and_target_org_exist(self) -> None:
        with patch("app.salesforce_exporter.shutil.which", return_value="C:\\Tools\\sf.exe"):
            status = salesforce_setup_status(
                make_settings(auth_method="cli", cli_target_org="datasite")
            )

        self.assertTrue(status.export_ready)
        self.assertEqual(status.missing_settings, [])

    def test_status_payload_reports_booleans_without_secret_values(self) -> None:
        connection = make_connection()
        self.addCleanup(connection.close)
        upsert_oauth_token(
            connection,
            provider="salesforce",
            access_token="access-token-secret",
            refresh_token="refresh-token-secret",
            instance_url="https://example.my.salesforce.com",
            scope="api refresh_token",
            issued_at="2026-04-24T00:00:00+00:00",
        )
        payload = salesforce_status_payload(
            make_settings(
                client_id="client-id-secret",
                client_secret="client-secret-value",
                soql="SELECT Id, Title, Body__c, UrlName FROM Knowledge__kav",
            ),
            connection,
        )
        payload_text = repr(payload)

        self.assertTrue(payload["configured"]["client_id"])
        self.assertTrue(payload["configured"]["client_secret"])
        self.assertTrue(payload["configured"]["custom_soql"])
        self.assertEqual(payload["token"]["instance_url"], "https://example.my.salesforce.com")
        self.assertNotIn("client-id-secret", payload_text)
        self.assertNotIn("client-secret-value", payload_text)
        self.assertNotIn("access-token-secret", payload_text)
        self.assertNotIn("refresh-token-secret", payload_text)


class SalesforceExportTests(unittest.TestCase):
    def test_default_soql_targets_configured_article_object(self) -> None:
        soql = build_default_soql(make_settings())

        self.assertIn("FROM Knowledge__kav", soql)
        self.assertIn("Body__c", soql)
        self.assertIn("UrlName", soql)
        self.assertIn("PublishStatus = 'Online'", soql)

    def test_export_writes_csv_without_calling_network_in_unit_test(self) -> None:
        exports_dir = Path(".tmp") / "test-salesforce-exports"
        settings = make_settings(
            auth_method="client_credentials",
            client_id="client-id",
            client_secret="client-secret",
            exports_dir=exports_dir,
        )

        with (
            patch(
                "app.salesforce_exporter._get_access_token",
                return_value=("access-token", "https://example.my.salesforce.com"),
            ),
            patch(
                "app.salesforce_exporter._query_records",
                return_value=[
                    {
                        "Title": "Exported Article",
                        "Body__c": "Exported body text",
                        "UrlName": "Exported-Article",
                        "IsLatestVersion": True,
                    }
                ],
            ),
        ):
            result = export_salesforce_csv(settings)

        self.addCleanup(lambda: result.csv_path.unlink(missing_ok=True))

        self.assertEqual(result.row_count, 1)
        self.assertTrue(result.csv_path.exists())
        csv_text = result.csv_path.read_text(encoding="utf-8")
        self.assertIn('"Title"', csv_text)
        self.assertIn('"Exported Article"', csv_text)
        self.assertIn('"Exported body text"', csv_text)
        self.assertIn('"Exported-Article"', csv_text)

    def test_soap_login_returns_session_id_and_instance_url(self) -> None:
        class FakeResponse:
            ok = True
            text = """<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">
  <soapenv:Body>
    <loginResponse xmlns="urn:partner.soap.sforce.com">
      <result>
        <serverUrl>https://example.my.salesforce.com/services/Soap/u/61.0/00D123</serverUrl>
        <sessionId>session-id-value</sessionId>
      </result>
    </loginResponse>
  </soapenv:Body>
</soapenv:Envelope>"""

        settings = make_settings(
            auth_method="soap",
            username="user@example.test",
            password="password",
            security_token="security-token",
        )

        with patch("app.salesforce_exporter.requests.post", return_value=FakeResponse()) as post:
            session_id, instance_url = _get_access_token(None, settings)

        self.assertEqual(session_id, "session-id-value")
        self.assertEqual(instance_url, "https://example.my.salesforce.com")
        post.assert_called_once()
        request_url = post.call_args.args[0]
        request_body = post.call_args.kwargs["data"].decode("utf-8")
        self.assertEqual(request_url, "https://login.salesforce.com/services/Soap/u/61.0")
        self.assertIn("<n1:username>user@example.test</n1:username>", request_body)
        self.assertIn("<n1:password>passwordsecurity-token</n1:password>", request_body)

    def test_soap_login_returns_clean_fault_message(self) -> None:
        class FakeResponse:
            ok = False
            status_code = 500
            text = """<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">
  <soapenv:Body>
    <soapenv:Fault>
      <faultcode>sf:INVALID_LOGIN</faultcode>
      <faultstring>INVALID_LOGIN: Invalid username, password, security token; or user locked out.</faultstring>
    </soapenv:Fault>
  </soapenv:Body>
</soapenv:Envelope>"""

        settings = make_settings(
            auth_method="soap",
            username="user@example.test",
            password="password",
        )

        with patch("app.salesforce_exporter.requests.post", return_value=FakeResponse()):
            with self.assertRaisesRegex(
                SalesforceExportError,
                "Invalid username, password, security token; or user locked out",
            ):
                _get_access_token(None, settings)

    def test_cli_auth_reads_access_token_from_salesforce_cli(self) -> None:
        settings = make_settings(auth_method="cli", cli_target_org="datasite")
        completed = CompletedProcess(
            args=[],
            returncode=0,
            stdout=(
                '{"status":0,"result":{'
                '"accessToken":"cli-access-token",'
                '"instanceUrl":"https://example.my.salesforce.com"'
                "}}"
            ),
            stderr="",
        )

        with (
            patch("app.salesforce_exporter.shutil.which", return_value="C:\\Tools\\sf.exe"),
            patch("app.salesforce_exporter.subprocess.run", return_value=completed) as run,
        ):
            access_token, instance_url = _get_access_token(None, settings)

        self.assertEqual(access_token, "cli-access-token")
        self.assertEqual(instance_url, "https://example.my.salesforce.com")
        run.assert_called_once()
        command = run.call_args.args[0]
        self.assertEqual(command[:4], ["C:\\Tools\\sf.exe", "org", "display", "--target-org"])
        self.assertIn("--verbose", command)

    def test_cli_auth_surfaces_cli_errors(self) -> None:
        settings = make_settings(auth_method="cli", cli_target_org="datasite")
        completed = CompletedProcess(
            args=[],
            returncode=1,
            stdout='{"status":1}',
            stderr="No authorization information found for datasite.",
        )

        with (
            patch("app.salesforce_exporter.shutil.which", return_value="C:\\Tools\\sf.exe"),
            patch("app.salesforce_exporter.subprocess.run", return_value=completed),
        ):
            with self.assertRaisesRegex(SalesforceExportError, "No authorization information"):
                _get_access_token(None, settings)


if __name__ == "__main__":
    unittest.main()
