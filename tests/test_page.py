"""Notes page: the embedded data, labels and stored artifact URL."""

import json
import re

import pytest

import kb
import viewer


def page_data(language="en"):
    """Build the page; return the JSON it embeds and the full html."""
    html = viewer.build_page(language).read_text(encoding="utf-8")
    raw = re.search(r'id="kb-data"[^>]*>(.*?)</script>', html, re.S).group(1)
    return json.loads(raw), html


def test_page_lists_topics_and_sections_splits_the_lead_and_drops_the_section_list(en_kb):
    data, html = page_data()
    topic = data["topics"][0]

    assert [t["slug"] for t in data["topics"]] == ["docker"]
    assert [s["id"] for s in topic["sections"]] == ["01", "02"]
    assert "## Sections" not in topic["summary"]  # the page renders sections itself
    assert topic["lead"].startswith("Packages an application")
    assert "## Key points" not in topic["summary"]  # rendered under the page's own heading
    assert "built in layers" in topic["summary"]
    assert re.findall(r"__[A-Z_]+__", html) == []  # every template placeholder was filled


def test_page_drops_a_section_list_under_a_heading_in_another_language(pt_kb):
    data, _ = page_data("pt")
    assert "Seções disponíveis" not in data["topics"][0]["summary"]


def test_page_uses_the_chosen_language_for_labels(pt_kb):
    data, html = page_data("pt")
    assert data["labels"]["sections"] == "Seções"
    assert "<title>Knowledge Recall" in html


def test_page_builds_on_an_empty_base(make_kb):
    make_kb(None)
    assert page_data()[0]["topics"] == []


def test_page_survives_a_closing_script_tag_inside_notes(en_kb):
    kb.save_section("docker", "Tags", "Avoid </script> in notes.")
    assert page_data()[0]["topics"][0]["sections"][-1]["body"] == "Avoid </script> in notes."


def test_artifact_url_keeps_an_https_url_and_refuses_anything_else(en_kb):
    viewer.save_artifact_url("https://claude.ai/artifact/abc")
    assert viewer.artifact_url() == "https://claude.ai/artifact/abc"

    with pytest.raises(ValueError, match="^artifact_url must be"):
        viewer.save_artifact_url("javascript:alert(1)")
    assert viewer.artifact_url() == "https://claude.ai/artifact/abc"
