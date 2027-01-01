"""Unit tests for kokoro_mv.phonemes."""

from __future__ import annotations

from kokoro_mv.phonemes import (
    LETTER_PHONEMES,
    SpeechSegment,
    apply_pronunciations,
    has_inline_phonemes,
    join_phoneme_segments,
    parse_speech_segments,
)


def test_has_inline_phonemes() -> None:
    assert has_inline_phonemes("[Misaki](/misˈɑki/) is a G2P engine.")
    assert not has_inline_phonemes("Plain text with [brackets] only.")
    assert not has_inline_phonemes("Just regular narration.")


def test_parse_plain_text_single_segment() -> None:
    assert parse_speech_segments("Hello Manim world.") == [
        SpeechSegment("Hello Manim world.", is_phonemes=False)
    ]


def test_parse_empty_text() -> None:
    assert parse_speech_segments("   ") == []
    assert parse_speech_segments("   ", is_phonemes=True) == []


def test_parse_full_phonemes_flag() -> None:
    assert parse_speech_segments("həˈloʊ wɹld", is_phonemes=True) == [
        SpeechSegment("həˈloʊ wɹld", is_phonemes=True)
    ]


def test_parse_misaki_inline_markup_issue_1() -> None:
    text = (
        "[Misaki](/misˈɑki/) is a G2P engine designed "
        "for [Kokoro](/kˈOkəɹO/) models."
    )
    segments = parse_speech_segments(text)
    assert segments == [
        SpeechSegment("misˈɑki", is_phonemes=True),
        SpeechSegment("is a G2P engine designed for", is_phonemes=False),
        SpeechSegment("kˈOkəɹO", is_phonemes=True),
        SpeechSegment("models.", is_phonemes=False),
    ]


def test_apply_pronunciations_literal_letter_issue_8() -> None:
    text = "Point A lies on line AB with <bookmark mark='A'/> label A."
    annotated = apply_pronunciations(text, {"A": LETTER_PHONEMES["A"]})
    assert annotated == (
        "Point [A](/ˈeɪ/) lies on line AB with <bookmark mark='A'/> label [A](/ˈeɪ/)."
    )
    assert has_inline_phonemes(annotated)


def test_apply_pronunciations_skips_existing_phoneme_spans() -> None:
    text = "[A](/ɑː/) and A"
    assert apply_pronunciations(text, {"A": "ˈeɪ"}) == "[A](/ɑː/) and [A](/ˈeɪ/)"


def test_parse_pronunciations_round_trip() -> None:
    segments = parse_speech_segments(
        "Say a literally, not as a bus.",
        pronunciations={"a": "ˈeɪ"},
    )
    assert segments == [
        SpeechSegment("Say", is_phonemes=False),
        SpeechSegment("ˈeɪ", is_phonemes=True),
        SpeechSegment("literally, not as", is_phonemes=False),
        SpeechSegment("ˈeɪ", is_phonemes=True),
        SpeechSegment("bus.", is_phonemes=False),
    ]


def test_join_phoneme_segments_attaches_punctuation() -> None:
    assert (
        join_phoneme_segments(["sˈeɪ", "ˈeɪ", ", nˈɑːt ɐ bˈʌs", "."])
        == "sˈeɪ ˈeɪ, nˈɑːt ɐ bˈʌs."
    )
    assert join_phoneme_segments(["", "   "]) == ""
