from langchain_core.tools import tool

from copilot_mirror.workspace.model import Workspace

MAX_LIST_FILES = 100
MAX_SEARCH_RESULTS = 30
MAX_SYMBOL_RESULTS = 30


def create_read_file_tool(workspace: Workspace):
    @tool
    def read_file(
        path: str,
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> str:
        """
        Read the contents of a file from the current workspace.
        Use optional 1-based start_line and end_line to read a specific line slice.
        The path must be relative to the workspace root directory.
        """
        return workspace.read_file(
            path,
            start_line=start_line,
            end_line=end_line,
        )

    return read_file


def create_list_files_tool(workspace: Workspace):
    @tool
    def list_files(limit: int = MAX_LIST_FILES) -> str:
        """
        List files available in the workspace (excluding ignored and binary files).
        Call this before read_file when you do not know the exact file path.
        """
        safe_limit = max(1, min(limit, MAX_LIST_FILES))
        files = workspace.discover_files()
        total = len(files)
        shown = [str(f.relative_path) for f in files[:safe_limit]]

        if not shown:
            return "No supported files found in workspace."

        header = f"Showing {len(shown)} of {total} files:\n"
        body = "\n".join(shown)
        if total > safe_limit:
            body += f"\n... ({total - safe_limit} more files omitted)"
        return header + body

    return list_files


def create_search_text_tool(workspace: Workspace):
    @tool
    def search_text(query: str, max_results: int = MAX_SEARCH_RESULTS) -> str:
        """
        Search for case-insensitive text matches across supported workspace files.
        Returns matching lines formatted as path:line: snippet.
        """
        safe_limit = max(1, min(max_results, MAX_SEARCH_RESULTS))
        matches = workspace.search_text(query=query, max_results=safe_limit)

        if not matches:
            return f"No matches found for '{query}'."

        header = f"Found {len(matches)} match(es) for '{query}':\n"
        body = "\n".join(matches)
        if len(matches) == safe_limit:
            body += f"\n... (capped at {safe_limit} results)"
        return header + body

    return search_text


def create_project_overview_tool(workspace: Workspace):
    @tool
    def project_overview() -> str:
        """
        Get a compact directory tree and preview of key config/doc files
        for the workspace. Call this first when exploring an unfamiliar project.
        """
        return workspace.build_project_overview()

    return project_overview


def create_search_symbols_tool(workspace: Workspace):
    @tool
    def search_symbols(query: str, max_results: int = MAX_SYMBOL_RESULTS) -> str:
        """
        Search Python classes, functions, and async functions by name in the workspace.
        Returns symbol kind, name, relative path, and line number.
        """
        safe_limit = max(1, min(max_results, MAX_SYMBOL_RESULTS))
        matches = workspace.search_symbols(query=query, max_results=safe_limit)

        if not matches:
            return f"No symbols found matching '{query}'."

        lines = [
            f"{item['path']}:{item['line']}: [{item['kind']}] {item['name']}"
            for item in matches
        ]
        header = f"Found {len(matches)} symbol(s) matching '{query}':\n"
        body = "\n".join(lines)
        if len(matches) == safe_limit:
            body += f"\n... (capped at {safe_limit} results)"
        return header + body

    return search_symbols


def create_write_file_tool(workspace: Workspace):
    @tool
    def write_file(path: str, content: str, create_parents: bool = True) -> str:
        """
        Write or create a UTF-8 text file inside the workspace.
        Use only when file creation or full file replacement is requested.
        """
        return workspace.write_file(
            path=path,
            content=content,
            create_parents=create_parents,
        )

    return write_file


def create_replace_in_file_tool(workspace: Workspace):
    @tool
    def replace_in_file(
        path: str,
        old_text: str,
        new_text: str,
        expected_replacements: int = 1,
    ) -> str:
        """
        Replace an exact existing text block inside a supported workspace file.
        Use for surgical edits instead of rewriting an entire file.
        """
        return workspace.replace_in_file(
            path=path,
            old_text=old_text,
            new_text=new_text,
            expected_replacements=expected_replacements,
        )

    return replace_in_file


def create_delete_file_tool(workspace: Workspace):
    @tool
    def delete_file(path: str) -> str:
        """
        Delete a supported file inside the workspace.
        Use only when explicitly requested.
        """
        return workspace.delete_file(path=path)

    return delete_file