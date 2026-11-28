import pytest

from copilot_mirror.errors import ToolError
from copilot_mirror.tools.registry import ToolRegistry, ApprovalPolicy, ToolDefinition, ToolRisk
from copilot_mirror.tools.tools import calculate_percentage, get_current_time, save_note

@pytest.fixture
def registry():
    return ToolRegistry(
        tools=[
            ToolDefinition(
                tool=get_current_time,
                risk=ToolRisk.READ,
                approval=ApprovalPolicy.NEVER
            ),
            ToolDefinition(
                tool=calculate_percentage,
                risk=ToolRisk.READ,
                approval=ApprovalPolicy.NEVER
            ),
            ToolDefinition(
                tool=save_note,
                risk=ToolRisk.WRITE,
                approval=ApprovalPolicy.ALWAYS
            ),
        ]
    )

def test_calculate_percentage(registry):
    result = registry.execute(
        name="calculate_percentage",
        arguments={
            "amount": 500000,
            "percentage": 1.5
        }
    )

    assert result == 7500.0

def test_save_note_requires_approval(registry):
    definition = registry.get_definition("save_note")

    assert definition.risk == ToolRisk.WRITE
    assert definition.approval == ApprovalPolicy.ALWAYS

def test_unknown_tool_is_rejected(registry):
    with pytest.raises(ToolError):
        registry.execute(name = "dangerous_unkonwn_tool", arguments={}),
