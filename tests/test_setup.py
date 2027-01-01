"""Unit tests for kokoro_mv.setup CLI."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from kokoro_mv.models import MODEL_FILENAME, VOICES_FILENAME
from kokoro_mv.setup import check_model_files, main


def test_check_model_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)

    assert check_model_files(cache) == (False, False)
    (cache / MODEL_FILENAME).write_bytes(b"m")
    assert check_model_files(cache) == (True, False)
    (cache / VOICES_FILENAME).write_bytes(b"v")
    assert check_model_files(cache) == (True, True)


def test_cli_check_exit_codes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)

    with pytest.raises(SystemExit) as exc:
        main(["--cache-dir", str(cache), "--check"])
    assert exc.value.code == 1

    (cache / MODEL_FILENAME).write_bytes(b"m")
    (cache / VOICES_FILENAME).write_bytes(b"v")
    with pytest.raises(SystemExit) as exc:
        main(["--cache-dir", str(cache), "--check"])
    assert exc.value.code == 0


def test_cli_yes_downloads_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache = tmp_path / "cache"
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)

    with (
        patch("kokoro_mv.setup.get_remote_size_mb", return_value=1),
        patch("kokoro_mv.setup.download_file_atomic") as dl,
    ):
        with pytest.raises(SystemExit) as exc:
            main(["--cache-dir", str(cache), "--yes"])

    assert exc.value.code == 0
    assert dl.call_count == 2
