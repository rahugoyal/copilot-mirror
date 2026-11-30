import logging
import os
import sys
from pathlib import Path
from mcp.server import MCPServer

logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("copilot_mirror.mcp_stdio")

WORKSPACE_DIR = Path(
    os.getenv("COPILOT_MIRROR_WORKSPACE", "/Users/rahul/PycharmProjects/copilot-mirror")
).resolve()

server = MCPServer("CopilotMirrorWorkspace")

def _resolve_safe_path(relative_path: str) -> Path:
    target = (WORKSPACE_DIR / relative_path).resolve()
    if target != WORKSPACE_DIR and WORKSPACE_DIR not in target.parents:
        raise ValueError(f"Path escapes workspace root: {relative_path}")
    return target

@server.tool()
def list_workspace_files(subdir: str = ".") -> list[str]:
    """List relative file paths under a workspace subdirectory."""
    base = _resolve_safe_path(subdir)
    if not base.exists() or not base.is_dir():
        raise FileNotFoundError(f"Directory not found: {subdir}")
    files: list[str] = []
    for root, _, filenames in os.walk(base):
        root_path = Path(root)
        if ".git" in root_path.parts or ".venv" in root_path.parts or "__pycache__" in root_path.parts:
            continue
        for name in sorted(filenames):
            full = root_path / name
            files.append(str(full.relative_to(WORKSPACE_DIR)))
    return files[:200]


@server.tool()
def read_workspace_file(relative_path: str) -> str:
    """Read UTF-8 text content from a file inside the workspace."""
    target = _resolve_safe_path(relative_path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"File not found: {relative_path}")
    return target.read_text(encoding="utf-8")


if __name__ == "__main__":
    logger.info("Starting CopilotMirrorWorkspace MCPServer over stdio at %s", WORKSPACE_DIR)
    server.run(transport="stdio")
