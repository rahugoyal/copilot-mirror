from typing import Any, Literal

from pydantic import BaseModel


class McpToolSpec(BaseModel):
    qualified_name: str
    description: str = ""
    input_schema: dict[str, Any] = {}


class ChatRequest(BaseModel):
    thread_id: str | None = None
    mode: Literal["Ask", "Change"] = "Ask"
    prompt: str
    workspace_root: str | None = None
    active_file: str | None = None
    mcp_tools: list[McpToolSpec] = []


class ApproveRequest(BaseModel):
    thread_id: str
    mode: Literal["Ask", "Change"] = "Change"
    approved: bool
    workspace_root: str | None = None
