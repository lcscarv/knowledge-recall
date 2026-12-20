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

PAGE_TITLE = "Knowledge Recall"  # a name, the same in every language
VENDOR_DIR = Path(__file__).parent / "vendor"  # marked and DOMPurify, inlined so the page needs no CDN
STALE_DAYS = 180  # sections verified longer ago than this get a "recheck" badge

LABELS = {
    "en": {
        "title": PAGE_TITLE,
        "search": "Search everything",
        "searchAria": "Search the notes",
        "theme": "Switch light or dark theme",
        "language": "Switch language",
        "topics": "Topics",
        "topicsLower": "topics",
        "builtOn": "Built on",
        "allTopics": "All topics",
        "toRecheck": "to recheck",
        "section": "section",
        "sources": "Sources",
        "empty": "The knowledge base is empty. Ask Claude to save what you are learning.",
        "recheck": "recheck",
        "days": "days",
        "verified": "verified",
        "noDate": "no date",
        "sections": "Sections",
        "sectionsLower": "sections",
        "updated": "updated",
        "keyPoints": "Key points",
        "openAll": "Open all",
        "closeAll": "Close all",
        "apply": "Apply to a project",
        "checksHint": "Checkmarks are kept in this browser only.",
        "footer": 'Ask Claude: "what did I learn about {topic}?" or run the quiz_me prompt.',
        "results": "results",
        "noResults": "Nothing in your notes with this term.",
        "filterByTag": "Filter topics by tag",
        "allTags": "All",
    },
    "pt": {
        "title": PAGE_TITLE,
        "search": "Buscar em tudo",
        "searchAria": "Buscar na base",
        "theme": "Alternar tema claro ou escuro",
        "language": "Mudar idioma",
        "topics": "Assuntos",
        "topicsLower": "assuntos",
        "builtOn": "Gerado em",
        "allTopics": "Todos os assuntos",
        "toRecheck": "a verificar",
        "section": "seção",
        "sources": "Fontes",
        "empty": "A base está vazia. Peça ao Claude para salvar o que você está estudando.",
        "recheck": "verificar",
        "days": "dias",
        "verified": "verificado",
        "noDate": "sem data",
        "sections": "Seções",
        "sectionsLower": "seções",
        "updated": "atualizado",
        "keyPoints": "O essencial",
        "openAll": "Abrir todas",
        "closeAll": "Fechar todas",
        "apply": "Aplicar num projeto",
        "checksHint": "As marcações ficam só neste navegador.",
        "footer": 'Pergunte ao Claude: "o que eu estudei sobre {topic}?" ou rode o prompt quiz_me.',
        "results": "resultados",
        "noResults": "Nada na base com esse termo.",
        "filterByTag": "Filtrar assuntos por tag",
        "allTags": "Todos",
    },
}

# Section metadata lines, in the languages the format has been written in.
VERIFIED_RE = re.compile(r"^(?:Verified on|Verificado em):\s*(\d{4}-\d{2}-\d{2})", re.M)
SOURCES_RE = re.compile(r"^(?:Sources|Fontes):\s*(.+)$", re.M)
META_LINE_RE = re.compile(r"^(?:Verified on|Verificado em|Sources|Fontes):.*\n?", re.M)
SECTION_LIST_ITEM_RE = re.compile(r"^-\s*\d{2}\b")


def _vendor_script(name: str) -> str:
    """A bundled library, safe to inline: a "</script" inside it would end the tag early."""
    code = (VENDOR_DIR / name).read_text(encoding="utf-8")
    return re.sub(r"</(script)", r"<\\/\1", code, flags=re.IGNORECASE)


def build_page(language: str = "en") -> Path:
    """Write the page to <KB_DIR>/.viewer/notes.html and return its path.

    Every label set is embedded; language is the one the page opens in until the reader
    picks another with the page's language button (kept in the browser).
    """
    labels = LABELS[language]
    topics = [t for t in (_load_topic(row) for row in kb.list_topics()) if t]
    data = {
        "built": date.today().isoformat(),
        "staleDays": STALE_DAYS,
        "lang": language,
        "labels": LABELS,
        "tags": _tags_in_use(topics),
        "topics": topics,
    }
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

    html = TEMPLATE
    for key, value in [
        ("__TITLE__", "title"),
        ("__SEARCH_ARIA__", "searchAria"),
        ("__SEARCH__", "search"),
        ("__THEME__", "theme"),
        ("__LANGUAGE__", "language"),
    ]:
        html = html.replace(key, labels[value])
    html = html.replace("__LANG__", language)
    for key, name in [("__MARKED_JS__", "marked.min.js"), ("__PURIFY_JS__", "purify.min.js")]:
        html = html.replace(key, _vendor_script(name))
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


def _tags_in_use(topics: list[dict]) -> list[dict]:
    """The filters the page offers: tags some topic has, in the vocabulary's order.

    A tag missing from the vocabulary (a hand-edited index) still gets a filter, at the end.
    """
    used = {tag for t in topics for tag in t["tags"]}
    known = [t for t in kb.read_tags() if t["tag"] in used]
    extra = sorted(used - {t["tag"] for t in known})
    return known + [{"tag": tag, "description": ""} for tag in extra]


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
        "tags": row["tags"],
        "title": _first_heading(summary, row["topic"]),
        **_split_summary(_drop_section_list(_strip_heading(summary))),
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


def _split_summary(summary: str) -> dict:
    """Split the one-line definition (lead) from the key points, dropping the key points' own heading:
    the page titles that block itself."""
    lead, _, rest = summary.partition("\n## ")
    if not _:  # no heading at all: everything is the lead
        return {"lead": summary.strip(), "summary": ""}
    rest = rest.split("\n", 1)[1] if "\n" in rest else ""
    return {"lead": " ".join(lead.split()), "summary": rest.strip()}


def _drop_section_list(summary: str) -> str:
    """Remove the "## Sections" block (whatever its title says): the page lists sections itself."""
    blocks = re.split(r"(?m)^(?=## )", summary)
    kept = [b for b in blocks if not any(SECTION_LIST_ITEM_RE.match(line) for line in b.splitlines())]
    return "".join(kept).strip()


TEMPLATE = r"""<!DOCTYPE html>
<html lang="__LANG__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="claude:search" content="Knowledge Recall, a personal study notebook: every topic the owner studied, as a grid of topic cards, and for each topic its key points, collapsible detailed sections with sources and freshness badges, and a project checklist with checkboxes. Light notebook look with a sky-blue band and a light/dark switch; searchable. Also known as a knowledge base, study notes or wiki.">
<script>try{var t=localStorage.getItem("kb-theme");if(t)document.documentElement.dataset.theme=t}catch(e){}</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Outfit:wght@500;600&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400&display=swap">
<style>
:root{color-scheme:light dark;
  --bg:light-dark(#ffffff,#0b1726);--ink:light-dark(#10223a,#e6edf6);--muted:light-dark(#506179,#9db0c6);
  --line:light-dark(#dde6ef,#1d3049);--card:light-dark(#f4f8fb,#0f2034);--sky:light-dark(#4fb3e8,#123b5f);
  --on-sky:light-dark(#0b1a2e,#eaf4fc);--accent:light-dark(#d95e06,#ff8a33);--code:light-dark(#eaf1f7,#14283f);--link:light-dark(#0b6aa6,#7cc7f2)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
html{scroll-padding-top:80px}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 Inter,system-ui,sans-serif;overflow-x:clip}
h1,h2,h3,h4{font-family:Outfit,Inter,sans-serif;font-weight:600;line-height:1.15;margin:0}
a{color:var(--link)}
button{font:inherit;color:inherit}
.pad{padding-left:max(5vw,16px);padding-right:max(5vw,16px)}
.wrap{max-width:1240px;margin:0 auto}

.bar{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line)}
.bar .wrap{display:flex;align-items:center;gap:12px;height:64px}
.brand{font:600 19px Outfit,sans-serif;color:var(--ink);text-decoration:none;white-space:nowrap}
.search{flex:1;max-width:420px;margin-left:auto;height:44px;padding:0 14px;font:16px Inter,sans-serif;color:var(--ink);
  background:var(--card);border:1px solid var(--line);border-radius:10px}
.search:focus,.theme:focus-visible,summary:focus-visible,.card:focus-visible,.toc a:focus-visible{outline:3px solid var(--sky);outline-offset:2px}
.theme{flex:none;width:44px;height:44px;border:1px solid var(--line);border-radius:10px;background:var(--card);cursor:pointer;display:grid;place-items:center}
.theme svg{width:20px;height:20px;fill:var(--ink)}
.lang{font:600 13px Inter,system-ui,sans-serif;letter-spacing:.04em;color:var(--ink)}
@media(max-width:520px){html{scroll-padding-top:136px}.bar .wrap{flex-wrap:wrap;height:auto;padding:10px 0;row-gap:10px}.lang{margin-left:auto}.search{order:3;flex-basis:100%;max-width:none;margin-left:0}}

.band{background:var(--sky);color:var(--on-sky);padding-top:clamp(32px,5vw,64px);padding-bottom:clamp(32px,5vw,64px)}
.band h1{font-size:clamp(34px,5vw,52px);line-height:1.05}
.band p{margin:12px 0 0;max-width:62ch;font-size:18px}
.band code{font:16px "JetBrains Mono",ui-monospace,monospace;background:rgba(255,255,255,.35);padding:1px 6px;border-radius:5px}
.band .back{color:inherit;font-weight:500;text-decoration:none;display:inline-block;margin-bottom:14px;opacity:.85}
.stats{display:flex;flex-wrap:wrap;gap:12px 40px;margin-top:28px}
@media(min-width:800px){.hero{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:end;gap:40px}.hero .stats{margin-top:0}}
.stats b{font-size:clamp(30px,5vw,60px)!important}
.stats b{display:block;font:600 clamp(30px,4vw,44px)/1 Outfit,sans-serif}
.stats span{font-size:15px}
.stats .warn b{color:light-dark(#7a2e00,#ffb27a)}

.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,280px),1fr));gap:16px;padding-top:32px;padding-bottom:48px}
.card{display:flex;flex-direction:column;gap:8px;padding:20px;border:1px solid var(--line);border-radius:14px;background:var(--card);
  color:var(--ink);text-decoration:none;transition:border-color .15s,transform .15s}
.card:hover{border-color:var(--sky);transform:translateY(-2px)}
.card h2{font-size:21px}
.card p{margin:0;color:var(--muted);font-size:15px;flex:1}
.card small{font-size:13px;color:var(--muted)}
.card small em{font-style:normal;color:var(--accent);font-weight:600}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{font:500 12px/1 Inter,system-ui,sans-serif;padding:5px 8px;border-radius:999px;background:var(--code);color:var(--muted)}
.filters{display:flex;flex-wrap:wrap;gap:8px;padding-top:24px}
.filter{min-height:40px;padding:0 14px;border:1px solid var(--line);border-radius:999px;background:var(--card);cursor:pointer;font-weight:500;font-size:14px}
.filter:hover{border-color:var(--sky)}
.filter[aria-pressed=true]{background:var(--ink);border-color:var(--ink);color:var(--bg)}
.filter:focus-visible{outline:3px solid var(--sky);outline-offset:2px}
.filters+.grid{padding-top:20px}
@media(max-width:520px){.filters{flex-wrap:nowrap;overflow-x:auto;padding-bottom:4px;scrollbar-width:thin}.filter{flex:none}}

.layout{display:grid;grid-template-columns:minmax(0,1fr);gap:40px;padding-top:36px;padding-bottom:56px}
@media(min-width:1000px){.layout{grid-template-columns:minmax(0,780px) 240px;justify-content:space-between}}
.toc{display:none}
@media(min-width:1000px){.toc{display:block;position:sticky;top:88px;align-self:start;font-size:14px}
  .toc b{display:block;font:600 15px Outfit,sans-serif;margin-bottom:8px}
  .toc a{display:block;padding:5px 0;color:var(--muted);text-decoration:none}.toc a:hover{color:var(--ink)}}
section+section{margin-top:44px}
section>h2{font-size:26px;margin-bottom:14px}
.points{border-left:4px solid var(--sky);padding:4px 0 4px 20px}
.points ul{margin:0;padding-left:20px}.points li{margin:6px 0}
.head{display:flex;justify-content:space-between;align-items:baseline;gap:12px}
.link{background:none;border:0;color:var(--link);cursor:pointer;padding:10px 0;font-weight:500}

details{border-bottom:1px solid var(--line)}
details:first-of-type{border-top:1px solid var(--line)}
summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:2.2em minmax(0,1fr) auto;gap:4px 12px;align-items:baseline;padding:16px 4px;min-height:44px}
summary::-webkit-details-marker{display:none}
summary .n{color:var(--muted);font-variant-numeric:tabular-nums}
summary .t{font:600 18px/1.3 Outfit,sans-serif}
summary .b{font-size:13px;color:var(--muted);white-space:nowrap}
summary .b.old{color:var(--accent);font-weight:600}
@media(max-width:600px){summary{grid-template-columns:2.2em minmax(0,1fr)}summary .b{grid-column:2}}
.body{padding:0 4px 24px calc(2.2em + 16px)}
@media(max-width:600px){.body{padding-left:4px}}
.src{margin-top:16px;font-size:14px;color:var(--muted);overflow-wrap:anywhere}

.prose h2{font-size:20px;margin:22px 0 8px}.prose h3{font-size:17px;margin:18px 0 6px}
.prose p{margin:10px 0}.prose ul,.prose ol{padding-left:22px}.prose li{margin:4px 0}
.prose code{font:14px "JetBrains Mono",ui-monospace,monospace;background:var(--code);padding:1px 5px;border-radius:5px;overflow-wrap:anywhere}
.prose pre{background:var(--code);padding:14px;border-radius:10px;overflow-x:auto}.prose pre code{padding:0;background:none;overflow-wrap:normal}
.tw{overflow-x:auto}.prose table{border-collapse:collapse;font-size:15px}.prose th,.prose td{border-bottom:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}
.prose blockquote{margin:12px 0;padding-left:14px;border-left:3px solid var(--line);color:var(--muted)}
#apply li:has(input){list-style:none;margin-left:-22px}
#apply input{width:18px;height:18px;margin:0 10px 0 0;vertical-align:-3px;accent-color:var(--sky)}
.hint{color:var(--muted);font-size:14px;margin:-6px 0 12px}
footer{border-top:1px solid var(--line);color:var(--muted);font-size:14px;padding-top:20px;padding-bottom:40px}

.results{display:grid;gap:12px;padding-top:28px;padding-bottom:48px;max-width:860px}
.result{text-align:left;padding:16px 18px;border:1px solid var(--line);border-radius:12px;background:var(--card);cursor:pointer}
.result .w{font-size:14px;color:var(--muted);margin-bottom:4px}
mark{background:light-dark(#ffe2c9,#5a2c08);color:inherit;border-radius:3px;padding:0 2px}
.empty{color:var(--muted);padding:40px 0}
@media(prefers-reduced-motion:reduce){.card{transition:none}.card:hover{transform:none}}
</style>
</head>
<body>
<header class="bar pad"><div class="wrap">
  <a class="brand" href="#">__TITLE__</a>
  <input id="q" class="search" type="search" placeholder="__SEARCH__" aria-label="__SEARCH_ARIA__">
  <button id="lang" class="theme lang" type="button" aria-label="__LANGUAGE__"></button>
  <button id="theme" class="theme" type="button" aria-label="__THEME__"></button>
</div></header>
<main id="main"></main>

<script id="kb-data" type="application/json">__KB_DATA__</script>
<script>__MARKED_JS__</script>
<script>__PURIFY_JS__</script>
<script>
{
  const DATA = JSON.parse(document.getElementById("kb-data").textContent);
  const topics = DATA.topics;
  const $ = (s) => document.querySelector(s), main = $("#main");
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const norm = (s) => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

  // Theme: follows the system until the user picks one; the choice is kept in this browser.
  const SUN = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="5"/><path d="M11 1h2v4h-2zM11 19h2v4h-2zM1 11h4v2H1zM19 11h4v2h-4zM4.2 5.6l1.4-1.4 2.8 2.8-1.4 1.4zM15.6 17l1.4-1.4 2.8 2.8-1.4 1.4zM4.2 18.4l2.8-2.8 1.4 1.4-2.8 2.8zM15.6 7l2.8-2.8 1.4 1.4-2.8 2.8z"/></svg>';
  const MOON = '<svg viewBox="0 0 24 24"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/></svg>';
  const isDark = () => (document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
  const paintTheme = () => { $("#theme").innerHTML = isDark() ? SUN : MOON; };
  $("#theme").addEventListener("click", () => {
    const next = isDark() ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("kb-theme", next); } catch (e) {}
    paintTheme();
  });
  paintTheme();

  // Labels: the reader's choice, else the language the page was built in; the notes keep their own language.
  const LANGS = Object.keys(DATA.labels);
  let lang = (() => { try { const s = localStorage.getItem("kb-lang"); if (Object.hasOwn(DATA.labels, s)) return s; } catch (e) {} return Object.hasOwn(DATA.labels, DATA.lang) ? DATA.lang : "en"; })();
  let L = DATA.labels[lang];
  function paintChrome() {
    document.documentElement.lang = lang;
    $("#q").placeholder = L.search;
    $("#q").setAttribute("aria-label", L.searchAria);
    $("#theme").setAttribute("aria-label", L.theme);
    $("#lang").textContent = lang.toUpperCase();
    $("#lang").setAttribute("aria-label", L.language);
  }
  $("#lang").addEventListener("click", () => {
    lang = LANGS[(LANGS.indexOf(lang) + 1) % LANGS.length];
    L = DATA.labels[lang];
    try { localStorage.setItem("kb-lang", lang); } catch (e) {}
    paintChrome();
    // Redraw the current view in place: keep open sections and the scroll position.
    const open = [...document.querySelectorAll("details[open]")].map((d) => d.id), y = window.scrollY;
    const q = $("#q").value;
    q.trim().length >= 2 ? search(q) : route();
    open.forEach((id) => { const d = document.getElementById(id); if (d) d.open = true; });
    window.scrollTo(0, y);
  });
  paintChrome();

  function md(text) {
    if (!text) return "";
    if (!window.marked) return "<pre>" + esc(text) + "</pre>";
    const raw = marked.parse(text, { gfm: true });
    const box = document.createElement("div");
    box.innerHTML = window.DOMPurify ? DOMPurify.sanitize(raw) : esc(raw);
    box.querySelectorAll("a[href^='http']").forEach((a) => { a.target = "_blank"; a.rel = "noopener"; });
    box.querySelectorAll("table").forEach((t) => { const w = document.createElement("div"); w.className = "tw"; t.replaceWith(w); w.appendChild(t); });
    return box.innerHTML;
  }

  // One line of markdown (code, emphasis, links) without wrapping paragraphs.
  const inline = (text) => window.marked && window.DOMPurify ? DOMPurify.sanitize(marked.parseInline(text)) : esc(text);

  const age = (iso) => iso ? Math.round((Date.parse(DATA.built) - Date.parse(iso)) / 86400000) : null;
  const isOld = (s) => !s.verified || age(s.verified) > DATA.staleDays;
  const oldCount = (t) => t.sections.filter(isOld).length;
  const plural = (n, one, many) => n + " " + (n === 1 ? one : many);

  function sources(list) {
    if (!list.length) return "";
    return '<div class="src"><b>' + esc(L.sources) + ":</b> " + list.map((s) => /^https?:\/\//.test(s)
      ? '<a href="' + esc(s) + '" target="_blank" rel="noopener">' + esc(s.replace(/^https?:\/\//, "")) + "</a>" : esc(s)).join(" · ") + "</div>";
  }

  function home(tag) {
    if (!DATA.tags.some((x) => x.tag === tag)) tag = "";  // an old or mistyped link shows every topic
    const shown = tag ? topics.filter((t) => t.tags.includes(tag)) : topics;
    const filters = DATA.tags.length ? '<div class="pad"><div class="wrap filters" role="group" aria-label="' + esc(L.filterByTag) + '">' +
      [{ tag: "", description: "" }, ...DATA.tags].map((x) => '<button type="button" class="filter" data-tag="' + esc(x.tag) + '" aria-pressed="' +
        (x.tag === (tag || "")) + '"' + (x.description ? ' title="' + esc(x.description) + '"' : "") + ">" + esc(x.tag || L.allTags) + "</button>").join("") +
      "</div></div>" : "";
    const secs = topics.reduce((n, t) => n + t.sections.length, 0);
    const old = topics.reduce((n, t) => n + oldCount(t), 0);
    document.title = L.title;
    if (!topics.length) { main.innerHTML = '<div class="band pad"><div class="wrap"><h1>' + esc(L.title) + '</h1><p>' + esc(L.empty) + "</p></div></div>"; return; }
    main.innerHTML =
      '<div class="band pad"><div class="wrap hero"><div><h1>' + esc(L.title) + "</h1><p>" + esc(L.builtOn) + " " + esc(DATA.built) + "</p></div>" +
      '<div class="stats"><div><b>' + topics.length + "</b><span>" + esc(L.topicsLower) + "</span></div>" +
      "<div><b>" + secs + "</b><span>" + esc(L.sectionsLower) + "</span></div>" +
      (old ? '<div class="warn"><b>' + old + "</b><span>" + esc(L.toRecheck) + "</span></div>" : "") + "</div></div></div>" +
      filters + '<div class="pad"><nav class="wrap grid" aria-label="' + esc(L.topics) + '">' + shown.map((t) => {
        const o = oldCount(t);
        return '<a class="card" href="#' + esc(t.slug) + '"><h2>' + esc(t.title) + "</h2><p>" + esc(t.blurb) + "</p><small>" +
          plural(t.sections.length, L.section, L.sectionsLower) + (t.updated ? " · " + esc(L.updated) + " " + esc(t.updated) : "") +
          (o ? " · <em>" + o + " " + esc(L.toRecheck) + "</em>" : "") + "</small>" +
          (t.tags.length ? '<span class="chips">' + t.tags.map((x) => '<span class="chip">' + esc(x) + "</span>").join("") + "</span>" : "") + "</a>";
      }).join("") + "</nav></div>";
    window.scrollTo(0, 0);
    const row = $(".filters"), active = $(".filter[aria-pressed=true]");
    if (row && active) row.scrollLeft = active.offsetLeft - row.offsetLeft - 16;  // phones scroll the row: show the active one
    // The filter lives in the address (#tag:aws): going back from a topic, or opening a shared link, keeps it.
    document.querySelectorAll(".filter").forEach((b) => b.addEventListener("click", () => {
      const next = b.dataset.tag && b.dataset.tag !== tag ? "tag:" + b.dataset.tag : "";
      history.replaceState(null, "", next ? "#" + next : location.pathname + location.search);
      route(true);
    }));
  }

  function topic(t, openId) {
    document.title = t.title + " · " + L.title;
    const secs = t.sections.map((s) => {
      const d = age(s.verified), old = isOld(s);
      const badge = !s.verified ? L.noDate : old ? L.recheck + " · " + d + " " + L.days : L.verified + " " + s.verified;
      return '<details id="' + esc(t.slug + "--" + s.id) + '"' + (openId === s.id ? " open" : "") + '><summary><span class="n">' + esc(s.id) +
        '</span><span class="t">' + esc(s.title) + '</span><span class="b' + (old ? " old" : "") + '">' + esc(badge) + "</span></summary>" +
        '<div class="body prose">' + md(s.body) + sources(s.sources) + "</div></details>";
    }).join("");
    main.innerHTML =
      '<div class="band pad"><div class="wrap"><a class="back" href="#">← ' + esc(L.allTopics) + "</a><h1>" + esc(t.title) + "</h1>" +
      (t.lead ? "<p>" + inline(t.lead) + "</p>" : "") + "</div></div>" +
      '<div class="pad"><div class="wrap layout"><article>' +
      (t.summary ? '<section id="points"><h2>' + esc(L.keyPoints) + '</h2><div class="points prose">' + md(t.summary) + "</div></section>" : "") +
      (secs ? '<section><div class="head"><h2>' + esc(L.sections) + '</h2><button type="button" class="link" id="all">' + esc(L.openAll) + "</button></div>" + secs + "</section>" : "") +
      (t.apply ? '<section id="apply-sec"><h2>' + esc(L.apply) + '</h2><p class="hint">' + esc(L.checksHint) + '</p><div class="prose" id="apply">' + md(t.apply) + "</div></section>" : "") +
      '</article><nav class="toc" aria-label="' + esc(L.sections) + '"><b>' + esc(L.sections) + "</b>" +
      t.sections.map((s) => '<a href="#' + esc(t.slug + "--" + s.id) + '">' + esc(s.id + " " + s.title) + "</a>").join("") +
      (t.apply ? '<a href="#' + esc(t.slug) + '--apply">' + esc(L.apply) + "</a>" : "") + "</nav></div></div>" +
      '<footer class="pad"><div class="wrap">' + esc(L.footer.replace("{topic}", t.slug)) + "</div></footer>";

    const store = () => { try { return JSON.parse(localStorage.getItem("kb-checks") || "{}"); } catch (e) { return {}; } };
    const checks = store();
    document.querySelectorAll("#apply input[type=checkbox]").forEach((box, i) => {
      const key = t.slug + ":" + i;
      box.disabled = false; box.checked = !!checks[key];
      box.addEventListener("change", () => { const c = store(); c[key] = box.checked; try { localStorage.setItem("kb-checks", JSON.stringify(c)); } catch (e) {} });
    });

    const all = $("#all"), list = () => [...document.querySelectorAll("details")];
    if (all) {
      const sync = () => { all.textContent = list().every((d) => d.open) ? L.closeAll : L.openAll; };
      all.addEventListener("click", () => { const open = !list().every((d) => d.open); list().forEach((d) => (d.open = open)); sync(); });
      list().forEach((d) => d.addEventListener("toggle", sync));
      sync();
    }
    const target = openId === "apply" ? $("#apply-sec") : openId ? document.getElementById(t.slug + "--" + openId) : null;
    target ? target.scrollIntoView({ block: "start" }) : window.scrollTo(0, 0);
  }

  // Search key points, sections and checklists of every topic.
  const index = [];
  topics.forEach((t) => {
    index.push({ t, id: null, label: () => L.keyPoints, text: (t.lead || "") + "\n" + t.summary });
    t.sections.forEach((s) => index.push({ t, id: s.id, label: () => s.id + " " + s.title, text: s.title + "\n" + s.body }));
    if (t.apply) index.push({ t, id: "apply", label: () => L.apply, text: t.apply });
  });
  function snippet(text, q) {
    const plain = text.replace(/[`*#|>\[\]]/g, " ").replace(/\s+/g, " ");
    const i = Math.max(0, norm(plain).indexOf(q)), start = Math.max(0, i - 60), at = i - start;
    const piece = plain.slice(start, i + q.length + 90);
    return (start ? "…" : "") + esc(piece.slice(0, at)) + "<mark>" + esc(piece.slice(at, at + q.length)) + "</mark>" + esc(piece.slice(at + q.length)) + "…";
  }
  function search(raw) {
    const q = norm(raw.trim());
    const hits = index.filter((e) => norm(e.text).includes(q)).slice(0, 40);
    main.innerHTML = '<div class="band pad"><div class="wrap"><a class="back" href="#">← ' + esc(L.allTopics) + "</a><h1>“" + esc(raw.trim()) + "”</h1><p>" +
      hits.length + (hits.length === 40 ? "+" : "") + " " + esc(L.results) + "</p></div></div>" +
      '<div class="pad"><div class="wrap">' + (hits.length ? '<div class="results">' + hits.map((h, i) =>
        '<button type="button" class="result" data-i="' + i + '"><div class="w">' + esc(h.t.title) + " › " + esc(h.label()) + "</div><div>" + snippet(h.text, q) + "</div></button>").join("") + "</div>"
        : '<p class="empty">' + esc(L.noResults) + "</p>") + "</div></div>";
    document.querySelectorAll(".result").forEach((b) => b.addEventListener("click", () => {
      const h = hits[Number(b.dataset.i)];
      $("#q").value = "";
      location.hash = h.t.slug + (h.id ? "--" + h.id : "");
    }));
  }
  $("#q").addEventListener("input", (e) => { e.target.value.trim().length >= 2 ? search(e.target.value) : route(); });

  // keepScroll: a filter click redraws the grid without jumping to the top.
  function route(keepScroll) {
    const y = window.scrollY, hash = decodeURIComponent(location.hash.slice(1));
    if (hash.startsWith("tag:")) {  // ":" cannot appear in a topic slug
      home(hash.slice(4));
    } else {
      const [slug, part] = hash.split("--");
      const t = topics.find((x) => x.slug === slug);
      t ? topic(t, part || null) : home();
    }
    if (keepScroll === true) window.scrollTo(0, y);
  }
  window.addEventListener("hashchange", route);
  route();
}
</script>
</body>
</html>
"""
