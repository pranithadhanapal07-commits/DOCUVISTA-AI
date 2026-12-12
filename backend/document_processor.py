
from backend.document_extractor import extract_text
from backend.gemini_service import summarize_document
from backend.translation_service import translate_document
from backend.deadline_detector import detect_deadlines
from backend.risk_detector import detect_risks
from backend.clause_extractor import extract_clauses


def process_document(file_path: str, target_language: str = "Tamil") -> dict:
    """Extract and analyze a document using all AI modules."""

    document_text = extract_text(file_path)

    analysis_functions = {
        "summary": lambda: summarize_document(document_text),
        "translation": lambda: translate_document(document_text, target_language),
        "deadlines": lambda: detect_deadlines(document_text),
        "risks": lambda: detect_risks(document_text),
        "clauses": lambda: extract_clauses(document_text),
    }

    results = {
        "file_name": file_path.split("/")[-1].split("\\")[-1],
        "extracted_text": document_text,
        "status": "completed",
        "errors": [],
    }

    for name, function in analysis_functions.items():
        try:
            results[name] = function()
        except Exception as error:
            results[name] = None
            results["errors"].append({
                "module": name,
                "error": str(error),
            })

    if results["errors"]:
        results["status"] = "completed_with_errors"

    return results
