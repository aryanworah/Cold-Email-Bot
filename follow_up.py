"""
follow_up.py — Finds all emails with NO_REPLY older than 7 days,
generates a short follow-up using Groq, and sends them via Gmail.

Run after daily_summary.py:  python follow_up.py
"""

import csv
import os
import re
import smtplib
import ssl
import time
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from groq import Groq
from config import (GROQ_API_KEY, MODEL, GMAIL_ADDRESS, GMAIL_APP_PASSWORD,
                    SENDER_NAME, SENDER_EMAIL, PROFILE, EMAILS_PER_DAY,
                    DELAY_BETWEEN_SENDS)

SENT_LOG      = os.path.join("output", "sent_log.csv")
SUMMARY_FILE  = os.path.join("output", "daily_summary.csv")
FOLLOWUP_LOG  = os.path.join("output", "followup_log.csv")
EMAILS_CSV    = os.path.join("output", "emails.csv")

FOLLOWUP_WAIT_DAYS = 7   # days to wait before following up


def load_csv(path: str) -> list:
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def already_followed_up() -> set:
    """Returns set of contact_emails that already got a follow-up."""
    rows = load_csv(FOLLOWUP_LOG)
    return {r["contact_email"].lower() for r in rows}


def get_original_email_body(contact_email: str) -> str:
    """Pull the original email body from emails.csv for context."""
    rows = load_csv(EMAILS_CSV)
    for row in rows:
        if row["contact_email"].lower() == contact_email.lower():
            # Strip subject line, return just body
            lines = row["email_body"].splitlines()
            body_lines = [l for l in lines if not l.lower().startswith("subject:")]
            return "\n".join(body_lines).strip()
    return ""


def get_eligible(sent_rows: list, summary_rows: list, done: set) -> list:
    """
    Returns sent emails eligible for follow-up:
    - Status is NO_REPLY or AUTO_REPLY in daily_summary
    - Sent more than FOLLOWUP_WAIT_DAYS ago
    - Not already followed up
    """
    # Build status lookup from summary
    status_map = {}
    for row in summary_rows:
        status_map[row["contact_email"].lower()] = row["status"]

    # Only confirmed no-response/auto-reply records are eligible. Unknown replies
    # require human review and should not trigger an automated follow-up.
    eligible_statuses = {"NO_REPLY", "AUTO_REPLY"}

    eligible = []
    cutoff = datetime.now() - timedelta(days=FOLLOWUP_WAIT_DAYS)

    for row in sent_rows:
        addr = row["contact_email"].lower()

        if addr in done:
            continue

        status = status_map.get(addr, "NO_REPLY")
        if status not in eligible_statuses:
            continue

        # Check if enough time has passed
        try:
            sent_at = datetime.strptime(row["sent_at"], "%Y-%m-%d %H:%M:%S")
        except Exception:
            continue

        if sent_at > cutoff:
            continue

        eligible.append({
            "company_name":  row["company_name"],
            "contact_email": row["contact_email"],
            "subject":       row.get("subject", ""),
            "sent_at":       row["sent_at"],
            "status":        status,
        })

    return eligible


def build_followup_prompt(company: dict, original_body: str) -> str:
    days_ago = (datetime.now() - datetime.strptime(
        company["sent_at"], "%Y-%m-%d %H:%M:%S")).days

    return f"""You are helping {SENDER_NAME} write a short follow-up to a cold internship email that got no reply.

SENDER PROFILE:
{PROFILE}

ORIGINAL EMAIL SENT {days_ago} DAYS AGO:
{original_body}

INSTRUCTIONS:
- Write ONLY the follow-up email body (no subject line)
- Maximum 3 sentences — short and respectful, not pushy
- Acknowledge you sent an email previously
- Restate your interest in one line
- End with a simple question like "Would you have 10 minutes for a quick call?"
- Do not repeat the entire original email
- Tone: warm, confident, zero desperation
- Sign off as {SENDER_NAME}; use only contact details included in the sender profile.

Output ONLY the email body. No commentary, no markdown.
"""


def generate_followup_with_retry(client, company: dict, original_body: str) -> str:
    prompt = build_followup_prompt(company, original_body)
    max_retries = 5

    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            err = str(e)
            if "429" in err or "rate_limit" in err.lower():
                wait = 30
                match = re.search(r"try again in ([0-9.]+)s", err)
                if match:
                    wait = int(float(match.group(1))) + 3
                print(f"\n    Waiting {wait}s (rate limit, attempt {attempt+1}/{max_retries})...",
                      end=" ", flush=True)
                time.sleep(wait)
            else:
                raise

    raise Exception("Max retries exceeded.")


def send_email(smtp, to_addr: str, subject: str, body: str) -> bool:
    try:
        msg = MIMEMultipart("alternative")
        msg["From"]    = GMAIL_ADDRESS
        msg["To"]      = to_addr
        msg["Subject"] = f"Re: {subject}" if not subject.lower().startswith("re:") else subject
        msg.attach(MIMEText(body, "plain"))
        smtp.sendmail(GMAIL_ADDRESS, to_addr, msg.as_string())
        return True
    except Exception as e:
        print(f"    Send failed: {e}")
        return False


def append_followup_log(row: dict):
    file_exists = os.path.exists(FOLLOWUP_LOG)
    with open(FOLLOWUP_LOG, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["company_name", "contact_email", "subject", "sent_at"])
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def main():
    if not GROQ_API_KEY or not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        print("Set GROQ_API_KEY, GMAIL_ADDRESS, and GMAIL_APP_PASSWORD in .env first.")
        return
    if not SENDER_NAME or not SENDER_EMAIL or "[" in PROFILE or "]" in PROFILE:
        print("Set your sender name and email in .env, then replace the profile placeholders in config.py.")
        return
    os.makedirs("output", exist_ok=True)

    sent_rows    = load_csv(SENT_LOG)
    summary_rows = load_csv(SUMMARY_FILE)
    done         = already_followed_up()

    if not sent_rows:
        print("No sent emails found. Run send.py first.")
        return

    if not summary_rows:
        print("No summary found. Run daily_summary.py first.")
        return

    eligible = get_eligible(sent_rows, summary_rows, done)

    if not eligible:
        print(f"No follow-ups due yet.")
        print(f"(Criteria: NO_REPLY or AUTO_REPLY, sent >{FOLLOWUP_WAIT_DAYS} days ago, not yet followed up)")
        return

    print(f"Found {len(eligible)} emails eligible for follow-up:\n")
    for e in eligible:
        days_ago = (datetime.now() - datetime.strptime(e["sent_at"], "%Y-%m-%d %H:%M:%S")).days
        print(f"  → {e['company_name']} ({e['contact_email']}) — sent {days_ago} days ago, status: {e['status']}")

    # Respect daily limit
    batch = eligible[:EMAILS_PER_DAY]
    if len(eligible) > EMAILS_PER_DAY:
        print(f"\nSending {len(batch)} today (daily limit). {len(eligible)-len(batch)} will go tomorrow.")

    confirm = input(f"\nType YES to generate and send {len(batch)} follow-up emails: ").strip()
    if confirm.upper() != "YES":
        print("Aborted.")
        return

    print("\nGenerating follow-up emails...\n")
    groq_client = Groq(api_key=GROQ_API_KEY)

    # Generate all follow-ups first
    followups = []
    for i, company in enumerate(batch, 1):
        print(f"[{i}/{len(batch)}] Generating for {company['company_name']}...", end=" ", flush=True)
        try:
            original = get_original_email_body(company["contact_email"])
            body = generate_followup_with_retry(groq_client, company, original)
            followups.append({**company, "body": body})
            print("done")
        except Exception as e:
            print(f"FAILED: {e}")
        if i < len(batch):
            time.sleep(3)

    if not followups:
        print("No follow-ups generated successfully.")
        return

    # Send them
    print(f"\nSending {len(followups)} follow-up emails...\n")
    context = ssl.create_default_context()
    sent_count = 0

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as smtp:
        smtp.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)

        for i, fu in enumerate(followups, 1):
            print(f"[{i}/{len(followups)}] {fu['company_name']} ({fu['contact_email']})...", end=" ", flush=True)
            success = send_email(smtp, fu["contact_email"], fu["subject"], fu["body"])

            if success:
                print("sent")
                append_followup_log({
                    "company_name":  fu["company_name"],
                    "contact_email": fu["contact_email"],
                    "subject":       f"Re: {fu['subject']}",
                    "sent_at":       datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                })
                sent_count += 1

            if i < len(followups):
                print(f"    Waiting {DELAY_BETWEEN_SENDS}s...")
                time.sleep(DELAY_BETWEEN_SENDS)

    remaining = len(eligible) - sent_count
    print(f"\nDone! {sent_count}/{len(followups)} follow-ups sent.")
    print(f"Logged to: {FOLLOWUP_LOG}")
    if remaining > 0:
        print(f"Run again tomorrow for the remaining {remaining}.")


if __name__ == "__main__":
    main()
