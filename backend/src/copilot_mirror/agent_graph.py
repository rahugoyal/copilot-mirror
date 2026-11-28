from typing import Annotated, TypedDict

from dotenv import load_dotenv

load_dotenv(override=True)

from langchain_core.messages import AnyMessage, ToolMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import RetryPolicy
from langgraph.errors import GraphInterrupt
from copilot_mirror.tools.registry import ToolRegistry

ASK_MODE_SYSTEM_PROMPT = """
You are in Ask Mode (read-only) for this workspace.
1. Use project_overview, list_files, search_text, search_symbols, and read_file to inspect the codebase.
2. Answer accurately with exact file paths and symbol names.
3. Do not claim any files were modified.
"""

CHANGE_MODE_SYSTEM_PROMPT = """
You are in Change Mode for this workspace.
1. Inspect relevant files first using read_file, search_text, or search_symbols before editing.
2. Prefer replace_in_file for surgical edits to existing files; use write_file only for creating new files or full rewrites.
3. Never call delete_file unless the user explicitly asks to delete a file.
4. Keep changes minimal, accurate, and aligned with existing code style.
"""

class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


def make_tools_node(registry: ToolRegistry):
    def tools_node(state: AgentState) -> dict:
        messages = state["messages"]
        last_message = messages[-1]
        tool_calls = getattr(last_message, "tool_calls", None) or []

        tool_messages: list[ToolMessage] = []
        for call in tool_calls:
            name = call["name"]
            args = call.get("args") or {}
            call_id = call["id"]

            try:
                output = registry.execute_with_approval(name, args)
            except GraphInterrupt:
                raise
            except Exception as exc:
                output = f"Error executing '{name}': {type(exc).__name__}: {exc}"
            tool_messages.append(
                ToolMessage(content=str(output), tool_call_id=call_id)
            )

        return {"messages": tool_messages}

    return tools_node


def build_agent_graph(model, registry: ToolRegistry, checkpointer=None, system_prompt: str | None = None,):
    model_with_tools = model.bind_tools(registry.get_tools())
    tools_node = make_tools_node(registry)

    def model_node(state: AgentState) -> dict:
        print("Node Model")
        messages = list(state["messages"])
        if system_prompt and not any(isinstance(m, SystemMessage) for m in messages):
            messages = [SystemMessage(content=system_prompt), *messages]
        response = model_with_tools.invoke(messages)
        return {"messages": [response]}

    MAX_AGENT_STEPS = 8

    def route_after_model(state: AgentState) -> str:
        print("Node Route After Model")
        last_message = state["messages"][-1]
        tool_calls = getattr(last_message, "tool_calls", None) or []
        if not tool_calls:
            return END

        tool_message_count = sum(
            1 for m in state["messages"] if isinstance(m, ToolMessage)
        )
        if tool_message_count >= MAX_AGENT_STEPS:
            print(f"Reached MAX_AGENT_STEPS ({MAX_AGENT_STEPS}); ending loop.")
            return END

        return "tools"

    model_retry_policy = RetryPolicy(
        max_attempts=3,
        initial_interval=1.0,
        backoff_factor=2.0,
        max_interval=5.0,
        jitter=True,
    )

    builder = StateGraph(AgentState)
    builder.add_node("model", model_node, retry_policy=model_retry_policy)
    builder.add_node("tools", tools_node)

    builder.add_edge(START, "model")
    builder.add_conditional_edges("model", route_after_model)
    builder.add_edge("tools", "model")

    return builder.compile(checkpointer=checkpointer)