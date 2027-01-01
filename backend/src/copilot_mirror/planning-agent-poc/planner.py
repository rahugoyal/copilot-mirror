from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field

class Plan(BaseModel):
    steps: list[str] = Field(
        description="Ordered steps required to achieve the user's goal"
    )

llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0,
)

structured_llm = llm.with_structured_output(Plan)



prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            """
            You are a planning agent.
            Break the user's request into small, ordered, executable steps.
            
            Do not execute the steps.
            Do not calculate the final answer.
            Only generate a plan.
            """
        ),
        ("human", "{goal}")
    ]
)

planner_chain = prompt | structured_llm

def create_plan(goal: str) -> Plan:
    return planner_chain.invoke({"goal": goal})