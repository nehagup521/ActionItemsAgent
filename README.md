# Personal Meeting Action Items Agent

A local tool that turns a pasted meeting transcript into a formatted action-items
email. Paste the transcript, enter a title, click one button — the agent cleans
the transcript, extracts action items with owners via Claude, shows them for
review, and emails a summary.

Runs entirely on your machine. No transcripts are stored to disk.

## Project structure

```
action-items-agent/
├── app.py                          # Streamlit UI — main entry point
├── config.py                       # Email + Claude settings, default recipient
├── .env.example                    # Template for secrets (copy to .env)
├── requirements.txt
├── skills/
│   ├── transcript_cleaner.py       # VTT stripping + preprocessing
│   ├── action_item_extractor.py    # Claude API call + JSON parsing
│   └── email_sender.py             # SMTP sending + body formatting
└── tests/
    ├── sample_transcript.vtt       # Sample VTT input
    └── test_extractor.py           # Unit tests (no network / API key needed)
```

## Setup

```bash
cd action-items-agent

# 1. Install dependencies
pip install -r requirements.txt

# 2. Create your .env from the template and fill it in
cp .env.example .env            # Windows: copy .env.example .env
#   - ANTHROPIC_API_KEY : your Claude API key
#   - EMAIL_PASS        : App Password if your mailbox has MFA enabled

# 3. Adjust sender details in config.py (or via env vars):
#   EMAIL_USER, DEFAULT_RECIPIENT, SMTP_SERVER, SMTP_PORT
```

### Email provider notes

| Provider          | SMTP server          | Port |
|-------------------|----------------------|------|
| Outlook / O365    | `smtp.office365.com` | 587  |
| Gmail             | `smtp.gmail.com`     | 587  |

If your account has MFA enabled (typical for NICE accounts), generate an **App
Password** and use it as `EMAIL_PASS` — your normal password will not work.

## Run

```bash
streamlit run app.py
# Open http://localhost:8501
```

Paste the transcript (VTT or plain text both work), enter the meeting title,
optionally list attendees to help resolve first-name owners, then click
**Extract & Send**.

## Tests

```bash
python -m pytest tests/ -v
# or, without pytest:
python -m unittest tests.test_extractor -v
```

## Security

- Secrets are loaded only from `.env` / environment variables — never hardcoded.
- `.env` is git-ignored.
- Transcripts are processed in memory and not persisted.
