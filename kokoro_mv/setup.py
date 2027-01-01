#!/usr/bin/env python3
"""Setup CLI for Kokoro Manim Voiceover model file caching."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence, Tuple

from .models import (
    MODEL_FILENAME,
    MODEL_URL,
    VOICES_FILENAME,
    VOICES_URL,
    download_file_atomic,
    get_cache_dir,
    get_model_info,
    get_remote_size_mb,
)


def get_model_size_mb(url: str) -> int:
    """Return remote file size in MiB (kept for backward compatibility)."""
    return get_remote_size_mb(url)


def download_file_with_progress(url: str, filename: str | Path) -> bool:
    """Download ``url`` to ``filename`` atomically with progress output."""
    try:
        print(f"Starting download of {filename}...")
        download_file_atomic(url, filename)
        print(f"Successfully downloaded: {filename}")
        return True
    except Exception as exc:
        print(f"\nFailed to download {filename}: {exc}")
        return False


def check_model_files(cache_dir: Optional[str | Path] = None) -> Tuple[bool, bool]:
    """Check whether model and voices files exist in CWD or the cache dir."""
    target = get_cache_dir(cache_dir)
    model_exists = Path(MODEL_FILENAME).exists() or (target / MODEL_FILENAME).exists()
    voices_exists = (
        Path(VOICES_FILENAME).exists() or (target / VOICES_FILENAME).exists()
    )
    return model_exists, voices_exists


def prompt_model_download(
    cache_dir: Optional[str | Path] = None,
    *,
    assume_yes: bool = False,
) -> bool:
    """Ensure model files are downloaded into the shared cache directory."""
    target = get_cache_dir(cache_dir)
    print("\n" + "=" * 60)
    print("Kokoro Manim Voiceover - Model Files Setup")
    print("=" * 60)
    print(f"Cache directory: {target}")

    model_exists, voices_exists = check_model_files(target)
    if model_exists and voices_exists:
        print("All model files are already present!")
        return True

    model_size = get_remote_size_mb(MODEL_URL) if not model_exists else 0
    voices_size = get_remote_size_mb(VOICES_URL) if not voices_exists else 0
    total_size = model_size + voices_size

    print("Required model files:")
    if not model_exists:
        label = f" (~{model_size}MB)" if model_size else ""
        print(f"  - {MODEL_FILENAME}{label}")
    if not voices_exists:
        label = f" (~{voices_size}MB)" if voices_size else ""
        print(f"  - {VOICES_FILENAME}{label}")
    if total_size:
        print(f"  - Total download size: ~{total_size}MB")

    if not assume_yes:
        while True:
            response = (
                input("\nDownload missing model files now? (y/n): ").lower().strip()
            )
            if response in ("y", "yes"):
                break
            if response in ("n", "no"):
                print(
                    "Model files will download automatically on first use."
                )
                return True
            print("Please enter 'y' for yes or 'n' for no.")

    success = True
    if not model_exists:
        success &= download_file_with_progress(MODEL_URL, target / MODEL_FILENAME)
    if not voices_exists:
        success &= download_file_with_progress(VOICES_URL, target / VOICES_FILENAME)

    if success:
        print("All model files downloaded successfully!")
    else:
        print("Some downloads failed. Re-run 'kokoro-mv-setup' to retry.")
    return success


def main(argv: Optional[Sequence[str]] = None) -> None:
    """Entry point for the ``kokoro-mv-setup`` console script."""
    parser = argparse.ArgumentParser(
        prog="kokoro-mv-setup",
        description="Check or pre-download Kokoro-82M ONNX model files.",
    )
    parser.add_argument(
        "--cache-dir",
        default=None,
        help=(
            "Override target cache directory "
            "(defaults to ~/.cache/kokoro-manim-voiceover)."
        ),
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Download missing files without prompting.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check whether model files exist and exit 0 if ready, 1 otherwise.",
    )
    args = parser.parse_args(argv)

    try:
        if args.check:
            model_ok, voices_ok = check_model_files(args.cache_dir)
            print(
                f"model={'ok' if model_ok else 'missing'} "
                f"voices={'ok' if voices_ok else 'missing'} "
                f"cache={get_cache_dir(args.cache_dir)}"
            )
            sys.exit(0 if (model_ok and voices_ok) else 1)

        ok = prompt_model_download(args.cache_dir, assume_yes=args.yes)
        sys.exit(0 if ok else 1)
    except KeyboardInterrupt:
        print("\nSetup interrupted by user.")
        sys.exit(1)
    except Exception as exc:
        print(f"\nSetup failed: {exc}")
        sys.exit(1)


__all__ = [
    "check_model_files",
    "download_file_with_progress",
    "get_model_info",
    "get_model_size_mb",
    "main",
    "prompt_model_download",
]

if __name__ == "__main__":
    main()
