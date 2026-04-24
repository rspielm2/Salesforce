from __future__ import annotations

import sqlite3

from openai import OpenAI

from .config import Settings
from .search import build_article_url, fetch_relevant_chunks


SYSTEM_PROMPT = """You answer questions about Salesforce article exports.
Use only the supplied article excerpts.
If the context is insufficient, say that clearly.
When possible, cite the article titles you relied on."""


def _build_citations(chunks: list[dict]) -> list[dict]:
    citations = []
    citations_by_article_id = {}
    for chunk in chunks:
        article_id = chunk["article_id"]
        if article_id in citations_by_article_id:
            citations_by_article_id[article_id]["matched_chunks"] += 1
            continue
        citation = {
            "article_id": article_id,
            "title": chunk["title"] or f"Article {article_id}",
            "url": chunk["url"],
            "article_url": build_article_url(chunk["url"], chunk["url_name"]),
            "url_name": chunk["url_name"],
            "matched_chunks": 1,
        }
        citations_by_article_id[article_id] = citation
        citations.append(citation)
    return citations


def _context_chunks(chunks: list[dict], max_chunks: int) -> list[dict]:
    if max_chunks <= 0:
        return chunks
    return chunks[:max_chunks]


def answer_question(
    connection: sqlite3.Connection, settings: Settings, question: str
) -> dict:
    chunks = fetch_relevant_chunks(connection, question, limit=None)
    if not chunks:
        return {
            "answer": "I couldn't find any matching article content for that question.",
            "citations": [],
            "citation_count": 0,
            "matched_chunk_count": 0,
            "context_chunk_count": 0,
            "used_model": False,
        }

    citations = _build_citations(chunks)
    context_chunks = _context_chunks(chunks, settings.max_ask_context_chunks)

    if not settings.openai_api_key:
        lines = []
        for chunk in context_chunks[:3]:
            title = chunk["title"] or f"Article {chunk['article_id']}"
            excerpt = chunk["chunk_text"][:350].strip()
            lines.append(f"- {title}: {excerpt}")
        return {
            "answer": (
                "OpenAI is not configured yet, so here are the most relevant excerpts I found:\n"
                + "\n".join(lines)
            ),
            "citations": citations,
            "citation_count": len(citations),
            "matched_chunk_count": len(chunks),
            "context_chunk_count": len(context_chunks),
            "used_model": False,
        }

    client = OpenAI(api_key=settings.openai_api_key)
    context_blocks = []
    for chunk in context_chunks:
        title = chunk["title"] or f"Article {chunk['article_id']}"
        url = build_article_url(chunk["url"], chunk["url_name"])
        context_blocks.append(
            f"Title: {title}\nURL: {url}\nExcerpt:\n{chunk['chunk_text']}"
        )

    response = client.responses.create(
        model=settings.openai_model,
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Question:\n"
                    f"{question}\n\n"
                    "Relevant article excerpts:\n\n"
                    + "\n\n---\n\n".join(context_blocks)
                ),
            },
        ],
    )

    return {
        "answer": response.output_text,
        "citations": citations,
        "citation_count": len(citations),
        "matched_chunk_count": len(chunks),
        "context_chunk_count": len(context_chunks),
        "used_model": True,
    }
