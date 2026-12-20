"""Notes page: the embedded data, labels and stored artifact URL."""

import json
import re

import pytest

import kb
import viewer


def page_data(language=None):
    """Build the page (with build_page's default language when None); return its JSON and html."""
    path = viewer.build_page() if language is None else viewer.build_page(language)
    html = path.read_text(encoding="utf-8")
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
    placeholders = set(re.findall(r"__[A-Z_]+__", viewer.TEMPLATE))
    assert [p for p in placeholders if p in html] == []  # every template placeholder was filled


def test_page_drops_a_section_list_under_a_heading_in_another_language(pt_kb):
    data, _ = page_data("pt")
    assert "Seções disponíveis" not in data["topics"][0]["summary"]


def test_page_opens_in_the_language_it_was_built_with_and_embeds_every_label_set(pt_kb):
    data, html = page_data("pt")
    assert data["lang"] == "pt"
    assert set(data["labels"]) == {"en", "pt"}  # the reader can switch without a rebuild
    assert data["labels"]["pt"]["sections"] == "Seções"
    assert '<html lang="pt">' in html
    assert 'placeholder="Buscar em tudo"' in html  # labels outside the script start in that language too
    assert "<title>Knowledge Recall" in html


def test_page_opens_in_english_when_no_language_is_given(en_kb):
    data, html = page_data()
    assert data["lang"] == "en"
    assert '<html lang="en">' in html


def test_page_offers_filters_only_for_tags_in_use_in_vocabulary_order(en_kb):
    kb.set_topic_tags("docker", ["devops", "containers"])
    kb.create_topic("python-typing", "Type hints", ["python", "testing"])
    data, _ = page_data()

    # tags.md order (testing before python), not alphabetical or the order topics list them
    assert [t["tag"] for t in data["tags"]] == ["containers", "devops", "testing", "python"]
    assert data["tags"][0]["description"].startswith("Docker")
    assert {t["slug"]: t["tags"] for t in data["topics"]} == {
        "docker": ["devops", "containers"],
        "python-typing": ["python", "testing"],
    }


def test_page_without_tags_offers_no_filters(en_kb):
    data, _ = page_data()
    assert data["tags"] == []
    assert data["topics"][0]["tags"] == []


def test_a_tag_missing_from_the_vocabulary_still_gets_a_filter_at_the_end(en_kb):
    kb.set_topic_tags("docker", ["containers"])
    index = en_kb / "index.md"
    index.write_text(index.read_text(encoding="utf-8").replace("| containers |", "| containers, legacy |"))
    data, _ = page_data()
    assert data["tags"] == [
        {"tag": "containers", "description": data["tags"][0]["description"]},
        {"tag": "legacy", "description": ""},
    ]


def test_every_label_is_translated_in_every_language():
    keys = {lang: set(labels) for lang, labels in viewer.LABELS.items()}
    assert keys["pt"] == keys["en"]
    assert all(text.strip() for labels in viewer.LABELS.values() for text in labels.values())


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


def test_page_loads_no_external_script(en_kb):
    _, html = page_data()
    assert re.findall(r"<script[^>]*\bsrc=", html, re.IGNORECASE) == []


@pytest.mark.parametrize(
    "banner",
    ["marked v12.0.2", "DOMPurify 3.5.2"],
    ids=["marked", "dompurify"],
)
def test_page_embeds_the_pinned_library_versions(en_kb, banner):
    _, html = page_data()
    assert banner in html


def test_a_closing_script_tag_inside_a_bundled_library_cannot_end_its_tag(en_kb, monkeypatch, tmp_path):
    vendor = tmp_path / "vendor"
    vendor.mkdir()
    for name in ("marked.min.js", "purify.min.js"):
        (vendor / name).write_text('var s = "</script><script>alert(1)</SCRIPT>";', encoding="utf-8")
    monkeypatch.setattr(viewer, "VENDOR_DIR", vendor)

    _, html = page_data()
    assert 'var s = "<\\/script><script>alert(1)<\\/SCRIPT>";' in html
    assert "</script><script>alert(1)" not in html
