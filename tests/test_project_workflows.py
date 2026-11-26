from datetime import datetime, timedelta

import pytest

from analytics import build_analytics
from daily_summary import categorize
from email_drafts import DraftValidationError, parse_email_draft, validate_company
from follow_up import get_eligible
from generate import generate_email_with_retry
from send import filter_unsent


def test_email_generation_output_is_validated_structured_json():
    raw = '{"subject":"Data internship","email_body":"Hello team, I am writing to ask about internship opportunities at Acme and share relevant project experience.","company_name":"Acme","personalization_details":["Acme builds data tools","My analytics project is relevant"]}'
    class Client:
        class Chat:
            class Completions:
                calls = []

                @classmethod
                def create(cls, **kwargs):
                    cls.calls.append(kwargs)
                    class Message:
                        content = raw
                    class Choice:
                        message = Message()
                    class Response:
                        choices = [Choice()]
                    return Response()
            completions = Completions()
        chat = Chat()

    draft = generate_email_with_retry(Client(), {
        "company_name": "Acme", "domain": "data tools", "role_type": "data",
        "contact_email": "hr@acme.example", "notes": "Builds analytics platforms",
    })

    assert draft.company_name == "Acme"
    assert draft.subject == "Data internship"
    assert len(draft.personalization_details) == 2
    response_format = Client.Chat.Completions.calls[0]["response_format"]
    assert response_format == {"type": "json_object"}
    assert Client.Chat.Completions.calls[0]["max_tokens"] >= 1000


def test_malformed_or_wrong_company_ai_output_is_rejected():
    with pytest.raises(DraftValidationError):
        parse_email_draft('{"subject":"Hi"}', "Acme")
    with pytest.raises(DraftValidationError, match="expected"):
        parse_email_draft(
            '{"subject":"Hi there","email_body":"A sufficiently long email body for this test case.","company_name":"Other","personalization_details":["detail"]}',
            "Acme",
        )


def test_missing_company_information_is_reported():
    with pytest.raises(ValueError, match="domain, role_type, contact_email"):
        validate_company({"company_name": "Acme"})


def test_duplicate_email_prevention_normalizes_addresses():
    rows = [
        {"contact_email": " Person@Example.com ", "status": "generated"},
        {"contact_email": "other@example.com", "status": "generated"},
    ]

    pending = filter_unsent(rows, {"person@example.com"})

    assert [row["contact_email"] for row in pending] == ["other@example.com"]


def test_bounce_classification():
    category, _ = categorize(
        "Delivery Status Notification (Failure)",
        "The address recipient@company.example could not be found.",
        "mailer-daemon@googlemail.com",
    )

    assert category == "BOUNCED"


def test_follow_up_eligibility_respects_age_status_and_duplicate_log():
    old = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
    recent = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
    sent = [
        {"company_name": "Eligible", "contact_email": "a@example.com", "subject": "Hello", "sent_at": old},
        {"company_name": "Recent", "contact_email": "b@example.com", "subject": "Hello", "sent_at": recent},
        {"company_name": "Positive", "contact_email": "c@example.com", "subject": "Hello", "sent_at": old},
        {"company_name": "Already followed", "contact_email": "d@example.com", "subject": "Hello", "sent_at": old},
        {"company_name": "Unknown reply", "contact_email": "e@example.com", "subject": "Hello", "sent_at": old},
    ]
    summary = [
        {"contact_email": "a@example.com", "status": "NO_REPLY"},
        {"contact_email": "b@example.com", "status": "NO_REPLY"},
        {"contact_email": "c@example.com", "status": "POSITIVE"},
        {"contact_email": "e@example.com", "status": "UNKNOWN_REPLY"},
    ]

    eligible = get_eligible(sent, summary, {"d@example.com"})

    assert [row["contact_email"] for row in eligible] == ["a@example.com"]


def test_analytics_dashboard_metrics_are_derived_from_csv_logs(tmp_path):
    (tmp_path / "emails.csv").write_text(
        "company_name,role_type,contact_email,status\n"
        "Acme,data,hr@acme.example,generated\n"
        "Beta,swe,hr@beta.example,failed\n",
        encoding="utf-8",
    )
    (tmp_path / "sent_log.csv").write_text(
        "company_name,contact_email,subject,sent_at\n"
        "Acme,hr@acme.example,Data role,2026-01-01 10:00:00\n"
        "Beta,hr@beta.example,SWE role,2026-01-02 10:00:00\n",
        encoding="utf-8",
    )
    (tmp_path / "daily_summary.csv").write_text(
        "company_name,contact_email,status\n"
        "Acme,hr@acme.example,POSITIVE\n"
        "Beta,hr@beta.example,BOUNCED\n",
        encoding="utf-8",
    )
    (tmp_path / "followup_log.csv").write_text(
        "company_name,contact_email,subject,sent_at\n"
        "Acme,hr@acme.example,Re: Data role,2026-01-10 10:00:00\n",
        encoding="utf-8",
    )

    data = build_analytics(tmp_path)

    assert data["metrics"] == {
        "emails_generated": 1,
        "emails_sent": 2,
        "positive_responses": 1,
        "positive_response_rate": 50.0,
        "bounces": 1,
        "bounce_rate": 50.0,
        "followups_sent": 1,
    }
    assert len(data["companies"]) == 2
