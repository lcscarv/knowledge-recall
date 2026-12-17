# personal-knowledge-recall

An MCP server that lets Claude (or any MCP client) recall, apply and quiz you on a
personal knowledge base of markdown notes.

- **Recall**: "what did I study about Terraform?" → the topic summary or a detailed section.
- **Apply**: "review my infra" inside a Terraform project → the topic's checklist,
  checked against the project, without you mentioning the notes.
- **Quiz**: a prompt that runs an interactive quiz on a topic, one question at a time.

Read-only: the server never writes to the notes.

## Knowledge base layout

The server reads a folder (default `~/.claude/knowledge`, override with `KB_DIR`):

```
index.md                    table: | Topic | Summary | Sections | Updated |
<topic>/summary.md          key points and the numbered list of sections
<topic>/apply.md            checklist for applying the topic to a project
<topic>/sections/NN-slug.md one detailed section per file
```

## What it exposes

| Kind | Name | Purpose |
|---|---|---|
| Tool | `list_topics` | topics with summary, section count and update date |
| Tool | `get_summary(topic)` | concise summary of a topic |
| Tool | `get_section(topic, section_number)` | one detailed section |
| Tool | `get_apply(topic)` | checklist to apply a topic to a project |
| Tool | `search_notes(query)` | accent- and case-insensitive search across all notes |
| Resource | `kb://index` | the topic table |
| Resource | `kb://{topic}/summary`, `kb://{topic}/apply`, `kb://{topic}/sections/{n}` | attach notes to a conversation |
| Prompt | `quiz_me(topic, num_questions, is_essay)` | interactive quiz, multiple choice or essay |

Topics are validated against the index before any file is read, so arguments
coming from the model cannot reach files outside the knowledge base.

## Setup

Tested with Python 3.12 and fastmcp 4.2.9.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Add it to Claude Code for all your projects:

```bash
claude mcp add -s user recall -- "$PWD/.venv/bin/python" "$PWD/kb_server.py"
```

To use a different notes folder, add `-e KB_DIR=/path/to/notes` before `--`.

## Development

```bash
.venv/bin/fastmcp list kb_server.py --resources --prompts
.venv/bin/fastmcp call kb_server.py search_notes query=drift
.venv/bin/fastmcp call kb_server.py quiz_me topic=terraform --prompt
.venv/bin/fastmcp dev inspector kb_server.py   # browser UI, needs Node
```

`kb.py` holds all reading, validation and search logic with no MCP dependency;
`kb_server.py` only declares names, descriptions and parameters.
`mcp_server.py` is a small exercise from the Anthropic "Introduction to MCP" course,
ported to `fastmcp` 4.x.
