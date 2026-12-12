from backend.document_extractor import extract_text
from backend.gemini_service import summarize_document

# Extract text from the sample PDF
document_text = extract_text("sample_documents/test.pdf")

# Generate an AI summary
summary = summarize_document(document_text)

print("\nDOCUVISTA AI SUMMARY")
print("====================")
print(summary)
