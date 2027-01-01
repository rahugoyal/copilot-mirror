import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from dotenv import load_dotenv

BACKEND_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
load_dotenv(dotenv_path=BACKEND_ENV_FILE, override=True)

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from copilot_mirror.agents.agent_graph import (
    ASK_MODE_SYSTEM_PROMPT,
    CHANGE_MODE_SYSTEM_PROMPT,
    build_agent_graph,
)
from copilot_mirror.api.schemas import ApproveRequest, ChatRequest
from copilot_mirror.core.model import create_model
from copilot_mirror.mcp.tools import mcp_schemas_to_langchain_tools
from copilot_mirror.tools.registry import ToolRegistry, build_workspace_registries
from copilot_mirror.workspace.model import Workspace

DEFAULT_WORKSPACE_ROOT = Path(
    os.getenv("COPILOT_MIRROR_WORKSPACE", "/Users/rahul/PycharmProjects/copilot-mirror")
).resolve()

_model = create_model(temperature=0.0)
_checkpointer = InMemorySaver()
_session_lock = threading.Lock()


@dataclass
class WorkspaceSession:
    workspace: Workspace
    read_registry: ToolRegistry
    write_registry: ToolRegistry
    ask_graph: Any
    change_graph: Any


_workspace_sessions: dict[Path, WorkspaceSession] = {}
_thread_workspaces: dict[str, Path] = {}
_thread_graphs: dict[str, Any] = {}


def get_workspace_session(workspace_root: str | None = None) -> WorkspaceSession:
    raw_root = Path(workspace_root).expanduser().resolve() if workspace_root else DEFAULT_WORKSPACE_ROOT
    with _session_lock:
        existing = _workspace_sessions.get(raw_root)
        if existing is not None:
            return existing

        workspace = Workspace.from_path(raw_root)
        read_registry, write_registry = build_workspace_registries(workspace)
        session = WorkspaceSession(
            workspace=workspace,
            read_registry=read_registry,
            write_registry=write_registry,
            ask_graph=build_agent_graph(
                _model,
                read_registry,
                checkpointer=_checkpointer,
                system_prompt=ASK_MODE_SYSTEM_PROMPT,
            ),
            change_graph=build_agent_graph(
                _model,
                write_registry,
                checkpointer=_checkpointer,
                system_prompt=CHANGE_MODE_SYSTEM_PROMPT,
            ),
        )
        _workspace_sessions[raw_root] = session
        return session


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
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    if interrupt_payload is not None:
        return {
            "thread_id": thread_id,
            "workspace_root": str(workspace_root) if workspace_root else None,
            "status": "approval_required",
            "reply": None,
            "interrupt": interrupt_payload,
        }

    last_msg = values["messages"][-1] if values.get("messages") else None
    reply_text = getattr(last_msg, "content", "") if last_msg else ""
    if not reply_text and getattr(last_msg, "tool_calls", None):
        reply_text = (
            "Stopped after reaching the maximum tool-call limit for this turn. "
            "Check the backend terminal logs ([tools] ...) to see why the model kept retrying."
        )
    return {
        "thread_id": thread_id,
        "workspace_root": str(workspace_root) if workspace_root else None,
        "status": "completed",
        "reply": reply_text,
        "interrupt": None,
    }


def _select_graph_for_request(req: ChatRequest, session: WorkspaceSession):
    if not req.mcp_tools:
        return session.change_graph if req.mode == "Change" else session.ask_graph

    system_prompt = (
        CHANGE_MODE_SYSTEM_PROMPT if req.mode == "Change" else ASK_MODE_SYSTEM_PROMPT
    )
    registry = session.write_registry if req.mode == "Change" else session.read_registry

    async def _host_mcp_executor(tool_name: str, args: dict[str, Any]) -> str:
        # Hook this to IntelliJ host tool execution callback when wiring full MCP execution.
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


def _format_user_content(req: ChatRequest, workspace_root: Path) -> str:
    context_lines = [f"[Workspace: {workspace_root.name}]"]
    if req.active_file:
        active_path = Path(req.active_file)
        try:
            rel_active = active_path.resolve().relative_to(workspace_root)
            context_lines.append(f"[Active file: {rel_active}]")
        except ValueError:
            context_lines.append(f"[Active file: {req.active_file}]")
    context_lines.append(req.prompt)
    return "\n".join(context_lines)


def run_chat(req: ChatRequest) -> dict[str, Any]:
    thread_id = req.thread_id or str(uuid4())
    session = get_workspace_session(req.workspace_root)
    graph = _select_graph_for_request(req, session)

    with _session_lock:
        _thread_workspaces[thread_id] = session.workspace.root
        _thread_graphs[thread_id] = graph

    cfg = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 15,
    }
    user_content = _format_user_content(req, session.workspace.root)

    print(
        f"[api] invoking graph for thread={thread_id} workspace={session.workspace.root}",
        flush=True,
    )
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
    return _format_graph_output(
        thread_id,
        final_values,
        interrupt_payload,
        workspace_root=session.workspace.root,
    )


def run_approval(req: ApproveRequest) -> dict[str, Any]:
    with _session_lock:
        cached_graph = _thread_graphs.get(req.thread_id)
        cached_workspace = _thread_workspaces.get(req.thread_id)

    workspace_root = req.workspace_root or (str(cached_workspace) if cached_workspace else None)
    session = get_workspace_session(workspace_root)
    graph = cached_graph or (
        session.change_graph if req.mode == "Change" else session.ask_graph
    )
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
    return _format_graph_output(
        req.thread_id,
        final_values,
        interrupt_payload,
        workspace_root=session.workspace.root,
    )
