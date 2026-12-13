#!/usr/bin/env python3
"""애드센스 심사 대비 기술 점검 (docs/ 결과물 기준).

    python3 tools/verify_adsense_readiness.py

확인 항목
1. 특수 페이지 5곳(duty-free·fishing-deals·parking·routine·tide)에
   privacy.html·about.html·contact.html 링크가 있다.
2. search.html, en/search.html, en/category/benefits.html, 심사 중 색인 제외한 글(국문·영문)에
   <meta name="robots" content="noindex, follow"> 가 있고 sitemap.xml 에 없다.
2-1. fishing-deals.html 이 noindex 상태이면(애드센스 승인 전) 사이트맵·llms·검색·사이트 내 링크에서 빠져 있다.
3. docs/ 안의 내부 링크(href/src) 중 깨진 링크가 0건이다.
4. 모든 HTML 에 애드센스 게시자 ID(ca-pub-2269115436552694)가 있다.
5. ads.txt 가 있다.
6. 표준 밖(noindex) 페이지를 뺀 HTML 이 모두 <html lang>·canonical 을 갖는다.

종료 코드 0 = 전부 통과, 1 = 문제 있음.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"
ADSENSE_CLIENT = "ca-pub-2269115436552694"

FOOTER_PAGES = (
    "duty-free-calculator.html",
    "fishing-deals.html",
    "parking-calculator.html",
    "routine.html",
    "tide-calculator.html",
)
FOOTER_LINKS = ("about.html", "contact.html", "privacy.html")
NOINDEX_PAGES = (
    "search.html",
    "en/search.html",
    "en/category/benefits.html",
    # 얇은 목록 페이지(글 수가 적은 카테고리·마감 캘린더) — build.py NOINDEX_LISTING_PAGES.
    # 빈 목록 페이지는 글 수가 0이 되는 순간 자동으로 여기 해당한다.
    "category/food.html",
    "en/category/food.html",
    "en/deadline.html",
    # 심사 기간에 색인에서 빼 둔 글(build.py NOINDEX_POST_SLUGS). 복원하면 여기서도 지운다.
    "posts/2026-12-07-seoul-kpop-demon-hunters-photo-route.html",
    "en/posts/2026-12-07-seoul-kpop-demon-hunters-photo-route.html",
)
BASE_URL = "https://yeongjonginfo.com"

HREF_RE = re.compile(r'(?:href|src)="([^"]+)"')


def main() -> int:
    problems: list[str] = []
    if not OUT.is_dir():
        print("docs/ 가 없습니다. 먼저 python3 build.py 를 실행하세요.")
        return 1

    # 1) 특수 페이지 바닥글 링크
    for rel in FOOTER_PAGES:
        path = OUT / rel
        if not path.is_file():
            problems.append(f"{rel}: 파일 없음")
            continue
        text = path.read_text(encoding="utf-8")
        for link in FOOTER_LINKS:
            if f'href="{link}"' not in text:
                problems.append(f"{rel}: {link} 링크 없음")

    # 2) noindex + 사이트맵 제외
    sitemap = OUT / "sitemap.xml"
    sitemap_text = sitemap.read_text(encoding="utf-8") if sitemap.is_file() else ""
    if not sitemap_text:
        problems.append("sitemap.xml: 파일 없음")
    for rel in NOINDEX_PAGES:
        path = OUT / rel
        if not path.is_file():
            problems.append(f"{rel}: 파일 없음")
            continue
        text = path.read_text(encoding="utf-8")
        if not re.search(r'<meta name="robots" content="noindex, follow">', text):
            problems.append(f"{rel}: noindex 메타태그 없음")
        if f"{BASE_URL}/{rel}</loc>" in sitemap_text:
            problems.append(f"{rel}: sitemap.xml 에 남아 있음")

    # 2-1) 애드센스 승인 전 감추는 낚시용품 특가 보드
    #      (noindex 이면 사이트 안 어느 HTML 에서도 링크하지 않고, 사이트맵·llms·검색에서도 뺀다)
    deals = OUT / "fishing-deals.html"
    deals_hidden = False
    if deals.is_file():
        deals_hidden = bool(
            re.search(r'<meta name="robots" content="noindex, follow">', deals.read_text(encoding="utf-8"))
        )
    if deals_hidden:
        if "fishing-deals.html" in sitemap_text:
            problems.append("fishing-deals.html: noindex 인데 sitemap.xml 에 남아 있음")
        for rel in ("llms.txt", "search-index.json"):
            path = OUT / rel
            if path.is_file() and "fishing-deals.html" in path.read_text(encoding="utf-8"):
                problems.append(f"{rel}: 숨긴 fishing-deals.html 이 남아 있음")
        for path in sorted(OUT.rglob("*.html")):
            rel = path.relative_to(OUT).as_posix()
            if rel == "fishing-deals.html":
                continue
            if re.search(r'href="(?:\./|\.\./|\.\./\.\./)?fishing-deals\.html"', path.read_text(encoding="utf-8")):
                problems.append(f"{rel}: 숨긴 fishing-deals.html 로 가는 링크가 있음")

    # 3) 내부 링크 + 4) 애드센스 ID + 6) lang/canonical
    checked_links = 0
    html_files = sorted(OUT.rglob("*.html"))
    for path in html_files:
        rel = path.relative_to(OUT).as_posix()
        text = path.read_text(encoding="utf-8")
        if ADSENSE_CLIENT not in text:
            problems.append(f"{rel}: 애드센스 게시자 ID 없음")
        if not re.search(r'<html lang="(ko|en)"', text):
            problems.append(f"{rel}: <html lang> 없음")
        if rel != "404.html" and '<link rel="canonical"' not in text:
            problems.append(f"{rel}: canonical 없음")
        for target in HREF_RE.findall(text):
            if target.startswith(("http://", "https://", "#", "mailto:", "//", "data:")):
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            if clean.startswith("/"):
                resolved = (OUT / clean.lstrip("/")).resolve()
            else:
                resolved = (path.parent / clean).resolve()
            checked_links += 1
            if not resolved.exists():
                problems.append(f"{rel} → 없는 링크: {target}")

    # 5) ads.txt
    if not (OUT / "ads.txt").is_file():
        problems.append("ads.txt: 파일 없음")

    print(f"HTML {len(html_files)}개 · 내부 링크 {checked_links}개 검사")
    for rel in FOOTER_PAGES:
        print(f"  바닥글 링크 확인: {rel}")
    for rel in NOINDEX_PAGES:
        print(f"  noindex 확인: {rel}")
    if deals_hidden:
        print("  숨김 확인: fishing-deals.html (noindex · 사이트맵·홈·검색·llms·특수 페이지 링크 제외)")
    if problems:
        print(f"\n문제 {len(problems)}건:")
        for problem in problems:
            print(" -", problem)
        return 1
    print("\n모든 항목 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
