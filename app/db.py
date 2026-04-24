from __future__ import annotations

import sqlite3
from pathlib import Path


def get_connection(database_path: Path) -> sqlite3.Connection:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON;")
    return connection


def initialize_database(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS imports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_name TEXT NOT NULL,
            imported_at TEXT NOT NULL,
            row_count INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            import_id INTEGER NOT NULL,
            source_row_id TEXT,
            article_key TEXT,
            article_number TEXT,
            title TEXT,
            url TEXT,
            url_name TEXT,
            body_html TEXT NOT NULL,
            body_text TEXT NOT NULL,
            summary TEXT,
            keywords TEXT,
            publish_status TEXT,
            validation_status TEXT,
            is_latest_version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT,
            updated_at TEXT,
            FOREIGN KEY(import_id) REFERENCES imports(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            chunk_text TEXT NOT NULL,
            FOREIGN KEY(article_id) REFERENCES articles(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS oauth_tokens (
            provider TEXT PRIMARY KEY,
            access_token TEXT NOT NULL,
            refresh_token TEXT,
            instance_url TEXT,
            scope TEXT,
            issued_at TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS article_fts USING fts5(
            article_id UNINDEXED,
            title,
            body_text,
            summary,
            keywords
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS chunk_fts USING fts5(
            chunk_id UNINDEXED,
            article_id UNINDEXED,
            title,
            chunk_text
        );
        """
    )
    connection.commit()


def upsert_oauth_token(
    connection: sqlite3.Connection,
    provider: str,
    access_token: str,
    refresh_token: str,
    instance_url: str,
    scope: str,
    issued_at: str,
) -> None:
    connection.execute(
        """
        INSERT INTO oauth_tokens (
            provider,
            access_token,
            refresh_token,
            instance_url,
            scope,
            issued_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(provider) DO UPDATE SET
            access_token = excluded.access_token,
            refresh_token = CASE
                WHEN excluded.refresh_token <> '' THEN excluded.refresh_token
                ELSE oauth_tokens.refresh_token
            END,
            instance_url = excluded.instance_url,
            scope = excluded.scope,
            issued_at = excluded.issued_at
        """,
        (provider, access_token, refresh_token, instance_url, scope, issued_at),
    )
    connection.commit()


def get_oauth_token(connection: sqlite3.Connection, provider: str) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT provider, access_token, refresh_token, instance_url, scope, issued_at
        FROM oauth_tokens
        WHERE provider = ?
        """,
        (provider,),
    ).fetchone()


def delete_oauth_token(connection: sqlite3.Connection, provider: str) -> None:
    connection.execute("DELETE FROM oauth_tokens WHERE provider = ?", (provider,))
    connection.commit()


def clear_imported_content(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        DELETE FROM chunk_fts;
        DELETE FROM article_fts;
        DELETE FROM chunks;
        DELETE FROM articles;
        DELETE FROM imports;
        """
    )
    connection.commit()
