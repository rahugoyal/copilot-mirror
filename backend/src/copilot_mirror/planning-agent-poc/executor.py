from urllib import response

from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, ToolMessage
from tools import tools

llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0,
)

llm_with_tools = llm.bind_tools(tools)

tool_registry = {
    tool.name: tool
    for tool in tools
}

def execute_step(step: str, history: list[str]) -> str:
    context = "\n".join(history)

    messages = [
        HumanMessage(
            content=f"""
            Previous execution results:
            {context}
            
            Current step:
            {step}
            
            Call the appropriate tool to execute the current step.
            Use previous result when needed.
            """
        )
    ]

    response = llm_with_tools.invoke(messages)

    if not response.tool_calls:
        raise RuntimeError(f"Executor did not select tool for : {step}")

    if len(response.tool_calls) != 1:
        raise RuntimeError(f"Expected exactly one tool call")

    tool_call = response.tool_calls[0]

    tool_name = tool_call["name"]
    tool_args = tool_call["args"]

    selected_tool = tool_registry[tool_name]

    result = selected_tool.invoke(tool_args)

    return str(result)