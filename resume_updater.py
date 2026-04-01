from __future__ import annotations

import io

from resume_parser import ParsedResume


# ---------------------------------------------------------------------------
# DOCX helpers
# ---------------------------------------------------------------------------

def _is_section_header(para) -> bool:
    """Heuristic: returns True if a paragraph looks like a resume section header."""
    text = para.text.strip()
    if not text:
        return False
    # Heading style
    if para.style and para.style.name.lower().startswith("heading"):
        return True
    # Short ALL-CAPS line (e.g. "EXPERIENCE", "EDUCATION")
    if text == text.upper() and 2 < len(text) < 50:
        return True
    # Short bold-only line
    non_empty_runs = [r for r in para.runs if r.text.strip()]
    if non_empty_runs and all(r.bold for r in non_empty_runs) and len(text) < 50:
        return True
    return False


def _para_matches_section(para, section_name: str) -> bool:
    """Case-insensitive partial match between paragraph text and a section name."""
    text = para.text.strip().lower()
    name = section_name.lower()
    # Common aliases
    aliases = {
        "summary": ["summary", "professional summary", "objective", "profile", "about"],
        "skills": ["skills", "technical skills", "core competencies", "competencies", "expertise"],
        "experience": ["experience", "work experience", "employment", "professional experience", "work history"],
    }
    candidates = aliases.get(name, [name])
    return any(c in text for c in candidates)


def _find_section_body_paragraphs(doc, section_name: str) -> list:
    """
    Locate the body paragraphs belonging to a named section.
    Returns paragraphs that follow the matching header, up to the next header.
    """
    paras = doc.paragraphs
    start = None
    for i, para in enumerate(paras):
        if _is_section_header(para) and _para_matches_section(para, section_name):
            start = i + 1
            break

    if start is None:
        return []

    body = []
    for para in paras[start:]:
        if _is_section_header(para):
            break
        body.append(para)
    return body


def _replace_paragraph_text(para, new_text: str) -> None:
    """
    Replace paragraph text while preserving all run-level formatting.

    NEVER do para.text = x — that destroys font/bold/italic/color metadata.
    Instead, put all new text in the first run and clear the rest.
    """
    if not para.runs:
        # No runs — paragraph is empty or uses field codes; skip safely
        return
    para.runs[0].text = new_text
    for run in para.runs[1:]:
        run.text = ""


# ---------------------------------------------------------------------------
# DOCX updater
# ---------------------------------------------------------------------------

def update_docx(parsed: ParsedResume, analysis: dict) -> bytes:
    """
    Apply LLM-suggested content to the original DOCX, preserving all formatting.
    Returns the modified document as bytes.
    """
    from docx import Document

    doc = Document(io.BytesIO(parsed.raw_bytes))
    sections = analysis.get("updated_resume_sections", {})

    # --- Summary ---
    summary_text = sections.get("Summary", "")
    if summary_text:
        body = _find_section_body_paragraphs(doc, "Summary")
        if body:
            _replace_paragraph_text(body[0], summary_text)
            # Clear additional summary paragraphs (merge into one)
            for extra in body[1:]:
                _replace_paragraph_text(extra, "")

    # --- Skills ---
    skills_list = sections.get("Skills", [])
    if skills_list:
        body = _find_section_body_paragraphs(doc, "Skills")
        if body:
            # Detect delimiter used in the original (bullet •, comma, pipe |)
            original_text = body[0].text
            if " • " in original_text:
                delimiter = " • "
            elif " | " in original_text:
                delimiter = " | "
            elif "," in original_text:
                delimiter = ", "
            else:
                delimiter = " • "
            _replace_paragraph_text(body[0], delimiter.join(skills_list))
            for extra in body[1:]:
                _replace_paragraph_text(extra, "")

    # --- Experience ---
    experience_updates = sections.get("Experience", [])
    all_paras = doc.paragraphs
    for exp in experience_updates:
        original_first_line = exp.get("original_first_line", "").strip().lower()
        updated_bullets = exp.get("updated_bullets", [])
        if not original_first_line or not updated_bullets:
            continue

        # Find the paragraph that matches this job entry's first line
        job_para_idx = None
        for i, para in enumerate(all_paras):
            if original_first_line[:40] in para.text.strip().lower():
                job_para_idx = i
                break

        if job_para_idx is None:
            continue

        # Replace subsequent bullet paragraphs (skip the job title line itself)
        bullet_idx = 0
        for para in all_paras[job_para_idx + 1:]:
            if _is_section_header(para):
                break
            # Stop if we hit a new job entry (bold short line that isn't a bullet)
            if para.text.strip() and _is_section_header(para):
                break
            if para.text.strip() and bullet_idx < len(updated_bullets):
                _replace_paragraph_text(para, updated_bullets[bullet_idx])
                bullet_idx += 1
            if bullet_idx >= len(updated_bullets):
                break

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# PDF → DOCX reconstruction
# ---------------------------------------------------------------------------

def update_pdf(parsed: ParsedResume, analysis: dict) -> bytes:
    """
    Since exact PDF layout reconstruction is not feasible from text extraction,
    produce a clean, professional DOCX that mirrors the resume's sections
    and substitutes updated content from the LLM analysis.
    Returns bytes of the DOCX file.
    """
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = Document()

    # Style the document with clean fonts
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    sections_data = analysis.get("updated_resume_sections", {})

    # Split original text into rough sections using the heuristic header detector
    original_lines = parsed.full_text.splitlines()
    section_map: dict[str, list[str]] = {}
    current_section = "__header__"
    section_map[current_section] = []

    for line in original_lines:
        stripped = line.strip()
        if not stripped:
            section_map[current_section].append("")
            continue
        # Detect section header: short ALL-CAPS line
        if stripped == stripped.upper() and 2 < len(stripped) < 50 and stripped.isalpha() is False:
            current_section = stripped
            section_map[current_section] = []
        else:
            section_map[current_section].append(line)

    def add_heading(text: str, level: int = 1):
        p = doc.add_heading(text, level=level)
        p.runs[0].font.color.rgb = RGBColor(0x1F, 0x49, 0x7D)  # dark blue

    def add_body(text: str):
        para = doc.add_paragraph(text)
        para.style = doc.styles["Normal"]

    def add_bullet(text: str):
        doc.add_paragraph(text, style="List Bullet")

    # Write header section (name, contact info)
    header_lines = [l for l in section_map.get("__header__", []) if l.strip()]
    for i, line in enumerate(header_lines):
        p = doc.add_paragraph(line.strip())
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if i == 0:
            run = p.runs[0] if p.runs else p.add_run(line.strip())
            run.bold = True
            run.font.size = Pt(16)

    doc.add_paragraph()  # spacer

    # Summary
    summary_text = sections_data.get("Summary", "")
    for key in section_map:
        if "summary" in key.lower() or "objective" in key.lower() or "profile" in key.lower():
            add_heading(key)
            if summary_text:
                add_body(summary_text)
            else:
                for line in section_map[key]:
                    if line.strip():
                        add_body(line.strip())
            break

    # Skills
    skills_list = sections_data.get("Skills", [])
    for key in section_map:
        if "skill" in key.lower() or "competenc" in key.lower() or "expertise" in key.lower():
            add_heading(key)
            if skills_list:
                add_body(" • ".join(skills_list))
            else:
                for line in section_map[key]:
                    if line.strip():
                        add_body(line.strip())
            break

    # Experience
    exp_updates = {
        e["original_first_line"].strip().lower()[:40]: e["updated_bullets"]
        for e in sections_data.get("Experience", [])
        if e.get("original_first_line")
    }
    for key in section_map:
        if "experience" in key.lower() or "employment" in key.lower() or "history" in key.lower():
            add_heading(key)
            lines = [l for l in section_map[key] if l.strip()]
            i = 0
            while i < len(lines):
                line = lines[i].strip()
                # Detect job entry lines (non-bullet lines that are short or look like titles)
                is_bullet = line.startswith("•") or line.startswith("-") or line.startswith("*")
                if not is_bullet:
                    p = doc.add_paragraph(line)
                    p.runs[0].bold = True if p.runs else None
                    # Check if this entry has updated bullets
                    match_key = line.lower()[:40]
                    matched_bullets = None
                    for orig_key, bullets in exp_updates.items():
                        if orig_key in match_key or match_key in orig_key:
                            matched_bullets = bullets
                            break
                    if matched_bullets:
                        # Skip original bullets and use updated ones
                        j = i + 1
                        while j < len(lines) and (lines[j].strip().startswith("•") or
                                                   lines[j].strip().startswith("-") or
                                                   lines[j].strip().startswith("*")):
                            j += 1
                        for bullet in matched_bullets:
                            add_bullet(bullet)
                        i = j
                        continue
                else:
                    add_bullet(line.lstrip("•- *").strip())
                i += 1
            break

    # Remaining sections (Education, Certifications, etc.)
    skip_keys = {"__header__"}
    for key in section_map:
        if key in skip_keys:
            continue
        if any(w in key.lower() for w in ["summary", "objective", "profile", "skill", "competenc",
                                           "expertise", "experience", "employment", "history"]):
            continue
        lines = [l for l in section_map[key] if l.strip()]
        if lines:
            add_heading(key)
            for line in lines:
                add_body(line.strip())

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()
