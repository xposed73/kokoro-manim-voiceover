"""Kokoro ONNX speech service for Manim Voiceover.

Copyright (c) 2025-2027 Nadeem Akhtar Khan (xposed73)
Licensed under the MIT License. See LICENSE for details.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import logging
import os
import threading
from pathlib import Path
from typing import (
    Any,
    Callable,
    Dict,
    List,
    Literal,
    Mapping,
    Optional,
    Sequence,
    Tuple,
)

import numpy as np
from kokoro_onnx import Kokoro
from manim_voiceover.helper import remove_bookmarks, wav2mp3
from manim_voiceover.services.base import SpeechService
from scipy.io.wavfile import write as write_wav

from .models import ensure_model_files
from .phonemes import join_phoneme_segments, parse_speech_segments

logger = logging.getLogger(__name__)

DEFAULT_VOICE = "af_sarah"
OutputFormat = Literal["mp3", "wav"]

_CacheKey = Tuple[str, str, Optional[Tuple[str, ...]], Optional[int], Optional[int]]
_MODEL_CACHE: Dict[_CacheKey, Kokoro] = {}
_MODEL_CACHE_LOCK = threading.Lock()


def clear_model_cache() -> None:
    """Clear the shared in-process Kokoro ONNX model cache."""
    with _MODEL_CACHE_LOCK:
        _MODEL_CACHE.clear()


def _resolve_ort_providers(requested: Sequence[str]) -> List[str]:
    """Filter requested ONNX Runtime providers to those installed locally."""
    import onnxruntime as ort

    available = set(ort.get_available_providers())
    filtered = [p for p in requested if p in available]
    if not filtered:
        if "CPUExecutionProvider" in available:
            return ["CPUExecutionProvider"]
        return list(available)
    return filtered


def _load_kokoro(
    model_path: str,
    voices_path: str,
    *,
    providers: Optional[Sequence[str]] = None,
    intra_op_num_threads: Optional[int] = None,
    inter_op_num_threads: Optional[int] = None,
    use_model_cache: bool = True,
) -> Kokoro:
    """Load (and optionally cache) a ``Kokoro`` ONNX instance."""
    resolved_model = str(Path(model_path).expanduser().resolve())
    resolved_voices = str(Path(voices_path).expanduser().resolve())
    provider_key = tuple(providers) if providers is not None else None
    cache_key: _CacheKey = (
        resolved_model,
        resolved_voices,
        provider_key,
        intra_op_num_threads,
        inter_op_num_threads,
    )

    if use_model_cache:
        with _MODEL_CACHE_LOCK:
            cached = _MODEL_CACHE.get(cache_key)
            if cached is not None:
                return cached

    instance: Kokoro
    use_custom_session = (
        providers is not None
        or intra_op_num_threads is not None
        or inter_op_num_threads is not None
    ) and hasattr(Kokoro, "from_session")

    if use_custom_session:
        import onnxruntime as ort

        sess_options = ort.SessionOptions()
        sess_options.graph_optimization_level = (
            ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        )
        if intra_op_num_threads is not None:
            sess_options.intra_op_num_threads = int(intra_op_num_threads)
        if inter_op_num_threads is not None:
            sess_options.inter_op_num_threads = int(inter_op_num_threads)

        session_kwargs: Dict[str, Any] = {"sess_options": sess_options}
        if providers is not None:
            session_kwargs["providers"] = _resolve_ort_providers(providers)

        session = ort.InferenceSession(resolved_model, **session_kwargs)
        instance = Kokoro.from_session(session, resolved_voices)
    else:
        instance = Kokoro(resolved_model, resolved_voices)

    if use_model_cache:
        with _MODEL_CACHE_LOCK:
            _MODEL_CACHE[cache_key] = instance

    return instance


def normalize_and_quantize(
    samples: np.ndarray,
    *,
    volume: float = 1.0,
    normalize: bool = True,
) -> np.ndarray:
    """Normalize audio samples and quantize to 16-bit signed PCM in minimal passes."""
    arr = np.asarray(samples, dtype=np.float32)
    if arr.size == 0:
        return np.zeros(0, dtype=np.int16)

    gain = float(volume)
    if not np.isfinite(gain) or gain < 0.0:
        gain = 1.0

    # Work on a single float32 scratch buffer to avoid chained array allocations.
    buf = arr.copy()
    if normalize:
        max_val = float(np.max(np.abs(buf)))
        scale = (gain / max_val) if max_val > 0.0 else 0.0
    else:
        scale = gain

    if scale != 1.0:
        np.multiply(buf, scale, out=buf)

    np.clip(buf, -1.0, 1.0, out=buf)
    np.multiply(buf, 32767.0, out=buf)
    return buf.astype(np.int16)


def _supports_keyword(func: Callable[..., Any], keyword: str) -> bool:
    """Return True if ``func`` accepts ``keyword`` or ``**kwargs``."""
    try:
        sig = inspect.signature(func)
    except (TypeError, ValueError):
        return False
    for param in sig.parameters.values():
        if param.kind == inspect.Parameter.VAR_KEYWORD or param.name == keyword:
            return True
    return False


class KokoroService(SpeechService):
    """Speech service for Manim Voiceover powered by Kokoro-82M ONNX."""

    def __init__(
        self,
        engine: Optional[Callable[..., Any]] = None,
        model_path: str = "",
        voices_path: str = "",
        voice: str = DEFAULT_VOICE,
        speed: float = 1.0,
        lang: str = "en-us",
        volume: float = 1.0,
        *,
        is_phonemes: bool = False,
        pronunciations: Optional[Mapping[str, str]] = None,
        output_format: OutputFormat = "mp3",
        normalize: bool = True,
        cache_dir_models: Optional[str | os.PathLike[str]] = None,
        providers: Optional[Sequence[str]] = None,
        intra_op_num_threads: Optional[int] = None,
        inter_op_num_threads: Optional[int] = None,
        use_model_cache: bool = True,
        **kwargs: Any,
    ) -> None:
        if output_format not in ("mp3", "wav"):
            raise ValueError(
                f"Unsupported output_format {output_format!r}; expected 'mp3' or 'wav'."
            )

        resolved_model, resolved_voices = ensure_model_files(
            model_path, voices_path, cache_dir=cache_dir_models
        )

        self.model_path = resolved_model
        self.voices_path = resolved_voices
        self.kokoro = _load_kokoro(
            resolved_model,
            resolved_voices,
            providers=providers,
            intra_op_num_threads=intra_op_num_threads,
            inter_op_num_threads=inter_op_num_threads,
            use_model_cache=use_model_cache,
        )
        self.voice = voice or DEFAULT_VOICE
        self.speed = float(speed)
        self.lang = lang
        self.volume = float(volume)
        self.is_phonemes = bool(is_phonemes)
        self.pronunciations: Dict[str, str] = dict(pronunciations or {})
        self.output_format: OutputFormat = output_format
        self.normalize = bool(normalize)

        if engine is None:
            engine = self.text_to_speech

        self.engine = engine
        super().__init__(**kwargs)

    def list_voices(self) -> List[str]:
        """Return available voice names exposed by the loaded Kokoro instance."""
        if hasattr(self.kokoro, "get_voices"):
            return list(self.kokoro.get_voices())
        return []

    def get_data_hash(self, input_data: Dict[str, Any]) -> str:
        """Return a deterministic SHA-256 hex digest for ``input_data``."""
        data_str = json.dumps(input_data, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(data_str.encode("utf-8")).hexdigest()

    def _synthesize_segment(
        self,
        text: str,
        *,
        voice_name: str,
        speed: float,
        lang: str,
        is_phonemes: bool,
    ) -> Tuple[np.ndarray, int]:
        kwargs: Dict[str, Any] = {
            "voice": voice_name,
            "speed": speed,
            "lang": lang,
        }
        if is_phonemes:
            if not _supports_keyword(self.kokoro.create, "is_phonemes"):
                raise RuntimeError(
                    "Installed kokoro-onnx version does not support is_phonemes=True; "
                    "upgrade kokoro-onnx to >=0.4.0."
                )
            kwargs["is_phonemes"] = True
        samples, sample_rate = self.kokoro.create(text, **kwargs)
        return np.asarray(samples, dtype=np.float32), int(sample_rate)

    def text_to_speech(
        self,
        text: str,
        output_file: str,
        voice_name: str,
        speed: float,
        lang: str,
        volume: float = 1.0,
        *,
        is_phonemes: Optional[bool] = None,
        pronunciations: Optional[Mapping[str, str]] = None,
    ) -> str:
        """Synthesize ``text`` via Kokoro ONNX and write a 16-bit PCM WAV file."""
        clean_text = remove_bookmarks(text)
        use_phonemes = self.is_phonemes if is_phonemes is None else bool(is_phonemes)
        pron_map = self.pronunciations if pronunciations is None else pronunciations

        segments = parse_speech_segments(
            clean_text, is_phonemes=use_phonemes, pronunciations=pron_map
        )
        if not segments:
            write_wav(output_file, 24000, np.zeros(0, dtype=np.int16))
            return output_file

        if len(segments) == 1:
            samples, sample_rate = self._synthesize_segment(
                segments[0].content,
                voice_name=voice_name,
                speed=speed,
                lang=lang,
                is_phonemes=segments[0].is_phonemes,
            )
        elif (
            hasattr(self.kokoro, "tokenizer")
            and hasattr(self.kokoro.tokenizer, "phonemize")
            and _supports_keyword(self.kokoro.create, "is_phonemes")
        ):
            # Single-pass splicing: phonemize plain-text spans and splice raw IPA
            # spans together so prosody stays continuous and ONNX runs only once.
            phoneme_parts: List[str] = []
            for seg in segments:
                if seg.is_phonemes:
                    phoneme_parts.append(seg.content)
                else:
                    phoneme_parts.append(
                        self.kokoro.tokenizer.phonemize(seg.content, lang)
                    )
            combined = join_phoneme_segments(phoneme_parts)
            samples, sample_rate = self._synthesize_segment(
                combined,
                voice_name=voice_name,
                speed=speed,
                lang=lang,
                is_phonemes=True,
            )
        else:
            chunks: List[np.ndarray] = []
            sample_rate = 24000
            for seg in segments:
                seg_samples, seg_sr = self._synthesize_segment(
                    seg.content,
                    voice_name=voice_name,
                    speed=speed,
                    lang=lang,
                    is_phonemes=seg.is_phonemes,
                )
                sample_rate = seg_sr
                if seg_samples.size > 0:
                    chunks.append(seg_samples)
            samples = (
                np.concatenate(chunks)
                if chunks
                else np.zeros(0, dtype=np.float32)
            )

        pcm = normalize_and_quantize(
            samples, volume=volume, normalize=self.normalize
        )

        out_path = Path(output_file)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        write_wav(str(out_path), sample_rate, pcm)
        logger.debug("Saved synthesized WAV at %s", out_path)
        return str(out_path)

    def _build_input_data(self, text: str) -> Dict[str, Any]:
        input_data: Dict[str, Any] = {
            "input_text": text,
            "service": "kokoro_self",
            "voice": self.voice,
            "lang": self.lang,
            "speed": self.speed,
            "volume": self.volume,
            "output_format": self.output_format,
            "normalize": self.normalize,
        }
        if self.is_phonemes:
            input_data["is_phonemes"] = True
        if self.pronunciations:
            input_data["pronunciations"] = dict(sorted(self.pronunciations.items()))
        return input_data

    def generate_from_text(
        self,
        text: str,
        cache_dir: Optional[str] = None,
        path: Optional[str] = None,
    ) -> Dict[str, Any]:
        if cache_dir is None:
            cache_dir = self.cache_dir

        cache_path = Path(cache_dir)
        cache_path.mkdir(parents=True, exist_ok=True)

        input_data = self._build_input_data(text)
        cached_result = self.get_cached_result(input_data, str(cache_path))
        if cached_result is not None:
            return dict(cached_result)

        if path is None:
            audio_name = f"{self.get_data_hash(input_data)}.{self.output_format}"
        else:
            audio_name = path

        target_path = cache_path / audio_name
        target_path.parent.mkdir(parents=True, exist_ok=True)
        is_wav_target = target_path.suffix.lower() == ".wav"

        wav_path = target_path if is_wav_target else target_path.with_suffix(".wav")

        engine_kwargs: Dict[str, Any] = {
            "text": text,
            "output_file": str(wav_path),
            "voice_name": self.voice,
            "speed": self.speed,
            "lang": self.lang,
            "volume": self.volume,
        }
        if _supports_keyword(self.engine, "is_phonemes"):
            engine_kwargs["is_phonemes"] = self.is_phonemes
        if _supports_keyword(self.engine, "pronunciations"):
            engine_kwargs["pronunciations"] = self.pronunciations

        if is_wav_target:
            self.engine(**engine_kwargs)
        else:
            try:
                self.engine(**engine_kwargs)
                wav2mp3(str(wav_path), str(target_path))
            finally:
                wav_path.unlink(missing_ok=True)

        return {
            "input_text": text,
            "input_data": input_data,
            "original_audio": audio_name,
        }
