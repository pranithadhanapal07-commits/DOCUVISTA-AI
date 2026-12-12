from backend.gemini_service import client


def detect_risks(document_text: str) -> str:
    """Identify potentially risky clauses without inventing details."""

    if not document_text.strip():
        raise ValueError("Document text cannot be empty.")

    prompt = f"""
    Carefully analyze the following document for potentially risky clauses.

    Check for:
    1. Late payment penalties
    2. Non-refundable payments
    3. Strict cancellation conditions
    4. Automatic renewals
    5. Termination conditions
    6. Hidden fees or additional charges
    7. Unusual obligations or restrictions
    8. Contradictory clauses

    For each identified risk, provide:

    - Risk category
    - Risk level: HIGH, MEDIUM, or LOW
    - Exact wording from the document
    - Explicit facts stated in the document
    - Potential concerns or interpretations
    - Information missing from the document
    - Suggested question the reader should ask

    IMPORTANT RULES:

    1. Never invent clauses, dates, amounts or conditions.
    2. Quote only wording that actually appears in the document.
    3. Clearly distinguish facts from interpretations.
    4. Do not assume a penalty applies to situations
       that are not explicitly described.
    5. Identify contradictions between different clauses.
    6. Do not describe something as illegal without sufficient
       legal information.
    7. If no risks are identified, clearly state that.
    8. This is informational analysis, not legal advice.

    DOCUMENT:
    {document_text}
    """

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )

    return response.text or "No risk analysis generated."