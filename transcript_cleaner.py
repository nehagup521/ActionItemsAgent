"""
Transcript preprocessing.

Cleans raw meeting transcripts (VTT or plain text pasted from Teams) before
they are handed to the LLM:

    1. Remove VTT header lines (WEBVTT, NOTE, sequence numbers)
    2. Remove timestamp lines (00:00:00.000 --> 00:00:00.000)
    3. Remove blank lines created by the above removal
    4. Normalize speaker labels to "Name: text" format if not already
    5. Collapse consecutive lines from the same speaker into one paragraph

Plain-text input (no VTT markers) passes through the same pipeline safely —
the VTT-specific steps simply match nothing.
"""

import re

# 00:00:05.000 --> 00:00:12.000   (also tolerates HH:MM:SS,mmm and cue settings)
_TIMESTAMP_RE = re.compile(
    r"^\s*\d{2}:\d{2}:\d{2}[.,]\d{1,3}\s*-->\s*\d{2}:\d{2}:\d{2}[.,]\d{1,3}.*$"
)

# A bare integer on its own line (VTT cue sequence number).
_SEQUENCE_RE = re.compile(r"^\s*\d+\s*$")

# Header / metadata lines emitted by VTT.
_HEADER_RE = re.compile(r"^\s*(WEBVTT|NOTE\b|STYLE\b|REGION\b)", re.IGNORECASE)

# "Speaker Name: some text"  — capture speaker + remainder.
# Allows names with letters, spaces, dots, apostrophes and hyphens.
_SPEAKER_RE = re.compile(r"^\s*(?P<name>[A-Za-z][\w .'\-]{0,60}?)\s*:\s*(?P<text>.*)$")

# Inline VTT voice tags: <v Neha Joshi>text</v>
_VOICE_TAG_RE = re.compile(r"<v\s+(?P<name>[^>]+)>(?P<text>.*?)(?:</v>)?$", re.IGNORECASE)

# Any leftover angle-bracket tags (e.g. <00:00:01.000>, <c>styling</c>).
_ANY_TAG_RE = re.compile(r"<[^>]+>")


def _strip_noise(line: str) -> str | None:
    """Return a cleaned content line, or None if the line should be dropped."""
    if not line.strip():
        return None
    if _HEADER_RE.match(line):
        return None
    if _TIMESTAMP_RE.match(line):
        return None
    if _SEQUENCE_RE.match(line):
        return None
    return line


def _extract_speaker(line: str) -> tuple[str | None, str]:
    """
    Split a line into (speaker, text).

    Handles VTT voice tags (<v Name>text) and plain "Name: text" labels.
    Returns (None, text) when no speaker can be identified.
    """
    voice = _VOICE_TAG_RE.match(line.strip())
    if voice:
        name = voice.group("name").strip()
        text = _ANY_TAG_RE.sub("", voice.group("text")).strip()
        return (name or None, text)

    # Remove any stray inline tags before matching a "Name:" label.
    clean = _ANY_TAG_RE.sub("", line).strip()

    speaker = _SPEAKER_RE.match(clean)
    if speaker:
        return (speaker.group("name").strip(), speaker.group("text").strip())

    return (None, clean)


def clean_transcript(raw: str) -> str:
    """
    Clean a raw transcript into "Name: text" lines with consecutive turns from
    the same speaker collapsed into a single paragraph.

    Lines with no identifiable speaker are kept verbatim (attributed to the
    previous speaker if there is one, otherwise emitted on their own).
    """
    if not raw:
        return ""

    # Normalize line endings.
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    collapsed: list[list[str]] = []  # each entry: [speaker_or_None, accumulated_text]

    for line in lines:
        content = _strip_noise(line)
        if content is None:
            continue

        speaker, text = _extract_speaker(content)
        if not text:
            continue

        if collapsed and speaker is not None and collapsed[-1][0] == speaker:
            # Same speaker continuing — append to their paragraph.
            collapsed[-1][1] = f"{collapsed[-1][1]} {text}".strip()
        elif collapsed and speaker is None:
            # No speaker on this line — treat as continuation of previous turn.
            collapsed[-1][1] = f"{collapsed[-1][1]} {text}".strip()
        else:
            collapsed.append([speaker, text])

    out_lines: list[str] = []
    for speaker, text in collapsed:
        if speaker:
            out_lines.append(f"{speaker}: {text}")
        else:
            out_lines.append(text)

    return "\n".join(out_lines).strip()


def word_count(text: str) -> int:
    """Count whitespace-delimited words in the given text."""
    return len(text.split())
