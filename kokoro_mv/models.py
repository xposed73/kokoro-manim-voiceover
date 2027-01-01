"""Model cache management and atomic download helpers for kokoro-manim-voiceover."""

from __future__ import annotations

import logging
import os
import urllib.request
from pathlib import Path
from typing import Callable, Optional, Tuple

logger = logging.getLogger(__name__)

MODEL_FILENAME = "kokoro-v1.0.onnx"
VOICES_FILENAME = "voices-v1.0.bin"

MODEL_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
    "model-files-v1.0/kokoro-v1.0.onnx"
)
VOICES_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
    "model-files-v1.0/voices-v1.0.bin"
)

CACHE_DIR_ENV = "KOKORO_MV_CACHE_DIR"
CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming chunks
DEFAULT_TIMEOUT = 60.0

ProgressCallback = Callable[[int, int], None]


def get_model_info() -> Tuple[str, str, str, str]:
    """Return ``(model_url, voices_url, model_filename, voices_filename)``."""
    return MODEL_URL, VOICES_URL, MODEL_FILENAME, VOICES_FILENAME


def get_cache_dir(cache_dir: Optional[str | os.PathLike[str]] = None) -> Path:
    """Resolve the shared model cache directory.

    Precedence:
    1. Explicit ``cache_dir`` argument
    2. ``$KOKORO_MV_CACHE_DIR`` environment variable
    3. ``$XDG_CACHE_HOME/kokoro-manim-voiceover`` environment variable
    4. ``~/.cache/kokoro-manim-voiceover``
    """
    if cache_dir is not None:
        return Path(cache_dir).expanduser()

    env_override = os.environ.get(CACHE_DIR_ENV)
    if env_override:
        return Path(env_override).expanduser()

    xdg_cache = os.environ.get("XDG_CACHE_HOME")
    if xdg_cache:
        return Path(xdg_cache).expanduser() / "kokoro-manim-voiceover"

    return Path.home() / ".cache" / "kokoro-manim-voiceover"


def resolve_model_paths(
    model_path: str | os.PathLike[str] = "",
    voices_path: str | os.PathLike[str] = "",
    cache_dir: Optional[str | os.PathLike[str]] = None,
) -> Tuple[Path, Path]:
    """Resolve paths for the Kokoro ONNX model and voices archive.

    When omitted, checks the current working directory first for backward
    compatibility with v0.1.x, then falls back to the shared cache directory.
    """
    target_cache = get_cache_dir(cache_dir)

    if model_path:
        resolved_model = Path(model_path).expanduser()
    elif Path(MODEL_FILENAME).exists():
        resolved_model = Path(MODEL_FILENAME)
    else:
        resolved_model = target_cache / MODEL_FILENAME

    if voices_path:
        resolved_voices = Path(voices_path).expanduser()
    elif Path(VOICES_FILENAME).exists():
        resolved_voices = Path(VOICES_FILENAME)
    else:
        resolved_voices = target_cache / VOICES_FILENAME

    return resolved_model, resolved_voices


def get_remote_size_mb(url: str, timeout: float = 15.0) -> int:
    """Return remote Content-Length in MiB, or ``0`` if unavailable."""
    try:
        request = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            size_bytes = int(response.headers.get("Content-Length", 0))
            return size_bytes // (1024 * 1024)
    except Exception:
        return 0


def _default_progress(downloaded: int, total: int) -> None:
    if total > 0:
        percent = min(100, (downloaded * 100) // total)
        dl_mb = downloaded // (1024 * 1024)
        total_mb = total // (1024 * 1024)
        print(
            f"\rDownloading... {percent}% ({dl_mb}MB/{total_mb}MB)",
            end="",
            flush=True,
        )


def download_file_atomic(
    url: str,
    destination: str | os.PathLike[str],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    chunk_size: int = CHUNK_SIZE,
    progress_callback: Optional[ProgressCallback] = _default_progress,
) -> Path:
    """Download ``url`` to ``destination`` atomically via a ``.part`` temp file."""
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_name(f".{dest.name}.part")

    downloaded = 0
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            total = int(response.headers.get("Content-Length", 0) or 0)
            with tmp_path.open("wb") as handle:
                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break
                    handle.write(chunk)
                    downloaded += len(chunk)
                    if progress_callback is not None:
                        progress_callback(downloaded, total)
        if downloaded == 0:
            raise OSError(f"Downloaded empty file from {url}")
        if progress_callback is _default_progress:
            print()
        os.replace(tmp_path, dest)
        logger.info("Downloaded %s (%d bytes)", dest, downloaded)
        return dest
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def ensure_model_files(
    model_path: str | os.PathLike[str] = "",
    voices_path: str | os.PathLike[str] = "",
    cache_dir: Optional[str | os.PathLike[str]] = None,
    *,
    progress_callback: Optional[ProgressCallback] = _default_progress,
) -> Tuple[str, str]:
    """Ensure model and voices files exist, downloading missing ones atomically."""
    resolved_model, resolved_voices = resolve_model_paths(
        model_path, voices_path, cache_dir
    )

    if not resolved_model.exists():
        logger.info("Downloading Kokoro model file to %s", resolved_model)
        print(f"Downloading model file: {resolved_model}")
        download_file_atomic(
            MODEL_URL, resolved_model, progress_callback=progress_callback
        )

    if not resolved_voices.exists():
        logger.info("Downloading Kokoro voices file to %s", resolved_voices)
        print(f"Downloading voices file: {resolved_voices}")
        download_file_atomic(
            VOICES_URL, resolved_voices, progress_callback=progress_callback
        )

    return str(resolved_model), str(resolved_voices)
