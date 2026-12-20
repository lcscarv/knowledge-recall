# Changelog

Versions of the `recall` plugin, as in `plugin/.claude-plugin/plugin.json`. Each release is
tagged `recall--v<version>`. An installed plugin updates only when this version changes.

## 0.8.0 - 2026-12-20

### Added
- Tags: each topic gets 1 to 3 tags from a controlled vocabulary, so notes can be looked at by
  area ("what did I study about AWS?"). The plugin ships about 20 common tech tags; the first
  write copies them into the base as `tags.md`, which then belongs to the user.
- Tools: `list_tags`, `set_topic_tags`, `add_tag` and `remove_tag` (which moves the topics that
  use a tag to another one, to merge or rename tags). `list_topics` returns each topic's tags
  and filters by `tag`. An unknown tag is refused with the list of valid ones, so Claude asks
  before adding one.
- The `remember` skill asks about the starting tags on first use and proposes tags with each
  new topic.
- The notes page filters topics by tag (the filter stays in the address, `#tag:aws`) and shows
  tags on the topic cards.

### Changed
- `create_topic` requires `tags`. Agents and scripts that call it must pass 1 to 3 tags.
- `index.md` gains a `Tags` column on its next write; the header keeps its language. A base
  without the column or `tags.md` keeps working, with topics untagged.

## 0.7.0 - 2026-12-20

### Added
- Read-only mode: with `KB_READ_ONLY=1` the server does not register the write tools, and its
  instructions say the notes can only be looked up. Resources and `quiz_me` stay available.
- Examples of agents that use the server: Claude Agent SDK and LangGraph, both asking a person
  before every write, both with `--read-only`. The LangGraph one has `--dry-run`, which shows the
  approval step without an API key.

### Fixed
- The server no longer prints the fastmcp banner to the client's stderr, nor checks PyPI for
  updates every time it starts.

## 0.6.0 - 2026-12-20

### Added
- A button on the notes page switches its labels between English and Portuguese without a
  rebuild; the choice is kept in the browser. `build_notes_page(language=...)` now sets the
  language the page opens in (English by default). The notes stay in the language they were
  written in.

### Changed
- On narrow screens the search box gets its own row in the top bar.

## 0.5.0 - 2026-12-20

### Changed
- The notes page embeds its markdown renderer (marked 12.0.2) and sanitizer (DOMPurify 3.5.2)
  instead of loading them from a CDN: it renders offline and runs no third-party code. Only the
  fonts still come from Google Fonts, with system fonts as the fallback.

### Security
- DOMPurify goes from 3.1.6 to 3.5.2, which fixes the advisories published for 3.1.6.

## 0.4.0 - 2026-12-20

### Added
- `delete_section`, `rename_section` and `rename_topic` tools. Each keeps a copy in `.history/`
  and updates the index. Section numbers never shift and are never reused.
- The `remember` skill shows the change and waits for approval before deleting or renaming.

### Development
- Tests moved to pytest, one file per area, with tests of the MCP layer through an in-memory client.
- ruff for lint and format.
- GitHub Actions run the tests on Python 3.12 and 3.14, ruff, the lock checks and
  `claude plugin validate` on every push.

## 0.3.0 - 2026-12-20

### Added
- `rebuild_index` tool: repairs the index from the topic folders on disk.
- The previous versions of `summary.md` and `apply.md` are kept in `.history/` (the last 10).

### Changed
- Writes are atomic (temporary file, then swap) and serialized by a lock file, so a crash or two
  writers at once cannot corrupt a note or reuse a section number.
- A malformed index row is skipped and reported instead of breaking every tool.
- Notes over 50,000 characters are rejected.

## 0.2.1 - 2026-12-18

### Fixed
- Markdown in a topic's lead (e.g. `code`) shows formatted on the notes page instead of raw.

## 0.2.0 - 2026-12-17

### Added
- Notes page: the `build_notes_page` tool and the `notes-page` skill build a single-file HTML
  page of the whole knowledge base, named Knowledge Recall, with search, light and dark themes,
  and checklists that remember what was ticked.
- The `remember` skill refreshes the page after saving notes.

### Changed
- The server runs with `uv run --script`: dependencies are declared in the script and locked,
  with no virtual environment to set up.

## 0.1.0 - 2026-12-17

### Added
- First release as a Claude Code plugin, installable from the `personal-knowledge-recall` marketplace.
- The `recall` MCP server: `list_topics`, `get_summary`, `get_section`, `get_apply`,
  `search_notes`, `create_topic`, `save_section` and `write_topic_file`; the notes as resources;
  and the `quiz_me` prompt.
- The `remember` skill, which proposes notes from a conversation and saves them after approval.
- The knowledge base folder is set at install time (`kb_dir`).
