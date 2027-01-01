"""Decision Assistant — structured evidence-based decision brief generator.

Organizes verified document facts, actions, deadlines, missing information,
and questions to verify without making decisions on behalf of users.
"""

from __future__ import annotations

from typing import Any

from backend.local_analyzer import (
    build_decision_brief,
    build_summary,
    detect_risks,
    extract_clauses,
    extract_entities,
    normalize_pages,
)


def generate_decision_brief(
    pages: list[dict[str, Any]] | str,
    *,
    summary: dict[str, Any] | None = None,
    entities: dict[str, Any] | None = None,
    clauses: list[dict[str, Any]] | None = None,
    risks: list[dict[str, Any]] | None = None,
    user_priority: str = "",
) -> dict[str, Any]:
    norm = normalize_pages(pages)
    if not norm:
        raise ValueError("Document has no readable text for decision support.")
    ent = entities if entities is not None else extract_entities(norm)
    cl = clauses if clauses is not None else extract_clauses(norm)
    rk = risks if risks is not None else detect_risks(norm)
    sm = summary if summary is not None else build_summary(norm)
    return build_decision_brief(norm, sm, ent, cl, rk, user_priority=user_priority)
