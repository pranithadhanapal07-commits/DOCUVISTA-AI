from backend.document_extractor import extract_text
from backend.clause_extractor import extract_clauses

# Extract text from the sample PDF
document_text = extract_text("sample_documents/test.pdf")

# Identify important clauses
clauses = extract_clauses(document_text)

print("\nDOCUVISTA AI - IMPORTANT CLAUSES")
print("================================")
print(clauses)