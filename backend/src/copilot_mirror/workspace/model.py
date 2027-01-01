import os
from dataclasses import dataclass
from pathlib import Path

from copilot_mirror.workspace.constants import (
    BINARY_SUFFIXES,
    IGNORED_DIRECTORIES,
    MAX_FILE_SIZE_BYTES,
    SENSITIVE_FILENAMES,
    SENSITIVE_SUFFIXES,
    OperationType,
)
from copilot_mirror.workspace.search import (
    build_project_overview as _build_project_overview,
    search_symbols_in_files,
    search_text_in_files,
)
from copilot_mirror.workspace.security import (
    is_binary_file as _is_binary_file,
    is_ignored_path,
    is_supported_file as _is_supported_file,
    resolve_safe_path,
    validate_safe_file as _validate_safe_file,
)

__all__ = [
    "BINARY_SUFFIXES",
    "IGNORED_DIRECTORIES",
    "MAX_FILE_SIZE_BYTES",
    "OperationType",
    "SENSITIVE_FILENAMES",
    "SENSITIVE_SUFFIXES",
    "Workspace",
    "WorkspaceFile",
]


@dataclass
class WorkspaceFile:
    path: Path
    relative_path: Path
    extension: str
    size_bytes: int


@dataclass
class Workspace:
    root: Path

    @classmethod
    def from_path(cls, path: Path) -> "Workspace":
        root = Path(path).resolve()
        if not root.exists():
            raise ValueError(f"Workspace does not exist: {root}")
        if not root.is_dir():
            raise ValueError(f"Workspace must be directory: {root}")
        return cls(root)

    def resolve_path(self, path: str) -> Path:
        return resolve_safe_path(self.root, path)

    def validate_safe_file(self, path: Path) -> None:
        _validate_safe_file(path)

    def is_ignored(self, path: Path) -> bool:
        return is_ignored_path(self.root, path)

    def is_supported_file(self, path: Path) -> bool:
        return _is_supported_file(path)

    def is_binary_file(self, path: Path) -> bool:
        return _is_binary_file(path)

    def list_files(self) -> list[Path]:
        files: list[Path] = []
        for root, directories, filenames in os.walk(self.root):
            directories[:] = [d for d in directories if d not in IGNORED_DIRECTORIES]
            root_path = Path(root)
            for filename in filenames:
                path = root_path / filename
                try:
                    resolved_path = self.resolve_path(str(path.relative_to(self.root)))
                except PermissionError:
                    continue
                if not self.is_supported_file(resolved_path):
                    continue
                files.append(resolved_path)
        return files

    def discover_files(self) -> list[WorkspaceFile]:
        return [
            WorkspaceFile(
                path=path,
                relative_path=path.relative_to(self.root),
                extension=path.suffix.lower(),
                size_bytes=path.stat().st_size,
            )
            for path in self.list_files()
        ]

    def read_file(
        self,
        path: str,
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> str:
        resolved_path = self.resolve_path(path)
        if self.is_ignored(resolved_path):
            raise PermissionError(f"Access to ignored path is not allowed: {path}")
        if not resolved_path.exists():
            raise FileNotFoundError(f"file does not exist: {path}")
        if not resolved_path.is_file():
            raise ValueError(f"path is not a file: {path}")
        if not self.is_supported_file(resolved_path):
            raise ValueError(f"unsupported file: {path}")

        try:
            content = resolved_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            raise ValueError(f"file is not valid UTF-8 text: {path}") from e

        if start_line is None and end_line is None:
            return content

        lines = content.splitlines()
        total_lines = len(lines)
        if total_lines == 0:
            return "(empty file)"

        start = 1 if start_line is None else start_line
        end = total_lines if end_line is None else end_line
        if start < 1:
            raise ValueError("start_line must be >= 1")
        if end < start:
            raise ValueError("end_line must be >= start_line")

        clamped_end = min(end, total_lines)
        numbered = "\n".join(
            f"{idx}: {line}"
            for idx, line in enumerate(lines[start - 1 : clamped_end], start=start)
        )
        notes: list[str] = []
        if start > 1:
            notes.append(f"{start - 1} line(s) above omitted")
        if clamped_end < total_lines:
            notes.append(f"{total_lines - clamped_end} line(s) below omitted")

        if notes:
            return (
                f"{numbered}\n\n"
                f"[Truncated ({start}-{clamped_end} of {total_lines} lines): {', '.join(notes)}]"
            )
        return numbered

    def search_text(self, query: str, max_results: int = 30) -> list[str]:
        return search_text_in_files(self.root, self.list_files(), query, max_results)

    def search_symbols(self, query: str, max_results: int = 30) -> list[dict]:
        return search_symbols_in_files(self.root, self.list_files(), query, max_results)

    def build_project_overview(
        self,
        max_depth: int = 3,
        max_entries: int = 80,
        max_preview_lines: int = 40,
    ) -> str:
        return _build_project_overview(
            self.root, max_depth, max_entries, max_preview_lines
        )

    def write_file(self, path: str, content: str, create_parents: bool = True) -> str:
        resolved_path = self.resolve_path(path)
        if self.is_ignored(resolved_path):
            raise PermissionError(f"Writing to ignored path is not allowed: {path}")
        if resolved_path.exists() and resolved_path.is_dir():
            raise ValueError(f"Cannot overwrite a directory: {path}")
        if resolved_path.suffix.lower() in BINARY_SUFFIXES:
            raise ValueError(f"Unsupported target file type: {path}")
        if resolved_path.exists() and not self.is_supported_file(resolved_path):
            raise ValueError(f"Unsupported target file type: {path}")

        parent = resolved_path.parent
        if not parent.exists():
            if create_parents:
                parent.mkdir(parents=True, exist_ok=True)
            else:
                raise FileNotFoundError(f"Parent directory does not exist: {path}")

        resolved_path.write_text(content, encoding="utf-8")
        return (
            f"Wrote {len(content.splitlines())} line(s) to "
            f"{resolved_path.relative_to(self.root)}"
        )

    def replace_in_file(
        self,
        path: str,
        old_text: str,
        new_text: str,
        expected_replacements: int = 1,
    ) -> str:
        if not old_text:
            raise ValueError("old_text cannot be empty")
        if expected_replacements < 1:
            raise ValueError("expected_replacements must be >= 1")

        resolved_path = self.resolve_path(path)
        if self.is_ignored(resolved_path):
            raise PermissionError(f"Editing ignored path is not allowed: {path}")
        if not resolved_path.exists():
            raise FileNotFoundError(f"File does not exist: {path}")
        if not resolved_path.is_file():
            raise ValueError(f"Path is not a file: {path}")
        if not self.is_supported_file(resolved_path):
            raise ValueError(f"Unsupported file type: {path}")

        try:
            content = resolved_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            raise ValueError(f"File is not valid UTF-8 text: {path}") from e

        actual_count = content.count(old_text)
        if actual_count == 0:
            raise ValueError(f"Target text not found in {path}")
        if actual_count != expected_replacements:
            raise ValueError(
                f"Expected {expected_replacements} occurrence(s) in {path}, "
                f"but found {actual_count}"
            )

        resolved_path.write_text(
            content.replace(old_text, new_text, expected_replacements),
            encoding="utf-8",
        )
        return f"Updated {actual_count} occurrence(s) in {resolved_path.relative_to(self.root)}"

    def delete_file(self, path: str) -> str:
        resolved_path = self.resolve_path(path)
        if self.is_ignored(resolved_path):
            raise PermissionError(f"Deleting ignored path is not allowed: {path}")
        if not resolved_path.exists():
            raise FileNotFoundError(f"File does not exist: {path}")
        if not resolved_path.is_file():
            raise ValueError(f"Path is not a file: {path}")
        if not self.is_supported_file(resolved_path):
            raise ValueError(f"Unsupported file type: {path}")

        resolved_path.unlink()
        return f"Deleted {resolved_path.relative_to(self.root)}"
