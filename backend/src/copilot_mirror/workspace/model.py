import ast
import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

SENSITIVE_FILENAMES = {
    "credentials.json",
}

SENSITIVE_SUFFIXES = {
    ".pem",
    ".key",
}

IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
    ".idea",
    ".gradle",
}

BINARY_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".pdf",
    ".zip",
    ".apk",
    ".aab",
    ".class",
    ".so",
    ".db",
    ".sqlite",
}

MAX_FILE_SIZE_BYTES = 1_000_000


class OperationType(str, Enum):
    READ = "read"
    WRITE = "write"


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
        requested_path = (self.root / path).resolve()

        if not requested_path.is_relative_to(self.root):
            raise PermissionError(f"Access outside workspace is not allowed: {path}")
        self.validate_safe_file(requested_path)
        return requested_path

    def validate_safe_file(self, path: Path) -> None:
        filename = path.name.lower()
        if filename == ".env" or filename.startswith(".env"):
            raise PermissionError(f"Access to environment file is not allowed: {path.name}")

        if path.name in SENSITIVE_FILENAMES:
            raise PermissionError(f"Access to sensitive file is not allowed: {path.name}")

        if path.suffix.lower() in SENSITIVE_SUFFIXES:
            raise PermissionError(f"Access to sensitive file type is not allowed: {path.name}")

    def is_ignored(self, path: Path) -> bool:
        try:
            relative_path = path.relative_to(self.root)
        except ValueError:
            return True

        return any(part in IGNORED_DIRECTORIES for part in relative_path.parts)

    def list_files(self) -> list[Path]:
        files = []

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

    def is_supported_file(self, path: Path) -> bool:
        if path.suffix.lower() in BINARY_SUFFIXES:
            return False

        try:
            if path.stat().st_size > MAX_FILE_SIZE_BYTES:
                return False
        except OSError:
            return False

        if self.is_binary_file(path):
            return False

        return True

    def is_binary_file(self, path: Path) -> bool:
        try:
            with path.open(mode="rb") as f:
                chunk = f.read(4096)
        except OSError:
            return True
        return b"\x00" in chunk

    def discover_files(self) -> list[WorkspaceFile]:
        files = []

        for path in self.list_files():
            files.append(
                WorkspaceFile(
                    path=path,
                    relative_path=path.relative_to(self.root),
                    extension=path.suffix.lower(),
                    size_bytes=path.stat().st_size,
                )
            )
        return files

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
        selected = lines[start - 1 : clamped_end]
        numbered = "\n".join(
            f"{idx}: {line}" for idx, line in enumerate(selected, start=start)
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
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Search query cannot be empty")

        needle = cleaned.lower()
        matches: list[str] = []

        for path in self.list_files():
            try:
                content = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue

            rel_path = path.relative_to(self.root)
            for line_no, line in enumerate(content.splitlines(), start=1):
                if needle in line.lower():
                    snippet = line.strip()
                    matches.append(f"{rel_path}:{line_no}: {snippet}")
                    if len(matches) >= max_results:
                        return matches

        return matches

    def build_project_overview(
        self,
        max_depth: int = 3,
        max_entries: int = 80,
        max_preview_lines: int = 40,
    ) -> str:
        lines: list[str] = [f"Workspace root: {self.root.name}", "", "Directory tree:"]
        entry_count = 0

        def walk(current: Path, depth: int) -> None:
            nonlocal entry_count
            if depth > max_depth or entry_count >= max_entries:
                return

            try:
                children = sorted(
                    current.iterdir(),
                    key=lambda p: (not p.is_dir(), p.name.lower()),
                )
            except OSError:
                return

            indent = "  " * depth
            for child in children:
                if child.is_dir() and child.name in IGNORED_DIRECTORIES:
                    continue
                if child.is_file() and self.is_ignored(child):
                    continue

                lines.append(f"{indent}- {child.name}{'/' if child.is_dir() else ''}")
                entry_count += 1

                if entry_count >= max_entries:
                    lines.append(f"{indent}  ... (tree truncated)")
                    return

                if child.is_dir() and depth < max_depth:
                    walk(child, depth + 1)

        walk(self.root, depth=0)

        for candidate in ("pyproject.toml", "README.md"):
            target = self.root / candidate
            if target.is_file() and self.is_supported_file(target):
                try:
                    preview_lines = target.read_text(encoding="utf-8").splitlines()[
                        :max_preview_lines
                    ]
                except (UnicodeDecodeError, OSError):
                    continue
                lines.extend(
                    [
                        "",
                        f"--- {candidate} (first {len(preview_lines)} lines) ---",
                        *preview_lines,
                    ]
                )

        return "\n".join(lines)

    def search_symbols(self, query: str, max_results: int = 30) -> list[dict]:
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Symbol query cannot be empty")

        needle = cleaned.lower()
        results: list[dict] = []

        for path in self.list_files():
            if path.suffix.lower() != ".py":
                continue

            try:
                source = path.read_text(encoding="utf-8")
                tree = ast.parse(source, filename=str(path))
            except (SyntaxError, UnicodeDecodeError, OSError):
                continue

            rel_path = str(path.relative_to(self.root))

            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and needle in node.name.lower():
                    results.append(
                        {
                            "kind": "class",
                            "name": node.name,
                            "path": rel_path,
                            "line": node.lineno,
                        }
                    )
                elif (
                    isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and needle in node.name.lower()
                ):
                    kind = (
                        "async_function"
                        if isinstance(node, ast.AsyncFunctionDef)
                        else "function"
                    )
                    results.append(
                        {
                            "kind": kind,
                            "name": node.name,
                            "path": rel_path,
                            "line": node.lineno,
                        }
                    )

                if len(results) >= max_results:
                    return results

        return results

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

        updated_content = content.replace(old_text, new_text, expected_replacements)
        resolved_path.write_text(updated_content, encoding="utf-8")

        rel_path = resolved_path.relative_to(self.root)
        return f"Updated {actual_count} occurrence(s) in {rel_path}"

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
        rel_path = resolved_path.relative_to(self.root)
        return f"Deleted {rel_path}"