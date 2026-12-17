"""Checks kb.py against the fixture knowledge bases.

Run from the repo root:  .venv/bin/python tests/check_kb.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT))

import kb  # noqa: E402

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

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
