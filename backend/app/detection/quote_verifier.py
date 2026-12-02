"""Word-for-word evidence quote verification and sentence extraction.

Implements the strict guardrail: No quote, no signal.
"""

from __future__ import annotations

import re

_WHITESPACE_RE = re.compile(r"\s+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")


def normalize_whitespace(text: str) -> str:
    """Collapse arbitrary whitespace runs to single spaces."""
    return _WHITESPACE_RE.sub(" ", text).strip()


def split_sentences(source_text: str) -> list[str]:
    """Split source text into clean sentence-like spans preserving original substrings."""
    spans: list[str] = []
    for raw_line in source_text.splitlines():
        cleaned = raw_line.strip(" \t•-*·")
        if len(cleaned) < 12:
            continue
        for part in _SENTENCE_SPLIT_RE.split(cleaned):
            candidate = part.strip(" \t•-*·")
            if len(candidate) >= 12:
                spans.append(candidate)
    return spans


def extract_sentence_for_span(source_text: str, start: int, end: int) -> str:
    """Extract the verbatim sentence or bullet slice covering [start, end] in source_text."""
    left_bound = max(
        source_text.rfind("\n", 0, start),
        source_text.rfind(". ", 0, start),
        source_text.rfind("! ", 0, start),
        source_text.rfind("? ", 0, start),
    )
    quote_start = left_bound + 1 if left_bound != -1 else 0
    if quote_start < start and source_text[quote_start] == " ":
        quote_start += 1

    right_candidates = [
        pos
        for pos in (
            source_text.find("\n", end),
            source_text.find(". ", end),
            source_text.find("! ", end),
            source_text.find("? ", end),
        )
        if pos != -1
    ]
    quote_end = min(right_candidates) + 1 if right_candidates else len(source_text)
    quote_end = min(quote_end, quote_start + 280)
    if quote_end - quote_start > 260 and start - quote_start > 120:
        quote_start = max(0, start - 90)
    snippet = source_text[quote_start:quote_end].strip(" \t\r\n•-*·")
    # Ensure exact substring remains in source_text even after trimming leading bullets
    verified = verify_quote_in_source(snippet, source_text)
    return verified if verified else source_text[start:end].strip()


def verify_quote_in_source(quote: str, source_text: str) -> str | None:
    """Verify that quote exists word-for-word inside source_text.

    Returns the exact verbatim substring from source_text if found, else None.
    """
    candidate = quote.strip().strip('"').strip("'")
    if len(candidate) < 8:
        return None
    if candidate in source_text:
        return candidate

    # Allow minor whitespace/newline differences while matching exact word sequence
    tokens = [re.escape(tok) for tok in candidate.split()]
    if not tokens:
        return None
    pattern = re.compile(r"\s+".join(tokens))
    match = pattern.search(source_text)
    if match:
        return match.group(0)
    return None
