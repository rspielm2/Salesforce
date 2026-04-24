from __future__ import annotations

import csv
import html
import io
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .db import clear_imported_content


BODY_CANDIDATES = ("body__c", "body")
TITLE_CANDIDATES = ("title__c", "title", "name")
URL_CANDIDATES = ("url", "articleurl", "knowledgearticleurl")
URL_NAME_CANDIDATES = ("urlname", "url_name")
ROW_ID_CANDIDATES = ("id", "knowledgearticleid", "articleid")
ARTICLE_KEY_CANDIDATES = ("knowledgearticleid", "article_number", "articlenumber")
ARTICLE_NUMBER_CANDIDATES = ("articlenumber", "article_number")
SUMMARY_CANDIDATES = ("summary",)
KEYWORDS_CANDIDATES = ("keyword__c", "keywords", "keyword")
PUBLISH_STATUS_CANDIDATES = ("publishstatus",)
VALIDATION_STATUS_CANDIDATES = ("validationstatus",)
IS_LATEST_VERSION_CANDIDATES = ("islatestversion",)
CREATED_AT_CANDIDATES = ("createddate", "created_at")
UPDATED_AT_CANDIDATES = ("lastmodifieddate", "updated_at", "lastpublisheddate")


@dataclass
class ImportResult:
    source_name: str
    imported_at: str
    row_count: int


def _normalize(field_name: str) -> str:
    return field_name.strip().lower().replace(" ", "").replace("-", "").replace(".", "")


def _pick_field(fieldnames: Iterable[str], candidates: tuple[str, ...]) -> str | None:
    normalized = {_normalize(name): name for name in fieldnames if name}
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    return None


def _chunk_text(text: str, chunk_size: int = 1200, overlap: int = 200) -> list[str]:
    compact = " ".join(text.split())
    if not compact:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(compact):
        end = min(len(compact), start + chunk_size)
        chunks.append(compact[start:end])
        if end >= len(compact):
            break
        start = max(end - overlap, start + 1)
    return chunks


def _html_to_text(value: str) -> str:
    text = html.unescape(value or "")
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p>|</h\d>|</li>|</div>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _as_bool(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def import_csv_bytes(
    connection: sqlite3.Connection, file_bytes: bytes, source_name: str
) -> ImportResult:
    text = file_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))

    if not reader.fieldnames:
        raise ValueError("CSV file has no header row.")

    body_field = _pick_field(reader.fieldnames, BODY_CANDIDATES)
    if not body_field:
        raise ValueError("CSV file must include a body__c column.")

    title_field = _pick_field(reader.fieldnames, TITLE_CANDIDATES)
    url_field = _pick_field(reader.fieldnames, URL_CANDIDATES)
    url_name_field = _pick_field(reader.fieldnames, URL_NAME_CANDIDATES)
    row_id_field = _pick_field(reader.fieldnames, ROW_ID_CANDIDATES)
    article_key_field = _pick_field(reader.fieldnames, ARTICLE_KEY_CANDIDATES)
    article_number_field = _pick_field(reader.fieldnames, ARTICLE_NUMBER_CANDIDATES)
    summary_field = _pick_field(reader.fieldnames, SUMMARY_CANDIDATES)
    keywords_field = _pick_field(reader.fieldnames, KEYWORDS_CANDIDATES)
    publish_status_field = _pick_field(reader.fieldnames, PUBLISH_STATUS_CANDIDATES)
    validation_status_field = _pick_field(reader.fieldnames, VALIDATION_STATUS_CANDIDATES)
    is_latest_version_field = _pick_field(reader.fieldnames, IS_LATEST_VERSION_CANDIDATES)
    created_at_field = _pick_field(reader.fieldnames, CREATED_AT_CANDIDATES)
    updated_at_field = _pick_field(reader.fieldnames, UPDATED_AT_CANDIDATES)

    imported_at = datetime.now(timezone.utc).isoformat()
    clear_imported_content(connection)

    rows = list(reader)
    cursor = connection.cursor()
    cursor.execute(
        """
        INSERT INTO imports (source_name, imported_at, row_count)
        VALUES (?, ?, ?)
        """,
        (source_name, imported_at, len(rows)),
    )
    import_id = cursor.lastrowid

    inserted_rows = 0
    for row in rows:
        body_html = (row.get(body_field) or "").strip()
        body_text = _html_to_text(body_html)
        if not body_text:
            continue

        title = (row.get(title_field) or "").strip() if title_field else ""
        summary = (row.get(summary_field) or "").strip() if summary_field else ""
        keywords = (row.get(keywords_field) or "").strip() if keywords_field else ""
        is_latest_version = (
            _as_bool(row.get(is_latest_version_field))
            if is_latest_version_field
            else True
        )
        cursor.execute(
            """
            INSERT INTO articles (
                import_id,
                source_row_id,
                article_key,
                article_number,
                title,
                url,
                url_name,
                body_html,
                body_text,
                summary,
                keywords,
                publish_status,
                validation_status,
                is_latest_version,
                created_at,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                import_id,
                (row.get(row_id_field) or "").strip() if row_id_field else "",
                (row.get(article_key_field) or "").strip() if article_key_field else "",
                (row.get(article_number_field) or "").strip() if article_number_field else "",
                title,
                (row.get(url_field) or "").strip() if url_field else "",
                (row.get(url_name_field) or "").strip() if url_name_field else "",
                body_html,
                body_text,
                summary,
                keywords,
                (row.get(publish_status_field) or "").strip() if publish_status_field else "",
                (row.get(validation_status_field) or "").strip() if validation_status_field else "",
                int(is_latest_version),
                (row.get(created_at_field) or "").strip() if created_at_field else "",
                (row.get(updated_at_field) or "").strip() if updated_at_field else "",
            ),
        )
        article_id = cursor.lastrowid
        cursor.execute(
            """
            INSERT INTO article_fts (article_id, title, body_text, summary, keywords)
            VALUES (?, ?, ?, ?, ?)
            """,
            (article_id, title, body_text, summary, keywords),
        )

        for index, chunk in enumerate(_chunk_text(body_text)):
            cursor.execute(
                """
                INSERT INTO chunks (article_id, chunk_index, chunk_text)
                VALUES (?, ?, ?)
                """,
                (article_id, index, chunk),
            )
            chunk_id = cursor.lastrowid
            cursor.execute(
                """
                INSERT INTO chunk_fts (chunk_id, article_id, title, chunk_text)
                VALUES (?, ?, ?, ?)
                """,
                (chunk_id, article_id, title, chunk),
            )

        inserted_rows += 1

    connection.commit()
    return ImportResult(
        source_name=source_name,
        imported_at=imported_at,
        row_count=inserted_rows,
    )


def import_csv_file(connection: sqlite3.Connection, file_path: Path) -> ImportResult:
    return import_csv_bytes(connection, file_path.read_bytes(), file_path.name)
