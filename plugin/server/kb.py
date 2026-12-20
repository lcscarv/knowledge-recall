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

# Lowercase words joined by single hyphens: no dots, slashes, spaces or uppercase.
SLUG_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")

INDEX_TEMPLATE = """# Knowledge base

| Topic | Summary | Sections | Updated |
|---|---|---|---|
"""


def list_topics() -> list[dict]:
    return _read_index_rows()[0]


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
        cells = [c.strip() for c in line.split("|")]
        if len(cells) < 6 or not SLUG_RE.fullmatch(cells[1]):
            skipped.append(line)
            continue
        topic_list.append(
            {
                "topic": cells[1],
                "summary": cells[2],
                "sections": int(cells[3]) if cells[3].isdigit() else _count_sections(cells[1]),
                "updated_at": cells[4],
            }
        )
    if skipped:
        print(f"index.md: skipped {len(skipped)} malformed row(s); run rebuild_index to fix", file=sys.stderr)
    return topic_list, skipped


def validate_topic(topic: str) -> None:
    topic_list = [t["topic"] for t in list_topics()]
    if topic not in topic_list:
        raise ValueError(
            f"Invalid topic '{topic}'. Valid topics are: {', '.join(topic_list)}"
        )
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
        raise ValueError(
            f"Query too short: use at least one term with {MIN_TERM_LENGTH} or more characters."
        )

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
                        "section": int(file.stem.split("-")[0])
                        if in_sections
                        else None,
                        "snippet": snippet,
                    }
                )

    return {"total_matches": len(matches), "results": matches[:MAX_RESULTS]}


def create_topic(topic: str, description: str) -> dict:
    _validate_new_slug(topic)
    description = _validate_table_cell(description, "description")
    with _write_lock():
        return _create_topic(topic, description)


def _create_topic(topic: str, description: str) -> dict:
    existing = [t["topic"] for t in list_topics()]
    topic_dir = KB_DIR / topic
    if topic in existing or topic_dir.exists():
        raise ValueError(
            f"Topic '{topic}' already exists. Use save_section to add content to it."
        )

    index_file = KB_DIR / "index.md"
    if not index_file.exists():
        _atomic_write(index_file, INDEX_TEMPLATE)

    title = topic.replace("-", " ").capitalize()
    (topic_dir / "sections").mkdir(parents=True)
    _atomic_write(topic_dir / "summary.md", f"# {title}\n\n{description}\n")
    _atomic_write(topic_dir / "apply.md", f"# {title}\n")

    index_text = index_file.read_text(encoding="utf-8")
    if not index_text.endswith("\n"):
        index_text += "\n"
    index_text += f"| {topic} | {description} | 0 | {date.today().isoformat()} |\n"
    _atomic_write(index_file, index_text)

    return {
        "topic": topic,
        "created": ["summary.md", "apply.md", "sections/"],
        "next": "Add content with save_section; replace the starter summary.md "
        "and apply.md with write_topic_file.",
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
    numbers = [
        int(p.name.split("-")[0])
        for p in sections_dir.glob("*.md")
        if p.name.split("-")[0].isdigit()
    ]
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

        folders = {
            p.name for p in KB_DIR.iterdir() if p.is_dir() and SLUG_RE.fullmatch(p.name) and (p / "summary.md").exists()
        } if KB_DIR.exists() else set()
        known = [r for r in rows if r["topic"] in folders]
        removed = [r["topic"] for r in rows if r["topic"] not in folders]
        added = sorted(folders - {r["topic"] for r in rows})
        today = date.today().isoformat()

        body, recounted = [], []
        for r in known:
            count = _count_sections(r["topic"])
            if count != r["sections"]:
                recounted.append(r["topic"])
            body.append(f"| {r['topic']} | {r['summary']} | {count} | {r['updated_at'] or today} |")
        for topic in added:
            body.append(f"| {topic} | {_summary_line(topic)} | {_count_sections(topic)} | {today} |")

        KB_DIR.mkdir(parents=True, exist_ok=True)
        _atomic_write(index_file, "\n".join(head + body) + "\n")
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
        index_file = KB_DIR / "index.md"
        lines = index_file.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            cells = line.split("|")
            if line.startswith("|") and len(cells) >= 6 and cells[1].strip() == topic:
                lines[i] = f"| {new_topic} | {cells[2].strip()} | {cells[3].strip()} | {date.today().isoformat()} |"
                break
        _atomic_write(index_file, "\n".join(lines) + "\n")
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
            f"The {field} has {len(text)} characters; the limit is {MAX_CONTENT_CHARS}. "
            "Split it into more sections."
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
    index_file = KB_DIR / "index.md"
    section_count = _count_sections(topic)
    today = date.today().isoformat()

    lines = index_file.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        cells = line.split("|")
        if line.startswith("|") and len(cells) >= 6 and cells[1].strip() == topic:
            lines[i] = f"| {topic} | {cells[2].strip()} | {section_count} | {today} |"
            break
    else:
        raise ValueError(f"Topic '{topic}' has no row in index.md.")

    _atomic_write(index_file, "\n".join(lines) + "\n")


def _normalize(text: str) -> str:
    norm_text = unicodedata.normalize("NFKD", text)
    valid_text = "".join(c for c in norm_text if not unicodedata.combining(c))
    return valid_text.casefold()


def _match_query_content(terms: list[str], content: str) -> list[str]:
    return [
        line.strip()[:200]
        for line in content.splitlines()
        if any(term in _normalize(line) for term in terms)
    ]


def _files_by_topic(topic: str) -> list[Path]:
    topic_path = KB_DIR / topic
    if not topic_path.exists():
        raise ValueError(f"Topic '{topic}' does not exist in the knowledge base.")
    return sorted(topic_path.glob("**/*.md"))
