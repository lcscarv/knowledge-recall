# personal-knowledge-recall

[![CI](https://github.com/lcscarv/knowledge-recall/actions/workflows/ci.yml/badge.svg)](https://github.com/lcscarv/knowledge-recall/actions/workflows/ci.yml)

A personal knowledge base that Claude can **recall**, **apply** to your projects
and **quiz** you on. Start empty and save what you learn as you go.

- **Recall**: "what did I learn about Docker?" → the topic summary or one detailed section.
- **Apply**: "review my setup" inside a project → the topic's checklist, checked against
  the project, without you mentioning your notes.
- **Quiz**: an interactive quiz on a topic, one question at a time.
- **Remember**: "save this to my notes" → Claude proposes what to keep, waits for your
  approval, then writes it.
- **Browse**: "open my notes page" → one HTML page with every topic, collapsible sections,
  project checklists and search; kept up to date as an artifact when your client can publish one.

Your notes are plain markdown files in a folder you choose, so you can read, edit
and version them yourself.

## Install in Claude Code

```bash
claude plugin install recall --marketplace lcscarv/knowledge-recall
```

Requires [uv](https://docs.astral.sh/uv/) (the server runs with `uv run`).
Notes go to `~/.claude/knowledge` by default; to choose another folder:

```bash
claude plugin install recall --marketplace lcscarv/knowledge-recall --config kb_dir=~/notes
```

Then, in a new session, try "what have I studied so far?" or "save what we just
covered to my notes".

## The notes page

Ask "open my notes page" to see the whole base in one self-contained HTML page:
a topic list, each topic's key points, collapsible sections with their sources,
a "recheck" badge on sections verified more than 180 days ago, the project
checklist with checkboxes, and search across everything. Labels come in English
or Portuguese, matching your notes.

- The page is written to `<your notes folder>/.viewer/notes.html`.
- Where your client can publish artifacts (Claude Code with claude.ai artifacts),
  Claude offers to keep it as a private artifact. The URL is remembered, and every
  time you save notes the same artifact is updated.
- Elsewhere, Claude opens the file in your browser.
- Link to a topic or section with `#<topic>` or `#<topic>--<NN>`, e.g. `#docker--02`.
- Buttons above the topic grid filter by tag; link to a filter with `#tag:<tag>`, e.g. `#tag:aws`.
- The labels open in the language you build it with (English by default) and switch between
  English and Portuguese with a button on the page; the choice is kept in your browser.
  The notes stay in the language you wrote them in.

The page is a single self-contained file: your notes, the markdown renderer (marked) and
the sanitizer (DOMPurify) are embedded, so it renders offline and loads no third-party code.
Only the fonts come from Google Fonts, with system fonts as the fallback.

## What is in this repository

| Layer | Where | What it is |
|---|---|---|
| Marketplace | `.claude-plugin/marketplace.json` | lists the `recall` plugin so Claude Code can install it from this repo |
| Plugin | `plugin/` | the package Claude Code installs: the MCP server, the `remember` and `notes-page` skills and the `kb_dir` option |
| MCP server | `plugin/server/` | works on its own in any MCP client (Claude Desktop, Cursor, ...) |
| Examples | `examples/` | agents that use the server: Claude Agent SDK and LangGraph |

```
plugin/
├── .claude-plugin/plugin.json   name, version, kb_dir option
├── .mcp.json                    how Claude Code starts the server
├── server/
│   ├── kb.py                    reading, writing, validation, search (no MCP)
│   ├── viewer.py                builds the notes page (no MCP)
│   ├── default_tags.md          the tags a new base starts with
│   ├── vendor/                  marked and DOMPurify, inlined into the page
│   └── kb_server.py             MCP tools, resources and prompt
└── skills/
    ├── remember/
    │   ├── SKILL.md             how to turn a conversation into notes
    │   └── FORMAT.md            how notes are written (also served as kb://format)
    └── notes-page/SKILL.md      how to build, open or publish the notes page
```

## What the server exposes

| Kind | Name | Purpose |
|---|---|---|
| Tool | `list_topics(tag)` | topics with summary, section count, update date and tags; optionally only one tag's |
| Tool | `list_tags` | the tag vocabulary and how many topics use each tag |
| Tool | `get_summary(topic)` | concise summary of a topic |
| Tool | `get_section(topic, section_number)` | one detailed section |
| Tool | `get_apply(topic)` | checklist to apply a topic to a project |
| Tool | `search_notes(query)` | accent- and case-insensitive search across all notes |
| Tool | `create_topic(topic, description, tags)` | start a new topic with 1 to 3 tags |
| Tool | `set_topic_tags(topic, tags)` | change a topic's tags |
| Tool | `add_tag`, `remove_tag(tag, replace_with)` | change the vocabulary; removing a tag in use moves its topics to `replace_with` |
| Tool | `save_section(topic, title, content)` | add a section; numbering and index are handled |
| Tool | `write_topic_file(topic, file, content)` | replace a topic's `summary.md` or `apply.md` |
| Tool | `delete_section`, `rename_section`, `rename_topic` | correct notes; copies go to `.history/`, section numbers never shift |
| Tool | `rebuild_index` | repair the index after folders were edited by hand; recounts sections |
| Tool | `build_notes_page(language, artifact_url)` | write `.viewer/notes.html` with the whole base; remembers where it was published |
| Resource | `kb://format`, `kb://index` | the writing format and the topic table |
| Resource | `kb://{topic}/summary`, `kb://{topic}/apply`, `kb://{topic}/sections/{n}` | attach notes to a conversation |
| Prompt | `quiz_me(topic, num_questions, is_essay)` | interactive quiz, multiple choice or open answer |

Writes are made to survive mistakes and crashes: each file is written to a temporary
file and swapped in, one writer at a time (a lock file in the notes folder), and the
previous `summary.md` or `apply.md` is kept in `.history/` (last 10 versions per file).
A malformed row in `index.md` is skipped instead of breaking the tools; `rebuild_index`
fixes it.

Tags come from a controlled vocabulary: the base's `tags.md`, one `- slug: description`
per line, started from the plugin's ~20 common tech tags on the first write. Tags are
lowercase English slugs whatever language the notes are in, and the server refuses any tag
not in the list, so Claude asks you before adding one.

Arguments come from the model, so they are validated before any file is touched:
existing topics against the index, new topics against a lowercase-slug format,
and the file to replace against a fixed list.

## Use the server without the plugin

`kb_server.py` declares its own dependencies (PEP 723) and pins them in
`kb_server.py.lock`, so `uv` runs it with no setup:

```bash
claude mcp add -s user recall -e KB_DIR=~/notes -- uv run --quiet --script "$PWD/plugin/server/kb_server.py"
```

Any MCP client can use the same command, with `KB_DIR` pointing to your notes.

## Use it from other agents

The server is plain MCP over stdio, so any agent framework can use it. Two choices matter:

- **Read-only by default.** Most agents only need to look things up. Start the server with
  `KB_READ_ONLY=1` and it does not register the write tools at all: the agent sees only
  `list_topics`, `list_tags`, `get_summary`, `get_section`, `get_apply` and `search_notes` (plus the
  resources and the `quiz_me` prompt), so it cannot change your notes by mistake.
- **A person approves every write.** In Claude Code the `remember` skill shows each change and
  waits for your ok. An autonomous agent has no such step, and could fill the base with notes
  nobody reviewed. If your agent writes, put a human approval in front of the write tools.

Both examples do the second, and take `--read-only` for the first. They run against any
notes folder (try a copy first) and need `ANTHROPIC_API_KEY`; `RECALL_MODEL` changes the model.

```bash
# Claude Agent SDK: read tools in allowed_tools, writes go through can_use_tool
uv run --script examples/agent_sdk_recall.py --kb-dir ~/notes "What did I study about Docker?"

# LangGraph: HumanInTheLoopMiddleware interrupts the graph before each write
uv run --script examples/langgraph_recall.py --kb-dir ~/notes "Save a topic about Kubernetes"

# See the approval step without an API key: a scripted model tries to create a topic
uv run --script examples/langgraph_recall.py --kb-dir /tmp/kb-copy --dry-run "anything"
```

Each example declares its own dependencies, like the server, so nothing is installed into
this project. The Agent SDK example also turns off Claude Code's built-in tools, settings and
memory, so the agent sees only your notes through this server.

Agents that run in the cloud (Managed Agents, the Messages API MCP connector) need the server
at a public URL with authentication; that is not covered yet.

## Development

Tested with Python 3.12, fastmcp 4.2.9 and Claude Code 2.1. The fastmcp version is pinned in two
places, `pyproject.toml` (development) and the header of `kb_server.py` (runtime): change both,
then run `uv lock` and `uv lock --script plugin/server/kb_server.py` (a test fails if they differ).

```bash
uv sync                                                  # dev environment in .venv
uv run pytest                                            # on temporary copies of tests/fixtures
uv run ruff check . && uv run ruff format --check .         # lint and format, config in pyproject.toml
uv run fastmcp list plugin/server/kb_server.py --resources --prompts
uv run fastmcp dev inspector plugin/server/kb_server.py
claude plugin validate plugin && claude plugin validate .
claude --plugin-dir ./plugin                             # try the plugin without installing it
```

To release, bump `version` in `plugin/.claude-plugin/plugin.json` (installed plugins only update
when it changes), add the entry to `CHANGELOG.md`, commit, then tag and push:

```bash
claude plugin tag plugin -m "recall %s"   # creates recall--v<version>, checks plugin.json and marketplace agree
git push && git push origin recall--v<version>
```

When testing writes, point `KB_DIR` at a copy: a server started by `fastmcp call`
may not inherit your shell's `KB_DIR` and would then write to the default folder.

`course/mcp_server.py` is a small exercise from the Anthropic "Introduction to MCP"
course, ported to `fastmcp` 4.x.
