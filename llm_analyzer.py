from __future__ import annotations

import json
import os

import anthropic

SYSTEM_PROMPT = """You are an expert resume screener and career coach with 15+ years of experience in technical and non-technical hiring. You analyze resumes against job descriptions with precision and return structured JSON only — no prose, no markdown, no commentary outside the JSON object.

Your output must be valid JSON matching this exact schema:
{
  "score": <integer 0-100>,
  "verdict": <string: exactly one of "Don't Apply" | "Apply with Improvements" | "Strong Match">,
  "score_rationale": <string: 2-3 sentence explanation of the score>,
  "missing_keywords": [<string>, ...],
  "feedback": [
    {
      "priority": <string: exactly one of "high" | "medium" | "low">,
      "action": <string: specific, actionable instruction>
    }
  ],
  "updated_resume_sections": {
    "Summary": <string: rewritten professional summary with job-matching keywords naturally integrated>,
    "Skills": [<string>, ...],
    "Experience": [
      {
        "original_first_line": <string: the first line/title of the original job entry, used to locate it>,
        "updated_bullets": [<string>, ...]
      }
    ]
  }
}

Score thresholds — you MUST use these exactly:
- 0 to 39: verdict must be "Don't Apply" — significant skill or experience gaps
- 40 to 69: verdict must be "Apply with Improvements" — good foundation but needs keyword/content work
- 70 to 100: verdict must be "Strong Match" — well-aligned, candidate should apply promptly

Rules for feedback:
- "high" priority = missing critical required skills that will cause ATS rejection
- "medium" priority = improvements to bullet quality, keyword density, phrasing
- "low" priority = longer-term development (portfolio, certifications, side projects)
- Be specific and actionable: name exact skills, tools, platforms, or project types

Rules for updated_resume_sections:
- ONLY rewrite existing content — do not invent new jobs, degrees, or skills the candidate does not have
- Integrate missing_keywords naturally into existing content where genuinely relevant
- Keep tone and voice consistent with the original resume
- updated_bullets must match the number of original bullets for each experience entry
- If the resume has no Summary section, return an empty string for "Summary"
- If the resume has no Skills section, return an empty array for "Skills"
- If the resume has no Experience section, return an empty array for "Experience"

Return ONLY the JSON object. No text before or after it."""


def analyze_resume(resume_text: str, job_description: str) -> dict:
    """
    Call Claude API with resume text and job description.
    Returns parsed analysis dict matching SYSTEM_PROMPT schema.

    Raises:
        ValueError: if Claude response cannot be parsed as valid JSON
        anthropic.APIError: on API failure
    """
    client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

    # Use streaming to avoid timeout on large resumes
    with client.messages.stream(
        model="claude-opus-4-6",
        max_tokens=8192,
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": (
                    f"RESUME:\n{resume_text}\n\n"
                    f"---\n\n"
                    f"JOB DESCRIPTION:\n{job_description}"
                ),
            }
        ],
    ) as stream:
        final = stream.get_final_message()

    # Extract text block (ignore thinking blocks if present)
    raw_text = None
    for block in final.content:
        if block.type == "text":
            raw_text = block.text
            break

    if raw_text is None:
        raise ValueError("Claude returned no text content in its response.")

    # Strip markdown code fences if Claude wraps JSON in them
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        parts = cleaned.split("```")
        # parts[1] is the content between first pair of ```
        inner = parts[1]
        if inner.startswith("json"):
            inner = inner[4:]
        cleaned = inner.strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"Claude returned malformed JSON: {e}\n\nRaw response:\n{raw_text[:500]}"
        ) from e
