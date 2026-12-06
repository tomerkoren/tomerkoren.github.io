import datetime
import hashlib
import html
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
ME = "Tomer Koren"
PUB_KEYS = {"title", "authors", "venue", "details", "status", "note", "award", "extra", "arxiv", "links", "year"}

errors = []


def fail(msg):
    errors.append(msg)


def esc(s):
    return html.escape(str(s), quote=True)


def esc_text(s):
    return html.escape(str(s), quote=False)


SYMBOLS = {
    "ell": "ℓ", "epsilon": "ε", "varepsilon": "ε", "delta": "δ", "alpha": "α", "beta": "β",
    "gamma": "γ", "eta": "η", "lambda": "λ", "mu": "μ", "sigma": "σ", "tau": "τ", "Theta": "Θ",
    "Omega": "Ω", "cdot": "·", "times": "×", "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "infty": "∞",
}


def tex(s):
    out, i = [], 0

    def arg(i):
        if i < len(s) and s[i] == "{":
            depth, j = 1, i + 1
            while depth:
                depth += {"{": 1, "}": -1}.get(s[j], 0)
                j += 1
            return tex(s[i + 1:j - 1]), j
        if s[i] == "\\":
            m = re.match(r"\\[A-Za-z]+", s[i:])
            return tex(m.group(0)), i + len(m.group(0))
        return tex(s[i]), i + 1

    while i < len(s):
        c = s[i]
        if c == "\\":
            m = re.match(r"\\([A-Za-z]+)", s[i:])
            name = m.group(1)
            i += len(m.group(0))
            if name == "sqrt":
                inner, i = arg(i)
                out.append('√<span class="ov">' + inner + "</span>")
            elif name in ("tilde", "widetilde"):
                inner, i = arg(i)
                out.append(inner + "&#771;")
            elif name in SYMBOLS:
                out.append("<i>" + SYMBOLS[name] + "</i>")
            else:
                out.append(esc(name))
        elif c in "^_":
            inner, i = arg(i + 1)
            tag = "sup" if c == "^" else "sub"
            out.append(f"<{tag}>{inner}</{tag}>")
        elif c.isalpha():
            out.append("<i>" + esc(c) + "</i>")
            i += 1
        elif c.isspace():
            i += 1
        else:
            out.append(esc(c))
            i += 1
    return "".join(out)


def md(s):
    parts = re.split(r"(\$[^$]+\$)", str(s).strip())
    out = []
    for p in parts:
        if p.startswith("$") and p.endswith("$") and len(p) > 2:
            out.append('<span class="math">' + tex(p[1:-1]) + "</span>")
            continue
        t = esc_text(p)
        t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
                   lambda m: f'<a href="{m.group(2).replace(chr(34), "&quot;")}">{m.group(1)}</a>', t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
        t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
        out.append(t)
    return "".join(out)


def link(url, text, cls=None):
    c = f' class="{cls}"' if cls else ""
    return f'<a{c} href="{esc(url)}">{text}</a>'


def arxiv_of(p, where):
    a = p.get("arxiv")
    if a is None:
        return None
    if not isinstance(a, str):
        fail(f'{where}: write the arXiv id in quotes, e.g. arxiv: "{a}"')
        return None
    a = a.strip()
    m = re.search(r"([0-9]{4}\.[0-9]{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/[0-9]{7})(v[0-9]+)?$", a)
    if not m:
        fail(f"{where}: unrecognised arXiv id {a!r}")
        return None
    return m.group(1)


def year_of(p, kind):
    if "year" in p:
        return int(p["year"])
    for field in ("details", "venue", "extra"):
        m = re.findall(r"\b(19[89][0-9]|20[0-9]{2})\b", str(p.get(field, "")))
        if m:
            return int(m[-1])
    a = p.get("_arxiv")
    if a and re.match(r"[0-9]{4}\.", a):
        return 2000 + int(a[:2])
    return None


def check(p, where, kind):
    unknown = set(p) - PUB_KEYS
    if unknown:
        fail(f"{where}: unknown field(s) {sorted(unknown)} (allowed: {sorted(PUB_KEYS)})")
    if not p.get("title"):
        fail(f"{where}: missing title")
    if not isinstance(p.get("authors"), list) or not p["authors"]:
        fail(f"{where}: authors must be a non-empty list")
    elif ME not in p["authors"]:
        fail(f"{where}: {ME} is not among the authors (check spelling)")
    if kind == "papers" and not p.get("venue"):
        fail(f"{where}: published papers need a venue")
    if "links" in p and not isinstance(p["links"], dict):
        fail(f"{where}: links must be a mapping like {{pdf: https://...}}")


def render_pub(p, people, kind):
    a = p.get("_arxiv")
    links = []
    if a:
        links.append(("arXiv", f"https://arxiv.org/abs/{a}"))
    for k, v in (p.get("links") or {}).items():
        links.append((str(k), str(v)))
    title = md(p["title"])
    title_html = link(links[0][1], title, "title") if links else f'<span class="title">{title}</span>'

    names = []
    for n in p["authors"]:
        if n == ME:
            names.append(f'<span class="me">{esc(n)}</span>')
        elif n in people:
            names.append(link(people[n], esc(n)))
        else:
            names.append(esc(n))

    meta = []
    note = f"<em>({esc(p['note'])})</em>" if p.get("note") else ""
    if p.get("venue"):
        v = f"<em>{md(p['venue'])}</em>"
        if p.get("details"):
            v += ", " + md(p["details"])
        if p.get("status"):
            v += ", " + esc(p["status"])
        meta.append(v + (" " + note if note else "") + ".")
        note = ""
    elif kind == "preprints" and p.get("_year"):
        meta.append(f"<em>Preprint, {p['_year']}.</em>")
    if note:
        meta.append(note)
    if p.get("award"):
        meta.append(f'<span class="award">{esc(p["award"])}.</span>')
    if p.get("extra"):
        x = md(p["extra"])
        meta.append(x if x.endswith(".") else x + ".")
    if links:
        meta.append('<span class="links">' + " ".join(link(u, f"({esc(l)})") for l, u in links) + "</span>")

    end = "" if str(p["title"]).rstrip().endswith(("?", "!", ".")) else "."
    return (
        '<div class="pub">\n'
        f"  <span>{title_html}{end}</span>\n"
        f'  <span class="authors">{", ".join(names)}.</span>\n'
        f'  <span class="meta">{" ".join(meta)}</span>\n'
        "</div>"
    )


def render_publications(pubs, people):
    groups = []
    pre = pubs.get("preprints") or []
    if pre:
        groups.append(("preprints", "Preprints", pre, "group"))
    by_year = {}
    order = []
    for p in pubs.get("papers") or []:
        y = p["_year"]
        if y not in by_year:
            by_year[y] = []
            order.append(y)
        by_year[y].append(p)
    if order != sorted(order, reverse=True):
        fail(f"papers are not newest-first by year (order found: {order})")
    for y in order:
        groups.append((f"y{y}", str(y), by_year[y], "year"))
    rep = pubs.get("reports") or []
    if rep:
        groups.append(("reports", "Technical reports and open problems", rep, "group"))

    nav = []
    for gid, head, _, cls in groups:
        label = {"preprints": "Preprints", "reports": "Reports"}.get(gid, head)
        nav.append(link(f"#{gid}", esc(label)))
    out = ['<section class="pubs" id="publications">', "<h2>Publications</h2>",
           f'<nav class="years" aria-label="Publications by year">{"".join(nav)}</nav>']
    for gid, head, entries, cls in groups:
        out.append(f'<h3 class="{cls}" id="{gid}">{esc(head)}</h3>')
        kind = "preprints" if gid == "preprints" else ("reports" if gid == "reports" else "papers")
        out.extend(render_pub(p, people, kind) for p in entries)
    out.append("</section>")
    return "\n".join(out)


def person_md(x, people):
    s = str(x)
    if not s.startswith("["):
        for name in sorted(people, key=len, reverse=True):
            if s == name or s.startswith(name + " "):
                rest = s[len(name):].strip()
                return link(people[name], esc_text(name)) + (" " + md(rest) if rest else "")
    return md(s)


def render_body(site, pubs_html, people=None):
    people = people or {}
    b = []
    pos = "\n".join(f'    <p class="position">{md(x)}</p>' for x in site.get("positions", []))
    email = f'    <p class="email"><code>{esc(site["email"])}</code></p>' if site.get("email") else ""
    b.append(
        '<header class="intro">\n'
        f'  <img class="avatar" src="{esc(site["photo"])}" alt="Portrait of {esc(site["name"])}" width="130" height="130">\n'
        '  <div class="intro-text">\n'
        f'    <h1>{esc(site["name"])}</h1>\n{pos}\n{email}\n'
        "  </div>\n</header>"
    )
    if site.get("intro"):
        b.append(f'<p class="lead">{md(site["intro"])}</p>')
    f = site.get("featured")
    if f and f.get("items"):
        items = "\n".join(
            "    <li>" + (link(i["url"], md(i["text"])) if i.get("url") else f"<span>{md(i['text'])}</span>")
            + (f'<span class="when">{md(i["note"])}</span>' if i.get("note") else "") + "</li>"
            for i in f["items"])
        label = f.get("label", "News")
        b.append(f'<aside class="featured" aria-label="{esc(label)}">\n'
                 f'  <p class="featured-label">{esc(label)}</p>\n  <ul>\n{items}\n  </ul>\n</aside>')
    if site.get("nav"):
        b.append('<nav class="page-nav" aria-label="Sections">'
                 + "".join(link(n["url"], esc(n["text"])) for n in site["nav"]) + "</nav>")
    for s in site.get("sections", []):
        part = [f'<section class="section" id="{esc(s["id"])}">', f'<h2>{esc(s["heading"])}</h2>']
        if s.get("text"):
            part.append(f"<p>{md(s['text'])}</p>")
        if s.get("list"):
            cls = ' class="cols"' if len(s["list"]) > 4 else ""
            part.append(f"<ul{cls}>" + "".join(f"<li>{person_md(x, people)}</li>" for x in s["list"]) + "</ul>")
        if s.get("groups"):
            part.append('<div class="groups">')
            for g in s["groups"]:
                part.append(f'<div><h3>{esc(g["label"])}</h3><ul>'
                            + "".join(f"<li>{person_md(x, people)}</li>" for x in g.get("list", [])) + "</ul></div>")
            part.append("</div>")
        part.append("</section>")
        b.append("\n".join(part))
    b.append("<hr>")
    b.append(pubs_html)
    return "\n\n".join(b)


def jsonld(site):
    data = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": site["name"],
        "url": site["url"],
        "image": site["url"] + site["photo"],
        "jobTitle": site.get("job_title"),
        "affiliation": [{"@type": "Organization", "name": a} for a in site.get("affiliations", [])],
        "alumniOf": [{"@type": "CollegeOrUniversity", "name": a} for a in site.get("alumni_of", [])],
        "sameAs": site.get("same_as", []),
    }
    data = {k: v for k, v in data.items() if v}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + "</script>"


def page(template, site, body, root, path, title, css_version):
    today = datetime.date.today()
    rep = {
        "title": esc(title), "description": esc(" ".join(site["description"].split())), "name": esc(site["name"]),
        "url": esc(site["url"]), "path": path, "photo": esc(site["photo"]), "root": root,
        "css_version": css_version, "jsonld": jsonld(site) if path == "" else "", "body": body,
        "year": str(today.year), "updated": f"{today:%B} {today.day}, {today.year}",
    }
    out = template
    for k, v in rep.items():
        out = out.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{\w+\}\}", out)
    if left:
        fail(f"template placeholders left unfilled: {left}")
    return out


def main():
    check_only = "--check" in sys.argv[1:]
    site = yaml.safe_load((SRC / "site.yml").read_text(encoding="utf-8"))
    pubs = yaml.safe_load((SRC / "publications.yml").read_text(encoding="utf-8"))
    people = yaml.safe_load((SRC / "people.yml").read_text(encoding="utf-8")) or {}
    template = (SRC / "template.html").read_text(encoding="utf-8")

    seen = {}
    for kind in ("preprints", "papers", "reports"):
        for i, p in enumerate(pubs.get(kind) or []):
            where = f"{kind}[{i}] {str(p.get('title', '?'))[:50]!r}"
            check(p, where, kind)
            p["_arxiv"] = arxiv_of(p, where)
            p["_year"] = year_of(p, kind)
            if kind == "papers" and p["_year"] is None:
                fail(f"{where}: no year found in venue/details (add year: YYYY)")
            key = re.sub(r"\W+", "", str(p.get("title", "")).lower())
            if key in seen:
                fail(f"{where}: duplicate title (also {seen[key]})")
            seen[key] = where
            if p["_arxiv"]:
                if p["_arxiv"] in seen:
                    fail(f"{where}: arXiv id {p['_arxiv']} also used by {seen[p['_arxiv']]}")
                seen[p["_arxiv"]] = where
            for n in p.get("authors") or []:
                if n.strip() != n or "  " in n or n.endswith(","):
                    fail(f"{where}: odd author name {n!r}")

    pubs_html = render_publications(pubs, people) if not errors else ""
    if errors:
        print("Problems found:\n  " + "\n  ".join(errors), file=sys.stderr)
        sys.exit(1)

    css = (ROOT / "assets/css/site.css").read_bytes()
    css_version = hashlib.sha1(css).hexdigest()[:8]
    body = render_body(site, pubs_html, people)
    index = page(template, site, body, "", "", site["name"], css_version)
    nf_body = ('<header class="intro"><div class="intro-text"><h1>Page not found</h1>'
               '<p class="position">The page you were looking for isn’t here.</p></div></header>\n'
               f'<p class="lead"><a href="/">Go to {esc(site["name"])}’s homepage</a>.</p>')
    notfound = page(template, site, nf_body, "/", "404.html", "Page not found", css_version)
    if errors:
        print("Problems found:\n  " + "\n  ".join(errors), file=sys.stderr)
        sys.exit(1)

    n = {k: len(pubs.get(k) or []) for k in ("preprints", "papers", "reports")}
    if check_only:
        print(f"OK: {n['papers']} papers, {n['preprints']} preprints, {n['reports']} reports, {len(people)} co-author links")
        return
    (ROOT / "index.html").write_text(index, encoding="utf-8")
    (ROOT / "404.html").write_text(notfound, encoding="utf-8")
    print(f"Built index.html: {n['papers']} papers, {n['preprints']} preprints, {n['reports']} reports")


if __name__ == "__main__":
    main()
