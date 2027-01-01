"""Unit tests for kokoro_mv.koko without requiring a 337MB model download."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np
import pytest
from scipy.io import wavfile

# Provide lightweight stubs for optional heavy runtime deps when running unit tests
# in minimal CI environments without Manim / kokoro-onnx wheels installed.
if "manim_voiceover" not in sys.modules:
    mv_mod = types.ModuleType("manim_voiceover")
    services_mod = types.ModuleType("manim_voiceover.services")
    base_mod = types.ModuleType("manim_voiceover.services.base")
    helper_mod = types.ModuleType("manim_voiceover.helper")

    class _StubSpeechService:
        def __init__(self, cache_dir: str = "media/voiceovers", **kwargs: Any) -> None:
            self.cache_dir = cache_dir
            self._cache: dict[str, dict[str, Any]] = {}

        def get_cached_result(
            self, input_data: dict[str, Any], cache_dir: str
        ) -> dict[str, Any] | None:
            import json

            key = json.dumps(input_data, sort_keys=True)
            return self._cache.get(key)

    def _stub_remove_bookmarks(text: str) -> str:
        import re

        return re.sub(r"<bookmark\s+[^>]*/>", "", text)

    def _stub_wav2mp3(wav_path: str, mp3_path: str) -> None:
        Path(mp3_path).write_bytes(b"MP3:" + Path(wav_path).read_bytes())

    base_mod.SpeechService = _StubSpeechService  # type: ignore[attr-defined]
    helper_mod.remove_bookmarks = _stub_remove_bookmarks  # type: ignore[attr-defined]
    helper_mod.wav2mp3 = _stub_wav2mp3  # type: ignore[attr-defined]

    sys.modules["manim_voiceover"] = mv_mod
    sys.modules["manim_voiceover.services"] = services_mod
    sys.modules["manim_voiceover.services.base"] = base_mod
    sys.modules["manim_voiceover.helper"] = helper_mod

if "kokoro_onnx" not in sys.modules:
    ko_mod = types.ModuleType("kokoro_onnx")

    class _StubKokoro:
        def __init__(self, model_path: str, voices_path: str) -> None:
            self.model_path = model_path
            self.voices_path = voices_path
            self.calls: list[dict[str, Any]] = []

        def create(
            self,
            text: str,
            voice: str,
            speed: float = 1.0,
            lang: str = "en-us",
            is_phonemes: bool = False,
        ) -> tuple[np.ndarray, int]:
            self.calls.append(
                {
                    "text": text,
                    "voice": voice,
                    "speed": speed,
                    "lang": lang,
                    "is_phonemes": is_phonemes,
                }
            )
            samples = np.linspace(-0.5, 0.5, 240, dtype=np.float32)
            return samples, 24000

        def get_voices(self) -> list[str]:
            return ["af_sarah", "am_michael"]

    ko_mod.Kokoro = _StubKokoro  # type: ignore[attr-defined]
    sys.modules["kokoro_onnx"] = ko_mod

from kokoro_mv.koko import (  # noqa: E402
    DEFAULT_VOICE,
    KokoroService,
    clear_model_cache,
    normalize_and_quantize,
)


@pytest.fixture()
def model_files(tmp_path: Path) -> tuple[str, str]:
    clear_model_cache()
    model = tmp_path / "kokoro-v1.0.onnx"
    voices = tmp_path / "voices-v1.0.bin"
    model.write_bytes(b"fake-model")
    voices.write_bytes(b"fake-voices")
    yield str(model), str(voices)
    clear_model_cache()


def test_normalize_and_quantize_basic() -> None:
    samples = np.array([-0.5, 0.0, 0.25, 0.5], dtype=np.float32)
    pcm = normalize_and_quantize(samples, volume=1.0, normalize=True)
    assert pcm.dtype == np.int16
    assert pcm[0] == -32767
    assert pcm[1] == 0
    assert pcm[-1] == 32767


def test_normalize_and_quantize_handles_silence_empty_and_nan_volume() -> None:
    assert normalize_and_quantize(np.zeros(0), volume=1.0).size == 0
    silence = normalize_and_quantize(np.zeros(10, dtype=np.float32), volume=2.0)
    assert np.all(silence == 0)

    samples = np.array([0.5, -0.5], dtype=np.float32)
    pcm_nan = normalize_and_quantize(samples, volume=float("nan"))
    assert pcm_nan[0] == 32767
    pcm_neg = normalize_and_quantize(samples, volume=-1.0)
    assert pcm_neg[0] == 32767


def test_normalize_and_quantize_without_normalize_clips() -> None:
    samples = np.array([0.5, -2.0], dtype=np.float32)
    pcm = normalize_and_quantize(samples, volume=1.0, normalize=False)
    assert pcm[0] == int(0.5 * 32767)
    assert pcm[1] == -32767


def test_model_cache_reuses_instance_across_services(
    model_files: tuple[str, str], tmp_path: Path
) -> None:
    model_path, voices_path = model_files
    svc1 = KokoroService(
        model_path=model_path, voices_path=voices_path, cache_dir=str(tmp_path / "c1")
    )
    svc2 = KokoroService(
        model_path=model_path, voices_path=voices_path, cache_dir=str(tmp_path / "c2")
    )
    assert svc1.kokoro is svc2.kokoro
    assert svc1.voice == DEFAULT_VOICE
    assert "af_sarah" in svc1.list_voices()

    svc3 = KokoroService(
        model_path=model_path,
        voices_path=voices_path,
        use_model_cache=False,
        cache_dir=str(tmp_path / "c3"),
    )
    assert svc3.kokoro is not svc1.kokoro


def test_cache_hash_invalidates_when_speed_or_format_changes(
    model_files: tuple[str, str], tmp_path: Path
) -> None:
    m, v = model_files
    s1 = KokoroService(model_path=m, voices_path=v, speed=1.0, cache_dir=str(tmp_path))
    s2 = KokoroService(model_path=m, voices_path=v, speed=1.5, cache_dir=str(tmp_path))
    s3 = KokoroService(
        model_path=m,
        voices_path=v,
        speed=1.0,
        output_format="wav",
        cache_dir=str(tmp_path),
    )

    h1 = s1.get_data_hash(s1._build_input_data("hello"))
    h2 = s2.get_data_hash(s2._build_input_data("hello"))
    h3 = s3.get_data_hash(s3._build_input_data("hello"))
    assert h1 != h2
    assert h1 != h3


def test_generate_from_text_mp3_deletes_temp_wav(
    model_files: tuple[str, str], tmp_path: Path
) -> None:
    m, v = model_files
    cache_dir = tmp_path / "voiceovers"
    svc = KokoroService(model_path=m, voices_path=v, cache_dir=str(cache_dir))

    result = svc.generate_from_text(
        "Hello <bookmark mark='A'/>world!", cache_dir=str(cache_dir)
    )
    assert result["original_audio"].endswith(".mp3")
    assert result["input_text"] == "Hello <bookmark mark='A'/>world!"
    assert (cache_dir / result["original_audio"]).exists()
    # Regression check: v0.1.5 called remove_bookmarks(wav_path) instead of unlink!
    assert list(cache_dir.glob("*.wav")) == []
    assert svc.kokoro.calls[-1]["text"] == "Hello world!"


def test_generate_from_text_wav_skips_ffmpeg(
    model_files: tuple[str, str], tmp_path: Path
) -> None:
    m, v = model_files
    cache_dir = tmp_path / "voiceovers_wav"
    svc = KokoroService(
        model_path=m, voices_path=v, output_format="wav", cache_dir=str(cache_dir)
    )

    with patch("kokoro_mv.koko.wav2mp3") as mock_convert:
        result = svc.generate_from_text("Direct wav output", cache_dir=str(cache_dir))

    mock_convert.assert_not_called()
    wav_file = cache_dir / result["original_audio"]
    assert wav_file.suffix == ".wav"
    assert wav_file.exists()
    sr, data = wavfile.read(str(wav_file))
    assert sr == 24000
    assert data.dtype == np.int16
    assert len(data) == 240


def test_explicit_wav_path_does_not_get_deleted(
    model_files: tuple[str, str], tmp_path: Path
) -> None:
    m, v = model_files
    cache_dir = tmp_path / "vo"
    svc = KokoroService(
        model_path=m, voices_path=v, output_format="mp3", cache_dir=str(cache_dir)
    )
    result = svc.generate_from_text(
        "Keep me", cache_dir=str(cache_dir), path="clip.wav"
    )
    assert (cache_dir / result["original_audio"]).exists()


def test_misaki_inline_phonemes_and_literal_pronunciation(
    model_files: tuple[str, str], tmp_path: Path
) -> None:
    m, v = model_files
    svc = KokoroService(
        model_path=m,
        voices_path=v,
        output_format="wav",
        cache_dir=str(tmp_path),
    )
    out = tmp_path / "misaki.wav"
    svc.text_to_speech(
        "[Misaki](/misˈɑki/) powers [Kokoro](/kˈOkəɹO/).",
        str(out),
        voice_name="af_sarah",
        speed=1.0,
        lang="en-us",
    )
    calls = svc.kokoro.calls
    assert [c["is_phonemes"] for c in calls] == [True, False, True, False]
    assert [c["text"] for c in calls] == ["misˈɑki", "powers", "kˈOkəɹO", "."]
    sr, data = wavfile.read(str(out))
    assert sr == 24000
    assert len(data) == 240 * 4


def test_single_pass_phoneme_splicing_with_tokenizer(
    model_files: tuple[str, str], tmp_path: Path
) -> None:
    m, v = model_files
    svc = KokoroService(
        model_path=m,
        voices_path=v,
        output_format="wav",
        cache_dir=str(tmp_path),
    )

    class _FakeTokenizer:
        def phonemize(self, text: str, lang: str = "en-us") -> str:
            return f"<{lang}:{text}>"

    svc.kokoro.tokenizer = _FakeTokenizer()  # type: ignore[attr-defined]
    out = tmp_path / "spliced.wav"
    svc.text_to_speech(
        "Say [a](/ˈeɪ/), not as in a bus.",
        str(out),
        voice_name="af_sarah",
        speed=1.0,
        lang="en-us",
    )
    assert len(svc.kokoro.calls) == 1
    call = svc.kokoro.calls[0]
    assert call["is_phonemes"] is True
    assert call["text"] == "<en-us:Say> ˈeɪ <en-us:, not as in a bus.>"
    sr, data = wavfile.read(str(out))
    assert sr == 24000
    assert len(data) == 240


def test_custom_legacy_engine_still_works(
    model_files: tuple[str, str], tmp_path: Path
) -> None:
    m, v = model_files
    seen: dict[str, Any] = {}

    def legacy_engine(
        text: str,
        output_file: str,
        voice_name: str,
        speed: float,
        lang: str,
        volume: float = 1.0,
    ) -> str:
        seen.update(
            text=text,
            output_file=output_file,
            voice_name=voice_name,
            speed=speed,
            lang=lang,
            volume=volume,
        )
        Path(output_file).write_bytes(b"WAVDATA")
        return output_file

    svc = KokoroService(
        engine=legacy_engine,
        model_path=m,
        voices_path=v,
        speed=1.25,
        cache_dir=str(tmp_path),
    )
    res = svc.generate_from_text("Hi", cache_dir=str(tmp_path))
    assert seen["text"] == "Hi"
    assert seen["speed"] == 1.25
    assert (tmp_path / res["original_audio"]).exists()


def test_invalid_output_format_raises(
    model_files: tuple[str, str], tmp_path: Path
) -> None:
    m, v = model_files
    with pytest.raises(ValueError, match="Unsupported output_format"):
        KokoroService(
            model_path=m,
            voices_path=v,
            output_format="ogg",  # type: ignore[arg-type]
            cache_dir=str(tmp_path),
        )
