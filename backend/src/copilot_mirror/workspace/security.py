from pathlib import Path

from copilot_mirror.workspace.constants import (
    BINARY_SUFFIXES,
    IGNORED_DIRECTORIES,
    MAX_FILE_SIZE_BYTES,
    SENSITIVE_FILENAMES,
    SENSITIVE_SUFFIXES,
)


def validate_safe_file(path: Path) -> None:
    filename = path.name.lower()
    if filename == ".env" or filename.startswith(".env"):
        raise PermissionError(f"Access to environment file is not allowed: {path.name}")

    if path.name in SENSITIVE_FILENAMES:
        raise PermissionError(f"Access to sensitive file is not allowed: {path.name}")

    if path.suffix.lower() in SENSITIVE_SUFFIXES:
        raise PermissionError(f"Access to sensitive file type is not allowed: {path.name}")


def resolve_safe_path(root: Path, path: str) -> Path:
    requested_path = (root / path).resolve()

    if not requested_path.is_relative_to(root):
        raise PermissionError(f"Access outside workspace is not allowed: {path}")
    validate_safe_file(requested_path)
    return requested_path


def is_ignored_path(root: Path, path: Path) -> bool:
    try:
        relative_path = path.relative_to(root)
    except ValueError:
        return True

    return any(part in IGNORED_DIRECTORIES for part in relative_path.parts)


def is_binary_file(path: Path) -> bool:
    try:
        with path.open(mode="rb") as f:
            chunk = f.read(4096)
    except OSError:
        return True
    return b"\x00" in chunk


def is_supported_file(path: Path) -> bool:
    if path.suffix.lower() in BINARY_SUFFIXES:
        return False

    try:
        if path.stat().st_size > MAX_FILE_SIZE_BYTES:
            return False
    except OSError:
        return False

    return not is_binary_file(path)
