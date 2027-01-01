import pytest

from copilot_mirror.core.errors import ToolError
from copilot_mirror.tools.registry import (
    ApprovalPolicy,
    ToolRisk,
    build_workspace_registries,
)
from copilot_mirror.workspace.model import Workspace


@pytest.fixture
def registries(tmp_path):
    (tmp_path / "sample.py").write_text("print('hello')\n", encoding="utf-8")
    workspace = Workspace.from_path(tmp_path)
    return build_workspace_registries(workspace)


def test_read_registry_has_no_write_tools(registries):
    read_registry, _ = registries
    assert read_registry.get_definition("read_file") is not None
    assert read_registry.get_definition("write_file") is None
    assert read_registry.get_definition("replace_in_file") is None
    assert read_registry.get_definition("delete_file") is None


def test_write_tools_require_approval(registries):
    _, write_registry = registries
    for tool_name in ("write_file", "replace_in_file", "delete_file"):
        definition = write_registry.get_definition(tool_name)
        assert definition is not None
        assert definition.risk == ToolRisk.WRITE
        assert definition.approval == ApprovalPolicy.ALWAYS


def test_unknown_tool_is_rejected(registries):
    read_registry, _ = registries
    with pytest.raises(ToolError):
        read_registry.execute(name="dangerous_unknown_tool", arguments={})


def test_write_file_creates_new_file(tmp_path):
    workspace = Workspace.from_path(tmp_path)
    result = workspace.write_file("notes/new_file.py", "x = 1\n")
    assert "Wrote 1 line(s)" in result
    assert (tmp_path / "notes" / "new_file.py").read_text(encoding="utf-8") == "x = 1\n"
