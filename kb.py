"""Read-only access to the personal study knowledge base.

Pure Python, no MCP: kb_server.py exposes these functions as tools and resources.
Every function that takes a topic validates it first, so callers don't have to.
"""

import os
import unicodedata
from pathlib import Path

KB_DIR = Path(os.environ.get("KB_DIR", Path.home() / ".claude" / "knowledge"))

MIN_TERM_LENGTH = 3
MAX_RESULTS = 20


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
    return index_file.read_text(encoding="utf-8")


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
