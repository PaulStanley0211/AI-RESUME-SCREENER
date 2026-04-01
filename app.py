from __future__ import annotations

import os

from dotenv import load_dotenv
import streamlit as st

load_dotenv()

from llm_analyzer import analyze_resume
from resume_parser import parse_resume
from resume_updater import update_docx, update_pdf

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="AI Resume Screener",
    page_icon="📄",
    layout="wide",
)

st.title("AI Resume Screener")
st.caption(
    "Upload your resume and paste a job description to get a match score, "
    "actionable feedback, and a keyword-optimized resume download."
)

# ---------------------------------------------------------------------------
# API Key
# ---------------------------------------------------------------------------

if not os.environ.get("ANTHROPIC_API_KEY"):
    api_key = st.text_input(
        "Anthropic API Key",
        type="password",
        placeholder="sk-ant-...",
        help="Your key is used only for this session and is never stored.",
    )
    if api_key:
        os.environ["ANTHROPIC_API_KEY"] = api_key
    else:
        st.info("Enter your Anthropic API key above to get started.")
        st.stop()

# ---------------------------------------------------------------------------
# Input section
# ---------------------------------------------------------------------------

col1, col2 = st.columns([1, 1], gap="large")

with col1:
    st.subheader("Your Resume")
    uploaded_file = st.file_uploader(
        "Upload your resume (PDF or DOCX)",
        type=["pdf", "docx"],
        help="DOCX uploads preserve your original formatting exactly. "
             "PDF uploads produce a reformatted DOCX output.",
    )

with col2:
    st.subheader("Job Description")
    job_desc = st.text_area(
        "Paste the full job description here",
        height=300,
        placeholder="Copy and paste the complete job posting...",
    )

# ---------------------------------------------------------------------------
# Analyze button
# ---------------------------------------------------------------------------

_, btn_col, _ = st.columns([2, 1, 2])
with btn_col:
    analyze_clicked = st.button(
        "Analyze Match",
        type="primary",
        use_container_width=True,
        disabled=(uploaded_file is None or not job_desc.strip()),
    )

# ---------------------------------------------------------------------------
# Run analysis
# ---------------------------------------------------------------------------

if analyze_clicked and uploaded_file and job_desc.strip():
    with st.spinner("Analyzing your resume with Claude..."):
        try:
            file_bytes = uploaded_file.read()
            parsed = parse_resume(file_bytes, uploaded_file.name)
            analysis = analyze_resume(parsed.full_text, job_desc)

            st.session_state["analysis"] = analysis
            st.session_state["parsed"] = parsed
            st.session_state["file_type"] = uploaded_file.name.rsplit(".", 1)[-1].lower()
            st.session_state["original_filename"] = uploaded_file.name

        except ValueError as e:
            st.error(f"Analysis error: {e}")
            st.stop()
        except Exception as e:
            st.error(f"Unexpected error: {e}")
            st.stop()

# ---------------------------------------------------------------------------
# Display results
# ---------------------------------------------------------------------------

if "analysis" in st.session_state:
    analysis: dict = st.session_state["analysis"]
    parsed = st.session_state["parsed"]
    file_type: str = st.session_state["file_type"]
    original_filename: str = st.session_state["original_filename"]

    score: int = analysis.get("score", 0)
    verdict: str = analysis.get("verdict", "")
    rationale: str = analysis.get("score_rationale", "")
    missing_kw: list = analysis.get("missing_keywords", [])
    feedback: list = analysis.get("feedback", [])

    st.divider()

    tab1, tab2, tab3, tab4 = st.tabs([
        "Match Score",
        "Actionable Feedback",
        "Optimized Resume",
        "Raw Analysis",
    ])

    # -----------------------------------------------------------------------
    # Tab 1 — Match Score
    # -----------------------------------------------------------------------
    with tab1:
        score_col, verdict_col = st.columns([1, 2], gap="large")

        with score_col:
            st.metric("Match Score", f"{score} / 100")

        with verdict_col:
            if score >= 70:
                st.success(f"**{verdict}** — You're a strong candidate. Apply now.")
            elif score >= 40:
                st.warning(f"**{verdict}** — Make the suggested improvements before applying.")
            else:
                st.error(f"**{verdict}** — Significant gaps exist. Focus on the feedback below.")

        st.write(rationale)

        if missing_kw:
            st.subheader("Missing Keywords")
            st.caption("These terms appear in the job description but are absent from your resume.")
            # Display as a wrapped row of pills
            pill_html = " ".join(
                f'<span style="background:#e8f0fe;color:#1a73e8;padding:3px 10px;'
                f'border-radius:12px;font-size:0.85rem;margin:2px;display:inline-block;">'
                f'{kw}</span>'
                for kw in missing_kw
            )
            st.markdown(pill_html, unsafe_allow_html=True)

    # -----------------------------------------------------------------------
    # Tab 2 — Actionable Feedback
    # -----------------------------------------------------------------------
    with tab2:
        if not feedback:
            st.info("No specific feedback generated.")
        else:
            priority_config = {
                "high":   ("🔴", "High Priority", "#fce8e6"),
                "medium": ("🟡", "Medium Priority", "#fef9e3"),
                "low":    ("🟢", "Low Priority", "#e6f4ea"),
            }
            for priority_key in ["high", "medium", "low"]:
                items = [f for f in feedback if f.get("priority") == priority_key]
                if not items:
                    continue
                icon, label, bg = priority_config[priority_key]
                st.subheader(f"{icon} {label}")
                for item in items:
                    action = item.get("action", "")
                    st.markdown(
                        f'<div style="background:{bg};padding:10px 14px;'
                        f'border-radius:6px;margin-bottom:6px;">{action}</div>',
                        unsafe_allow_html=True,
                    )
                st.write("")  # spacer between groups

    # -----------------------------------------------------------------------
    # Tab 3 — Optimized Resume Download
    # -----------------------------------------------------------------------
    with tab3:
        if file_type == "pdf":
            st.info(
                "Your resume was uploaded as a PDF. Exact PDF layout reconstruction from "
                "extracted text is not feasible, so the optimized version is provided as a "
                "professionally formatted DOCX that mirrors your original sections."
            )
        else:
            st.success(
                "Your DOCX resume has been updated with keyword-optimized content. "
                "All original fonts, sizes, bold, italic, and formatting are preserved."
            )

        try:
            if file_type == "docx":
                output_bytes = update_docx(parsed, analysis)
            else:
                output_bytes = update_pdf(parsed, analysis)

            base_name = original_filename.rsplit(".", 1)[0]
            output_filename = f"optimized_{base_name}.docx"

            st.download_button(
                label="Download Optimized Resume (.docx)",
                data=output_bytes,
                file_name=output_filename,
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                type="primary",
            )
        except Exception as e:
            st.error(f"Could not generate optimized resume: {e}")

    # -----------------------------------------------------------------------
    # Tab 4 — Raw Analysis JSON
    # -----------------------------------------------------------------------
    with tab4:
        st.caption("Full structured JSON returned by Claude for transparency.")
        st.json(analysis)
