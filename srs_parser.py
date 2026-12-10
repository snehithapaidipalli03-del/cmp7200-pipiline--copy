"""
srs_parser.py — turn an uploaded SRS file into plain text.

Supported: .txt, .md, .docx, .pdf  (and raw pasted text, which needs no parsing).
Each parser is optional: if the library isn't installed we raise a clear message
instead of crashing the whole server.
"""

import io
import os


def _parse_txt(data: bytes) -> str:
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _parse_docx(data: bytes) -> str:
    try:
        import docx  # python-docx
    except ImportError:
        raise RuntimeError(
            "Reading .docx needs python-docx. Install it with: pip install python-docx"
        )
    document = docx.Document(io.BytesIO(data))
    lines = []
    for para in document.paragraphs:
        lines.append(para.text)
    # also pull text out of tables (SRS docs often use tables)
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    return "\n".join(lines).strip()


def _parse_pdf(data: bytes) -> str:
    try:
        import pdfplumber
    except ImportError:
        raise RuntimeError(
            "Reading .pdf needs pdfplumber. Install it with: pip install pdfplumber"
        )
    text_parts = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            text_parts.append(page.extract_text() or "")
    return "\n".join(text_parts).strip()


def extract_text(filename: str, data: bytes) -> str:
    """Return the plain text of an uploaded SRS file, chosen by extension."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext in (".txt", ".md", ".markdown", ""):
        return _parse_txt(data).strip()
    if ext == ".docx":
        return _parse_docx(data)
    if ext == ".pdf":
        return _parse_pdf(data)
    if ext == ".doc":
        raise RuntimeError(
            "Old-format .doc isn't supported. Please save it as .docx or .pdf and re-upload."
        )
    # Unknown extension: try to read it as text as a last resort.
    return _parse_txt(data).strip()
