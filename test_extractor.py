from backend.document_extractor import extract_text

file_path = "sample_documents/test.pdf"

try:
    text = extract_text(file_path)
    print("PDF EXTRACTION SUCCESSFUL!")
    print("--------------------------")
    print(text)

except Exception as error:
    print("ERROR:", error)