import time
import uuid
from typing import Literal

from groq import BadRequestError
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field

from copilot_mirror.core.errors import ModelError


class IntentDecision(BaseModel):
    intent: Literal["general_question", "code_question", "code_changes"] = Field(
        description="The type of user request"
    )
    needs_workspace: bool = Field(
        description="Whether answering requires access to workspace code"
    )
    risk: Literal["read_only", "write"] = Field(
        description="Whether the request only reads information or modifies files"
    )


INTENT_SYSTEM_PROMPT = """
You classify user requests for a coding assistant into one of three intents:
- "general_question": General knowledge, concepts, math, or non-repository questions that do NOT depend on inspecting or modifying this project's codebase.
- "code_question": Questions about THIS codebase, architecture, files, functions, classes, tools, routing, errors, or how something is implemented here (read-only; no file edits). Set needs_workspace=true and risk="read_only".
- "code_changes": Requests to create, edit, refactor, fix, patch, or delete files/code in THIS workspace. Set needs_workspace=true and risk="write".

Rule of thumb:
If the user asks "how does X work", "where is X", "explain X", or asks about files/graphs/tools/classes/functions in the project, prefer "code_question" with needs_workspace=true and risk="read_only".

Examples:
User: "What is a Python decorator?"
-> intent="general_question", needs_workspace=false, risk="read_only"

User: "How does intent routing work and where are workspace tools registered?"
-> intent="code_question", needs_workspace=true, risk="read_only"

User: "List the files in this project and explain graph.py"
-> intent="code_question", needs_workspace=true, risk="read_only"

User: "Add a replace_in_file tool to workspace_tools.py"
-> intent="code_changes", needs_workspace=true, risk="write"
"""

intent_prompt = ChatPromptTemplate.from_messages(
    [
        ("system", INTENT_SYSTEM_PROMPT),
        ("human", "Classify this request:\n{user_request}"),
    ]
)


def _fallback_decision(user_request: str) -> IntentDecision:
    lowered = user_request.lower()
    write_keywords = (
        "add ",
        "create ",
        "edit ",
        "update ",
        "fix ",
        "refactor ",
        "delete ",
        "remove ",
        "write ",
        "patch ",
        "modify ",
    )
    code_keywords = (
        "workspace",
        "codebase",
        "repo",
        "repository",
        "file",
        "graph",
        "node",
        "tool",
        "registry",
        "intent",
        "class",
        "function",
        "symbol",
        ".py",
        "where is",
        "how does",
    )

    if any(k in lowered for k in write_keywords) and any(
        k in lowered for k in code_keywords
    ):
        return IntentDecision(
            intent="code_changes", needs_workspace=True, risk="write"
        )
    if any(k in lowered for k in code_keywords):
        return IntentDecision(
            intent="code_question", needs_workspace=True, risk="read_only"
        )
    return IntentDecision(
        intent="general_question", needs_workspace=False, risk="read_only"
    )


def classify_intent(model: ChatGroq, user_request: str) -> IntentDecision:
    cleaned_request = (user_request or "").strip()
    if not cleaned_request:
        raise ValueError("user_request cannot be empty")

    intent_model = model.with_structured_output(IntentDecision)
    intent_chain = intent_prompt | intent_model

    request_id = str(uuid.uuid4())
    started_at = time.perf_counter()

    try:
        decision = intent_chain.invoke({"user_request": cleaned_request})
        duration_ms = (time.perf_counter() - started_at) * 1000
        print(
            f"[MODEL request_id={request_id}, operation=intent_classification "
            f"duration_ms={duration_ms:.0f} status=success]"
        )
        return decision
    except BadRequestError as e:
        duration_ms = (time.perf_counter() - started_at) * 1000
        if "tool_use_failed" in str(e):
            fallback = _fallback_decision(cleaned_request)
            print(
                f"[MODEL request_id={request_id}, operation=intent_classification "
                f"duration_ms={duration_ms:.0f} status=fallback intent={fallback.intent}]"
            )
            return fallback
        print(
            f"[MODEL request_id={request_id}, operation=intent_classification "
            f"duration_ms={duration_ms:.0f} status=failed error_type={type(e).__name__}]"
        )
        raise ModelError(
            user_message="The AI model is temporarily unavailable",
            original_error=e,
        ) from e
    except Exception as e:
        duration_ms = (time.perf_counter() - started_at) * 1000
        print(
            f"[MODEL request_id={request_id}, operation=intent_classification "
            f"duration_ms={duration_ms:.0f} status=failed error_type={type(e).__name__}]"
        )
        raise ModelError(
            user_message="The AI model is temporarily unavailable",
            original_error=e,
        ) from e