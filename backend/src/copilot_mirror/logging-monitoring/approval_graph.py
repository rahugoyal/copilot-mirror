from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt


class State(TypedDict):
    number: int
    result: int | None


def approval_node(state: State):
    approved = interrupt({
        "question": "Allow multiplication?",
        "number": state["number"],
    })

    if approved:
        return {
            "result": state["number"] * 10,
        }
    return {
        "result": None,
    }

builder = StateGraph(State)

builder.add_node("approval", approval_node)
builder.add_edge(START, "approval")
builder.add_edge("approval", END)

graph = builder.compile(
    checkpointer=InMemorySaver()
)

