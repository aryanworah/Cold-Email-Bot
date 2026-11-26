"""Validated AI-generated email drafts and company input checks."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class EmailDraft(BaseModel):
    """The structured response expected from the email generation model."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    subject: str = Field(min_length=3, max_length=180)
    email_body: str = Field(min_length=30, max_length=12000)
    company_name: str = Field(min_length=1, max_length=200)
    personalization_details: list[str] = Field(min_length=1, max_length=8)


class DraftValidationError(ValueError):
    """Raised when an LLM response is malformed or for the wrong company."""


REQUIRED_COMPANY_FIELDS = ("company_name", "domain", "role_type", "contact_email")


def validate_company(company: dict[str, Any]) -> None:
    missing = [
        field for field in REQUIRED_COMPANY_FIELDS
        if not str(company.get(field, "")).strip()
    ]
    if missing:
        raise ValueError(f"Missing required company information: {', '.join(missing)}")


def parse_email_draft(raw_response: str, expected_company: str) -> EmailDraft:
    """Parse and validate JSON returned by the model, including company identity."""
    try:
        draft = EmailDraft.model_validate_json(raw_response)
    except (ValidationError, ValueError) as exc:
        raise DraftValidationError(f"Invalid structured email response: {exc}") from exc

    if draft.company_name.casefold() != expected_company.strip().casefold():
        raise DraftValidationError(
            f"Model returned company {draft.company_name!r}; expected {expected_company!r}"
        )
    return draft
