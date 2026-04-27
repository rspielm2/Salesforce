from __future__ import annotations

import csv
import io
import sqlite3
import unittest
from pathlib import Path

from app.config import Settings
from app.db import initialize_database
from app.importer import import_csv_bytes
from app.qa import answer_question
from app.search import ARTICLE_URL_BASE, _build_match_query, build_article_url, search_articles


def make_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON;")
    initialize_database(connection)
    return connection


def csv_bytes(rows: list[dict[str, str]]) -> bytes:
    fieldnames = ["Title", "Body__c", "UrlName", "URL", "IsLatestVersion"]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def import_rows(connection: sqlite3.Connection, rows: list[dict[str, str]]) -> None:
    import_csv_bytes(connection, csv_bytes(rows), "test-export.csv")


def title_list(results: list[dict]) -> list[str]:
    return [result["title"] for result in results]


def test_settings(max_ask_context_chunks: int = 8) -> Settings:
    base_dir = Path(".")
    return Settings(
        base_dir=base_dir,
        database_path=base_dir / "data" / "test.db",
        exports_dir=base_dir / "data" / "exports",
        app_secret_key="test-secret",
        public_base_url="http://127.0.0.1:8000",
        openai_api_key="",
        openai_model="gpt-test",
        max_search_results=0,
        max_ask_context_chunks=max_ask_context_chunks,
        salesforce_auth_method="auth_code",
        salesforce_login_url="https://login.salesforce.com",
        salesforce_api_version="61.0",
        salesforce_instance_url="",
        salesforce_client_id="",
        salesforce_client_secret="",
        salesforce_username="",
        salesforce_password="",
        salesforce_security_token="",
        salesforce_cli_path="sf",
        salesforce_cli_target_org="datasite",
        salesforce_object="Knowledge__kav",
        salesforce_soql="",
        salesforce_redirect_path="/auth/salesforce/callback",
        salesforce_oauth_scopes="api refresh_token offline_access",
    )


class ImportSearchTests(unittest.TestCase):
    def test_import_converts_html_and_filters_to_latest_articles(self) -> None:
        connection = make_connection()
        self.addCleanup(connection.close)
        import_rows(
            connection,
            [
                {
                    "Title": "Latest Article",
                    "Body__c": "<p>Time&nbsp;entry<br>ready</p>",
                    "UrlName": "Latest-Article",
                    "IsLatestVersion": "true",
                },
                {
                    "Title": "Old Version",
                    "Body__c": "<p>Time entry old version</p>",
                    "UrlName": "Old-Version",
                    "IsLatestVersion": "false",
                },
            ],
        )

        body_text = connection.execute(
            "SELECT body_text FROM articles WHERE title = ?",
            ("Latest Article",),
        ).fetchone()["body_text"]

        self.assertEqual(body_text, "Time entry\nready")
        self.assertEqual(title_list(search_articles(connection, "time")), ["Latest Article"])

    def test_build_article_url_prefers_url_name(self) -> None:
        self.assertEqual(
            build_article_url("", "Close-Project"),
            ARTICLE_URL_BASE + "Close-Project",
        )
        self.assertEqual(
            build_article_url("https://example.test/raw", ""),
            "https://example.test/raw",
        )

    def test_search_terms_handle_words_phrases_commas_and_limits(self) -> None:
        connection = make_connection()
        self.addCleanup(connection.close)
        import_rows(
            connection,
            [
                {
                    "Title": "Only Time",
                    "Body__c": "The time entry is ready.",
                    "UrlName": "Only-Time",
                    "IsLatestVersion": "true",
                },
                {
                    "Title": "Only Card",
                    "Body__c": "The access card is active.",
                    "UrlName": "Only-Card",
                    "IsLatestVersion": "true",
                },
                {
                    "Title": "Exact Phrase",
                    "Body__c": "The time card is approved.",
                    "UrlName": "Exact-Phrase",
                    "IsLatestVersion": "true",
                },
                {
                    "Title": "Separated Words",
                    "Body__c": "The time entry appears on the card.",
                    "UrlName": "Separated-Words",
                    "IsLatestVersion": "true",
                },
                {
                    "Title": "Payroll",
                    "Body__c": "Payroll processing begins tomorrow.",
                    "UrlName": "Payroll",
                    "IsLatestVersion": "true",
                },
            ],
        )

        self.assertEqual(
            title_list(search_articles(connection, "time")),
            ["Only Time", "Exact Phrase", "Separated Words"],
        )
        self.assertEqual(
            title_list(search_articles(connection, "time card")),
            ["Exact Phrase"],
        )
        self.assertEqual(
            title_list(search_articles(connection, "time,card")),
            ["Only Time", "Only Card", "Exact Phrase", "Separated Words"],
        )
        self.assertEqual(
            title_list(search_articles(connection, "time card,payroll")),
            ["Exact Phrase", "Payroll"],
        )
        self.assertEqual(len(search_articles(connection, "time", limit=0)), 3)
        self.assertEqual(len(search_articles(connection, "time", limit=2)), 2)

        first_result = search_articles(connection, "payroll")[0]
        self.assertEqual(first_result["article_url"], ARTICLE_URL_BASE + "Payroll")


class QuestionAnswerTests(unittest.TestCase):
    def test_question_stop_words_are_removed_from_match_query(self) -> None:
        self.assertEqual(
            _build_match_query("What articles are about project closure?"),
            '"project closure" OR (project* AND closure*)',
        )

    def test_answer_returns_all_matching_sources_without_openai(self) -> None:
        connection = make_connection()
        self.addCleanup(connection.close)
        import_rows(
            connection,
            [
                {
                    "Title": f"Document Article {index}",
                    "Body__c": f"Download documents example {index}. Use the documents export.",
                    "UrlName": f"Document-Article-{index}",
                    "IsLatestVersion": "true",
                }
                for index in range(12)
            ],
        )

        answer = answer_question(
            connection,
            test_settings(max_ask_context_chunks=3),
            "How do I download documents?",
        )

        self.assertFalse(answer["used_model"])
        self.assertEqual(answer["citation_count"], 12)
        self.assertEqual(len(answer["citations"]), 12)
        self.assertEqual(answer["matched_chunk_count"], 12)
        self.assertEqual(answer["context_chunk_count"], 3)
        self.assertTrue(
            all(
                citation["article_url"].startswith(ARTICLE_URL_BASE)
                for citation in answer["citations"]
            )
        )


if __name__ == "__main__":
    unittest.main()
