"""The agent examples: their approval gate covers every write tool, and a rejected write writes nothing."""

import ast
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import kb_server

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
FIXTURES = ROOT / "tests" / "fixtures"


def _set_literal(path: Path, name: str) -> set[str]:
    """The value of a module-level `name = {...}` or `[...]` of strings, without importing the example."""
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return set(ast.literal_eval(node.value))
    raise AssertionError(f"{name} not found in {path.name}")


async def _server_tools_by_tag() -> tuple[set[str], set[str]]:
    tools = await kb_server.mcp.list_tools()
    write = {t.name for t in tools if "write" in t.tags}
    return {t.name for t in tools} - write, write


@pytest.mark.anyio
async def test_langgraph_example_gates_exactly_the_server_write_tools():
    _, write = await _server_tools_by_tag()
    assert _set_literal(EXAMPLES / "langgraph_recall.py", "WRITE_TOOLS") == write


@pytest.mark.anyio
async def test_agent_sdk_example_auto_allows_only_the_server_read_tools():
    # Anything outside READ_TOOLS goes through can_use_tool, so a new write tool is gated by default.
    read, _ = await _server_tools_by_tag()
    assert _set_literal(EXAMPLES / "agent_sdk_recall.py", "READ_TOOLS") == read


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv to run the example in its own environment")
@pytest.mark.parametrize(("answer", "created"), [("n", False), ("y", True)], ids=["rejected", "approved"])
def test_langgraph_example_writes_only_after_approval(tmp_path, answer, created):
    base = tmp_path / "kb"
    shutil.copytree(FIXTURES / "en-kb", base)
    env = {k: v for k, v in os.environ.items() if k not in {"VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT"}}
    run = subprocess.run(
        [
            "uv",
            "run",
            "--quiet",
            "--script",
            str(EXAMPLES / "langgraph_recall.py"),
            "--kb-dir",
            str(base),
            "--dry-run",
            "x",
        ],
        input=answer + "\n",
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )
    assert run.returncode == 0, run.stderr[-2000:]
    assert "create_topic wants to change your notes" in run.stdout
    assert (base / "k8s").exists() is created
