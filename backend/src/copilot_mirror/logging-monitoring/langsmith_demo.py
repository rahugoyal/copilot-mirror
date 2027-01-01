from dotenv import load_dotenv
from langgraph.types import Command
from langsmith import traceable

load_dotenv(override=True)

from langchain_groq import ChatGroq
from .approval_graph import graph

llm = ChatGroq(
    model="openai/gpt-oss-120b"
)


@traceable(run_type="tool", name="database-connection")
def database_connection(user_id:int):
    if user_id == 999:
        raise ValueError("database connection failed")

    return {
        "user_id": user_id,
        "name": "Rahul"
    }

@traceable(name="agent")
def agent(user_id:int):
    try:
        data = database_connection(user_id)
        return data
    except ValueError as e:
        return {
            "user_id": user_id,
            "status": "failed"
        }

agent(999)

