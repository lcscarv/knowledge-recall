"""Skills: the instructions Claude follows must name tools the server really has."""

import re
from pathlib import Path

import pytest
from fastmcp import Client

import kb_server

pytestmark = pytest.mark.anyio

SKILLS = Path(__file__).resolve().parent.parent / "plugin" / "skills"
NOT_TOOLS = {"artifact_url", "replace_with"}  # a result field of build_notes_page, a parameter of remove_tag


async def test_every_tool_a_skill_names_exists_on_the_server(en_kb):
    async with Client(kb_server.mcp) as client:
        known = {t.name for t in await client.list_tools()} | {p.name for p in await client.list_prompts()}
    named = {
        name
        for path in SKILLS.rglob("*.md")
        for name in re.findall(r"`([a-z]+(?:_[a-z]+)+)`", path.read_text(encoding="utf-8"))
    }
    assert named - NOT_TOOLS - known == set()


def test_remember_asks_about_the_starting_tags_and_writes_tags_with_each_topic():
    skill = (SKILLS / "remember" / "SKILL.md").read_text(encoding="utf-8")
    first_use = skill.index('"source": "default"')
    proposal = skill.index("Show the proposal")
    assert first_use < proposal  # the vocabulary question comes before anything is proposed
    write_step = skill[skill.index("**Write**") :]
    assert write_step.index("`add_tag`") < write_step.index("`create_topic`") < write_step.index("`save_section`")
