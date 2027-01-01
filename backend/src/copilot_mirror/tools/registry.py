from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any

from langchain_core.tools import BaseTool
from langgraph.types import interrupt

from copilot_mirror.core.errors import ToolError
from copilot_mirror.tools.workspace_tools import (
    create_delete_file_tool,
    create_list_files_tool,
    create_project_overview_tool,
    create_read_file_tool,
    create_replace_in_file_tool,
    create_search_symbols_tool,
    create_search_text_tool,
    create_write_file_tool,
)
from copilot_mirror.workspace.model import Workspace


class ToolRisk(str, Enum):
    READ = "read"
    WRITE = "write"


class ApprovalPolicy(str, Enum):
    NEVER = "never"
    ALWAYS = "always"


@dataclass(frozen=True)
class ToolDefinition:
    tool: BaseTool
    risk: ToolRisk
    approval: ApprovalPolicy = ApprovalPolicy.NEVER
    handler: Callable[[dict[str, Any]], str] | None = None


class ToolRegistry:
    def __init__(self, tools: list[ToolDefinition] | None = None):
        self._definitions: dict[str, ToolDefinition] = {}
        for item in tools or []:
            self.register(item)

    def register(self, definition: ToolDefinition) -> None:
        name = getattr(definition.tool, "name", None)
        if not name:
            raise ToolError("Tool must define a non-empty name")
        self._definitions[name] = definition

    def get_definition(self, name: str) -> ToolDefinition | None:
        return self._definitions.get(name)

    def get_tools(self) -> list[BaseTool]:
        return [definition.tool for definition in self._definitions.values()]

    def execute(self, name: str, arguments: dict[str, Any]) -> str:
        definition = self._definitions.get(name)
        if definition is None:
            raise ToolError(f"Tool '{name}' not found")
        if definition.handler is not None:
            return str(definition.handler(arguments))
        return str(definition.tool.invoke(arguments))

    def execute_with_approval(self, tool_name: str, tool_args: dict[str, Any]) -> str:
        definition = self.get_definition(tool_name)

        if definition is not None and definition.approval == ApprovalPolicy.ALWAYS:
            print(
                f"[registry] interrupting for tool={tool_name} args={tool_args}",
                flush=True,
            )
            decision = interrupt(
                {
                    "action": "approve_tool_call",
                    "tool": tool_name,
                    "risk": definition.risk.value,
                    "args": tool_args,
                }
            )


            approved = (
                decision is True
                or (
                    isinstance(decision, str)
                    and decision.strip().lower() in {"y", "yes", "approve", "approved"}
                )
                or (isinstance(decision, dict) and bool(decision.get("approved")))
            )

            if not approved:
                return (
                    f"Tool '{tool_name}' was not approved by the user; "
                    "no workspace changes were made."
                )

        return self.execute(tool_name, tool_args)


def build_workspace_registries(
    workspace: Workspace,
) -> tuple[ToolRegistry, ToolRegistry]:
    read_file = create_read_file_tool(workspace)
    list_files = create_list_files_tool(workspace)
    search_text = create_search_text_tool(workspace)
    project_overview = create_project_overview_tool(workspace)
    search_symbols = create_search_symbols_tool(workspace)

    write_file = create_write_file_tool(workspace)
    replace_in_file = create_replace_in_file_tool(workspace)
    delete_file = create_delete_file_tool(workspace)

    read_definitions = [
        ToolDefinition(tool=read_file, risk=ToolRisk.READ, approval=ApprovalPolicy.NEVER),
        ToolDefinition(tool=list_files, risk=ToolRisk.READ, approval=ApprovalPolicy.NEVER),
        ToolDefinition(tool=search_text, risk=ToolRisk.READ, approval=ApprovalPolicy.NEVER),
        ToolDefinition(
            tool=project_overview, risk=ToolRisk.READ, approval=ApprovalPolicy.NEVER
        ),
        ToolDefinition(
            tool=search_symbols, risk=ToolRisk.READ, approval=ApprovalPolicy.NEVER
        ),
    ]

    write_definitions = [
        *read_definitions,
        ToolDefinition(
            tool=write_file, risk=ToolRisk.WRITE, approval=ApprovalPolicy.ALWAYS
        ),
        ToolDefinition(
            tool=replace_in_file, risk=ToolRisk.WRITE, approval=ApprovalPolicy.ALWAYS
        ),
        ToolDefinition(
            tool=delete_file, risk=ToolRisk.WRITE, approval=ApprovalPolicy.ALWAYS
        ),
    ]

    return ToolRegistry(read_definitions), ToolRegistry(write_definitions)