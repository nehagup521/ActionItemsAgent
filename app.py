"""
Action Items Agent — Streamlit UI (main entry point).

Run with:
    streamlit run app.py

Paste a meeting transcript, enter a title, and click "Extract & Send".
The app cleans the transcript, extracts action items via Claude, shows them
for review, and emails a formatted summary.
"""

import pandas as pd
import streamlit as st

import config
from skills.action_item_extractor import ExtractionError, extract_action_items
from skills.email_sender import (
    EmailError,
    format_action_items,
    format_action_items_html,
    send_email,
)
from skills.transcript_cleaner import clean_transcript, word_count

st.set_page_config(page_title="Action Items Agent", page_icon="📝")

st.title("📝 Meeting Action Items Agent")
st.caption(
    "Paste a Teams meeting transcript, review the extracted action items, "
    "and email a summary — all locally on your machine."
)

# ----------------------------------------------------------------------------
# Form
# ----------------------------------------------------------------------------
with st.form("action_items_form"):
    meeting_title = st.text_input(
        "Meeting title *",
        placeholder="e.g. Daily Standup, 1:1 with Alex",
        help="Used verbatim as the email subject line.",
    )
    attendees = st.text_input(
        "Attendees (optional)",
        placeholder="e.g. Neha, Akshay, Manoj, Swapnil, Priya",
        help="Comma-separated names — helps resolve first-name-only owners.",
    )
    transcript = st.text_area(
        "Transcript *",
        height=320,
        placeholder="Paste the full transcript from the Teams 'Transcripts' tab…",
    )
    recipient = st.text_input(
        "Recipient email *",
        value=config.DEFAULT_RECIPIENT,
        help="Where the action items email is sent.",
    )
    submitted = st.form_submit_button("📤 Extract & Send", use_container_width=True)


def _render_items(title: str, action_items: list[dict]) -> None:
    """Show the extracted action items as a Sno/Task/Owner/Due Date table."""
    st.subheader("Extracted action items")

    if not action_items:
        return

    rows = [
        {
            "Sno": idx,
            "Task": (item.get("task") or "").strip(),
            "Owner": (item.get("owner") or "").strip() or "Unassigned",
            "Due Date": (item.get("due_date") or "").strip() or "—",
        }
        for idx, item in enumerate(action_items, start=1)
    ]
    df = pd.DataFrame(rows).set_index("Sno")
    st.table(df)

    # Show any extra context beneath the table without cluttering the columns.
    for idx, item in enumerate(action_items, start=1):
        if item.get("context"):
            with st.expander(f"Context for #{idx}: {item['task']}", expanded=False):
                st.write(f"_{item['context']}_")


# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------
if submitted:
    # --- Validation (before any API call / email) -------------------------
    if not meeting_title.strip():
        st.error("Please enter the meeting title.")
        st.stop()

    if not transcript.strip():
        st.error("Transcript is empty — please paste the meeting transcript.")
        st.stop()

    if not recipient.strip():
        st.error("Please enter a recipient email address.")
        st.stop()

    cleaned = clean_transcript(transcript)

    if word_count(cleaned) < config.MIN_TRANSCRIPT_WORDS:
        st.error("Transcript seems too short — please check and try again.")
        st.stop()

    # --- Extraction --------------------------------------------------------
    try:
        with st.spinner("Extracting action items with Claude…"):
            action_items = extract_action_items(cleaned, attendees)
    except ExtractionError as exc:
        st.error(f"Extraction failed — please try again.\n\nDetails: {exc}")
        st.stop()

    # Show extracted items so the user can review before/after sending.
    _render_items(meeting_title, action_items)

    if not action_items:
        st.info("No clear action items were identified in this transcript.")

    # --- Email -------------------------------------------------------------
    body = format_action_items(meeting_title, action_items)
    html_body = format_action_items_html(meeting_title, action_items)
    try:
        with st.spinner(f"Sending email to {recipient.strip()}…"):
            send_email(recipient, meeting_title, body, html_body)
    except EmailError as exc:
        st.error(
            f"Email sending failed: {exc}\n\n"
            "The extracted action items are shown above — you can copy them manually."
        )
        st.stop()

    st.success(f"✅ Email sent to {recipient.strip()}")
