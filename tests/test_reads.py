"""Reading: a new user's base must not break the server, and both index languages must parse."""

import kb


def test_missing_base_lists_no_topics_instead_of_failing(make_kb):
    make_kb(None)
    assert kb.list_topics() == []


def test_base_without_index_lists_no_topics_instead_of_failing(make_kb):
    make_kb("empty-kb")
    assert kb.list_topics() == []


def test_english_index_header_is_parsed(en_kb):
    assert kb.list_topics() == [
        {
            "topic": "docker",
            "summary": "Images, layers and volumes",
            "sections": 2,
            "updated_at": "2026-12-17",
            "tags": [],
        }
    ]


def test_portuguese_index_header_is_parsed(pt_kb):
    assert kb.list_topics() == [
        {"topic": "git", "summary": "Commits, branches e rebase", "sections": 1, "updated_at": "2026-12-17", "tags": []}
    ]


def test_read_section_finds_the_section_by_number(en_kb):
    assert kb.read_section("docker", 2).splitlines()[0] == "# Volumes"


def test_search_matches_summary_and_sections_but_not_the_index(en_kb):
    # summary.md has 2 matching lines, sections/02-volumes.md has 1; index.md also says "volumes"
    assert kb.search("volume")["total_matches"] == 3
