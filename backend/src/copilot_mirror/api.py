from pathlib import Path
from typing import Any, Literal
from uuid import uuid4
import os

from dotenv import load_dotenv

load_dotenv(override=True)
from fastapi import FastAPI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import BaseModel

from copilot_mirror.agent_graph import (
    ASK_MODE_SYSTEM_PROMPT,
    CHANGE_MODE_SYSTEM_PROMPT,
    build_agent_graph,
)
from copilot_mirror.model import create_model
from copilot_mirror.tools.registry import build_workspace_registries
from copilot_mirror.workspace.model import Workspace

app = FastAPI(title="Copilot Mirror Local Bridge")

WORKSPACE_ROOT = Path(os.getenv("COPILOT_MIRROR_WORKSPACE", "/Users/rahul/Projects/copilot-mirror"))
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


class ChatRequest(BaseModel):
    thread_id: str | None = None
    mode: Literal["Ask", "Change"] = "Ask"
    prompt: str
    active_file: str | None = None


class ApproveRequest(BaseModel):
    thread_id: str
    mode: Literal["Ask", "Change"] = "Change"
    approved: bool


def _format_graph_output(thread_id: str, out: dict[str, Any]) -> dict[str, Any]:
    interrupts = out.get("__interrupt__")
    if interrupts:
        first_interrupt = interrupts[0]
        payload = getattr(first_interrupt, "value", first_interrupt)
        return {
            "thread_id": thread_id,
            "status": "approval_required",
            "reply": None,
            "interrupt": payload,
        }

    last_msg = out["messages"][-1] if out.get("messages") else None
    reply_text = getattr(last_msg, "content", "") if last_msg else ""
    return {
        "thread_id": thread_id,
        "status": "completed",
        "reply": reply_text,
        "interrupt": None,
    }

@app.post("/chat")
def chat(req: ChatRequest) -> dict[str, Any]:
  thread_id = req.thread_id or str(uuid4())
  graph = _change_graph if req.mode == "Change" else _ask_graph
  cfg = {
      "configurable": {"thread_id": thread_id},
      "recursion_limit": 15,
  }

  user_content = req.prompt
  if req.active_file:
    user_content = f"[Active file: {req.active_file}]\n{req.prompt}"

  print(f"[api] invoking graph for thread={thread_id}", flush=True)
  out = None
  for chunk in graph.stream(
      {"messages": [{"role": "user", "content": user_content}]},
      config=cfg,
      stream_mode="updates",
  ):
    print(f"[api] update keys: {list(chunk.keys())}", flush=True)
    for node_name, payload in chunk.items():
      if isinstance(payload, dict) and payload.get("messages"):
        out = payload

  # Fetch full thread state so _format_graph_output has all messages
  state = graph.get_state(cfg)
  final_values = state.values if state and state.values else (out or {})
  print(f"[api] graph finished for thread={thread_id}", flush=True)
  return _format_graph_output(thread_id, final_values)

@app.post("/chat/approve")
def approve(req: ApproveRequest) -> dict[str, Any]:
    graph = _change_graph if req.mode == "Change" else _ask_graph
    cfg = {"configurable": {"thread_id": req.thread_id}}
    out = graph.invoke(Command(resume=req.approved), config=cfg)
    return _format_graph_output(req.thread_id, out)
