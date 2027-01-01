"""Clause extraction service for DOCUVISTA AI.

Preserves `extract_clauses(document_text) -> str` and provides structured
`extract_clauses_structured(pages) -> list[dict]`.
"""

from __future__ import annotations

from typing import Any

from backend.gemini_service import generate_text
from backend.local_analyzer import extract_clauses as _local_extract_clauses, normalize_pages


def extract_clauses_structured(pages: list[dict[str, Any]] | str) -> list[dict[str, Any]]:
    return _local_extract_clauses(normalize_pages(pages))


def extract_clauses(document_text: str) -> str:
    """Identify important clauses in a document (Gemini live or grounded local fallback)."""
    if not document_text or not document_text.strip():
        raise ValueError("Document text cannot be empty.")

    prompt = f"""
    Analyze the following document and extract its important clauses.

    Identify:
    1. Payment terms
    2. Cancellation policy
    3. Refund policy
    4. Responsibilities of both parties
    5. Termination conditions
    6. Renewal conditions
    7. Important restrictions and obligations

    For each clause, provide:
    - Clause category
    - Exact wording from the document
    - Simple English explanation

    Important:
    - Only extract clauses actually present in the document.
    - Do not invent missing information.
    - If a category is not mentioned, clearly state that.

    DOCUMENT:
    {document_text[:30000]}
    """
    ai_text = generate_text(prompt)
    if ai_text:
        return ai_text

    clauses = extract_clauses_structured(document_text)
    if not clauses:
        return "No standard clauses were identified in the provided text."

    blocks = []
    for cl in clauses:
        blocks.append(
            f"[{cl['category']}] (Page {cl['page_number']})\n"
            f"Exact wording: \"{cl['exact_wording']}\"\n"
            f"Simple explanation: {cl['simple_explanation']}"
        )
    return "\n\n".join(blocks)
