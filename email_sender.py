"""
Email sending + email/UI body formatting.

Uses smtplib (Python standard library) over STARTTLS. Body formatting is
shared between the email and the Streamlit UI so both show identical text.
"""

import smtplib
from email.message import EmailMessage
from html import escape

import config

SEPARATOR = "=" * 50

# Table column headers, shared across the plain-text and HTML renderings.
_HEADERS = ("Sno", "Task", "Owner", "Due Date")


def _rows(action_items: list[dict]) -> list[tuple[str, str, str, str]]:
    """Normalise action items into (Sno, Task, Owner, Due Date) string rows."""
    rows = []
    for idx, item in enumerate(action_items, start=1):
        task = (item.get("task") or "").strip()
        owner = (item.get("owner") or "").strip() or "Unassigned"
        due = (item.get("due_date") or "").strip() or "—"
        rows.append((str(idx), task, owner, due))
    return rows


class EmailError(Exception):
    """Raised when sending an email fails."""


def format_action_items(meeting_title: str, action_items: list[dict]) -> str:
    """
    Format action items as a plain-text table (Sno | Task | Owner | Due Date).

    Used as the email's plain-text part and as a copy-paste-friendly view.
    """
    title = meeting_title.strip()

    if not action_items:
        return f"No clear action items were identified in '{title}'."

    rows = _rows(action_items)

    # Compute each column's width from the header and all cell values.
    widths = [
        max(len(_HEADERS[col]), *(len(row[col]) for row in rows))
        for col in range(len(_HEADERS))
    ]

    def _fmt(cells: tuple[str, ...]) -> str:
        return " | ".join(cell.ljust(widths[col]) for col, cell in enumerate(cells))

    divider = "-+-".join("-" * w for w in widths)

    lines = [f"Action Items — {title}", SEPARATOR, ""]
    lines.append(_fmt(_HEADERS))
    lines.append(divider)
    lines.extend(_fmt(row) for row in rows)
    lines.append("")
    lines.append("--")
    lines.append("Sent by Action Items Agent")
    return "\n".join(lines)


def format_action_items_html(meeting_title: str, action_items: list[dict]) -> str:
    """Format action items as an HTML table for the rich email part."""
    title = escape(meeting_title.strip())

    if not action_items:
        return f"<p>No clear action items were identified in '{title}'.</p>"

    header_html = "".join(
        f'<th style="border:1px solid #ccc;padding:6px 10px;'
        f'background:#f2f2f2;text-align:left;">{escape(h)}</th>'
        for h in _HEADERS
    )

    body_rows = []
    for row in _rows(action_items):
        cells = "".join(
            f'<td style="border:1px solid #ccc;padding:6px 10px;'
            f'vertical-align:top;">{escape(cell)}</td>'
            for cell in row
        )
        body_rows.append(f"<tr>{cells}</tr>")

    return (
        f"<h2>Action Items — {title}</h2>"
        '<table style="border-collapse:collapse;font-family:Arial,sans-serif;'
        'font-size:14px;">'
        f"<thead><tr>{header_html}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table>"
        '<p style="color:#888;font-size:12px;">— Sent by Action Items Agent</p>'
    )


def send_email(
    recipient: str, subject: str, body: str, html_body: str | None = None
) -> None:
    """
    Send an email via SMTP (STARTTLS).

    Sends `body` as the plain-text part; if `html_body` is provided it is
    attached as a rich HTML alternative (e.g. the action-items table).

    Raises:
        EmailError: On missing config or any SMTP failure.
    """
    if not config.EMAIL_USER:
        raise EmailError("EMAIL_USER is not configured.")
    if not config.EMAIL_PASS:
        raise EmailError(
            "EMAIL_PASS is not set. Add it to your .env file "
            "(use an App Password if MFA is enabled)."
        )
    if not recipient or not recipient.strip():
        raise EmailError("Recipient email is empty.")

    message = EmailMessage()
    message["From"] = config.EMAIL_USER
    message["To"] = recipient.strip()
    message["Subject"] = subject.strip() or "Action Items"
    message.set_content(body)
    if html_body:
        message.add_alternative(html_body, subtype="html")

    try:
        with smtplib.SMTP(config.SMTP_SERVER, config.SMTP_PORT, timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(config.EMAIL_USER, config.EMAIL_PASS)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        raise EmailError(
            "SMTP authentication failed. Check EMAIL_USER / EMAIL_PASS "
            "(an App Password is required when MFA is enabled)."
        ) from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise EmailError(f"Failed to send email: {exc}") from exc
