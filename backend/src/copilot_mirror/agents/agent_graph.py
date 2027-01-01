from collections.abc import Awaitable, Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Any, TypedDict
import asyncio

from copilot_mirror.core.config import load_backend_env

load_backend_env()

from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.errors import GraphInterrupt
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import RetryPolicy

from copilot_mirror.tools.registry import ToolRegistry

ASK_MODE_SYSTEM_PROMPT = """
You are in Ask Mode (read-only) for this workspace.
1. Use built-in tools (project_overview, list_files, search_text, search_symbols, and read_file) to inspect the codebase.
2. Answer accurately with exact file paths and symbol names.
3. Do not claim any files were modified.
4. If a tool returns an error or no results, do not repeat the exact same call; adjust once or explain clearly.
"""

CHANGE_MODE_SYSTEM_PROMPT = """
You are in Change Mode for this workspace.
1. Inspect relevant files first using built-in tools (read_file, search_text, or search_symbols) before editing.
2. Prefer replace_in_file for surgical edits to existing files; use write_file only for creating new files or full rewrites.
3. Never call delete_file unless the user explicitly asks to delete a file.
4. Once the requested change is applied, stop calling write tools and give a concise summary of what changed.
5. If a tool returns an error, do not repeat the exact same call endlessly; inspect the file or explain the issue.
"""

McpToolExecutor = Callable[[str, dict[str, Any]], Awaitable[Any] | Any]


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


def _run_maybe_async(coro_or_val: Any) -> Any:
    """Run a coroutine or return value synchronously, handling running event loops if present."""
    if not asyncio.iscoroutine(coro_or_val):
        return coro_or_val
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro_or_val)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro_or_val).result()


MAX_TOOL_OUTPUT_CHARS = 8_000
MAX_MODEL_CONTEXT_CHARS = 28_000


def _truncate_tool_output(text: str, max_chars: int = MAX_TOOL_OUTPUT_CHARS) -> str:
    """Truncate tool output text if it exceeds the maximum character limit and append an explanatory note."""
    if len(text) <= max_chars:
        return text
    omitted = len(text) - max_chars
    return (
        f"{text[:max_chars]}\n\n"
        f"[Truncated: {omitted} chars omitted. Use read_file with start_line/end_line "
        "to inspect a smaller range.]"
    )


def _trim_messages_for_model(
    messages: list[AnyMessage],
    max_chars: int = MAX_MODEL_CONTEXT_CHARS,
) -> list[AnyMessage]:
    system_msgs = [m for m in messages if isinstance(m, SystemMessage)]
    body = [m for m in messages if not isinstance(m, SystemMessage)]

    def msg_len(m: AnyMessage) -> int:
        content = getattr(m, "content", "")
        return len(content) if isinstance(content, str) else len(str(content))

    total = sum(msg_len(m) for m in system_msgs) + sum(msg_len(m) for m in body)
    if total <= max_chars:
        return [*system_msgs, *body]

    # First shrink older ToolMessage bodies (keeping the last 2 tool outputs intact).
    tool_indices = [i for i, m in enumerate(body) if isinstance(m, ToolMessage)]
    for idx in tool_indices[:-2]:
        old = body[idx]
        if msg_len(old) > 400:
            body[idx] = ToolMessage(
                content=_truncate_tool_output(str(old.content), max_chars=400),
                tool_call_id=old.tool_call_id,
            )

    total = sum(msg_len(m) for m in system_msgs) + sum(msg_len(m) for m in body)
    if total <= max_chars:
        return [*system_msgs, *body]

    # If still too large, drop oldest messages from the front (stopping at a HumanMessage).
    cut = 0
    while cut < len(body) - 1 and total > max_chars:
        total -= msg_len(body[cut])
        cut += 1
    while cut < len(body) - 1 and not isinstance(body[cut], HumanMessage):
        cut += 1

    return [*system_msgs, *body[cut:]]


def make_tools_node(
    registry: ToolRegistry,
    mcp_tool_names: set[str] | None = None,
    mcp_executor: McpToolExecutor | None = None,
):
    mcp_names = mcp_tool_names or set()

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
                if name in mcp_names:
                    if mcp_executor is None:
                        raise RuntimeError(
                            f"MCP tool '{name}' called, but no host MCP executor is configured"
                        )
                    output = _run_maybe_async(mcp_executor(name, args))
                else:
                    output = registry.execute_with_approval(name, args)
            except GraphInterrupt:
                raise
            except Exception as exc:
                output = f"Error executing '{name}': {type(exc).__name__}: {exc}"

            output_str = _truncate_tool_output(str(output))
            preview = output_str.replace("\n", " ")[:180]
            print(f"[tools] {name}({list(args.keys())}) -> {preview}", flush=True)

            tool_messages.append(
                ToolMessage(content=output_str, tool_call_id=call_id)
            )

        return {"messages": tool_messages}

    return tools_node


def build_agent_graph(
    model,
    registry: ToolRegistry,
    checkpointer=None,
    system_prompt: str | None = None,
    extra_tools: Sequence[BaseTool] = (),
    mcp_executor: McpToolExecutor | None = None,
):
    all_tools = [*registry.get_tools(), *extra_tools]
    model_with_tools = model.bind_tools(all_tools)
    mcp_tool_names = {t.name for t in extra_tools}
    tools_node = make_tools_node(
        registry,
        mcp_tool_names=mcp_tool_names,
        mcp_executor=mcp_executor,
    )

    def model_node(state: AgentState) -> dict:
        print("Node Model")
        messages = list(state["messages"])
        if system_prompt and not any(isinstance(m, SystemMessage) for m in messages):
            messages = [SystemMessage(content=system_prompt), *messages]
        messages = _trim_messages_for_model(messages)
        response = model_with_tools.invoke(messages)
        return {"messages": [response]}

    MAX_AGENT_STEPS = 8

    def route_after_model(state: AgentState) -> str:
        print("Node Route After Model")
        last_message = state["messages"][-1]
        tool_calls = getattr(last_message, "tool_calls", None) or []
        if not tool_calls:
            return END

        # Count tool calls only for the current user turn, not the whole thread.
        turn_tool_count = 0
        for msg in reversed(state["messages"]):
            if isinstance(msg, HumanMessage):
                break
            if isinstance(msg, ToolMessage):
                turn_tool_count += 1

        if turn_tool_count >= MAX_AGENT_STEPS:
            print(f"Reached MAX_AGENT_STEPS ({MAX_AGENT_STEPS}) for turn; ending loop.", flush=True)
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