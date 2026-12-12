import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise ValueError("Gemini API key not found in .env file")

client = genai.Client(api_key=GEMINI_API_KEY)


def summarize_document(document_text: str) -> str:
    """Generate a simple summary of a document using Gemini."""

    if not document_text.strip():
        raise ValueError("Document text cannot be empty.")

    prompt = f"""
    Summarize the following document in simple English.

    Include:
    1. Main purpose
    2. Important points
    3. Important dates or deadlines
    4. Important warnings

    Do not invent information that is not in the document.

    DOCUMENT:
    {document_text}
    """

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )

    return response.text or "No summary generated."