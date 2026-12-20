# /// script
# requires-python = ">=3.12"
# dependencies = ["fastmcp==4.2.9"]
# ///
"""MCP layer for the knowledge base: names, descriptions and parameters only.

All reading, writing, validation and search logic lives in kb.py.
"""

import os
from typing import Literal

from fastmcp import FastMCP
from pydantic import Field

import kb
import viewer

# KB_READ_ONLY=1 hides every tool tagged "write": for agents that only consult the notes.
READ_ONLY = os.environ.get("KB_READ_ONLY", "").strip().lower() in {"1", "true", "yes"}

INSTRUCTIONS = """The user's personal knowledge base: notes on topics they studied, kept as markdown files.
Use these tools whenever the user asks to recall, review or look up something they studied or noted
("what did I learn about...", "where did I note...", "remind me..."), instead of answering from
general knowledge or reading the files directly.
When the user works in a project whose technology matches a topic (e.g. *.tf files -> a Terraform topic)
and asks for a review, audit or setup, call get_apply for that topic and check the project against it.
Topics carry 1 to 3 tags from a fixed vocabulary (list_tags); to look at one area ("what did I study about AWS?"),
call list_topics with that tag.
"""
WRITE_INSTRUCTIONS = """To save something new, write only after the user approved the exact content: create_topic for a new subject,
save_section for each idea, then write_topic_file to keep summary.md and apply.md in sync.
Every topic needs 1 to 3 tags from list_tags. If no tag fits, or a tag is refused as unknown, ask the user
whether to use an existing tag or add a new one; call add_tag only after they approved it.
To remove, merge or rename a tag, use remove_tag (with replace_with for tags in use), also only after approval.
To browse the notes as a page, call build_notes_page.
The format to follow is in the kb://format resource. If list_topics returns nothing, the base is empty:
offer to start it by saving what the user is learning."""
READ_ONLY_INSTRUCTIONS = """This server is read-only: notes can be looked up and quizzed on, not created or changed.
If list_topics returns nothing, the base is empty."""

# Clients may load tools on demand and show only their names up front;
# the server instructions stay visible, so they carry the "when to use" signal.
mcp = FastMCP("recall", instructions=INSTRUCTIONS + (READ_ONLY_INSTRUCTIONS if READ_ONLY else WRITE_INSTRUCTIONS))

TOPIC_PARAM = 'Topic identifier exactly as returned by list_topics (lowercase slug, e.g. "terraform")'
LANGUAGE_NOTE = "Notes may be written in any language; read and quote them as they are."


@mcp.tool(
    name="list_topics",
    description=f"""List every topic in the user's personal knowledge base.
Call this first to discover valid topic names before calling get_summary or other tools that take a topic.
An empty list means the user has not saved anything yet. {LANGUAGE_NOTE}
Returns one entry per topic:
- topic: identifier to pass to other tools (lowercase slug, e.g. "terraform", "aws-networking")
- summary: one-line description of what the topic covers
- sections: number of detailed sections available
- updated_at: last update date (YYYY-MM-DD)
- tags: the topic's tags (lowercase English slugs); empty for topics saved before tags existed
With `tag`, returns only the topics that have it.""",
    annotations={"readOnlyHint": True},
)
def list_topics(
    tag: str | None = Field(
        default=None, description='Only topics with this tag, as listed by list_tags (e.g. "aws"); omit for all topics'
    ),
) -> list[dict]:
    return kb.list_topics(tag)


@mcp.tool(
    name="list_tags",
    description="""List the tags a topic can have: the user's controlled vocabulary.
Call before create_topic or set_topic_tags to pick tags, and to see which areas the notes cover.
Returns {"source": "base" | "default", "tags": [...]}; source "default" means the user has not set up their own list yet.
Each tag has:
- tag: the slug to pass to other tools
- description: what belongs under it
- topics: how many topics use it""",
    annotations={"readOnlyHint": True},
)
def list_tags() -> dict:
    return kb.list_tags()


@mcp.tool(
    name="get_summary",
    description="""Read the concise summary of one topic from the user's knowledge base.
Use when the user wants to recall, review or apply what they already studied about a subject.
If you don't know the exact topic name, call list_topics first.
Returns markdown with a one-line definition, the key points worth remembering,
and the numbered list of detailed sections available for that topic.
Use get_section to read any of those sections in full.""",
    annotations={"readOnlyHint": True},
)
def get_summary(topic: str = Field(description=TOPIC_PARAM)) -> str:
    return kb.read_summary(topic)


@mcp.tool(
    name="get_section",
    description="""Read one detailed section of a topic from the user's knowledge base.
Use when the summary is not enough: the user wants depth, examples or pitfalls on one specific aspect of a subject.
Call get_summary first to see the numbered list of sections for the topic.
Returns the section as markdown: the explanation, why it matters, short examples and common pitfalls.""",
    annotations={"readOnlyHint": True},
)
def get_section(
    topic: str = Field(description=TOPIC_PARAM),
    section_number: int = Field(
        description="Section number as shown in get_summary's section list (e.g. 7 for section '07 ...')"
    ),
) -> str:
    return kb.read_section(topic, section_number)


@mcp.tool(
    name="get_apply",
    description="""Read the checklist for applying one topic from the user's knowledge base to a real project.
Use when the user is working in a codebase or infrastructure and asks to review, audit, set up or fix something related to a topic,
even if they don't mention the knowledge base (e.g. "review my Terraform setup" -> get_apply("terraform")).
Check the project against it and report which items pass, fail or don't apply.
If you don't know the exact topic name, call list_topics first.
Returns markdown with: signs that the topic applies to a project, a checklist of verifiable items with the reason for each,
and common pitfalls with how to detect them.""",
    annotations={"readOnlyHint": True},
)
def get_apply(topic: str = Field(description=TOPIC_PARAM)) -> str:
    return kb.read_apply(topic)


@mcp.tool(
    name="search_notes",
    description=f"""Search the user's knowledge base for lines containing any of the given terms.
Use when the user asks about a concept and you don't know which topic covers it; if the topic is obvious, prefer get_summary.
Matching ignores case and accents and also matches parts of words ("config" finds "configuration").
Write terms in the language the notes are written in (see the summaries from list_topics).
If nothing useful comes back, retry with synonyms, a translation or a shorter word stem.
Returns {{"total_matches": int, "results": [...]}} with at most {kb.MAX_RESULTS} results. If total_matches is larger, refine the query.
Each result has:
- topic: topic identifier
- file: file within the topic ("summary.md", "apply.md" or "sections/NN-slug.md")
- section: section number to pass to get_section, or null for summary.md and apply.md
- snippet: the matching line (up to 200 characters)""",
    annotations={"readOnlyHint": True},
)
def search_notes(
    query: str = Field(
        description='One or more space-separated terms; a line matches if it contains any of them (e.g. "replace recreate")'
    ),
) -> dict:
    return kb.search(query)


@mcp.tool(
    name="create_topic",
    tags={"write"},
    description="""Create a new, empty topic in the user's knowledge base and add it to the index.
Use only for a subject that has no topic yet (check list_topics first) and only after the user approved saving it.
Creates a starter summary.md and apply.md; fill them with write_topic_file and add content with save_section.
Fails if the topic already exists, the name is not a lowercase slug, or a tag is not in list_tags.""",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False},
)
def create_topic(
    topic: str = Field(
        description='New topic identifier: lowercase letters, digits and single hyphens, up to 50 characters (e.g. "aws-networking")'
    ),
    description: str = Field(description="One-line summary shown in the topic index; no '|' and no line breaks"),
    tags: list[str] = Field(
        description=f'1 to {kb.MAX_TAGS} tags from list_tags, the areas the topic belongs to (e.g. ["aws", "networking"])'
    ),
) -> dict:
    return kb.create_topic(topic, description, tags)


@mcp.tool(
    name="set_topic_tags",
    tags={"write"},
    description=f"""Replace the tags of an existing topic in the user's knowledge base.
Use to tag a topic saved before tags existed, or to reclassify one, only after the user approved the new tags.
Takes 1 to {kb.MAX_TAGS} tags from list_tags; an unknown tag is refused with the list of valid ones.
The topic's Updated date is kept. Returns the new and the previous tags.""",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
)
def set_topic_tags(
    topic: str = Field(description=TOPIC_PARAM),
    tags: list[str] = Field(description=f"1 to {kb.MAX_TAGS} tags from list_tags; they replace the current ones"),
) -> dict:
    return kb.set_topic_tags(topic, tags)


@mcp.tool(
    name="add_tag",
    tags={"write"},
    description="""Add a new tag to the user's tag vocabulary (tags.md in the knowledge base).
Use only after the user approved the new tag, when no existing tag from list_tags fits.
The previous tags.md is kept in the knowledge base's .history folder. Fails if the tag already exists.""",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False},
)
def add_tag(
    tag: str = Field(
        description=f'Lowercase English words joined by hyphens, up to {kb.MAX_TAG_LENGTH} characters (e.g. "kubernetes")'
    ),
    description: str = Field(description="One line saying what belongs under this tag"),
) -> dict:
    return kb.add_tag(tag, description)


@mcp.tool(
    name="remove_tag",
    tags={"write"},
    description="""Remove a tag from the user's tag vocabulary (tags.md in the knowledge base).
Use only after the user approved it. A tag that topics still use is refused, listing those topics,
unless replace_with names another existing tag: those topics then move to it (a topic that already
has both keeps one). This also merges two tags, and renames one together with add_tag
(add the new name, then remove the old one with replace_with set to the new name).
The previous tags.md is kept in the knowledge base's .history folder; topics keep their Updated date.""",
    annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False},
)
def remove_tag(
    tag: str = Field(description="The tag to remove, as listed by list_tags"),
    replace_with: str | None = Field(
        default=None,
        description="An existing tag that the topics using the removed one move to; omit if no topic uses it",
    ),
) -> dict:
    return kb.remove_tag(tag, replace_with)


@mcp.tool(
    name="save_section",
    tags={"write"},
    description="""Save one detailed section (one idea) to an existing topic of the user's knowledge base.
Use after the user approved the exact content to save. The section number, file name and index are handled for you.
Returns the new section number; then update the section list in summary.md with write_topic_file.""",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False},
)
def save_section(
    topic: str = Field(description=TOPIC_PARAM),
    title: str = Field(description="Short section title, one line (e.g. 'Reading the plan in depth')"),
    content: str = Field(
        description="Section body in markdown, without the title heading: concept, why it matters, a short example, pitfalls"
    ),
) -> dict:
    return kb.save_section(topic, title, content)


@mcp.tool(
    name="write_topic_file",
    tags={"write"},
    description="""Replace the whole summary.md or apply.md of an existing topic in the user's knowledge base.
Use to keep the summary's key points and numbered section list in sync after save_section,
or to add checklist items to apply.md. Read the current file first (get_summary or get_apply)
and send the full new content: anything left out is lost (the previous version is kept in the
knowledge base's .history folder). Only after the user approved the change.""",
    annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True},
)
def write_topic_file(
    topic: str = Field(description=TOPIC_PARAM),
    file: Literal["summary", "apply"] = Field(
        description="Which file to replace: 'summary' (key points and section list) or 'apply' (project checklist)"
    ),
    content: str = Field(description="The complete new file content in markdown"),
) -> dict:
    return kb.write_topic_file(topic, file, content)


@mcp.tool(
    name="delete_section",
    tags={"write"},
    description="""Delete one section of a topic in the user's knowledge base.
Use only after the user approved removing that exact section. A copy is kept in the knowledge
base's .history folder. Other sections keep their numbers (numbers are never reused or shifted).
Then remove the section from the section list in summary.md with write_topic_file.""",
    annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False},
)
def delete_section(
    topic: str = Field(description=TOPIC_PARAM),
    section_number: int = Field(
        description="Section number as shown in get_summary's section list (e.g. 3 for '03 ...')"
    ),
) -> dict:
    return kb.delete_section(topic, section_number)


@mcp.tool(
    name="rename_section",
    tags={"write"},
    description="""Change the title of one section in the user's knowledge base; its number and content stay.
Use after the user approved the new title. Renames the file to match and keeps a copy of the old one.
Then update the title in the section list in summary.md with write_topic_file.""",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
)
def rename_section(
    topic: str = Field(description=TOPIC_PARAM),
    section_number: int = Field(description="Section number as shown in get_summary's section list"),
    new_title: str = Field(description="New short section title, one line"),
) -> dict:
    return kb.rename_section(topic, section_number, new_title)


@mcp.tool(
    name="rename_topic",
    tags={"write"},
    description="""Rename a topic's identifier (its folder and index row) in the user's knowledge base.
Use after the user approved the new name. The title inside summary.md is not changed (use write_topic_file
for that). Links to the old name stop working and checklist marks on the notes page reset.""",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False},
)
def rename_topic(
    topic: str = Field(description=TOPIC_PARAM),
    new_topic: str = Field(
        description="New identifier: lowercase letters, digits and single hyphens, up to 50 characters"
    ),
) -> dict:
    return kb.rename_topic(topic, new_topic)


@mcp.tool(
    name="rebuild_index",
    tags={"write"},
    description="""Repair the index of the user's knowledge base so it matches the topic folders on disk.
Use when a tool reports a malformed index row or a topic whose folder is missing, or after the user
edited, added or deleted topic folders by hand. Keeps each topic's summary line and date, adds folders
missing from the index, drops rows whose folder is gone, and recounts sections.
Returns the topic count and the topics added, removed and recounted.""",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
)
def rebuild_index() -> dict:
    return kb.rebuild_index()


@mcp.tool(
    name="build_notes_page",
    tags={"write"},
    description="""Build a single-file HTML page with the whole knowledge base (topics, key points,
collapsible sections, project checklists, search) at <knowledge base>/.viewer/notes.html.
Use when the user wants to browse or share their notes as a page, and after saving notes
if they already have one (artifact_url set). Returns the file path, the topic count and the
URL the page was published at before, if any. Pass artifact_url after publishing the page
to remember where it lives.""",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
)
def build_notes_page(
    language: Literal["en", "pt"] = Field(
        default="en",
        description="Language the page's labels open in: match the language the notes are written in "
        "(readers can switch it on the page)",
    ),
    artifact_url: str | None = Field(
        default=None, description="https URL where the page was just published, to store for next time"
    ),
) -> dict:
    url = viewer.save_artifact_url(artifact_url) if artifact_url else viewer.artifact_url()
    path = viewer.build_page(language)
    return {"path": str(path), "topics": len(kb.list_topics()), "artifact_url": url}


@mcp.resource(
    uri="kb://format",
    name="kb_format",
    title="Knowledge base format",
    description="How topics, summaries, sections and checklists are written, and what belongs in the base",
    mime_type="text/markdown",
)
def format_resource() -> str:
    return kb.read_format()


@mcp.resource(
    uri="kb://index",
    name="kb_index",
    title="Topic index",
    description="Table of topics: one-line summary, number of sections and last update",
    mime_type="text/markdown",
)
def index_resource() -> str:
    return kb.read_index()


@mcp.resource(
    "kb://{topic}/summary",
    name="topic_summary",
    title="Topic summary",
    description="Key points of a topic and the numbered list of its detailed sections",
    mime_type="text/markdown",
)
def summary_resource(topic: str) -> str:
    return kb.read_summary(topic)


@mcp.resource(
    "kb://{topic}/apply",
    name="topic_apply",
    title="Apply a topic to a project",
    description="Checklist for applying a topic to a project: when it applies, items to verify and common pitfalls",
    mime_type="text/markdown",
)
def apply_resource(topic: str) -> str:
    return kb.read_apply(topic)


@mcp.resource(
    "kb://{topic}/sections/{section_number}",
    name="topic_section",
    title="Topic section",
    description="Detailed explanation of one aspect of a topic, with examples and common pitfalls",
    mime_type="text/markdown",
)
def section_resource(topic: str, section_number: int) -> str:
    return kb.read_section(topic, section_number)


MULTIPLE_CHOICE_RULES = """Format: multiple choice, with 4 options (A to D) and exactly one correct.
- Wrong options must be plausible, like a hard certification exam: put a correct detail
  in a wrong option, or a wrong detail in an option that looks right.
- Vary the position of the correct option across questions.
- When correcting: say whether I got it right, which option was correct and why each wrong option is wrong."""

ESSAY_RULES = """Format: open answer. I write the answer in my own words.
- Ask questions that require explaining, comparing or deciding in a scenario, not defining terms.
- When correcting: say what is right, what is wrong or imprecise and what is missing,
  then show what a complete answer would look like in a few lines."""


@mcp.prompt(
    name="quiz_me",
    title="Review quiz",
    description="Interactive quiz on a topic from your notes, one question at a time, with corrections and which sections to review",
)
def quiz_me(
    topic: str = Field(description='Topic from your notes, as in list_topics (e.g. "terraform")'),
    num_questions: int = Field(default=5, ge=1, le=15, description="Number of questions (1 to 15)"),
    is_essay: bool = Field(default=False, description="true for open-answer questions; false for multiple choice"),
) -> str:
    summary = kb.read_summary(topic)
    mode_rules = ESSAY_RULES if is_essay else MULTIPLE_CHOICE_RULES

    return f"""I want to review what I studied about "{topic}". Below is the summary of my notes.

<summary>
{summary}
</summary>

Run a quiz of {num_questions} questions on this material, in the same language as my notes.

How to run it:
1. Ask a single numbered question ("Question 1 of {num_questions}") and stop. Do not show the answer.
2. Wait for my answer before continuing.
3. Correct my answer, then ask the next question in the same message.
4. After the last correction, show the score, the points I missed
   and which sections to review, by the number listed in the summary.

{mode_rules}

About the questions:
- Cover different points of the summary; do not repeat the same concept.
- Prefer application to memorization: a concrete scenario ("in this situation, what happens and why?") over "what is X?".
- The correct answer must rest on the material above. If you have the get_section tool,
  you may use it to go deeper, but do not ask about anything that is not in my notes.
- Start now with question 1."""


if READ_ONLY:
    mcp.disable(tags={"write"})

if __name__ == "__main__":
    # No banner: it goes to the client's stderr and checks PyPI for updates on every start.
    mcp.run(transport="stdio", show_banner=False)
