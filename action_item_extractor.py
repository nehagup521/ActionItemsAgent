"""
Action item extraction via an LLM.

Takes a cleaned transcript (+ optional attendee list), asks the configured LLM
(Groq or Anthropic — see config.LLM_PROVIDER) to return structured JSON, parses
and validates it, and hands back a normalized list of action item dicts.
"""

import json
import re

import config

# ----------------------------------------------------------------------------
# Prompt (per SPEC §9)
# ----------------------------------------------------------------------------
SYSTEM_PROMPT = """\
You are reviewing a meeting transcript to extract action items.

RULES:
- Only extract items that are clear commitments or tasks — things
  someone said they WILL do, SHOULD do, or was asked to do
- Identify the owner by name from context (who is speaking or being addressed)
  Cross-reference against this attendee list if provided: {attendees}
  If the owner cannot be determined, use "Unassigned"
- Do NOT invent action items that were not clearly stated in the transcript
- Do NOT include general discussion, status updates with no follow-up,
  or observations without an assigned task
- If a due date or timeframe is mentioned, include it; otherwise set due_date to null
- Include a short context quote (the actual words from the transcript that
  support this action item) in the "context" field

OUTPUT: Return ONLY valid JSON. No preamble, no explanation, no markdown fences.

{{
  "action_items": [
    {{
      "task": "string",
      "owner": "string",
      "due_date": "string or null",
      "context": "string"
    }}
  ]
}}"""


class ExtractionError(Exception):
    """Raised when extraction fails or produces invalid output."""


def _build_system_prompt(attendees: str | None) -> str:
    attendee_text = attendees.strip() if attendees and attendees.strip() else "(none provided)"
    return SYSTEM_PROMPT.format(attendees=attendee_text)


def _parse_json_response(raw_text: str) -> dict:
    """
    Parse the model's response into a dict.

    Tolerates stray markdown fences or leading/trailing prose by extracting the
    first balanced JSON object, then falling back to a strict parse.
    """
    text = raw_text.strip()

    # Strip ```json ... ``` fences if the model added them despite instructions.
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Fall back: grab the outermost { ... } block.
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError as exc:
                raise ExtractionError(
                    f"Claude returned malformed JSON: {exc}"
                ) from exc
        raise ExtractionError("Claude response did not contain valid JSON.")


def _normalize_items(data: dict) -> list[dict]:
    """Validate structure and normalize each action item."""
    items = data.get("action_items")
    if items is None:
        # Treat a missing key the same as an empty list rather than erroring.
        return []
    if not isinstance(items, list):
        raise ExtractionError("'action_items' was not a list.")

    normalized: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        task = (item.get("task") or "").strip()
        if not task:
            continue  # skip entries with no actionable description
        owner = (item.get("owner") or "").strip() or "Unassigned"
        due_raw = item.get("due_date")
        due = due_raw.strip() if isinstance(due_raw, str) and due_raw.strip() else None
        context = (item.get("context") or "").strip()
        normalized.append(
            {"task": task, "owner": owner, "due_date": due, "context": context}
        )
    return normalized


# ----------------------------------------------------------------------------
# Provider clients / calls
# ----------------------------------------------------------------------------
def _build_client(provider: str):
    """Build the LLM client for the given provider (imported lazily)."""
    if provider == "groq":
        if not config.GROQ_API_KEY:
            raise ExtractionError("GROQ_API_KEY is not set. Add it to your .env file.")
        try:
            import groq
        except ImportError as exc:  # pragma: no cover
            raise ExtractionError("The 'groq' package is not installed. Run: pip install groq") from exc
        return groq.Groq(api_key=config.GROQ_API_KEY)

    if provider == "anthropic":
        if not config.ANTHROPIC_API_KEY:
            raise ExtractionError("ANTHROPIC_API_KEY is not set. Add it to your .env file.")
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise ExtractionError("The 'anthropic' package is not installed. Run: pip install anthropic") from exc
        return anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

    raise ExtractionError(f"Unknown LLM_PROVIDER: {provider!r} (expected 'groq' or 'anthropic').")


def _call_groq(client, system_prompt: str, user_content: str) -> str:
    """Call Groq's OpenAI-compatible chat API and return the raw text."""
    import groq

    try:
        response = client.chat.completions.create(
            model=config.GROQ_MODEL,
            max_tokens=4096,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        )
    except groq.APIError as exc:
        raise ExtractionError(f"Groq API call failed: {exc}") from exc

    return response.choices[0].message.content or ""


def _call_anthropic(client, system_prompt: str, user_content: str) -> str:
    """Call the Anthropic Messages API and return the concatenated text."""
    import anthropic

    try:
        response = client.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=4096,
            system=system_prompt,
            messages=[{"role": "user", "content": user_content}],
        )
    except anthropic.APIError as exc:
        raise ExtractionError(f"Claude API call failed: {exc}") from exc

    return "".join(
        block.text for block in response.content if getattr(block, "type", None) == "text"
    )


def _call_model(provider: str, client, system_prompt: str, user_content: str) -> str:
    if provider == "groq":
        return _call_groq(client, system_prompt, user_content)
    if provider == "anthropic":
        return _call_anthropic(client, system_prompt, user_content)
    raise ExtractionError(f"Unknown LLM_PROVIDER: {provider!r} (expected 'groq' or 'anthropic').")


def extract_action_items(
    cleaned_transcript: str,
    attendees: str | None = None,
    *,
    provider: str | None = None,
    client=None,
) -> list[dict]:
    """
    Extract action items from a cleaned transcript.

    Args:
        cleaned_transcript: Preprocessed transcript text.
        attendees: Optional comma-separated attendee names.
        provider: Override the configured provider ("groq"/"anthropic").
        client: Optional pre-built client (mainly for testing).

    Returns:
        List of dicts: {task, owner, due_date, context}. Empty list if none.

    Raises:
        ExtractionError: On API failure or invalid/unparseable output.
    """
    if not cleaned_transcript or not cleaned_transcript.strip():
        raise ExtractionError("Transcript is empty after preprocessing.")

    provider = (provider or config.LLM_PROVIDER).lower()

    if client is None:
        client = _build_client(provider)

    system_prompt = _build_system_prompt(attendees)
    user_content = (
        "Extract the action items from this transcript:\n\n" f"{cleaned_transcript}"
    )

    raw_text = _call_model(provider, client, system_prompt, user_content)
    if not raw_text.strip():
        raise ExtractionError("The LLM returned an empty response.")

    data = _parse_json_response(raw_text)
    return _normalize_items(data)
