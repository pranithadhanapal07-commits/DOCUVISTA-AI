"""Side-by-side Document Comparison engine for DOCUVISTA AI."""

from __future__ import annotations

from typing import Any

from backend.local_analyzer import compare_documents_local, normalize_pages


def compare_documents(
    pages_a: list[dict[str, Any]] | str,
    name_a: str,
    pages_b: list[dict[str, Any]] | str,
    name_b: str,
) -> dict[str, Any]:
    return compare_documents_local(
        normalize_pages(pages_a),
        name_a or "Document A",
        normalize_pages(pages_b),
        name_b or "Document B",
    )
