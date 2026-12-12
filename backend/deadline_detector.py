from backend.gemini_service import client


def detect_deadlines(document_text: str) -> str:
    """Identify important dates and deadlines in a document."""

    if not document_text.strip():
        raise ValueError("Document text cannot be empty.")

    prompt = f"""
    Analyze the following document and identify all important dates
    and deadlines.

    Look for:
    1. Payment due dates
    2. Agreement start and expiry dates
    3. Application submission deadlines
    4. Renewal dates
    5. Appointment dates
    6. Other important dates

    For each date, provide:
    - Date or deadline
    - What it relates to
    - Why it is important

    If no deadlines are found, clearly say so.
    Never invent dates.

    DOCUMENT:
    {document_text}
    """

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )

    return response.text or "No deadlines identified."