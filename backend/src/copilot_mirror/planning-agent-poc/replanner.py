from typing import Literal
from pydantic import BaseModel, Field
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

class ReplanDecision(BaseModel):
    action: Literal["continue", "finish"]
    remaining_steps: list[str] = Field(default_factory=list)

    final_answer: str | None = None


llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0,
)

structured_llm = llm.with_structured_output(ReplanDecision)

prompt = ChatPromptTemplate.from_messages([(
    "system",
    """
    You are a replanning agent.
    
    Review:
    1. the original user goal
    2. the remining plan
    3. the completed execution results
    
    Decide whether the goal has been completed.
    
    if more work is required:
    - action = continue
    - return only the steps that are still required
    
    if the goal has been completed:
    - action = finish
    - remaining_steps must be empty
    - provide the final answer
    
    Do not execute tools yourself.
    """
),
    "human",
    """
    Goal : {goal}
    
    Remaining plan: {remaining_plan}
    
    Completed work: {completed_steps}
    """
])

replanner_chain = prompt | structured_llm

def replan(goal: str, remaining_plan: list[str], completed_steps: list[str]) -> dict | BaseModel:
    return replanner_chain.invoke({
        "goal": goal,
        "completed_steps": completed_steps,
        "remaining_plan": remaining_plan,
    })