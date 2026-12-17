"""Access to the personal study knowledge base: read, search and write.

Pure Python, no MCP: kb_server.py exposes these functions as tools and resources.
Every function that takes a topic validates it first, so callers don't have to:
existing topics against the index, new topics against the slug format.
Bookkeeping (file names, numbering, the index table, dates) is done here in code,
never left to the model.
"""

import os
import re
import unicodedata
from datetime import date
from pathlib import Path

# expanduser: the plugin passes its kb_dir option as text, e.g. "~/.claude/knowledge".
KB_DIR = Path(os.environ.get("KB_DIR") or Path.home() / ".claude" / "knowledge").expanduser()

# The writing format lives with the skill that follows it; the server exposes the same file.
FORMAT_FILE = Path(__file__).resolve().parent.parent / "skills" / "remember" / "FORMAT.md"

MIN_TERM_LENGTH = 3
MAX_RESULTS = 20
MAX_SLUG_LENGTH = 50

# Lowercase words joined by single hyphens: no dots, slashes, spaces or uppercase.
SLUG_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")

INDEX_TEMPLATE = """# Knowledge base

| Topic | Summary | Sections | Updated |
|---|---|---|---|
"""


def list_topics() -> list[dict]:
    index_file = KB_DIR / "index.md"
    if not index_file.exists():
        return []  # a new user's base: nothing saved yet

    lines = index_file.read_text(encoding="utf-8").splitlines()
    table_rows = [
        line
        for line in lines
        if line.startswith("|") and not line.startswith("|---")
    ]
    topic_list = []
    # The first row is the header, whatever language it is written in.
    for line in table_rows[1:]:
        split_line = line.split("|")
        topic_list.append(
            {
                "topic": split_line[1].strip(),
                "summary": split_line[2].strip(),
                "sections": int(split_line[3].strip()),
                "updated_at": split_line[4].strip(),
            }
        )
    return topic_list


def validate_topic(topic: str) -> None:
    topic_list = [t["topic"] for t in list_topics()]
    if topic not in topic_list:
        raise ValueError(
            f"Invalid topic '{topic}'. Valid topics are: {', '.join(topic_list)}"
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
    section_path = KB_DIR / topic / "sections"
    matches = list(section_path.glob(f"{section_number:02d}-*.md"))
    if not matches:
        available_sections = [s.stem for s in sorted(section_path.glob("*.md"))]
        raise ValueError(
            f"Section {section_number} not found for topic '{topic}'. Available sections: {', '.join(available_sections)}"
        )

    return matches[0].read_text(encoding="utf-8")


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

    existing = [t["topic"] for t in list_topics()]
    topic_dir = KB_DIR / topic
    if topic in existing or topic_dir.exists():
        raise ValueError(
            f"Topic '{topic}' already exists. Use save_section to add content to it."
        )

    index_file = KB_DIR / "index.md"
    if not index_file.exists():
        KB_DIR.mkdir(parents=True, exist_ok=True)
        index_file.write_text(INDEX_TEMPLATE, encoding="utf-8")

    title = topic.replace("-", " ").capitalize()
    (topic_dir / "sections").mkdir(parents=True)
    (topic_dir / "summary.md").write_text(f"# {title}\n\n{description}\n", encoding="utf-8")
    (topic_dir / "apply.md").write_text(f"# {title}\n", encoding="utf-8")

    index_text = index_file.read_text(encoding="utf-8")
    if not index_text.endswith("\n"):
        index_text += "\n"
    index_text += f"| {topic} | {description} | 0 | {date.today().isoformat()} |\n"
    index_file.write_text(index_text, encoding="utf-8")

    return {
        "topic": topic,
        "created": ["summary.md", "apply.md", "sections/"],
        "next": "Add content with save_section; replace the starter summary.md "
        "and apply.md with write_topic_file.",
    }


def save_section(topic: str, title: str, content: str) -> dict:
    validate_topic(topic)
    title = _validate_single_line(title, "title")
    content = _strip_leading_heading(content)
    if not content:
        raise ValueError("The section content cannot be empty.")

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
    section_file.write_text(f"# {title}\n\n{content}\n", encoding="utf-8")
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
    content = content.strip()
    if not content:
        raise ValueError(f"The content of {file}.md cannot be empty.")

    (KB_DIR / topic / f"{file}.md").write_text(content + "\n", encoding="utf-8")
    _update_index_row(topic)
    return {"topic": topic, "file": f"{file}.md", "replaced": True}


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
    section_count = len(list((KB_DIR / topic / "sections").glob("*.md")))
    today = date.today().isoformat()

    lines = index_file.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        cells = line.split("|")
        if line.startswith("|") and len(cells) >= 6 and cells[1].strip() == topic:
            lines[i] = f"| {topic} | {cells[2].strip()} | {section_count} | {today} |"
            break
    else:
        raise ValueError(f"Topic '{topic}' has no row in index.md.")

    index_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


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
