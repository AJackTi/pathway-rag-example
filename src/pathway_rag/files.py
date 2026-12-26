"""Safe watched-directory scanner with symlink & containment enforcement."""

from __future__ import annotations

import errno
from pathlib import Path

ALLOWED_EXTENSIONS = frozenset({".md", ".txt"})


class UnsafePathError(ValueError):
    """Raised when a watched file resolves outside the allowed directory or loops."""


def _safe_resolve(path: Path, *, strict: bool = True) -> Path:
    try:
        return path.resolve(strict=strict)
    except RuntimeError as exc:
        raise UnsafePathError(f"Circular symlink detected for {path}: {exc}") from None
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise UnsafePathError(f"Circular symlink detected for {path}: {exc}") from None
        raise


def scan_watch_dir(watch_dir: Path, *, max_bytes: int = 10 * 1024 * 1024) -> list[Path]:
    """Return deduplicated, boundary-verified readable text/Markdown files under `watch_dir`."""
    if not watch_dir.exists() or not watch_dir.is_dir():
        raise FileNotFoundError(f"Watch directory not found: {watch_dir}")

    base = _safe_resolve(watch_dir, strict=True)
    found: list[Path] = []
    seen: set[Path] = set()

    for entry in sorted(watch_dir.rglob("*")):
        rel_parts = entry.relative_to(watch_dir).parts
        if any(part.startswith(".") for part in rel_parts):
            continue
        if entry.is_dir() and not entry.is_symlink():
            continue
        if entry.suffix.lower() not in ALLOWED_EXTENSIONS:
            continue

        try:
            resolved = _safe_resolve(entry, strict=True)
        except FileNotFoundError:
            continue
        if not resolved.is_relative_to(base):
            raise UnsafePathError(f"Path {entry} resolves outside watched directory {watch_dir}.")
        if not resolved.is_file() or resolved in seen:
            continue
        resolved_rel = resolved.relative_to(base)
        if any(part.startswith(".") for part in resolved_rel.parts):
            continue
        if resolved.suffix.lower() not in ALLOWED_EXTENSIONS:
            continue
        size = resolved.stat().st_size
        if size == 0 or size > max_bytes:
            continue

        seen.add(resolved)
        found.append(resolved)
    return found
