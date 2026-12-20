"""MCP layer, through an in-memory client: what Claude actually sees and can send."""

import ast
import importlib
import re
import shutil
import tomllib
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import MCPError

import kb_server

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parent.parent
READ_TOOLS = {"list_topics", "list_tags", "get_summary", "get_section", "get_apply", "search_notes"}
WRITE_TOOLS = {
    "create_topic",
    "set_topic_tags",
    "add_tag",
    "remove_tag",
    "save_section",
    "write_topic_file",
    "delete_section",
    "rename_section",
    "rename_topic",
    "rebuild_index",
    "build_notes_page",
}


@pytest.fixture
async def client(en_kb):
    async with Client(kb_server.mcp) as c:
        yield c


async def test_every_tool_is_registered(client):
    assert {t.name for t in await client.list_tools()} == READ_TOOLS | WRITE_TOOLS


async def test_only_read_tools_are_marked_read_only(client):
    read_only = {t.name for t in await client.list_tools() if t.annotations and t.annotations.read_only_hint}
    assert read_only == READ_TOOLS


async def test_write_topic_file_only_accepts_summary_or_apply(client, en_kb):
    result = await client.call_tool(
        "write_topic_file", {"topic": "docker", "file": "../x", "content": "c"}, raise_on_error=False
    )
    assert result.is_error
    assert "'summary' or 'apply'" in result.content[0].text
    assert not any(p.name == "x" for p in en_kb.parent.rglob("*"))  # nothing written outside the topic


@pytest.mark.parametrize("num_questions", [0, 16])
async def test_quiz_me_refuses_a_question_count_outside_1_to_15(client, num_questions):
    with pytest.raises(MCPError, match="num_questions"):
        await client.get_prompt("quiz_me", {"topic": "docker", "num_questions": str(num_questions)})


async def test_quiz_me_asks_for_the_requested_number_of_questions(client):
    prompt = await client.get_prompt("quiz_me", {"topic": "docker", "num_questions": "15"})
    assert "Run a quiz of 15 questions" in prompt.messages[0].content.text


async def test_tool_errors_reach_the_client_as_tool_errors_without_absolute_paths(client, en_kb):
    shutil.rmtree(en_kb / "docker")
    result = await client.call_tool("get_summary", {"topic": "docker"}, raise_on_error=False)

    assert result.is_error
    assert "rebuild_index" in result.content[0].text
    assert str(en_kb) not in result.content[0].text


async def test_create_topic_requires_tags_in_its_schema(client):
    tool = next(t for t in await client.list_tools() if t.name == "create_topic")
    assert "tags" in tool.input_schema["required"]
    assert tool.input_schema["properties"]["tags"]["type"] == "array"


async def test_create_topic_without_tags_is_refused_and_writes_nothing(client, en_kb):
    result = await client.call_tool("create_topic", {"topic": "k8s", "description": "Pods"}, raise_on_error=False)
    assert result.is_error
    assert not (en_kb / "k8s").exists()


async def test_an_unknown_tag_comes_back_with_the_valid_list_and_what_to_ask(client, en_kb):
    result = await client.call_tool(
        "create_topic", {"topic": "k8s", "description": "Pods", "tags": ["kubernetes"]}, raise_on_error=False
    )
    assert result.is_error
    text = result.content[0].text
    assert "Unknown tag(s): kubernetes" in text and "containers" in text and "add_tag" in text
    assert not (en_kb / "k8s").exists() and not (en_kb / "tags.md").exists()


async def test_tagging_through_the_server_and_filtering_by_tag(client):
    tags = (await client.call_tool("list_tags", {})).structured_content
    assert tags["source"] == "default"
    assert all(t["topics"] == 0 for t in tags["tags"])

    await client.call_tool("set_topic_tags", {"topic": "docker", "tags": ["containers", "devops"]})
    await client.call_tool("create_topic", {"topic": "k8s", "description": "Pods", "tags": ["containers"]})

    tags = (await client.call_tool("list_tags", {})).structured_content
    assert tags["source"] == "base"
    assert {t["tag"]: t["topics"] for t in tags["tags"]}["containers"] == 2
    devops = (await client.call_tool("list_topics", {"tag": "devops"})).structured_content["result"]
    assert [t["topic"] for t in devops] == ["docker"]
    assert len((await client.call_tool("list_topics", {})).structured_content["result"]) == 2


async def test_remove_tag_is_marked_destructive_and_moves_topics(client):
    tool = next(t for t in await client.list_tools() if t.name == "remove_tag")
    assert tool.annotations.destructive_hint is True
    assert tool.input_schema["required"] == ["tag"]

    await client.call_tool("set_topic_tags", {"topic": "docker", "tags": ["containers"]})
    refused = await client.call_tool("remove_tag", {"tag": "containers"}, raise_on_error=False)
    assert refused.is_error and "used by: docker" in refused.content[0].text
    await client.call_tool("remove_tag", {"tag": "containers", "replace_with": "infra"})
    topics = (await client.call_tool("list_topics", {})).structured_content["result"]
    assert topics[0]["tags"] == ["infra"]


async def test_normal_mode_instructions_say_to_ask_before_adding_a_tag(client):
    assert "add_tag only after they approved" in client.instructions


def test_fastmcp_pin_is_the_same_in_pyproject_and_the_plugin_script():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    header = (ROOT / "plugin" / "server" / "kb_server.py").read_text(encoding="utf-8")
    script_deps = re.search(r"^# dependencies = (\[.*\])$", header, re.M).group(1)

    assert pyproject["project"]["dependencies"] == ast.literal_eval(script_deps)


@pytest.fixture
async def read_only_client(en_kb, monkeypatch):
    """The server as an agent started with KB_READ_ONLY=1 sees it."""
    monkeypatch.setenv("KB_READ_ONLY", "1")
    server = importlib.reload(kb_server)
    try:
        async with Client(server.mcp) as c:
            yield c
    finally:
        monkeypatch.delenv("KB_READ_ONLY")
        importlib.reload(kb_server)


async def test_read_only_mode_exposes_only_the_read_tools(read_only_client):
    assert {t.name for t in await read_only_client.list_tools()} == READ_TOOLS


async def test_read_only_mode_refuses_a_write_even_when_called_by_name(read_only_client, en_kb):
    before = (en_kb / "index.md").read_text(encoding="utf-8")
    with pytest.raises(Exception, match="create_topic"):
        await read_only_client.call_tool(
            "create_topic", {"topic": "k8s", "description": "Pods", "tags": ["containers"]}
        )
    assert not (en_kb / "k8s").exists()
    assert (en_kb / "index.md").read_text(encoding="utf-8") == before


async def test_read_only_mode_keeps_resources_and_the_quiz_prompt(read_only_client):
    assert [p.name for p in await read_only_client.list_prompts()] == ["quiz_me"]
    summary = await read_only_client.read_resource("kb://docker/summary")
    assert "Docker" in summary[0].text


async def test_read_only_mode_tells_the_model_it_cannot_write(read_only_client):
    instructions = read_only_client.instructions
    assert "read-only" in instructions
    assert "create_topic" not in instructions


async def test_normal_mode_instructions_still_explain_how_to_save(client):
    assert "create_topic" in client.instructions
    assert "read-only" not in client.instructions
