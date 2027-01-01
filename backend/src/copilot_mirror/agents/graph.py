from pathlib import Path
from typing import Annotated, TypedDict

from langchain_core.runnables import RunnableConfig

from copilot_mirror.core.config import load_backend_env

load_backend_env()

from langchain_core.messages import AIMessage, AnyMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Command

from copilot_mirror.agents.agent_graph import (
    ASK_MODE_SYSTEM_PROMPT,
    CHANGE_MODE_SYSTEM_PROMPT,
    build_agent_graph,
)
from copilot_mirror.agents.intent import classify_intent
from copilot_mirror.core.model import create_model
from copilot_mirror.tools.registry import build_workspace_registries
from copilot_mirror.workspace.model import Workspace

class AssistantState(TypedDict):
    user_request: str
    intent: str
    needs_workspace: bool
    risk: str
    messages: Annotated[list[AnyMessage], add_messages]
    error: str | None
    error_type: str | None


model = create_model(temperature=0.0)
workspace = Workspace.from_path(Path.cwd())
read_registry, write_registry = build_workspace_registries(workspace)

checkpointer = InMemorySaver()
read_agent_graph = build_agent_graph(model, read_registry, checkpointer, system_prompt=ASK_MODE_SYSTEM_PROMPT)
change_agent_graph = build_agent_graph(model, write_registry, checkpointer, system_prompt=CHANGE_MODE_SYSTEM_PROMPT)


def classify_node(state: AssistantState) -> dict:
    print("\nNode classify")
    decision = classify_intent(
        model=model,
        user_request=state["user_request"],
    )
    return {
        "intent": decision.intent,
        "needs_workspace": decision.needs_workspace,
        "risk": decision.risk,
        "error": None,
        "error_type": None,
    }


def general_node(state: AssistantState) -> dict:
    print("\nNode general")
    try:
        response = model.invoke(state["messages"])
        return {
            "messages": [response],
            "error": None,
            "error_type": None,
        }
    except Exception as e:
        return {
            "error": "The AI Model could not complete the request",
            "error_type": type(e).__name__,
        }


def code_question_node(state: AssistantState, config: RunnableConfig) -> dict:
    print("\nNode code_question")
    try:
        result = read_agent_graph.invoke({"messages": state["messages"]}, config=config)
        return {
            "messages": result["messages"],
            "error": None,
            "error_type": None,
        }
    except Exception as e:
        return {
            "error": str(e),
            "error_type": type(e).__name__,
        }


def code_changes_node(state: AssistantState, config: RunnableConfig) -> dict:
    print("\nNode code_changes")
    try:
        resume_value = state.get("__resume__")
        graph_input = (
            Command(resume = resume_value)
            if resume_value is not None
            else {"messages": state["messages"]}
        )
        result = change_agent_graph.invoke(graph_input, config=config)
        return {
            "messages": result["messages"],
            "error": None,
            "error_type": None,
        }
    except Exception as e:
        return {
            "error": str(e),
            "error_type": type(e).__name__,
        }


def route_by_intent(state: AssistantState) -> str:
    return state["intent"]


def error_node(state: AssistantState) -> dict:
    print("\nNode Error")
    return {
        "messages": [
            AIMessage(
                content=state.get("error") or "An unexpected error occurred"
            )
        ]
    }


def route_after_general(state: AssistantState) -> str:
    if state.get("error"):
        return "error"
    return END


builder = StateGraph(AssistantState)
builder.add_node("classify", classify_node)
builder.add_node("general", general_node)
builder.add_node("code_question", code_question_node)
builder.add_node("code_changes", code_changes_node)
builder.add_node("error", error_node)

builder.add_edge(START, "classify")
builder.add_conditional_edges(
    "classify",
    route_by_intent,
    {
        "general_question": "general",
        "code_question": "code_question",
        "code_changes": "code_changes",
    },
)
builder.add_conditional_edges("general", route_after_general)
builder.add_edge("code_question", END)
builder.add_edge("code_changes", END)
builder.add_edge("error", END)

checkpointer = InMemorySaver()
graph = builder.compile(checkpointer=checkpointer)
