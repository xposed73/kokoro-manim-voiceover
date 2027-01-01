"""Reproducible micro-benchmarks comparing v0.1.5 vs v0.2.0 audio & session paths."""

from __future__ import annotations

import sys
import tempfile
import time
import tracemalloc
import types
from pathlib import Path
from typing import Any

import numpy as np

# Ensure repository root is importable
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Lightweight stubs for Manim / Kokoro when measuring wrapper overhead alone
if "manim_voiceover" not in sys.modules:
    mv_mod = types.ModuleType("manim_voiceover")
    services_mod = types.ModuleType("manim_voiceover.services")
    base_mod = types.ModuleType("manim_voiceover.services.base")
    helper_mod = types.ModuleType("manim_voiceover.helper")

    class _Base:
        def __init__(self, cache_dir: str = "media/voiceovers", **kwargs: Any) -> None:
            self.cache_dir = cache_dir

    base_mod.SpeechService = _Base  # type: ignore[attr-defined]
    helper_mod.remove_bookmarks = lambda t: t  # type: ignore[attr-defined]
    helper_mod.wav2mp3 = lambda w, m: None  # type: ignore[attr-defined]
    sys.modules["manim_voiceover"] = mv_mod
    sys.modules["manim_voiceover.services"] = services_mod
    sys.modules["manim_voiceover.services.base"] = base_mod
    sys.modules["manim_voiceover.helper"] = helper_mod

if "kokoro_onnx" not in sys.modules:
    ko_mod = types.ModuleType("kokoro_onnx")

    class _SimulatedKokoro:
        def __init__(self, model_path: str, voices_path: str) -> None:
            # Simulate realistic model load delay (e.g., 50ms conservative stand-in)
            time.sleep(0.05)

    ko_mod.Kokoro = _SimulatedKokoro  # type: ignore[attr-defined]
    sys.modules["kokoro_onnx"] = ko_mod

from kokoro_mv.koko import KokoroService, clear_model_cache, normalize_and_quantize  # noqa: E402


def legacy_normalize(samples: np.ndarray, volume: float = 1.0) -> np.ndarray:
    """Exact normalization pipeline from v0.1.5."""
    max_val = np.max(np.abs(samples))
    if max_val > 0:
        samples = samples / max_val
    samples = np.clip(samples * float(volume), -1.0, 1.0)
    return (samples * 32767).astype("int16")


def bench_normalization() -> None:
    rng = np.random.default_rng(42)
    # 60 seconds of 24 kHz mono audio (~1.44M samples)
    samples = rng.uniform(-0.8, 0.8, size=24000 * 60).astype(np.float32)
    iterations = 100

    # Warm-up
    _ = legacy_normalize(samples, 1.1)
    _ = normalize_and_quantize(samples, volume=1.1)

    tracemalloc.start()
    t0 = time.perf_counter()
    for _ in range(iterations):
        _ = legacy_normalize(samples, 1.1)
    t_legacy = (time.perf_counter() - t0) * 1000 / iterations
    _, peak_legacy = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    tracemalloc.start()
    t0 = time.perf_counter()
    for _ in range(iterations):
        _ = normalize_and_quantize(samples, volume=1.1)
    t_new = (time.perf_counter() - t0) * 1000 / iterations
    _, peak_new = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    peak_old_mib = peak_legacy / (1024 * 1024)
    peak_new_mib = peak_new / (1024 * 1024)
    mem_reduction = (1 - peak_new / peak_legacy) * 100
    print(f"Audio normalize + int16 PCM (60s @ 24kHz, avg over {iterations} runs):")
    print(f"  v0.1.5 chain: {t_legacy:.2f} ms  | peak alloc: {peak_old_mib:.2f} MiB")
    print(f"  v0.2.0 fused: {t_new:.2f} ms  | peak alloc: {peak_new_mib:.2f} MiB")
    speedup = t_legacy / t_new
    print(f"  Speedup: {speedup:.2f}x  | Memory reduction: {mem_reduction:.1f}%")


def bench_model_cache() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        m = Path(tmp) / "m.onnx"
        v = Path(tmp) / "v.bin"
        m.write_bytes(b"m")
        v.write_bytes(b"v")

        clear_model_cache()
        t0 = time.perf_counter()
        for _ in range(5):
            KokoroService(model_path=str(m), voices_path=str(v), use_model_cache=False)
        t_uncached = (time.perf_counter() - t0) * 1000

        clear_model_cache()
        t0 = time.perf_counter()
        for _ in range(5):
            KokoroService(model_path=str(m), voices_path=str(v), use_model_cache=True)
        t_cached = (time.perf_counter() - t0) * 1000

    print("\nRepeated KokoroService init (5 scenes, 50ms simulated model load):")
    print(f"  Uncached: {t_uncached:.1f} ms")
    print(f"  Cached:   {t_cached:.1f} ms")
    print(f"  Speedup:  {t_uncached / t_cached:.2f}x")


if __name__ == "__main__":
    bench_normalization()
    bench_model_cache()
