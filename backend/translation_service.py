"""Multilingual translation and explanation service for DOCUVISTA AI.

Supports English, Tamil, Hindi, Telugu, Malayalam, Kannada via Gemini Live,
with honest structured offline glossary fallback when GEMINI_API_KEY is unset.
"""

from __future__ import annotations

from typing import Any

from backend.gemini_service import generate_text
from backend.local_analyzer import build_offline_translation, normalize_pages


def translate_document_with_meta(
    pages: list[dict[str, Any]] | str,
    target_language: str = "Tamil",
) -> dict[str, Any]:
    norm_pages = normalize_pages(pages)
    if not norm_pages:
        raise ValueError("Document text cannot be empty.")
    lang = (target_language or "English").strip()
    if lang.lower() == "english":
        text = "\n\n".join(p["text"] for p in norm_pages)
        return {"text": text, "language": "English", "mode": "original"}

    full_text = "\n\n".join(p["text"] for p in norm_pages)
    prompt = f"""
    Translate the following document into natural, easy-to-understand {lang}.
    Rules:
    1. Preserve the exact original meaning.
    2. Preserve all dates, amounts, currency symbols, names, reference numbers, and deadlines verbatim.
    3. Do not invent or add information not present in the document.
    4. Return only the translated document.

    DOCUMENT:
    {full_text[:30000]}
    """
    ai_text = generate_text(prompt, temperature=0.1)
    if ai_text:
        return {"text": ai_text, "language": lang, "mode": "gemini_live"}

    offline_text, mode = build_offline_translation(norm_pages, lang)
    return {"text": offline_text, "language": lang, "mode": mode}


def translate_document(document_text: str, target_language: str) -> str:
    """Backward-compatible helper translating document text into `target_language`."""
    if not document_text or not document_text.strip():
        raise ValueError("Document text cannot be empty.")
    if not target_language or not target_language.strip():
        raise ValueError("Target language is required.")
    return translate_document_with_meta(document_text, target_language)["text"]
