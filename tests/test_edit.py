"""Deleting and renaming: numbers never shift, copies are kept, titles are left alone."""

import pytest

import kb


def test_delete_section_keeps_a_copy_never_shifts_numbers_and_never_reuses_the_highest(en_kb):
    before = kb.read_section("docker", 1)
    result = kb.delete_section("docker", 1)

    assert sorted(p.name[:2] for p in (en_kb / "docker" / "sections").glob("*.md")) == ["02"]
    assert kb.list_topics()[0]["sections"] == 1
    assert (en_kb / result["previous_version"]).read_text(encoding="utf-8") == before
    assert kb.save_section("docker", "Networks", "Body.")["section"] == 3


def test_delete_section_of_a_missing_number_says_it_was_not_found(en_kb):
    with pytest.raises(ValueError, match="^Section 9 not found for topic 'docker'"):
        kb.delete_section("docker", 9)


def test_rename_section_changes_heading_and_file_name_but_keeps_number_and_body(en_kb):
    body_before = kb.read_section("docker", 2).split("\n", 1)[1]
    result = kb.rename_section("docker", 2, "Volumes and bind mounts")

    assert result["file"] == "sections/02-volumes-and-bind-mounts.md"
    assert sorted(p.name for p in (en_kb / "docker" / "sections").glob("*.md")) == [
        "01-images-and-layers.md",
        "02-volumes-and-bind-mounts.md",
    ]
    text = kb.read_section("docker", 2)
    assert text.startswith("# Volumes and bind mounts\n")
    assert text.split("\n", 1)[1] == body_before


def test_rename_topic_moves_folder_history_and_index_row_and_leaves_the_title(en_kb):
    kb.write_topic_file("docker", "apply", "# Apply\n\n- [ ] x")  # creates .history/docker
    title_before = kb.read_summary("docker").splitlines()[0]

    kb.rename_topic("docker", "containers")

    assert [t["topic"] for t in kb.list_topics()] == ["containers"]
    assert (en_kb / "containers" / "sections").is_dir()
    assert not (en_kb / "docker").exists()
    assert (en_kb / ".history" / "containers").is_dir()
    assert kb.read_summary("containers").splitlines()[0] == title_before


def test_rename_topic_refuses_a_name_already_in_use(en_kb):
    kb.create_topic("podman", "Daemonless containers.", ["containers"])
    with pytest.raises(ValueError, match="^Topic 'podman' already exists"):
        kb.rename_topic("docker", "podman")


def test_rename_topic_refuses_a_new_name_that_is_not_a_safe_slug(en_kb):
    with pytest.raises(ValueError, match=r"^Invalid topic name '\.\./etc'"):
        kb.rename_topic("docker", "../etc")
