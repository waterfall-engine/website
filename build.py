#!/usr/bin/env python3
"""Build the waterfallengine.com site into docs/ (what GitHub Pages serves).

    python3 build.py            # build docs/ and check every internal link
    python3 build.py --serve    # build, then serve docs/ on http://localhost:8787/

Sources:
    content/guide.md            the REMIC API User's Guide, exported from the doc as Markdown
    content/landing.html        the home page body (the words of the public README)
    content/examples/           the package's examples and what they print (sync.py)
    content/validation.json     validation summaries of the featured deals (sync.py)
    templates/*.html            page chrome
    assets/style.css            the stylesheet; assets/code.css is generated from Pygments

Needs: markdown, pygments (pip install markdown pygments).
"""
import datetime as dt
import glob
import html
import json
import os
import re
import shutil
import string
import sys
import urllib.parse

import markdown
from pygments.formatters import HtmlFormatter

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "docs")
SITE = "https://waterfallengine.com"
SITE_NAME = "Waterfall Engine"
GUIDE_TITLE = "REMIC API User's Guide"
ONE_LINER = ("Agency CMO analytics: class-level cashflows, price/yield, WAL and duration for "
             "Ginnie Mae, Fannie Mae and Freddie Mac REMICs, modelled from each deal's own payment rules.")

# the mark: a cascade of three steps, also the favicon
MARK_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" aria-hidden="true">'
            '<rect width="32" height="32" rx="7" fill="#0f6f8f"/>'
            '<path d="M7 8h8v6h5v6h5v4H7z" fill="#fff"/></svg>')
FAVICON = "data:image/svg+xml," + urllib.parse.quote(MARK_SVG, safe="/:=,-")


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def write(relpath, text):
    path = os.path.join(OUT, relpath)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def slugify(title):
    s = re.sub(r"^(\d+(\.\d+)?\.?|Appendix [A-Z]\.?)\s+", "", title)   # drop the number
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s


def relpath(target, here):
    """Relative link from page directory `here` to `target` (both site-root relative, ending in /)."""
    if target == here:
        return "./"
    up = "../" * here.count("/")
    return up + target


def esc(s):
    return html.escape(str(s), quote=True)


def fmt_date(iso):
    d = dt.date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


# ----------------------------------------------------------------------------- markdown

def converter():
    return markdown.Markdown(
        extensions=["tables", "fenced_code", "codehilite"],
        extension_configs={"codehilite": {"css_class": "highlight", "guess_lang": False}},
        output_format="html5",
    )


def render_markdown(md):
    return converter().convert(md)


def code_block(text, lang):
    return render_markdown(f"```{lang}\n{text.rstrip()}\n```\n")


def wrap_tables(h):
    return h.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")


# cross-references in prose: "section 7", "Section 5.2", "sections 5 and 7", "Appendix A"
SEC_RE = re.compile(r"\b([Ss]ections?)\s+(\d{1,2}(?:\.\d)?(?:(?:, | and | or )\d{1,2}(?:\.\d)?)*)")
NUM_RE = re.compile(r"\d{1,2}(?:\.\d)?")
TAG_SPLIT = re.compile(r"(<pre\b.*?</pre>|<code\b.*?</code>|<a\b.*?</a>|<[^>]+>)", re.S)


def href_for(key, targets, here):
    """targets: '7' -> url, '5.2' -> url#id, 'Appendix A' -> url; here: this page's url."""
    url = targets.get(key)
    if not url:
        return None
    page, _, frag = url.partition("#")
    if page == here and frag:
        return "#" + frag
    return relpath(page, here) + ("#" + frag if frag else "")


def link_refs(html_text, targets, here, numbered_parens=False):
    def link_numbers(m):
        word, nums = m.group(1), m.group(2)
        if NUM_RE.fullmatch(nums):                       # "section 7": link the whole phrase
            h = href_for(nums, targets, here)
            return f'<a href="{h}">{word} {nums}</a>' if h else m.group(0)
        def one(n):                                      # "sections 5.2 and 7": each number
            h = href_for(n.group(0), targets, here)
            return f'<a href="{h}">{n.group(0)}</a>' if h else n.group(0)
        return word + " " + NUM_RE.sub(one, nums)

    def paren(m):                                        # "5.1 (Finding a deal and its classes)"
        h = href_for(m.group(1), targets, here)
        return f'<a href="{h}">{m.group(1)} ({m.group(2)})</a>' if h else m.group(0)

    out = []
    for piece in TAG_SPLIT.split(html_text):
        if piece.startswith("<"):
            m = re.fullmatch(r"<code>(examples/[\w.]+)</code>", piece)   # a named example file: its page
            h = href_for(m.group(1), targets, here) if m else None
            out.append(f'<a href="{h}">{piece}</a>' if h else piece)
            continue
        if numbered_parens:
            piece = re.sub(r"\b(\d{1,2}(?:\.\d)?) \(([^()]+)\)", paren, piece)
        piece = SEC_RE.sub(link_numbers, piece)
        h = href_for("Appendix A", targets, here)
        if h:
            piece = re.sub(r"\bAppendix A\b", f'<a href="{h}">Appendix A</a>', piece)
        out.append(piece)
    return "".join(out)


# ----------------------------------------------------------------------------- templates

def tpl(name):
    return string.Template(read(f"templates/{name}"))


def page(body, *, title, description, url, body_class="", extra_head=""):
    depth = url.count("/")
    root = "../" * depth
    return tpl("base.html").safe_substitute(
        title=esc(title), og_title=esc(title), description=esc(description),
        canonical=SITE + "/" + url, root=root, favicon=FAVICON, mark=MARK_SVG,
        main=body, body_class=body_class, extra_head=extra_head, year=dt.date.today().year,
    )


def first_sentence(md):
    """A meta description: the first prose paragraph's first sentence, plain text."""
    for para in re.split(r"\n\s*\n", md):
        p = para.strip()
        if not p or p.startswith(("```", "|", "-", "#", "<")):
            continue
        text = re.sub(r"`([^`]*)`", r"\1", p)
        text = re.sub(r"\*\*([^*]*)\*\*", r"\1", text)
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
        text = " ".join(text.split())
        m = re.match(r"(.+?[.!?])(\s|$)", text)
        s = m.group(1) if m else text
        return s[:300]
    return ""


def side_nav(items, current_url, subs=()):
    """items: [(label, url)]; the current one gets its subsections (text, id) listed under it."""
    out = []
    for label, url in items:
        here = url == current_url
        cls = ' class="current"' if here else ""
        out.append(f'<li{cls}><a href="{relpath(url, current_url)}">{esc(label)}</a>')
        if here and subs:
            out.append("<ol>")
            for text, sid in subs:
                out.append(f'<li><a href="#{sid}">{esc(text)}</a></li>')
            out.append("</ol>")
        out.append("</li>")
    return "\n".join(out)


def pager(i, items, here, index_label):
    """items: [(label, url)]; the first page's 'previous' is the section's index."""
    prev = items[i - 1] if i > 0 else (index_label, here.rsplit("/", 2)[0] + "/")
    nxt = items[i + 1] if i + 1 < len(items) else None
    h = f'<a class="prev" href="{relpath(prev[1], here)}"><span>Previous</span>{esc(prev[0])}</a>'
    if nxt:
        h += f'<a class="next" href="{relpath(nxt[1], here)}"><span>Next</span>{esc(nxt[0])}</a>'
    return h


# ----------------------------------------------------------------------------- the guide

class Section:
    def __init__(self, heading, body):
        self.heading = heading                       # "5. Deals, groups and classes"
        self.body = body                             # markdown
        m = re.match(r"^(\d+)\.\s+(.*)$", heading)
        a = re.match(r"^Appendix ([A-Z])\.\s+(.*)$", heading)
        if m:
            self.number, self.title = m.group(1), m.group(2)
            self.label = f"{self.number}. {self.title}"
        elif a:
            self.number, self.title = "Appendix " + a.group(1), a.group(2)
            self.label = f"Appendix {a.group(1)}. {self.title}"
        else:
            raise ValueError(heading)
        self.slug = slugify(self.title)
        self.subs = []                               # "### 5.1 Collateral and pools"
        for sm in re.finditer(r"^### (\d+\.\d+)\s+(.*)$", body, re.M):
            self.subs.append((sm.group(1), sm.group(2), slugify(sm.group(2))))

    @property
    def url(self):
        return f"guide/{self.slug}/"


def split_guide(md):
    parts = re.split(r"^## ", md, flags=re.M)
    front = parts[0]
    sections = []
    for p in parts[1:]:
        heading, _, body = p.partition("\n")
        sections.append(Section(heading.strip(), body.strip("\n")))
    title = re.search(r"^# (.*)$", front, re.M).group(1)
    byline = ""
    for line in front.splitlines()[1:]:
        if line.strip() and not line.startswith("**"):
            byline = line.strip()
            break
    return title, byline, sections


def guide_targets(sections):
    targets = {}
    for s in sections:
        targets[s.number] = s.url
        for num, text, sid in s.subs:
            targets[num] = s.url + "#" + sid
    return targets


def demote_headings(h):
    """The section's ### subsections become the page's h2, with stable ids."""
    def sub(m):
        num, text = m.group(1), m.group(2)
        sid = slugify(text)
        return f'<h2 id="{sid}"><a class="anchor" href="#{sid}">{num} {text}</a></h2>'
    return re.sub(r"<h3>(\d+\.\d+)\s+(.*?)</h3>", sub, h)


def build_guide(sections, title, byline, targets):
    items = [(s.label, s.url) for s in sections]
    index_items = []
    for s in sections:
        subs = ""
        if s.subs:
            subs = "<ol>" + "".join(
                f'<li><a href="{s.slug}/#{sid}">{num} {esc(t)}</a></li>' for num, t, sid in s.subs) + "</ol>"
        index_items.append(f'<li><a href="{s.slug}/">{esc(s.label)}</a>{subs}</li>')
    lead = render_markdown(sections[0].body.split("\n\n")[0])
    body = tpl("guide_index.html").safe_substitute(
        guide_title=esc(title), byline=esc(byline), lead=lead, contents="\n".join(index_items),
        first=sections[0].slug, quick=sections[3].slug,
    )
    write("guide/index.html", page(
        body, title=f"{title} · {SITE_NAME}", description=first_sentence(sections[0].body),
        url="guide/", body_class="guide-index"))

    for i, s in enumerate(sections):
        h = link_refs(wrap_tables(demote_headings(render_markdown(s.body))), targets, s.url)
        body = tpl("guide_page.html").safe_substitute(
            nav_title=esc(title), eyebrow=esc(title), heading=esc(s.label), body=h,
            nav=side_nav(items, s.url, [(f"{n} {t}", sid) for n, t, sid in s.subs]),
            pager=pager(i, items, s.url, "Contents"),
        )
        write(f"{s.url}index.html", page(
            body, title=f"{s.label} · {title}", description=first_sentence(s.body),
            url=s.url, body_class="guide-page"))
    return ["guide/"] + [s.url for s in sections]


# ----------------------------------------------------------------------------- the examples

SHORT = {"lookup": "Lookup", "collateral": "Collateral", "cashflows": "Cashflows", "prepay_models": "Prepayment models",
         "indices": "Indices", "price_yield": "Price and yield", "scenarios": "Scenarios", "structure": "Structure",
         "oas": "Monte Carlo OAS",
         "cli_tour": "The command line", "deal_page": "A deal page app"}


class Example:
    def __init__(self, name, code, output):
        self.name = name                                             # "01_lookup", "cli_tour", "deal_page"
        m = re.match(r"^(\d\d)_(.*)$", name)
        self.number = int(m.group(1)) if m else None
        self.key = m.group(2) if m else name
        self.slug = SHORT[self.key].lower().replace(" ", "-") if self.number is None else self.key.replace("_", "-")
        self.lang = "bash" if name.endswith("tour") else "python"
        self.output = output
        self.code, paras = self._split(code)
        if self.number:
            self.title = re.sub(r"^\d+\.\s+", "", paras[0]).rstrip(".")
        elif self.key == "cli_tour":
            self.title = "The command line"
        else:
            self.title = SHORT[self.key]
        self.usage = next((p for p in paras if p.startswith("    ")), "").strip()
        self.description = [p for p in paras[(1 if self.number else 0):] if not p.startswith("    ")]
        if self.number and ": " in self.title:               # "What is behind a group: pools, ..." -> heading, then the rest
            self.title, rest = self.title.split(": ", 1)
            self.description.insert(0, rest[0].upper() + rest[1:] + ("" if rest.endswith(".") else "."))
        self.short = f"{self.number}. {SHORT[self.key]}" if self.number else SHORT[self.key]
        self.label = f"{self.number}. {self.title}" if self.number else self.title

    def _split(self, code):
        """The module docstring (or a shell script's header comment) becomes the page's prose;
        the code shown is the rest of the file."""
        if self.lang == "python":
            m = re.match(r'^(#!.*\n)?"""(.*?)"""\n', code, re.S)
            doc, rest = m.group(2), (m.group(1) or "") + code[m.end():]
        else:
            lines = code.splitlines()
            head, i = [], 0
            if lines and lines[0].startswith("#!"):
                head.append(lines[0]); i = 1
            doc = []
            while i < len(lines) and lines[i].startswith("#"):
                doc.append(lines[i][2:] if lines[i].startswith("# ") else lines[i][1:]); i += 1
            doc = "\n".join(doc)
            rest = "\n".join(head + lines[i:])
        paras = [" ".join(p.split()) if not p.startswith("    ") else p for p in re.split(r"\n\s*\n", doc.strip("\n"))]
        return rest.strip("\n") + "\n", paras

    @property
    def url(self):
        return f"examples/{self.slug}/"


def load_examples():
    d = os.path.join(ROOT, "content", "examples")
    names = sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(d, "[0-9][0-9]_*.py")))
    names += [n for n in ("cli_tour", "deal_page") if os.path.exists(os.path.join(d, n + ".txt"))]
    out = []
    for n in names:
        src = n + (".sh" if n == "cli_tour" else ".py")
        out.append(Example(n, read(f"content/examples/{src}"), read(f"content/examples/{n}.txt")))
    return out


def build_examples(examples, targets):
    items = [(e.short, e.url) for e in examples]
    readme = read("content/examples/README.md") if os.path.exists(os.path.join(ROOT, "content/examples/README.md")) else ""
    lead_md = "\n\n".join(readme.split("\n\n")[1:3]) if readme else ""      # the first paragraph and its run line
    lead = link_refs(render_markdown(lead_md), targets, "examples/")
    index_items = []
    for e in examples:
        desc = link_refs(render_markdown(" ".join(e.description)), targets, "examples/", numbered_parens=True)
        index_items.append(f'<li><a href="{e.slug}/">{esc(e.label)}</a>{desc}</li>')
    body = tpl("examples_index.html").safe_substitute(
        byline="The package's examples, and what each prints", lead=lead, items="\n".join(index_items))
    write("examples/index.html", page(
        body, title=f"Examples · {SITE_NAME}", description=first_sentence(lead_md) or "The package's examples and what each prints.",
        url="examples/", body_class="guide-index"))

    for i, e in enumerate(examples):
        intro = link_refs(render_markdown("\n\n".join(e.description)), targets, e.url, numbered_parens=True)
        if e.usage:
            intro += code_block(e.usage, "bash")
        body_html = (intro
                     + "<h2>The script</h2>" + code_block(e.code, e.lang)
                     + "<h2>What it prints</h2>" + f'<div class="output">{code_block(e.output, "text")}</div>')
        body = tpl("guide_page.html").safe_substitute(
            nav_title="Examples", eyebrow="Examples", heading=esc(e.label), body=body_html,
            nav=side_nav(items, e.url), pager=pager(i, items, e.url, "All examples"),
        )
        write(f"{e.url}index.html", page(
            body, title=f"{e.label} · Examples · {SITE_NAME}", description=first_sentence(" ".join(e.description)),
            url=e.url, body_class="guide-page example-page"))
    return ["examples/"] + [e.url for e in examples]


# ----------------------------------------------------------------------------- validation

def build_validation(sections, targets):
    path = os.path.join(ROOT, "content", "validation.json")
    if not os.path.exists(path):
        print("no content/validation.json (run sync.py); validation page skipped")
        return []
    data = json.load(open(path, encoding="utf-8"))
    here = "validation/"
    sec12 = next(s for s in sections if s.title == "Validation summaries")
    paras = sec12.body.split("\n\n")
    lead_md = paras[0] + "\n\n" + next(p for p in paras if p.startswith("**How a group is validated"))
    lead = link_refs(render_markdown(lead_md), targets, here)
    lead += render_markdown(
        "The tables below are the summaries of three deals, one from each agency, as the API returns them: "
        "for every class with a published table, its weighted average life at each published speed, "
        "the prospectus's figure first and the model's after it. A shaded cell differs by more than the tolerance.")
    tol = None
    blocks = []
    for n, d in enumerate(data["deals"]):
        groups = d["groups"]
        tol = groups[0]["tolerance_years"] if groups else tol
        ncls = sum(len(g["classes"]) for g in groups)
        head = (f'<summary><h2>{esc(d["name"])}</h2><span class="meta">closed {fmt_date(d["closing_date"])} · '
                f'{len(groups)} groups with summaries, {ncls} classes</span></summary>')
        parts = [f'<details{" open" if n == 0 else ""} class="deal">', head]
        if d["without_summary"]:
            w = ", ".join(d["without_summary"])
            parts.append(f'<p class="meta">Group{"s" if len(d["without_summary"]) > 1 else ""} without a summary: {w}.</p>')
        for g in groups:
            speeds = sorted({r["speed"] for c in g["classes"] for r in c["rows"]})
            parts.append(f'<h3>Group {esc(g["grp"])} <span class="meta">{len(g["classes"])} class{"es" if len(g["classes"]) != 1 else ""} · '
                         f'{g["ok"]} of {g["cells"]} cells within {g["tolerance_years"]:g} years</span></h3>')
            th = "".join(f'<th class="n">{sp:g}</th>' for sp in speeds)
            rows = []
            for c in g["classes"]:
                by = {r["speed"]: r for r in c["rows"]}
                tds = []
                for sp in speeds:
                    r = by.get(sp)
                    if r is None:
                        tds.append('<td class="n"></td>')
                        continue
                    off = abs(r["difference"]) > g["tolerance_years"] + 1e-9
                    tds.append(f'<td class="n{" off" if off else ""}">{r["prospectus_wal"]:.2f}'
                               f'<span class="m">{r["model_wal"]:.2f}</span></td>')
                typ = " ".join(x for x in (c["principal_type"], c["interest_type"]) if x)
                rows.append(f'<tr><td class="cls">{esc(c["class"])}</td><td class="typ">{esc(typ)}</td>{"".join(tds)}</tr>')
            parts.append(f'<div class="table-wrap"><table class="val"><thead><tr><th>Class</th><th>Type</th>{th}</tr></thead>'
                         f'<tbody>{"".join(rows)}</tbody></table></div>')
        parts.append("</details>")
        blocks.append("\n".join(parts))
    byline = f"WAL in years, prospectus against model · model layer built {fmt_date(data['built'])}" if data.get("built") else ""
    body = tpl("validation.html").safe_substitute(byline=esc(byline), lead=lead, deals="\n".join(blocks))
    write("validation/index.html", page(
        body, title=f"Validation · {SITE_NAME}", description=first_sentence(paras[0]),
        url=here, body_class="guide-index validation-page"))
    return [here]


# ----------------------------------------------------------------------------- the landing page

def quick_start_sample(sections):
    """The first code block of the Quick start, up to the price_yield call, without the numpy import."""
    qs = next(s for s in sections if s.slug == "quick-start")
    m = re.search(r"```python\n(.*?)```", qs.body, re.S)
    lines = []
    for line in m.group(1).splitlines():
        if line.startswith("import numpy"):
            continue
        lines.append(line)
        if line.startswith("cf.price_yield("):
            break
    return "\n".join(lines).strip("\n")


def build_landing(sections):
    sample = code_block(quick_start_sample(sections), "python")
    body = tpl("../content/landing.html").safe_substitute(code_sample=sample)
    write("index.html", page(
        body, title=f"{SITE_NAME} · Agency CMO analytics", description=ONE_LINER,
        url="", body_class="landing"))


# ----------------------------------------------------------------------------- the rest

def build_assets():
    os.makedirs(os.path.join(OUT, "assets"), exist_ok=True)
    shutil.copy(os.path.join(ROOT, "assets/style.css"), os.path.join(OUT, "assets/style.css"))
    light = HtmlFormatter(style="friendly").get_style_defs(".highlight")
    dark = HtmlFormatter(style="native").get_style_defs(".highlight")
    strip_bg = lambda css: re.sub(r"^\.highlight\s*\{[^}]*\}\s*$", "", css, flags=re.M)   # the block background comes from the theme
    css = ("/* generated by build.py from Pygments: 'friendly' in light, 'native' in dark */\n"
           + strip_bg(light) + "\n@media (prefers-color-scheme: dark) {\n" + strip_bg(dark)
           + "\n.highlight .nn, .highlight .nc, .highlight .ne { text-decoration: none; }\n}\n")
    write("assets/code.css", css)


def build_extras(urls):
    today = dt.date.today().isoformat()
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sm.append(f"  <url><loc>{SITE}/{u}</loc><lastmod>{today}</lastmod></url>")
    sm.append("</urlset>\n")
    write("sitemap.xml", "\n".join(sm))
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    write("CNAME", "waterfallengine.com\n")
    write(".nojekyll", "")
    body = tpl("404.html").safe_substitute()
    write("404.html", page(body, title=f"Page not found · {SITE_NAME}", description=ONE_LINER, url=""))


def check_links():
    """Every internal href and src resolves to a file in docs/; every #fragment to an id on its page."""
    bad = []
    pages = {}
    for dirpath, _, files in os.walk(OUT):
        for fn in files:
            if fn.endswith(".html"):
                p = os.path.join(dirpath, fn)
                pages[p] = open(p, encoding="utf-8").read()
    ids = {p: set(re.findall(r'\bid="([^"]+)"', h)) for p, h in pages.items()}
    for p, h in pages.items():
        for attr, target in re.findall(r'\b(href|src)="([^"]+)"', h):
            if target.startswith(("http:", "https:", "mailto:", "data:")):
                continue
            path, _, frag = target.partition("#")
            if path:
                base = OUT if path.startswith("/") else os.path.dirname(p)
                full = os.path.normpath(os.path.join(base, path.lstrip("/")))
                if os.path.isdir(full):
                    full = os.path.join(full, "index.html")
                if not os.path.isfile(full):
                    bad.append((os.path.relpath(p, OUT), target, "missing"))
                    continue
            else:
                full = p
            if frag and frag not in ids.get(full, set()):
                bad.append((os.path.relpath(p, OUT), target, "no such id"))
    return bad


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    title, byline, sections = split_guide(read("content/guide.md"))
    targets = guide_targets(sections)
    examples = load_examples()
    for e in examples:                                   # "examples/09_oas.py" in prose -> the example's page
        targets[f"examples/{e.name}.{'sh' if e.lang == 'bash' else 'py'}"] = e.url
    build_assets()
    urls = build_guide(sections, title, byline, targets)
    urls += build_examples(examples, targets) if examples else []
    urls += build_validation(sections, targets)
    build_landing(sections)
    build_extras([""] + urls)
    bad = check_links()
    n = sum(len(f) for _, _, f in os.walk(OUT))
    print(f"built {n} files in docs/: landing, {len(sections)} guide pages, {len(examples)} examples"
          + (", validation" if "validation/" in urls else ""))
    if bad:
        print("BROKEN LINKS:")
        for b in bad:
            print("  ", *b)
        sys.exit(1)
    print("links OK")
    if "--serve" in sys.argv:
        import http.server, functools
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=OUT)
        print("serving docs/ at http://localhost:8787/  (Ctrl-C to stop)")
        http.server.ThreadingHTTPServer(("127.0.0.1", 8787), handler).serve_forever()


if __name__ == "__main__":
    main()
