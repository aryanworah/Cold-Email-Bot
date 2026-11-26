"""
send.py — Reads output/emails.csv and sends emails via Gmail
in daily batches with delays to avoid spam detection.

Run ONLY after reviewing output/emails.csv carefully!
Run: python send.py
"""

import csv
import smtplib
import ssl
import time
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from config import GMAIL_ADDRESS, GMAIL_APP_PASSWORD, SENDER_NAME, EMAILS_PER_DAY, DELAY_BETWEEN_SENDS

INPUT_FILE  = os.path.join("output", "emails.csv")
SENT_LOG    = os.path.join("output", "sent_log.csv")


def clean_body(email_text: str) -> str:
    """Remove the Subject: line from the body before sending."""
    lines = email_text.splitlines()
    body_lines = [l for l in lines if not l.lower().startswith("subject:")]
    return "\n".join(body_lines).strip()


def send_email(smtp: smtplib.SMTP_SSL, to_addr: str, subject: str, body: str) -> bool:
    try:
        msg = MIMEMultipart("alternative")
        msg["From"]    = GMAIL_ADDRESS
        msg["To"]      = to_addr
        msg["Subject"] = subject

        msg.attach(MIMEText(body, "plain"))
        smtp.sendmail(GMAIL_ADDRESS, to_addr, msg.as_string())
        return True
    except Exception as e:
        print(f"    ✗ Send failed: {e}")
        return False


def load_already_sent() -> set:
    sent = set()
    if os.path.exists(SENT_LOG):
        with open(SENT_LOG, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                sent.add(row["contact_email"])
    return sent


def filter_unsent(rows: list, already_sent: set) -> list:
    """Return generated rows whose normalized recipient is not already logged."""
    normalized_sent = {address.strip().casefold() for address in already_sent if address.strip()}
    return [
        row for row in rows
        if row.get("contact_email", "").strip().casefold() not in normalized_sent
    ]


def append_log(row: dict):
    file_exists = os.path.exists(SENT_LOG)
    with open(SENT_LOG, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["company_name", "contact_email", "subject", "sent_at"])
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def get_send_preview():
    if not os.path.exists(INPUT_FILE):
        return {"ready": False, "message": "No drafts found. Generate drafts first.", "batch": [], "remaining": 0}

    with open(INPUT_FILE, newline="", encoding="utf-8") as f:
        all_rows = [r for r in csv.DictReader(f) if r.get("status") == "generated"]

    already_sent = load_already_sent()
    pending = filter_unsent(all_rows, already_sent)
    batch = pending[:EMAILS_PER_DAY]
    return {
        "ready": bool(batch),
        "message": "Ready to review the next batch." if batch else "No eligible unsent drafts.",
        "batch": [{"company_name": row.get("company_name", ""), "contact_email": row.get("contact_email", ""), "subject": row.get("subject", "")} for row in batch],
        "remaining": len(pending),
        "daily_limit": EMAILS_PER_DAY,
    }


def send_pending(confirm=False, progress_callback=None):
    """Send one daily batch, only after an explicit caller confirmation."""
    preview = get_send_preview()
    if not preview["ready"]:
        return {"sent": 0, "message": preview["message"]}
    if not confirm:
        return {"sent": 0, "message": "Sending requires explicit confirmation."}
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        raise RuntimeError("GMAIL_ADDRESS and GMAIL_APP_PASSWORD must be set in .env.")

    with open(INPUT_FILE, newline="", encoding="utf-8") as f:
        all_rows = [r for r in csv.DictReader(f) if r.get("status") == "generated"]
    pending = filter_unsent(all_rows, load_already_sent())
    batch = pending[:EMAILS_PER_DAY]

    context = ssl.create_default_context()
    sent_count = 0

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as smtp:
        smtp.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
        for i, row in enumerate(batch, 1):
            if progress_callback:
                progress_callback({"completed": i - 1, "total": len(batch), "sent": sent_count, "message": f"Sending to {row['company_name']}"})
            subject = row["subject"] or f"Internship Application — {SENDER_NAME or 'Applicant'}"
            body    = clean_body(row["email_body"])

            success = send_email(smtp, row["contact_email"], subject, body)

            if success:
                append_log({
                    "company_name":  row["company_name"],
                    "contact_email": row["contact_email"],
                    "subject":       subject,
                    "sent_at":       datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                })
                sent_count += 1

            if i < len(batch):
                time.sleep(DELAY_BETWEEN_SENDS)

    if progress_callback:
        progress_callback({"completed": len(batch), "total": len(batch), "sent": sent_count, "message": "Sending finished"})

    return {
        "sent": sent_count,
        "attempted": len(batch),
        "remaining": max(0, len(pending) - sent_count),
        "message": f"Sent {sent_count} of {len(batch)} emails.",
    }


def main():
    preview = get_send_preview()
    if not preview["ready"]:
        print(preview["message"])
        return
    print(f"Ready to send {len(preview['batch'])} emails today (limit: {EMAILS_PER_DAY}/day)")
    for row in preview["batch"]:
        print(f"  → {row['company_name']} <{row['contact_email']}>")
    confirm = input(f"\nType YES to send {len(preview['batch'])} emails: ").strip()
    result = send_pending(confirm=confirm.upper() == "YES")
    print(result["message"])


if __name__ == "__main__":
    main()
