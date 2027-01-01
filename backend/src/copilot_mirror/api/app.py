import os
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from dotenv import load_dotenv

load_dotenv(override=True)

from fastapi import FastAPI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import BaseModel

from copilot_mirror.agents.agent_graph import (
    ASK_MODE_SYSTEM_PROMPT,
    CHANGE_MODE_SYSTEM_PROMPT,
    build_agent_graph,
)
from copilot_mirror.core.model import create_model
from copilot_mirror.mcp.tools import mcp_schemas_to_langchain_tools
from copilot_mirror.tools.registry import build_workspace_registries
from copilot_mirror.workspace.model import Workspace

app = FastAPI(title="Copilot Mirror Local Bridge")

WORKSPACE_ROOT = Path(
    os.getenv("COPILOT_MIRROR_WORKSPACE", "/Users/rahul/PycharmProjects/copilot-mirror")
)
_workspace = Workspace.from_path(WORKSPACE_ROOT)
_read_registry, _write_registry = build_workspace_registries(_workspace)
_model = create_model(temperature=0.0)
_checkpointer = InMemorySaver()

_ask_graph = build_agent_graph(
    _model,
    _read_registry,
    checkpointer=_checkpointer,
    system_prompt=ASK_MODE_SYSTEM_PROMPT,
)
_change_graph = build_agent_graph(
    _model,
    _write_registry,
    checkpointer=_checkpointer,
    system_prompt=CHANGE_MODE_SYSTEM_PROMPT,
)


class McpToolSpec(BaseModel):
    qualified_name: str
    description: str = ""
    input_schema: dict[str, Any] = {}


class ChatRequest(BaseModel):
    thread_id: str | None = None
    mode: Literal["Ask", "Change"] = "Ask"
    prompt: str
    active_file: str | None = None
    mcp_tools: list[McpToolSpec] = []


class ApproveRequest(BaseModel):
    thread_id: str
    mode: Literal["Ask", "Change"] = "Change"
    approved: bool


def _extract_interrupt_payload(state: Any) -> Any | None:
    if state is None:
        return None
    for task in getattr(state, "tasks", ()) or ():
        interrupts = getattr(task, "interrupts", ()) or ()
        if interrupts:
            first_interrupt = interrupts[0]
            return getattr(first_interrupt, "value", first_interrupt)
    return None


def _format_graph_output(
    thread_id: str,
    values: dict[str, Any],
    interrupt_payload: Any | None = None,
) -> dict[str, Any]:
    if interrupt_payload is not None:
        return {
            "thread_id": thread_id,
            "status": "approval_required",
            "reply": None,
            "interrupt": interrupt_payload,
        }

    last_msg = values["messages"][-1] if values.get("messages") else None
    reply_text = getattr(last_msg, "content", "") if last_msg else ""
    return {
        "thread_id": thread_id,
        "status": "completed",
        "reply": reply_text,
        "interrupt": None,
    }


def _select_graph_for_request(req: ChatRequest):
    system_prompt = (
        CHANGE_MODE_SYSTEM_PROMPT if req.mode == "Change" else ASK_MODE_SYSTEM_PROMPT
    )
    registry = _write_registry if req.mode == "Change" else _read_registry

    if not req.mcp_tools:
        return _change_graph if req.mode == "Change" else _ask_graph

    async def _host_mcp_executor(tool_name: str, args: dict[str, Any]) -> str:
        # Hook this to your IntelliJ host tool execution callback/endpoint when wiring full tool execution
        return (
            f"MCP_TOOL_REQUEST: name={tool_name} args={args} "
            "(executed by IntelliJ host McpHostService)"
        )

    lc_mcp_tools = mcp_schemas_to_langchain_tools(
        [t.model_dump() for t in req.mcp_tools],
        executor=_host_mcp_executor,
    )
    return build_agent_graph(
        _model,
        registry,
        checkpointer=_checkpointer,
        system_prompt=system_prompt,
        extra_tools=lc_mcp_tools,
        mcp_executor=_host_mcp_executor,
    )


@app.post("/chat")
def chat(req: ChatRequest) -> dict[str, Any]:
    thread_id = req.thread_id or str(uuid4())
    graph = _select_graph_for_request(req)
    cfg = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 15,
    }

    user_content = req.prompt
    if req.active_file:
        user_content = f"[Active file: {req.active_file}]\n{req.prompt}"

    print(f"[api] invoking graph for thread={thread_id}", flush=True)
    for chunk in graph.stream(
        {"messages": [{"role": "user", "content": user_content}]},
        config=cfg,
        stream_mode="updates",
    ):
        print(f"[api] update keys: {list(chunk.keys())}", flush=True)

    state = graph.get_state(cfg)
    final_values = state.values if state and state.values else {}
    interrupt_payload = _extract_interrupt_payload(state)
    print(
        f"[api] graph finished for thread={thread_id}, interrupted={interrupt_payload is not None}",
        flush=True,
    )
    return _format_graph_output(thread_id, final_values, interrupt_payload)


@app.post("/chat/approve")
def approve(req: ApproveRequest) -> dict[str, Any]:
    graph = _change_graph if req.mode == "Change" else _ask_graph
    cfg = {
        "configurable": {"thread_id": req.thread_id},
        "recursion_limit": 15,
    }
    for chunk in graph.stream(
        Command(resume=req.approved),
        config=cfg,
        stream_mode="updates",
    ):
        print(f"[api] approve update keys: {list(chunk.keys())}", flush=True)

    state = graph.get_state(cfg)
    final_values = state.values if state and state.values else {}
    interrupt_payload = _extract_interrupt_payload(state)
    return _format_graph_output(req.thread_id, final_values, interrupt_payload)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)