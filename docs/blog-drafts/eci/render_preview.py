"""Render the Jekyll post as a standalone page that mimics evalevalai.com's post layout.

Handles only what this post uses: front matter, ## and ### headings (kramdown-style ids),
paragraphs with links, bold, italics and one kind of footnote, raw HTML blocks (passed
through), and the {% raw %} Liquid tags. Site styles are restated from _includes/head.html
and _layouts/post.html of the site repository; no script or stylesheet is loaded from it.

Usage: python3 -I md2preview.py <post.md> <out.html>
"""
import datetime as dt
import html
import re
import sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
text = src.read_text()
m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
fm_txt, body = m.group(1), text[m.end():]


def fm_value(key):
    mm = re.search(rf"^{key}:\s*\"?(.*?)\"?\s*(?:#.*)?$", fm_txt, re.M)
    return mm.group(1).strip() if mm else ""


title = fm_value("title")
date = dt.date.fromisoformat(fm_value("date"))
description = fm_value("description")
image = fm_value("image")
wide = fm_value("wide").lower() == "true"
authors = re.findall(r"-\s*name:\s*\"([^\"]+)\"", fm_txt)
tags = re.findall(r"^\s+-\s*\"([^\"]+)\"\s*$", fm_txt, re.M)

body = body.replace("{% raw %}", "").replace("{% endraw %}", "")

# footnotes
foot_defs = {}
for mm in re.finditer(r"^\[\^([\w-]+)\]:\s*(.+)$", body, re.M):
    foot_defs[mm.group(1)] = mm.group(2)
body = re.sub(r"^\[\^([\w-]+)\]:\s*(.+)$\n?", "", body, flags=re.M)
foot_order = []


def smart(s):
    s = re.sub(r"(^|[\s(\[])\"", lambda k: k.group(1) + "\u201c", s)
    s = s.replace("\"", "\u201d")
    s = re.sub(r"(\w)'(\w)", "\\1\u2019\\2", s)
    s = re.sub(r"(\w)'", "\\1\u2019", s)
    s = re.sub(r"(^|[\s(\[])'", lambda k: k.group(1) + "\u2018", s)
    s = s.replace("'", "\u2019")
    return s


def inline(s):
    # protect links, footnote refs; escape the rest
    parts = []
    pos = 0
    for mm in re.finditer(r"\[\^([\w-]+)\]|\[([^\]]+)\]\(([^)\s]+)\)", s):
        parts.append(("t", s[pos:mm.start()]))
        if mm.group(1):
            parts.append(("fn", mm.group(1)))
        else:
            parts.append(("a", mm.group(2), mm.group(3)))
        pos = mm.end()
    parts.append(("t", s[pos:]))
    outp = []
    for p in parts:
        if p[0] == "t":
            outp.append(fmt(p[1]))
        elif p[0] == "a":
            outp.append(f'<a href="{html.escape(p[2], quote=True)}">{fmt(p[1])}</a>')
        else:
            fid = p[1]
            if fid not in foot_order:
                foot_order.append(fid)
            n = foot_order.index(fid) + 1
            outp.append(f'<sup id="fnref:{fid}" role="doc-noteref"><a href="#fn:{fid}" class="footnote" rel="footnote">{n}</a></sup>')
    return "".join(outp)


def fmt(t):
    t = smart(html.escape(t, quote=False))
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", t)
    return t


def kid(h):
    s = h.lower()
    s = re.sub(r"[^a-z0-9 \-]", "", s)
    s = s.replace(" ", "-")
    if not re.match(r"[a-z]", s):
        s = "section-" + s
    return s


blocks = re.split(r"\n\s*\n", body.strip())
html_out = []
for b in blocks:
    bs = b.strip()
    if not bs:
        continue
    if bs.startswith("<"):
        html_out.append(bs)
    elif bs.startswith("### "):
        h = bs[4:].strip()
        html_out.append(f'<h3 id="{kid(h)}">{inline(h)}</h3>')
    elif bs.startswith("## "):
        h = bs[3:].strip()
        html_out.append(f'<h2 id="{kid(h)}">{inline(h)}</h2>')
    elif all(line.lstrip().startswith("- ") for line in bs.splitlines()):
        items = "".join(f"<li>{inline(line.lstrip()[2:].strip())}</li>" for line in bs.splitlines())
        html_out.append(f"<ul>{items}</ul>")
    else:
        html_out.append(f"<p>{inline(' '.join(bs.splitlines()))}</p>")

if foot_order:
    items = "".join(
        f'<li id="fn:{fid}" role="doc-endnote"><p>{inline(foot_defs[fid])} <a href="#fnref:{fid}" class="reversefootnote" role="doc-backlink">&#8617;</a></p></li>'
        for fid in foot_order)
    fn_html = f'<div class="footnotes" role="doc-endnotes"><ol>{items}</ol></div>'
    # kramdown puts footnotes at the end; the site layout then moves citation blocks after them
    idx = next(i for i, h in enumerate(html_out) if h.startswith('<div class="citation-block">'))
    html_out.insert(idx, fn_html)

content = "\n\n".join(html_out)
authors_html = "".join(
    (f'<span>{" and " if i == len(authors) - 1 and len(authors) == 2 else ", "}</span>' if i else "") + f'<span style="color: var(--fg);">{html.escape(a)}</span>'
    for i, a in enumerate(authors))
tags_html = "".join(f'<span class="post-tag">{html.escape(t)}</span>' for t in tags)
date_str = date.strftime("%B ") + str(date.day) + date.strftime(", %Y")
banner_html = (
    f'<div class="banner-placeholder">Banner image not made yet (front matter: {html.escape(image)})</div>\n'
    if image
    else ""
)

aside_w_lg = "15rem" if wide else "18rem"
aside_w_xl = "16rem" if wide else "20rem"
col_gap_lg = "2rem" if wide else "3rem"
PAGE = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{html.escape(title)} | EvalEval Coalition</title>
<meta name="description" content="{html.escape(description, quote=True)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=Inter:wght@300;400;600;700&display=swap">
<script>
(function () {{
  try {{
    var saved = localStorage.getItem('theme');
    var dark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    if (saved === 'dark' || (!saved && dark)) document.documentElement.setAttribute('data-theme', 'dark');
  }} catch (e) {{}}
}})();
</script>
<style>
/* Design tokens and post styles restated from the site's _includes/head.html and _layouts/post.html */
:root {{ --bg: #ffffff; --bg-warm: #faf9f6; --bg-subtle: #f5f4f1; --bg-surface: #eeece8; --fg: #1a1916; --fg-muted: #5c5a55; --fg-subtle: #9c9a95;
  --border: #e8e6e1; --border-strong: #c8c6c0; --accent: #5bacd1; --accent-hover: #4a9bb8; --accent-fg: #ffffff; --nav-bg: rgba(255,255,254,0.95);
  --shadow-card: 0 1px 2px rgba(0,0,0,0.04), 0 4px 16px rgba(0,0,0,0.07); }}
[data-theme="dark"] {{ --bg: #111110; --bg-warm: #141412; --bg-subtle: #1a1916; --bg-surface: #252420; --fg: #f0ede8; --fg-muted: #a09d97; --fg-subtle: #5c5a55;
  --border: #2e2c28; --border-strong: #484540; --accent: #7dc3e0; --accent-hover: #9dd3ec; --accent-fg: #111110; --nav-bg: rgba(17,17,16,0.96);
  --shadow-card: 0 1px 2px rgba(0,0,0,0.3), 0 4px 16px rgba(0,0,0,0.5); }}
*, *::before, *::after {{ box-sizing: border-box; }}
html {{ scroll-padding-top: calc(4rem + 6px); scroll-behavior: smooth; color-scheme: light; }}
[data-theme="dark"] {{ color-scheme: dark; }}
body {{ margin: 0; font-family: 'Inter', sans-serif; background-color: var(--bg); color: var(--fg); overflow-x: hidden; -webkit-font-smoothing: antialiased; }}
img, svg {{ display: block; max-width: 100%; }}
h1, h2, h3, h4 {{ color: var(--fg); margin: 0; }}
a {{ color: inherit; }}
.mono {{ font-family: 'IBM Plex Mono', monospace; }}
/* header */
.site-header {{ position: fixed; top: 0; left: 0; right: 0; z-index: 50; background-color: var(--nav-bg); border-bottom: 1px solid var(--border); backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px); }}
.site-header .inner {{ max-width: 80rem; margin: 0 auto; padding: 0 2rem; height: 4rem; display: flex; align-items: center; justify-content: space-between; }}
.brand {{ display: flex; align-items: center; gap: .625rem; text-decoration: none; font-weight: 600; font-size: 1rem; color: var(--fg); }}
.brand-mark {{ width: 1.75rem; height: 1.75rem; border-radius: .375rem; background: var(--fg); color: var(--bg); display: grid; place-items: center; font-family: 'IBM Plex Mono', monospace; font-size: .7rem; font-weight: 500; }}
.nav {{ display: flex; align-items: center; gap: 1.75rem; font-size: .875rem; font-weight: 500; }}
.nav a {{ text-decoration: none; color: var(--fg); position: relative; }}
.nav a::after {{ content: ''; position: absolute; width: 0; height: 1.5px; bottom: -3px; left: 0; background-color: var(--accent); transition: width .3s ease; }}
.nav a:hover::after, .nav a.active::after {{ width: 100%; }}
.nav a:hover {{ color: var(--accent); }}
.theme-toggle {{ width: 36px; height: 36px; border-radius: 50%; border: 1.5px solid var(--border); background: var(--bg); color: var(--fg-muted); cursor: pointer; display: flex; align-items: center; justify-content: center; }}
.theme-toggle:hover {{ border-color: var(--accent); color: var(--accent); }}
.theme-toggle svg {{ width: 16px; height: 16px; }}
.theme-toggle .icon-sun {{ display: none; }}
[data-theme="dark"] .theme-toggle .icon-moon {{ display: none; }}
[data-theme="dark"] .theme-toggle .icon-sun {{ display: block; }}
@media (max-width: 767px) {{ .nav a {{ display: none; }} .site-header .inner {{ padding: 0 1rem; }} }}
/* article (py-20 px-8, max-w-7xl) */
article.post {{ padding: 5rem 2rem; background-color: var(--bg); }}
.wrap {{ max-width: 80rem; margin: 0 auto; }}
.post-header {{ margin-bottom: 3rem; }}
.back {{ display: inline-block; margin-bottom: 1.5rem; font-family: 'IBM Plex Mono', monospace; font-size: .75rem; letter-spacing: .1em; text-transform: uppercase; color: var(--fg-subtle); text-decoration: none; }}
.back:hover {{ color: var(--fg); }}
.banner-placeholder {{ margin-bottom: 2rem; height: 9rem; border: 1px dashed var(--border-strong); border-radius: 2px; display: grid; place-items: center; color: var(--fg-subtle); font-family: 'IBM Plex Mono', monospace; font-size: .75rem; letter-spacing: .05em; text-align: center; padding: 0 1rem; }}
.post-title {{ font-size: 1.875rem; line-height: 1.25; font-weight: 700; margin-bottom: 1.5rem; color: var(--fg); }}
@media (min-width: 768px) {{ .post-title {{ font-size: 2.25rem; }} }}
@media (min-width: 1024px) {{ .post-title {{ font-size: 3rem; }} }}
.post-meta {{ display: flex; flex-direction: column; align-items: flex-start; gap: .35rem; font-size: .875rem; color: var(--fg-muted); margin-bottom: 1.25rem; }}
.post-authors-line {{ color: var(--fg); }}
.post-tags {{ display: flex; flex-wrap: wrap; gap: .5rem; margin-bottom: 2rem; }}
.post-tag {{ display: inline-flex; align-items: center; background-color: var(--bg-surface); color: var(--fg-muted); padding: .25rem .75rem; border-radius: 9999px; font-size: .75rem; font-weight: 500; letter-spacing: .025em; }}
.post-tag:hover {{ background-color: var(--accent); color: var(--accent-fg); }}
.columns {{ display: flex; flex-direction: column; gap: 3rem; }}
.main-col {{ flex: 1; min-width: 0; order: 2; }}
aside.sidebar {{ width: 100%; order: 1; display: flex; flex-direction: column; gap: 1.5rem; }}
@media (min-width: 1024px) {{
  .columns {{ flex-direction: row; gap: {col_gap_lg}; }}
  .main-col {{ order: 1; }}
  aside.sidebar {{ order: 2; width: {aside_w_lg}; position: sticky; top: 6rem; align-self: flex-start; }}
}}
@media (min-width: 1280px) {{ aside.sidebar {{ width: {aside_w_xl}; }} }}
.sidebar-card {{ padding: 1.25rem; border: 1px solid var(--border); background-color: var(--bg-subtle); }}
.sidebar-card h3 {{ font-family: 'IBM Plex Mono', monospace; font-size: .75rem; font-weight: 600; letter-spacing: .1em; text-transform: uppercase; color: var(--fg-subtle); margin-bottom: 1rem; }}
#toc a {{ display: block; padding: 3px 8px; font-size: .8rem; line-height: 1.4; border-left: 2px solid transparent; color: var(--fg-subtle); text-decoration: none; border-radius: 0 2px 2px 0; }}
#toc a:hover {{ color: var(--fg-muted); background-color: var(--bg-surface); border-left-color: var(--border-strong); }}
#toc a.active {{ color: var(--accent); border-left-color: var(--accent); background-color: color-mix(in srgb, var(--accent) 8%, transparent); }}
#toc a.h3-link {{ padding-left: 20px; }}
.fn-list-item {{ display: flex; gap: 8px; width: 100%; text-align: left; padding: 7px 8px; border-radius: 3px; border: 1px solid transparent; background: none; cursor: pointer; color: inherit; font: inherit; }}
.fn-list-item:hover {{ background-color: var(--bg-surface); border-color: var(--border); }}
.fn-num {{ flex-shrink: 0; width: 18px; height: 18px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: .65rem; font-weight: 600; font-family: 'IBM Plex Mono', monospace; background-color: var(--bg-surface); color: var(--fg-muted); margin-top: 1px; }}
.fn-preview {{ font-size: .775rem; line-height: 1.45; color: var(--fg-muted); display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }}
.share {{ display: flex; flex-wrap: wrap; gap: .5rem; }}
.share span {{ width: 2.25rem; height: 2.25rem; border-radius: 9999px; border: 1px solid var(--border); color: var(--fg-muted); display: flex; align-items: center; justify-content: center; font-size: .7rem; font-family: 'IBM Plex Mono', monospace; }}
/* prose */
.prose {{ line-height: 1.75; color: var(--fg); font-size: 1.125rem; }}
.prose a {{ color: var(--accent); text-decoration: underline; }}
.prose a:hover {{ color: var(--accent-hover); }}
.prose h2 {{ font-size: 1.875rem; font-weight: 700; margin-top: 2.5rem; margin-bottom: 1rem; border-bottom: 1px solid var(--border); padding-bottom: .5rem; line-height: 1.3; }}
.prose h3 {{ font-size: 1.5rem; font-weight: 600; margin-top: 2rem; margin-bottom: .75rem; line-height: 1.35; }}
.prose p {{ margin: 0 0 1.25rem; color: var(--fg); }}
.prose ul {{ margin: 0 0 1.25rem; padding-left: 1.5rem; color: var(--fg); }}
.prose li {{ margin-bottom: .5rem; }}
.prose strong {{ color: var(--fg); font-weight: 600; }}
.prose code {{ background-color: var(--bg-surface); color: var(--fg); padding: .125rem .375rem; border-radius: .25rem; font-size: .875em; }}
.prose pre {{ background-color: #0f0f11; color: #e4e4e7; padding: 1.25rem; border-radius: .5rem; overflow-x: auto; margin: 1.5rem 0; border: 1px solid var(--border); }}
.prose pre code {{ background-color: transparent; color: inherit; padding: 0; }}
.prose table {{ width: 100%; border-collapse: collapse; margin: 1.5rem 0; }}
.prose th, .prose td {{ border: 1px solid var(--border); padding: .75rem; text-align: left; color: var(--fg); }}
.prose th {{ background-color: var(--bg-subtle); font-weight: 600; }}
.prose sup a.footnote {{ display: inline-flex; align-items: center; justify-content: center; min-width: 16px; height: 16px; padding: 0 4px; border-radius: 8px; font-size: .65rem; font-weight: 600; font-family: 'IBM Plex Mono', monospace; background-color: var(--accent); color: var(--accent-fg); text-decoration: none; line-height: 1; }}
.prose .footnotes {{ margin-top: 2rem; padding-top: 1rem; border-top: 1px solid var(--border); font-size: .9rem; color: var(--fg-muted); }}
.prose .footnotes ol {{ padding-left: 1.25rem; }}
.prose .footnotes p {{ color: var(--fg-muted); }}
@media (max-width: 1024px) {{ .prose h2 {{ font-size: 1.5rem; }} .prose h3 {{ font-size: 1.25rem; }} }}
@media (max-width: 640px) {{ article.post {{ padding: 4.5rem 1rem 3rem; }} }}
/* BibTeX citation block, from _layouts/post.html */
.citation-block {{ margin: 30px 0 12px; padding: 0; }}
.citation-block .citation-label {{ display: block; margin-bottom: 10px; color: var(--accent); font-family: 'IBM Plex Mono', monospace; font-size: 11px; font-weight: 600; letter-spacing: .12em; text-transform: uppercase; }}
.citation-block pre {{ margin: 0; padding: 18px 20px; background: var(--bg-subtle); color: var(--fg); border: 1px solid var(--border); border-left: 3px solid var(--accent); border-radius: 4px; font-family: 'IBM Plex Mono', monospace; font-size: 12.5px; line-height: 1.55; overflow-x: auto; white-space: pre; }}
.citation-block code {{ background: transparent; color: inherit; padding: 0; font-size: inherit; font-family: inherit; }}
/* footer */
footer.site-footer {{ padding: 3rem 2rem; border-top: 1px solid var(--border); background-color: var(--bg); }}
footer.site-footer .inner {{ max-width: 80rem; margin: 0 auto; display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; font-family: 'IBM Plex Mono', monospace; font-size: .75rem; letter-spacing: .05em; color: var(--fg-subtle); }}
.preview-note {{ font-family: 'IBM Plex Mono', monospace; font-size: .7rem; color: var(--fg-subtle); }}
</style>
</head>
<body>
<header class="site-header"><div class="inner">
<a class="brand" href="#"><span class="brand-mark">EE</span>EvalEval Coalition</a>
<nav class="nav"><a href="#">About</a><a href="#">Projects</a><a href="#" class="active">Blog</a><a href="#">Events</a><a href="#">Join Us</a>
<button id="theme-toggle" class="theme-toggle" aria-label="Toggle dark mode" type="button">
<svg class="icon-moon" fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z"/></svg>
<svg class="icon-sun" fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z"/></svg>
</button></nav>
</div></header>
<article class="post"><div class="wrap">
<header class="post-header">
<a class="back" href="#">&larr; Back to Blog</a>
{banner_html}<h1 class="post-title">{html.escape(title)}</h1>
<div class="post-meta"><div class="post-authors-line">{authors_html}</div><time datetime="{date.isoformat()}">{date_str}</time></div>
<div class="post-tags">{tags_html}</div>
</header>
<div class="columns">
<div class="main-col"><div class="prose">
{content}
</div></div>
<aside class="sidebar">
<div class="sidebar-card"><h3>Contents</h3><nav id="toc"></nav></div>
<div class="sidebar-card" id="footnote-section"><h3>Footnotes</h3><div id="footnote-list"></div></div>
<div class="sidebar-card"><h3>Share</h3><div class="share"><span>X</span><span>in</span><span>@</span><span>bs</span></div></div>
</aside>
</div>
</div></article>
<footer class="site-footer"><div class="inner"><span>&copy; 2026 EvalEval Coalition</span><span class="preview-note">Local preview of a draft post. Not published.</span></div></footer>
<script>
(function () {{
  document.getElementById('theme-toggle').addEventListener('click', function () {{
    var h = document.documentElement, dark = h.getAttribute('data-theme') === 'dark';
    h.setAttribute('data-theme', dark ? 'light' : 'dark');
    try {{ localStorage.setItem('theme', dark ? 'light' : 'dark'); }} catch (e) {{}}
  }});
  var toc = document.getElementById('toc');
  var hs = document.querySelectorAll('.prose h2, .prose h3');
  hs.forEach(function (h, i) {{
    if (!h.id) h.id = 'heading-' + i;
    var a = document.createElement('a');
    a.href = '#' + h.id; a.textContent = h.textContent;
    if (h.tagName === 'H3') a.className = 'h3-link';
    a.style.fontWeight = h.tagName === 'H2' ? '500' : '400';
    toc.appendChild(a);
  }});
  if ('IntersectionObserver' in window) {{
    var obs = new IntersectionObserver(function (es) {{
      es.forEach(function (e) {{
        if (!e.isIntersecting) return;
        toc.querySelectorAll('a').forEach(function (a) {{ a.classList.remove('active'); }});
        var l = toc.querySelector('a[href="#' + e.target.id + '"]');
        if (l) l.classList.add('active');
      }});
    }}, {{ rootMargin: '-90px 0% -75% 0%', threshold: 0 }});
    hs.forEach(function (h) {{ obs.observe(h); }});
  }}
  var list = document.getElementById('footnote-list');
  var notes = document.querySelectorAll('.footnotes li');
  if (!notes.length) {{ document.getElementById('footnote-section').style.display = 'none'; }}
  notes.forEach(function (li, i) {{
    var b = document.createElement('button'); b.type = 'button'; b.className = 'fn-list-item';
    var n = document.createElement('span'); n.className = 'fn-num'; n.textContent = String(i + 1);
    var p = document.createElement('span'); p.className = 'fn-preview'; p.textContent = li.textContent.replace('\\u21a9', '').trim();
    b.appendChild(n); b.appendChild(p);
    b.addEventListener('click', function () {{ var r = document.getElementById('fnref:' + li.id.slice(3)); if (r) r.scrollIntoView({{ behavior: 'smooth', block: 'center' }}); }});
    list.appendChild(b);
  }});
}})();
</script>
</body>
</html>
"""
out.write_text(PAGE)
print(out, len(PAGE))
