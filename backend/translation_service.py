from backend.gemini_service import client


def translate_document(document_text: str, target_language: str) -> str:
    """Translate document text into the requested language using Gemini."""

    if not document_text.strip():
        raise ValueError("Document text cannot be empty.")

    if not target_language.strip():
        raise ValueError("Target language is required.")

    prompt = f"""
    Translate the following document into {target_language}.

    Instructions:
    1. Preserve the original meaning.
    2. Use natural and understandable language.
    3. Preserve important dates, amounts, names and deadlines.
    4. Do not add information that is not in the original document.
    5. Return only the translated document.

    DOCUMENT:
    {document_text}
    """

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )

    return response.text or "Translation could not be generated."