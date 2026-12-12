from backend.document_extractor import extract_text
from backend.risk_detector import detect_risks

# Extract the actual rental agreement
document_text = extract_text("sample_documents/rental_agreement.txt")

# Analyze risks
result = detect_risks(document_text)

print("\nDOCUVISTA AI - RISK ANALYSIS")
print("============================")
print(result)