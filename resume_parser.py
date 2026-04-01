from __future__ import annotations

import io
from dataclasses import dataclass, field


@dataclass
class RunData:
    text: str
    bold: bool | None = None
    italic: bool | None = None
    underline: bool | None = None
    font_name: str | None = None
    font_size: float | None = None   # in points
    font_color: str | None = None    # hex string e.g. "FF0000", or None


@dataclass
class ParagraphData:
    style_name: str
    alignment: int | None
    runs: list[RunData] = field(default_factory=list)


@dataclass
class ParsedResume:
    file_type: str                           # "docx" or "pdf"
    full_text: str                           # flat string for LLM consumption
    paragraphs: list[ParagraphData] = field(default_factory=list)  # DOCX only
    raw_bytes: bytes = b""                   # original file bytes for DOCX round-trip


def parse_resume(file_bytes: bytes, filename: str) -> ParsedResume:
    """Entry point — dispatch to DOCX or PDF parser based on file extension."""
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext == "docx":
        return _parse_docx(file_bytes)
    elif ext == "pdf":
        return _parse_pdf(file_bytes)
    else:
        raise ValueError(f"Unsupported file type: .{ext}. Please upload a .pdf or .docx file.")


def _parse_docx(file_bytes: bytes) -> ParsedResume:
    from docx import Document
    from docx.shared import RGBColor

    doc = Document(io.BytesIO(file_bytes))
    paragraphs: list[ParagraphData] = []
    text_lines: list[str] = []

    # Also extract text from tables (common in resume templates)
    table_texts: list[str] = []
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                cell_text = cell.text.strip()
                if cell_text:
                    table_texts.append(cell_text)

    for para in doc.paragraphs:
        runs: list[RunData] = []
        for run in para.runs:
            # Safely read font color
            color_hex = None
            try:
                if run.font.color and run.font.color.type is not None:
                    rgb = run.font.color.rgb
                    if rgb is not None:
                        color_hex = str(rgb)
            except Exception:
                pass

            # Font size: run.font.size is in EMUs (914400 per inch, 12700 per point)
            font_size_pt = None
            if run.font.size is not None:
                font_size_pt = run.font.size.pt

            runs.append(RunData(
                text=run.text,
                bold=run.bold,
                italic=run.italic,
                underline=run.underline,
                font_name=run.font.name,
                font_size=font_size_pt,
                font_color=color_hex,
            ))

        para_data = ParagraphData(
            style_name=para.style.name if para.style else "Normal",
            alignment=para.alignment,
            runs=runs,
        )
        paragraphs.append(para_data)

        para_text = para.text
        if para_text.strip():
            text_lines.append(para_text)

    # Append table text at the end of full_text (for LLM context)
    if table_texts:
        text_lines.append("\n--- Table Content ---")
        text_lines.extend(table_texts)

    return ParsedResume(
        file_type="docx",
        full_text="\n".join(text_lines),
        paragraphs=paragraphs,
        raw_bytes=file_bytes,
    )


def _parse_pdf(file_bytes: bytes) -> ParsedResume:
    import pdfplumber

    page_texts: list[str] = []

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text(x_tolerance=3, y_tolerance=3)
            if text:
                page_texts.append(text)

    full_text = "\n\n".join(page_texts)

    # Warn heuristic: very short text relative to page count may indicate 2-column layout
    avg_chars = len(full_text) / len(page_texts) if page_texts else 0

    if avg_chars < 200 and page_texts:
        full_text = (
            "[WARNING: Low text density detected — this PDF may use a multi-column or "
            "image-based layout. Text extraction may be incomplete.]\n\n" + full_text
        )

    return ParsedResume(
        file_type="pdf",
        full_text=full_text,
        paragraphs=[],   # PDF path does not provide run-level data
        raw_bytes=file_bytes,
    )
