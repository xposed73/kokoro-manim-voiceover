# Kokoro Manim Voiceover

[![CI](https://github.com/xposed73/kokoro-manim-voiceover/actions/workflows/ci.yml/badge.svg)](https://github.com/xposed73/kokoro-manim-voiceover/actions/workflows/ci.yml)
[![PyPI version](https://img.shields.io/pypi/v/kokoro-manim-voiceover.svg)](https://pypi.org/project/kokoro-manim-voiceover/)
[![Python versions](https://img.shields.io/pypi/pyversions/kokoro-manim-voiceover.svg)](https://pypi.org/project/kokoro-manim-voiceover/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Local, fast, high-quality text-to-speech voiceovers for [Manim](https://www.manim.community/) animations using the **Kokoro-82M** ONNX model.

## What's New in v0.2.0

- **Shared ONNX model cache:** reuses loaded `Kokoro` sessions across scenes in the same process instead of reloading ~337 MB every time.
- **Direct WAV output (`output_format="wav"`):** skips `ffmpeg` MP3 transcoding overhead per clip.
- **ONNX Runtime acceleration:** pass `providers=["CUDAExecutionProvider", "CPUExecutionProvider"]` or `CoreMLExecutionProvider` plus thread controls (`ORT_ENABLE_ALL` enabled automatically).
- **Misaki inline phonemes (`[word](/IPA/)`) & `is_phonemes=True`:** fixes [#1](https://github.com/xposed73/kokoro-manim-voiceover/issues/1).
- **Literal pronunciation overrides (`pronunciations={...}` + `LETTER_PHONEMES`):** addresses [#8](https://github.com/xposed73/kokoro-manim-voiceover/issues/8) (for example pronouncing the letter `a` as `"ay"`).
- **Shared atomic model caching:** downloads `kokoro-v1.0.onnx` and `voices-v1.0.bin` once into `~/.cache/kokoro-manim-voiceover` (via `.part` atomic rename) instead of duplicating files in every project folder. Existing CWD files from v0.1.x are still reused.
- **Bug fixes:** cache key now includes `speed`, `output_format`, `normalize`, `is_phonemes`, and `pronunciations`; fixed orphaned temp `.wav` cleanup bug; fixed default empty `voice`; removed unused runtime deps (`manim-dsa` moved to optional `[samples]` extra).

See [CHANGELOG.md](CHANGELOG.md) for the full release history.

## Installation

```bash
pip install kokoro-manim-voiceover
```

With `uv`:

```bash
uv add kokoro-manim-voiceover
```

To run the included `manim-dsa` sample scenes:

```bash
pip install "kokoro-manim-voiceover[samples]"
```

For GPU / Apple Silicon acceleration, install the matching ONNX Runtime backend (for example `onnxruntime-gpu` or `onnxruntime-silicon` / CoreML build).

## Quick Start

```python
from manim import *
from manim_voiceover import VoiceoverScene
from kokoro_mv import KokoroService


class MyAnimation(VoiceoverScene):
    def construct(self):
        self.set_speech_service(KokoroService(voice="af_sarah", lang="en-us"))

        with self.voiceover(text="Hello, this is my first voiceover!") as tracker:
            self.play(Write(Text("Hello, this is my first voiceover!")), run_time=tracker.duration)
```

## Performance & Configuration

```python
service = KokoroService(
    voice="af_sarah",
    speed=1.1,
    lang="en-us",
    volume=1.0,
    output_format="wav",  # Skip ffmpeg/MP3 transcoding for faster renders
    providers=["CoreMLExecutionProvider", "CPUExecutionProvider"],  # Auto-falls back
    intra_op_num_threads=4,
    use_model_cache=True,  # Share loaded ONNX session across scenes
)
```

### Micro-benchmarks

Measured locally via `python benchmarks/bench_audio.py` (Python 3.12.16, NumPy 2.6.0, Apple Silicon macOS):

| Benchmark | v0.1.5 | v0.2.0 | Improvement |
|---|---|---|---|
| Normalize + int16 PCM (60s @ 24 kHz, avg 100 runs) | 2.20 ms · 16.48 MiB peak | 2.05 ms · 10.99 MiB peak | **1.08× faster · 33.3% less peak memory** |
| 5× `KokoroService` init (50 ms simulated load) | 277.1 ms | 53.7 ms | **5.16× faster** (real ONNX loads are larger) |

## Phonemes & Literal Pronunciation (Issues #1 & #8)

### Inline Misaki-style IPA markup

```python
text = "[Misaki](/misˈɑki/) is a G2P engine designed for [Kokoro](/kˈOkəɹO/) models."
with self.voiceover(text=text) as tracker:
    ...
```

### Literal letter pronunciation

To pronounce `"a"` as the letter name instead of the article `"uh"`:

```python
from kokoro_mv import KokoroService, LETTER_PHONEMES

service = KokoroService(
    voice="af_sarah",
    lang="en-us",
    pronunciations={"a": LETTER_PHONEMES["A"]},  # {"a": "ˈeɪ"}
)
```

Or inline on a single line:

```python
with self.voiceover(text="Say [a](/ˈeɪ/), not as in a bus.") as tracker:
    ...
```

### Pre-phonemized input

```python
service = KokoroService(voice="af_sarah", is_phonemes=True)
with self.voiceover(text="həˈloʊ wɹld") as tracker:
    ...
```

*(Requires `kokoro-onnx>=0.4.0` for `is_phonemes=True`.)*

## Model Files & CLI

On first run, `kokoro-v1.0.onnx` and `voices-v1.0.bin` (~337 MB combined) download atomically to `~/.cache/kokoro-manim-voiceover`. Override with `$KOKORO_MV_CACHE_DIR` or `$XDG_CACHE_HOME`. Existing files in the current working directory are still detected and reused.

```bash
kokoro-mv-setup --check        # Exit 0 if model files are present, 1 otherwise
kokoro-mv-setup --yes          # Pre-download non-interactively (CI / Docker)
kokoro-mv-setup --cache-dir /path/to/models --yes
```

## Voices (Kokoro-82M)

### English (American) — `lang="en-us"`
`af_heart, af_alloy, af_aoede, af_bella, af_jessica, af_kore, af_nicole, af_nova, af_river, af_sarah, af_sky, am_adam, am_echo, am_eric, am_fenrir, am_liam, am_michael, am_onyx, am_puck, am_santa`

### English (British) — `lang="en-gb"`
`bf_alice, bf_emma, bf_isabella, bf_lily, bm_daniel, bm_fable, bm_george, bm_lewis`

### Japanese — `lang="ja"`
`jf_alpha, jf_gongitsune, jf_nezumi, jf_tebukuro, jm_kumo`

### Mandarin Chinese — `lang="cmn"`
`zf_xiaobei, zf_xiaoni, zf_xiaoxiao, zf_xiaoyi, zm_yunjian, zm_yunxi, zm_yunxia, zm_yunyang`

### Spanish (`es`), French (`fr-fr`), Hindi (`hi`), Italian (`it`), Brazilian Portuguese (`pt-br`)
- Spanish: `ef_dora, em_alex, em_santa`
- French: `ff_siwis`
- Hindi: `hf_alpha, hf_beta, hm_omega, hm_psi`
- Italian: `if_sara, im_nicola`
- Brazilian Portuguese: `pf_dora, pm_alex, pm_santa`

Source: Kokoro-82M `VOICES.md` by hexgrad (Apache-2.0).

## Video Samples

- **English (US):** https://github.com/user-attachments/assets/d1b0de7a-42fb-4e46-a2c7-6ec0f2a37006
- **English (GB):** https://github.com/user-attachments/assets/12e01a68-35b6-435d-9cfe-5f414f16210a
- **Hindi:** https://github.com/user-attachments/assets/cc131788-03f7-4157-bb4e-db074f328d3e
- **Mandarin Chinese:** https://github.com/user-attachments/assets/cc9cacd6-001e-43f8-a441-14ad20da6cfa
- **French:** https://github.com/user-attachments/assets/f3c7eed1-b5c0-4423-a62a-19d56405d486
- **Italian:** https://github.com/user-attachments/assets/d2fd228e-0179-4008-9e5f-464b5cbfe053
- **Portuguese (BR):** https://github.com/user-attachments/assets/ed17f48f-e541-4b2a-b820-f0a13b175df8

Run any sample in `samples/`:

```bash
pip install "kokoro-manim-voiceover[samples]"
manim -pql samples/english_us.py Example
```

## Development

```bash
git clone https://github.com/xposed73/kokoro-manim-voiceover.git
cd kokoro-manim-voiceover
pip install --no-deps -e .
pip install numpy scipy pytest pytest-cov ruff mypy
ruff check kokoro_mv tests benchmarks
mypy kokoro_mv
pytest --cov=kokoro_mv --cov-report=term-missing
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## Requirements

- Python 3.11+
- `ffmpeg` (only required when using default `output_format="mp3"`; not needed for `output_format="wav"`)
- `espeak-ng` for Japanese/Mandarin G2P when using raw text

## License

MIT License. See [LICENSE](LICENSE).
