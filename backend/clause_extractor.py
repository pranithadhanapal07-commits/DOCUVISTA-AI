from backend.gemini_service import client


def extract_clauses(document_text: str) -> str:
    """Identify important clauses in a document using Gemini."""

    if not document_text.strip():
        raise ValueError("Document text cannot be empty.")

    prompt = f"""
    Analyze the following document and extract its important clauses.

    Identify:
    1. Payment terms
    2. Cancellation policy
    3. Refund policy
    4. Responsibilities of both parties
    5. Termination conditions
    6. Renewal conditions
    7. Important restrictions and obligations

    For each clause, provide:
    - Clause category
    - Exact wording from the document
    - Simple English explanation

    Important:
    - Only extract clauses actually present in the document.
    - Do not invent missing information.
    - If a category is not mentioned, clearly state that.
    - Keep the explanation easy to understand.

    DOCUMENT:
    {document_text}
    """

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )

    return response.text or "No important clauses identified."