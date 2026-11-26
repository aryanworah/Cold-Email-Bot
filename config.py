"""Shared runtime settings. Personalize the profile before generating drafts."""

import os

from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()

GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS", "").strip()
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "")

SENDER_NAME = os.getenv("SENDER_NAME", "").strip()
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "").strip()

EMAILS_PER_DAY = 20
DELAY_BETWEEN_SENDS = 45

# Replace these neutral placeholders with your own details before generating.
PROFILE = """
Name: [Set SENDER_NAME in .env]
Email: [Set SENDER_EMAIL in .env]
Education: [Add your education]
Experience: [Add relevant experience, if applicable]
Projects: [Add projects and accurate outcomes]
Skills: [Add relevant skills]
Additional contact links: [Add links you want included, or remove this line]
""".strip()

ROLE_PROJECTS = {
    "ml_ai": ["Relevant machine learning and AI projects listed in the sender profile"],
    "swe": ["Relevant software engineering projects listed in the sender profile"],
    "data": ["Relevant data projects listed in the sender profile"],
}
