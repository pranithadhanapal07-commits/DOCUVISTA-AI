
from pathlib import Path
from pypdf import PdfReader
from docx import Document


SUPPORTED_FORMATS = {".pdf", ".docx", ".txt"}


def extract_text(file_path: str) -> str:
    """Extract and validate text from PDF, DOCX, or TXT files."""

    if not file_path or not str(file_path).strip():
        raise ValueError("Please provide a document file.")

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    if not path.is_file():
        raise ValueError("The provided path is not a file.")

    extension = path.suffix.lower()

    if extension not in SUPPORTED_FORMATS:
        raise ValueError(
            "Unsupported file format. Please upload PDF, DOCX, or TXT."
        )

    try:
        if extension == ".pdf":
            reader = PdfReader(str(path))

            if reader.is_encrypted:
                raise ValueError("Password-protected PDFs are not supported.")

            text = "\n".join(
                page.extract_text() or ""
                for page in reader.pages
            )

        elif extension == ".docx":
            document = Document(str(path))

            text = "\n".join(
                paragraph.text
                for paragraph in document.paragraphs
            )

        else:
            text = path.read_text(encoding="utf-8")

    except ValueError:
        raise
    except Exception as error:
        raise ValueError(
            f"Could not read the document: {error}"
        ) from error

    if not text.strip():
        raise ValueError(
            "No readable text found. The document may be empty "
            "or contain scanned images."
        )

    return text.strip()
