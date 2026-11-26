# 📬 Cold Email Bot

> AI-powered cold email automation for internship and job outreach — runs locally from your terminal.

---

## What it does

Reads a list of target companies, generates a **personalized cold email for each one** using your resume and projects as context, sends them via your Gmail in daily batches, tracks replies and bounces, and automatically follows up on no-replies after 7 days.

Built for students and job seekers who want to reach out to 50+ companies without writing 50 different emails manually.

---

## Features

- 🤖 **AI-generated emails** — personalized per company using a configurable Groq model (GPT OSS 20B by default)
- 📤 **Automated sending** — batches of 20/day via Gmail to stay under spam thresholds
- 📊 **Reply tracking** — scans your inbox and categorizes every response (positive, bounced, portal redirect, referral only, auto-reply, no reply)
- 🔁 **Follow-up automation** — sends a short follow-up to no-replies after 7 days
- 🔒 **Secret-safe** — credentials stored in `.env`, never hardcoded
- 📈 **Local analytics dashboard** — JavaScript dashboard for campaign metrics and company status
- ✅ **Validated AI drafts** — structured JSON validated with Pydantic before it is saved
- 🧪 **Automated tests** — pytest coverage for generation data, validation, deduplication, bounces, and follow-ups

---

## Project Structure

```
cold-email-bot/
├── .vscode/settings.json ← hides generated files from Explorer
├── frontend/             ← React components, Vite config, npm dependencies
├── tests/                ← pytest workflow tests
├── analytics.py          ← derives dashboard metrics from CSV files
├── config.py             ← profile, API credentials, and settings
├── dashboard_server.py   ← local read-only Python REST API
├── email_drafts.py       ← Pydantic draft schema and input validation
├── generate.py           ← generates drafts with Groq
├── send.py               ← sends reviewed drafts via Gmail
├── daily_summary.py      ← scans inbox for replies and bounces
├── follow_up.py          ← sends eligible follow-ups
├── companies.csv         ← target company list
├── output/               ← generated drafts and outreach history
├── requirements.txt      ← Python runtime dependencies
├── requirements-dev.txt  ← pytest development dependency
└── env.example           ← environment-variable template
```

---

## Setup

### 1. Clone the repo
```bash
git clone <your-repository-url>
cd <your-repository-folder>
```

### 2. Install dependencies
```bash
python -m pip install -r requirements.txt
```

Install Node.js 20.19+ (or 22.12+) and the React frontend packages:

```bash
cd frontend
npm install
cd ..
```

### 3. Get a free Groq API key
- Go to [console.groq.com](https://console.groq.com)
- Sign up → API Keys → Create API key (no credit card needed)

### 4. Set up Gmail App Password
- Go to [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
- 2-Step Verification must be ON
- Create an App Password → copy the 16-character code

### 5. Create your `.env` file
```bash
cp env.example .env
```
Fill in your values:
```
GROQ_API_KEY=your_groq_key_here
GROQ_MODEL=openai/gpt-oss-20b
GMAIL_ADDRESS=your_gmail_address
GMAIL_APP_PASSWORD=your_gmail_app_password
SENDER_NAME=Your Name
SENDER_EMAIL=your_email_address
```

### 6. Update your profile
Replace the neutral `PROFILE` placeholders in `config.py` with your own accurate education, experience, project, and skills details. Adjust `ROLE_PROJECTS` to match your background. Generation stops until you provide `SENDER_NAME`, `SENDER_EMAIL`, and a completed profile. Never put real credentials in `env.example`.

### 7. Add your target companies
Edit `companies.csv`. Each row needs:

| Column | Description |
|---|---|
| `company_name` | Company name |
| `domain` | What they work on |
| `role_type` | `ml_ai`, `swe`, or `data` |
| `contact_email` | HR/tech team email |
| `notes` | Specific detail about the company |

---

## Usage

### Generate emails
```bash
python generate.py
```
Writes personalized emails for every company in `companies.csv` → saved to `output/emails.csv`.
**Always review this file before sending.**

### Send emails
```bash
python send.py
```
Sends 20 emails per day with 45s gaps between sends. Tracks everything in `output/sent_log.csv`. Safe to re-run — never double-sends.

### Check replies and bounces
```bash
python daily_summary.py
```
Scans your Gmail inbox and categorizes every response:

| Status | Meaning |
|---|---|
| 🟢 POSITIVE | They're interested — reply ASAP |
| 🔴 BOUNCED | Invalid email — fix in companies.csv |
| 🔵 PORTAL_REDIRECT | "Apply on our portal" |
| 🟡 REFERRAL_ONLY | "Only via referral" |
| ⚪ AUTO_REPLY | Out of office |
| ⬛ NO_REPLY | Nothing back yet |

Saves full report to `output/daily_summary.csv`.

### Send follow-ups
```bash
python follow_up.py
```
Finds all NO_REPLY emails older than 7 days and sends a short 3-line follow-up. Skips bounced, positive, and portal-redirect companies automatically.

Only `NO_REPLY` and `AUTO_REPLY` records are eligible; unknown replies require manual review. Follow-up prompts currently remain plain text and use the original subject for the reply subject.

### Structured AI drafts

The generator asks Groq for a JSON object containing `subject`, `email_body`, `company_name`, and `personalization_details`. Pydantic validates field types, lengths, and that the returned company matches the requested company. If parsing or validation fails, generation retries once with the validation error; a second failure is recorded as a failed row and is not sendable.

### Open the analytics dashboard

Run the backend API and React development server in two VS Code terminals. From the project root, start the Python API in terminal 1:

```bash
python dashboard_server.py
```

In terminal 2, start React with Vite:

```bash
cd frontend
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). The React app calls the Python REST API through Vite's development proxy. The dashboard refreshes analytics every 30 seconds and provides searchable company status. Its **Drafts & sending** panel can run Groq generation, display each generated email for review, show the next Gmail batch, and send only after a second confirmation. The API endpoints are `/api/analytics`, `/api/drafts`, `/api/send-preview`, `POST /api/generate`, and `POST /api/send`. Generation and send operations run in the Python backend, so Groq and Gmail secrets stay in `.env` and never enter browser code. The API binds only to loopback. Positive response and bounce rates use logged initial sends as their denominator. For a production bundle, run `cd frontend; npm run build`; `python dashboard_server.py` can serve that build as well as the API.

To use the workflow from the UI, configure `GROQ_API_KEY` in `.env` and update your own profile and target companies first. Start the Python API and Vite frontend as described above. Click **Generate drafts**, review the expanded draft rows, then choose **Review send batch**. Confirm the recipients and select **Confirm and send** only after checking the list. Sending requires `GMAIL_ADDRESS` and a Gmail App Password in `.env`; the backend limits each batch to `EMAILS_PER_DAY` and skips addresses already in `output/sent_log.csv`.

### Run automated tests

Install development dependencies and run pytest:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Tests use local data and do not call Groq or Gmail.

---

## Weekly Workflow

```
Day 0    →  python generate.py
Day 0    →  python send.py         (batch 1: companies 1-20)
Day 1    →  python send.py         (batch 2: companies 21-40)
Day 2    →  python send.py         (batch 3: companies 41-49)

Anytime  →  python daily_summary.py

Day 7+   →  python follow_up.py
```

---

## Cost

Groq access, quotas, and pricing depend on the selected model and account tier; check [Groq's current model pricing](https://console.groq.com/docs/models) before generating a large batch. Stay on the provider's Free tier if you want to avoid API charges. Gmail SMTP may be available at no additional cost for personal Gmail accounts, subject to Google's sending limits.

---

## Notes

- Keep `EMAILS_PER_DAY` at 20 or below to avoid Gmail spam flags
- Enable IMAP in Gmail settings for `daily_summary.py` to work (Settings → See all settings → Forwarding and POP/IMAP → Enable IMAP)
- The `output/` folder is gitignored — your generated emails and sent logs stay local
- Never commit your `.env` file

---

## Tech Stack

Python REST API · React · JavaScript · Vite · Pydantic · pytest · Groq API (GPT OSS 20B by default) · Gmail SMTP + IMAP · CSV

