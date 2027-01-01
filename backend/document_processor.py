"""Unified document processing pipeline for DOCUVISTA AI.

Preserves backward-compatible `process_document(file_path, target_language="Tamil")`
and exposes `analyze_document_pages(...)` returning full structured intelligence
for both the Starlette web app and Streamlit workspace.
"""

from __future__ import annotations

from typing import Any, Callable

from backend.clause_extractor import extract_clauses, extract_clauses_structured
from backend.deadline_detector import detect_deadlines, detect_deadlines_structured
from backend.decision_engine import generate_decision_brief
from backend.document_extractor import extract_document
from backend.gemini_service import generate_text, is_gemini_available, summarize_document
from backend.local_analyzer import (
    build_checklist,
    build_simple_explanations,
    build_summary,
    classify_document,
    extract_entities,
    normalize_pages,
)
from backend.risk_detector import detect_risks, detect_risks_structured
from backend.ruletrace_engine import extract_ruletrace
from backend.translation_service import translate_document_with_meta


def analyze_document_pages(
    pages: list[dict[str, Any]] | str,
    *,
    target_language: str = "English",
    on_progress: Callable[[str, int], None] | None = None,
) -> dict[str, Any]:
    """Run the full structured intelligence pipeline on page-aware document text."""

    def tick(stage: str, pct: int) -> None:
        if on_progress:
            try:
                on_progress(stage, pct)
            except Exception:
                pass

    norm_pages = normalize_pages(pages)
    if not norm_pages:
        raise ValueError("Document contains no readable text.")
    full_text = "\n\n".join(p["text"] for p in norm_pages)
    errors: list[dict[str, str]] = []
    engine_used = "gemini_live" if is_gemini_available() else "local_evidence_engine"

    tick("Classifying document & extracting entities", 15)
    category, cat_conf = classify_document(full_text)
    entities = extract_entities(norm_pages)

    tick("Extracting clauses & plain-language explanations", 32)
    clauses = extract_clauses_structured(norm_pages)
    simple_explanations = build_simple_explanations(norm_pages, clauses)

    tick("Detecting dates & deadlines", 48)
    deadlines = detect_deadlines_structured(norm_pages)

    tick("Running Risk Inspector & contradiction checks", 62)
    risks = detect_risks_structured(norm_pages)

    tick("Building executive summary & checklist", 74)
    summary = build_summary(norm_pages, doc_cat=category)
    summary["category_confidence"] = cat_conf
    if is_gemini_available():
        ai_overview = generate_text(
            f"Write a crisp 2-3 sentence executive summary in simple English strictly based on this document. "
            f"Do not invent facts.\n\nDOCUMENT:\n{full_text[:25000]}"
        )
        if ai_overview:
            summary["ai_overview"] = ai_overview

    tick("Generating RuleTrace evidence graph", 84)
    ruletrace = extract_ruletrace(norm_pages, entities=entities, clauses=clauses, risks=risks)
    decision = generate_decision_brief(norm_pages, summary=summary, entities=entities, clauses=clauses, risks=risks)
    checklist = build_checklist(entities, clauses, risks)

    tick(f"Preparing {target_language} explanation", 93)
    translation_text = ""
    translation_mode = "original"
    try:
        tr = translate_document_with_meta(norm_pages, target_language)
        translation_text = tr["text"]
        translation_mode = tr["mode"]
    except Exception as exc:
        errors.append({"module": "translation", "error": str(exc)})

    tick("Complete", 100)
    return {
        "category": category,
        "target_language": target_language,
        "engine_used": engine_used,
        "summary": summary,
        "entities": entities,
        "simple_explanations": simple_explanations,
        "clauses": clauses,
        "deadlines": deadlines,
        "risks": risks,
        "ruletrace": ruletrace,
        "decision": decision,
        "checklist": checklist,
        "translation": translation_text,
        "translation_mode": translation_mode,
        "errors": errors,
        "status": "completed_with_errors" if errors else "completed",
    }


def process_document(file_path: str, target_language: str = "Tamil") -> dict[str, Any]:
    """Backward-compatible full pipeline returning text modules plus structured data."""
    extracted = extract_document(file_path)
    document_text = extracted["full_text"]
    structured = analyze_document_pages(extracted["pages"], target_language=target_language)

    text_modules = {
        "summary": lambda: summarize_document(document_text),
        "translation": lambda: structured["translation"],
        "deadlines": lambda: detect_deadlines(document_text),
        "risks": lambda: detect_risks(document_text),
        "clauses": lambda: extract_clauses(document_text),
    }

    results: dict[str, Any] = {
        "file_name": extracted["file_name"],
        "extracted_text": document_text,
        "pages": extracted["pages"],
        "page_count": extracted["page_count"],
        "word_count": extracted["word_count"],
        "category": structured["category"],
        "engine_used": structured["engine_used"],
        "structured": structured,
        "status": structured["status"],
        "errors": list(structured["errors"]),
    }

    for name, fn in text_modules.items():
        try:
            results[name] = fn()
        except Exception as error:
            results[name] = None
            results["errors"].append({"module": name, "error": str(error)})

    if results["errors"]:
        results["status"] = "completed_with_errors"

    return results
