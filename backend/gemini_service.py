"""Lazy, fault-tolerant Gemini AI service for DOCUVISTA AI.

Preserves `summarize_document(document_text)` while never crashing on import
when GEMINI_API_KEY is missing. Supports model fallback, structured JSON output,
and Vision OCR for uploaded document images.
"""

from __future__ import annotations

import json
import re
from typing import Any

from config.settings import settings

_client: Any = None
_client_key: str = ""


def get_client() -> Any | None:
    """Lazily initialize the google-genai client when GEMINI_API_KEY is present."""
    global _client, _client_key
    key = settings.gemini_api_key
    if not key:
        return None
    if _client is not None and _client_key == key:
        return _client
    try:
        from google import genai  # type: ignore

        _client = genai.Client(api_key=key)
        _client_key = key
        return _client
    except Exception:
        return None


def is_gemini_available() -> bool:
    return get_client() is not None


def generate_text(prompt: str, *, temperature: float = 0.2) -> str | None:
    """Call Gemini with automatic primary -> fallback model retry. Returns None if unavailable."""
    client = get_client()
    if client is None:
        return None

    models_to_try = [settings.gemini_model]
    if settings.gemini_fallback_model and settings.gemini_fallback_model != settings.gemini_model:
        models_to_try.append(settings.gemini_fallback_model)

    for model in models_to_try:
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config={"temperature": temperature},
            )
            text = (getattr(response, "text", None) or "").strip()
            if text:
                return text
        except Exception:
            continue
    return None


def generate_json(prompt: str, *, temperature: float = 0.1) -> dict[str, Any] | list[Any] | None:
    """Call Gemini expecting JSON output, safely stripping markdown code fences."""
    raw = generate_text(prompt + "\n\nReturn ONLY valid JSON with no markdown fences or extra prose.", temperature=temperature)
    if not raw:
        return None
    cleaned = raw.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.S | re.I)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Attempt to locate the outermost JSON object or array
        m_obj = re.search(r"(\{.*\})", cleaned, flags=re.S)
        if m_obj:
            try:
                return json.loads(m_obj.group(1))
            except json.JSONDecodeError:
                pass
        return None


def extract_text_from_image_bytes(image_bytes: bytes, mime_type: str) -> str | None:
    """Run Gemini Vision OCR on an image if GEMINI_API_KEY is configured."""
    client = get_client()
    if client is None:
        return None
    try:
        from google.genai import types  # type: ignore

        part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
        prompt = (
            "Transcribe ALL readable text from this document image verbatim, preserving layout, "
            "headings, dates, numbers, currency symbols, and paragraph breaks. "
            "Do not invent, summarize, or add text that is not visible in the image. "
            "If no readable text is present, respond with: [NO_READABLE_TEXT]"
        )
        for model in [settings.gemini_model, settings.gemini_fallback_model]:
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=[prompt, part],
                )
                text = (getattr(response, "text", None) or "").strip()
                if text and text != "[NO_READABLE_TEXT]":
                    return text
            except Exception:
                continue
    except Exception:
        return None
    return None


def summarize_document(document_text: str) -> str:
    """Generate a simple summary of a document (Gemini live or grounded local fallback)."""
    if not document_text or not document_text.strip():
        raise ValueError("Document text cannot be empty.")

    prompt = f"""
    Summarize the following document in simple, clear English.

    Include:
    1. Main purpose
    2. Important points
    3. Important dates or deadlines
    4. Important warnings or obligations

    Strict rules:
    - Do not invent information that is not in the document.
    - If a detail is missing, explicitly state that it is not specified.

    DOCUMENT:
    {document_text[:30000]}
    """
    ai_text = generate_text(prompt)
    if ai_text:
        return ai_text

    # Grounded deterministic fallback
    from backend.local_analyzer import build_summary

    summary = build_summary([{"page_number": 1, "text": document_text}])
    lines = [
        f"Overview: {summary['overview']}",
        f"Document Type: {summary['document_type']}",
        "",
        "Key Points:",
    ]
    for pt in summary["key_points"]:
        lines.append(f"- {pt}")
    if summary["warnings"]:
        lines.append("")
        lines.append("Important Warnings:")
        for w in summary["warnings"]:
            lines.append(f"- {w}")
    return "\n".join(lines)
