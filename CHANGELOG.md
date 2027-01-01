# Changelog

All notable changes to `kokoro-manim-voiceover` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.1] - 2027-01-01

### Improved
- **Single-pass phoneme splicing** for Issue [#8](https://github.com/xposed73/kokoro-manim-voiceover/issues/8) and Issue [#1](https://github.com/xposed73/kokoro-manim-voiceover/issues/1): when `kokoro.tokenizer.phonemize` is available, plain-text spans are phonemized and spliced directly with `[word](/IPA/)` spans into **one** `kokoro.create(..., is_phonemes=True)` call instead of concatenating separate waveform chunks. This preserves natural sentence prosody and avoids redundant ONNX inference calls.
- Added `join_phoneme_segments()` helper to keep punctuation attached cleanly after spliced phoneme spans (for example `"sˈeɪ ˈeɪ, nˈɑːt ..."`).

## [0.2.0] - 2027-01-01

### Added
- **Misaki inline phoneme markup** (fixes [#1](https://github.com/xposed73/kokoro-manim-voiceover/issues/1)): support `[display](/IPA/)` spans and `is_phonemes=True` in `KokoroService`.
- **Literal pronunciation overrides** (addresses [#8](https://github.com/xposed73/kokoro-manim-voiceover/issues/8)): `pronunciations={...}` mapping plus exported `LETTER_PHONEMES` dictionary for spelling letters literally (for example `{"A": "ˈeɪ"}` or `"[a](/ˈeɪ/) bus"`).
- **Direct WAV output** (`output_format="wav"`): bypasses `ffmpeg`/`wav2mp3` subprocess encoding when MP3 compression is not required.
- **Shared thread-safe ONNX model cache**: reuses loaded `Kokoro` instances across `KokoroService` objects in the same process (disable with `use_model_cache=False`, clear with `clear_model_cache()`).
- **Configurable ONNX Runtime session options**: `providers`, `intra_op_num_threads`, and `inter_op_num_threads`, enabling `ORT_ENABLE_ALL` graph optimization and automatic fallback to installed providers (`CUDAExecutionProvider`, `CoreMLExecutionProvider`, `CPUExecutionProvider`).
- **Shared model cache & atomic downloads** (`kokoro_mv.models`): caches `kokoro-v1.0.onnx` and `voices-v1.0.bin` in `~/.cache/kokoro-manim-voiceover` (overridable via `$KOKORO_MV_CACHE_DIR` or `$XDG_CACHE_HOME`), still reusing existing files in the current working directory for v0.1.x compatibility. Downloads stream in 1 MiB chunks to a `.part` temp file and move atomically with `os.replace()`.
- **Non-interactive setup CLI flags**: `kokoro-mv-setup --yes`, `--check`, and `--cache-dir`.
- **Unit test suite** (`tests/`), **reproducible micro-benchmark** (`benchmarks/bench_audio.py`), **GitHub Actions CI** (Python 3.11–3.13: `ruff`, `mypy`, `pytest --cov`, `build`, `twine check`), and `CONTRIBUTING.md`.
- `KokoroService.list_voices()` helper and `normalize=False` option.

### Fixed
- **Cache invalidation bug**: `speed`, `output_format`, `normalize`, `is_phonemes`, and `pronunciations` are now included in `input_data` so changing parameters no longer returns stale cached audio.
- **Orphaned temp WAV leak**: `generate_from_text()` previously called `remove_bookmarks(audio_path_wav)` instead of unlinking the temporary `.wav` file after MP3 conversion. Temp WAVs are now removed cleanly inside a `try/finally` block.
- **Explicit `.wav` `path` clobber bug**: passing `path="clip.wav"` no longer treats the target file as a disposable temp file.
- **Empty default `voice=""`**: defaults to `DEFAULT_VOICE = "af_sarah"`.
- **Cache directory creation**: creates `cache_dir` and parent output directories automatically.
- **Legacy custom `engine` compatibility**: checks keyword support before passing `is_phonemes` or `pronunciations`.
- **Package metadata**: fixed stale `Version: 0.1.2` docstring in `__init__.py`, MIT header in `koko.py`, deprecated `[tool.uv] dev-dependencies`, and removed unused runtime dependencies (`manim-dsa` moved to optional `[samples]` extra; dropped unused `setuptools`, `tqdm`, `soundfile`).
- **Publishing workflow**: `.github/workflows/publish.yml` now triggers on `v*` tags, published GitHub releases, or manual dispatch instead of every push to `main`.

### Performance
- Fused float32 single-buffer audio normalization and int16 PCM quantization cuts peak traced allocation by **33.3%** (`16.48 MiB` → `10.99 MiB`) and reduces runtime from `2.20 ms` to `2.05 ms` on 60s @ 24 kHz audio (100-run average, Python 3.12.16, NumPy 2.6.0, Apple Silicon).
- In-process `Kokoro` session caching eliminates redundant model reloads across scenes (`277.1 ms` → `53.7 ms`, **5.16×** speedup across 5 scenes with a 50 ms simulated load; real ONNX loads are larger).
- Replaced unconditional `print()` on every synthesized clip with `logging.debug()`.
- Replaced `urlretrieve` 8 KiB callbacks with 1 MiB streaming downloads.

## [0.1.5] - 2026-01-14

- Stripped `<bookmark .../>` tags in `text_to_speech` to fix [#6](https://github.com/xposed73/kokoro-manim-voiceover/issues/6) (PR #7).
- Added multilingual sample scenes and video previews.
