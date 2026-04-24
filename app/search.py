from __future__ import annotations

import re
import sqlite3


def _build_match_query(raw_query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9_]+", raw_query.lower())
    if not tokens:
        return ""
    return " OR ".join(f'"{token}"' for token in tokens)


def search_articles(
    connection: sqlite3.Connection, query: str, limit: int = 10
) -> list[dict]:
    cleaned = query.strip()
    if not cleaned:
        return []

    results_by_id: dict[int, dict] = {}

    like_rows = connection.execute(
        """
        SELECT
            id,
            title,
            url,
            url_name,
            substr(body_text, 1, 320) AS snippet,
            0 AS score
        FROM articles
        WHERE is_latest_version = 1
          AND (
              lower(body_text) LIKE '%' || lower(?) || '%'
              OR lower(title) LIKE '%' || lower(?) || '%'
              OR lower(summary) LIKE '%' || lower(?) || '%'
              OR lower(keywords) LIKE '%' || lower(?) || '%'
          )
        LIMIT ?
        """,
        (cleaned, cleaned, cleaned, cleaned, limit),
    ).fetchall()

    for row in like_rows:
        record = dict(row)
        record["snippet"] = f"... {record['snippet']} ..."
        results_by_id[record["id"]] = record

    match_query = _build_match_query(cleaned)
    if not match_query and results_by_id:
        return list(results_by_id.values())[:limit]
    if not match_query:
        return []

    fts_rows = connection.execute(
        """
        SELECT
            a.id,
            a.title,
            a.url,
            a.url_name,
            snippet(article_fts, 2, '<mark>', '</mark>', ' ... ', 20) AS snippet,
            bm25(article_fts) AS score
        FROM article_fts
        JOIN articles a ON a.id = article_fts.article_id
        WHERE article_fts MATCH ?
          AND a.is_latest_version = 1
        ORDER BY score
        LIMIT ?
        """,
        (match_query, limit),
    ).fetchall()

    for row in fts_rows:
        record = dict(row)
        results_by_id.setdefault(record["id"], record)

    return list(results_by_id.values())[:limit]


def fetch_relevant_chunks(
    connection: sqlite3.Connection, query: str, limit: int = 8
) -> list[dict]:
    match_query = _build_match_query(query)
    if not match_query:
        return []

    rows = connection.execute(
        """
        SELECT
            c.id AS chunk_id,
            c.article_id,
            a.title,
            a.url,
            a.url_name,
            c.chunk_index,
            c.chunk_text,
            bm25(chunk_fts) AS score
        FROM chunk_fts
        JOIN chunks c ON c.id = chunk_fts.chunk_id
        JOIN articles a ON a.id = c.article_id
        WHERE chunk_fts MATCH ?
          AND a.is_latest_version = 1
        ORDER BY score
        LIMIT ?
        """,
        (match_query, limit),
    ).fetchall()

    return [dict(row) for row in rows]
