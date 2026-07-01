"""
Configuration for the Action Items Agent.

Secrets (EMAIL_PASS, ANTHROPIC_API_KEY) are loaded from environment
variables / a .env file and are NEVER hardcoded here.
"""

import os

from dotenv import load_dotenv

# Load variables from a local .env file if present.
load_dotenv()

# ----------------------------------------------------------------------------
# SMTP / email settings
# ----------------------------------------------------------------------------
# Outlook / Office 365 : smtp.office365.com  (port 587)
# Gmail                : smtp.gmail.com      (port 587)
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))

# The sending account. Override via env var if different from the recipient.
EMAIL_USER = os.getenv("EMAIL_USER", "ngmeet@gmail.com")

# Loaded ONLY from the environment / .env — never stored in this file.
# For a Gmail sender this must be an App Password (with 2FA enabled).
EMAIL_PASS = os.getenv("EMAIL_PASS", "")

# Pre-populated recipient shown in the UI (user can override).
DEFAULT_RECIPIENT = os.getenv("DEFAULT_RECIPIENT", "neha.gupta@nice.com")

# ----------------------------------------------------------------------------
# LLM provider selection
# ----------------------------------------------------------------------------
# Which backend to use for extraction: "groq" or "anthropic".
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq").lower()

# --- Groq settings ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
# llama-3.3-70b-versatile is a strong, widely-available Groq model for
# structured extraction. Swap via GROQ_MODEL (e.g. "llama-3.1-8b-instant").
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# --- Anthropic / Claude settings (used when LLM_PROVIDER=anthropic) ---
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
# Sonnet 4.6 is a good balance of quality and cost for extraction.
# Swap for "claude-opus-4-8" for maximum quality or a Haiku model for speed.
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")

# ----------------------------------------------------------------------------
# Validation limits
# ----------------------------------------------------------------------------
MIN_TRANSCRIPT_WORDS = 50
