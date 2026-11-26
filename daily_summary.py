"""
daily_summary.py — Scans your Gmail for replies and bounces to all
sent cold emails, categorizes each response, and produces a summary
sheet at output/daily_summary.csv

Run any time after sending:  python daily_summary.py
"""

import imaplib
import email
import csv
import os
import re
from datetime import datetime, timedelta
from email.header import decode_header
from config import GMAIL_ADDRESS, GMAIL_APP_PASSWORD

SENT_LOG     = os.path.join("output", "sent_log.csv")
SUMMARY_FILE = os.path.join("output", "daily_summary.csv")

# ── Response category keywords ──────────────────────────────────────────────

BOUNCE_SENDERS = ["mailer-daemon", "postmaster"]
BOUNCE_SUBJECTS = [
    "delivery status notification", "mail delivery failed",
    "delivery failure", "undeliverable", "returned mail",
    "delivery has failed", "message not delivered",
]

PORTAL_KEYWORDS = [
    "apply on our", "apply through our", "apply via", "apply at",
    "please visit", "our careers page", "careers portal",
    "application portal", "submit your application", "apply online",
    "apply here", "job portal", "recruitment portal",
    "apply directly", "our website", "career site",
]

REFERRAL_KEYWORDS = [
    "referral", "referred by", "only through referral",
    "employee referral", "internal referral", "referred candidate",
    "via referral only", "require a referral",
]

POSITIVE_KEYWORDS = [
    "interested", "tell me more", "let's connect", "let us connect",
    "would like to", "schedule a call", "set up a call", "your profile",
    "looks good", "impressive", "shortlisted", "next steps",
    "interview", "opportunity", "forward your", "send your resume",
    "share your resume", "we'd like", "we would like",
]

AUTO_REPLY_KEYWORDS = [
    "out of office", "on leave", "away from", "will be back",
    "auto-reply", "automatic reply", "thank you for your email",
    "thank you for reaching out", "we have received your",
    "will get back to you", "i am currently", "i'll be back",
]

# ────────────────────────────────────────────────────────────────────────────

def decode_str(s):
    if s is None:
        return ""
    parts = decode_header(s)
    result = []
    for part, enc in parts:
        if isinstance(part, bytes):
            result.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            result.append(str(part))
    return " ".join(result).strip()


def get_body(msg) -> str:
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                try:
                    body += part.get_payload(decode=True).decode("utf-8", errors="replace")
                except Exception:
                    pass
    else:
        try:
            body = msg.get_payload(decode=True).decode("utf-8", errors="replace")
        except Exception:
            body = str(msg.get_payload())
    return body[:2000]  # cap at 2000 chars for readability


def categorize(subject: str, body: str, from_addr: str) -> tuple:
    """
    Returns (category, short_summary)
    Categories: BOUNCED | PORTAL_REDIRECT | REFERRAL_ONLY |
                AUTO_REPLY | POSITIVE | UNKNOWN_REPLY
    """
    sl = subject.lower()
    bl = body.lower()
    fl = from_addr.lower()

    # Bounce — check sender and subject
    if any(kw in fl for kw in BOUNCE_SENDERS) or any(kw in sl for kw in BOUNCE_SUBJECTS):
        addr = extract_failed_address(body)
        return "BOUNCED", f"Email address invalid — {addr}" if addr else "Email address invalid"

    # Auto-reply
    if any(kw in bl or kw in sl for kw in AUTO_REPLY_KEYWORDS):
        snippet = next((line.strip() for line in body.splitlines() if line.strip()), "")
        return "AUTO_REPLY", snippet[:120]

    # Portal redirect
    if any(kw in bl for kw in PORTAL_KEYWORDS):
        snippet = next((line.strip() for line in body.splitlines()
                        if any(kw in line.lower() for kw in PORTAL_KEYWORDS)), "")
        return "PORTAL_REDIRECT", snippet[:120]

    # Referral only
    if any(kw in bl for kw in REFERRAL_KEYWORDS):
        snippet = next((line.strip() for line in body.splitlines()
                        if any(kw in line.lower() for kw in REFERRAL_KEYWORDS)), "")
        return "REFERRAL_ONLY", snippet[:120]

    # Positive / interested
    if any(kw in bl for kw in POSITIVE_KEYWORDS):
        snippet = next((line.strip() for line in body.splitlines() if line.strip()), "")
        return "POSITIVE", snippet[:120]

    # Anything else that came back
    snippet = next((line.strip() for line in body.splitlines() if line.strip()), "")
    return "UNKNOWN_REPLY", snippet[:120]


def extract_failed_address(body: str) -> str:
    patterns = [
        r"(?:to|for|address|recipient)[:\s]+([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})",
        r"<([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})>",
        r"([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})",
    ]
    for pattern in patterns:
        match = re.search(pattern, body, re.IGNORECASE)
        if match:
            addr = match.group(1).lower()
            if addr != GMAIL_ADDRESS.lower():
                return addr
    return ""


def load_sent_log() -> list:
    if not os.path.exists(SENT_LOG):
        return []
    with open(SENT_LOG, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def get_company_for_email(sent_rows: list, email_addr: str) -> str:
    for row in sent_rows:
        if row["contact_email"].lower() == email_addr.lower():
            return row["company_name"]
    return "Unknown"


def scan_gmail(sent_rows: list) -> dict:
    """
    Scans Gmail inbox for replies/bounces to our sent emails.
    Returns dict keyed by contact_email with response info.
    """
    sent_emails = {row["contact_email"].lower() for row in sent_rows}
    sent_domains = {e.split("@")[1] for e in sent_emails if "@" in e}
    responses = {}

    print("Connecting to Gmail via IMAP...")
    mail = imaplib.IMAP4_SSL("imap.gmail.com")
    mail.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
    mail.select("inbox")

    # Search last 30 days
    since_date = (datetime.now() - timedelta(days=30)).strftime("%d-%b-%Y")

    print("Scanning inbox...")
    _, data = mail.search(None, f'(SINCE "{since_date}")')
    msg_ids = data[0].split()
    print(f"Found {len(msg_ids)} emails to scan...")

    for msg_id in msg_ids:
        try:
            _, msg_data = mail.fetch(msg_id, "(RFC822)")
            msg = email.message_from_bytes(msg_data[0][1])

            from_raw  = decode_str(msg.get("From", ""))
            subject   = decode_str(msg.get("Subject", ""))
            body      = get_body(msg)
            from_addr = from_raw.lower()

            # Is it a bounce?
            is_bounce = (
                any(kw in from_addr for kw in BOUNCE_SENDERS) or
                any(kw in subject.lower() for kw in BOUNCE_SUBJECTS)
            )

            # Is it a reply from one of our target domains?
            from_domain = ""
            domain_match = re.search(r"@([\w.\-]+)", from_addr)
            if domain_match:
                from_domain = domain_match.group(1)

            if not is_bounce and from_domain not in sent_domains:
                continue  # not related to our outreach

            category, summary = categorize(subject, body, from_addr)

            # For bounces, extract the failed address
            if is_bounce:
                failed_addr = extract_failed_address(body)
                if failed_addr and failed_addr in sent_emails:
                    responses[failed_addr] = {
                        "category": category,
                        "summary":  summary,
                        "from":     from_raw,
                        "subject":  subject,
                    }
            else:
                # Match reply to a sent email by domain
                for sent_email in sent_emails:
                    if sent_email.split("@")[1] == from_domain:
                        responses[sent_email] = {
                            "category": category,
                            "summary":  summary,
                            "from":     from_raw,
                            "subject":  subject,
                        }
        except Exception:
            continue

    mail.logout()
    return responses


def build_summary(sent_rows: list, responses: dict) -> list:
    rows = []
    for row in sent_rows:
        addr = row["contact_email"].lower()
        resp = responses.get(addr)
        rows.append({
            "company_name":   row["company_name"],
            "contact_email":  row["contact_email"],
            "sent_at":        row.get("sent_at", ""),
            "status":         resp["category"] if resp else "NO_REPLY",
            "reply_summary":  resp["summary"]  if resp else "—",
            "reply_from":     resp["from"]     if resp else "—",
            "reply_subject":  resp["subject"]  if resp else "—",
            "action_needed":  action_needed(resp["category"] if resp else "NO_REPLY"),
        })
    # Sort: POSITIVE first, then BOUNCED, then rest
    order = {"POSITIVE": 0, "BOUNCED": 1, "PORTAL_REDIRECT": 2,
             "REFERRAL_ONLY": 3, "AUTO_REPLY": 4, "NO_REPLY": 5, "UNKNOWN_REPLY": 6}
    rows.sort(key=lambda r: order.get(r["status"], 9))
    return rows


def action_needed(category: str) -> str:
    return {
        "POSITIVE":        "REPLY ASAP — they're interested!",
        "BOUNCED":         "Fix email in companies.csv and resend",
        "PORTAL_REDIRECT": "Apply on their careers portal",
        "REFERRAL_ONLY":   "Find an employee referral on LinkedIn",
        "AUTO_REPLY":      "Wait and follow up in 5-7 days",
        "NO_REPLY":        "Follow up in 7 days",
        "UNKNOWN_REPLY":   "Read reply manually and decide",
    }.get(category, "Review manually")


def print_summary(rows: list):
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    total = len(rows)
    print(f"\n{'='*55}")
    print(f"  OUTREACH SUMMARY — {datetime.now().strftime('%d %b %Y')}")
    print(f"{'='*55}")
    print(f"  Total emails sent:     {total}")
    print(f"  Replies received:      {total - counts.get('NO_REPLY', 0)}")
    print(f"{'─'*55}")
    emoji = {
        "POSITIVE":        "🟢",
        "BOUNCED":         "🔴",
        "PORTAL_REDIRECT": "🔵",
        "REFERRAL_ONLY":   "🟡",
        "AUTO_REPLY":      "⚪",
        "NO_REPLY":        "⬛",
        "UNKNOWN_REPLY":   "🟠",
    }
    for status, count in sorted(counts.items(), key=lambda x: x[1], reverse=True):
        print(f"  {emoji.get(status,'  ')} {status:<20} {count}")
    print(f"{'='*55}\n")

    positives = [r for r in rows if r["status"] == "POSITIVE"]
    if positives:
        print("🟢 POSITIVE REPLIES — respond to these first:")
        for r in positives:
            print(f"   → {r['company_name']} ({r['contact_email']})")
            print(f"     {r['reply_summary']}")
        print()

    bounced = [r for r in rows if r["status"] == "BOUNCED"]
    if bounced:
        print("🔴 BOUNCED — fix these emails in companies.csv:")
        for r in bounced:
            print(f"   ✗ {r['company_name']} — {r['contact_email']}")
        print()


def main():
    os.makedirs("output", exist_ok=True)

    sent_rows = load_sent_log()
    if not sent_rows:
        print("No sent emails found in output/sent_log.csv yet.")
        print("Run send.py first, then come back.")
        return

    print(f"Loaded {len(sent_rows)} sent emails from sent_log.csv")

    responses = scan_gmail(sent_rows)
    summary_rows = build_summary(sent_rows, responses)

    # Write CSV
    fieldnames = ["company_name", "contact_email", "sent_at", "status",
                  "reply_summary", "reply_from", "reply_subject", "action_needed"]
    with open(SUMMARY_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summary_rows)

    print_summary(summary_rows)
    print(f"Full summary saved to: {SUMMARY_FILE}")
    print(f"Open it in Excel/Google Sheets for the complete picture.\n")


if __name__ == "__main__":
    main()
