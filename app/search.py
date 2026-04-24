from __future__ import annotations

import re
import sqlite3


ARTICLE_URL_BASE = "https://datasite.lightning.force.com/lightning/articles/Knowledge/"
QUESTION_STOP_WORDS = {
    "a",
    "about",
    "an",
    "and",
    "are",
    "article",
    "articles",
    "as",
    "at",
    "be",
    "can",
    "do",
    "does",
    "for",
    "from",
    "get",
    "give",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "of",
    "on",
    "or",
    "please",
    "show",
    "tell",
    "that",
    "the",
    "there",
    "to",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
}


def build_article_url(url: str | None, url_name: str | None) -> str:
    if url_name and url_name.strip():
        return ARTICLE_URL_BASE + url_name.strip()
    return (url or "").strip()


def _tokenize(raw_query: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9_]+", raw_query.lower())


def _parse_article_terms(raw_query: str) -> list[tuple[str, list[str]]]:
    parts = raw_query.split(",") if "," in raw_query else [raw_query]
    terms = []
    for part in parts:
        value = part.strip()
        tokens = _tokenize(value)
        if tokens:
            terms.append((value, tokens))
    return terms


def _build_match_query(raw_query: str) -> str:
    raw_tokens = _tokenize(raw_query)
    tokens = [token for token in raw_tokens if token not in QUESTION_STOP_WORDS]
    if not tokens:
        tokens = raw_tokens
    if not tokens:
        return ""
    if len(tokens) == 1:
        return f"{tokens[0]}*"
    phrase = '"' + " ".join(tokens) + '"'
    all_terms = " AND ".join(f"{token}*" for token in tokens)
    return f"{phrase} OR ({all_terms})"


def _build_article_search_query(raw_query: str) -> str:
    terms = _parse_article_terms(raw_query)
    if not terms:
        return ""

    clauses = []
    for _, tokens in terms:
        if len(tokens) == 1:
            clauses.append(f"body_text:{tokens[0]}*")
        else:
            clauses.append('body_text:"' + " ".join(tokens) + '"')
    return " OR ".join(clauses)


def _add_article_url(record: dict) -> dict:
    record["article_url"] = build_article_url(record.get("url"), record.get("url_name"))
    return record


def _build_snippet(body_text: str, query: str, tokens: list[str]) -> str:
    normalized_query = " ".join(tokens) if len(tokens) > 1 else query.lower()
    body_lower = body_text.lower()
    match_at = body_lower.find(normalized_query)
    match_length = len(normalized_query)

    if match_at == -1 and len(tokens) == 1:
        match_at = body_lower.find(tokens[0])
        match_length = len(tokens[0])

    if match_at == -1:
        match_at = 0
        match_length = 0

    start = max(match_at - 120, 0)
    end = min(match_at + max(match_length, 1) + 220, len(body_text))
    snippet = body_text[start:end].strip()

    if match_length:
        relative_start = match_at - start
        relative_end = relative_start + match_length
        snippet = (
            snippet[:relative_start]
            + "<mark>"
            + snippet[relative_start:relative_end]
            + "</mark>"
            + snippet[relative_end:]
        )

    if start > 0:
        snippet = "... " + snippet
    if end < len(body_text):
        snippet += " ..."
    return snippet


def _build_snippet_for_terms(body_text: str, terms: list[tuple[str, list[str]]]) -> str:
    body_lower = body_text.lower()
    for query, tokens in terms:
        target = " ".join(tokens) if len(tokens) > 1 else tokens[0]
        if target in body_lower:
            return _build_snippet(body_text, query, tokens)
    return _build_snippet(body_text, terms[0][0], terms[0][1])


def _normalize_limit(limit: int | None) -> int | None:
    if limit is None or limit <= 0:
        return None
    return limit


def _limit_sql(limit: int | None) -> str:
    return "LIMIT ?" if _normalize_limit(limit) is not None else ""


def _limit_params(limit: int | None) -> tuple[int, ...]:
    normalized = _normalize_limit(limit)
    return (normalized,) if normalized is not None else ()


def _apply_limit(results: list[dict], limit: int | None) -> list[dict]:
    normalized = _normalize_limit(limit)
    return results[:normalized] if normalized is not None else results


def _run_body_like_search(
    connection: sqlite3.Connection, terms: list[tuple[str, list[str]]], limit: int | None
) -> list[dict]:
    if not terms:
        return []

    conditions = []
    params = []
    for _, tokens in terms:
        if len(tokens) == 1:
            conditions.append("lower(body_text) LIKE ?")
            params.append(f"%{tokens[0]}%")
        else:
            conditions.append("lower(replace(replace(body_text, char(13), ' '), char(10), ' ')) LIKE ?")
            params.append("%" + " ".join(tokens) + "%")

    rows = connection.execute(
        f"""
        SELECT
            id,
            title,
            url,
            url_name,
            body_text,
            0 AS score
        FROM articles
        WHERE is_latest_version = 1
          AND ({" OR ".join(conditions)})
          {_limit_sql(limit)}
        """,
        (*params, *_limit_params(limit)),
    ).fetchall()

    results = []
    for row in rows:
        record = _add_article_url(dict(row))
        record["snippet"] = _build_snippet_for_terms(record.pop("body_text"), terms)
        results.append(record)
    return results


def search_articles(
    connection: sqlite3.Connection, query: str, limit: int | None = None
) -> list[dict]:
    cleaned = query.strip()
    if not cleaned:
        return []

    results_by_id: dict[int, dict] = {}
    terms = _parse_article_terms(cleaned)

    for record in _run_body_like_search(connection, terms, limit):
        results_by_id[record["id"]] = record

    match_query = _build_article_search_query(cleaned)
    if not match_query and results_by_id:
        return _apply_limit(list(results_by_id.values()), limit)
    if not match_query:
        return []

    fts_rows = connection.execute(
        f"""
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
        {_limit_sql(limit)}
        """,
        (match_query, *_limit_params(limit)),
    ).fetchall()

    for row in fts_rows:
        record = _add_article_url(dict(row))
        results_by_id.setdefault(record["id"], record)

    return _apply_limit(list(results_by_id.values()), limit)


def fetch_relevant_chunks(
    connection: sqlite3.Connection, query: str, limit: int | None = 8
) -> list[dict]:
    match_query = _build_match_query(query)
    if not match_query:
        return []

    rows = connection.execute(
        f"""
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
        {_limit_sql(limit)}
        """,
        (match_query, *_limit_params(limit)),
    ).fetchall()

    return [dict(row) for row in rows]
