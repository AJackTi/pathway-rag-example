"""Safe watched-directory scanner with symlink & containment enforcement."""

from __future__ import annotations

import errno
import os
import warnings
from pathlib import Path

ALLOWED_EXTENSIONS = frozenset({".md"})  # Same files as object_pattern in pathway_server.py


class UnsafePathError(ValueError):
    """Raised when the watched directory, or a file in it, is a circular symlink."""


def _safe_resolve(path: Path, *, strict: bool = True) -> Path:
    try:
        return path.resolve(strict=strict)
    except RuntimeError as exc:
        raise UnsafePathError(f"Circular symlink detected for {path}: {exc}") from None
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise UnsafePathError(f"Circular symlink detected for {path}: {exc}") from None
        raise


def resolve_watched_file(entry: Path, watch_dir: Path) -> Path | None:
    """Return the real path of a file that may be indexed, or None if it must be skipped.

    Skips dotfiles, other extensions, broken links and any path that resolves outside `watch_dir`.
    Used by both the real Pathway server and the offline simulator.
    """
    base = _safe_resolve(watch_dir)
    try:
        # Pathway may report an absolute path for a relative watch directory
        rel_parts = Path(os.path.abspath(entry)).relative_to(os.path.abspath(watch_dir)).parts
        resolved = _safe_resolve(entry)
    except UnsafePathError as exc:
        warnings.warn(f"Skipping {entry}: {exc}", stacklevel=2)
        return None
    except (OSError, ValueError):
        return None
    if not resolved.is_relative_to(base):
        warnings.warn(f"Skipping {entry}: it resolves outside {watch_dir}.", stacklevel=2)
        return None
    if any(part.startswith(".") for part in (*rel_parts, *resolved.relative_to(base).parts)):
        return None
    if entry.suffix.lower() not in ALLOWED_EXTENSIONS or resolved.suffix.lower() not in ALLOWED_EXTENSIONS:
        return None
    return resolved if resolved.is_file() else None


def scan_watch_dir(watch_dir: Path, *, max_bytes: int = 10 * 1024 * 1024) -> list[Path]:
    """Return deduplicated, boundary-verified readable text/Markdown files under `watch_dir`."""
    if not watch_dir.exists() or not watch_dir.is_dir():
        raise FileNotFoundError(f"Watch directory not found: {watch_dir}")

    found: list[Path] = []
    seen: set[Path] = set()

    for entry in sorted(watch_dir.rglob("*")):
        resolved = resolve_watched_file(entry, watch_dir)
        if resolved is None or resolved in seen:
            continue
        try:
            size = resolved.stat().st_size
        except FileNotFoundError:
            continue
        if size == 0 or size > max_bytes:
            continue

        seen.add(resolved)
        found.append(resolved)
    return found
