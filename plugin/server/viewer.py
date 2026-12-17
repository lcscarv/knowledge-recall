"""Builds a single-file HTML page of the knowledge base, to read in a browser or as an artifact.

Stdlib only, deterministic: same notes, same page. The markdown is embedded as JSON
and rendered in the browser; this module does not interpret markdown.
Reads through kb.py, so it sees exactly what the MCP tools see.
"""

import json
import re
from datetime import date
from pathlib import Path

import kb

STALE_DAYS = 180  # sections verified longer ago than this get a "recheck" badge

LABELS = {
    "en": {
        "title": "Study notes", "search": "Search everything", "searchAria": "Search the notes",
        "topic": "Topic", "topics": "Topics", "topicsBuilt": "topics · built on",
        "sources": "Sources", "empty": "The knowledge base is empty. Ask Claude to save what you are learning.",
        "recheck": "recheck", "days": "days", "verified": "verified", "noDate": "no date",
        "sections": "Sections", "sectionsLower": "sections", "updated": "updated",
        "keyPoints": "Key points", "openAll": "Open all", "closeAll": "Close all",
        "apply": "Apply to a project", "checksHint": "Checkmarks are kept in this browser only.",
        "footer": "Ask Claude: \"what did I learn about {topic}?\" or run the quiz_me prompt.",
        "results": "results", "noResults": "Nothing in your notes with this term.",
    },
    "pt": {
        "title": "Base de Estudos", "search": "Buscar em tudo", "searchAria": "Buscar na base",
        "topic": "Assunto", "topics": "Assuntos", "topicsBuilt": "assuntos · gerado em",
        "sources": "Fontes", "empty": "A base está vazia. Peça ao Claude para salvar o que você está estudando.",
        "recheck": "verificar", "days": "dias", "verified": "verificado", "noDate": "sem data",
        "sections": "Seções", "sectionsLower": "seções", "updated": "atualizado",
        "keyPoints": "O essencial", "openAll": "Abrir todas", "closeAll": "Fechar todas",
        "apply": "Aplicar num projeto", "checksHint": "As marcações ficam só neste navegador.",
        "footer": "Pergunte ao Claude: \"o que eu estudei sobre {topic}?\" ou rode o prompt quiz_me.",
        "results": "resultados", "noResults": "Nada na base com esse termo.",
    },
}

# Section metadata lines, in the languages the format has been written in.
VERIFIED_RE = re.compile(r"^(?:Verified on|Verificado em):\s*(\d{4}-\d{2}-\d{2})", re.M)
SOURCES_RE = re.compile(r"^(?:Sources|Fontes):\s*(.+)$", re.M)
META_LINE_RE = re.compile(r"^(?:Verified on|Verificado em|Sources|Fontes):.*\n?", re.M)
SECTION_LIST_ITEM_RE = re.compile(r"^-\s*\d{2}\b")


def build_page(language: str = "en") -> Path:
    """Write the page to <KB_DIR>/.viewer/notes.html and return its path."""
    labels = LABELS[language]
    topics = [t for t in (_load_topic(row) for row in kb.list_topics()) if t]
    data = {"built": date.today().isoformat(), "staleDays": STALE_DAYS, "labels": labels, "topics": topics}
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

    html = TEMPLATE
    for key, value in [("__TITLE__", "title"), ("__SEARCH__", "search"), ("__SEARCH_ARIA__", "searchAria"),
                       ("__TOPICS__", "topics"), ("__TOPIC__", "topic")]:
        html = html.replace(key, labels[value])
    html = html.replace("__KB_DATA__", payload)  # last: note content never gets placeholders replaced

    out = kb.KB_DIR / ".viewer" / "notes.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out


def artifact_url() -> str | None:
    """The URL the page was last published at, if the user published it."""
    path = kb.KB_DIR / ".viewer" / "ARTIFACT_URL"
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8").strip() or None


def save_artifact_url(url: str) -> str:
    url = url.strip()
    if not url.startswith("https://") or any(c.isspace() for c in url) or len(url) > 500:
        raise ValueError("artifact_url must be a single https:// URL")
    path = kb.KB_DIR / ".viewer" / "ARTIFACT_URL"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(url + "\n", encoding="utf-8")
    return url


def _load_topic(row: dict) -> dict | None:
    folder = kb.KB_DIR / row["topic"]
    summary_path = folder / "summary.md"
    if not summary_path.exists():
        return None
    summary = summary_path.read_text(encoding="utf-8")
    apply_path = folder / "apply.md"
    return {
        "slug": row["topic"],
        "blurb": row["summary"],
        "updated": row["updated_at"],
        "title": _first_heading(summary, row["topic"]),
        "summary": _drop_section_list(_strip_heading(summary)),
        "apply": _strip_heading(apply_path.read_text(encoding="utf-8")) if apply_path.exists() else "",
        "sections": [_parse_section(p) for p in sorted((folder / "sections").glob("*.md"))],
    }


def _parse_section(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    verified = VERIFIED_RE.search(text)
    sources = SOURCES_RE.search(text)
    body = META_LINE_RE.sub("", _strip_heading(text)).strip()
    return {
        "id": path.stem.split("-", 1)[0],
        "title": _first_heading(text, path.stem),
        "verified": verified.group(1) if verified else None,
        "sources": [s.strip() for s in sources.group(1).split(";")] if sources else [],
        "body": body,
    }


def _first_heading(text: str, fallback: str) -> str:
    match = re.search(r"^#\s+(.+)$", text, re.M)
    return match.group(1).strip() if match else fallback


def _strip_heading(text: str) -> str:
    return re.sub(r"\A\s*#\s+.+\n", "", text, count=1).strip()


def _drop_section_list(summary: str) -> str:
    """Remove the "## Sections" block (whatever its title says): the page lists sections itself."""
    blocks = re.split(r"(?m)^(?=## )", summary)
    kept = [b for b in blocks if not any(SECTION_LIST_ITEM_RE.match(line) for line in b.splitlines())]
    return "".join(kept).strip()


TEMPLATE = r"""<title>__TITLE__</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Schibsted+Grotesk:wght@500;700&family=Source+Sans+3:ital,wght@0,400;0,600;1,400&family=JetBrains+Mono:wght@400;500&display=swap">
<style>
/* Layout: a binder. Topic list on the left, one topic at a time on the right;
   key points on top, collapsible sections, project checklist at the end. */
:root {
  --bg: #F2F4F3;
  --surface: #FFFFFF;
  --ink: #18211F;
  --muted: #5B6864;
  --line: #D5DCD9;
  --accent: #1F5C8C;
  --accent-soft: #E3EDF5;
  --stale: #8A5200;
  --stale-soft: #FBEFD9;
  --code-bg: #EAEEEC;
  --f-display: "Schibsted Grotesk", "Helvetica Neue", Arial, sans-serif;
  --f-body: "Source Sans 3", "Segoe UI", system-ui, sans-serif;
  --f-mono: "JetBrains Mono", ui-monospace, Menlo, Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #111716; --surface: #19211F; --ink: #E4EAE8; --muted: #95A39F; --line: #2B3633;
    --accent: #7FB6E3; --accent-soft: #1B2D3B; --stale: #E8B463; --stale-soft: #2E2414;
    --code-bg: #222C2A; color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  --bg: #111716; --surface: #19211F; --ink: #E4EAE8; --muted: #95A39F; --line: #2B3633;
  --accent: #7FB6E3; --accent-soft: #1B2D3B; --stale: #E8B463; --stale-soft: #2E2414;
  --code-bg: #222C2A; color-scheme: dark;
}
* { box-sizing: border-box; }
body {
  background: var(--bg); color: var(--ink); font: 17px/1.6 var(--f-body);
  padding-left: max(16px, env(safe-area-inset-left, 0px));
  padding-right: max(16px, env(safe-area-inset-right, 0px));
  padding-block: 0 48px;
}
body::before { content: ""; position: fixed; inset: 0 0 auto; height: env(safe-area-inset-top, 0px); z-index: 10; background: var(--bg); }
.shell { max-width: 1180px; margin-inline: auto; display: grid; grid-template-columns: 260px minmax(0, 1fr); gap: 40px; }
aside { position: sticky; top: env(safe-area-inset-top, 0px); align-self: start; padding-block: 28px; display: flex; flex-direction: column; gap: 20px; max-height: 100vh; overflow-y: auto; }
.brand { font: 700 20px/1.2 var(--f-display); letter-spacing: -0.01em; }
.brand small { display: block; font: 400 12px/1.4 var(--f-mono); color: var(--muted); letter-spacing: 0.02em; margin-top: 4px; }
.search { width: 100%; font: inherit; font-size: 15px; padding: 9px 12px; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); color: var(--ink); }
.search:focus { outline: 2px solid var(--accent); outline-offset: 1px; }
nav.topics { display: flex; flex-direction: column; gap: 2px; }
nav.topics a { display: grid; grid-template-columns: 1fr auto; gap: 2px 8px; padding: 8px 10px; border-radius: 6px; color: var(--ink); text-decoration: none; }
nav.topics a:hover { background: var(--surface); }
nav.topics a[aria-current="true"] { background: var(--accent-soft); }
nav.topics a[aria-current="true"] .t-name { color: var(--accent); }
.t-name { font: 600 15px/1.3 var(--f-body); }
.t-count { font: 400 12px/1.6 var(--f-mono); color: var(--muted); font-variant-numeric: tabular-nums; }
.t-blurb { grid-column: 1 / -1; font-size: 13px; line-height: 1.4; color: var(--muted); }
select.topic-pick { display: none; }
main { padding-block: 28px; min-width: 0; display: flex; flex-direction: column; gap: 28px; }
.eyebrow { font: 500 12px/1 var(--f-mono); letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
h1 { font: 700 clamp(28px, 4vw, 38px)/1.15 var(--f-display); letter-spacing: -0.015em; margin: 6px 0 0; text-wrap: balance; }
.summary { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 20px 24px; }
.summary h2 { font: 600 13px/1 var(--f-mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); margin: 8px 0 12px; }
.prose { max-width: 70ch; }
.prose p { margin: 0 0 12px; }
.prose ul, .prose ol { margin: 0 0 12px; padding-left: 22px; }
.prose li { margin-bottom: 6px; }
.prose h2 { font: 700 21px/1.3 var(--f-display); margin: 24px 0 10px; text-wrap: balance; }
.prose h3 { font: 600 18px/1.3 var(--f-display); margin: 20px 0 8px; }
.prose code { font: 0.86em var(--f-mono); background: var(--code-bg); padding: 1px 5px; border-radius: 4px; }
.prose pre { background: var(--code-bg); padding: 14px 16px; border-radius: 6px; overflow-x: auto; font: 13.5px/1.55 var(--f-mono); }
.prose pre code { background: none; padding: 0; font-size: inherit; }
.prose blockquote { margin: 12px 0; padding: 4px 0 4px 16px; border-left: 3px solid var(--accent); color: var(--muted); }
.prose a { color: var(--accent); }
.table-wrap { overflow-x: auto; margin: 0 0 14px; }
.prose table { border-collapse: collapse; font-size: 15px; min-width: 100%; }
.prose th, .prose td { text-align: left; vertical-align: top; padding: 8px 10px; border-bottom: 1px solid var(--line); }
.prose th { font: 600 12px/1.4 var(--f-mono); letter-spacing: 0.04em; text-transform: uppercase; color: var(--muted); }
.prose input[type="checkbox"] { accent-color: var(--accent); margin-right: 6px; transform: translateY(1px); }
.prose li:has(> input[type="checkbox"]) { list-style: none; margin-left: -22px; }
.sections { display: flex; flex-direction: column; gap: 10px; }
.sections-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; }
.sections-head h2 { font: 700 22px/1.2 var(--f-display); margin: 0; }
.toggle-all { font: 500 13px var(--f-body); color: var(--accent); background: none; border: 0; cursor: pointer; padding: 4px 0; }
details.sec { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; }
details.sec > summary { list-style: none; cursor: pointer; padding: 14px 18px; display: grid; grid-template-columns: 34px minmax(0, 1fr) auto; gap: 12px; align-items: baseline; }
details.sec > summary::-webkit-details-marker { display: none; }
details.sec > summary:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; border-radius: 8px; }
.sec-num { font: 500 13px var(--f-mono); color: var(--muted); font-variant-numeric: tabular-nums; }
.sec-title { font: 600 17px/1.35 var(--f-display); }
details.sec[open] .sec-title { color: var(--accent); }
.badge { font: 500 11px/1 var(--f-mono); padding: 5px 7px; border-radius: 4px; white-space: nowrap; color: var(--muted); border: 1px solid var(--line); }
.badge.stale { color: var(--stale); background: var(--stale-soft); border-color: transparent; }
.sec-body { padding: 0 18px 18px 64px; }
.sources { font-size: 13px; color: var(--muted); margin-top: 14px; padding-top: 10px; border-top: 1px dashed var(--line); overflow-wrap: anywhere; }
.sources b { font: 500 11px var(--f-mono); letter-spacing: 0.06em; text-transform: uppercase; margin-right: 6px; }
.sources a { color: var(--accent); }
.apply { border-top: 1px solid var(--line); padding-top: 24px; }
.apply > h2 { font: 700 22px/1.2 var(--f-display); margin: 0 0 4px; }
.apply > p.hint { color: var(--muted); font-size: 14px; margin: 0 0 12px; }
.results { display: flex; flex-direction: column; gap: 8px; }
.result { display: block; text-align: left; width: 100%; font: inherit; color: inherit; background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 12px 16px; cursor: pointer; }
.result:hover, .result:focus-visible { border-color: var(--accent); outline: none; }
.result .where { font: 500 12px var(--f-mono); color: var(--muted); }
.result .snip { font-size: 15px; margin-top: 4px; color: var(--muted); }
.result mark { background: var(--accent-soft); color: var(--ink); padding: 0 2px; border-radius: 2px; }
.empty { color: var(--muted); }
footer { color: var(--muted); font-size: 13px; }
@media (max-width: 820px) {
  .shell { grid-template-columns: minmax(0, 1fr); gap: 0; }
  aside { position: static; max-height: none; padding-block: 20px 0; gap: 12px; }
  nav.topics { display: none; }
  select.topic-pick { display: block; width: 100%; font: inherit; font-size: 15px; padding: 9px 12px; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); color: var(--ink); }
  .sec-body { padding: 0 16px 16px; }
  details.sec > summary { grid-template-columns: 28px minmax(0, 1fr); }
  details.sec > summary .badge { grid-column: 2; justify-self: start; }
}
@media (prefers-reduced-motion: no-preference) {
  details.sec[open] .sec-body { animation: reveal 160ms ease-out; }
  @keyframes reveal { from { opacity: 0.4; transform: translateY(-3px); } to { opacity: 1; transform: none; } }
}
</style>

<div class="shell">
  <aside>
    <div class="brand">__TITLE__<small id="built"></small></div>
    <input id="q" class="search" type="search" placeholder="__SEARCH__" aria-label="__SEARCH_ARIA__">
    <select id="pick" class="topic-pick" aria-label="__TOPIC__"></select>
    <nav id="topics" class="topics" aria-label="__TOPICS__"></nav>
  </aside>
  <main id="main"></main>
</div>

<script id="kb-data" type="application/json">__KB_DATA__</script>
<script src="https://cdn.jsdelivr.net/npm/marked@12.0.2/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/dompurify@3.1.6/dist/purify.min.js"></script>
<script>
(function () {
  const DATA = JSON.parse(document.getElementById("kb-data").textContent);
  const L = DATA.labels;
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const norm = (s) => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

  function md(text) {
    if (!window.marked) return "<pre>" + esc(text) + "</pre>";
    const raw = marked.parse(text, { gfm: true });
    const html = window.DOMPurify ? DOMPurify.sanitize(raw) : raw;
    const box = document.createElement("div");
    box.innerHTML = html;
    box.querySelectorAll("a[href^='http']").forEach((a) => { a.target = "_blank"; a.rel = "noopener"; });
    box.querySelectorAll("table").forEach((t) => {
      const w = document.createElement("div"); w.className = "table-wrap";
      t.replaceWith(w); w.appendChild(t);
    });
    return box.innerHTML;
  }

  function ageDays(iso) {
    if (!iso) return null;
    return Math.round((Date.parse(DATA.built) - Date.parse(iso)) / 86400000);
  }

  function sourcesHtml(list) {
    if (!list.length) return "";
    const items = list.map((s) => /^https?:\/\//.test(s)
      ? '<a href="' + esc(s) + '" target="_blank" rel="noopener">' + esc(s.replace(/^https?:\/\//, "")) + "</a>"
      : esc(s));
    return '<div class="sources"><b>' + esc(L.sources) + '</b>' + items.join(" · ") + "</div>";
  }

  // Checklist state: a per-browser convenience, never required.
  function loadChecks() { try { return JSON.parse(localStorage.getItem("kb-checks") || "{}"); } catch (e) { return {}; } }
  function saveChecks(v) { try { localStorage.setItem("kb-checks", JSON.stringify(v)); } catch (e) {} }

  const topics = DATA.topics;
  $("#built").textContent = topics.length + " " + L.topicsBuilt + " " + DATA.built;

  $("#topics").innerHTML = topics.map((t) =>
    '<a href="#' + t.slug + '" data-slug="' + t.slug + '"><span class="t-name">' + esc(t.title) +
    '</span><span class="t-count">' + t.sections.length + '</span><span class="t-blurb">' + esc(t.blurb) + "</span></a>"
  ).join("");
  $("#pick").innerHTML = topics.map((t) => '<option value="' + t.slug + '">' + esc(t.title) + "</option>").join("");
  $("#pick").addEventListener("change", (e) => { location.hash = e.target.value; });

  function renderTopic(slug, openId) {
    const t = topics.find((x) => x.slug === slug) || topics[0];
    if (!t) { $("#main").innerHTML = '<p class="empty">' + esc(L.empty) + '</p>'; return; }
    document.querySelectorAll("#topics a").forEach((a) => a.setAttribute("aria-current", a.dataset.slug === t.slug));
    $("#pick").value = t.slug;

    const secs = t.sections.map((s) => {
      const days = ageDays(s.verified);
      const stale = days !== null && days > DATA.staleDays;
      const badge = s.verified
        ? '<span class="badge' + (stale ? " stale" : "") + '">' + (stale ? L.recheck + " · " + days + " " + L.days : L.verified + " " + s.verified) + "</span>"
        : '<span class="badge stale">' + esc(L.noDate) + '</span>';
      const open = openId === s.id ? " open" : "";
      return '<details class="sec" id="' + t.slug + "--" + s.id + '"' + open + '><summary><span class="sec-num">' + esc(s.id) +
        '</span><span class="sec-title">' + esc(s.title) + "</span>" + badge + '</summary><div class="sec-body prose">' +
        md(s.body) + sourcesHtml(s.sources) + "</div></details>";
    }).join("");

    $("#main").innerHTML =
      '<header><div class="eyebrow">' + t.sections.length + " " + L.sectionsLower + (t.updated ? " · " + L.updated + " " + esc(t.updated) : "") +
      "</div><h1>" + esc(t.title) + "</h1></header>" +
      '<section class="summary"><h2>' + esc(L.keyPoints) + '</h2><div class="prose">' + md(t.summary) + "</div></section>" +
      '<section class="sections"><div class="sections-head"><h2>' + esc(L.sections) + '</h2><button type="button" class="toggle-all" id="toggle">' + esc(L.openAll) + '</button></div>' + secs + "</section>" +
      (t.apply ? '<section class="apply"><h2>' + esc(L.apply) + '</h2><p class="hint">' + esc(L.checksHint) + '</p><div class="prose" id="apply">' + md(t.apply) + "</div></section>" : "") +
      "<footer>" + esc(L.footer.replace("{topic}", t.slug)) + "</footer>";

    const checks = loadChecks();
    document.querySelectorAll("#apply input[type='checkbox']").forEach((box, i) => {
      const key = t.slug + ":" + i;
      box.disabled = false;
      box.checked = !!checks[key];
      box.addEventListener("change", () => { const c = loadChecks(); c[key] = box.checked; saveChecks(c); });
    });

    const toggle = $("#toggle");
    const all = () => [...document.querySelectorAll("details.sec")];
    const sync = () => { toggle.textContent = all().every((d) => d.open) ? L.closeAll : L.openAll; };
    toggle.addEventListener("click", () => { const open = !all().every((d) => d.open); all().forEach((d) => (d.open = open)); sync(); });
    all().forEach((d) => d.addEventListener("toggle", sync));
    sync();

    if (openId) {
      const el = document.getElementById(t.slug + "--" + openId);
      if (el) el.scrollIntoView({ block: "start" });
    } else {
      window.scrollTo(0, 0);
    }
  }

  // Search key points, sections and checklists of every topic.
  const index = [];
  topics.forEach((t) => {
    index.push({ t, id: null, label: L.keyPoints, text: t.summary });
    t.sections.forEach((s) => index.push({ t, id: s.id, label: s.id + " " + s.title, text: s.title + "\n" + s.body }));
    if (t.apply) index.push({ t, id: null, label: L.apply, text: t.apply });
  });

  function snippet(text, q) {
    const plain = text.replace(/[`*#|>\[\]]/g, " ").replace(/\s+/g, " ");
    const i = norm(plain).indexOf(q);
    const start = Math.max(0, i - 60);
    const piece = plain.slice(start, i + q.length + 80);
    const at = i - start;
    return (start ? "…" : "") + esc(piece.slice(0, at)) + "<mark>" + esc(piece.slice(at, at + q.length)) + "</mark>" + esc(piece.slice(at + q.length)) + "…";
  }

  function renderSearch(raw) {
    const q = norm(raw.trim());
    const hits = index.filter((e) => norm(e.text).includes(q)).slice(0, 40);
    $("#main").innerHTML =
      '<header><div class="eyebrow">' + hits.length + (hits.length === 40 ? "+" : "") + " " + esc(L.results) + "</div><h1>“" + esc(raw.trim()) + "”</h1></header>" +
      (hits.length
        ? '<div class="results">' + hits.map((h, i) =>
            '<button type="button" class="result" data-i="' + i + '"><div class="where">' + esc(h.t.title) + " › " + esc(h.label) +
            '</div><div class="snip">' + snippet(h.text, q) + "</div></button>").join("") + "</div>"
        : '<p class="empty">' + esc(L.noResults) + '</p>');
    document.querySelectorAll(".result").forEach((b) => b.addEventListener("click", () => {
      const h = hits[Number(b.dataset.i)];
      $("#q").value = "";
      history.replaceState(null, "", "#" + h.t.slug);
      renderTopic(h.t.slug, h.id);
    }));
  }

  $("#q").addEventListener("input", (e) => {
    if (e.target.value.trim().length >= 2) renderSearch(e.target.value);
    else route();
  });

  function route() {
    const slug = location.hash.slice(1).split("--")[0];
    const sec = location.hash.includes("--") ? location.hash.split("--")[1] : null;
    renderTopic(slug, sec);
  }
  window.addEventListener("hashchange", route);
  route();
})();
</script>
"""
