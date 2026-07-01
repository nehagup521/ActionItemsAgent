"""
Unit tests for transcript cleaning, extraction parsing, and email formatting.

Run from the project root:
    python -m pytest tests/ -v
    # or, without pytest:
    python -m unittest tests.test_extractor -v

The Claude API is stubbed with a fake client, so these tests need no network
access and no API key.
"""

import os
import sys
import types
import unittest

# Make the project root importable when run directly.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from skills.action_item_extractor import (  # noqa: E402
    ExtractionError,
    _normalize_items,
    _parse_json_response,
    extract_action_items,
)
from skills.email_sender import format_action_items  # noqa: E402
from skills.transcript_cleaner import clean_transcript, word_count  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE_VTT = os.path.join(HERE, "sample_transcript.vtt")


# ---------------------------------------------------------------------------
# Fake Groq client (matches the OpenAI-compatible chat.completions shape)
# ---------------------------------------------------------------------------
class _FakeMessage:
    def __init__(self, text):
        self.content = text


class _FakeChoice:
    def __init__(self, text):
        self.message = _FakeMessage(text)


class _FakeResponse:
    def __init__(self, text):
        self.choices = [_FakeChoice(text)]


class _FakeCompletions:
    def __init__(self, text):
        self._text = text

    def create(self, **_kwargs):
        return _FakeResponse(self._text)


class _FakeChat:
    def __init__(self, text):
        self.completions = _FakeCompletions(text)


class _FakeClient:
    """Returns a canned response text regardless of the request (Groq shape)."""

    def __init__(self, text):
        self.chat = _FakeChat(text)


# ---------------------------------------------------------------------------
# Transcript cleaning
# ---------------------------------------------------------------------------
class TestTranscriptCleaner(unittest.TestCase):
    def test_strips_vtt_formatting(self):
        with open(SAMPLE_VTT, encoding="utf-8") as fh:
            cleaned = clean_transcript(fh.read())

        self.assertNotIn("WEBVTT", cleaned)
        self.assertNotIn("-->", cleaned)
        self.assertNotIn("NOTE", cleaned)
        # No bare sequence-number lines survive.
        for line in cleaned.splitlines():
            self.assertFalse(line.strip().isdigit())
        # Speaker labels and content are retained.
        self.assertIn("Akshay: I'll look into the flaky test failure", cleaned)

    def test_handles_plain_text(self):
        raw = "Neha: Let's fix the login bug.\nAkshay: I'll take it by Friday."
        cleaned = clean_transcript(raw)
        self.assertIn("Neha: Let's fix the login bug.", cleaned)
        self.assertIn("Akshay: I'll take it by Friday.", cleaned)

    def test_collapses_consecutive_speaker_turns(self):
        raw = (
            "Neha: First point.\n"
            "Neha: Second point.\n"
            "Akshay: My turn."
        )
        cleaned = clean_transcript(raw)
        self.assertEqual(
            cleaned,
            "Neha: First point. Second point.\nAkshay: My turn.",
        )

    def test_handles_voice_tags(self):
        raw = (
            "00:00:01.000 --> 00:00:04.000\n"
            "<v Neha Joshi>Please update the docs.</v>"
        )
        cleaned = clean_transcript(raw)
        self.assertEqual(cleaned, "Neha Joshi: Please update the docs.")

    def test_empty_input(self):
        self.assertEqual(clean_transcript(""), "")

    def test_word_count(self):
        self.assertEqual(word_count("one two three"), 3)
        self.assertEqual(word_count(""), 0)


# ---------------------------------------------------------------------------
# JSON parsing / normalization
# ---------------------------------------------------------------------------
class TestParsing(unittest.TestCase):
    def test_parses_plain_json(self):
        data = _parse_json_response('{"action_items": []}')
        self.assertEqual(data, {"action_items": []})

    def test_strips_markdown_fences(self):
        data = _parse_json_response('```json\n{"action_items": []}\n```')
        self.assertEqual(data, {"action_items": []})

    def test_extracts_json_from_prose(self):
        text = 'Here you go:\n{"action_items": []}\nHope that helps!'
        data = _parse_json_response(text)
        self.assertEqual(data, {"action_items": []})

    def test_malformed_json_raises(self):
        with self.assertRaises(ExtractionError):
            _parse_json_response("not json at all")

    def test_normalize_defaults_owner_to_unassigned(self):
        items = _normalize_items(
            {"action_items": [{"task": "Do X", "owner": "", "due_date": None}]}
        )
        self.assertEqual(items[0]["owner"], "Unassigned")
        self.assertIsNone(items[0]["due_date"])

    def test_normalize_skips_empty_task(self):
        items = _normalize_items(
            {"action_items": [{"task": "", "owner": "Neha"}, {"task": "Real task"}]}
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["task"], "Real task")

    def test_normalize_missing_key_returns_empty(self):
        self.assertEqual(_normalize_items({}), [])


# ---------------------------------------------------------------------------
# Extraction end-to-end (with fake client)
# ---------------------------------------------------------------------------
class TestExtraction(unittest.TestCase):
    def test_extract_with_fake_client(self):
        payload = (
            '{"action_items": [{"task": "Review auth PR", "owner": "Manoj", '
            '"due_date": "Thursday", "context": "review the PR by Thursday"}]}'
        )
        client = _FakeClient(payload)
        items = extract_action_items(
            "Neha: Manoj review the PR by Thursday.", provider="groq", client=client
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["owner"], "Manoj")
        self.assertEqual(items[0]["due_date"], "Thursday")

    def test_extract_empty_transcript_raises(self):
        with self.assertRaises(ExtractionError):
            extract_action_items(
                "   ", provider="groq", client=_FakeClient('{"action_items": []}')
            )

    def test_extract_no_items(self):
        items = extract_action_items(
            "Neha: Status update only, nothing to do.",
            provider="groq",
            client=_FakeClient('{"action_items": []}'),
        )
        self.assertEqual(items, [])


# ---------------------------------------------------------------------------
# Email / UI body formatting
# ---------------------------------------------------------------------------
class TestFormatting(unittest.TestCase):
    def test_format_with_items(self):
        items = [
            {"task": "Fix flaky test", "owner": "Akshay", "due_date": None},
            {"task": "Review auth PR", "owner": "Manoj", "due_date": "Thursday"},
        ]
        body = format_action_items("Daily Standup", items)
        self.assertIn("Action Items — Daily Standup", body)
        # Table header with the required columns.
        self.assertIn("Sno", body)
        self.assertIn("Task", body)
        self.assertIn("Owner", body)
        self.assertIn("Due Date", body)
        # Row content.
        self.assertIn("Fix flaky test", body)
        self.assertIn("Akshay", body)
        # Missing due date is rendered as an em-dash placeholder, never "None".
        self.assertNotIn("None", body)
        self.assertIn("—", body)
        # Item 2 has a due date.
        self.assertIn("Thursday", body)
        self.assertIn("Sent by Action Items Agent", body)

    def test_format_no_items(self):
        body = format_action_items("Empty Meeting", [])
        self.assertEqual(
            body, "No clear action items were identified in 'Empty Meeting'."
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
