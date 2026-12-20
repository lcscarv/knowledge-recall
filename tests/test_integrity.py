"""Data integrity: concurrent writers, crashes mid-write, history, and an index edited by hand."""

import os
import shutil
import threading

import pytest

import kb


def test_concurrent_saves_never_reuse_a_number_nor_lose_the_count(en_kb):
    threads = [threading.Thread(target=kb.save_section, args=("docker", f"Note {i}", "Body.")) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    numbers = [p.name.split("-")[0] for p in (en_kb / "docker" / "sections").glob("*.md")]
    assert len(numbers) == 14
    assert len(set(numbers)) == 14
    assert kb.list_topics()[0]["sections"] == 14


def test_a_write_that_fails_before_the_swap_keeps_the_old_file_and_leaves_no_temp(en_kb, monkeypatch):
    before = kb.read_summary("docker")

    def crash(*args):
        raise OSError("disk full")

    with monkeypatch.context() as m:
        m.setattr(os, "replace", crash)
        with pytest.raises(OSError, match="disk full"):
            kb.write_topic_file("docker", "summary", "# Docker\n\nHalf written.")

    assert kb.read_summary("docker") == before
    assert list(en_kb.rglob("*.tmp")) == []
    # the lock was released: the next write goes through
    kb.write_topic_file("docker", "summary", "# Docker\n\nAfter the crash.")
    assert "After the crash." in kb.read_summary("docker")


def test_write_topic_file_keeps_the_previous_version_up_to_history_keep(en_kb):
    before = kb.read_summary("docker")
    result = kb.write_topic_file("docker", "summary", "# Docker\n\nNew.")

    assert result["previous_version"].startswith(".history/docker/summary-")
    assert (en_kb / result["previous_version"]).read_text(encoding="utf-8") == before

    for i in range(kb.HISTORY_KEEP + 3):
        kb.write_topic_file("docker", "summary", f"# Docker\n\nVersion {i}.")
    assert len(list((en_kb / ".history" / "docker").glob("summary-*.md"))) == kb.HISTORY_KEEP


def test_a_malformed_index_row_is_skipped_not_fatal(en_kb):
    index = en_kb / "index.md"
    index.write_text(
        index.read_text(encoding="utf-8") + "| broken row without cells |\n| Bad Name | x | y | z |\n", encoding="utf-8"
    )
    assert [t["topic"] for t in kb.list_topics()] == ["docker"]
    assert kb.search("layers")["total_matches"] > 0


def test_a_topic_whose_folder_is_gone_gives_a_clear_error_without_paths(en_kb):
    shutil.rmtree(en_kb / "docker")
    with pytest.raises(ValueError, match="rebuild_index") as error:
        kb.read_summary("docker")
    assert str(en_kb) not in str(error.value)


def test_rebuild_index_adds_missing_folders_drops_stale_rows_recounts_and_is_idempotent(en_kb):
    shutil.copytree(en_kb / "docker", en_kb / "podman")
    (en_kb / "podman" / "summary.md").write_text("# Podman\n\nDaemonless | containers.\n", encoding="utf-8")
    (en_kb / "docker" / "sections" / "03-extra.md").write_text("# Extra\n\nx\n", encoding="utf-8")
    index = en_kb / "index.md"
    index.write_text(index.read_text(encoding="utf-8") + "| ghost | gone | 1 | 2026-01-01 |\n", encoding="utf-8")

    assert kb.rebuild_index() == {
        "topics": 2,
        "added": ["podman"],
        "removed": ["ghost"],
        "recounted": ["docker"],
        "malformed_rows_dropped": 0,
    }
    rows = {t["topic"]: t for t in kb.list_topics()}
    assert rows["podman"]["summary"] == "Daemonless / containers."  # a pipe would break the table
    assert rows["docker"]["sections"] == 3
    assert kb.rebuild_index()["added"] == []


def test_rebuild_index_keeps_a_header_in_another_language(pt_kb):
    kb.rebuild_index()
    assert "| Assunto |" in (pt_kb / "index.md").read_text(encoding="utf-8")


def test_content_over_the_size_limit_is_rejected(en_kb):
    with pytest.raises(ValueError, match="^The section content has"):
        kb.save_section("docker", "Huge", "x" * (kb.MAX_CONTENT_CHARS + 1))
