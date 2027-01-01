"""Risk detection service for DOCUVISTA AI.

Preserves `detect_risks(document_text) -> str` and provides structured
`detect_risks_structured(pages) -> list[dict]` with cross-clause contradiction checks.
"""

from __future__ import annotations

from typing import Any

from backend.gemini_service import generate_text
from backend.local_analyzer import detect_risks as _local_detect_risks, normalize_pages


def detect_risks_structured(pages: list[dict[str, Any]] | str) -> list[dict[str, Any]]:
    return _local_detect_risks(normalize_pages(pages))


def detect_risks(document_text: str) -> str:
    """Identify potentially risky clauses without inventing details."""
    if not document_text or not document_text.strip():
        raise ValueError("Document text cannot be empty.")

    prompt = f"""
    Carefully analyze the following document for potentially risky clauses.
    Check for late payment penalties, non-refundable payments, strict cancellation,
    automatic renewals, unilateral termination, hidden fees, unusual obligations,
    missing information, and contradictory clauses.
    For each item provide: category, level (HIGH/MEDIUM/LOW), exact quote, facts,
    potential concerns, missing info, and suggested question.
    Never invent clauses or present flags as definitive legal conclusions.

    DOCUMENT:
    {document_text[:30000]}
    """
    ai_text = generate_text(prompt)
    if ai_text:
        return ai_text

    risks = detect_risks_structured(document_text)
    if not risks:
        return "No notable risk flags were detected. Informational analysis only, not legal advice."

    blocks = ["NOTE: Automated informational analysis — not a legal conclusion."]
    for r in risks:
        blocks.append(
            f"[{r['severity']}] {r['category']} (Page {r['page_number']})\n"
            f"Source: {r['source_quote']}\n"
            f"Why flagged: {r['why_flagged']}\n"
            f"Missing info: {r['missing_info']}\n"
            f"Suggested question: {r['suggested_question']}"
        )
    return "\n\n".join(blocks)
