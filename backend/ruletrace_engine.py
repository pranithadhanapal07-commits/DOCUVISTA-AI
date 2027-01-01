"""RuleTrace — Verifiable, page-exact evidence extraction engine."""

from __future__ import annotations

from typing import Any

from backend.local_analyzer import (
    build_ruletrace as _local_build_ruletrace,
    detect_risks,
    extract_clauses,
    extract_entities,
    normalize_pages,
)


def extract_ruletrace(
    pages: list[dict[str, Any]] | str,
    entities: dict[str, Any] | None = None,
    clauses: list[dict[str, Any]] | None = None,
    risks: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    norm = normalize_pages(pages)
    if not norm:
        return []
    ent = entities if entities is not None else extract_entities(norm)
    cl = clauses if clauses is not None else extract_clauses(norm)
    rk = risks if risks is not None else detect_risks(norm)
    return _local_build_ruletrace(norm, ent, cl, rk)
