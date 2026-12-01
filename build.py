#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""영종인포 정적 사이트 생성기 (표준 라이브러리만 사용).

사용법
    python3 build.py            # posts/*.md, pages/*.md 를 읽어 docs/ 를 새로 만듭니다.
    python3 build.py --serve    # 빌드 후 http://localhost:8000 에서 미리보기 (Ctrl+C 종료)

새 글 추가
    1) posts/ 폴더에 YYYY-MM-DD-슬러그.md 파일을 만들고 맨 위에 아래 형식의 머리말을 씁니다.
       ---
       title: "글 제목"
       date: 2026-12-05
       summary: "목록과 검색 결과에 나갈 한두 문장 요약"
       categories: [생활소식, 문화·행사]   # 생활소식 / 지원금·혜택 / 문화·행사 / 교통·공고
       tags: [영종구, 무료행사]
       ---
    2) python3 build.py 를 실행하면 docs/ 에 목록·글·카테고리·사이트맵이 함께 갱신됩니다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"
STATIC = ROOT / "static"
POSTS_DIR = ROOT / "posts"
PAGES_DIR = ROOT / "pages"
OUT = ROOT / "docs"

WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]

CATEGORIES = [
    {
        "slug": "life",
        "name": "생활소식",
        "desc": "영종구청 공지와 동네에서 실제로 달라지는 일을 정리합니다.",
    },
    {
        "slug": "benefits",
        "name": "지원금·혜택",
        "desc": "신청 기간을 놓치기 쉬운 지원금, 요금 감면, 교통비 환급을 모았습니다.",
    },
    {
        "slug": "culture",
        "name": "문화·행사",
        "desc": "도서관, 청년공간, 계절 행사처럼 가까운 곳에서 즐길 거리를 소개합니다.",
    },
    {
        "slug": "traffic",
        "name": "교통·공고",
        "desc": "버스·철도 변화와 공모, 모집 공고를 확인해 전합니다.",
    },
]
CAT_BY_NAME = {c["name"]: c for c in CATEGORIES}
CAT_BY_SLUG = {c["slug"]: c for c in CATEGORIES}

AD_TOP = """        <!-- ===== 애드센스 광고 슬롯: 본문 상단 =====
             애드센스 승인 후 아래 주석 안에 광고 단위 코드를 붙여넣으세요.
             <ins class="adsbygoogle" style="display:block" data-ad-client="ca-pub-XXXXXXXXXXXXXXXX"
                  data-ad-slot="0000000000" data-ad-format="auto" data-full-width-responsive="true"></ins>
             <script>(adsbygoogle = window.adsbygoogle || []).push({});</script>
        ===== 애드센스 광고 슬롯 끝 ===== -->"""
AD_MID = """        <!-- ===== 애드센스 광고 슬롯: 본문 중간 =====
             본문 흐름을 끊지 않도록 문단 사이 여백에 배치했습니다. 승인 후 광고 단위 코드를 넣으세요.
        ===== 애드센스 광고 슬롯 끝 ===== -->"""
AD_BOTTOM = """        <!-- ===== 애드센스 광고 슬롯: 본문 하단 =====
             출처 목록 위에 배치했습니다. 승인 후 광고 단위 코드를 넣으세요.
        ===== 애드센스 광고 슬롯 끝 ===== -->"""


# ---------------------------------------------------------------------------
# 기본 유틸
# ---------------------------------------------------------------------------
def load_config() -> dict:
    with open(ROOT / "site.json", encoding="utf-8") as f:
        return json.load(f)


CONFIG = load_config()
BASE_URL = CONFIG["base_url"].rstrip("/")


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def fmt_date(value: str) -> str:
    d = dt.date.fromisoformat(value)
    return f"{d.year}년 {d.month}월 {d.day}일 ({WEEKDAYS[d.weekday()]})"


def iso_date(value: str) -> str:
    return dt.date.fromisoformat(value).isoformat()


def url_for(path: str) -> str:
    if path in ("index.html", ""):
        return BASE_URL + "/"
    return f"{BASE_URL}/{path.lstrip('/')}"


def rel_prefix(path: str) -> str:
    """docs/ 기준 파일 경로에서 사이트 루트까지의 상대 경로."""
    depth = len(Path(path).parent.parts)
    return "../" * depth


def read_template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def render_template(name: str, **ctx: object) -> str:
    tpl = read_template(name)
    for key, value in ctx.items():
        tpl = tpl.replace("{{" + key + "}}", str(value))
    leftovers = sorted(set(re.findall(r"\{\{[A-Z0-9_]+\}\}", tpl)))
    if leftovers:
        raise RuntimeError(f"{name}: 채워지지 않은 자리표시자 {leftovers}")
    return tpl


# ---------------------------------------------------------------------------
# 마크다운 (이 사이트에 필요한 문법만 지원하는 작은 변환기)
# ---------------------------------------------------------------------------
TOKEN_RE = re.compile("\x00(\\d+)\x00")


def md_inline(text: str) -> str:
    tokens: list[str] = []

    def stash(fragment: str) -> str:
        tokens.append(fragment)
        return f"\x00{len(tokens) - 1}\x00"

    text = re.sub(
        r"\[([^\]]+)\]\(([^)\s]+)\)",
        lambda m: stash(
            f'<a href="{esc(m.group(2))}">{esc(m.group(1))}</a>'
        ),
        text,
    )
    text = re.sub(
        r"<(https?://[^>\s]+)>",
        lambda m: stash(f'<a href="{esc(m.group(1))}">{esc(m.group(1))}</a>'),
        text,
    )
    text = esc(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", text)

    def restore(match: re.Match[str]) -> str:
        return tokens[int(match.group(1))]

    return TOKEN_RE.sub(restore, text)


def split_table_row(line: str) -> list[str]:
    row = line.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [cell.strip() for cell in row.split("|")]


def render_markdown(md: str) -> tuple[str, list[tuple[int, str, str]]]:
    """마크다운 본문을 HTML 로 바꾸고 (수준, id, 제목) 목차를 함께 돌려준다."""
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    toc: list[tuple[int, str, str]] = []
    heading_no = 0
    i = 0
    total = len(lines)
    para: list[str] = []

    def flush_para() -> None:
        nonlocal para
        if para:
            out.append("<p>" + md_inline(" ".join(part.strip() for part in para)) + "</p>")
            para = []

    while i < total:
        raw = lines[i]
        line = raw.strip()

        if not line:
            flush_para()
            i += 1
            continue

        if line == "<!--AD-->":
            flush_para()
            out.append(AD_MID)
            i += 1
            continue

        if line.startswith("```"):
            flush_para()
            i += 1
            code: list[str] = []
            while i < total and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>" + esc("\n".join(code)) + "</code></pre>")
            continue

        if line.startswith(":::"):
            flush_para()
            head = line[3:].strip().split(" ", 1)
            kind = head[0] or "note"
            title = head[1].strip() if len(head) > 1 else ""
            i += 1
            body: list[str] = []
            while i < total and lines[i].strip() != ":::":
                body.append(lines[i])
                i += 1
            i += 1
            inner_html, _ = render_markdown("\n".join(body))
            title_html = (
                f'<p class="callout-title">{md_inline(title)}</p>' if title else ""
            )
            out.append(
                f'<div class="callout callout-{esc(kind)}">{title_html}{inner_html}</div>'
            )
            continue

        if re.fullmatch(r"-{3,}", line):
            flush_para()
            out.append("<hr>")
            i += 1
            continue

        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        if heading:
            flush_para()
            level = len(heading.group(1))
            text = heading.group(2).strip()
            heading_no += 1
            hid = f"sec-{heading_no}"
            if level in (2, 3):
                toc.append((level, hid, text))
            out.append(f'<h{level} id="{hid}">{md_inline(text)}</h{level}>')
            i += 1
            continue

        if (
            line.startswith("|")
            and i + 1 < total
            and re.fullmatch(r"\|[\s:\-|]+\|", lines[i + 1].strip())
        ):
            flush_para()
            header = split_table_row(line)
            i += 2
            rows: list[list[str]] = []
            while i < total and lines[i].strip().startswith("|"):
                rows.append(split_table_row(lines[i]))
                i += 1
            thead = "".join(f"<th>{md_inline(c)}</th>" for c in header)
            tbody = "".join(
                "<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in row) + "</tr>"
                for row in rows
            )
            out.append(
                '<div class="table-wrap"><table><thead><tr>'
                + thead
                + "</tr></thead><tbody>"
                + tbody
                + "</tbody></table></div>"
            )
            continue

        if line.startswith(">"):
            flush_para()
            quote: list[str] = []
            while i < total and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip()[1:].strip())
                i += 1
            out.append("<blockquote><p>" + md_inline(" ".join(quote)) + "</p></blockquote>")
            continue

        list_match = re.match(r"^([-*]|\d+\.)\s+(.*)$", line)
        if list_match:
            flush_para()
            ordered = list_match.group(1)[0].isdigit()
            items: list[str] = []
            while i < total:
                item = lines[i].strip()
                m = re.match(r"^([-*]|\d+\.)\s+(.*)$", item)
                if m and m.group(1)[0].isdigit() == ordered:
                    items.append(m.group(2))
                    i += 1
                elif not item and i + 1 < total:
                    nxt = re.match(r"^([-*]|\d+\.)\s+", lines[i + 1].strip())
                    if nxt and nxt.group(1)[0].isdigit() == ordered:
                        i += 1
                    else:
                        break
                else:
                    break
            tag = "ol" if ordered else "ul"
            out.append(
                f"<{tag}>" + "".join(f"<li>{md_inline(x)}</li>" for x in items) + f"</{tag}>"
            )
            continue

        para.append(line)
        i += 1

    flush_para()
    return "\n".join(out), toc


def plain_text(md: str) -> str:
    text = re.sub(r"```.*?```", "", md, flags=re.S)
    text = re.sub(r"^:::.*$", "", text, flags=re.M)
    text = re.sub(r"[#>*`|\-]", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text


def reading_minutes(md: str) -> int:
    chars = len(re.sub(r"\s", "", plain_text(md)))
    return max(1, round(chars / 480))


# ---------------------------------------------------------------------------
# 글 읽기
# ---------------------------------------------------------------------------
def parse_front_matter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    lines = text.replace("\r\n", "\n").split("\n")
    end = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end = idx
            break
    if end is None:
        return {}, text
    meta: dict[str, object] = {}
    for line in lines[1:end]:
        if not line.strip() or line.strip().startswith("#"):
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            value = [
                item.strip().strip("\"'")
                for item in value[1:-1].split(",")
                if item.strip()
            ]
        elif (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            value = value[1:-1]
        meta[key] = value
    body = "\n".join(lines[end + 1 :]).lstrip("\n")
    return meta, body


def load_posts() -> list[dict]:
    posts = []
    for path in sorted(POSTS_DIR.glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        slug = path.stem
        for field in ("title", "date", "summary", "categories"):
            if field not in meta:
                raise SystemExit(f"{path.name}: 머리말에 '{field}' 가 없습니다.")
        categories = meta["categories"]
        if isinstance(categories, str):
            categories = [categories]
        unknown = [c for c in categories if c not in CAT_BY_NAME]
        if unknown:
            raise SystemExit(f"{path.name}: 알 수 없는 카테고리 {unknown}")
        body_html, toc = render_markdown(body)
        posts.append(
            {
                "slug": slug,
                "title": meta["title"],
                "date": meta["date"],
                "updated": meta.get("updated", meta["date"]),
                "summary": meta["summary"],
                "categories": categories,
                "tags": meta.get("tags", []),
                "featured": str(meta.get("featured", "")).lower() in ("true", "1", "yes"),
                "body": body,
                "html": body_html,
                "toc": toc,
                "minutes": reading_minutes(body),
            }
        )
    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    return posts


def load_pages() -> dict[str, dict]:
    pages = {}
    for path in sorted(PAGES_DIR.glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        html_body, toc = render_markdown(body)
        pages[path.stem] = {
            "slug": path.stem,
            "title": meta.get("title", path.stem),
            "description": meta.get("description", CONFIG["description"]),
            "updated": meta.get("updated", CONFIG.get("build_notice", "")),
            "html": html_body,
            "toc": toc,
        }
    return pages


# ---------------------------------------------------------------------------
# 공통 조각
# ---------------------------------------------------------------------------
def category_chip(name: str, rel: str, link: bool = True) -> str:
    cat = CAT_BY_NAME[name]
    cls = f"chip chip-{cat['slug']}"
    if not link:
        return f'<span class="{cls}">{esc(cat["name"])}</span>'
    return f'<a class="{cls}" href="{rel}category/{cat["slug"]}.html">{esc(cat["name"])}</a>'


def post_categories(post: dict, rel: str, link: bool = True) -> str:
    return "".join(category_chip(c, rel, link) for c in post["categories"])


def fmt_date_short(value: str) -> str:
    d = dt.date.fromisoformat(value)
    return f"{d.year}.{d.month:02d}.{d.day:02d}"


def post_card(post: dict, rel: str) -> str:
    return f"""        <article class="card">
          <div class="card-cats">{post_categories(post, rel)}</div>
          <h3 class="card-title"><a href="{rel}posts/{post['slug']}.html">{esc(post['title'])}</a></h3>
          <p class="card-summary">{esc(post['summary'])}</p>
          <div class="card-meta">
            <time datetime="{iso_date(post['date'])}">{fmt_date(post['date'])}</time>
            <span>읽기 {post['minutes']}분</span>
          </div>
        </article>"""


def nav_html(rel: str, active: str) -> str:
    links = [("index.html", "홈", "home")] + [
        (f'category/{c["slug"]}.html', c["name"], c["slug"]) for c in CATEGORIES
    ] + [("about.html", "소개", "about")]
    items = []
    for href, label, key in links:
        current = ' aria-current="page"' if key == active else ""
        items.append(f'<a href="{rel}{href}"{current}>{label}</a>')
    return "\n        ".join(items)


def footer_nav(rel: str) -> str:
    links = [
        ("index.html", "홈"),
        ("about.html", "소개"),
        ("privacy.html", "개인정보처리방침"),
        ("contact.html", "문의"),
        ("feed.xml", "RSS"),
    ]
    return "".join(f'<a href="{rel}{href}">{label}</a>' for href, label in links)


def sidebar(rel: str, posts: list[dict], active_cat: str = "") -> str:
    recent = "".join(
        f'<li><a href="{rel}posts/{p["slug"]}.html">{esc(p["title"])}</a>'
        f'<time datetime="{iso_date(p["date"])}">{fmt_date_short(p["date"])}</time></li>'
        for p in posts[:3]
    )
    cats = "".join(
        f'<li{" class=\"is-active\"" if c["slug"] == active_cat else ""}>'
        f'<a href="{rel}category/{c["slug"]}.html">{esc(c["name"])}'
        f'<span>{sum(1 for p in posts if c["name"] in p["categories"])}</span></a></li>'
        for c in CATEGORIES
    )
    return f"""      <aside class="side">
        <section class="side-card">
          <h2 class="side-title">최근 글</h2>
          <ul class="side-recent">{recent}</ul>
        </section>
        <section class="side-card">
          <h2 class="side-title">카테고리</h2>
          <ul class="side-cats">{cats}</ul>
        </section>
        <section class="side-card side-about">
          <h2 class="side-title">이 사이트는</h2>
          <p>영종구에 사는 주민이 구청·공공기관 공지를 직접 확인해 정리합니다. 확인일과 출처를 글마다 남깁니다.</p>
          <a class="text-link" href="{rel}about.html">소개 보기</a>
        </section>
        <!-- 애드센스 광고 슬롯: 사이드바 (승인 후 광고 단위 코드 삽입) -->
      </aside>"""


def toc_html(toc: list[tuple[int, str, str]]) -> str:
    if len(toc) < 2:
        return ""
    items = []
    for level, hid, text in toc:
        cls = " class=\"toc-sub\"" if level == 3 else ""
        items.append(f'<li{cls}><a href="#{hid}">{md_inline(text)}</a></li>')
    return f"""        <nav class="toc" aria-label="글 목차">
          <p class="toc-title">목차</p>
          <ol>{''.join(items)}</ol>
        </nav>"""


def web_page_jsonld(title: str, description: str, path: str, page_type: str = "WebPage") -> str:
    data = {
        "@context": "https://schema.org",
        "@type": page_type,
        "name": title,
        "url": url_for(path),
        "description": description,
        "inLanguage": "ko-KR",
        "isPartOf": {"@type": "WebSite", "name": CONFIG["name"], "url": BASE_URL + "/"},
    }
    return json.dumps(data, ensure_ascii=False)


def article_jsonld(post: dict) -> str:
    canonical = url_for(f"posts/{post['slug']}.html")
    data = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "headline": post["title"],
                "description": post["summary"],
                "datePublished": f"{iso_date(post['date'])}T09:00:00+09:00",
                "dateModified": f"{iso_date(post['updated'])}T09:00:00+09:00",
                "author": {"@type": "Organization", "name": CONFIG["author"]},
                "publisher": {"@type": "Organization", "name": CONFIG["name"]},
                "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
                "articleSection": post["categories"],
                "keywords": post["tags"],
                "inLanguage": "ko-KR",
                "isAccessibleForFree": True,
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "홈", "item": BASE_URL + "/"},
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": post["categories"][0],
                        "item": url_for(f"category/{CAT_BY_NAME[post['categories'][0]]['slug']}.html"),
                    },
                    {"@type": "ListItem", "position": 3, "name": post["title"], "item": canonical},
                ],
            },
        ],
    }
    return json.dumps(data, ensure_ascii=False)


def site_jsonld() -> str:
    data = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": CONFIG["name"],
        "alternateName": CONFIG["name_en"],
        "url": BASE_URL + "/",
        "description": CONFIG["description"],
        "inLanguage": "ko-KR",
        "publisher": {"@type": "Organization", "name": CONFIG["author"]},
    }
    return json.dumps(data, ensure_ascii=False)


def page_shell(
    *,
    path: str,
    title: str,
    description: str,
    body: str,
    jsonld: str,
    active: str = "",
    og_type: str = "website",
    head_extra: str = "",
) -> str:
    rel = rel_prefix(path)
    client = str(CONFIG.get("adsense_client", "")).strip()
    if client and not head_extra:
        head_extra = (
            '  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
            f'?client={esc(client)}" crossorigin="anonymous"></script>'
        )
    return render_template(
        "base.html",
        TITLE=esc(title),
        DESCRIPTION=esc(description),
        CANONICAL=url_for(path),
        OG_TYPE=og_type,
        OG_TITLE=esc(title),
        SITE_NAME=esc(CONFIG["name"]),
        SITE_NAME_EN=esc(CONFIG["name_en"]),
        SITE_DESC=esc(CONFIG["description"]),
        TAGLINE=esc(CONFIG["tagline"]),
        REL=rel,
        NAV=nav_html(rel, active),
        FOOTER_NAV=footer_nav(rel),
        BODY=body,
        JSONLD=jsonld,
        HEAD_EXTRA=head_extra,
        YEAR=str(dt.date.today().year),
        BUILD_NOTICE=esc(CONFIG.get("build_notice", "")),
    )


# ---------------------------------------------------------------------------
# 페이지 생성
# ---------------------------------------------------------------------------
def build_index(posts: list[dict]) -> str:
    featured = next((p for p in posts if p["featured"]), posts[0])
    rel = ""
    hero = f"""      <section class="hero">
        <div class="hero-copy">
          <p class="eyebrow">영종구 · 인천 생활 매거진</p>
          <h1>영종에서<br>챙길 것만<br><em>짧게</em> 정리합니다</h1>
          <p class="hero-lead">{esc(CONFIG['description'])}</p>
          <div class="hero-actions">
            <a class="button" href="posts/{featured['slug']}.html">이번 주 소식 보기</a>
            <a class="button button-ghost" href="category/benefits.html">지원금 모아보기</a>
          </div>
        </div>
        <a class="hero-feature" href="posts/{featured['slug']}.html">
          <span class="hero-feature-label">이번 호</span>
          <span class="hero-feature-cats">{post_categories(featured, rel, link=False)}</span>
          <strong>{esc(featured['title'])}</strong>
          <span class="hero-feature-meta">{fmt_date(featured['date'])} · 읽기 {featured['minutes']}분</span>
        </a>
      </section>"""
    chips = '<a class="filter is-active" href="index.html">전체</a>' + "".join(
        f'<a class="filter" href="category/{c["slug"]}.html">{esc(c["name"])}'
        f'<span>{sum(1 for p in posts if c["name"] in p["categories"])}</span></a>'
        for c in CATEGORIES
    )
    cards = "\n".join(post_card(p, rel) for p in posts)
    body = f"""  <div class="wrap">
    {hero}
    <div class="layout">
      <section class="content">
        <div class="section-head">
          <h2 class="section-title">최신 글</h2>
          <span class="section-count">전체 {len(posts)}편</span>
        </div>
        <nav class="filters" aria-label="카테고리 필터">{chips}</nav>
        <div class="card-list">
{cards}
        </div>
      </section>
{sidebar(rel, posts)}
    </div>
  </div>"""
    return page_shell(
        path="index.html",
        title=f"{CONFIG['name']} — {CONFIG['tagline']}",
        description=CONFIG["description"],
        body=body,
        jsonld=site_jsonld(),
        active="home",
    )


def build_category(cat: dict, posts: list[dict]) -> str:
    rel = "../"
    selected = [p for p in posts if cat["name"] in p["categories"]]
    cards = "\n".join(post_card(p, rel) for p in selected)
    if not cards:
        cards = '<p class="empty">아직 이 카테고리에 글이 없습니다.</p>'
    body = f"""  <div class="wrap">
    <header class="page-head">
      <p class="eyebrow">카테고리</p>
      <h1>{esc(cat['name'])}</h1>
      <p>{esc(cat['desc'])}</p>
      <p class="page-head-meta">글 {len(selected)}편</p>
    </header>
    <div class="layout">
      <section class="content">
        <div class="card-list">
{cards}
        </div>
      </section>
{sidebar(rel, posts, cat['slug'])}
    </div>
  </div>"""
    return page_shell(
        path=f"category/{cat['slug']}.html",
        title=f"{cat['name']} — {CONFIG['name']}",
        description=cat["desc"],
        body=body,
        jsonld=web_page_jsonld(cat["name"], cat["desc"], f"category/{cat['slug']}.html", "CollectionPage"),
        active=cat["slug"],
    )


def related_posts(post: dict, posts: list[dict]) -> list[dict]:
    others = [p for p in posts if p["slug"] != post["slug"]]
    shared = [p for p in others if set(p["categories"]) & set(post["categories"])]
    rest = [p for p in others if p not in shared]
    return (shared + rest)[:2]


def build_post(post: dict, posts: list[dict]) -> str:
    rel = "../"
    toc = toc_html(post["toc"])
    related = related_posts(post, posts)
    related_html = "".join(
        f'<li><a href="{rel}posts/{p["slug"]}.html">{esc(p["title"])}</a>'
        f'<span>{fmt_date(p["date"])}</span></li>'
        for p in related
    )
    index = posts.index(post)
    newer = posts[index - 1] if index > 0 else None
    older = posts[index + 1] if index + 1 < len(posts) else None
    prev_next = []
    if newer:
        prev_next.append(
            f'<a class="pn-prev" href="{rel}posts/{newer["slug"]}.html"><span>최신 글</span>{esc(newer["title"])}</a>'
        )
    if older:
        prev_next.append(
            f'<a class="pn-next" href="{rel}posts/{older["slug"]}.html"><span>이전 글</span>{esc(older["title"])}</a>'
        )
    body_html = post["html"]
    if re.search(r'<h2 id="sec-\d+">(?=[^<]*출처)', body_html):
        body_html = re.sub(
            r'<h2 id="sec-\d+">(?=[^<]*출처)',
            lambda m: AD_BOTTOM + "\n" + m.group(0),
            body_html,
            count=1,
        )
    else:
        body_html += "\n" + AD_BOTTOM
    body = f"""  <div class="wrap">
    <nav class="breadcrumb" aria-label="위치">
      <a href="{rel}index.html">홈</a>
      <span aria-hidden="true">›</span>
      <a href="{rel}category/{CAT_BY_NAME[post['categories'][0]]['slug']}.html">{esc(post['categories'][0])}</a>
    </nav>
    <article class="post">
      <header class="post-head">
        <div class="card-cats">{post_categories(post, rel)}</div>
        <h1>{esc(post['title'])}</h1>
        <p class="post-summary">{esc(post['summary'])}</p>
        <div class="post-meta">
          <time datetime="{iso_date(post['date'])}">{fmt_date(post['date'])}</time>
          <span>읽기 약 {post['minutes']}분</span>
          <span>확인일 {iso_date(post['updated'])}</span>
        </div>
      </header>
{AD_TOP}
{toc}
      <div class="post-body">
{body_html}
      </div>
      <div class="post-foot">
        <p class="post-foot-note">이 글은 2026년 12월 2일 기준으로 공개된 공지와 보도를 확인해 정리했습니다. 행사·접수 일정은 기관 사정으로 바뀔 수 있으니 방문 전에 해당 기관에 확인하세요.</p>
        <div class="post-tags">{''.join(f'<span class="tag">#{esc(t)}</span>' for t in post['tags'])}</div>
      </div>
      <aside class="related">
        <h2 class="side-title">함께 읽으면 좋은 글</h2>
        <ul>{related_html}</ul>
      </aside>
      <nav class="prev-next" aria-label="이전·다음 글">{''.join(prev_next)}</nav>
    </article>
  </div>"""
    return page_shell(
        path=f"posts/{post['slug']}.html",
        title=f"{post['title']} — {CONFIG['name']}",
        description=post["summary"],
        body=body,
        jsonld=article_jsonld(post),
        active="",
        og_type="article",
    )


def contact_channel_blocks(html_body: str) -> str:
    """문의 페이지의 [[CONTACT_EMAIL]] / [[CONTACT_CHANNELS]] 자리를 실제 안내로 바꾼다."""
    email = str(CONFIG.get("contact_email", "")).strip()
    if email:
        email_html = (
            f'<p><a class="button" href="mailto:{esc(email)}">{esc(email)}</a></p>'
        )
    else:
        email_html = (
            '<p class="contact-note">공개용 이메일 주소를 준비하고 있습니다. 그전까지는 위 공개 채널로 연락 주시면 '
            "확인하는 대로 답변드립니다.</p>"
        )
    cards = "".join(
        f'<a class="contact-card" href="{esc(ch["url"])}" rel="noopener">'
        f'<strong>{esc(ch["label"])}</strong><span>{esc(ch["url"])}</span></a>'
        for ch in CONFIG["contact_channels"]
    )
    channels_html = f'<div class="contact-grid">{cards}</div>'
    html_body = html_body.replace("<p>[[CONTACT_EMAIL]]</p>", email_html)
    html_body = html_body.replace("<p>[[CONTACT_CHANNELS]]</p>", channels_html)
    return html_body


def build_page(page: dict, path: str, description: str | None = None) -> str:
    rel = rel_prefix(path)
    page_html = contact_channel_blocks(page["html"])
    page_updated = (
        "최종 수정 " + fmt_date(page["updated"])
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(page["updated"]))
        else esc(page["updated"])
    )
    body = f"""  <div class="wrap page-wrap">
    <header class="page-head">
      <p class="eyebrow">{esc(CONFIG["name"])}</p>
      <h1>{esc(page['title'])}</h1>
      <p class="page-head-meta">{page_updated}</p>
    </header>
    <div class="prose">
{page_html}
    </div>
  </div>"""
    return page_shell(
        path=path,
        title=f"{page['title']} — {CONFIG['name']}",
        description=description or page["description"],
        body=body,
        jsonld=web_page_jsonld(page["title"], description or page["description"], path),
        active="about" if page["slug"] == "about" else "",
    )


def build_404() -> str:
    rel = ""
    body = """  <div class="wrap page-wrap">
    <header class="page-head">
      <p class="eyebrow">404</p>
      <h1>찾는 쪽이 없습니다</h1>
      <p>주소가 바뀌었거나 글이 내려갔을 수 있습니다. 아래에서 다시 찾아보세요.</p>
    </header>
    <div class="prose">
      <p><a class="button" href="index.html">홈으로</a></p>
      <ul>
        <li><a href="category/life.html">생활소식</a></li>
        <li><a href="category/benefits.html">지원금·혜택</a></li>
        <li><a href="category/culture.html">문화·행사</a></li>
        <li><a href="category/traffic.html">교통·공고</a></li>
      </ul>
    </div>
  </div>"""
    return page_shell(
        path="404.html",
        title=f"찾는 쪽이 없습니다 — {CONFIG['name']}",
        description="요청한 페이지를 찾을 수 없습니다.",
        body=body,
        jsonld=web_page_jsonld("404", "요청한 페이지를 찾을 수 없습니다.", "404.html"),
    )


# ---------------------------------------------------------------------------
# SEO 파일
# ---------------------------------------------------------------------------
def build_robots() -> str:
    return f"""User-agent: *
Allow: /

# 검색엔진에 알려 줄 사이트맵
Sitemap: {BASE_URL}/sitemap.xml
"""


def build_ads_txt() -> str:
    return """# ads.txt — Google AdSense 승인 후 사용하세요.
# 1) 아래 마지막 줄의 주석(#)을 풀고
# 2) pub-0000000000000000 을 애드센스 사이트의 게시자 ID로 바꿉니다.
#    (예: google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0)
# 승인 전에는 이 주석 상태로 두어도 사이트 운영에 문제가 없습니다.

# google.com, pub-0000000000000000, DIRECT, f08c47fec0942fa0
"""


def build_sitemap(posts: list[dict], pages: dict[str, dict]) -> str:
    entries = [("index.html", dt.date.today().isoformat(), "daily", "1.0")]
    for post in posts:
        entries.append(
            (f"posts/{post['slug']}.html", iso_date(post["updated"]), "monthly", "0.8")
        )
    for cat in CATEGORIES:
        entries.append((f"category/{cat['slug']}.html", dt.date.today().isoformat(), "weekly", "0.6"))
    for slug, page in pages.items():
        entries.append((f"{slug}.html", iso_date(page["updated"]) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", page["updated"]) else dt.date.today().isoformat(), "yearly", "0.3"))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, lastmod, changefreq, priority in entries:
        lines.append(
            "  <url>\n"
            f"    <loc>{esc(url_for(path))}</loc>\n"
            f"    <lastmod>{lastmod}</lastmod>\n"
            f"    <changefreq>{changefreq}</changefreq>\n"
            f"    <priority>{priority}</priority>\n"
            "  </url>"
        )
    lines.append("</urlset>\n")
    return "\n".join(lines)


def build_feed(posts: list[dict]) -> str:
    updated = f"{iso_date(posts[0]['updated'])}T09:00:00+09:00" if posts else dt.datetime.now().isoformat()
    entries = []
    for post in posts:
        link = url_for(f"posts/{post['slug']}.html")
        entries.append(
            "  <entry>\n"
            f"    <title>{esc(post['title'])}</title>\n"
            f"    <link href=\"{link}\"/>\n"
            f"    <id>{link}</id>\n"
            f"    <updated>{iso_date(post['updated'])}T09:00:00+09:00</updated>\n"
            f"    <summary>{esc(post['summary'])}</summary>\n"
            "  </entry>"
        )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<feed xmlns="http://www.w3.org/2005/Atom">\n'
        f"  <title>{esc(CONFIG['name'])}</title>\n"
        f"  <subtitle>{esc(CONFIG['tagline'])}</subtitle>\n"
        f"  <link href=\"{BASE_URL}/\"/>\n"
        f"  <link rel=\"self\" href=\"{BASE_URL}/feed.xml\"/>\n"
        f"  <id>{BASE_URL}/</id>\n"
        f"  <updated>{updated}</updated>\n"
        f"  <author><name>{esc(CONFIG['author'])}</name></author>\n"
        + "\n".join(entries)
        + "\n</feed>\n"
    )


# ---------------------------------------------------------------------------
# 검사
# ---------------------------------------------------------------------------
def verify_output() -> tuple[int, list[str]]:
    problems: list[str] = []
    checked = 0
    href_re = re.compile(r'(?:href|src)="([^"]+)"')
    for path in sorted(OUT.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        if "{{" in text:
            problems.append(f"{path.relative_to(OUT)}: 채워지지 않은 자리표시자")
        for target in href_re.findall(text):
            if target.startswith(("http://", "https://", "#", "mailto:", "//", "data:")):
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            resolved = (path.parent / clean).resolve()
            checked += 1
            if not resolved.exists():
                problems.append(f"{path.relative_to(OUT)} → 없는 링크: {target}")
    for required in ("index.html", "about.html", "privacy.html", "contact.html", "robots.txt", "sitemap.xml", "ads.txt", "feed.xml"):
        if not (OUT / required).exists():
            problems.append(f"필수 파일 누락: {required}")
    return checked, problems


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------
def build() -> tuple[int, int, int]:
    posts = load_posts()
    pages = load_pages()
    for name in ("about", "privacy", "contact"):
        if name not in pages:
            raise SystemExit(f"pages/{name}.md 가 없습니다.")

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / "posts").mkdir()
    (OUT / "category").mkdir()
    shutil.copytree(STATIC, OUT / "static")

    (OUT / "index.html").write_text(build_index(posts), encoding="utf-8")
    for cat in CATEGORIES:
        (OUT / "category" / f"{cat['slug']}.html").write_text(
            build_category(cat, posts), encoding="utf-8"
        )
    for post in posts:
        (OUT / "posts" / f"{post['slug']}.html").write_text(
            build_post(post, posts), encoding="utf-8"
        )
    for slug, page in pages.items():
        (OUT / f"{slug}.html").write_text(build_page(page, f"{slug}.html"), encoding="utf-8")
    (OUT / "404.html").write_text(build_404(), encoding="utf-8")

    (OUT / "robots.txt").write_text(build_robots(), encoding="utf-8")
    (OUT / "ads.txt").write_text(build_ads_txt(), encoding="utf-8")
    (OUT / "sitemap.xml").write_text(build_sitemap(posts, pages), encoding="utf-8")
    (OUT / "feed.xml").write_text(build_feed(posts), encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    host = urlparse(BASE_URL).netloc
    if host:
        (OUT / "CNAME").write_text(host + "\n", encoding="utf-8")
    return len(posts), len(pages), len(CATEGORIES)


def main() -> None:
    parser = argparse.ArgumentParser(description="영종인포 정적 사이트 빌더")
    parser.add_argument("--serve", action="store_true", help="빌드 후 로컬 미리보기 서버 실행")
    args = parser.parse_args()

    post_count, page_count, cat_count = build()
    checked, problems = verify_output()
    print(f"빌드 완료: 글 {post_count}편, 페이지 {page_count}개, 카테고리 {cat_count}개 → {OUT}")
    print(f"내부 링크 {checked}개 검사")
    if problems:
        print("문제 발견:")
        for problem in problems:
            print(" -", problem)
        sys.exit(1)
    print("내부 링크·필수 파일 검사 통과")

    if args.serve:
        import http.server
        import socketserver

        handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(*a, directory=str(OUT), **kw)
        with socketserver.TCPServer(("127.0.0.1", 8000), handler) as httpd:
            print("미리보기: http://localhost:8000 (Ctrl+C 로 종료)")
            httpd.serve_forever()


if __name__ == "__main__":
    main()
