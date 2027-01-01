"""Grounded AI Document Chat service for DOCUVISTA AI.

Prioritizes the uploaded document strictly. Returns verbatim source citations
with exact page numbers, suggested follow-ups, and explicitly abstains when
an answer cannot be verified in the document.
"""

from __future__ import annotations

from typing import Any

from backend.gemini_service import generate_json
from backend.local_analyzer import (
    answer_question_local,
    find_quote_location,
    normalize_pages,
    suggest_questions,
)


def answer_document_question(
    pages: list[dict[str, Any]] | str,
    question: str,
    *,
    doc_name: str = "document",
    history: list[dict[str, Any]] | None = None,
    language: str = "English",
) -> dict[str, Any]:
    norm_pages = normalize_pages(pages)
    if not norm_pages:
        return {
            "answer": "This document contains no readable text to query.",
            "citations": [],
            "follow_ups": [],
            "grounded": False,
            "engine": "local_evidence_engine",
        }

    # Attempt Gemini Live grounded RAG response first when configured
    context_blocks = "\n\n".join(f"[PAGE {p['page_number']}]\n{p['text']}" for p in norm_pages)[:26000]
    recent_turns = ""
    if history:
        turns = history[-6:]
        recent_turns = "\n".join(f"{t['role'].upper()}: {t['content'][:400]}" for t in turns)

    prompt = f"""
    You are DOCUVISTA AI, a careful evidence-based document assistant.
    Answer the user's question in {language} using ONLY the uploaded document below.

    STRICT RULES:
    1. If the document does NOT contain the answer, set "grounded": false and explicitly state:
       "I could not find this information in the uploaded document."
    2. Never invent dates, amounts, clauses, page numbers, or legal conclusions.
    3. Every citation quote must appear verbatim inside the referenced page.

    RECENT CHAT HISTORY:
    {recent_turns or '(none)'}

    DOCUMENT ({doc_name}):
    {context_blocks}

    USER QUESTION:
    {question}

    Return JSON with schema:
    {{
      "answer": "clear concise answer",
      "grounded": true,
      "citations": [{{"page_number": 1, "quote": "exact verbatim quote"}}],
      "follow_ups": ["suggested question 1", "suggested question 2"]
    }}
    """
    ai_json = generate_json(prompt, temperature=0.1)
    if isinstance(ai_json, dict) and ai_json.get("answer"):
        verified_cites = []
        for c in ai_json.get("citations", []) if isinstance(ai_json.get("citations"), list) else []:
            q = str(c.get("quote", "")).strip()
            if not q:
                continue
            pno, _, _ = find_quote_location(norm_pages, q)
            verified_cites.append({"page_number": pno, "quote": q[:280]})
        follow_ups = [str(f) for f in ai_json.get("follow_ups", [])[:4]] if isinstance(ai_json.get("follow_ups"), list) else []
        return {
            "answer": str(ai_json["answer"]).strip(),
            "citations": verified_cites,
            "follow_ups": follow_ups or suggest_questions(norm_pages, exclude_question=question),
            "grounded": bool(ai_json.get("grounded", True)),
            "engine": "gemini_live",
        }

    # Deterministic grounded fallback
    local_res = answer_question_local(norm_pages, question, doc_name=doc_name)
    local_res["engine"] = "local_evidence_engine"
    return local_res
