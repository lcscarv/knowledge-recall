"""Writing: create_topic, save_section and write_topic_file keep files and index consistent."""

import re

import pytest

import kb

# --- create_topic ---


def test_create_topic_in_a_missing_base_creates_the_index_and_topic_files(make_kb, today):
    base = make_kb(None)
    kb.create_topic("aws-networking", "VPC, subnets and routes", ["aws", "networking"])

    assert (base / "index.md").exists()
    assert (base / "aws-networking" / "summary.md").exists()
    assert (base / "aws-networking" / "apply.md").exists()
    assert (base / "aws-networking" / "sections").is_dir()
    assert kb.list_topics() == [
        {
            "topic": "aws-networking",
            "summary": "VPC, subnets and routes",
            "sections": 0,
            "updated_at": today,
            "tags": ["aws", "networking"],
        }
    ]


def test_create_topic_appends_to_the_index_without_losing_topics(en_kb):
    kb.create_topic("k8s", "Pods", ["containers"])
    assert [t["topic"] for t in kb.list_topics()] == ["docker", "k8s"]


def test_new_topic_summary_is_readable_right_away(en_kb):
    kb.create_topic("k8s", "Pods", ["containers"])
    assert kb.read_summary("k8s") == "# K8s\n\nPods\n"


@pytest.mark.parametrize(
    "name",
    ["../x", "Docker", "a b", ".viewer", "a--b", "-a", "a/b", "x" * 51, ""],
    ids=[
        "path-traversal",
        "uppercase",
        "space",
        "hidden-folder",
        "double-hyphen",
        "leading-hyphen",
        "slash",
        "too-long",
        "empty",
    ],
)
def test_create_topic_rejects_names_that_are_not_safe_slugs(en_kb, name):
    with pytest.raises(ValueError, match="^" + re.escape(f"Invalid topic name '{name}'")):
        kb.create_topic(name, "desc", ["containers"])


def test_create_topic_refuses_to_overwrite_an_existing_topic(en_kb):
    with pytest.raises(ValueError, match="^Topic 'docker' already exists"):
        kb.create_topic("docker", "again", ["containers"])


@pytest.mark.parametrize(
    ("description", "error"),
    [
        ("a | b", "The description must be a single line"),
        ("line1\nline2", "The description must be a single line"),
        ("   ", "The description cannot be empty"),
    ],
    ids=["pipe-breaks-the-index-table", "newline-breaks-the-index-row", "blank"],
)
def test_create_topic_rejects_descriptions_that_break_the_index(en_kb, description, error):
    with pytest.raises(ValueError, match="^" + re.escape(error)):
        kb.create_topic("k8s", description, ["containers"])


def test_rejected_create_topic_leaves_no_folder_behind(en_kb):
    with pytest.raises(ValueError):
        kb.create_topic("k8s", "a | b", ["containers"])
    assert not (en_kb / "k8s").exists()


# --- save_section ---


def test_save_section_numbers_after_the_highest_and_updates_the_index(en_kb, today):
    result = kb.save_section("docker", "Redes e portas: versão 2!", "Containers talk over networks.")

    assert result["section"] == 3
    assert result["file"] == "sections/03-redes-e-portas-versao-2.md"  # accents and symbols dropped
    assert kb.read_section("docker", 3) == "# Redes e portas: versão 2!\n\nContainers talk over networks.\n"
    assert kb.list_topics()[0]["sections"] == 3
    assert kb.list_topics()[0]["updated_at"] == today


def test_save_section_caps_the_file_name_of_a_long_title(en_kb):
    result = kb.save_section("docker", "palavra " * 20, "Body.")
    slug = result["file"].removeprefix("sections/03-").removesuffix(".md")
    assert 0 < len(slug) <= kb.MAX_SLUG_LENGTH


def test_first_section_of_a_new_topic_is_01(en_kb):
    kb.create_topic("k8s", "Pods", ["containers"])
    assert kb.save_section("k8s", "Pods", "x")["file"] == "sections/01-pods.md"


def test_save_section_does_not_duplicate_a_heading_already_in_the_content(en_kb):
    kb.save_section("docker", "Networks", "# Networks\n\nBody")
    assert kb.read_section("docker", 3) == "# Networks\n\nBody\n"


@pytest.mark.parametrize(
    ("topic", "title", "content", "error"),
    [
        ("../x", "t", "c", "Invalid topic '../x'"),
        ("docker", "a\nb", "c", "The title must be a single line"),
        ("docker", "t", "# only a heading", "The section content cannot be empty"),
    ],
    ids=["unknown-topic", "multi-line-title", "heading-without-body"],
)
def test_save_section_rejects_bad_input(en_kb, topic, title, content, error):
    with pytest.raises(ValueError, match="^" + re.escape(error)):
        kb.save_section(topic, title, content)


# --- write_topic_file ---


def test_write_topic_file_replaces_the_summary_and_updates_the_date(en_kb, today):
    kb.write_topic_file("docker", "summary", "# Docker\n\nNew summary.")
    assert kb.read_summary("docker") == "# Docker\n\nNew summary.\n"
    assert kb.list_topics()[0]["updated_at"] == today


def test_write_topic_file_refuses_files_other_than_summary_and_apply(en_kb):
    with pytest.raises(ValueError, match=r"^Invalid file '\.\./\.\./x'"):
        kb.write_topic_file("docker", "../../x", "c")


def test_write_topic_file_refuses_empty_content(en_kb):
    with pytest.raises(ValueError, match="^The content of apply.md cannot be empty"):
        kb.write_topic_file("docker", "apply", "  ")
