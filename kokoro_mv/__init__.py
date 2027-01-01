"""Kokoro Manim Voiceover — Kokoro-82M TTS integration for Manim Voiceover.

Author: Nadeem Akhtar Khan
License: MIT
Version: 0.2.1
"""

from .koko import (
    DEFAULT_VOICE,
    KokoroService,
    clear_model_cache,
    normalize_and_quantize,
)
from .models import get_cache_dir, resolve_model_paths
from .phonemes import (
    LETTER_PHONEMES,
    SpeechSegment,
    apply_pronunciations,
    join_phoneme_segments,
    parse_speech_segments,
)

__version__ = "0.2.1"
__author__ = "Nadeem Akhtar Khan"
__email__ = "nadeemak755@gmail.com"
__license__ = "MIT"
__description__ = (
    "Generate local voiceovers in Manim animations using the Kokoro-82M ONNX model."
)

__all__ = [
    "DEFAULT_VOICE",
    "LETTER_PHONEMES",
    "KokoroService",
    "SpeechSegment",
    "__author__",
    "__description__",
    "__email__",
    "__license__",
    "__version__",
    "apply_pronunciations",
    "clear_model_cache",
    "get_cache_dir",
    "join_phoneme_segments",
    "normalize_and_quantize",
    "parse_speech_segments",
    "resolve_model_paths",
]
