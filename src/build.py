#!/usr/bin/env python3
"""Standard-library static site and standalone preview generator for phlippe.github.io (Airy Modern).

Supports Python 3.9+, 3.10+, and 3.12+ with zero external dependencies.
Generates both:
  - dist/        (deployable 9-page static site + cite.bib + redirects + sitemap + media)
  - preview.html (self-contained offline single-file preview with deduplicated data URIs)
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
DATA_DIR = SRC / "data"
ASSETS_DIR = SRC / "assets"
POSTS_DIR = SRC / "posts"

NAV_ITEMS = [
    ("Home", "/", "home"),
    ("Models", "/models/", "models"),
    ("Publications", "/publications/", "publications"),
    ("Tutorials", "/tutorials/", "tutorials"),
    ("Talks", "/talks/", "talks"),
    ("Experience", "/experience/", "experience"),
]

DIAGRAM_TALK_IDS = {
    "causal-representation-learning-across-multiple-environments",
    "training-llms-at-scale",
    "an-introduction-to-jax",
    "training-models-at-scale",
    "ai4science-talks-pde-refiner-achieving-accurate-long-rollouts-with-neural-pde-solvers",
    "icml-f4lcd-contributed-talk-modeling-accurate-long-rollouts-with-neural-pde-solvers",
    "icai-meetup-citris-causal-identifiability-from-temporal-intervened-sequences",
    "icai-meetup-enco-efficient-neural-causal-discovery",
    "gde-machine-learning-with-jax-and-flax",
    "sigir-contributed-talk-simultaneously-improving-utility-and-user-experience-in-task-oriented-dialogue-systems",
}

COVER_PUB_IDS = {
    "gemini-2025-25",
    "lippe-2025-thesis",
}


def esc(s: Any) -> str:
    return html.escape(str(s or ""), quote=True)


def strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def resolve_links(raw_html: str, preview: bool) -> str:
    """Resolve internal {{REL:...}} placeholders for static dist/ vs single-file preview.html."""
    route_map = {
        "home": "#/" if preview else "/",
        "models": "#/models/" if preview else "/models/",
        "publications": "#/publications/" if preview else "/publications/",
        "tutorials": "#/tutorials/" if preview else "/tutorials/",
        "talks": "#/talks/" if preview else "/talks/",
        "experience": "#/experience/" if preview else "/experience/",
        "news": "#/news/" if preview else "/news/",
        "essay": "#/post/categorical-nf/" if preview else "/post/categorical-nf/",
    }
    out = raw_html
    for k, v in route_map.items():
        out = out.replace("{{REL:" + k + "}}", v)
    return out


def media_href(url: str, site_url: str, preview: bool) -> str:
    if preview and url.startswith("/media/"):
        return site_url.rstrip("/") + url
    return url


def link_attrs(url: str, site_url: str, preview: bool) -> str:
    href = resolve_links(url, preview)
    href = media_href(href, site_url, preview)
    if href.startswith("http://") or href.startswith("https://") or href.endswith(".pdf"):
        return f'href="{esc(href)}" target="_blank" rel="noopener"'
    return f'href="{esc(href)}"'


def img_tag(
    name: str,
    alt: str,
    preview: bool,
    used_imgs: Set[str],
    cls: str = "",
    loading: str = "lazy",
    extra: str = "",
) -> str:
    used_imgs.add(name)
    cls_attr = f' class="{esc(cls)}"' if cls else ""
    ext_attr = f" {extra}" if extra else ""
    if preview:
        return f'<img data-asset="{esc(name)}" alt="{esc(alt)}"{cls_attr} loading="{loading}" decoding="async"{ext_attr}>'
    return f'<img src="/assets/img/{esc(name)}" alt="{esc(alt)}"{cls_attr} loading="{loading}" decoding="async"{ext_attr}>'


def format_authors(authors: List[str]) -> str:
    parts = []
    for a in authors:
        if "Phillip Lippe" in a:
            parts.append(f"<strong>{esc(a)}</strong>")
        else:
            parts.append(esc(a))
    return ", ".join(parts)


def build_font_css(preview: bool) -> str:
    fonts = [
        ("normal", "latin-ext", "google-sans-normal-latin-ext.woff2",
         "U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF"),
        ("normal", "latin", "google-sans-normal-latin.woff2",
         "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD"),
        ("italic", "latin-ext", "google-sans-italic-latin-ext.woff2",
         "U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF"),
        ("italic", "latin", "google-sans-italic-latin.woff2",
         "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD"),
    ]
    rules = []
    for style, _sub, fname, urange in fonts:
        if preview:
            b64 = base64.b64encode((ASSETS_DIR / "fonts" / fname).read_bytes()).decode("ascii")
            src = f"url('data:font/woff2;base64,{b64}') format('woff2')"
        else:
            src = f"url('/assets/fonts/{fname}') format('woff2')"
        rules.append(
            f"@font-face{{font-family:'Google Sans';font-style:{style};font-weight:400 700;"
            f"font-display:swap;src:{src};unicode-range:{urange};}}"
        )
    return "\n".join(rules)


def build_search_index(site: Dict[str, Any]) -> List[Dict[str, Any]]:
    idx: List[Dict[str, Any]] = []
    for r in site["model_releases"]:
        idx.append({
            "c": "Models",
            "t": r["name"],
            "s": f"{r['subtitle']} · {r['date']} · {r['role']}",
            "k": r["summary"],
            "u": f"/models/#rel-{r['id']}",
        })
    for p in site["publications"]:
        idx.append({
            "c": "Publications",
            "t": p["title"],
            "s": f"{p['venue']} · {', '.join(p['authors'][:3])}",
            "k": f"{p['summary']} {' '.join(p['topics'])} {p['year']}",
            "u": f"/publications/#pub-{p['slug']}",
        })
    for tr in site["tutorials"]["tracks"]:
        for e in tr["entries"]:
            idx.append({
                "c": "Tutorials",
                "t": f"{e['code']} {e['title']}",
                "s": f"{tr['label']} · {e['tag']}",
                "k": e["tag"],
                "u": e["url"],
                "ext": True,
            })
    for t in site["talks"]:
        idx.append({
            "c": "Talks",
            "t": t["title"],
            "s": f"{t['date']} · {t['event']}",
            "k": f"{t['summary']} {t['location']}",
            "u": f"/talks/#talk-{t['id']}",
        })
    for r in site["experience"]:
        idx.append({
            "c": "Experience",
            "t": f"{r['role']} — {r['org']}",
            "s": f"{r['dates']} · {r['location']}",
            "k": r["summary"],
            "u": "/experience/#roles",
        })
    for repo in site["tutorials"]["repos"]:
        idx.append({
            "c": "Repositories",
            "t": repo["name"],
            "s": f"{repo['lang']} · {repo['stars']} stars",
            "k": repo["description"],
            "u": repo["url"],
            "ext": True,
        })
    # Include the essay
    es = site["tutorials"]["essay"]
    idx.append({
        "c": "Writing",
        "t": es["title"],
        "s": f"Essay · {es['date']} · {es['read_time']}",
        "k": es["summary"],
        "u": "/post/categorical-nf/",
    })
    return idx


def build_client_data(site: Dict[str, Any], icons: Dict[str, str]) -> Dict[str, Any]:
    bibs: Dict[str, Dict[str, str]] = {}
    for p in site["publications"]:
        bibs[p["slug"]] = {"slug": p["slug"], "title": p["title"], "bibtex": p["bibtex"]}
    bibs["uvadlc"] = {
        "slug": "lippe2025uvadlc",
        "title": "UvA Deep Learning Tutorials",
        "bibtex": site["tutorials"]["bibtex"],
    }
    return {
        "releases": site["model_releases"],
        "release_groups": site["release_groups"],
        "bibtex": bibs,
        "tutorial_series": site["tutorials"]["series"],
        "tutorial_tracks": site["tutorials"]["tracks"],
        "search": build_search_index(site),
        "icons": {
            "moon": icons["moon"],
            "sun": icons["sun"],
            "system": icons["system"],
            "chevron_left": icons["chevron_left"],
            "chevron_right": icons["chevron_right"],
        },
    }


def render_navbar(site: Dict[str, Any], icons: Dict[str, str], active_route: str, preview: bool) -> str:
    cv_href = media_href(site["config"]["cv_pdf"], site["config"]["site_url"], preview)
    home_href = "#/" if preview else "/"

    def nav_items_html() -> str:
        items = []
        for label, route, _key in NAV_ITEMS:
            href = ("#" + route) if preview else route
            cur = ' aria-current="page"' if route == active_route else ""
            items.append(f'<li><a href="{esc(href)}" data-nav-route="{esc(route)}"{cur}>{esc(label)}</a></li>')
        items.append(f'<li><a href="{esc(cv_href)}" target="_blank" rel="noopener">CV</a></li>')
        return "".join(items)

    return (
        '<header class="site-header">'
        '<div class="container nav-inner">'
        f'<a class="brand" href="{esc(home_href)}">{esc(site["profile"]["name"])}</a>'
        '<nav aria-label="Main navigation">'
        f'<ul class="nav-links">{nav_items_html()}</ul>'
        '</nav>'
        '<div class="nav-actions">'
        f'<button type="button" class="icon-btn js-open-search" aria-label="Search site" title="Search (/)">{icons["search"]}</button>'
        f'<button type="button" class="icon-btn js-theme-toggle" aria-label="Toggle color theme" title="Toggle theme">{icons["moon"]}</button>'
        f'<button type="button" class="icon-btn mobile-menu-btn js-mobile-menu" aria-label="Open navigation menu" aria-expanded="false" aria-controls="mobile-drawer">{icons["menu"]}</button>'
        '</div>'
        '</div>'
        '</header>'
        f'<div class="mobile-drawer" id="mobile-drawer"><nav aria-label="Mobile navigation"><ul>{nav_items_html()}</ul></nav></div>'
    )


def render_footer(site: Dict[str, Any], icons: Dict[str, str], preview: bool) -> str:
    cfg = site["config"]
    prof = site["profile"]
    extra_links = []
    for lk in prof["links_footer"]:
        attrs = link_attrs(lk["url"], cfg["site_url"], preview)
        extra_links.append(f'<a {attrs}>{esc(lk["label"])}</a>')
    extra_html = '<span class="footer-sep">&middot;</span>'.join(extra_links)
    disclaimer = (
        '<span class="footer-sep">&middot;</span><span>Opinions are my own.</span>'
        if cfg.get("show_opinions_disclaimer") else ""
    )
    social_html = "".join(
        f'<a href="{esc(lk["url"])}" aria-label="{esc(lk["label"])}"'
        + (' target="_blank" rel="noopener"' if lk["url"].startswith("http") else "")
        + f'>{icons[lk["icon"]]}</a>'
        for lk in prof["links_primary"]
    )
    return (
        '<footer class="site-footer">'
        '<div class="container footer-inner">'
        '<div class="footer-meta">'
        f'<span><span class="js-footer-year">2026</span> {esc(prof["name"])}</span>'
        '<span class="footer-sep">&middot;</span>'
        f'{extra_html}'
        '<span class="footer-sep">&middot;</span>'
        f'<span>Counts as of {esc(cfg["counts_as_of"])}</span>'
        f'{disclaimer}'
        '</div>'
        f'<div class="footer-icons">{social_html}</div>'
        '</div>'
        '</footer>'
    )


def render_modals(icons: Dict[str, str]) -> str:
    return (
        # Release Modal
        '<div class="modal-backdrop" id="release-modal" role="dialog" aria-modal="true" aria-labelledby="rel-modal-title" hidden>'
        '<div class="modal-panel" tabindex="-1">'
        f'<button type="button" class="modal-close js-close-modal" aria-label="Close release details">{icons["close"]}</button>'
        '<div class="modal-banner"><img id="rel-modal-img" src="" alt=""></div>'
        '<div class="modal-body">'
        '<div class="modal-stepper" id="rel-modal-stepper" role="tablist" aria-label="Release editions" hidden></div>'
        '<h2 class="modal-title" id="rel-modal-title"></h2>'
        '<div class="modal-meta" id="rel-modal-meta"></div>'
        '<div class="modal-badge" id="rel-modal-badge" hidden></div>'
        '<p class="modal-desc" id="rel-modal-desc"></p>'
        '<div class="modal-links" id="rel-modal-links"></div>'
        '<div class="modal-nav" id="rel-modal-nav"></div>'
        '</div></div></div>'
        # BibTeX Cite Modal
        '<div class="modal-backdrop" id="cite-modal" role="dialog" aria-modal="true" aria-labelledby="cite-modal-title" hidden>'
        '<div class="modal-panel" tabindex="-1">'
        f'<button type="button" class="modal-close js-close-modal" aria-label="Close citation">{icons["close"]}</button>'
        '<div class="modal-body">'
        '<h2 class="modal-title" id="cite-modal-title">Cite</h2>'
        '<pre class="bib-pre"><code id="cite-modal-code"></code></pre>'
        '<div class="modal-links">'
        f'<button type="button" class="btn btn--solid" id="cite-copy-btn">{icons["copy"]}Copy BibTeX</button>'
        f'<button type="button" class="btn" id="cite-download-btn">{icons["download"]}Download .bib</button>'
        '</div></div></div></div>'
        # Tutorial Contents Modal
        '<div class="modal-backdrop" id="contents-modal" role="dialog" aria-modal="true" aria-labelledby="contents-modal-title" hidden>'
        '<div class="modal-panel" tabindex="-1">'
        f'<button type="button" class="modal-close js-close-modal" aria-label="Close tutorial contents">{icons["close"]}</button>'
        '<div class="modal-banner" id="contents-modal-banner"></div>'
        '<div class="modal-body">'
        '<h2 class="modal-title" id="contents-modal-title"></h2>'
        '<p class="modal-meta" id="contents-modal-desc"></p>'
        '<div class="nb-list" id="contents-modal-list" style="margin-top:16px"></div>'
        '</div></div></div>'
        # Global Search Modal
        '<div class="modal-backdrop" id="search-modal" role="dialog" aria-modal="true" aria-label="Search site" hidden>'
        '<div class="modal-panel search-panel">'
        '<div class="search-modal-head">'
        f'{icons["search"]}'
        '<input type="search" id="global-search-input" class="search-modal-input" placeholder="Search models, papers, tutorials, talks, experience..." autocomplete="off" aria-label="Search site">'
        f'<button type="button" class="icon-btn js-close-modal" aria-label="Close search">{icons["close"]}</button>'
        '</div>'
        '<div class="search-results" id="global-search-results"></div>'
        '</div></div>'
        '<div class="toast" id="site-toast" role="status" aria-live="polite"></div>'
    )


def render_pub_card(
    p: Dict[str, Any],
    site: Dict[str, Any],
    preview: bool,
    used_imgs: Set[str],
    show_abstract_btn: bool = True,
    show_summary: bool = True,
) -> str:
    cfg = site["config"]
    has_img = bool(p.get("image"))
    cls = "pub-card" if has_img else "pub-card pub-card--full"
    honors_html = "".join(f'<span class="badge badge--honor">{esc(h)}</span>' for h in p.get("honors", []))
    eq_note = ' <span class="badge badge--neutral">* equal contribution</span>' if p.get("equal_contrib") else ""
    links = []
    if show_abstract_btn:
        abs_id = f"abs-{p['slug']}"
        links.append(
            f'<button type="button" class="btn btn--sm js-toggle-abs" aria-expanded="false" aria-controls="{esc(abs_id)}">Abstract</button>'
        )
    for lk in p.get("links", []):
        attrs = link_attrs(lk["url"], cfg["site_url"], preview)
        links.append(f'<a class="btn btn--sm" {attrs}>{esc(lk["label"])}</a>')
    links.append(f'<button type="button" class="btn btn--sm" data-cite-key="{esc(p["slug"])}">Cite</button>')

    thumb_html = ""
    if has_img:
        t_cls = "pub-thumb pub-thumb--cover" if p["id"] in COVER_PUB_IDS else "pub-thumb"
        thumb_html = f'<div class="{t_cls}">{img_tag(p["image"], p["title"], preview, used_imgs, loading="lazy")}</div>'

    abs_html = ""
    if show_abstract_btn:
        abs_html = f'<div class="pub-abstract" id="abs-{esc(p["slug"])}" hidden>{esc(p["abstract"])}</div>'

    search_hay = esc(
        f"{p['title']} {' '.join(p['authors'])} {p['venue']} {p['year']} {p['summary']} {p['abstract']} {' '.join(p['topics'])}".lower()
    )
    summary_html = f'<p class="pub-summary">{esc(p["summary"])}</p>' if show_summary else ""
    id_attr = f' id="pub-{esc(p["slug"])}"' if show_abstract_btn else ""
    return (
        f'<article class="{cls}"{id_attr} data-pub-card data-slug="{esc(p["slug"])}" '
        f'data-selected="{"1" if p["selected"] else "0"}" data-kind="{esc(p["kind"])}" '
        f'data-topics="{esc("|".join(p["topics"]))}" data-year="{p["year"]}" data-search="{search_hay}">'
        '<div>'
        f'<h3 class="pub-title">{esc(p["title"])}</h3>'
        f'<div class="pub-authors">{format_authors(p["authors"])}</div>'
        f'<div class="pub-venue-row"><span>{esc(p["venue"])}</span>{honors_html}{eq_note}</div>'
        f'{summary_html}'
        f'<div class="pub-links">{"".join(links)}</div>'
        f'{abs_html}'
        '</div>'
        f'{thumb_html}'
        '</article>'
    )


def render_talk_card(
    t: Dict[str, Any],
    site: Dict[str, Any],
    preview: bool,
    used_imgs: Set[str],
    compact: bool = False,
) -> str:
    cfg = site["config"]
    has_img = bool(t.get("image"))
    cls = "talk-card"
    if not has_img:
        cls += " talk-card--full"
    elif compact:
        cls += " talk-card--compact"

    tag_html = ""
    if t.get("tag") == "Upcoming":
        tag_html = f'<span class="badge badge--upcoming" data-iso-end="{esc(t["iso_end"])}">Upcoming</span>'
    elif t.get("tag"):
        tag_html = f'<span class="badge badge--neutral">{esc(t["tag"])}</span>'

    meta_text = f"{t['date']} · {t['location']}" if t["tag"] == "Upcoming" else f"{t['date']} · {t['event']}"
    links_html = "".join(
        f'<a class="btn btn--sm" {link_attrs(lk["url"], cfg["site_url"], preview)}>{esc(lk["label"])}</a>'
        for lk in t.get("links", [])
    )
    thumb_html = ""
    if has_img:
        tcls = "talk-thumb talk-thumb--diagram" if t["id"] in DIAGRAM_TALK_IDS else "talk-thumb"
        thumb_html = f'<div class="{tcls}">{img_tag(t["image"], t["title"], preview, used_imgs, loading="lazy")}</div>'

    id_attr = "" if compact else f' id="talk-{esc(t["id"])}"'
    summary_html = "" if compact else f'<p class="talk-summary">{esc(t["summary"])}</p>'
    return (
        f'<article class="{cls}"{id_attr} data-talk-card '
        f'data-selected="{"1" if t["selected"] else "0"}" '
        f'data-video="{"1" if t["has_video"] else "0"}" '
        f'data-slides="{"1" if t["has_slides"] else "0"}">'
        '<div>'
        f'<h3 class="talk-title">{esc(t["title"])}</h3>'
        f'<div class="talk-meta">{tag_html}<span>{esc(meta_text)}</span></div>'
        f'{summary_html}'
        f'<div class="talk-links">{links_html}</div>'
        '</div>'
        f'{thumb_html}'
        '</article>'
    )


def render_release_group_card(
    g: Dict[str, Any],
    icons: Dict[str, str],
    preview: bool,
    used_imgs: Set[str],
    featured: bool = False,
    eager: bool = False,
) -> str:
    loading = "eager" if eager else "lazy"
    cats = " ".join(g.get("categories") or [g["category"]])
    return (
        f'<article class="rel-card" data-open-release="{esc(g["id"])}" '
        f'data-home-rel-card data-cat="{esc(cats)}" data-featured="{"1" if featured else "0"}"'
        + ("" if featured or not eager else "")
        + '>'
        f'<div class="rel-card-media">{img_tag(g["image"], g["name"], preview, used_imgs, loading=loading)}</div>'
        '<div class="rel-card-body">'
        '<div class="rel-card-top">'
        f'<h3 class="rel-card-title">{esc(g["name"])}</h3>'
        f'<span class="rel-card-date">{esc(g["dates"])}</span>'
        '</div>'
        f'<p class="rel-card-blurb">{esc(g["blurb"])}</p>'
        '<div class="rel-card-foot">'
        f'<span>{esc(g["footer_label"])}</span>'
        f'<button type="button" class="rel-details-btn" data-open-release="{esc(g["id"])}">Details{icons["chevron_right"]}</button>'
        '</div>'
        '</div>'
        '</article>'
    )


def render_tutorial_cards(
    site: Dict[str, Any],
    preview: bool,
    used_imgs: Set[str],
    on_home: bool,
) -> str:
    cfg = site["config"]
    cards = []
    for s in site["tutorials"]["series"]:
        loading = "lazy" if on_home else "eager"
        l_img = img_tag(s["cover_light"], s["title"], preview, used_imgs, cls="tut-img-light", loading=loading)
        d_img = img_tag(s["cover_dark"], s["title"], preview, used_imgs, cls="tut-img-dark", loading=loading)
        links = [
            f'<a class="btn btn--sm" {link_attrs(lk["url"], cfg["site_url"], preview)}>{esc(lk["label"])}</a>'
            for lk in s["links"]
        ]
        if on_home:
            links.append(f'<button type="button" class="btn btn--sm" data-open-contents="{esc(s["track_id"])}">Contents</button>')
        else:
            links.append(f'<button type="button" class="btn btn--sm js-browse-track" data-track="{esc(s["track_id"])}">Browse list</button>')
        cards.append(
            '<article class="tut-card">'
            f'<div class="tut-cover">{l_img}{d_img}</div>'
            '<div class="tut-card-body">'
            f'<h3>{esc(s["title"])}</h3>'
            f'<div class="tut-meta">{esc(s["meta"])}</div>'
            f'<p class="tut-desc">{esc(s["description"])}</p>'
            f'<div class="tut-links">{"".join(links)}</div>'
            '</div>'
            '</article>'
        )
    return f'<div class="tut-grid">{"".join(cards)}</div>'


# ----------------- PAGE RENDERERS -----------------

def render_home_page(site: Dict[str, Any], icons: Dict[str, str], preview: bool, used_imgs: Set[str]) -> str:
    cfg = site["config"]
    prof = site["profile"]

    social_html = "".join(
        f'<a class="social-link" href="{esc(lk["url"])}" aria-label="{esc(lk["label"])}" title="{esc(lk["label"])}"'
        + (' target="_blank" rel="noopener"' if lk["url"].startswith("http") else "")
        + f'>{icons[lk["icon"]]}</a>'
        for lk in prof["links_primary"]
    )
    focus_html = "".join(f'<span class="tag">{esc(t)}</span>' for t in prof["focus_tags"])

    hero = (
        '<section class="hero-wash">'
        '<div class="container home-hero-grid">'
        '<div class="hero-left">'
        f'<div class="avatar-ring">{img_tag(prof["avatar"], prof["name"], preview, used_imgs, loading="eager")}</div>'
        f'<div class="social-row">{social_html}</div>'
        '</div>'
        '<div class="hero-right">'
        f'<h1>{esc(prof["name"])}</h1>'
        f'<div class="hero-role">{esc(prof["title"])}, '
        f'<a href="{esc(prof["affiliation_url"])}" target="_blank" rel="noopener">{esc(prof["affiliation"])}</a> '
        f'&middot; {esc(prof["location"])}</div>'
        f'<div class="hero-bio">{resolve_links(prof["bio_html"], preview)}</div>'
        f'<div class="focus-row"><span class="focus-label">Focus:</span>{focus_html}</div>'
        '</div>'
        '</div>'
        '</section>'
    )

    # Model Releases (5 groups in DOM; Featured shows 3 by default, pills filter live!)
    feat_gids = set(cfg["featured_release_group_ids"])
    rel_cards = []
    for g in site["release_groups"]:
        is_feat = g["id"] in feat_gids
        card = render_release_group_card(g, icons, preview, used_imgs, featured=is_feat, eager=is_feat)
        if not is_feat:
            card = card.replace("<article ", "<article hidden ", 1)
        rel_cards.append(card)
    models_sec = (
        '<section class="section section--tight" data-home-releases>'
        '<div class="container">'
        '<div class="section-head">'
        '<h2>Model Releases</h2>'
        '<div class="pill-group" role="group" aria-label="Filter model releases">'
        '<button type="button" class="pill-btn js-home-rel-filter" data-cat="featured" aria-pressed="true">Featured</button>'
        '<button type="button" class="pill-btn js-home-rel-filter" data-cat="gemini" aria-pressed="false">Gemini</button>'
        '<button type="button" class="pill-btn js-home-rel-filter" data-cat="nano-banana" aria-pressed="false">Nano Banana</button>'
        '<button type="button" class="pill-btn js-home-rel-filter" data-cat="visual" aria-pressed="false">Visual</button>'
        '</div>'
        '</div>'
        f'<div class="releases-grid">{"".join(rel_cards)}</div>'
        '<div class="section-foot">'
        f'<a class="btn" {link_attrs("{{REL:models}}", cfg["site_url"], preview)}>All {len(site["model_releases"])} releases</a>'
        '</div>'
        '</div>'
        '</section>'
    )

    # News (top 5)
    news_rows = "".join(
        '<div class="news-row">'
        f'<div class="news-date">{esc(n["date"])}</div>'
        f'<div class="news-text">{resolve_links(n["html"], preview)}</div>'
        '</div>'
        for n in site["news"][: cfg["home_news_count"]]
    )
    news_sec = (
        '<section class="section section--band">'
        '<div class="container">'
        '<div class="section-head"><h2>News</h2></div>'
        f'<div class="news-list">{news_rows}</div>'
        '<div class="section-foot">'
        f'<a class="btn" {link_attrs("{{REL:news}}", cfg["site_url"], preview)}>All {len(site["news"])} updates</a>'
        '</div>'
        '</div>'
        '</section>'
    )

    # Experience + Education + Honors
    exp_items = []
    for r in site["experience"]:
        if r["earlier"]:
            continue
        org_html = (
            f'<a href="{esc(r["org_url"])}" target="_blank" rel="noopener">{esc(r["org"])}</a>'
            if r.get("org_url") else esc(r["org"])
        )
        logo_cls = "org-logo org-logo--full" if r["logo"] in ("logo_deepmind.webp", "logo_nxai.webp") else "org-logo"
        subm = f'<div class="role-submeta">{esc(r["sub_meta"])}</div>' if r.get("sub_meta") else ""
        exp_items.append(
            '<div class="role-item">'
            f'<div class="{logo_cls}">{img_tag(r["logo"], r["org"], preview, used_imgs, loading="lazy")}</div>'
            '<div>'
            f'<div class="role-head"><div class="role-title">{esc(r["role"])}</div><div class="role-dates">{esc(r["dates"])}</div></div>'
            f'<div class="role-org">{org_html} &middot; {esc(r["location"])}</div>'
            f'{subm}'
            f'<div class="role-desc">{esc(r["home_summary"])} <a {link_attrs("{{REL:experience}}#roles", cfg["site_url"], preview)}>More</a></div>'
            '</div>'
            '</div>'
        )

    edu_items = []
    for ed in site["education"]:
        elinks = "".join(
            f'<a {link_attrs(lk["url"], cfg["site_url"], preview)}>{esc(lk["label"])}</a>'
            for lk in ed["links"][:3]
        ) if ed["degree"].startswith("PhD") else ""
        elinks_html = f'<div class="edu-links">{elinks}</div>' if elinks else ""
        edu_items.append(
            '<div class="edu-item">'
            '<span class="edu-dot" aria-hidden="true"></span>'
            '<div>'
            f'<div class="edu-degree">{esc(ed["degree"])}</div>'
            f'<div class="edu-inst">{esc(ed["institution"])}</div>'
            f'{elinks_html}'
            '</div>'
            '</div>'
        )

    honors_rows = []
    for h in site["honors"][: cfg["home_honors_count"]]:
        icon_inner = (
            img_tag(h["icon"], "ELLIS", preview, used_imgs, loading="lazy")
            if h.get("icon") else esc(h["year"])
        )
        title_html = (
            f'<a href="{esc(h["url"])}" target="_blank" rel="noopener">{esc(h["title"])}</a>'
            if h.get("url") else esc(h["title"])
        )
        banner_html = ""
        if cfg.get("show_ellis_banner_on_home") and h.get("banner"):
            banner_html = f'<div class="ellis-banner-wrap">{img_tag(h["banner"], h["title"], preview, used_imgs, loading="lazy")}</div>'
        honors_rows.append(
            '<div class="honor-compact-row">'
            f'<div class="honor-icon-box">{icon_inner}</div>'
            '<div>'
            f'<div class="honor-title">{title_html}</div>'
            f'<div class="honor-issuer">{esc(h["issuer"])}</div>'
            f'{banner_html}'
            '</div>'
            '</div>'
        )
    rem_honors = len(site["honors"]) - cfg["home_honors_count"]
    exp_sec = (
        '<section class="section">'
        '<div class="container home-exp-grid">'
        '<div>'
        '<div class="section-head"><h2>Experience</h2></div>'
        f'<div class="role-list">{"".join(exp_items)}</div>'
        '<div class="section-foot">'
        f'<a class="btn" {link_attrs("{{REL:experience}}", cfg["site_url"], preview)}>Full experience, teaching &amp; service</a>'
        '</div>'
        '</div>'
        '<div class="side-stack">'
        '<div>'
        '<div class="section-head"><h2>Education</h2></div>'
        f'<div class="edu-list">{"".join(edu_items)}</div>'
        '</div>'
        '<div>'
        '<div class="section-head"><h2>Honors &amp; Awards</h2></div>'
        f'<div class="honors-compact">{"".join(honors_rows)}</div>'
        f'<div class="section-foot"><a {link_attrs("{{REL:experience}}#honors", cfg["site_url"], preview)} style="font-size:0.88rem;font-weight:500">Show {rem_honors} more</a></div>'
        '</div>'
        '</div>'
        '</div>'
        '</section>'
    )

    # Selected Publications (5) — NO top-right duplicate View all link!
    pub_by_id = {p["id"]: p for p in site["publications"]}
    feat_pubs = [
        render_pub_card(pub_by_id[pid], site, preview, used_imgs, show_abstract_btn=False, show_summary=True)
        for pid in cfg["featured_publication_ids"]
        if pid in pub_by_id
    ]
    pubs_sec = (
        '<section class="section section--band">'
        '<div class="container">'
        '<div class="section-head"><h2>Selected Publications</h2></div>'
        f'<div class="pub-list">{"".join(feat_pubs)}</div>'
        '<div class="section-foot">'
        f'<a class="btn" {link_attrs("{{REL:publications}}", cfg["site_url"], preview)}>All {len(site["publications"])} publications</a>'
        '<a class="btn" href="https://scholar.google.com/citations?user=69hFZp4AAAAJ&hl=en" target="_blank" rel="noopener">Google Scholar</a>'
        '</div>'
        '</div>'
        '</section>'
    )

    # Tutorials & Open Source
    tuts_sec = (
        '<section class="section">'
        '<div class="container">'
        '<div class="section-head">'
        '<div>'
        '<h2>Tutorials &amp; Open Source</h2>'
        f'<div class="section-sub">{esc(site["tutorials"]["home_subtitle"])}</div>'
        '</div>'
        '<div class="pill-group">'
        f'<a class="btn btn--sm" href="{esc(site["tutorials"]["docs_url"])}" target="_blank" rel="noopener">Read docs</a>'
        f'<a class="btn btn--sm" href="{esc(site["tutorials"]["github_url"])}" target="_blank" rel="noopener">GitHub</a>'
        '</div>'
        '</div>'
        f'{render_tutorial_cards(site, preview, used_imgs, on_home=True)}'
        '<div class="section-foot">'
        f'<a class="btn" {link_attrs("{{REL:tutorials}}", cfg["site_url"], preview)}>All tutorials, code &amp; writing</a>'
        '</div>'
        '</div>'
        '</section>'
    )

    # Talks (4) — NO top-right duplicate View all link!
    talk_by_id = {t["id"]: t for t in site["talks"]}
    feat_talks = [
        render_talk_card(talk_by_id[tid], site, preview, used_imgs, compact=True)
        for tid in cfg["featured_talk_ids"]
        if tid in talk_by_id
    ]
    talks_sec = (
        '<section class="section section--band">'
        '<div class="container">'
        '<div class="section-head"><h2>Talks</h2></div>'
        f'<div class="talks-home-grid">{"".join(feat_talks)}</div>'
        '<div class="section-foot">'
        f'<a class="btn" {link_attrs("{{REL:talks}}", cfg["site_url"], preview)}>All {len(site["talks"])} talks</a>'
        '</div>'
        '</div>'
        '</section>'
    )

    return hero + models_sec + news_sec + exp_sec + pubs_sec + tuts_sec + talks_sec


def render_models_page(site: Dict[str, Any], icons: Dict[str, str], preview: bool, used_imgs: Set[str]) -> str:
    grouped_cards = "".join(
        render_release_group_card(g, icons, preview, used_imgs, featured=True, eager=(i < 3))
        for i, g in enumerate(site["release_groups"])
    )

    all_cards = []
    for r in site["model_releases"]:
        cats = " ".join(r.get("categories") or [r["category"]])
        badge_html = f'<div class="rel-card-badge"><span class="badge badge--honor">{esc(r["badge"])}</span></div>' if r.get("badge") else ""
        all_cards.append(
            f'<article class="rel-card" data-open-release="{esc(r["id"])}" data-cat="{esc(cats)}">'
            f'<div class="rel-card-media">{img_tag(r["image"], r["name"], preview, used_imgs, loading="lazy")}</div>'
            '<div class="rel-card-body">'
            f'<div class="rel-card-top"><h3 class="rel-card-title">{esc(r["name"])}</h3><span class="rel-card-date">{esc(r["date"])}</span></div>'
            f'{badge_html}'
            f'<p class="rel-card-blurb">{esc(r["summary"])}</p>'
            f'<div class="rel-card-foot"><span>{esc(r["role"])}</span>'
            f'<button type="button" class="rel-details-btn" data-open-release="{esc(r["id"])}">Details{icons["chevron_right"]}</button></div>'
            '</div></article>'
        )

    timeline_items = []
    for r in sorted(site["model_releases"], key=lambda x: x["sort_date"], reverse=True):
        cats = " ".join(r.get("categories") or [r["category"]])
        timeline_items.append(
            f'<article class="rel-timeline-item" data-open-release="{esc(r["id"])}" data-cat="{esc(cats)}">'
            f'<div class="rel-timeline-date">{esc(r["date"])}</div>'
            f'<div class="rel-timeline-thumb">{img_tag(r["image"], r["name"], preview, used_imgs, loading="lazy")}</div>'
            '<div class="rel-timeline-info">'
            f'<h3>{esc(r["name"])}</h3>'
            f'<div class="rel-timeline-meta">{esc(r["subtitle"])} &middot; {esc(r["role"])}</div>'
            f'<p class="rel-timeline-desc">{esc(r["summary"])}</p>'
            '</div>'
            f'<button type="button" class="rel-details-btn" data-open-release="{esc(r["id"])}">Details{icons["chevron_right"]}</button>'
            '</article>'
        )

    return (
        '<div data-models-page>'
        '<section class="page-hero"><div class="container">'
        '<h1>Model Releases</h1>'
        '<p class="page-hero-lead">Publicly released models and research efforts at Google DeepMind, spanning Gemini, the Nano Banana series, and visual generation.</p>'
        '</div></section>'
        '<section class="section section--tight"><div class="container">'
        '<div class="section-head">'
        '<div class="pill-group" role="group" aria-label="Filter by model family">'
        '<button type="button" class="pill-btn js-model-cat" data-cat="all" aria-pressed="true">All</button>'
        '<button type="button" class="pill-btn js-model-cat" data-cat="gemini" aria-pressed="false">Gemini</button>'
        '<button type="button" class="pill-btn js-model-cat" data-cat="nano-banana" aria-pressed="false">Nano Banana</button>'
        '<button type="button" class="pill-btn js-model-cat" data-cat="visual" aria-pressed="false">Visual</button>'
        '</div>'
        '<div class="segmented" role="group" aria-label="Release layout">'
        '<button type="button" class="pill-btn js-model-view" data-view="grouped" aria-pressed="true">Grouped</button>'
        f'<button type="button" class="pill-btn js-model-view" data-view="all" aria-pressed="false">All ({len(site["model_releases"])})</button>'
        '<button type="button" class="pill-btn js-model-view" data-view="timeline" aria-pressed="false">Timeline</button>'
        '</div>'
        '</div>'
        f'<div class="releases-grid" data-model-pane="grouped">{grouped_cards}</div>'
        f'<div class="releases-grid" data-model-pane="all" hidden>{"".join(all_cards)}</div>'
        f'<div class="rel-timeline" data-model-pane="timeline" hidden>{"".join(timeline_items)}</div>'
        '</div></section>'
        '</div>'
    )


def render_publications_page(site: Dict[str, Any], icons: Dict[str, str], preview: bool, used_imgs: Set[str]) -> str:
    pubs = site["publications"]
    sel_count = sum(1 for p in pubs if p["selected"])
    years = sorted({p["year"] for p in pubs}, reverse=True)
    topics = sorted({tp for p in pubs for tp in p["topics"]})
    kinds = [("conference", "Conference"), ("journal", "Journal"), ("workshop", "Workshop"), ("thesis", "Dissertation"), ("report", "Technical Report")]

    year_sections = []
    for y in years:
        y_pubs = [p for p in pubs if p["year"] == y]
        cards = "".join(render_pub_card(p, site, preview, used_imgs, show_abstract_btn=True, show_summary=False) for p in y_pubs)
        year_sections.append(
            f'<h2 class="year-heading" data-pub-year-head="{y}">{y} <span class="year-count">{len(y_pubs)}</span></h2>'
            f'<div class="pub-list" data-pub-year-list="{y}">{cards}</div>'
        )

    return (
        '<div data-pubs-page>'
        '<section class="page-hero"><div class="container page-hero-row">'
        '<div>'
        '<h1>Publications</h1>'
        f'<p class="page-hero-lead">{len(pubs)} works spanning conference and journal papers, workshops, reports, and my PhD dissertation (2018–2025).</p>'
        '</div>'
        '<div class="page-hero-actions">'
        f'<button type="button" class="btn js-copy-all-bib">{icons["copy"]}Copy all BibTeX</button>'
        '<a class="btn" href="https://scholar.google.com/citations?user=69hFZp4AAAAJ&hl=en" target="_blank" rel="noopener">Google Scholar</a>'
        '</div>'
        '</div></section>'
        '<section class="section section--tight"><div class="container">'
        '<div class="pub-controls">'
        f'<div class="search-input-wrap">{icons["search"]}'
        '<input type="search" class="search-input js-pub-search" placeholder="Search title, author, venue, or abstract..." aria-label="Search publications">'
        '</div>'
        '<div class="segmented" role="group" aria-label="Publication scope">'
        f'<button type="button" class="pill-btn js-pub-scope" data-scope="all" aria-pressed="true">All ({len(pubs)})</button>'
        f'<button type="button" class="pill-btn js-pub-scope" data-scope="selected" aria-pressed="false">Selected ({sel_count})</button>'
        '</div>'
        '<select class="filter-select js-pub-kind" aria-label="Filter by publication type">'
        '<option value="all">All types</option>'
        + "".join(f'<option value="{k}">{lbl}</option>' for k, lbl in kinds)
        + '</select>'
        '<select class="filter-select js-pub-topic" aria-label="Filter by topic">'
        '<option value="all">All topics</option>'
        + "".join(f'<option value="{esc(tp)}">{esc(tp)}</option>' for tp in topics)
        + '</select>'
        '<select class="filter-select js-pub-year" aria-label="Filter by year">'
        '<option value="all">All years</option>'
        + "".join(f'<option value="{y}">{y}</option>' for y in years)
        + '</select>'
        '</div>'
        '<div class="sub-toolbar">'
        f'<span class="js-pub-count">Showing {len(pubs)} of {len(pubs)} publications</span>'
        '<button type="button" class="pill-btn js-pub-group" aria-pressed="true">Group by year</button>'
        '</div>'
        f'{"".join(year_sections)}'
        '</div></section>'
        '</div>'
    )


def render_tutorials_page(site: Dict[str, Any], icons: Dict[str, str], preview: bool, used_imgs: Set[str]) -> str:
    tuts = site["tutorials"]
    cfg = site["config"]

    tabs = []
    panes = []
    for i, tr in enumerate(tuts["tracks"]):
        tabs.append(
            f'<button type="button" class="pill-btn js-track-tab" data-track="{esc(tr["id"])}" aria-pressed="{"true" if i == 0 else "false"}">{esc(tr["label"])}</button>'
        )
        rows = []
        for e in tr["entries"]:
            twin = (
                f'<a class="btn btn--sm" href="{esc(e["twin_url"])}" target="_blank" rel="noopener">{esc(e["twin_label"])}</a>'
                if e.get("twin_url") else ""
            )
            sh = esc(f"{e['code']} {e['title']} {e['tag']} {tr['label']}".lower())
            rows.append(
                f'<div class="nb-row" data-nb-row data-search="{sh}">'
                '<div class="nb-left">'
                f'<span class="nb-code">{esc(e["code"])}</span>'
                f'<a class="nb-title" href="{esc(e["url"])}" target="_blank" rel="noopener">{esc(e["title"])}</a>'
                f'<span class="nb-tag">{esc(e["tag"])}</span>'
                '</div>'
                f'<div class="nb-right">{twin}</div>'
                '</div>'
            )
        panes.append(
            f'<div data-track-pane="{esc(tr["id"])}"{" hidden" if i > 0 else ""}>'
            f'<p class="explorer-desc">{esc(tr["description"])}</p>'
            f'<div class="nb-list">{"".join(rows)}</div>'
            '</div>'
        )

    repos_html = "".join(
        '<article class="repo-card">'
        '<div class="repo-top">'
        f'<a class="repo-name" href="{esc(r["url"])}" target="_blank" rel="noopener">{esc(r["name"])}</a>'
        f'<span class="repo-stars">{icons["star"]}{esc(r["stars"])}</span>'
        '</div>'
        f'<p class="repo-desc">{esc(r["description"])}</p>'
        f'<div class="repo-lang">{esc(r["lang"])}</div>'
        '</article>'
        for r in tuts["repos"]
    )

    es = tuts["essay"]
    return (
        '<div data-tutorials-page>'
        '<section class="page-hero"><div class="container page-hero-row">'
        '<div>'
        '<h1>Tutorials &amp; Writing</h1>'
        f'<p class="page-hero-lead">{esc(tuts["subtitle"])}</p>'
        '</div>'
        '<div class="page-hero-actions">'
        f'<a class="btn" href="{esc(tuts["docs_url"])}" target="_blank" rel="noopener">Read docs</a>'
        '<button type="button" class="btn" data-cite-key="uvadlc">Cite</button>'
        f'<a class="btn" href="{esc(tuts["github_url"])}" target="_blank" rel="noopener">GitHub</a>'
        '</div>'
        '</div></section>'
        f'<section class="section section--tight"><div class="container">{render_tutorial_cards(site, preview, used_imgs, on_home=False)}</div></section>'
        '<section class="section section--band" id="notebook-explorer"><div class="container">'
        '<div class="section-head"><h2>Notebook Explorer</h2></div>'
        '<div class="explorer-bar">'
        f'<div class="pill-group" role="tablist" aria-label="Tutorial tracks">{"".join(tabs)}</div>'
        f'<div class="search-input-wrap" style="max-width:300px">{icons["search"]}'
        '<input type="search" class="search-input js-nb-search" placeholder="Search all notebooks..." aria-label="Search notebooks">'
        '</div>'
        '</div>'
        f'{"".join(panes)}'
        '</div></section>'
        '<section class="section"><div class="container">'
        '<div class="section-head"><h2>Open-Source Repositories</h2></div>'
        f'<div class="repo-grid">{repos_html}</div>'
        '</div></section>'
        '<section class="section section--band"><div class="container">'
        '<div class="section-head"><h2>Writing &amp; Essays</h2></div>'
        '<article class="writing-card">'
        '<div>'
        f'<h3><a {link_attrs(es["url"], cfg["site_url"], preview)}>{esc(es["title"])}</a></h3>'
        f'<div class="tut-meta">{esc(es["date"])} &middot; {esc(es["read_time"])}</div>'
        f'<p class="tut-desc">{esc(es["summary"])}</p>'
        f'<div class="tut-links"><a class="btn btn--sm" {link_attrs(es["url"], cfg["site_url"], preview)}>Read essay</a></div>'
        '</div>'
        f'<div class="writing-thumb">{img_tag(es["image"], es["title"], preview, used_imgs, loading="lazy")}</div>'
        '</article>'
        '</div></section>'
        '</div>'
    )


def render_talks_page(site: Dict[str, Any], _icons: Dict[str, str], preview: bool, used_imgs: Set[str]) -> str:
    talks = site["talks"]
    years = sorted({t["year"] for t in talks}, reverse=True)
    sel_n = sum(1 for t in talks if t["selected"])
    vid_n = sum(1 for t in talks if t["has_video"])
    sli_n = sum(1 for t in talks if t["has_slides"])

    sections = []
    for y in years:
        yt = [t for t in talks if t["year"] == y]
        cards = "".join(render_talk_card(t, site, preview, used_imgs, compact=False) for t in yt)
        sections.append(
            f'<h2 class="year-heading" data-talk-year-head="{y}">{y} <span class="year-count">{len(yt)}</span></h2>'
            f'<div class="pub-list" data-talk-year-list="{y}">{cards}</div>'
        )

    return (
        '<div data-talks-page>'
        '<section class="page-hero"><div class="container">'
        '<h1>Talks</h1>'
        '<p class="page-hero-lead">Invited talks, conference presentations, lectures, podcasts, and public appearances.</p>'
        '</div></section>'
        '<section class="section section--tight"><div class="container">'
        '<div class="sub-toolbar" style="flex-wrap:wrap">'
        '<div class="pill-group" role="group" aria-label="Filter talks">'
        f'<button type="button" class="pill-btn js-talk-filter" data-filter="all" aria-pressed="true">All ({len(talks)})</button>'
        f'<button type="button" class="pill-btn js-talk-filter" data-filter="selected" aria-pressed="false">Selected ({sel_n})</button>'
        f'<button type="button" class="pill-btn js-talk-filter" data-filter="video" aria-pressed="false">With video ({vid_n})</button>'
        f'<button type="button" class="pill-btn js-talk-filter" data-filter="slides" aria-pressed="false">With slides ({sli_n})</button>'
        '</div>'
        f'<span class="js-talk-count">Showing {len(talks)} of {len(talks)}</span>'
        '</div>'
        f'{"".join(sections)}'
        '</div></section>'
        '</div>'
    )


def render_experience_page(site: Dict[str, Any], icons: Dict[str, str], preview: bool, used_imgs: Set[str]) -> str:
    cfg = site["config"]
    cv_href = media_href(cfg["cv_pdf"], cfg["site_url"], preview)

    def role_block(r: Dict[str, Any]) -> str:
        org_html = (
            f'<a href="{esc(r["org_url"])}" target="_blank" rel="noopener">{esc(r["org"])}</a>'
            if r.get("org_url") else esc(r["org"])
        )
        logo_cls = "org-logo org-logo--full" if r["logo"] in ("logo_deepmind.webp", "logo_nxai.webp") else "org-logo"
        subm = f'<div class="role-submeta">{esc(r["sub_meta"])}</div>' if r.get("sub_meta") else ""
        bullets = (
            '<ul class="role-bullets">' + "".join(f"<li>{esc(b)}</li>" for b in r["bullets"]) + "</ul>"
            if r.get("bullets") else ""
        )
        return (
            '<div class="role-item">'
            f'<div class="{logo_cls}">{img_tag(r["logo"], r["org"], preview, used_imgs, loading="lazy")}</div>'
            '<div>'
            f'<div class="role-head"><h3 class="role-title">{esc(r["role"])}</h3><span class="role-dates">{esc(r["dates"])}</span></div>'
            f'<div class="role-org">{org_html} &middot; {esc(r["location"])}</div>'
            f'{subm}'
            f'<p class="role-desc">{esc(r["summary"])}</p>'
            f'{bullets}'
            '</div></div>'
        )

    main_roles = "".join(role_block(r) for r in site["experience"] if not r["earlier"])
    earlier_roles = "".join(role_block(r) for r in site["experience"] if r["earlier"])
    exp_open = bool(cfg.get("show_older_roles_expanded"))

    edu_cards = "".join(
        '<div class="honor-card">'
        f'<div class="honor-card-head"><h3>{esc(ed["degree"])}</h3><span class="role-dates">{esc(ed["institution"])}</span></div>'
        f'<div class="info-card-role">{esc(ed["meta"])}</div>'
        f'<p class="honor-card-detail">{esc(ed["detail"])}</p>'
        + (
            '<div class="pub-links">'
            + "".join(f'<a class="btn btn--sm" {link_attrs(lk["url"], cfg["site_url"], preview)}>{esc(lk["label"])}</a>' for lk in ed["links"])
            + "</div>"
            if ed.get("links") else ""
        )
        + '</div>'
        for ed in site["education"]
    )

    honors_cards = []
    for h in site["honors"]:
        title_html = (
            f'<a href="{esc(h["url"])}" target="_blank" rel="noopener">{esc(h["title"])}</a>'
            if h.get("url") else esc(h["title"])
        )
        banner = (
            f'<div class="ellis-banner-wrap">{img_tag(h["banner"], h["title"], preview, used_imgs, loading="lazy")}</div>'
            if h.get("banner") else ""
        )
        honors_cards.append(
            '<div class="honor-card">'
            f'<div class="honor-card-head"><h3>{title_html}</h3><span class="role-dates">{esc(h["year"])}</span></div>'
            f'<div class="info-card-role">{esc(h["issuer"])}</div>'
            f'<p class="honor-card-detail">{esc(h["detail"])}</p>'
            f'{banner}'
            '</div>'
        )

    def course_cards(lst: List[Dict[str, Any]]) -> str:
        out = []
        for c in lst:
            lks = (
                '<div class="pub-links">'
                + "".join(f'<a class="btn btn--sm" {link_attrs(lk["url"], cfg["site_url"], preview)}>{esc(lk["label"])}</a>' for lk in c["links"])
                + "</div>"
                if c.get("links") else ""
            )
            out.append(
                '<div class="info-card">'
                f'<h3>{esc(c["title"])}</h3>'
                f'<div class="info-card-role">{esc(c["role"])}</div>'
                f'<p class="info-card-desc">{esc(c["description"])}</p>'
                f'{lks}'
                '</div>'
            )
        return f'<div class="teaching-grid">{"".join(out)}</div>'

    sv = site["service"]
    org_links = ", ".join(
        f'<a href="{esc(x["url"])}" target="_blank" rel="noopener">{esc(x["label"])}</a>' for x in sv["organized"]
    )

    patents_sec = ""
    if cfg.get("show_patents"):
        p_rows = "".join(
            '<div class="patent-row">'
            f'<a class="patent-num" href="{esc(p["url"])}" target="_blank" rel="noopener">{esc(p["number"])}</a>'
            f'<span class="badge {"badge--upcoming" if p["status"] == "Granted" else "badge--neutral"}">{esc(p["status"])}</span>'
            f'<div><div class="patent-title">{esc(p["title"])}</div><div class="patent-assignee">{esc(p["assignee"])}</div></div>'
            f'<span class="patent-date">{esc(p["date"])}</span>'
            '</div>'
            for p in site["patents"]
        )
        patents_sec = (
            '<section class="exp-section" id="patents">'
            '<h2>Patents</h2>'
            f'<div class="patents-list">{p_rows}</div>'
            '</section>'
        )

    anchors = [
        ("Roles", "#roles"),
        ("Education", "#education"),
        ("Honors", "#honors"),
        ("Teaching", "#teaching"),
        ("Service", "#service"),
    ]
    if cfg.get("show_patents"):
        anchors.append(("Patents", "#patents"))

    return (
        '<section class="page-hero"><div class="container">'
        '<div class="page-hero-row">'
        '<div>'
        '<h1>Experience</h1>'
        '<p class="page-hero-lead">Roles, education, honors, teaching, and academic service.</p>'
        '</div>'
        '<div class="page-hero-actions">'
        f'<a class="btn btn--solid" href="{esc(cv_href)}" target="_blank" rel="noopener">{icons["download"]}Download CV</a>'
        f'<button type="button" class="btn js-print-cv">{icons["printer"]}Print CV</button>'
        '</div>'
        '</div>'
        '<div class="anchor-pills">'
        + "".join(f'<a href="{href}">{lbl}</a>' for lbl, href in anchors)
        + '</div>'
        '</div></section>'
        '<div class="container">'
        '<section class="exp-section" id="roles">'
        '<h2>Roles</h2>'
        f'<div class="role-list">{main_roles}</div>'
        '<div class="earlier-roles-toggle">'
        f'<button type="button" class="btn btn--sm js-toggle-older-roles" aria-expanded="{"true" if exp_open else "false"}" aria-controls="earlier-roles-wrap">'
        + ("Hide earlier roles" if exp_open else "Show 4 earlier roles (2016–2019)")
        + '</button>'
        '</div>'
        f'<div class="earlier-roles-wrap role-list" id="earlier-roles-wrap"{"" if exp_open else " hidden"}>{earlier_roles}</div>'
        '</section>'
        '<section class="exp-section" id="education">'
        '<h2>Education</h2>'
        f'<div class="honors-full-grid">{edu_cards}</div>'
        '</section>'
        '<section class="exp-section" id="honors">'
        '<h2>Honors &amp; Awards</h2>'
        f'<div class="honors-full-grid">{"".join(honors_cards)}</div>'
        '</section>'
        '<section class="exp-section" id="teaching">'
        '<h2>Teaching &amp; Supervision</h2>'
        '<h3>MSc Artificial Intelligence Courses (University of Amsterdam)</h3>'
        f'{course_cards(site["teaching"]["msc_courses"])}'
        '<h3>PhD-Level Courses &amp; Summer Schools</h3>'
        f'{course_cards(site["teaching"]["phd_courses"])}'
        '<h3>Student Supervision</h3>'
        '<ul class="simple-list">' + "".join(f"<li>{esc(s)}</li>" for s in site["teaching"]["supervision"]) + '</ul>'
        '</section>'
        '<section class="exp-section" id="service">'
        '<h2>Academic Service</h2>'
        '<div class="service-grid">'
        f'<div class="service-row"><div class="service-label">Organized</div><div>{org_links}</div></div>'
        f'<div class="service-row"><div class="service-label">Reviewer</div><div>{esc(", ".join(sv["reviewer"]))}</div></div>'
        f'<div class="service-row"><div class="service-label">Volunteer</div><div>{esc(", ".join(sv["volunteer"]))}</div></div>'
        f'<div class="service-row"><div class="service-label">Presented at</div><div>{esc(", ".join(sv["presented"]))}</div></div>'
        '</div>'
        '</section>'
        f'{patents_sec}'
        '</div>'
    )


def render_news_page(site: Dict[str, Any], _icons: Dict[str, str], preview: bool, _used_imgs: Set[str]) -> str:
    items = site["news"]
    years = sorted({n["year"] for n in items}, reverse=True)
    pills = [f'<button type="button" class="pill-btn js-news-year" data-year="all" aria-pressed="true">All ({len(items)})</button>']
    for y in years:
        pills.append(f'<button type="button" class="pill-btn js-news-year" data-year="{y}" aria-pressed="false">{y}</button>')

    groups = []
    for y in years:
        yn = [n for n in items if n["year"] == y]
        rows = "".join(
            f'<div class="news-row"><div class="news-date">{esc(n["date"])}</div><div class="news-text">{resolve_links(n["html"], preview)}</div></div>'
            for n in yn
        )
        groups.append(
            f'<div data-news-group="{y}">'
            f'<h2 class="year-heading">{y} <span class="year-count">{len(yn)}</span></h2>'
            f'<div class="news-list">{rows}</div>'
            '</div>'
        )

    return (
        '<div data-news-page>'
        '<section class="page-hero"><div class="container">'
        '<h1>News</h1>'
        '<p class="page-hero-lead">Updates, releases, papers, talks, and milestones from 2020 to 2026.</p>'
        '</div></section>'
        '<section class="section section--tight"><div class="container">'
        f'<div class="pill-group" role="group" aria-label="Filter news by year" style="margin-bottom:20px">{"".join(pills)}</div>'
        f'{"".join(groups)}'
        '</div></section>'
        '</div>'
    )


def render_essay_page(site: Dict[str, Any], icons: Dict[str, str], preview: bool, used_imgs: Set[str]) -> str:
    cfg = site["config"]
    prof = site["profile"]
    raw_body = (POSTS_DIR / "categorical-nf.html").read_text(encoding="utf-8")

    # Replace {{IMG:filename}} placeholders
    def repl_img(m: re.Match[str]) -> str:
        fname = m.group(1)
        used_imgs.add(fname)
        if preview:
            return f'" data-asset="{esc(fname)}'
        return f"/assets/img/{fname}"

    body_html = resolve_links(raw_body, preview)
    if preview:
        body_html = re.sub(
            r'src="\{\{IMG:([^}]+)\}\}"',
            lambda m: (used_imgs.add(m.group(1)) or f'data-asset="{esc(m.group(1))}"'),
            body_html,
        )
    else:
        body_html = re.sub(
            r'\{\{IMG:([^}]+)\}\}',
            lambda m: (used_imgs.add(m.group(1)) or f'/assets/img/{m.group(1)}'),
            body_html,
        )

    return (
        '<article class="essay-wrap">'
        f'<a class="essay-back" {link_attrs("{{REL:tutorials}}", cfg["site_url"], preview)}>{icons["chevron_left"]}Tutorials &amp; Writing</a>'
        '<h1>Normalizing Flows on Categorical Data</h1>'
        '<p class="essay-subtitle">A brief introduction to Categorical Normalizing Flows and GraphCNF</p>'
        '<div class="essay-meta">Phillip Lippe &middot; Jan 23, 2021 &middot; 7 min read</div>'
        '<div class="essay-actions">'
        '<a class="btn btn--sm" href="https://openreview.net/pdf?id=-GLNZeVDuik" target="_blank" rel="noopener">Paper PDF</a>'
        '<a class="btn btn--sm" href="https://github.com/phlippe/CategoricalNF" target="_blank" rel="noopener">Code</a>'
        f'<a class="btn btn--sm" {link_attrs("/media/CategoricalNF_Slides.pdf", cfg["site_url"], preview)}>Slides</a>'
        f'<a class="btn btn--sm" {link_attrs("/media/CategoricalNF_Poster.pdf", cfg["site_url"], preview)}>Poster</a>'
        '<button type="button" class="btn btn--sm" data-cite-key="lippe-2021-categorical">Cite</button>'
        '</div>'
        f'<div class="essay-body">{body_html}</div>'
        '<aside class="author-card">'
        f'{img_tag(prof["avatar"], prof["name"], preview, used_imgs, loading="lazy")}'
        '<div>'
        f'<div class="author-card-name"><a {link_attrs("{{REL:home}}", cfg["site_url"], preview)}>{esc(prof["name"])}</a></div>'
        f'<div class="author-card-role">{esc(prof["title"])} at {esc(prof["affiliation"])} &middot; {esc(prof["location"])}</div>'
        '</div>'
        '</aside>'
        '</article>'
    )


def render_404_page(site: Dict[str, Any], icons: Dict[str, str], preview: bool, _used_imgs: Set[str]) -> str:
    cfg = site["config"]
    quick = [
        ("Models", "{{REL:models}}"),
        ("Publications", "{{REL:publications}}"),
        ("Tutorials", "{{REL:tutorials}}"),
        ("Talks", "{{REL:talks}}"),
        ("Experience", "{{REL:experience}}"),
        ("News", "{{REL:news}}"),
    ]
    return (
        '<section class="notfound-wrap">'
        '<div class="notfound-code" aria-hidden="true">404</div>'
        '<h1 class="notfound-title">Page not found</h1>'
        '<p class="notfound-desc">The page you are looking for may have moved or been removed. Try searching the site or head back home.</p>'
        '<div class="notfound-actions">'
        f'<a class="btn btn--solid" {link_attrs("{{REL:home}}", cfg["site_url"], preview)}>Back to Home</a>'
        f'<button type="button" class="btn js-open-search">{icons["search"]}Search site</button>'
        '</div>'
        '<div class="notfound-links">'
        + "".join(f'<a class="btn btn--sm" {link_attrs(u, cfg["site_url"], preview)}>{lbl}</a>' for lbl, u in quick)
        + '</div>'
        '</section>'
    )


THEME_INIT_JS = (
    "(function(){try{var m=localStorage.getItem('pl_theme')||'system';"
    "var d=m==='system'?(window.matchMedia&&window.matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light'):m;"
    "document.documentElement.setAttribute('data-theme',d);"
    "document.documentElement.setAttribute('data-theme-mode',m);}catch(e){}})();"
)


def wrap_static_page(
    site: Dict[str, Any],
    icons: Dict[str, str],
    client_json: str,
    route: str,
    title: str,
    desc: str,
    body_html: str,
    is_404: bool = False,
) -> str:
    cfg = site["config"]
    prof = site["profile"]
    site_url = cfg["site_url"].rstrip("/")
    canonical = site_url + (route if route != "/404" else "/404.html")
    og_img = site_url + "/assets/brand/og-image.png"

    jsonld = {
        "@context": "https://schema.org",
        "@type": "Person" if route == "/" else "WebPage",
        "name": prof["name"] if route == "/" else title,
        "url": canonical,
        "description": desc,
    }
    if route == "/":
        jsonld["jobTitle"] = prof["title"]
        jsonld["worksFor"] = {"@type": "Organization", "name": prof["affiliation"], "url": prof["affiliation_url"]}
        jsonld["sameAs"] = [lk["url"] for lk in prof["links_primary"] if lk["url"].startswith("http")]

    sc_cfg = cfg.get("statcounter") or {}
    statcounter_html = ""
    if sc_cfg.get("enabled") and sc_cfg.get("project") and sc_cfg.get("security"):
        sc_proj = int(sc_cfg["project"])
        sc_sec = esc(sc_cfg["security"])
        statcounter_html = (
            "<!-- Default Statcounter code for Personal Website\n"
            "https://phlippe.github.io/ -->\n"
            '<script type="text/javascript">\n'
            f"var sc_project={sc_proj};\n"
            "var sc_invisible=1;\n"
            f'var sc_security="{sc_sec}";\n'
            "</script>\n"
            '<script type="text/javascript"\n'
            'src="https://www.statcounter.com/counter/counter.js"\n'
            "async></script>\n"
            '<noscript><div class="statcounter"><a title="Web Analytics\n'
            'Made Easy - Statcounter" href="https://statcounter.com/"\n'
            'target="_blank"><img class="statcounter"\n'
            f'src="https://c.statcounter.com/{sc_proj}/0/{sc_sec}/1/"\n'
            'alt="Web Analytics Made Easy - Statcounter"\n'
            'referrerPolicy="no-referrer-when-downgrade"></a></div></noscript>\n'
            "<!-- End of Statcounter Code -->\n"
        )

    robots_meta = '<meta name="robots" content="noindex">' if is_404 else ""
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>{esc(title)}</title>\n"
        f'<meta name="description" content="{esc(desc)}">\n'
        f"{robots_meta}"
        f'<link rel="canonical" href="{esc(canonical)}">\n'
        '<link rel="icon" type="image/svg+xml" href="/assets/brand/favicon.svg">\n'
        '<link rel="icon" type="image/png" sizes="32x32" href="/assets/brand/favicon-32.png">\n'
        '<link rel="apple-touch-icon" sizes="180x180" href="/assets/brand/apple-touch-icon.png">\n'
        '<link rel="preload" as="font" type="font/woff2" href="/assets/fonts/google-sans-normal-latin.woff2" crossorigin>\n'
        '<meta property="og:type" content="website">\n'
        f'<meta property="og:site_name" content="{esc(prof["name"])}">\n'
        f'<meta property="og:title" content="{esc(title)}">\n'
        f'<meta property="og:description" content="{esc(desc)}">\n'
        f'<meta property="og:url" content="{esc(canonical)}">\n'
        f'<meta property="og:image" content="{esc(og_img)}">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
        f'<meta name="twitter:title" content="{esc(title)}">\n'
        f'<meta name="twitter:description" content="{esc(desc)}">\n'
        f'<meta name="twitter:image" content="{esc(og_img)}">\n'
        f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False, separators=(",", ":"))}</script>\n'
        f"<script>{THEME_INIT_JS}</script>\n"
        '<link rel="stylesheet" href="/assets/styles.css">\n'
        "</head>\n"
        '<body data-asset-prefix="/assets/img/">\n'
        '<a class="skip-link" href="#main-content">Skip to content</a>\n'
        f'{render_navbar(site, icons, route, preview=False)}\n'
        f'<main id="main-content">{body_html}</main>\n'
        f'{render_footer(site, icons, preview=False)}\n'
        f'{render_modals(icons)}\n'
        '<script src="/assets/site-data.js" defer></script>\n'
        '<script src="/assets/app.js" defer></script>\n'
        f"{statcounter_html}"
        "</body>\n</html>\n"
    )


def render_redirect_stub(target: str, site_url: str) -> str:
    base = site_url.rstrip("/")
    canonical_path = target.split("#", 1)[0]
    canonical_url = base + canonical_path
    full_target = target
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="robots" content="noindex">'
        f'<link rel="canonical" href="{esc(canonical_url)}">'
        f'<meta http-equiv="refresh" content="0; url={esc(full_target)}">'
        f'<title>Redirecting…</title>'
        f'<script>location.replace({json.dumps(full_target)});</script>'
        "</head><body>"
        f'<p>Redirecting to <a href="{esc(full_target)}">{esc(full_target)}</a>.</p>'
        "</body></html>\n"
    )


def build_all(dist_dir: Path, preview_path: Path, build_dist: bool, build_preview: bool, check: bool) -> None:
    site = load_json(DATA_DIR / "site.json")
    redirects = load_json(DATA_DIR / "redirects.json")
    icons = load_json(DATA_DIR / "icons.json")
    styles_css = (SRC / "styles.css").read_text(encoding="utf-8")
    app_js = (SRC / "app.js").read_text(encoding="utf-8")

    # --check validations
    if check:
        rel_ids = [r["id"] for r in site["model_releases"]]
        grp_ids: List[str] = []
        for g in site["release_groups"]:
            grp_ids.extend(g["editions"])
        if len(rel_ids) != len(set(rel_ids)):
            raise SystemExit("CHECK FAILED: duplicate release ID in model_releases")
        if len(grp_ids) != len(set(grp_ids)) or set(rel_ids) != set(grp_ids):
            raise SystemExit(f"CHECK FAILED: release_groups coverage mismatch: {set(rel_ids) ^ set(grp_ids)}")
        for slug in redirects:
            if slug.lower().startswith("biscuit") or slug.lower().startswith("pderefiner"):
                raise SystemExit(f"CHECK FAILED: forbidden redirect route {slug}")
            if slug.strip("/") in {"", "models", "publications", "tutorials", "talks", "experience", "news", "post/categorical-nf"}:
                raise SystemExit(f"CHECK FAILED: redirect collides with canonical page: {slug}")

    client_data = build_client_data(site, icons)
    client_json = json.dumps(client_data, ensure_ascii=False, separators=(",", ":"))
    prof = site["profile"]
    cfg = site["config"]

    pages_spec = [
        ("/", f"{prof['name']}", prof["tagline"], render_home_page, False),
        ("/models/", f"Models · {prof['name']}", "Publicly released models and research efforts at Google DeepMind.", render_models_page, False),
        ("/publications/", f"Publications · {prof['name']}", "Publications, papers, workshops, and PhD dissertation by Phillip Lippe.", render_publications_page, False),
        ("/tutorials/", f"Tutorials & Writing · {prof['name']}", "UvA Deep Learning Tutorials in PyTorch, JAX/Flax, and Training Models at Scale.", render_tutorials_page, False),
        ("/talks/", f"Talks · {prof['name']}", "Invited talks, conference presentations, lectures, and podcasts by Phillip Lippe.", render_talks_page, False),
        ("/experience/", f"Experience · {prof['name']}", "Experience, education, honors, teaching, service, and patents.", render_experience_page, False),
        ("/news/", f"News · {prof['name']}", "Updates, releases, papers, talks, and milestones from 2020 to 2026.", render_news_page, False),
        ("/post/categorical-nf/", f"Normalizing Flows on Categorical Data · {prof['name']}", "A brief introduction to Categorical Normalizing Flows and GraphCNF.", render_essay_page, False),
        ("/404", f"Page not found · {prof['name']}", "Page not found.", render_404_page, True),
    ]

    used_imgs_static: Set[str] = set()
    # Add all model release images so modal images are always counted
    for r in site["model_releases"]:
        if r.get("image"):
            used_imgs_static.add(r["image"])

    if build_dist:
        if dist_dir.exists():
            shutil.rmtree(dist_dir)
        dist_dir.mkdir(parents=True, exist_ok=True)

        # Copy fonts, brand, images
        shutil.copytree(ASSETS_DIR / "fonts", dist_dir / "assets" / "fonts")
        shutil.copytree(ASSETS_DIR / "brand", dist_dir / "assets" / "brand")
        shutil.copytree(ASSETS_DIR / "img", dist_dir / "assets" / "img")

        # Write CSS + JS + shared site data
        full_css = build_font_css(preview=False) + "\n" + styles_css
        (dist_dir / "assets" / "styles.css").write_text(full_css, encoding="utf-8")
        (dist_dir / "assets" / "site-data.js").write_text(f"window.__SITE_DATA__={client_json};\n", encoding="utf-8")
        (dist_dir / "assets" / "app.js").write_text(app_js, encoding="utf-8")

        # Render 9 pages
        for route, title, desc, fn, is_404 in pages_spec:
            body = fn(site, icons, False, used_imgs_static)
            doc = wrap_static_page(site, icons, client_json, route, title, desc, body, is_404=is_404)
            if route == "/":
                out = dist_dir / "index.html"
            elif route == "/404":
                out = dist_dir / "404.html"
            else:
                out = dist_dir / route.strip("/") / "index.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(doc, encoding="utf-8")

        # Write 30 cite.bib files under /publication/<slug>/cite.bib
        for p in site["publications"]:
            bib_path = dist_dir / "publication" / p["slug"] / "cite.bib"
            bib_path.parent.mkdir(parents=True, exist_ok=True)
            bib_path.write_text(p["bibtex"].strip() + "\n", encoding="utf-8")

        # Write redirect stubs
        for rpath, target in sorted(redirects.items()):
            out = dist_dir / rpath.strip("/") / "index.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(render_redirect_stub(target, cfg["site_url"]), encoding="utf-8")

        # Copy media/ into dist/media/ (skipping .DS_Store and .gitkeep)
        media_src = ROOT / "media"
        if media_src.exists():
            media_dst = dist_dir / "media"
            media_dst.mkdir(parents=True, exist_ok=True)
            for item in sorted(media_src.iterdir()):
                if item.name in (".DS_Store", ".gitkeep") or item.name.startswith("."):
                    continue
                if item.is_file():
                    shutil.copy2(item, media_dst / item.name)

        # sitemap.xml (8 canonical URLs)
        site_url = cfg["site_url"].rstrip("/")
        canonical_routes = [r for r, _, _, _, is_404 in pages_spec if not is_404]
        sm_entries = "\n".join(f"  <url><loc>{esc(site_url + r)}</loc></url>" for r in canonical_routes)
        (dist_dir / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{sm_entries}\n"
            "</urlset>\n",
            encoding="utf-8",
        )

        # robots.txt & .nojekyll
        (dist_dir / "robots.txt").write_text(
            f"User-agent: *\nAllow: /\nSitemap: {site_url}/sitemap.xml\n",
            encoding="utf-8",
        )
        (dist_dir / ".nojekyll").write_text("", encoding="utf-8")

        if check:
            if (dist_dir / "BISCUIT").exists():
                raise SystemExit("CHECK FAILED: dist/BISCUIT must never exist!")
            if not (dist_dir / ".nojekyll").exists():
                raise SystemExit("CHECK FAILED: dist/.nojekyll missing!")
            disk_imgs = {p.name for p in (ASSETS_DIR / "img").glob("*.webp")}
            missing = used_imgs_static - disk_imgs
            if missing:
                raise SystemExit(f"CHECK FAILED: missing images in src/assets/img/: {sorted(missing)}")
            orphans = disk_imgs - used_imgs_static
            if orphans:
                # Allow ellis_banner_2026.webp or logo_ellis_icon.webp if toggle switched
                allowed_toggle = {"ellis_banner_2026.webp", "logo_ellis_icon.webp"}
                real_orphans = orphans - allowed_toggle
                if real_orphans:
                    raise SystemExit(f"CHECK FAILED: orphan images in src/assets/img/: {sorted(real_orphans)}")

    if build_preview:
        used_imgs_prev: Set[str] = set()
        for r in site["model_releases"]:
            if r.get("image"):
                used_imgs_prev.add(r["image"])

        views_html = []
        for route, _title, _desc, fn, _is_404 in pages_spec:
            inner = fn(site, icons, True, used_imgs_prev)
            active_cls = " active" if route == "/" else ""
            views_html.append(f'<div class="preview-view{active_cls}" data-route="{esc(route)}">{inner}</div>')

        # Build deduplicated WebP data URI dictionary
        img_map: Dict[str, str] = {}
        for name in sorted(used_imgs_prev):
            raw = (ASSETS_DIR / "img" / name).read_bytes()
            img_map[name] = "data:image/webp;base64," + base64.b64encode(raw).decode("ascii")

        fav_b64 = base64.b64encode((ASSETS_DIR / "brand" / "favicon.svg").read_bytes()).decode("ascii")
        inline_css = build_font_css(preview=True) + "\n" + styles_css
        img_json = json.dumps(img_map, ensure_ascii=False, separators=(",", ":"))

        preview_doc = (
            "<!doctype html>\n"
            '<html lang="en">\n<head>\n'
            '<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
            f"<title>{esc(prof['name'])} (Offline Preview)</title>\n"
            f'<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,{fav_b64}">\n'
            f"<script>{THEME_INIT_JS}</script>\n"
            f"<style>{inline_css}</style>\n"
            "</head>\n"
            '<body data-preview="1">\n'
            '<a class="skip-link" href="#main-content">Skip to content</a>\n'
            f'{render_navbar(site, icons, "/", preview=True)}\n'
            f'<main id="main-content">{"".join(views_html)}</main>\n'
            f'{render_footer(site, icons, preview=True)}\n'
            f'{render_modals(icons)}\n'
            f"<script>window.__IMG_ASSETS__={img_json};window.__SITE_DATA__={client_json};</script>\n"
            f"<script>{app_js}</script>\n"
            "</body>\n</html>\n"
        )
        preview_path.parent.mkdir(parents=True, exist_ok=True)
        preview_path.write_text(preview_doc, encoding="utf-8")

    print(
        f"Build complete! dist={'YES' if build_dist else 'skip'} "
        f"preview={'YES' if build_preview else 'skip'} "
        f"images={len(used_imgs_static) if build_dist else len(used_imgs_prev)}"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Build phlippe.github.io static site and offline preview.")
    ap.add_argument("--dist-only", action="store_true", help="Only build dist/")
    ap.add_argument("--preview-only", action="store_true", help="Only build preview.html")
    ap.add_argument("--check", action="store_true", help="Run strict integrity checks")
    ap.add_argument("--out-dir", default=str(ROOT / "dist"), help="Output directory for static site")
    ap.add_argument("--preview-out", default=str(ROOT / "preview.html"), help="Output path for standalone preview")
    args = ap.parse_args()

    build_dist = not args.preview_only
    build_preview = not args.dist_only
    build_all(Path(args.out_dir), Path(args.preview_out), build_dist, build_preview, args.check)
    return 0


if __name__ == "__main__":
    sys.exit(main())
