"""Access to the personal study knowledge base: read, search and write.

Pure Python, no MCP: kb_server.py exposes these functions as tools and resources.
Every function that takes a topic validates it first, so callers don't have to:
existing topics against the index, new topics against the slug format.
Bookkeeping (file names, numbering, the index table, dates) is done here in code,
never left to the model.
"""

import os
import re
import shutil
import sys
import tempfile
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

try:
    import fcntl  # POSIX file locks; on Windows writes run without the lock
except ImportError:
    fcntl = None

# expanduser: the plugin passes its kb_dir option as text, e.g. "~/.claude/knowledge".
KB_DIR = Path(os.environ.get("KB_DIR") or Path.home() / ".claude" / "knowledge").expanduser()

# The writing format lives with the skill that follows it; the server exposes the same file.
FORMAT_FILE = Path(__file__).resolve().parent.parent / "skills" / "remember" / "FORMAT.md"

MIN_TERM_LENGTH = 3
MAX_RESULTS = 20
MAX_SLUG_LENGTH = 50
MAX_CONTENT_CHARS = 50_000  # one section or file; far above a good note, low enough to stop a runaway write
HISTORY_KEEP = 10  # previous versions kept per summary.md / apply.md

# The tag vocabulary a new base starts with; the base's own tags.md replaces it once written.
DEFAULT_TAGS_FILE = Path(__file__).resolve().parent / "default_tags.md"
MAX_TAGS = 3  # per topic: enough for a topic that spans two areas, few enough to stay meaningful
MAX_TAG_LENGTH = 30
TAG_LINE_RE = re.compile(r"- ([a-z0-9]+(?:-[a-z0-9]+)*): (\S.*)")
# .history/ folder for files of the base itself (tags.md); "_" cannot start a topic slug.
BASE_HISTORY = "_base"

# Lowercase words joined by single hyphens: no dots, slashes, spaces or uppercase.
SLUG_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")

INDEX_TEMPLATE = """# Knowledge base

| Topic | Summary | Sections | Updated | Tags |
|---|---|---|---|---|
"""


def list_topics(tag: str | None = None) -> list[dict]:
    """Topics in the index; with `tag`, only those that have it."""
    rows = _read_index_rows()[0]
    if tag is None:
        return rows
    tag = tag.strip().lower()
    _check_known_tags([tag])
    return [r for r in rows if tag in r["tags"]]


def _read_index_rows() -> tuple[list[dict], list[str]]:
    """Rows of the index table, and the lines that could not be read.

    The index can be edited by hand, so a malformed row is skipped (and reported
    on stderr) instead of breaking every tool that lists topics.
    """
    index_file = KB_DIR / "index.md"
    if not index_file.exists():
        return [], []  # a new user's base: nothing saved yet

    table_rows = [
        line
        for line in index_file.read_text(encoding="utf-8").splitlines()
        if line.startswith("|") and not line.startswith("|---")
    ]
    topic_list, skipped = [], []
    # The first row is the header, whatever language it is written in.
    for line in table_rows[1:]:
        row = _parse_row(line)
        if row is None:
            skipped.append(line)
        else:
            topic_list.append(row)
    if skipped:
        print(f"index.md: skipped {len(skipped)} malformed row(s); run rebuild_index to fix", file=sys.stderr)
    return topic_list, skipped


def _parse_row(line: str) -> dict | None:
    """One data row of the index, or None if it cannot be read.

    Rows written before tags existed have four columns and read as having no tags.
    """
    cells = [c.strip() for c in line.split("|")]
    if not line.startswith("|") or len(cells) < 6 or not SLUG_RE.fullmatch(cells[1]):
        return None
    return {
        "topic": cells[1],
        "summary": cells[2],
        "sections": int(cells[3]) if cells[3].isdigit() else _count_sections(cells[1]),
        "updated_at": cells[4],
        "tags": [t.strip() for t in cells[5].split(",") if t.strip()] if len(cells) >= 7 else [],
    }


def _format_row(row: dict) -> str:
    cells = [row["topic"], row["summary"], str(row["sections"]), row["updated_at"], ", ".join(row["tags"])]
    return "| " + " | ".join(cells) + " |"


def _write_index(lines: list[str]) -> None:
    """Write index.md, first bringing a table from before tags up to the five-column format.

    The header keeps its language; only a "Tags" column is added to it.
    """
    first = next((i for i, line in enumerate(lines) if line.startswith("|")), None)
    if first is not None and first + 1 < len(lines) and lines[first].count("|") == 5:
        lines[first] = lines[first].rstrip() + " Tags |"
        lines[first + 1] = lines[first + 1].rstrip() + "---|"
        for i in range(first + 2, len(lines)):
            if not lines[i].startswith("|"):
                break
            row = _parse_row(lines[i])
            if row is not None and lines[i].count("|") == 5:
                lines[i] = _format_row(row)
    _atomic_write(KB_DIR / "index.md", "\n".join(lines) + "\n")


def _rewrite_row(topic: str, change) -> None:
    """Apply `change` (row dict -> row dict) to the topic's index row and write the index."""
    lines = (KB_DIR / "index.md").read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        row = _parse_row(line)
        if row is not None and row["topic"] == topic:
            lines[i] = _format_row(change(row))
            break
    else:
        raise ValueError(f"Topic '{topic}' has no row in index.md.")
    _write_index(lines)


def read_tags() -> list[dict]:
    """The tag vocabulary: the base's tags.md, or the default list while the base has none."""
    path = KB_DIR / "tags.md"
    text = (path if path.exists() else DEFAULT_TAGS_FILE).read_text(encoding="utf-8")
    tags = []
    for line in text.splitlines():
        match = TAG_LINE_RE.fullmatch(line.strip())
        if match:
            tags.append({"tag": match.group(1), "description": match.group(2).strip()})
    return tags


def list_tags() -> dict:
    """The vocabulary with how many topics use each tag, and whether it is still the default list."""
    usage: dict[str, int] = {}
    for row in list_topics():
        for tag in row["tags"]:
            usage[tag] = usage.get(tag, 0) + 1
    return {
        "source": "base" if (KB_DIR / "tags.md").exists() else "default",
        "tags": [{**t, "topics": usage.get(t["tag"], 0)} for t in read_tags()],
    }


def _ensure_tags_file() -> Path:
    """Copy the default vocabulary into the base the first time tags are written."""
    path = KB_DIR / "tags.md"
    if not path.exists():
        _atomic_write(path, DEFAULT_TAGS_FILE.read_text(encoding="utf-8"))
    return path


def _check_known_tags(tags: list[str]) -> None:
    known = [t["tag"] for t in read_tags()]
    unknown = [t for t in tags if t not in known]
    if unknown:
        raise ValueError(
            f"Unknown tag(s): {', '.join(unknown)}. Valid tags are: {', '.join(known)}. "
            "Ask the user whether to use one of these or to add the new tag with add_tag."
        )


def _validate_tags(tags: list[str]) -> list[str]:
    """Lowercase, drop repeats, check the count and that every tag is in the vocabulary."""
    clean = list(dict.fromkeys(t.strip().lower() for t in tags if t.strip()))
    if not 1 <= len(clean) <= MAX_TAGS:
        raise ValueError(f"Give between 1 and {MAX_TAGS} tags; got {len(clean)}.")
    _check_known_tags(clean)
    return clean


def set_topic_tags(topic: str, tags: list[str]) -> dict:
    """Replace a topic's tags. The Updated date is kept: it tracks the content, not its classification."""
    validate_topic(topic)
    tags = _validate_tags(tags)
    with _write_lock():
        _ensure_tags_file()
        previous = next(r["tags"] for r in list_topics() if r["topic"] == topic)
        _rewrite_row(topic, lambda row: {**row, "tags": tags})
    return {"topic": topic, "tags": tags, "previous_tags": previous}


def add_tag(tag: str, description: str) -> dict:
    """Add one tag to the base's vocabulary (tags.md), keeping the previous file in .history/."""
    tag = tag.strip().lower()
    if len(tag) > MAX_TAG_LENGTH or not SLUG_RE.fullmatch(tag):
        raise ValueError(
            f"Invalid tag '{tag}': use lowercase English words joined by single hyphens, "
            f"up to {MAX_TAG_LENGTH} characters (e.g. 'machine-learning')."
        )
    description = _validate_single_line(description, "description")
    with _write_lock():
        path = _ensure_tags_file()
        if tag in [t["tag"] for t in read_tags()]:
            raise ValueError(f"Tag '{tag}' already exists.")
        previous = _save_history(BASE_HISTORY, path, "tags")
        text = path.read_text(encoding="utf-8")
        if not text.endswith("\n"):
            text += "\n"
        _atomic_write(path, f"{text}- {tag}: {description}\n")
    return {"tag": tag, "description": description, "previous_version": previous}


def remove_tag(tag: str, replace_with: str | None = None) -> dict:
    """Remove a tag from the vocabulary. Topics that use it move to `replace_with`; without it, a tag
    still in use is refused, so no topic silently loses its only tag."""
    tag = tag.strip().lower()
    replace_with = replace_with.strip().lower() if replace_with and replace_with.strip() else None
    with _write_lock():
        known = [t["tag"] for t in read_tags()]
        if tag not in known:
            raise ValueError(f"Unknown tag '{tag}'. Valid tags are: {', '.join(known)}.")
        if replace_with == tag:
            raise ValueError("replace_with must be a different tag than the one removed.")
        if replace_with is not None and replace_with not in known:
            raise ValueError(
                f"Unknown tag '{replace_with}' for replace_with. Valid tags are: {', '.join(known)}. "
                "Add it first with add_tag, after the user approved it."
            )
        using = [r["topic"] for r in list_topics() if tag in r["tags"]]
        if using and replace_with is None:
            raise ValueError(
                f"Tag '{tag}' is used by: {', '.join(using)}. Pass replace_with to move these topics to "
                "another tag, or change their tags with set_topic_tags first."
            )

        path = _ensure_tags_file()
        # The index first: if the second write fails, topics already point at a valid tag,
        # and the old tag only lingers in the vocabulary.
        if using:
            lines = (KB_DIR / "index.md").read_text(encoding="utf-8").splitlines()
            for i, line in enumerate(lines):
                row = _parse_row(line)
                if row is not None and tag in row["tags"]:
                    tags = list(dict.fromkeys(replace_with if t == tag else t for t in row["tags"]))
                    lines[i] = _format_row({**row, "tags": tags})
            _write_index(lines)
        previous = _save_history(BASE_HISTORY, path, "tags")
        kept = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if not ((m := TAG_LINE_RE.fullmatch(line.strip())) and m.group(1) == tag)
        ]
        _atomic_write(path, "\n".join(kept) + "\n")
    return {"tag": tag, "replaced_with": replace_with, "topics_changed": using, "previous_version": previous}


def validate_topic(topic: str) -> None:
    topic_list = [t["topic"] for t in list_topics()]
    if topic not in topic_list:
        raise ValueError(f"Invalid topic '{topic}'. Valid topics are: {', '.join(topic_list)}")
    if not (KB_DIR / topic / "summary.md").exists():
        raise ValueError(
            f"Topic '{topic}' is in the index but its folder or summary.md is missing. "
            "Run rebuild_index to bring the index in line with the folders."
        )


def read_index() -> str:
    index_file = KB_DIR / "index.md"
    if not index_file.exists():
        return "The knowledge base is empty: no topics saved yet."
    return index_file.read_text(encoding="utf-8")


def read_format() -> str:
    return FORMAT_FILE.read_text(encoding="utf-8")


def read_summary(topic: str) -> str:
    validate_topic(topic)
    topic_file = KB_DIR / topic / "summary.md"
    return topic_file.read_text(encoding="utf-8")


def read_apply(topic: str) -> str:
    validate_topic(topic)
    apply_file = KB_DIR / topic / "apply.md"
    return apply_file.read_text(encoding="utf-8")


def read_section(topic: str, section_number: int) -> str:
    validate_topic(topic)
    return _section_path(topic, section_number).read_text(encoding="utf-8")


def _section_path(topic: str, section_number: int) -> Path:
    section_path = KB_DIR / topic / "sections"
    matches = list(section_path.glob(f"{section_number:02d}-*.md"))
    if not matches:
        available_sections = [s.stem for s in sorted(section_path.glob("*.md"))]
        raise ValueError(
            f"Section {section_number} not found for topic '{topic}'. Available sections: {', '.join(available_sections)}"
        )
    return matches[0]


def search(query: str) -> dict:
    terms = [t for t in _normalize(query).split() if len(t) >= MIN_TERM_LENGTH]
    if not terms:
        raise ValueError(f"Query too short: use at least one term with {MIN_TERM_LENGTH} or more characters.")

    matches = []
    for topic in list_topics():
        topic_name = topic["topic"]
        topic_dir = KB_DIR / topic_name
        if not topic_dir.is_dir():
            continue  # stale index row: rebuild_index reports it
        for file in _files_by_topic(topic_name):
            content = file.read_text(encoding="utf-8")
            in_sections = file.parent.name == "sections"
            for snippet in _match_query_content(terms, content):
                matches.append(
                    {
                        "topic": topic_name,
                        "file": str(file.relative_to(topic_dir)),
                        "section": int(file.stem.split("-")[0]) if in_sections else None,
                        "snippet": snippet,
                    }
                )

    return {"total_matches": len(matches), "results": matches[:MAX_RESULTS]}


def create_topic(topic: str, description: str, tags: list[str]) -> dict:
    _validate_new_slug(topic)
    description = _validate_table_cell(description, "description")
    tags = _validate_tags(tags)
    with _write_lock():
        return _create_topic(topic, description, tags)


def _create_topic(topic: str, description: str, tags: list[str]) -> dict:
    existing = [t["topic"] for t in list_topics()]
    topic_dir = KB_DIR / topic
    if topic in existing or topic_dir.exists():
        raise ValueError(f"Topic '{topic}' already exists. Use save_section to add content to it.")

    index_file = KB_DIR / "index.md"
    if not index_file.exists():
        _atomic_write(index_file, INDEX_TEMPLATE)

    title = topic.replace("-", " ").capitalize()
    (topic_dir / "sections").mkdir(parents=True)
    _atomic_write(topic_dir / "summary.md", f"# {title}\n\n{description}\n")
    _atomic_write(topic_dir / "apply.md", f"# {title}\n")

    _ensure_tags_file()
    lines = index_file.read_text(encoding="utf-8").splitlines()
    row = {"topic": topic, "summary": description, "sections": 0, "updated_at": date.today().isoformat(), "tags": tags}
    _write_index([*lines, _format_row(row)])

    return {
        "topic": topic,
        "tags": tags,
        "created": ["summary.md", "apply.md", "sections/"],
        "next": "Add content with save_section; replace the starter summary.md and apply.md with write_topic_file.",
    }


def save_section(topic: str, title: str, content: str) -> dict:
    validate_topic(topic)
    title = _validate_single_line(title, "title")
    content = _validate_content(_strip_leading_heading(content), "section content")
    with _write_lock():
        return _save_section(topic, title, content)


def _save_section(topic: str, title: str, content: str) -> dict:
    sections_dir = KB_DIR / topic / "sections"
    sections_dir.mkdir(exist_ok=True)
    # Highest existing number + 1, not count + 1: after a section is deleted,
    # count + 1 would reuse a number that is still taken.
    numbers = [int(p.name.split("-")[0]) for p in sections_dir.glob("*.md") if p.name.split("-")[0].isdigit()]
    number = max(numbers, default=0) + 1
    section_file = sections_dir / f"{number:02d}-{_slugify(title)}.md"
    _atomic_write(section_file, f"# {title}\n\n{content}\n")
    _update_index_row(topic)

    return {
        "topic": topic,
        "section": number,
        "file": f"sections/{section_file.name}",
        "next": "Add this section to the list in summary.md with write_topic_file.",
    }


TOPIC_FILES = ("summary", "apply")


def write_topic_file(topic: str, file: str, content: str) -> dict:
    validate_topic(topic)
    # The MCP layer restricts `file` with a Literal type; check again here so
    # direct callers of kb.py get the same protection.
    if file not in TOPIC_FILES:
        raise ValueError(f"Invalid file '{file}'. Valid files are: {', '.join(TOPIC_FILES)}")
    content = _validate_content(content, f"content of {file}.md")

    with _write_lock():
        target = KB_DIR / topic / f"{file}.md"
        previous = _save_history(topic, target)
        _atomic_write(target, content + "\n")
        _update_index_row(topic)
    return {"topic": topic, "file": f"{file}.md", "replaced": True, "previous_version": previous}


def rebuild_index() -> dict:
    """Make index.md match the topic folders on disk.

    Keeps each topic's summary line and date, adds folders missing from the index,
    drops rows whose folder is gone or that cannot be read, and recounts sections.
    """
    with _write_lock():
        rows, skipped = _read_index_rows()
        index_file = KB_DIR / "index.md"
        text = index_file.read_text(encoding="utf-8") if index_file.exists() else INDEX_TEMPLATE
        lines = text.splitlines()
        first = next((i for i, line in enumerate(lines) if line.startswith("|")), None)
        if first is None or first + 1 >= len(lines):  # no table: start from the template
            lines, first = INDEX_TEMPLATE.splitlines(), 2
        head = lines[: first + 2]  # title, header row and separator, in whatever language

        folders = (
            {
                p.name
                for p in KB_DIR.iterdir()
                if p.is_dir() and SLUG_RE.fullmatch(p.name) and (p / "summary.md").exists()
            }
            if KB_DIR.exists()
            else set()
        )
        known = [r for r in rows if r["topic"] in folders]
        removed = [r["topic"] for r in rows if r["topic"] not in folders]
        added = sorted(folders - {r["topic"] for r in rows})
        today = date.today().isoformat()

        body, recounted = [], []
        for r in known:
            count = _count_sections(r["topic"])
            if count != r["sections"]:
                recounted.append(r["topic"])
            body.append(_format_row({**r, "sections": count, "updated_at": r["updated_at"] or today}))
        for topic in added:
            row = {
                "topic": topic,
                "summary": _summary_line(topic),
                "sections": _count_sections(topic),
                "updated_at": today,
                "tags": [],
            }
            body.append(_format_row(row))

        KB_DIR.mkdir(parents=True, exist_ok=True)
        _write_index(head + body)
    return {
        "topics": len(body),
        "added": added,
        "removed": removed,
        "recounted": recounted,
        "malformed_rows_dropped": len(skipped),
    }


def delete_section(topic: str, section_number: int) -> dict:
    """Remove one section, keeping a copy in .history/. Numbers are not reused or shifted:
    they identify sections in links (#topic--NN)."""
    validate_topic(topic)
    with _write_lock():
        path = _section_path(topic, section_number)
        previous = _save_history(topic, path, f"section-{path.stem}")
        path.unlink()
        _update_index_row(topic)
    return {
        "topic": topic,
        "deleted": f"sections/{path.name}",
        "previous_version": previous,
        "next": f"Remove section {section_number:02d} from the section list in summary.md with write_topic_file.",
    }


def rename_section(topic: str, section_number: int, new_title: str) -> dict:
    """Change a section's title heading and file name; its number stays."""
    validate_topic(topic)
    new_title = _validate_single_line(new_title, "title")
    slug = _slugify(new_title)
    with _write_lock():
        path = _section_path(topic, section_number)
        text = path.read_text(encoding="utf-8")
        if text.startswith("# "):
            rest = text.split("\n", 1)[1] if "\n" in text else "\n"
            new_text = f"# {new_title}\n{rest}"
        else:
            new_text = f"# {new_title}\n\n{text}"
        new_path = path.with_name(f"{section_number:02d}-{slug}.md")
        previous = _save_history(topic, path, f"section-{path.stem}")
        _atomic_write(new_path, new_text)
        if new_path != path:
            path.unlink()
        _update_index_row(topic)
    return {
        "topic": topic,
        "section": section_number,
        "file": f"sections/{new_path.name}",
        "previous_version": previous,
        "next": "Update this section's title in the section list in summary.md with write_topic_file.",
    }


def rename_topic(topic: str, new_topic: str) -> dict:
    """Rename a topic's folder, history and index row together. The title inside summary.md is not touched."""
    validate_topic(topic)
    _validate_new_slug(new_topic)
    with _write_lock():
        if new_topic in [t["topic"] for t in list_topics()] or (KB_DIR / new_topic).exists():
            raise ValueError(f"Topic '{new_topic}' already exists. Choose another name.")
        os.rename(KB_DIR / topic, KB_DIR / new_topic)
        history = KB_DIR / ".history" / topic
        if history.exists():
            os.rename(history, KB_DIR / ".history" / new_topic)
        _rewrite_row(topic, lambda row: {**row, "topic": new_topic, "updated_at": date.today().isoformat()})
    return {
        "old_topic": topic,
        "new_topic": new_topic,
        "note": "Links to the old name (#" + topic + ") stop working, and checklist marks on the notes page "
        "are stored per topic name, so they reset. If this stopped halfway, rebuild_index repairs the index.",
    }


@contextmanager
def _write_lock():
    """One writer at a time: numbering and the index are read-modify-write."""
    KB_DIR.mkdir(parents=True, exist_ok=True)
    if fcntl is None:
        yield
        return
    with open(KB_DIR / ".lock", "w", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def _atomic_write(path: Path, text: str) -> None:
    """Write to a temporary file in the same folder, then swap it in: a crash leaves the old file, never half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _save_history(topic: str, path: Path, prefix: str | None = None) -> str | None:
    """Copy the current file to .history/<topic>/ before it is replaced or removed.

    Copies are named <prefix>-<timestamp>.md (prefix: "summary", "apply" or
    "section-NN-slug"); the last HISTORY_KEEP per prefix are kept.
    """
    if not path.exists():
        return None
    prefix = prefix or path.stem
    folder = KB_DIR / ".history" / topic
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    copy = folder / f"{prefix}-{stamp}.md"
    shutil.copy2(path, copy)
    # "-2*": the timestamp must follow the prefix, so "section-03-tags" never prunes "section-03-tags-extra".
    for old in sorted(folder.glob(f"{prefix}-2*.md"))[:-HISTORY_KEEP]:
        old.unlink()
    return str(copy.relative_to(KB_DIR))


def _count_sections(topic: str) -> int:
    return len(list((KB_DIR / topic / "sections").glob("*.md")))


def _summary_line(topic: str) -> str:
    """First paragraph line of summary.md, fit for an index cell."""
    for line in (KB_DIR / topic / "summary.md").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line.replace("|", "/")[:200]
    return topic


def _validate_content(text: str, field: str) -> str:
    text = text.strip()
    if not text:
        raise ValueError(f"The {field} cannot be empty.")
    if len(text) > MAX_CONTENT_CHARS:
        raise ValueError(
            f"The {field} has {len(text)} characters; the limit is {MAX_CONTENT_CHARS}. Split it into more sections."
        )
    return text


def _validate_single_line(text: str, field: str) -> str:
    text = text.strip()
    if not text:
        raise ValueError(f"The {field} cannot be empty.")
    if "\n" in text or "\r" in text:
        raise ValueError(f"The {field} must be a single line.")
    return text


def _strip_leading_heading(content: str) -> str:
    """The title heading is written by save_section; drop one the model already added."""
    content = content.strip()
    if content.startswith("# "):
        content = content.split("\n", 1)[1].strip() if "\n" in content else ""
    return content


def _validate_new_slug(topic: str) -> None:
    if len(topic) > MAX_SLUG_LENGTH or not SLUG_RE.fullmatch(topic):
        raise ValueError(
            f"Invalid topic name '{topic}': use lowercase letters, digits and single "
            f"hyphens, up to {MAX_SLUG_LENGTH} characters (e.g. 'aws-networking')."
        )


def _validate_table_cell(text: str, field: str) -> str:
    """Text that goes into a row of the index table: one line, no column separator."""
    text = text.strip()
    if not text:
        raise ValueError(f"The {field} cannot be empty.")
    if "|" in text or "\n" in text or "\r" in text:
        raise ValueError(
            f"The {field} must be a single line without '|': it is stored in a "
            "markdown table, where those characters would break the row."
        )
    return text


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", _normalize(title)).strip("-")
    slug = slug[:MAX_SLUG_LENGTH].rstrip("-")
    if not slug:
        raise ValueError(f"Title '{title}' has no letters or digits to build a file name from.")
    return slug


def _update_index_row(topic: str) -> None:
    """Set the topic's section count from disk and its date to today."""
    section_count = _count_sections(topic)
    today = date.today().isoformat()
    _rewrite_row(topic, lambda row: {**row, "sections": section_count, "updated_at": today})


def _normalize(text: str) -> str:
    norm_text = unicodedata.normalize("NFKD", text)
    valid_text = "".join(c for c in norm_text if not unicodedata.combining(c))
    return valid_text.casefold()


def _match_query_content(terms: list[str], content: str) -> list[str]:
    return [line.strip()[:200] for line in content.splitlines() if any(term in _normalize(line) for term in terms)]


def _files_by_topic(topic: str) -> list[Path]:
    topic_path = KB_DIR / topic
    if not topic_path.exists():
        raise ValueError(f"Topic '{topic}' does not exist in the knowledge base.")
    return sorted(topic_path.glob("**/*.md"))
