"""Deadline detection service for DOCUVISTA AI.

Preserves `detect_deadlines(document_text) -> str` and provides structured
`detect_deadlines_structured(pages) -> list[dict]`.
"""

from __future__ import annotations

from typing import Any

from backend.gemini_service import generate_text
from backend.local_analyzer import extract_deadlines as _local_extract_deadlines, normalize_pages


def detect_deadlines_structured(pages: list[dict[str, Any]] | str) -> list[dict[str, Any]]:
    return _local_extract_deadlines(normalize_pages(pages))


def detect_deadlines(document_text: str) -> str:
    """Identify important dates and deadlines in a document."""
    if not document_text or not document_text.strip():
        raise ValueError("Document text cannot be empty.")

    prompt = f"""
    Analyze the following document and identify all important dates and deadlines.
    Look for payment due dates, start/expiry dates, submission deadlines, renewal dates,
    appointment dates, and notice windows.
    For each item, provide date/deadline, what it relates to, and why it is important.
    Never invent dates. If none are found, state that clearly.

    DOCUMENT:
    {document_text[:30000]}
    """
    ai_text = generate_text(prompt)
    if ai_text:
        return ai_text

    deadlines = detect_deadlines_structured(document_text)
    if not deadlines:
        return "No dates or deadlines were identified in the document."

    return "\n\n".join(
        f"- {d['date_text']} ({d['label']}, Page {d['page_number']})\n"
        f"  Context: {d['context']}\n"
        f"  Why it matters: {d['why_important']}"
        for d in deadlines
    )
