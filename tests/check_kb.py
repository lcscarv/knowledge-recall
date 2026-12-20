"""Checks kb.py against the fixture knowledge bases.

Run from the repo root:  .venv/bin/python tests/check_kb.py
"""

import json
import re
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT / "plugin" / "server"))

import kb  # noqa: E402
import viewer  # noqa: E402

results = []


def check(name, fn, expected):
    try:
        got = fn()
    except Exception as e:  # report the crash as a failure, keep going
        got = f"{type(e).__name__}: {e}"
    ok = got == expected
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
    if not ok:
        print(f"        expected: {expected!r}")
        print(f"        got:      {got!r}")


def with_kb(folder, fn):
    def run():
        kb.KB_DIR = FIXTURES / folder if folder else FIXTURES / "does-not-exist"
        return fn()

    return run


# Requirement 1: a new user's base must not break the server
check("missing base -> no topics", with_kb(None, kb.list_topics), [])
check("empty base (no index.md) -> no topics", with_kb("empty-kb", kb.list_topics), [])

check(
    "English header is parsed",
    with_kb("en-kb", kb.list_topics),
    [{"topic": "docker", "summary": "Images, layers and volumes", "sections": 2, "updated_at": "2026-12-17"}],
)
check(
    "Portuguese header still works",
    with_kb("pt-kb", kb.list_topics),
    [{"topic": "git", "summary": "Commits, branches e rebase", "sections": 1, "updated_at": "2026-12-17"}],
)

# The rest of kb.py must keep working on an English base
check(
    "read_section on English base",
    with_kb("en-kb", lambda: kb.read_section("docker", 2).splitlines()[0]),
    "# Volumes",
)
check(
    "search on English base",
    with_kb("en-kb", lambda: kb.search("volume")["total_matches"]),
    3,  # summary.md (2 lines) + sections/02-volumes.md; index.md is not searched
)

# --- Writing: always on a temporary copy, never on the fixtures ---------------

TODAY = date.today().isoformat()


def on_copy(folder, fn):
    """Run fn against a fresh temporary copy of a fixture base (or a missing base)."""

    def run():
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "kb"
            if folder:
                shutil.copytree(FIXTURES / folder, target)
            kb.KB_DIR = target
            return fn(target)

    return run


def create_in_missing_base(base):
    kb.create_topic("aws-networking", "VPC, subnets and routes")
    return (
        (base / "index.md").exists(),
        (base / "aws-networking" / "summary.md").exists(),
        (base / "aws-networking" / "apply.md").exists(),
        (base / "aws-networking" / "sections").is_dir(),
        kb.list_topics(),
    )


check(
    "create_topic in a missing base creates index and files",
    on_copy(None, create_in_missing_base),
    (True, True, True, True, [{"topic": "aws-networking", "summary": "VPC, subnets and routes", "sections": 0, "updated_at": TODAY}]),
)
check(
    "create_topic appends to an existing index",
    on_copy("en-kb", lambda base: (kb.create_topic("k8s", "Pods"), [t["topic"] for t in kb.list_topics()])[1]),
    ["docker", "k8s"],
)
check(
    "new topic is readable right away",
    on_copy("en-kb", lambda base: (kb.create_topic("k8s", "Pods"), kb.read_summary("k8s"))[1]),
    "# K8s\n\nPods\n",
)


def error_of(fn, prefix):
    """True if fn raises a ValueError starting with prefix; otherwise what happened."""

    def run(base):
        try:
            fn()
        except ValueError as e:
            return True if str(e).startswith(prefix) else str(e)
        return "no error"

    return run


for bad in ["../x", "Docker", "a b", ".viewer", "a--b", "-a", "a/b", "x" * 51, ""]:
    check(
        f"create_topic rejects name {bad[:12]!r}",
        on_copy("en-kb", error_of(lambda bad=bad: kb.create_topic(bad, "desc"), f"Invalid topic name '{bad}'")),
        True,
    )

check(
    "create_topic rejects an existing topic",
    on_copy("en-kb", error_of(lambda: kb.create_topic("docker", "again"), "Topic 'docker' already exists")),
    True,
)
for bad_desc, label in [("a | b", "pipe"), ("line1\nline2", "newline"), ("   ", "empty")]:
    check(
        f"create_topic rejects description with {label}",
        on_copy("en-kb", error_of(
            lambda d=bad_desc: kb.create_topic("k8s", d),
            "The description cannot be empty" if label == "empty" else "The description must be a single line",
        )),
        True,
    )
check(
    "rejected create_topic leaves no folder behind",
    on_copy("en-kb", lambda base: (error_of(lambda: kb.create_topic("k8s", "a | b"), "")(base), (base / "k8s").exists())[1]),
    False,
)

# Helpers
check("slugify strips accents and symbols", lambda: kb._slugify("Lendo o plan: a fundo! (versão 2)"), "lendo-o-plan-a-fundo-versao-2")
check("slugify caps length", lambda: len(kb._slugify("palavra " * 20)) <= kb.MAX_SLUG_LENGTH, True)


def recount_after_new_file(base):
    (base / "docker" / "sections" / "03-networks.md").write_text("# Networks\n", encoding="utf-8")
    kb._update_index_row("docker")
    return kb.list_topics()[0], (base / "index.md").read_text(encoding="utf-8").startswith("# Knowledge base")


check(
    "_update_index_row recounts from disk and keeps the rest of the index",
    on_copy("en-kb", recount_after_new_file),
    ({"topic": "docker", "summary": "Images, layers and volumes", "sections": 3, "updated_at": TODAY}, True),
)

# save_section


def save_on_docker(base):
    result = kb.save_section("docker", "Redes e portas", "Containers talk over networks.")
    return result["section"], result["file"], kb.read_section("docker", 3), kb.list_topics()[0]["sections"], kb.list_topics()[0]["updated_at"]


check(
    "save_section numbers after the highest, writes heading and updates index",
    on_copy("en-kb", save_on_docker),
    (3, "sections/03-redes-e-portas.md", "# Redes e portas\n\nContainers talk over networks.\n", 3, TODAY),
)


def save_after_deleting_first(base):
    (base / "docker" / "sections" / "01-images-and-layers.md").unlink()
    result = kb.save_section("docker", "Networks", "x")
    return result["section"], kb.read_section("docker", 2).splitlines()[0], kb.list_topics()[0]["sections"]


check(
    "save_section after a deletion does not reuse a taken number",
    on_copy("en-kb", save_after_deleting_first),
    (3, "# Volumes", 2),
)
check(
    "first section of a new topic is 01",
    on_copy("en-kb", lambda base: (kb.create_topic("k8s", "Pods"), kb.save_section("k8s", "Pods", "x")["file"])[1]),
    "sections/01-pods.md",
)
check(
    "save_section drops a heading the model already wrote",
    on_copy("en-kb", lambda base: (kb.save_section("docker", "Networks", "# Networks\n\nBody"), kb.read_section("docker", 3))[1]),
    "# Networks\n\nBody\n",
)
check(
    "save_section rejects an unknown topic",
    on_copy("en-kb", error_of(lambda: kb.save_section("../x", "t", "c"), "Invalid topic '../x'")),
    True,
)
check(
    "save_section rejects a multi-line title",
    on_copy("en-kb", error_of(lambda: kb.save_section("docker", "a\nb", "c"), "The title must be a single line")),
    True,
)
check(
    "save_section rejects empty content",
    on_copy("en-kb", error_of(lambda: kb.save_section("docker", "t", "# only a heading"), "The section content cannot be empty")),
    True,
)

# write_topic_file


def rewrite_summary(base):
    kb.write_topic_file("docker", "summary", "# Docker\n\nNew summary.")
    return kb.read_summary("docker"), kb.list_topics()[0]["updated_at"]


check(
    "write_topic_file replaces summary and updates the date",
    on_copy("en-kb", rewrite_summary),
    ("# Docker\n\nNew summary.\n", TODAY),
)
check(
    "write_topic_file rejects a file outside summary/apply",
    on_copy("en-kb", error_of(lambda: kb.write_topic_file("docker", "../../x", "c"), "Invalid file '../../x'")),
    True,
)
check(
    "write_topic_file rejects empty content",
    on_copy("en-kb", error_of(lambda: kb.write_topic_file("docker", "apply", "  "), "The content of apply.md cannot be empty")),
    True,
)


# --- data integrity ---


def concurrent_saves(base):
    import threading

    threads = [threading.Thread(target=kb.save_section, args=("docker", f"Note {i}", "Body.")) for i in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    names = sorted(p.name.split("-")[0] for p in (base / "docker" / "sections").glob("*.md"))
    return len(names), len(set(names)), kb.list_topics()[0]["sections"]


check("concurrent save_section never reuses a number nor loses the count", on_copy("en-kb", concurrent_saves), (14, 14, 14))


def no_temp_files(base):
    kb.save_section("docker", "Tags", "Body.")
    kb.write_topic_file("docker", "apply", "# Apply\n\n- [ ] x")
    return [p.name for p in base.rglob("*.tmp")]


check("writes leave no temporary files behind", on_copy("en-kb", no_temp_files), [])


def history_kept(base):
    before = kb.read_summary("docker")
    result = kb.write_topic_file("docker", "summary", "# Docker\n\nNew.")
    saved = (base / result["previous_version"]).read_text(encoding="utf-8")
    for i in range(kb.HISTORY_KEEP + 3):
        kb.write_topic_file("docker", "summary", f"# Docker\n\nVersion {i}.")
    kept = len(list((base / ".history" / "docker").glob("summary-*.md")))
    return saved == before, result["previous_version"].startswith(".history/docker/summary-"), kept


check("write_topic_file keeps the previous version, up to HISTORY_KEEP", on_copy("en-kb", history_kept), (True, True, kb.HISTORY_KEEP))


def malformed_row(base):
    index = base / "index.md"
    index.write_text(index.read_text(encoding="utf-8") + "| broken row without cells |\n| Bad Name | x | y | z |\n", encoding="utf-8")
    return [t["topic"] for t in kb.list_topics()], kb.search("layers")["total_matches"] > 0


check("a malformed index row is skipped, not fatal", on_copy("en-kb", malformed_row), (["docker"], True))


def missing_folder(base):
    shutil.rmtree(base / "docker")
    try:
        kb.read_summary("docker")
    except ValueError as e:
        return str(base) not in str(e) and "rebuild_index" in str(e)
    return "no error"


check("a topic whose folder is gone gives a clear error without paths", on_copy("en-kb", missing_folder), True)


def rebuild(base):
    shutil.copytree(base / "docker", base / "podman")
    (base / "podman" / "summary.md").write_text("# Podman\n\nDaemonless | containers.\n", encoding="utf-8")
    (base / "docker" / "sections" / "03-extra.md").write_text("# Extra\n\nx\n", encoding="utf-8")
    index = base / "index.md"
    index.write_text(index.read_text(encoding="utf-8") + "| ghost | gone | 1 | 2026-01-01 |\n", encoding="utf-8")
    result = kb.rebuild_index()
    rows = {t["topic"]: t for t in kb.list_topics()}
    return result, rows["podman"]["summary"], rows["docker"]["sections"], kb.rebuild_index()["added"]


check(
    "rebuild_index adds missing folders, drops stale rows, recounts, and is idempotent",
    on_copy("en-kb", rebuild),
    ({"topics": 2, "added": ["podman"], "removed": ["ghost"], "recounted": ["docker"], "malformed_rows_dropped": 0},
     "Daemonless / containers.", 3, []),
)
check(
    "rebuild_index keeps a header in another language",
    on_copy("pt-kb", lambda base: (kb.rebuild_index(), "| Assunto |" in (base / "index.md").read_text(encoding="utf-8"))[1]),
    True,
)
check(
    "content over the size limit is rejected",
    on_copy("en-kb", error_of(lambda: kb.save_section("docker", "Huge", "x" * (kb.MAX_CONTENT_CHARS + 1)), "The section content has")),
    True,
)

# --- delete and rename ---


def delete_first(base):
    before = kb.read_section("docker", 1)
    result = kb.delete_section("docker", 1)
    remaining = sorted(p.name[:2] for p in (base / "docker" / "sections").glob("*.md"))
    copy = (base / result["previous_version"]).read_text(encoding="utf-8")
    count = kb.list_topics()[0]["sections"]
    after_save = kb.save_section("docker", "Networks", "Body.")["section"]
    return remaining, count, copy == before, after_save


check(
    "delete_section keeps a copy, never shifts numbers and never reuses the highest",
    on_copy("en-kb", delete_first),
    (["02"], 1, True, 3),
)
check(
    "delete_section of a missing number lists the available ones",
    on_copy("en-kb", error_of(lambda: kb.delete_section("docker", 9), "Section 9 not found for topic 'docker'")),
    True,
)


def retitle(base):
    body_before = kb.read_section("docker", 2).split("\n", 1)[1]
    result = kb.rename_section("docker", 2, "Volumes and bind mounts")
    files = sorted(p.name for p in (base / "docker" / "sections").glob("*.md"))
    text = kb.read_section("docker", 2)
    return result["file"], files, text.startswith("# Volumes and bind mounts\n"), text.split("\n", 1)[1] == body_before


check(
    "rename_section changes heading and file name, keeps number and body",
    on_copy("en-kb", retitle),
    ("sections/02-volumes-and-bind-mounts.md", ["01-images-and-layers.md", "02-volumes-and-bind-mounts.md"], True, True),
)


def move_topic(base):
    kb.write_topic_file("docker", "apply", "# Apply\n\n- [ ] x")  # creates .history/docker
    title_before = kb.read_summary("docker").splitlines()[0]
    kb.rename_topic("docker", "containers")
    return (
        [t["topic"] for t in kb.list_topics()],
        (base / "containers" / "sections").is_dir(),
        (base / "docker").exists(),
        (base / ".history" / "containers").is_dir(),
        kb.read_summary("containers").splitlines()[0] == title_before,
    )


check(
    "rename_topic moves folder, history and index row, and leaves the title alone",
    on_copy("en-kb", move_topic),
    (["containers"], True, False, True, True),
)


def name_taken(base):
    kb.create_topic("podman", "Daemonless containers.")
    return error_of(lambda: kb.rename_topic("docker", "podman"), "Topic 'podman' already exists")(base)


check("rename_topic refuses a name already in use", on_copy("en-kb", name_taken), True)
check(
    "rename_topic validates the new name as a slug",
    on_copy("en-kb", error_of(lambda: kb.rename_topic("docker", "../etc"), "Invalid topic name '../etc'")),
    True,
)

# --- notes page ---


def page_data(base, language="en"):
    """Build the page and return the JSON it embeds, plus the full html."""
    html = viewer.build_page(language).read_text(encoding="utf-8")
    raw = re.search(r'id="kb-data"[^>]*>(.*?)</script>', html, re.S).group(1)
    return json.loads(raw), html


def page_summary(base):
    data, html = page_data(base)
    topic = data["topics"][0]
    return (
        [t["slug"] for t in data["topics"]],
        [s["id"] for s in topic["sections"]],
        "## Sections" in topic["summary"],
        (topic["lead"].startswith("Packages an application"), "## Key points" in topic["summary"], "built in layers" in topic["summary"]),
        re.findall(r"__[A-Z_]+__", html),
    )


check(
    "build_notes_page lists topics and sections, splits the lead and drops the section list",
    on_copy("en-kb", page_summary),
    (["docker"], ["01", "02"], False, (True, False, True), []),
)
check(
    "build_notes_page drops a section list under a heading in another language",
    on_copy("pt-kb", lambda base: "Seções disponíveis" in page_data(base, "pt")[0]["topics"][0]["summary"]),
    False,
)
check(
    "build_notes_page uses the chosen language for labels",
    on_copy("pt-kb", lambda base: (page_data(base, "pt")[0]["labels"]["sections"], "<title>Knowledge Recall" in page_data(base, "pt")[1])),
    ("Seções", True),
)
check(
    "build_notes_page works on an empty base",
    on_copy(None, lambda base: page_data(base)[0]["topics"]),
    [],
)
check(
    "build_notes_page escapes </script> inside notes",
    on_copy("en-kb", lambda base: (kb.save_section("docker", "Tags", "Avoid </script> in notes."), page_data(base)[0]["topics"][0]["sections"][-1]["body"])[1]),
    "Avoid </script> in notes.",
)
check(
    "artifact url is stored and read back",
    on_copy("en-kb", lambda base: (viewer.save_artifact_url("https://claude.ai/artifact/abc"), viewer.artifact_url())[1]),
    "https://claude.ai/artifact/abc",
)
check(
    "artifact url rejects anything but a single https url",
    on_copy("en-kb", error_of(lambda: viewer.save_artifact_url("javascript:alert(1)"), "artifact_url must be")),
    True,
)

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
