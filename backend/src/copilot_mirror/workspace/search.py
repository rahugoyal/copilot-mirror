import ast
from pathlib import Path

from copilot_mirror.workspace.constants import IGNORED_DIRECTORIES
from copilot_mirror.workspace.security import is_ignored_path, is_supported_file


def search_text_in_files(
    root: Path,
    files: list[Path],
    query: str,
    max_results: int = 30,
) -> list[str]:
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Search query cannot be empty")

    needle = cleaned.lower()
    matches: list[str] = []

    for path in files:
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        rel_path = path.relative_to(root)
        for line_no, line in enumerate(content.splitlines(), start=1):
            if needle in line.lower():
                snippet = line.strip()
                matches.append(f"{rel_path}:{line_no}: {snippet}")
                if len(matches) >= max_results:
                    return matches

    return matches


def search_symbols_in_files(
    root: Path,
    files: list[Path],
    query: str,
    max_results: int = 30,
) -> list[dict]:
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Symbol query cannot be empty")

    needle = cleaned.lower()
    results: list[dict] = []

    for path in files:
        if path.suffix.lower() != ".py":
            continue

        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
        except (SyntaxError, UnicodeDecodeError, OSError):
            continue

        rel_path = str(path.relative_to(root))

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


def build_project_overview(
    root: Path,
    max_depth: int = 3,
    max_entries: int = 80,
    max_preview_lines: int = 40,
) -> str:
    lines: list[str] = [f"Workspace root: {root.name}", "", "Directory tree:"]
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
            if child.is_file() and is_ignored_path(root, child):
                continue

            lines.append(f"{indent}- {child.name}{'/' if child.is_dir() else ''}")
            entry_count += 1

            if entry_count >= max_entries:
                lines.append(f"{indent}  ... (tree truncated)")
                return

            if child.is_dir() and depth < max_depth:
                walk(child, depth + 1)

    walk(root, depth=0)

    for candidate in ("pyproject.toml", "README.md"):
        target = root / candidate
        if target.is_file() and is_supported_file(target):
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
