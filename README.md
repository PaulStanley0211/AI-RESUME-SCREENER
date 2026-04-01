# AI Resume Screener

An AI-powered resume analysis tool that compares your resume against a job description, scores the match, provides prioritized feedback, and delivers a keyword-optimized resume — all within a clean Streamlit web interface.

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [API & Models](#api--models)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the App](#running-the-app)
- [How It Works](#how-it-works)
- [Output Schema](#output-schema)

---

## Overview

The AI Resume Screener takes a resume (PDF or DOCX) and a job description as inputs. It uses **Claude claude-opus-4-6** via the Anthropic API to produce a structured analysis: a match score, a verdict, missing keywords, prioritized action items, and an updated version of the resume with keywords naturally integrated. The optimized resume can be downloaded as a DOCX file.

---

## Features

| Feature | Description |
|---|---|
| **Match Score (0–100)** | A numeric score reflecting how well the resume aligns with the job description |
| **Verdict** | One of `Don't Apply`, `Apply with Improvements`, or `Strong Match` |
| **Score Rationale** | A 2–3 sentence explanation of the score |
| **Missing Keywords** | Terms present in the job description but absent from the resume, shown as visual pills |
| **Prioritized Feedback** | Actionable improvements grouped into High / Medium / Low priority |
| **Optimized Resume Download** | DOCX export with AI-suggested content substituted in, preserving all original formatting |
| **PDF Support** | PDFs are parsed via text extraction and output as a clean, professionally formatted DOCX |
| **Raw JSON View** | Full structured Claude response exposed for transparency |
| **In-App API Key Input** | Users without a `.env` file can enter their API key directly in the UI |

---

## Architecture

```
┌─────────────────────────────────┐
│         Streamlit UI (app.py)   │
│  - File upload (PDF / DOCX)     │
│  - Job description text area    │
│  - Results tabs                 │
└────────────┬────────────────────┘
             │
     ┌───────▼────────┐
     │ resume_parser  │  Extracts full text + run-level formatting metadata
     │   .py          │  from DOCX (python-docx) or PDF (pdfplumber)
     └───────┬────────┘
             │
     ┌───────▼────────┐
     │ llm_analyzer   │  Sends resume text + job description to Claude claude-opus-4-6
     │   .py          │  via streaming. Returns structured JSON analysis.
     └───────┬────────┘
             │
     ┌───────▼────────┐
     │ resume_updater │  Applies LLM-suggested sections back into the original
     │   .py          │  DOCX (formatting-safe) or builds a clean DOCX from PDF text
     └────────────────┘
```

---

## Tech Stack

| Layer | Technology | Version |
|---|---|---|
| **UI / Frontend** | [Streamlit](https://streamlit.io) | `>=1.55.0` |
| **AI / LLM** | [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python) | `>=0.86.0` |
| **DOCX Parsing & Writing** | [python-docx](https://python-docx.readthedocs.io) | `>=1.1.2` |
| **PDF Parsing** | [pdfplumber](https://github.com/jsvine/pdfplumber) | `>=0.11.4` |
| **Environment Variables** | [python-dotenv](https://github.com/theskumar/python-dotenv) | `>=1.0.0` |
| **Runtime** | Python | `>=3.12` |

---

## API & Models

### Anthropic API

The app uses the [Anthropic Messages API](https://docs.anthropic.com/en/api/messages) with **streaming** to handle large resumes without timeouts.

| Parameter | Value |
|---|---|
| **Model** | `claude-opus-4-6` |
| **Max Tokens** | `8192` |
| **Streaming** | Yes (`client.messages.stream`) |
| **Response Format** | Structured JSON (enforced via system prompt) |

**Authentication:** Set `ANTHROPIC_API_KEY` in your `.env` file or enter it directly in the Streamlit sidebar at runtime. The key is never persisted by the app beyond the current session.

---

## Project Structure

```
ai-resume-screener/
├── app.py               # Streamlit entry point — UI layout, state management, result rendering
├── llm_analyzer.py      # Claude API integration — system prompt, streaming call, JSON parsing
├── resume_parser.py     # File parsing — DOCX (run-level) and PDF (text extraction)
├── resume_updater.py    # Resume rewriting — DOCX formatting-safe update, PDF → DOCX generation
├── main.py              # CLI placeholder
├── requirements.txt     # Python dependencies
├── pyproject.toml       # Project metadata
├── .env.example         # Environment variable template
└── .env                 # Local secrets (not committed)
```

### Module Responsibilities

**`app.py`**
- Configures the Streamlit page and layout
- Handles API key resolution (`.env` → UI fallback)
- Orchestrates the parse → analyze → display pipeline
- Renders four result tabs: Match Score, Actionable Feedback, Optimized Resume, Raw Analysis

**`llm_analyzer.py`**
- Defines the system prompt with strict JSON schema and scoring rules
- Calls `claude-opus-4-6` via streaming
- Strips markdown code fences from the response if present
- Parses and validates the JSON response

**`resume_parser.py`**
- `parse_resume()` dispatches to `_parse_docx()` or `_parse_pdf()` by file extension
- DOCX path: captures run-level formatting (bold, italic, underline, font name, size, color) into `RunData` / `ParagraphData` dataclasses; also extracts table text
- PDF path: uses pdfplumber with tight tolerances; adds a low-density warning for image-heavy or multi-column PDFs
- Returns a `ParsedResume` dataclass containing `full_text` (for the LLM) and `paragraphs` (for the updater)

**`resume_updater.py`**
- `update_docx()`: locates section headers by heuristic (heading style, ALL-CAPS, bold short line), replaces paragraph text using only the first run to preserve all formatting — never overwrites run metadata directly
- `update_pdf()`: builds a fresh DOCX from scratch with Calibri 11pt body, dark-blue headings, centered header block, and bullet lists; substitutes LLM-suggested content where sections match

---

## Installation

### 1. Clone the repository

```bash
git clone <your-repo-url>
cd ai-resume-screener
```

### 2. Create and activate a virtual environment

```bash
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows
.venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

---

## Configuration

Copy the example environment file and add your Anthropic API key:

```bash
cp .env.example .env
```

Edit `.env`:

```env
ANTHROPIC_API_KEY=sk-ant-...
```

If you skip this step, the app will prompt you for your API key in the browser UI instead.

---

## Running the App

```bash
streamlit run app.py
```

The app opens at `http://localhost:8501` by default.

---

## How It Works

1. **Upload** your resume as a `.pdf` or `.docx` file.
2. **Paste** the full job description into the text area.
3. Click **Analyze Match**.
4. The resume is parsed — DOCX files preserve run-level formatting metadata; PDFs extract plain text.
5. The extracted text and job description are sent to **Claude claude-opus-4-6** with a strict system prompt that enforces a JSON-only response.
6. Claude returns a structured analysis including score, verdict, missing keywords, feedback items, and rewritten resume sections.
7. Results are displayed across four tabs. The optimized DOCX can be downloaded immediately.

---

## Output Schema

Claude's response follows this exact JSON schema:

```json
{
  "score": 85,
  "verdict": "Strong Match",
  "score_rationale": "...",
  "missing_keywords": ["keyword1", "keyword2"],
  "feedback": [
    {
      "priority": "high | medium | low",
      "action": "Specific, actionable instruction"
    }
  ],
  "updated_resume_sections": {
    "Summary": "Rewritten professional summary...",
    "Skills": ["Skill A", "Skill B"],
    "Experience": [
      {
        "original_first_line": "Job Title | Company | Date",
        "updated_bullets": ["Updated bullet 1", "Updated bullet 2"]
      }
    ]
  }
}
```

### Score Thresholds

| Score Range | Verdict | Meaning |
|---|---|---|
| 0 – 39 | `Don't Apply` | Significant skill or experience gaps |
| 40 – 69 | `Apply with Improvements` | Good foundation, needs keyword and content work |
| 70 – 100 | `Strong Match` | Well-aligned; candidate should apply promptly |
