from __future__ import annotations

import sqlite3

from openai import OpenAI

from .config import Settings
from .search import fetch_relevant_chunks


SYSTEM_PROMPT = """You answer questions about Salesforce article exports.
Use only the supplied article excerpts.
If the context is insufficient, say that clearly.
When possible, cite the article titles you relied on."""


def answer_question(
    connection: sqlite3.Connection, settings: Settings, question: str
) -> dict:
    chunks = fetch_relevant_chunks(
        connection, question, limit=settings.max_ask_context_chunks
    )
    if not chunks:
        return {
            "answer": "I couldn't find any matching article content for that question.",
            "citations": [],
            "used_model": False,
        }

    citations = [
        {
            "article_id": chunk["article_id"],
            "title": chunk["title"] or f"Article {chunk['article_id']}",
            "url": chunk["url"],
            "url_name": chunk["url_name"],
            "chunk_index": chunk["chunk_index"],
        }
        for chunk in chunks
    ]

    if not settings.openai_api_key:
        lines = []
        for chunk in chunks[:3]:
            title = chunk["title"] or f"Article {chunk['article_id']}"
            excerpt = chunk["chunk_text"][:350].strip()
            lines.append(f"- {title}: {excerpt}")
        return {
            "answer": (
                "OpenAI is not configured yet, so here are the most relevant excerpts I found:\n"
                + "\n".join(lines)
            ),
            "citations": citations,
            "used_model": False,
        }

    client = OpenAI(api_key=settings.openai_api_key)
    context_blocks = []
    for chunk in chunks:
        title = chunk["title"] or f"Article {chunk['article_id']}"
        context_blocks.append(
            f"Title: {title}\nURL: {chunk['url']}\nExcerpt:\n{chunk['chunk_text']}"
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
        "used_model": True,
    }
