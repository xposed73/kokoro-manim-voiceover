"""Unit tests for kokoro_mv.models."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

import pytest

from kokoro_mv.models import (
    CACHE_DIR_ENV,
    MODEL_FILENAME,
    VOICES_FILENAME,
    download_file_atomic,
    ensure_model_files,
    get_cache_dir,
    resolve_model_paths,
)


def test_get_cache_dir_precedence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom = tmp_path / "custom"
    env_dir = tmp_path / "env_cache"
    xdg_dir = tmp_path / "xdg"

    monkeypatch.setenv(CACHE_DIR_ENV, str(env_dir))
    monkeypatch.setenv("XDG_CACHE_HOME", str(xdg_dir))

    assert get_cache_dir(custom) == custom
    assert get_cache_dir() == env_dir

    monkeypatch.delenv(CACHE_DIR_ENV)
    assert get_cache_dir() == xdg_dir / "kokoro-manim-voiceover"

    monkeypatch.delenv("XDG_CACHE_HOME")
    assert get_cache_dir() == Path.home() / ".cache" / "kokoro-manim-voiceover"


def test_resolve_model_paths_prefers_explicit_then_cwd_then_cache(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache_dir = tmp_path / "cache"
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    monkeypatch.chdir(work_dir)

    m, v = resolve_model_paths(cache_dir=cache_dir)
    assert m == cache_dir / MODEL_FILENAME
    assert v == cache_dir / VOICES_FILENAME

    # Existing CWD file is reused for v0.1.x backward compatibility
    cwd_model = work_dir / MODEL_FILENAME
    cwd_model.write_bytes(b"existing")
    m, v = resolve_model_paths(cache_dir=cache_dir)
    assert m == Path(MODEL_FILENAME)
    assert v == cache_dir / VOICES_FILENAME

    # Explicit paths always win
    explicit_m = tmp_path / "custom.onnx"
    explicit_v = tmp_path / "custom.bin"
    m, v = resolve_model_paths(explicit_m, explicit_v, cache_dir=cache_dir)
    assert m == explicit_m
    assert v == explicit_v


class _FakeResponse(io.BytesIO):
    def __init__(self, data: bytes, fail_after: int | None = None) -> None:
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}
        self._fail_after = fail_after
        self._read_calls = 0

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def read(self, size: int | None = -1) -> bytes:
        self._read_calls += 1
        if self._fail_after is not None and self._read_calls > self._fail_after:
            raise OSError("simulated network drop")
        return super().read(size)


def test_download_file_atomic_writes_cleanly(tmp_path: Path) -> None:
    dest = tmp_path / "sub" / "model.onnx"
    payload = b"hello" * 100
    seen: list[tuple[int, int]] = []

    with patch("urllib.request.urlopen", return_value=_FakeResponse(payload)):
        out = download_file_atomic(
            "https://example.com/model.onnx",
            dest,
            chunk_size=128,
            progress_callback=lambda dl, total: seen.append((dl, total)),
        )

    assert out == dest
    assert dest.read_bytes() == payload
    assert not dest.with_name(f".{dest.name}.part").exists()
    assert seen[-1] == (len(payload), len(payload))


def test_download_file_atomic_cleans_partial_on_error(tmp_path: Path) -> None:
    dest = tmp_path / "model.onnx"
    payload = b"x" * 500

    with patch(
        "urllib.request.urlopen", return_value=_FakeResponse(payload, fail_after=1)
    ):
        with pytest.raises(OSError, match="simulated network drop"):
            download_file_atomic(
                "https://example.com/model.onnx",
                dest,
                chunk_size=100,
                progress_callback=None,
            )

    assert not dest.exists()
    assert not dest.with_name(f".{dest.name}.part").exists()


def test_download_file_atomic_rejects_empty_response(tmp_path: Path) -> None:
    dest = tmp_path / "empty.bin"
    with patch("urllib.request.urlopen", return_value=_FakeResponse(b"")):
        with pytest.raises(OSError, match="empty file"):
            download_file_atomic(
                "https://example.com/empty.bin", dest, progress_callback=None
            )
    assert not dest.exists()


def test_ensure_model_files_skips_existing(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    m = cache_dir / MODEL_FILENAME
    v = cache_dir / VOICES_FILENAME
    m.write_bytes(b"m")
    v.write_bytes(b"v")

    with patch("kokoro_mv.models.download_file_atomic") as dl:
        got_m, got_v = ensure_model_files(cache_dir=cache_dir)

    dl.assert_not_called()
    assert got_m == str(m)
    assert got_v == str(v)
