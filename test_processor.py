
from backend.document_processor import process_document

results = process_document(
    file_path="sample_documents/rental_agreement.txt",
    target_language="Tamil"
)

print("\nDOCUVISTA AI - COMPLETE DOCUMENT ANALYSIS")
print("=========================================")

print("Processing Status:", results["status"])
print("File Name:", results["file_name"])

for name in ["summary", "translation", "deadlines", "risks", "clauses"]:
    print(f"\n{name.upper()}")
    print(results[name])

print("\nPROCESSING ERRORS")
print(results["errors"])
