from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field, create_model

HostToolExecutor = Callable[[str, dict[str, Any]], Awaitable[Any] | Any]

def _json_type_to_python(prop: dict[str, Any]) -> Any:
    json_type = prop.get("type", "string")
    if json_type == "integer":
        return int
    if json_type == "number":
        return float
    if json_type == "boolean":
        return bool
    if json_type == "array":
        item_schema = prop.get("items") or {}
        return list[_json_type_to_python(item_schema)]
    if json_type == "object":
        return dict[str, Any]
    return str


def build_args_model(tool_name: str, input_schema: dict[str, Any] | None) -> type[BaseModel]:
    schema = input_schema or {}
    properties: dict[str, Any] = schema.get("properties") or {}
    required: set[str] = set(schema.get("required") or [])

    fields: dict[str, tuple[Any, Any]] = {}
    for field_name, prop in properties.items():
        if not isinstance(prop, dict):
            continue
        py_type = _json_type_to_python(prop)
        description = prop.get("description", "")
        if field_name in required:
            fields[field_name] = (py_type, Field(..., description=description))
        else:
            default_val = prop.get("default", None)
            fields[field_name] = (py_type | None, Field(default=default_val, description=description))

    model_name = f"{''.join(part.capitalize() for part in tool_name.split('_'))}Args"
    return create_model(model_name, __config__=ConfigDict(extra="allow"), **fields)


def mcp_schemas_to_langchain_tools(
    mcp_tools: list[dict[str, Any]],
    executor: HostToolExecutor,
) -> list[StructuredTool]:
    """
    `mcp_tools` items look like:
    {
        "qualified_name": "copilot_mirror_workspace__list_workspace_files",
        "description": "List relative file paths under a workspace subdirectory.",
        "input_schema": { ... }
    }
    """
    lc_tools: list[StructuredTool] = []

    for tool_def in mcp_tools:
        qualified_name = str(tool_def["qualified_name"])
        description = str(tool_def.get("description") or f"MCP tool {qualified_name}")
        input_schema = tool_def.get("input_schema") or {}
        args_schema = build_args_model(qualified_name, input_schema)

        async def _invoke(_tool_name: str = qualified_name, **kwargs: Any) -> str:
            cleaned = {k: v for k, v in kwargs.items() if v is not None}
            raw_result = executor(_tool_name, cleaned)
            result = await raw_result if hasattr(raw_result, "__await__") else raw_result
            return str(result)

        lc_tools.append(
            StructuredTool.from_function(
                coroutine=_invoke,
                name=qualified_name,
                description=description,
                args_schema=args_schema,
            )
        )

    return lc_tools