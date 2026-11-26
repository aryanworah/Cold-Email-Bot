"""
generate.py — Reads companies.csv, calls Groq (FREE) to write
a personalized cold email for each company, saves to output/emails.csv

Run: python generate.py
"""

import csv
import os
import re
import time
from groq import Groq
from config import GROQ_API_KEY, MODEL, PROFILE, ROLE_PROJECTS, SENDER_NAME, SENDER_EMAIL
from email_drafts import DraftValidationError, parse_email_draft, validate_company

OUTPUT_DIR     = "output"
OUTPUT_FILE    = os.path.join(OUTPUT_DIR, "emails.csv")
COMPANIES_FILE = "companies.csv"


def get_relevant_projects(role_type: str) -> str:
    projects = ROLE_PROJECTS.get(role_type, ROLE_PROJECTS["swe"])
    return "\n".join(f"  - {p}" for p in projects)


def build_prompt(company: dict) -> str:
    validate_company(company)
    relevant_projects = get_relevant_projects(company["role_type"])
    notes = company.get("notes", "").strip()
    company_hint = f"\nSpecific context about this company: {notes}" if notes else ""

    return f"""You are helping a student write a concise, professional cold email for an internship application.

STUDENT PROFILE:
{PROFILE}

MOST RELEVANT PROJECTS FOR THIS ROLE:
{relevant_projects}

TARGET:
  Company: {company['company_name']}
  Domain:  {company['domain']}
  Role:    {company['role_type'].replace('_', ' ').title()} Internship{company_hint}

INSTRUCTIONS:
- Write a cold email FROM {SENDER_NAME} TO the company's hiring/tech team
- Length: 120-160 words (short emails get read, long ones get deleted)
- Tone: Confident but not arrogant, genuine curiosity about their specific domain
- Structure: Hook -> 2-3 relevant skills/projects -> clear ask -> sign-off
- Do NOT use hollow filler phrases like "I am passionate about", "I am a quick learner", "I would love to"
- DO mention something specific about the company's domain to show you've thought about it
- Return only a JSON object with exactly these fields:
  {{"subject":"...","email_body":"...","company_name":"{company['company_name']}","personalization_details":["...","..."]}}
- personalization_details must list 1-5 factual details connecting the company's domain/notes to the student's experience.
- Do not wrap the JSON in markdown fences.
- End with a concise contact block using only information included in the student profile.

Do not invent company facts or student experience. The JSON must be valid and all fields must be present.
"""


def generate_email_with_retry(client, company: dict):
    prompt = build_prompt(company)
    max_retries = 5
    validation_attempts = 0

    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1200,
                response_format={"type": "json_object"},
                **({"reasoning_effort": "low"} if MODEL.startswith("openai/gpt-oss-") else {}),
            )
            content = response.choices[0].message.content or ""
            try:
                return parse_email_draft(content, company["company_name"])
            except DraftValidationError as exc:
                validation_attempts += 1
                if validation_attempts >= 2:
                    raise
                prompt += f"\nYour previous output was invalid: {exc}. Return a corrected JSON object only."
        except Exception as e:
            err = str(e)
            if "429" in err or "rate_limit" in err.lower():
                wait = 30
                match = re.search(r"try again in ([0-9.]+)s", err)
                if match:
                    wait = int(float(match.group(1))) + 3
                print(f"\n    Waiting {wait}s (rate limit, attempt {attempt+1}/{max_retries})...", end=" ", flush=True)
                time.sleep(wait)
            else:
                raise

    raise Exception("Max retries exceeded.")


def generate_drafts(progress_callback=None):
    """Generate and persist drafts. Shared by the CLI and local dashboard API."""
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is missing. Add it to your .env file.")
    if not SENDER_NAME or not SENDER_EMAIL:
        raise RuntimeError("Set SENDER_NAME and SENDER_EMAIL in .env before generating drafts.")
    if "[" in PROFILE or "]" in PROFILE:
        raise RuntimeError("Replace the profile placeholders in config.py before generating drafts.")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    client = Groq(api_key=GROQ_API_KEY)

    with open(COMPANIES_FILE, newline="", encoding="utf-8") as f:
        companies = list(csv.DictReader(f))

    print(f"Found {len(companies)} companies. Generating emails...\n")

    results = []
    for i, company in enumerate(companies, 1):
        if progress_callback:
            progress_callback({"completed": i - 1, "total": len(companies), "message": f"Generating {company.get('company_name') or 'company'}"})
        print(f"[{i}/{len(companies)}] {company.get('company_name') or '(missing company name)'}...", end=" ", flush=True)
        try:
            draft = generate_email_with_retry(client, company)
            results.append({
                "company_name":  draft.company_name,
                "role_type":     company["role_type"],
                "contact_email": company["contact_email"],
                "subject":       draft.subject,
                "email_body":    draft.email_body,
                "personalization_details": " | ".join(draft.personalization_details),
                "status":        "generated",
            })
            print("done")
        except Exception as e:
            print(f"FAILED: {e}")
            results.append({
                "company_name":  company.get("company_name", ""),
                "role_type":     company.get("role_type", ""),
                "contact_email": company.get("contact_email", ""),
                "subject":       "",
                "email_body":    f"ERROR: {e}",
                "personalization_details": "",
                "status":        "failed",
            })

        if i < len(companies):
            time.sleep(3)

    fieldnames = ["company_name", "role_type", "contact_email", "subject", "email_body", "personalization_details", "status"]
    temporary_file = f"{OUTPUT_FILE}.tmp"
    with open(temporary_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)
    os.replace(temporary_file, OUTPUT_FILE)

    success = sum(1 for r in results if r["status"] == "generated")
    if progress_callback:
        progress_callback({"completed": len(companies), "total": len(companies), "message": "Draft generation finished"})
    return {"total": len(results), "generated": success, "failed": len(results) - success}


def main():
    result = generate_drafts()
    print(f"\nDone! {result['generated']}/{result['total']} emails generated.")
    print(f"Review them at: {OUTPUT_FILE}")
    print("\nALWAYS review the emails before sending!")


if __name__ == "__main__":
    main()
