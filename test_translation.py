from backend.document_extractor import extract_text
from backend.translation_service import translate_document

# Extract text from sample PDF
document_text = extract_text("sample_documents/test.pdf")

# Translate into Tamil
translated_text = translate_document(document_text, "Tamil")

print("\nDOCUVISTA AI - TAMIL TRANSLATION")
print("================================")
print(translated_text)