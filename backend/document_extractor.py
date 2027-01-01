"""Page-aware document text extraction for DOCUVISTA AI.

Supports:
- PDF (.pdf): uses `pypdf` when installed, with a pure-Python fallback supporting
  ASCII85Decode, FlateDecode, ASCIIHexDecode, and uncompressed text streams.
- DOCX (.docx): uses `python-docx` (paragraphs + tables) when installed, with a
  pure-Python zipfile + XML fallback.
- Text (.txt, .md, .csv): UTF-8, UTF-8-SIG, UTF-16, and Latin-1 encoding fallback.
- Images (.png, .jpg, .jpeg, .webp): Gemini Vision OCR when configured, or local
  Tesseract OCR if installed. Clearly reports limitations without fabricating text.

Preserves backward-compatible `extract_text(file_path) -> str`.
"""

from __future__ import annotations

import base64
import hashlib
import mimetypes
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path
from typing import Any

from config.settings import settings

SUPPORTED_FORMATS = settings.SUPPORTED_EXTENSIONS

_MIME_MAP = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _decode_pdf_literal(raw: bytes) -> str:
    """Decode PDF literal string escapes inside parentheses."""
    out = bytearray()
    i = 0
    n = len(raw)
    escapes = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
    while i < n:
        ch = raw[i]
        if ch == 92 and i + 1 < n:  # backslash
            nxt = raw[i + 1]
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
            elif 48 <= nxt <= 55:  # octal
                oct_digits = raw[i + 1 : i + 4]
                m = re.match(rb"[0-7]{1,3}", oct_digits)
                if m:
                    out.append(int(m.group(0), 8) & 0xFF)
                    i += 1 + len(m.group(0))
                else:
                    i += 2
            elif nxt in (10, 13):
                i += 2
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1
    try:
        if out.startswith(b"\xfe\xff"):
            return out[2:].decode("utf-16-be", errors="replace")
        return out.decode("latin1", errors="replace")
    except Exception:
        return out.decode("latin1", errors="replace")


def _extract_pdf_stream_text(decoded_stream: bytes) -> str:
    """Extract text operators (Tj, TJ, ', \") from a decoded PDF content stream."""
    chunks: list[str] = []
    # Walk text objects BT ... ET to insert spacing cleanly
    for block in re.finditer(rb"BT(.*?)ET", decoded_stream, flags=re.S):
        body = block.group(1)
        block_parts: list[str] = []
        # Match TJ arrays or Tj / ' literal strings
        i = 0
        while i < len(body):
            c = body[i : i + 1]
            if c == b"(":
                # Read balanced parentheses
                depth = 1
                j = i + 1
                while j < len(body) and depth > 0:
                    if body[j] == 92:  # escape
                        j += 2
                        continue
                    if body[j] == 40:
                        depth += 1
                    elif body[j] == 41:
                        depth -= 1
                    j += 1
                lit = _decode_pdf_literal(body[i + 1 : j - 1])
                tail = body[j : j + 16].lstrip()
                if tail.startswith((b"Tj", b"'", b'"')):
                    block_parts.append(lit)
                    if tail.startswith((b"'", b'"')):
                        block_parts.append("\n")
                else:
                    block_parts.append(lit)
                i = j
            elif c == b"[":
                # TJ array
                j = body.find(b"]", i + 1)
                if j == -1:
                    break
                arr = body[i + 1 : j]
                tail = body[j + 1 : j + 12].lstrip()
                if tail.startswith(b"TJ"):
                    parts: list[str] = []
                    for tok in re.finditer(rb"\((?:\\.|[^\\()])*\)|-?\d+(?:\.\d+)?", arr):
                        t = tok.group(0)
                        if t.startswith(b"("):
                            parts.append(_decode_pdf_literal(t[1:-1]))
                        else:
                            try:
                                if float(t) < -180:
                                    parts.append(" ")
                            except ValueError:
                                pass
                    block_parts.append("".join(parts))
                i = j + 1
            elif body[i : i + 2] == b"T*" or body[i : i + 2] == b"Td" or body[i : i + 2] == b"TD":
                if block_parts and not block_parts[-1].endswith("\n"):
                    block_parts.append("\n")
                i += 2
            else:
                i += 1
        line = "".join(block_parts).strip()
        if line:
            chunks.append(line)
    return "\n".join(chunks)


def _decode_pdf_filters(stream_bytes: bytes, header_bytes: bytes) -> bytes:
    data = stream_bytes.strip(b"\r\n")
    filters = re.findall(rb"/(ASCII85Decode|A85|FlateDecode|Fl|ASCIIHexDecode|AHx)", header_bytes)
    for flt in filters:
        try:
            if flt in (b"ASCII85Decode", b"A85"):
                clean = data.strip()
                if not clean.startswith(b"<~"):
                    clean = b"<~" + clean
                if not clean.endswith(b"~>"):
                    clean = clean + b"~>"
                data = base64.a85decode(clean, adobe=True)
            elif flt in (b"FlateDecode", b"Fl"):
                data = zlib.decompress(data)
            elif flt in (b"ASCIIHexDecode", b"AHx"):
                clean = re.sub(rb"[^0-9A-Fa-f]", b"", data.split(b">")[0])
                if len(clean) % 2 == 1:
                    clean += b"0"
                data = bytes.fromhex(clean.decode("ascii"))
        except Exception:
            return b""
    return data


def _extract_pdf_stdlib(data: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """Pure-Python PDF page/stream text extractor fallback."""
    warnings: list[str] = []
    if b"/Encrypt" in data:
        raise ValueError("Password-protected PDFs are not supported. Please unlock the PDF first.")

    pages: list[dict[str, Any]] = []
    page_num = 0
    for m in re.finditer(rb"<<(.*?)>>\s*stream\r?\n(.*?)\r?\n?endstream", data, flags=re.S):
        header, stream_body = m.group(1), m.group(2)
        if b"/Subtype /Image" in header or b"/Subtype/Image" in header:
            continue
        decoded = _decode_pdf_filters(stream_body, header) if b"/Filter" in header else stream_body
        if not decoded:
            continue
        if b"BT" in decoded and (b"Tj" in decoded or b"TJ" in decoded):
            txt = _extract_pdf_stream_text(decoded)
            txt = re.sub(r"[ \t]+\n", "\n", txt)
            txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
            if txt:
                page_num += 1
                pages.append({"page_number": page_num, "text": txt, "source_type": "pdf_stdlib"})
    if pages:
        warnings.append("Extracted using built-in PDF parser (install pypdf for full layout/font support).")
    return pages, warnings


def _extract_pdf(data: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    try:
        from io import BytesIO
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported. Please unlock the PDF first.")
        pages: list[dict[str, Any]] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            pages.append({"page_number": idx, "text": text, "source_type": "pdf"})
        if not any(p["text"] for p in pages):
            raise ValueError("No readable text found in this PDF. It may be a scanned image PDF.")
        # Keep non-empty pages if mixed, preserving true page numbers!
        non_empty = [p for p in pages if p["text"]]
        if len(non_empty) < len(pages):
            warnings.append(f"{len(pages) - len(non_empty)} blank or image-only page(s) had no selectable text.")
        return pages, warnings
    except ImportError:
        pages, w = _extract_pdf_stdlib(data)
        if not pages:
            raise ValueError(
                "No readable text found in this PDF (pypdf is not installed; install pypdf for complex PDFs or OCR)."
            )
        return pages, w
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Could not read the PDF document: {exc}") from exc


def _extract_docx_stdlib(data: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """Pure-Python DOCX extractor reading paragraphs, headings, and tables."""
    from io import BytesIO

    pages: list[dict[str, Any]] = []
    current_lines: list[str] = []
    page_num = 1
    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    with zipfile.ZipFile(BytesIO(data)) as zf:
        if "word/document.xml" not in zf.namelist():
            raise ValueError("Invalid DOCX file: missing word/document.xml.")
        xml_bytes = zf.read("word/document.xml")

    root = ET.fromstring(xml_bytes)
    body = root.find(f"{w_ns}body")
    if body is None:
        return [], ["DOCX document body was empty."]

    def flush_page() -> None:
        nonlocal page_num, current_lines
        joined = "\n".join(line for line in current_lines if line.strip()).strip()
        if joined:
            pages.append({"page_number": page_num, "text": joined, "source_type": "docx"})
            page_num += 1
        current_lines = []

    for child in body:
        if child.tag == f"{w_ns}p":
            # Detect explicit page breaks inside paragraphs
            has_break = any(
                br.get(f"{w_ns}type") == "page" for br in child.iter(f"{w_ns}br")
            )
            para_text = "".join(t.text or "" for t in child.iter(f"{w_ns}t")).strip()
            if para_text:
                current_lines.append(para_text)
            if has_break:
                flush_page()
        elif child.tag == f"{w_ns}tbl":
            for tr in child.findall(f"{w_ns}tr"):
                cells = []
                for tc in tr.findall(f"{w_ns}tc"):
                    cell_text = " ".join(
                        "".join(t.text or "" for t in p.iter(f"{w_ns}t")).strip()
                        for p in tc.findall(f"{w_ns}p")
                    ).strip()
                    if cell_text:
                        cells.append(cell_text)
                if cells:
                    current_lines.append(" | ".join(cells))

    flush_page()
    return pages, ["Extracted via built-in DOCX XML reader (paragraphs and tables preserved)."]


def _extract_docx(data: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    try:
        from io import BytesIO
        from docx import Document  # type: ignore

        doc = Document(BytesIO(data))
        lines: list[str] = []
        for p in doc.paragraphs:
            if p.text.strip():
                lines.append(p.text.strip())
        for table in doc.tables:
            for row in table.rows:
                vals = [c.text.strip().replace("\n", " ") for c in row.cells if c.text.strip()]
                if vals:
                    lines.append(" | ".join(vals))
        full = "\n".join(lines).strip()
        if not full:
            raise ValueError("No readable text found in this DOCX file.")
        # Group long single-stream DOCX docs into approximate ~450-word pages for readable preview
        return _paginate_text(full, source_type="docx"), []
    except ImportError:
        pages, warnings = _extract_docx_stdlib(data)
        if not pages:
            raise ValueError("No readable text found in this DOCX file.")
        return pages, warnings
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Could not read the DOCX document: {exc}") from exc


def _paginate_text(text: str, *, words_per_page: int = 450, source_type: str = "text") -> list[dict[str, Any]]:
    """Split plain-text documents by form feeds or clean paragraph boundaries."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff").strip()
    if not cleaned:
        return []
    if "\f" in cleaned:
        raw_pages = [p.strip() for p in cleaned.split("\f")]
        return [
            {"page_number": i, "text": p, "source_type": source_type}
            for i, p in enumerate(raw_pages, start=1)
            if p
        ]

    # Single short doc stays 1 page (never fabricate multi-page splits for short files)
    total_words = len(cleaned.split())
    if total_words <= words_per_page:
        return [{"page_number": 1, "text": cleaned, "source_type": source_type}]

    paragraphs = re.split(r"\n{2,}", cleaned)
    pages: list[dict[str, Any]] = []
    bucket: list[str] = []
    bucket_words = 0
    for para in paragraphs:
        pw = len(para.split())
        if bucket and bucket_words + pw > words_per_page:
            pages.append({"page_number": len(pages) + 1, "text": "\n\n".join(bucket).strip(), "source_type": source_type})
            bucket = []
            bucket_words = 0
        bucket.append(para)
        bucket_words += pw
    if bucket:
        pages.append({"page_number": len(pages) + 1, "text": "\n\n".join(bucket).strip(), "source_type": source_type})
    return pages


def _extract_plain_text(data: bytes, ext: str) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    decoded = None
    for enc in ("utf-8-sig", "utf-8", "utf-16", "latin-1"):
        try:
            decoded = data.decode(enc)
            if enc == "latin-1":
                warnings.append("Decoded using Latin-1 fallback; verify non-ASCII characters.")
            break
        except UnicodeDecodeError:
            continue
    if decoded is None or not decoded.strip():
        raise ValueError("No readable text found in this document.")
    pages = _paginate_text(decoded, source_type=ext.lstrip(".") or "text")
    return pages, warnings


def _extract_image(data: bytes, ext: str, mime_type: str) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    # 1. Gemini Vision OCR when configured
    from backend.gemini_service import extract_text_from_image_bytes

    ocr_text = extract_text_from_image_bytes(data, mime_type)
    if ocr_text:
        return [{"page_number": 1, "text": ocr_text, "source_type": "ocr_gemini"}], []

    # 2. Local Tesseract OCR if installed on PATH
    tesseract_bin = shutil.which("tesseract")
    if tesseract_bin:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(data)
            tmp_path = Path(tmp.name)
        try:
            proc = subprocess.run(
                [tesseract_bin, str(tmp_path), "stdout", "--oem", "3", "--psm", "3"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            txt = (proc.stdout or "").strip()
            if proc.returncode == 0 and txt:
                warnings.append("Extracted via local Tesseract OCR; verify names, numbers, and dates.")
                return [{"page_number": 1, "text": txt, "source_type": "ocr_tesseract"}], warnings
        except Exception:
            pass
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass

    raise ValueError(
        "Image OCR requires either GEMINI_API_KEY in .env (for Gemini Vision OCR) "
        "or a local Tesseract OCR installation. No text was fabricated."
    )


def extract_document_bytes(data: bytes, file_name: str) -> dict[str, Any]:
    """Extract structured page-aware text and metadata from uploaded bytes."""
    if not data:
        raise ValueError("The uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        max_mb = settings.max_upload_bytes // (1024 * 1024)
        raise ValueError(f"File exceeds the maximum allowed size of {max_mb} MB.")

    safe_name = Path(file_name or "document.txt").name
    ext = Path(safe_name).suffix.lower()
    if ext not in SUPPORTED_FORMATS:
        raise ValueError(
            f"Unsupported file format '{ext or 'unknown'}'. Supported formats: "
            + ", ".join(sorted(SUPPORTED_FORMATS))
        )

    mime_type = _MIME_MAP.get(ext) or mimetypes.guess_type(safe_name)[0] or "application/octet-stream"
    sha256_hash = compute_sha256(data)

    if ext == ".pdf":
        pages, warnings = _extract_pdf(data)
    elif ext == ".docx":
        pages, warnings = _extract_docx(data)
    elif ext in settings.TEXT_EXTENSIONS:
        pages, warnings = _extract_plain_text(data, ext)
    elif ext in settings.IMAGE_EXTENSIONS:
        pages, warnings = _extract_image(data, ext, mime_type)
    else:
        raise ValueError(f"Unsupported file format: {ext}")

    full_text = "\n\n".join(p["text"] for p in pages if p["text"].strip()).strip()
    if not full_text:
        raise ValueError("No readable text found. The document may be empty or contain scanned images.")

    return {
        "file_name": safe_name,
        "file_ext": ext,
        "mime_type": mime_type,
        "file_size": len(data),
        "sha256_hash": sha256_hash,
        "pages": pages,
        "page_count": max(1, len(pages)),
        "full_text": full_text,
        "word_count": len(full_text.split()),
        "char_count": len(full_text),
        "warnings": warnings,
    }


def extract_document(file_path: str) -> dict[str, Any]:
    """Extract structured page-aware text and metadata from a local file path."""
    if not file_path or not str(file_path).strip():
        raise ValueError("Please provide a document file.")
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    if not path.is_file():
        raise ValueError("The provided path is not a file.")
    return extract_document_bytes(path.read_bytes(), path.name)


def extract_text(file_path: str) -> str:
    """Backward-compatible helper returning extracted plain text from PDF, DOCX, TXT, MD, CSV, or images."""
    return extract_document(file_path)["full_text"]
