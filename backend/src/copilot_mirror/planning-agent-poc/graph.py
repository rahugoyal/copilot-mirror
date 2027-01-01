from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from executor import execute_step
from planner import create_plan
from replanner import replan


class AgentState(TypedDict):
    goal: str
    plan: list[str]
    current_step: int
    completed_steps: list[str]
    last_result: str
    final_answer: str
    status: str


def planner_node(state: AgentState):
    plan = create_plan(state["goal"])

    return {
        "plan": plan.steps,
        "current_step": 0,
        "completed_steps": [],
        "last_result": "",
        "status": "running",
    }


def executor_node(state: AgentState):
    step_number = state["current_step"]
    step = state["plan"][step_number]
    print(f"executing step {step_number + 1} : {step}")
    result = execute_step(step, state["completed_steps"])
    return {
        "completed_steps": state["completed_steps"] + [f"Step: {step}\nResult: {result}"],
        "current_step": step_number + 1,
        "last_result": result,
    }


def replanner_node(state: AgentState):
    remaining_plan = state["plan"][state["current_step"]:]

    decision = replan(
        goal=state["goal"],
        remaining_plan=remaining_plan,
        completed_steps=state["completed_steps"],
    )

    if decision.action == "finish":
        return {
            "plan": [],
            "current_step": 0,
            "status": "finished",
            "final_answer": decision.final_answer or state["last_result"]
        }
    return {
        "plan": decision.remaining_steps,
        "current_step": 0,
        "status" : "running",
    }

def route_after_replanner(state: AgentState):
    if state["status"] == "finished":
        return "end"
    return "continue"


builder = StateGraph(AgentState)
builder.add_node("planner", planner_node)
builder.add_node("executor", executor_node)
builder.add_node("replanner", replanner_node)


builder.add_edge(START, "planner")
builder.add_edge("planner", "executor")
builder.add_edge("executor", "replanner")


builder.add_conditional_edges(
    "replanner",
    route_after_replanner,
    {
        "continue": "executor",
        "end": END,
    }
)

graph = builder.compile()
