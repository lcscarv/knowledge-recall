"""Tags: a controlled vocabulary, an optional index column, and old bases that keep working."""

import re

import pytest

import kb


def index_lines(base):
    return (base / "index.md").read_text(encoding="utf-8").splitlines()


def test_a_base_without_tags_md_uses_the_default_vocabulary_without_writing_it(en_kb):
    tags = [t["tag"] for t in kb.read_tags()]
    assert {"aws", "ai", "agents", "python", "tooling"} <= set(tags)
    assert len(tags) == len(set(tags)) >= 20
    assert all(t["description"] for t in kb.read_tags())
    assert not (en_kb / "tags.md").exists()


def test_setting_tags_upgrades_an_old_index_and_keeps_its_language(pt_kb):
    result = kb.set_topic_tags("git", ["tooling"])

    assert result == {"topic": "git", "tags": ["tooling"], "previous_tags": []}
    header, separator, row = index_lines(pt_kb)[2:5]
    assert header == "| Assunto | Resumo | Seções | Atualizado | Tags |"
    assert separator == "|---|---|---|---|---|"
    assert row == "| git | Commits, branches e rebase | 1 | 2026-12-17 | tooling |"  # date kept
    assert (pt_kb / "tags.md").read_text(encoding="utf-8") == kb.DEFAULT_TAGS_FILE.read_text(encoding="utf-8")


def test_an_unknown_tag_is_refused_with_the_valid_list_and_nothing_is_written(en_kb):
    before = (en_kb / "index.md").read_bytes()
    with pytest.raises(ValueError, match="Unknown tag\\(s\\): kubernetes") as error:
        kb.set_topic_tags("docker", ["containers", "kubernetes"])
    assert "Valid tags are: " in str(error.value) and "containers" in str(error.value)
    assert "add_tag" in str(error.value)
    assert (en_kb / "index.md").read_bytes() == before
    assert not (en_kb / "tags.md").exists()


@pytest.mark.parametrize("tags", [[], [" "], ["ai", "llm", "agents", "rag"]])
def test_a_topic_needs_one_to_three_tags(en_kb, tags):
    with pytest.raises(ValueError, match=re.escape(f"between 1 and {kb.MAX_TAGS} tags")):
        kb.set_topic_tags("docker", tags)


def test_tags_are_lowercased_and_repeats_dropped(en_kb):
    assert kb.set_topic_tags("docker", [" Containers", "containers", "DEVOPS"])["tags"] == ["containers", "devops"]


def test_tags_survive_every_write_that_rewrites_the_row(en_kb):
    kb.set_topic_tags("docker", ["containers", "devops"])

    def tags():
        return kb.list_topics()[0]["tags"]

    kb.save_section("docker", "Networks", "Bridge and host networks.")
    assert tags() == ["containers", "devops"]
    kb.write_topic_file("docker", "summary", "# Docker\n\nContainers.")
    assert tags() == ["containers", "devops"]
    kb.delete_section("docker", 3)
    assert tags() == ["containers", "devops"]
    kb.rebuild_index()
    assert tags() == ["containers", "devops"]
    kb.rename_topic("docker", "docker-basics")
    assert kb.list_topics() == [
        {
            "topic": "docker-basics",
            "summary": "Images, layers and volumes",
            "sections": 2,
            "updated_at": kb.list_topics()[0]["updated_at"],
            "tags": ["containers", "devops"],
        }
    ]


def test_list_topics_filters_by_tag(en_kb):
    kb.create_topic("python-typing", "Type hints and mypy", ["python"])
    kb.set_topic_tags("docker", ["containers"])
    kb.set_topic_tags("python-typing", ["python", "tooling"])

    assert [t["topic"] for t in kb.list_topics(tag="python")] == ["python-typing"]
    assert [t["topic"] for t in kb.list_topics(tag=" CONTAINERS ")] == ["docker"]
    assert kb.list_topics(tag="aws") == []
    with pytest.raises(ValueError, match="Unknown tag"):
        kb.list_topics(tag="cooking")


def test_add_tag_extends_the_vocabulary_and_keeps_history(en_kb):
    result = kb.add_tag("kubernetes", "Kubernetes clusters, workloads and operators")

    assert result["previous_version"].startswith(f".history/{kb.BASE_HISTORY}/tags-")
    assert (
        (en_kb / "tags.md")
        .read_text(encoding="utf-8")
        .endswith("- kubernetes: Kubernetes clusters, workloads and operators\n")
    )
    assert kb.set_topic_tags("docker", ["containers", "kubernetes"])["tags"] == ["containers", "kubernetes"]
    with pytest.raises(ValueError, match="already exists"):
        kb.add_tag("kubernetes", "again")


@pytest.mark.parametrize("tag", ["Machine Learning", "aws/iam", "-ai", "x" * 31, ""])
def test_add_tag_refuses_a_tag_that_is_not_a_slug(en_kb, tag):
    with pytest.raises(ValueError, match="Invalid tag"):
        kb.add_tag(tag, "anything")
    assert not (en_kb / "tags.md").exists()


def test_the_base_tags_md_replaces_the_default_vocabulary(en_kb):
    (en_kb / "tags.md").write_text("# Tags\n\n- cooking: Recipes and techniques\n- baking: Bread\n", encoding="utf-8")

    assert kb.read_tags() == [
        {"tag": "cooking", "description": "Recipes and techniques"},
        {"tag": "baking", "description": "Bread"},
    ]
    with pytest.raises(ValueError, match="Valid tags are: cooking, baking"):
        kb.set_topic_tags("docker", ["containers"])


def test_create_topic_writes_the_five_column_format(make_kb):
    base = make_kb(None)
    kb.create_topic("docker", "Images and layers", ["containers"])
    assert index_lines(base)[2:5] == [
        "| Topic | Summary | Sections | Updated | Tags |",
        "|---|---|---|---|---|",
        f"| docker | Images and layers | 0 | {kb.date.today().isoformat()} | containers |",
    ]


def test_a_write_to_an_old_index_upgrades_every_row_and_leaves_malformed_ones(en_kb):
    index = en_kb / "index.md"
    index.write_text(index.read_text(encoding="utf-8") + "| Bad Name | x | y | z |\n", encoding="utf-8")

    kb.create_topic("git", "Commits", ["tooling"])

    lines = index_lines(en_kb)
    assert lines[4] == "| Topic | Summary | Sections | Updated | Tags |"
    assert lines[6] == "| docker | Images, layers and volumes | 2 | 2026-12-17 |  |"
    assert "| Bad Name | x | y | z |" in lines
    assert [t["topic"] for t in kb.list_topics()] == ["docker", "git"]


# --- remove_tag ---


def test_removing_an_unused_tag_writes_tags_md_without_it_and_keeps_history(en_kb):
    result = kb.remove_tag("gcp")

    assert result == {
        "tag": "gcp",
        "replaced_with": None,
        "topics_changed": [],
        "previous_version": result["previous_version"],
    }
    assert result["previous_version"].startswith(f".history/{kb.BASE_HISTORY}/tags-")
    tags = [t["tag"] for t in kb.read_tags()]
    assert "gcp" not in tags and "aws" in tags
    assert (en_kb / "tags.md").read_text(encoding="utf-8").startswith("# Tags\n")  # the file's own text is kept


def test_a_tag_in_use_is_refused_with_its_topics_and_nothing_changes(en_kb):
    kb.set_topic_tags("docker", ["containers"])
    index, tags = (en_kb / "index.md").read_bytes(), (en_kb / "tags.md").read_bytes()

    with pytest.raises(ValueError, match="Tag 'containers' is used by: docker. Pass replace_with"):
        kb.remove_tag("containers")
    assert (en_kb / "index.md").read_bytes() == index
    assert (en_kb / "tags.md").read_bytes() == tags


def test_replace_with_moves_the_topics_without_repeating_a_tag_and_keeps_dates(en_kb):
    kb.set_topic_tags("docker", ["containers", "devops"])
    kb.create_topic("k8s", "Pods", ["infra", "containers"])
    dates = {t["topic"]: t["updated_at"] for t in kb.list_topics()}

    result = kb.remove_tag("containers", replace_with="infra")

    assert result["topics_changed"] == ["docker", "k8s"]
    assert {t["topic"]: t["tags"] for t in kb.list_topics()} == {"docker": ["infra", "devops"], "k8s": ["infra"]}
    assert {t["topic"]: t["updated_at"] for t in kb.list_topics()} == dates
    assert "containers" not in [t["tag"] for t in kb.read_tags()]


def test_renaming_a_tag_is_add_then_remove_into_the_new_name(en_kb):
    kb.set_topic_tags("docker", ["containers"])
    kb.add_tag("oci", "Container images and runtimes")
    kb.remove_tag("containers", replace_with="oci")
    assert kb.list_topics()[0]["tags"] == ["oci"]


@pytest.mark.parametrize(
    ("tag", "replace_with", "error"),
    [
        ("cooking", None, "Unknown tag 'cooking'"),
        ("containers", "containers", "different tag"),
        ("containers", "kubernetes", "Unknown tag 'kubernetes' for replace_with"),
    ],
)
def test_remove_tag_refuses_bad_names_and_writes_nothing(en_kb, tag, replace_with, error):
    kb.set_topic_tags("docker", ["containers"])
    index, tags = (en_kb / "index.md").read_bytes(), (en_kb / "tags.md").read_bytes()
    with pytest.raises(ValueError, match=error):
        kb.remove_tag(tag, replace_with)
    assert (en_kb / "index.md").read_bytes() == index
    assert (en_kb / "tags.md").read_bytes() == tags
