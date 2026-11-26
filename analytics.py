"""Read-only analytics assembled from the existing CSV workflow data."""

import csv
from collections import Counter
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "output"


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _key(email: str) -> str:
    return email.strip().casefold()


def build_analytics(output_dir: Path = OUTPUT_DIR) -> dict[str, Any]:
    drafts = read_csv(output_dir / "emails.csv")
    sent = read_csv(output_dir / "sent_log.csv")
    summaries = read_csv(output_dir / "daily_summary.csv")
    followups = read_csv(output_dir / "followup_log.csv")

    sent_by_email = {_key(row.get("contact_email", "")): row for row in sent}
    status_by_email = {
        _key(row.get("contact_email", "")): row
        for row in summaries if row.get("contact_email", "").strip()
    }

    companies: dict[str, dict[str, Any]] = {}
    for draft in drafts:
        name = draft.get("company_name", "").strip() or "Unknown company"
        contact = draft.get("contact_email", "").strip()
        key = _key(contact) or name.casefold()
        record = companies.setdefault(key, {
            "company_name": name,
            "contact_email": contact,
            "role_type": draft.get("role_type", ""),
            "status": "GENERATED" if draft.get("status") == "generated" else "DRAFT_FAILED",
            "sent_at": "",
            "reply_summary": "",
            "action_needed": "",
        })
        sent_record = sent_by_email.get(_key(contact))
        summary = status_by_email.get(_key(contact))
        if sent_record:
            record["status"] = (summary or {}).get("status") or "SENT"
            record["sent_at"] = sent_record.get("sent_at", "")
        if summary:
            record["reply_summary"] = summary.get("reply_summary", "")
            record["action_needed"] = summary.get("action_needed", "")

    # Include sent records whose original draft was removed or imported separately.
    for key, sent_record in sent_by_email.items():
        if key not in companies:
            summary = status_by_email.get(key, {})
            companies[key] = {
                "company_name": sent_record.get("company_name", "Unknown company"),
                "contact_email": sent_record.get("contact_email", ""),
                "role_type": "",
                "status": summary.get("status") or "SENT",
                "sent_at": sent_record.get("sent_at", ""),
                "reply_summary": summary.get("reply_summary", ""),
                "action_needed": summary.get("action_needed", ""),
            }

    statuses = Counter(row["status"] for row in companies.values())
    generated_count = sum(1 for row in drafts if row.get("status") == "generated")
    sent_count = len(sent)
    positive_count = sum(1 for row in summaries if row.get("status") == "POSITIVE")
    bounce_count = sum(1 for row in summaries if row.get("status") == "BOUNCED")

    return {
        "metrics": {
            "emails_generated": generated_count,
            "emails_sent": sent_count,
            "positive_responses": positive_count,
            "positive_response_rate": round(positive_count / sent_count * 100, 1) if sent_count else 0,
            "bounces": bounce_count,
            "bounce_rate": round(bounce_count / sent_count * 100, 1) if sent_count else 0,
            "followups_sent": len(followups),
        },
        "status_breakdown": [
            {"status": status, "count": count}
            for status, count in sorted(statuses.items(), key=lambda item: (-item[1], item[0]))
        ],
        "companies": sorted(
            companies.values(), key=lambda item: (item["company_name"].casefold(), item["contact_email"].casefold())
        ),
    }
