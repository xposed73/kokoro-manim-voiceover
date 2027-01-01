# Contributing to kokoro-manim-voiceover

Thanks for helping improve `kokoro-manim-voiceover`.

## Local Development

```bash
git clone https://github.com/xposed73/kokoro-manim-voiceover.git
cd kokoro-manim-voiceover

python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Or with `uv`:

```bash
uv sync --group dev
```

For running unit tests quickly without installing Manim / ONNX wheels:

```bash
pip install --no-deps -e .
pip install numpy scipy pytest pytest-cov ruff mypy
```

## Checks Before Opening a PR

```bash
ruff check kokoro_mv tests benchmarks
mypy kokoro_mv
pytest --cov=kokoro_mv --cov-report=term-missing
```

## Guidelines

- Keep backward compatibility for existing `KokoroService(...)` callers.
- Add unit tests for every bug fix and new feature (mocking `kokoro-onnx` / network calls so CI stays fast and deterministic).
- Do not commit large model files (`*.onnx`, `*.bin`) or generated `media/` artifacts.
- Update `CHANGELOG.md` under `[Unreleased]` when changing user-facing behavior.
