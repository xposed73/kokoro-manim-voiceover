"""Helpers for inline Misaki-style phoneme markup and pronunciation overrides."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional

# Matches Misaki inline phoneme notation such as: [Misaki](/misˈɑki/) or [A](/ˈeɪ/)
INLINE_PHONEME_RE = re.compile(r"\[([^\]]+)\]\(/([^/]+)/\)")

# Matches Manim Voiceover bookmark tags so pronunciation overrides never alter them.
BOOKMARK_RE = re.compile(r"<bookmark\s+[^>]*/>")

# Common uppercase English letter pronunciations (IPA) for literal spelling (Issue #8).
LETTER_PHONEMES: Dict[str, str] = {
    "A": "ˈeɪ",
    "B": "bˈiː",
    "C": "sˈiː",
    "D": "dˈiː",
    "E": "ˈiː",
    "F": "ˈɛf",
    "G": "dʒˈiː",
    "H": "ˈeɪtʃ",
    "I": "ˈaɪ",
    "J": "dʒˈeɪ",
    "K": "kˈeɪ",
    "L": "ˈɛl",
    "M": "ˈɛm",
    "N": "ˈɛn",
    "O": "ˈoʊ",
    "P": "pˈiː",
    "Q": "kjˈuː",
    "R": "ˈɑːɹ",
    "S": "ˈɛs",
    "T": "tˈiː",
    "U": "jˈuː",
    "V": "vˈiː",
    "W": "dˈʌbəljuː",
    "X": "ˈɛks",
    "Y": "wˈaɪ",
    "Z": "zˈiː",
}


@dataclass(frozen=True)
class SpeechSegment:
    """A contiguous span of plain text or pre-computed IPA phonemes."""

    content: str
    is_phonemes: bool = False


def has_inline_phonemes(text: str) -> bool:
    """Return ``True`` if ``text`` contains ``[word](/ipa/)`` markup."""
    return INLINE_PHONEME_RE.search(text) is not None


def apply_pronunciations(
    text: str, pronunciations: Optional[Mapping[str, str]]
) -> str:
    """Replace whole-word occurrences in ``text`` with ``[word](/ipa/)`` spans.

    Existing inline phoneme annotations and ``<bookmark .../>`` tags are left intact.
    """
    if not pronunciations:
        return text

    keys = sorted(
        (k for k in pronunciations.keys() if k), key=len, reverse=True
    )
    if not keys:
        return text

    word_pattern = re.compile(
        r"(?<!\w)(" + "|".join(re.escape(k) for k in keys) + r")(?!\w)"
    )

    protected = re.compile(
        f"({INLINE_PHONEME_RE.pattern}|{BOOKMARK_RE.pattern})"
    )

    parts: List[str] = []
    pos = 0
    for match in protected.finditer(text):
        plain = text[pos : match.start()]
        if plain:
            parts.append(
                word_pattern.sub(
                    lambda m: f"[{m.group(1)}](/{pronunciations[m.group(1)]}/)",
                    plain,
                )
            )
        parts.append(match.group(0))
        pos = match.end()

    tail = text[pos:]
    if tail:
        parts.append(
            word_pattern.sub(
                lambda m: f"[{m.group(1)}](/{pronunciations[m.group(1)]}/)",
                tail,
            )
        )

    return "".join(parts)


# Matches punctuation that should attach directly to the preceding phoneme span.
_PUNCT_SPACE_RE = re.compile(r"\s+([,.;:!?—…])")


def join_phoneme_segments(parts: List[str]) -> str:
    """Join phoneme strings cleanly without stray spaces before punctuation."""
    cleaned = [p.strip() for p in parts if p and p.strip()]
    if not cleaned:
        return ""
    joined = " ".join(cleaned)
    return _PUNCT_SPACE_RE.sub(r"\1", joined)


def parse_speech_segments(
    text: str,
    *,
    is_phonemes: bool = False,
    pronunciations: Optional[Mapping[str, str]] = None,
) -> List[SpeechSegment]:
    """Split text into ordered plain-text and IPA phoneme segments."""
    if is_phonemes:
        stripped = text.strip()
        return [SpeechSegment(stripped, is_phonemes=True)] if stripped else []

    annotated = apply_pronunciations(text, pronunciations)
    if not has_inline_phonemes(annotated):
        stripped = annotated.strip()
        return [SpeechSegment(stripped, is_phonemes=False)] if stripped else []

    segments: List[SpeechSegment] = []
    pos = 0
    for match in INLINE_PHONEME_RE.finditer(annotated):
        before = annotated[pos : match.start()].strip()
        if before:
            segments.append(SpeechSegment(before, is_phonemes=False))
        phoneme = match.group(2).strip()
        if phoneme:
            segments.append(SpeechSegment(phoneme, is_phonemes=True))
        pos = match.end()

    after = annotated[pos:].strip()
    if after:
        segments.append(SpeechSegment(after, is_phonemes=False))

    return segments
