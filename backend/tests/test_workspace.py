from pathlib import Path

import pytest

from copilot_mirror.workspace.model import Workspace

@pytest.fixture
def temp_path(tmp_path):
    return tmp_path


def test_workspace_allows_path_inside_workspace(temp_path):
    workspace = Workspace.from_path(str(temp_path))
    result = workspace.resolve_path("src/main.py")

    assert result == (temp_path / "src/main.py").resolve()

def test_workspace_allows_path_outside_workspace(temp_path):
    workspace = Workspace.from_path(str(temp_path))

    try:
        workspace.resolve_path("../secret.txt")
        assert False, "Expected permission error"
    except PermissionError:
        pass

def test_workspace_blocks_env_file(temp_path):
    workspace = Workspace.from_path(str(temp_path))

    with pytest.raises(PermissionError):
        workspace.resolve_path(".env")

def test_workspace_blocks_private_key(temp_path):
    workspace = Workspace.from_path(str(temp_path))

    with pytest.raises(PermissionError):
        workspace.resolve_path("certificates/private.key")

def test_workspace_blocks_environment_variants(temp_path):
    workspace = Workspace.from_path(str(temp_path))

    with pytest.raises(PermissionError):
        workspace.resolve_path(".env.production")

def test_git_directory_is_ignored(temp_path):
    workspace = Workspace.from_path(str(temp_path))

    path = workspace.resolve_path(".git/config")

    assert workspace.is_ignored(path) is True


def test_git_directory_is_not_ignored(temp_path):
    workspace = Workspace.from_path(str(temp_path))

    path = workspace.resolve_path("src/main.py")

    assert workspace.is_ignored(path) is False

def test_workspace_blocks_symlink_escape(tmp_path):
    workspace = Workspace.from_path(str(tmp_path))

    outside_file = tmp_path.parent / "secret.txt"
    outside_file.write_text("super-secret")

    symlink = tmp_path / "secret-link"
    symlink.symlink_to(outside_file)

    with pytest.raises(PermissionError):
        workspace.resolve_path("secret-link")


def test_list_files_discovers_safe_files_only(temp_path):
    (temp_path / "src").mkdir()
    (temp_path / "src" / "main.py").write_text("print('hello')")
    (temp_path / ".env").write_text("print('API_KEY'=secret)")
    (temp_path / ".git").mkdir()
    (temp_path / ".git" / "config").write_text("git config")

    workspace = Workspace.from_path(str(temp_path))
    files = workspace.list_files()

    relative_files = [
        path.relative_to(temp_path)
        for path in files
    ]

    assert relative_files == [Path("src/main.py")]

def test_list_files_skips_binary_files(temp_path):
    (temp_path / "main.py").write_text("print('hello')")
    (temp_path / "image.png").write_bytes(b"\x89PNG")

    workspace = Workspace.from_path(str(temp_path))
    files = workspace.list_files()

    names = [path.name for path in files]

    assert "main.py" in names
    assert "image.png" not in names

def test_list_files_skips_large_files(temp_path):
    large_files = temp_path / "huge.txt"
    large_files.write_text("x"*1_000_001)

    workspace = Workspace.from_path(str(temp_path))

    files = workspace.list_files()
    assert large_files not in files

def test_list_files_allows_text_file_without_extension(temp_path):
    dockerfile = temp_path / "Dockerfile"
    dockerfile.write_text("FROM python:3.12")

    workspace = Workspace.from_path(str(temp_path))

    files = workspace.list_files()
    assert dockerfile in files

def test_list_files_skips_binary_content(temp_path):
    fake_text_file = temp_path / "fake.txt"
    fake_text_file.write_bytes(b"hello\x00binary")

    workspace = Workspace.from_path(str(temp_path))

    files = workspace.list_files()
    assert fake_text_file not in files

def test_discover_files_return_metadata(temp_path):
    source = temp_path / "main.py"
    source.write_text("print('hello')")

    workspace = Workspace.from_path(str(temp_path))

    files = workspace.discover_files()

    assert len(files) == 1

    file = files[0]

    assert file.path == source
    assert file.relative_path == Path("main.py")
    assert file.extension == ".py"
    assert file.size_bytes == source.stat().st_size

def test_read_file_returns_contents(temp_path):
    (temp_path / "main.py").write_text("print('hi')")
    workspace = Workspace.from_path(temp_path)

    assert workspace.read_file("main.py") == "print('hi')"


def test_read_file_blocks_ignored_directory(temp_path):
    (temp_path / ".git").mkdir()
    (temp_path / ".git" / "config").write_text("x")
    workspace = Workspace.from_path(temp_path)

    with pytest.raises(PermissionError):
        workspace.read_file(".git/config")


def test_read_file_missing_file(temp_path):
    workspace = Workspace.from_path(temp_path)

    with pytest.raises(FileNotFoundError):
        workspace.read_file("nope.py")


def test_read_file_rejects_directory(temp_path):
    (temp_path / "src").mkdir()
    workspace = Workspace.from_path(temp_path)

    with pytest.raises(ValueError):
        workspace.read_file("src")


def test_discover_files_returns_all_files(temp_path):
    (temp_path / "a.py").write_text("a")
    (temp_path / "b.py").write_text("b")
    workspace = Workspace.from_path(temp_path)

    assert len(workspace.discover_files()) == 2