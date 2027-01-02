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
       categories: [생활소식, 문화·행사]   # 생활소식 / 지원금·혜택 / 문화·행사 / 교통·공고 / 로컬 식도락
       tags: [영종구, 무료행사]
       keyfacts:
         - "3줄 핵심 요약(선택)"
       faq:
         - "질문? | 답변"   (선택)
       apply_start: 2026-12-01   (선택)
       apply_end: 2026-12-31     (선택 — /deadline.html 과 D-day 배지)
       deadline_label: "신청 마감"  (선택)
       image: "/static/assets/images/....jpg"   (선택 — og:image·목록 썸네일)
       ---
    2) python3 build.py 를 실행하면 docs/ 에 목록·글·카테고리·사이트맵이 함께 갱신됩니다.

영문판
    en/posts/*.md, en/pages/*.md 를 두면 docs/en/ 에 영문 사이트가 함께 만들어집니다.

특수 페이지
    special/routine.html 은 빌드 때 docs/routine.html 로 그대로 복사됩니다.
    손으로 고치는 정적 페이지라 docs/ 를 지우는 빌드에 지워지지 않게 여기에 둡니다.
    한국어 글과 파일 이름(슬러그)이 같으면 서로 번역 짝으로 보고 KR/EN 버튼과
    hreflang 을 연결합니다. 영문 글의 categories 는 슬러그(life, benefits, culture,
    traffic, food)로 적습니다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import posixpath
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"
PARTIALS = ROOT / "partials"
STATIC = ROOT / "static"
POSTS_DIR = ROOT / "posts"
PAGES_DIR = ROOT / "pages"
POSTS_EN_DIR = ROOT / "en" / "posts"
PAGES_EN_DIR = ROOT / "en" / "pages"
SPECIAL = ROOT / "special"
OUT = ROOT / "docs"

# 검색엔진 수집 허용 범위. 얇은 페이지(통합검색·글 없는 영문 카테고리)는
# 색인에서 빼고 링크만 따라가게 한다.
DEFAULT_ROBOTS = "index, follow, max-image-preview:large"
NOINDEX_ROBOTS = "noindex, follow"

# 낚시용품 특가 보드(fishing-deals.html) 노출 스위치.
#   제휴 상품 목록만 있는 페이지라 애드센스 승인 전에는 사이트 안에서 감춘다.
#   False 이면 → 홈 '자주 찾는 것'·통합검색·llms.txt·사이트맵·특수 페이지 링크에서 빠지고,
#                페이지 머리에 noindex 가 붙는다. 페이지 파일 자체는 그대로 만들어 두므로
#                주소로 직접 들어가면 열린다(404 방지).
#   승인 후 → 이 값을 True 로 바꾸고 python3 build.py 를 한 번 돌리면 전부 원래대로 돌아온다.
SHOW_FISHING_DEALS = False


def deals_hidden(href: str) -> bool:
    """승인 전 감추는 링크인지 확인한다(낚시용품 특가 보드)."""
    return not SHOW_FISHING_DEALS and "fishing-deals.html" in href


# 애드센스 심사 기간에 검색 색인에서 빼 두는 글(슬러그) 목록.
#   국문·영문 페이지 모두 머리에 noindex, follow 가 붙고 사이트맵에서 빠진다.
#   페이지 파일은 그대로 만들어 두므로 주소로 직접 들어가면 열린다(404 방지).
#   심사가 끝나면 이 목록에서 슬러그를 지우고 python3 build.py 를 한 번 돌리면 원래대로 돌아온다.
NOINDEX_POST_SLUGS = {
    # 서울(종로3가·북촌·남산) 중심 동선이라 영종 주제와 거리가 있어 심사 중 색인 제외.
    "2026-12-07-seoul-kpop-demon-hunters-photo-route",
    # 2026-12-25 1차 정리 — 클릭 0·기한 지남·지역과 거리가 먼 글 11편 (파라다이스 마켓은 2027-01-03 행사 종료 뒤 01-04 제외).
    "2026-12-02-drt-naming-christmas-lights",  # DRT 공모 12/15 마감. '조명 9곳'은 local-things 글로 이전
    "2026-12-02-yeongjong-legal-tax-counseling-culture",  # 12월 행사 일정 종료
    "2026-12-04-yen-820-incheon-airport-exchange-guide",  # 환율 시세라 금방 낡음
    "2026-12-05-yeongjong-jobs-alba-tide-events-guide",  # 기한 지난 채용·물때·기프티콘 묶음
    "2026-12-07-car-fine-check-20-percent-discount",  # 전국 공통 정보
    "2026-12-17-asiana-mileage-skypass-conversion",  # 항공 마일리지 일반 정보
    "2026-12-17-year-end-expiring-miles-card-points-welfare-points",  # 전국 공통 금융 정보
    "2026-12-18-freizon-incheon-airport-duty-free-guard-greeter",  # 회사 한 곳 채용 공고
    "2026-12-19-car-tax-annual-prepayment-january-2027",  # 전국 공통 세금. 재심사 승인 뒤 복구 검토
    "2026-12-19-china-visa-free-extension-entry-check",  # 지역과 거리가 먼 출입국 정보
    "2026-12-25-china-transit-europe-free-transit-hotel",  # 지역과 거리가 먼 항공권 정보
}


def post_noindex(post: dict) -> bool:
    return post["slug"] in NOINDEX_POST_SLUGS


# 통합한 글(키: 합쳐진 글 슬러그, 값: 대표 글 슬러그).
#   GitHub Pages 는 서버 301 을 못 쓰므로 canonical + meta refresh 로 대표 글을 가리키고,
#   사이트맵·피드·목록·검색 색인에서는 뺀다(noindex 는 넣지 않는다).
REDIRECT_POSTS = {
    # 아이 꿈 수당 12/24 마감 → 출산지원금 글에 포인트 사용기한(2027-06-30) 등을 옮긴 뒤 통합.
    "2026-12-11-incheon-child-dream-allowance-deadline": "2026-12-08-birth-support-1000-man-child-allowance-2027",
    # 2027-01-01 연말정산 통합 — 12월 체크리스트(카드·연금저축·청약)와 고향사랑기부제를
    # 간소화 누락 서류 글에 옮긴 뒤 통합.
    "2026-12-04-year-end-tax-checklist": "2026-12-18-year-end-tax-simplified-missing-documents",
    "2026-12-14-hometown-love-donation-tax-credit": "2026-12-18-year-end-tax-simplified-missing-documents",
}


def post_redirect_target(post: dict) -> str:
    return REDIRECT_POSTS.get(post["slug"], "")


# 아직 대표 글에 내용을 다 옮기기 전이라 본문은 그대로 두되(색인은 그대로),
#   목록·분야·마감 캘린더·홈·검색 색인·사이트맵·피드에서는 먼저 빼 둔 글.
#   2027-01-05 로 통합 예정인 3편. 합치는 날 내용을 옮기고 REDIRECT_POSTS 로 옮긴다.
PENDING_MERGE_POST_SLUGS = {
    # 2027-01-05 → 2026-12-02-yeongjong-haerugil-fishing-guide
    "2026-12-16-yeongjong-winter-tide-calendar",
    # 2027-01-05 → 2026-12-02-incheon-airport-parking-guide
    "2026-12-20-seollal-incheon-airport-parking-full-alternatives",
    # 2027-01-05 → 2026-12-02-yeongjong-winter-sea-fishing-guide
    "2026-12-22-dodari-closed-season-lift-yeongjong-spring-fishing",
}


def post_listed(post: dict) -> bool:
    """목록·분야·마감 캘린더·검색 색인·사이트맵에 실을 글인지.

    검색 색인에서 빼 둔 글(NOINDEX_POST_SLUGS), 다른 글로 통합한 글(REDIRECT_POSTS),
    통합을 기다리는 글(PENDING_MERGE_POST_SLUGS)은 어느 목록에도 싣지 않는다.
    글 페이지 자체는 그대로 만들어 주소로 들어가면 열린다.
    """
    return (
        not post_noindex(post)
        and not post_redirect_target(post)
        and post["slug"] not in PENDING_MERGE_POST_SLUGS
    )


# 애드센스 심사 기간에 색인에서 빼 두는 목록 페이지(경로 기준).
#   글 수가 적은 카테고리·마감 캘린더처럼 얇은 목록 페이지가 '가치가 별로 없는 콘텐츠'로
#   보이지 않게, 머리에 noindex, follow 를 붙이고 사이트맵에서 뺀다.
#   페이지 파일 자체는 그대로 만들어 두므로 메뉴로 들어가면 열린다(404 방지).
#   글 0개인 카테고리·마감 페이지는 이 집합과 상관없이 자동으로 빠진다(listing_noindex).
#   승인 후 → 아래 집합을 비우고 python3 build.py 를 한 번 돌리면 전부 원래대로 돌아온다.
NOINDEX_LISTING_PAGES = {
    # 로컬 식도락(국문 2편·영문 1편) — 글 수가 적어 심사 중 색인 제외.
    "category/food.html",
    "en/category/food.html",
    # 영문 마감 캘린더 — 항목이 1건뿐인 얇은 목록.
    "en/deadline.html",
}


def listing_noindex(path: str, has_items: bool) -> bool:
    """목록 페이지를 noindex 로 둘지 정한다(글 0개이거나 심사 기간에 빼 둔 페이지)."""
    return (not has_items) or path in NOINDEX_LISTING_PAGES


WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
MONTHS_EN = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

CATEGORIES = [
    {
        "slug": "life",
        "name": "생활소식",
        "name_en": "Life in Yeongjong",
        "desc": "물때와 야간 진료, 동네 매장처럼 영종도 생활에 필요한 정보를 모았습니다.",
        "desc_en": "Tides, night and weekend clinics and neighbourhood shops: what everyday life on Yeongjongdo needs.",
    },
    {
        "slug": "benefits",
        "name": "지원금·혜택",
        "name_en": "Grants & Benefits",
        "desc": "신청 기간을 놓치기 쉬운 지원금, 요금 감면, 교통비 환급을 모았습니다.",
        "desc_en": "Grants, fee reductions and transport refunds with deadlines that are easy to miss.",
    },
    {
        "slug": "culture",
        "name": "문화·행사",
        "name_en": "Culture & Events",
        "desc": "도서관, 청년공간, 계절 행사처럼 가까운 곳에서 즐길 거리를 소개합니다.",
        "desc_en": "Libraries, youth spaces and seasonal events close to home.",
    },
    {
        "slug": "traffic",
        "name": "공항·교통",
        "name_en": "Airport & Transport",
        "desc": "인천공항 주차와 터미널 시설, 철도·버스 요금과 시간을 정리합니다.",
        "desc_en": "Incheon Airport parking and terminal facilities, and rail and bus fares and times.",
    },
    {
        "slug": "food",
        "name": "로컬 식도락",
        "name_en": "Local Food",
        "desc": "영종도 식당의 위치와 메뉴, 영업시간을 확인일과 함께 적습니다.",
        "desc_en": "Where to eat on Yeongjongdo: locations, menus and opening hours, with the date checked.",
    },
]
CAT_BY_NAME = {c["name"]: c for c in CATEGORIES}
CAT_BY_SLUG = {c["slug"]: c for c in CATEGORIES}
CAT_BY_ANY: dict[str, dict] = {}
for _cat in CATEGORIES:
    for _key in (_cat["name"], _cat["slug"], _cat["name_en"]):
        CAT_BY_ANY[_key] = _cat

# 카테고리별 포털 색 (시안 01). 홈 카드 그리드의 띠·고스트 카드에 쓴다.
CAT_COLORS = {
    "life": ("#0e5c55", "#2f8b80"),
    "benefits": ("#b06a1f", "#d99a55"),
    "culture": ("#8a4f8f", "#a86aad"),
    "traffic": ("#1f6fb2", "#4a8fc7"),
    "food": ("#a33f2d", "#d3705a"),
}
# 홈에서 보여 주는 순서 (지면 우선순위: 교통 → 지원금 → 생활 → 문화 → 식도락)
PORTAL_ORDER = ["traffic", "benefits", "life", "culture", "food"]

# 상단 메뉴·홈 분야 띠에 내보일 분야. 글이 이 수보다 적은 분야는 숨긴다.
#   로컬 식도락은 5편이 될 때까지 상단 메뉴·홈 띠에서 내리고, 5편이 되면 자동으로 돌아온다.
#   (분야 주소 category/food.html 은 그대로 열리고 바닥글 링크도 남긴다)
CATEGORY_NAV_MIN_POSTS = {"food": 5}
NAV_CATEGORY_SLUGS: set[str] = {c["slug"] for c in CATEGORIES}

# 분야 허브 '먼저 읽을 3편' 고정 순서(슬러그). 없으면 최신 글 순으로 채운다.
CATEGORY_PICKS = {
    "life": [
        "2026-12-02-yeongjong-night-weekend-clinic-pharmacy",
        "2026-12-02-yeongjong-haerugil-fishing-guide",
        "2026-12-06-goodwill-yeongjong-store-guide",
    ],
}
# 분야 허브 '먼저 읽을 3편' 상자는 글이 이 수 이상일 때만 보여 준다.
CATEGORY_HUB_MIN_POSTS = {"food": 5}

# 홈 '핵심 가이드 TOP 5' — 실제 발행된 글 슬러그와 (목록에 보일 이름, 한 줄 안내).
#   슬러그가 posts/ 에 없으면 그 줄은 조용히 빠진다(글을 내려도 빌드가 멈추지 않게).
#   이름과 안내 문구는 해당 글의 제목·요약에 있는 값만 적는다.
HOME_TOP_GUIDES = [
    ("2026-12-07-incheon-airport-coat-storage-fee", "인천공항 외투보관", "T1·T2 3박 4일 10,000원, KE 탑승권이면 0원"),
    ("2026-12-05-incheon-airport-t2-arex-timetable-guide", "T2 공항철도 시간표", "직통열차 28편, 13,000원·어린이 9,500원"),
    ("2026-12-02-yeongjong-haerugil-fishing-guide", "소무의도 해루질 물때", "금어기·주차·고립 사고까지 한 번에"),
    ("2026-12-06-unseo-station-public-parking-fee", "운서역 공영주차장", "2일 20,000원, 공항 장기주차보다 비쌉니다"),
    ("2026-12-08-birth-support-1000-man-child-allowance-2027", "출산지원금·아이 꿈 수당", "2027년 1월 1일 이후 출생아부터, 포인트는 2027년 6월 30일까지"),
]

TAB_ICONS = {
    "traffic": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">'
        '<path d="M12 2.3c.95 0 1.65 1.16 1.65 2.64v4.08l7.15 4.16v2.08l-7.15-2.15v4.32l2.35 1.76v1.66'
        'L12 19.2l-3.65 1.68v-1.66l2.35-1.76v-4.32L3.55 15.29V13.2l7.15-4.16V4.94C10.7 3.46 11.05 2.3 12 2.3Z"/></svg>'
    ),
    "benefits": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
        'stroke-linecap="round" aria-hidden="true" focusable="false">'
        '<rect x="2.6" y="6.2" width="18.8" height="11.6" rx="2.2"/>'
        '<circle cx="12" cy="12" r="2.5"/><path d="M6.2 12h.01M17.8 12h.01"/></svg>'
    ),
    "life": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">'
        '<path d="M12 2.6a7 7 0 0 0-7 7c0 4.6 5.4 10.4 6.4 11.4a.85.85 0 0 0 1.2 0c1-1 6.4-6.8 6.4-11.4a7 7 0 0 0-7-7Z"/>'
        '<circle cx="12" cy="9.5" r="2.7" fill="#fff"/></svg>'
    ),
    "culture": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">'
        '<path d="M12 2.8l2.7 5.5 6 .9-4.4 4.3 1 6-5.3-2.8-5.3 2.8 1-6L3.3 9.2l6-.9z"/></svg>'
    ),
    "food": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
        'stroke-linecap="round" aria-hidden="true" focusable="false">'
        '<path d="M7 2.8v6.2a2.2 2.2 0 0 0 4.4 0V2.8"/><path d="M9.2 9.2V21"/>'
        '<path d="M16.4 2.8c1.7 1.1 2.7 3 2.7 5.3 0 1.5-.8 2.5-2 2.9"/>'
        '<path d="M16.4 11V21"/></svg>'
    ),
}

TOOL_ICONS = {
    "calc": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        'stroke-linecap="round" aria-hidden="true" focusable="false">'
        '<rect x="4.5" y="2.8" width="15" height="18.4" rx="2.4"/>'
        '<rect x="7.6" y="5.8" width="8.8" height="3.4" rx="1"/>'
        '<path d="M8 13h.01M12 13h.01M16 13h.01M8 17h.01M12 17h.01M16 17h.01"/></svg>'
    ),
    "tide": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        'stroke-linecap="round" aria-hidden="true" focusable="false">'
        '<path d="M2.5 8.5c2.4-2 4.4-2 6.5 0s4.1 2 6.5 0 4.4-2 6 0"/>'
        '<path d="M2.5 13c2.4-2 4.4-2 6.5 0s4.1 2 6.5 0 4.4-2 6 0"/>'
        '<path d="M2.5 17.5c2.4-2 4.4-2 6.5 0s4.1 2 6.5 0 4.4-2 6 0"/></svg>'
    ),
    "coin": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        'stroke-linecap="round" aria-hidden="true" focusable="false">'
        '<ellipse cx="12" cy="6.4" rx="7.4" ry="3.1"/>'
        '<path d="M4.6 6.4v5.2c0 1.7 3.3 3.1 7.4 3.1s7.4-1.4 7.4-3.1V6.4"/>'
        '<path d="M4.6 11.6v5.2c0 1.7 3.3 3.1 7.4 3.1s7.4-1.4 7.4-3.1v-5.2"/></svg>'
    ),
    # 면세한도 계산기 — 여행 가방
    "bag": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
        '<path d="M9 7V5.2C9 4 9.9 3 11.2 3h1.6C14.1 3 15 4 15 5.2V7"/>'
        '<rect x="3.4" y="7" width="17.2" height="13.6" rx="2.8"/>'
        '<path d="M3.4 12.6h17.2"/></svg>'
    ),
    # 인천공항 실시간 현황 허브 — 비행기
    "live": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
        '<path d="M10.2 13.8 3 11.4l1.6-1.6 8.2.7 4.8-4.8a1.7 1.7 0 0 1 2.4 2.4l-4.8 4.8.7 8.2-1.6 1.6-2.4-7.2-3.2 3.2.2 2.6-1.2 1.2-1-3.4-3.4-1 1.2-1.2 2.6.2 1.9-2.2z"/></svg>'
    ),
    # 무료 출력용 자료실 — 프린터
    "print": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
        '<path d="M7 8V3.8h10V8"/>'
        '<rect x="3.6" y="8" width="16.8" height="8.6" rx="2"/>'
        '<path d="M7 13.2h10v7H7z"/>'
        '<path d="M16.6 11h.01"/></svg>'
    ),
}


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
# 모든 페이지 상단 유틸리티 바가 읽을 글 목록. build() 에서 채운다.
POSTS_BY_LANG: dict[str, list[dict]] = {"ko": [], "en": []}
# og:image·로고처럼 절대 주소가 필요한 정적 파일의 기준 주소.
# 커스텀 도메인 연결 전에는 GitHub Pages 주소를 넣어 두면 공유 카드가 바로 뜬다.
ASSET_BASE = str(CONFIG.get("asset_base_url", "")).strip().rstrip("/") or BASE_URL


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def meta_description(text: str, limit: int = 155) -> str:
    """검색 결과에 잘리지 않는 메타 설명(약 155자). 문장·절 경계에서 자른다."""
    flat = re.sub(r"\s+", " ", str(text)).strip()
    if len(flat) <= limit:
        return flat
    cut = flat[: limit + 1]
    for mark in (". ", "。", "? ", "! "):
        idx = cut.rfind(mark)
        if idx >= 70:
            return cut[: idx + 1].strip()
    for mark in (", ", "· ", " — ", ": "):
        idx = cut.rfind(mark)
        if idx >= 100:
            return cut[:idx].strip()
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,·…") + "…"


def serp_title(title: str, brand: str, limit: int = 68) -> str:
    """검색 결과 제목이 잘리지 않게 줄인다. H1·OG 제목은 원래 제목을 그대로 쓴다."""
    if len(f"{title} — {brand}") <= limit:
        return title
    room = limit - len(brand) - 3
    for sep in (": ", " — ", " | ", " · "):
        idx = title.find(sep)
        if 20 <= idx <= room:
            head = title[:idx].strip()
            if head:
                return head
    cut = title[:room]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,:·—-—") + "…"


def title_tag(post: dict, brand: str) -> str:
    """<title>·OG 제목. seo_title 이 있어도 68자 가드를 거쳐 브랜드와 함께 한도 안에 넣는다."""
    return f"{serp_title(post.get('seo_title') or post['title'], brand)} — {brand}"


def fmt_date(value: str) -> str:
    d = dt.date.fromisoformat(value)
    return f"{d.year}년 {d.month}월 {d.day}일 ({WEEKDAYS[d.weekday()]})"


def fmt_date_en(value: str) -> str:
    d = dt.date.fromisoformat(value)
    return f"{d.day} {MONTHS_EN[d.month - 1]} {d.year}"


def fmt_date_en_short(value: str) -> str:
    d = dt.date.fromisoformat(value)
    return f"{d.day} {MONTHS_EN[d.month - 1][:3]} {d.year}"


def iso_date(value: str) -> str:
    return dt.date.fromisoformat(value).isoformat()


_COMMIT_TIMES: dict[str, str] = {}


def file_commit_time(path: Path) -> str:
    """파일이 실제로 커밋된 시각(ISO 8601). 저장소 밖이거나 git 이 없으면 빈 문자열."""
    key = str(path)
    if key in _COMMIT_TIMES:
        return _COMMIT_TIMES[key]
    stamp = ""
    try:
        rel = path.relative_to(ROOT).as_posix()
        result = subprocess.run(
            ["git", "-C", str(ROOT), "log", "-1", "--format=%cI", "--", rel],
            capture_output=True, text=True, timeout=15,
        )
        value = result.stdout.strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}", value):
            stamp = value
    except (OSError, subprocess.SubprocessError):
        stamp = ""
    _COMMIT_TIMES[key] = stamp
    return stamp


def post_times(post: dict) -> tuple[str, str]:
    """(datePublished, dateModified). 커밋 시각이 있으면 그걸, 없으면 09:00 으로 둔다."""
    fallback = f"{iso_date(post['date'])}T09:00:00+09:00"
    published = file_commit_time(post["source"]) if post.get("source") else ""
    if not published or published[:10] != iso_date(post["date"]):
        published = fallback
    modified = f"{iso_date(post['updated'])}T09:00:00+09:00"
    committed = file_commit_time(post["source"]) if post.get("source") else ""
    if committed and committed[:10] >= iso_date(post["updated"]):
        modified = committed
    return published, modified


def url_for(path: str) -> str:
    clean = path.lstrip("/")
    if clean in ("index.html", ""):
        return BASE_URL + "/"
    if clean in ("en/index.html", "en"):
        return BASE_URL + "/en/"
    return f"{BASE_URL}/{clean}"


def rel_prefix(path: str) -> str:
    """docs/ 기준 파일 경로에서 사이트 루트까지의 상대 경로."""
    depth = len(Path(path).parent.parts)
    return "../" * depth


def lang_rel(path: str, lang: str) -> str:
    """같은 언어 안에서 링크를 만들 때 쓰는 접두사.

    한국어는 docs/ 루트, 영문은 docs/en/ 을 기준으로 센다.
    """
    inner = path[3:] if lang == "en" and path.startswith("en/") else path
    return rel_prefix(inner)


def link_between(from_path: str, to_path: str) -> str:
    """docs/ 기준 두 파일 사이의 상대 링크(언어 전환·교차 링크용)."""
    start = posixpath.dirname(from_path) or "."
    return posixpath.relpath(to_path, start)


def category_name(cat: dict, lang: str = "ko") -> str:
    return cat["name_en"] if lang == "en" else cat["name"]


def category_desc(cat: dict, lang: str = "ko") -> str:
    return cat["desc_en"] if lang == "en" else cat["desc"]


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


# 본문에 손으로 쓴 HTML 조각(지도 위젯 등)을 끼워 넣는 표식.
#   <!--include:unseo-sundaeguk-map.html-->
# 마크다운 변환기는 보안을 위해 본문의 생 HTML 을 그대로 통과시키지 않으므로,
# partials/ 안의 파일만 이 표식으로 넣는다.
INCLUDE_RE = re.compile(r"^<!--\s*include:([A-Za-z0-9._/-]+)\s*-->$")


def include_partial(name: str) -> str:
    path = (PARTIALS / name).resolve()
    if PARTIALS.resolve() not in path.parents or path.suffix != ".html":
        raise SystemExit(f"include: 잘못된 조각 이름입니다: {name!r}")
    if not path.is_file():
        raise SystemExit(f"include: partials/{name} 파일이 없습니다.")
    return path.read_text(encoding="utf-8").strip()


def image_size(src: str) -> tuple[int, int] | None:
    """본문 사진의 실제 크기. width/height 를 넣어 두면 사진이 늦게 떠도 화면이 밀리지 않는다."""
    path = src.split("?")[0]
    if not path.startswith("/"):
        return None
    file = ROOT / path.lstrip("/")
    try:
        data = file.read_bytes()[:65536]
    except OSError:
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                height = int.from_bytes(data[i + 5 : i + 7], "big")
                width = int.from_bytes(data[i + 7 : i + 9], "big")
                return width, height
            length = int.from_bytes(data[i + 2 : i + 4], "big")
            if length <= 0:
                break
            i += 2 + length
    return None


def split_table_row(line: str) -> list[str]:
    row = line.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [cell.strip() for cell in row.split("|")]


def render_markdown(
    md: str, heading_box: list[int] | None = None
) -> tuple[str, list[tuple[int, str, str]]]:
    """마크다운 본문을 HTML 로 바꾸고 (수준, id, 제목) 목차를 함께 돌려준다.

    heading_box 는 ::: 블록 안팎의 제목 번호(sec-N)를 이어 세기 위한 공유 상자다.
    """
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    toc: list[tuple[int, str, str]] = []
    heading_no = heading_box if heading_box is not None else [0]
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

        include = INCLUDE_RE.match(line)
        if include:
            flush_para()
            out.append(include_partial(include.group(1)))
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
            depth = 1
            while i < total:
                cur = lines[i].strip()
                if cur == ":::":
                    depth -= 1
                    if depth == 0:
                        break
                elif cur.startswith(":::"):
                    depth += 1
                body.append(lines[i])
                i += 1
            i += 1
            inner_html, _ = render_markdown("\n".join(body), heading_no)
            if kind in ("fold", "details"):
                # ::: fold 제목 … ::: → 접어 두는 <details> 박스 (안의 마크다운은 그대로 렌더링)
                out.append(
                    '<details class="fold">'
                    f'<summary class="fold-summary">{md_inline(title) if title else "자세히 보기"}</summary>'
                    f'<div class="fold-body">{inner_html}</div></details>'
                )
                continue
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
            # 머리글 끝의 {#sec-10} 표기로 id 를 고정할 수 있다.
            #   운영자 이야기 절을 지워도 #sec-10 같은 기존 앵커가 밀리지 않게 한다.
            #   sec-N 으로 고정하면 다음 자동 번호는 N+1 부터 이어진다.
            fixed = re.search(r"\s*\{#([A-Za-z0-9_-]+)\}\s*$", text)
            if fixed:
                hid = fixed.group(1)
                text = text[: fixed.start()].rstrip()
                numbered = re.fullmatch(r"sec-(\d+)", hid)
                if numbered:
                    heading_no[0] = int(numbered.group(1))
            else:
                heading_no[0] += 1
                hid = f"sec-{heading_no[0]}"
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

        image = re.fullmatch(r"!\[([^\]]*)\]\(([^)\s]+)\)", line)
        if image:
            flush_para()
            alt = image.group(1)
            src = image.group(2)
            caption = (
                f"<figcaption>{md_inline(alt)}</figcaption>" if alt else ""
            )
            size = image_size(src)
            dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
            out.append(
                f'<figure class="post-figure">\n'
                f'<img src="{esc(src)}" alt="{esc(alt)}"{dims} loading="lazy" decoding="async">\n'
                f"{caption}\n</figure>"
            )
            i += 1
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
    text = re.sub(r"<!--\s*include:[^>]*-->", "", text)
    text = re.sub(r"^:::.*$", "", text, flags=re.M)
    text = re.sub(r"[#>*`|\-]", "", text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text


def reading_minutes(md: str, lang: str = "ko") -> int:
    chars = len(re.sub(r"\s", "", plain_text(md)))
    # 한국어는 분당 480자, 영문은 분당 약 1,150자(190단어)로 어림한다.
    rate = 1150 if lang == "en" else 480
    return max(1, round(chars / rate))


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
    current = ""
    for raw in lines[1:end]:
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        stripped = raw.strip()
        # 들여쓴 목록 항목: keyfacts / faq 같은 여러 줄 값을 받는다.
        if stripped.startswith("- ") or stripped == "-":
            if not current:
                continue
            item = stripped[2:].strip() if stripped.startswith("- ") else ""
            if not isinstance(meta.get(current), list):
                meta[current] = [] if not meta.get(current) else [str(meta[current])]
            meta[current].append(unquote_value(item))  # type: ignore[union-attr]
            continue
        # 앞이 공백인 이어쓰기 줄: 바로 앞 키의 문자열에 붙인다.
        if raw[:1] in (" ", "\t"):
            if current and isinstance(meta.get(current), str):
                meta[current] = str(meta[current]) + " " + stripped
            continue
        key, _, value = raw.partition(":")
        current = key.strip()
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            meta[current] = [
                unquote_value(item.strip())
                for item in value[1:-1].split(",")
                if item.strip()
            ]
        elif not value:
            meta[current] = []
        else:
            meta[current] = unquote_value(value)
    body = "\n".join(lines[end + 1 :]).lstrip("\n")
    return meta, body


def unquote_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def rebase_asset_urls(html: str, depth: int) -> str:
    """본문의 사이트 루트 절대 경로(/static/...)를 페이지 깊이에 맞는 상대 경로로 바꾼다.

    GitHub Pages 처럼 하위 경로(/youngjong/)에 배포해도 이미지가 깨지지 않게 한다.
    """
    prefix = "../" * depth
    return re.sub(r'src="/', f'src="{prefix}', html)


def load_posts(lang: str = "ko") -> list[dict]:
    directory = POSTS_DIR if lang == "ko" else POSTS_EN_DIR
    posts = []
    for path in sorted(directory.glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        slug = path.stem
        for field in ("title", "date", "summary", "categories"):
            if field not in meta:
                raise SystemExit(f"{path.name}: 머리말에 '{field}' 가 없습니다.")
        raw_categories = meta["categories"]
        if isinstance(raw_categories, str):
            raw_categories = [raw_categories]
        categories = []
        for value in raw_categories:
            if value not in CAT_BY_ANY:
                raise SystemExit(f"{path.name}: 알 수 없는 카테고리 {value!r}")
            # 내부적으로는 한국어 카테고리 이름을 공통 키로 쓴다.
            categories.append(CAT_BY_ANY[value]["name"])
        body_html, toc = render_markdown(body)
        body_html = rebase_asset_urls(body_html, 2 if lang == "en" else 1)
        keyfacts = meta.get("keyfacts", [])
        if isinstance(keyfacts, str):
            keyfacts = [keyfacts]
        faqs = []
        raw_faq = meta.get("faq", [])
        if isinstance(raw_faq, str):
            raw_faq = [raw_faq]
        for row in raw_faq:
            question, sep, answer = str(row).partition("|")
            if sep and question.strip() and answer.strip():
                faqs.append((question.strip(), answer.strip()))
        apply_end = str(meta.get("apply_end", "")).strip()
        if apply_end and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", apply_end):
            raise SystemExit(f"{path.name}: apply_end 는 YYYY-MM-DD 형식이어야 합니다 ({apply_end!r})")
        # 행사·일정이 끝나는 날. 지나면 글 상단에 '종료된 일정' 안내 배너를 띄운다.
        event_end = str(meta.get("event_end", "")).strip()
        if event_end and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", event_end):
            raise SystemExit(f"{path.name}: event_end 는 YYYY-MM-DD 형식이어야 합니다 ({event_end!r})")
        # 홈 히어로 팩트 스트립: "라벨 | 값 | 덧붙임" (셋째는 선택)
        raw_facts = meta.get("facts", [])
        if isinstance(raw_facts, str):
            raw_facts = [raw_facts]
        facts = []
        for row in raw_facts:
            label, sep1, rest = str(row).partition("|")
            value, sep2, note = rest.partition("|")
            if sep1 and label.strip() and value.strip():
                facts.append((label.strip(), value.strip(), note.strip() if sep2 else ""))
        # 이미지가 없는 글의 카드 상단에 쓸 숫자 (선택). 없으면 D-day·확인일로 대신한다.
        stat = str(meta.get("stat", "")).strip()
        stat_label = str(meta.get("stat_label", "")).strip()
        # 홈 '주요 안내' 패널에 올릴 편집 추천 글. 숫자가 작을수록 위에 온다.
        pick_raw = str(meta.get("pick", "")).strip()
        pick = int(pick_raw) if pick_raw.isdigit() else 0
        posts.append(
            {
                "slug": slug,
                "lang": lang,
                "path": ("en/" if lang == "en" else "") + f"posts/{slug}.html",
                "source": path,
                "title": meta["title"],
                "seo_title": str(meta.get("seo_title", "")).strip(),
                "date": meta["date"],
                "updated": meta.get("updated", meta["date"]),
                "summary": meta["summary"],
                "categories": categories,
                "tags": meta["tags"] if isinstance(meta.get("tags"), list) else [],
                "featured": str(meta.get("featured", "")).lower() in ("true", "1", "yes"),
                "keyfacts": [str(x).strip() for x in keyfacts if str(x).strip()],
                "summary_title": str(meta.get("summary_title", "")).strip(),
                "faqs": faqs,
                "apply_start": str(meta.get("apply_start", "")).strip(),
                "apply_end": apply_end,
                "event_end": event_end,
                "deadline_label": str(meta.get("deadline_label", "")).strip(),
                "image": str(meta.get("image", "")).strip(),
                "facts": facts,
                "stat": stat,
                "stat_label": stat_label,
                "pick": pick,
                "body": body,
                "html": body_html,
                "toc": toc,
                "minutes": reading_minutes(body, lang),
            }
        )
    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    return posts


def load_pages(lang: str = "ko") -> dict[str, dict]:
    directory = PAGES_DIR if lang == "ko" else PAGES_EN_DIR
    pages = {}
    for path in sorted(directory.glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        html_body, toc = render_markdown(body)
        html_body = rebase_asset_urls(html_body, 1 if lang == "en" else 0)
        default_desc = CONFIG["description"] if lang == "ko" else CONFIG["description_en"]
        pages[path.stem] = {
            "slug": path.stem,
            "lang": lang,
            "title": meta.get("title", path.stem),
            "description": meta.get("description", default_desc),
            "updated": meta.get("updated", CONFIG.get("build_notice", "")),
            "html": html_body,
            "toc": toc,
        }
    return pages


# ---------------------------------------------------------------------------
# 공통 조각
# ---------------------------------------------------------------------------
def category_chip(name: str, rel: str, link: bool = True, lang: str = "ko") -> str:
    cat = CAT_BY_NAME[name]
    cls = f"chip chip-{cat['slug']}"
    label = esc(category_name(cat, lang))
    if not link:
        return f'<span class="{cls}">{label}</span>'
    return f'<a class="{cls}" href="{rel}category/{cat["slug"]}.html">{label}</a>'


def post_categories(post: dict, rel: str, link: bool = True, lang: str = "ko") -> str:
    return "".join(category_chip(c, rel, link, lang) for c in post["categories"])


def fmt_date_short(value: str) -> str:
    d = dt.date.fromisoformat(value)
    return f"{d.year}.{d.month:02d}.{d.day:02d}"


def category_og_path(cat: dict, lang: str = "ko") -> str:
    """카테고리 공유 카드. 그 카테고리 전용 그림이 없으면 공용 카드로 안전하게 대신한다."""
    folder = "static/og/v2/en/" if lang == "en" else "static/og/v2/"
    rel = f"{folder}{cat['slug']}.png"
    if (ROOT / rel).is_file():
        return "/" + rel
    return default_og_path(lang)


def default_og_path(lang: str = "ko") -> str:
    return "/static/og/v2/en/default.png" if lang == "en" else "/static/og/v2/default.png"


def post_thumb_path(post: dict, lang: str = "ko") -> str:
    """목록 썸네일·og:image 에 쓸 사진의 사이트 루트 기준 경로."""
    image = str(post.get("image", "")).strip()
    if image:
        return "/" + image.lstrip("/")
    return category_og_path(CAT_BY_NAME[post["categories"][0]], lang)


def absolute_asset(path: str) -> str:
    return ASSET_BASE + "/" + path.lstrip("/")


def post_og_image(post: dict, lang: str = "ko") -> str:
    return absolute_asset(post_thumb_path(post, lang))


def dday_badge(value: str, label: str = "", lang: str = "ko", short: bool = False) -> str:
    """D-day 배지. 숫자는 브라우저에서 오늘 날짜 기준으로 계산한다."""
    if short:
        text = fmt_date_short(value)
    else:
        text = fmt_date(value) if lang == "ko" else fmt_date_en_short(value)
    suffix = f"<span class=\"dday-label\">{esc(label)}</span>" if label else ""
    return (
        f'<span class="dday" data-until="{esc(value)}">'
        f'<time datetime="{esc(value)}">{esc(text)}</time>{suffix}</span>'
    )


def deadline_label(post: dict, lang: str = "ko") -> str:
    custom = str(post.get("deadline_label", "")).strip()
    if custom:
        return custom
    return "신청 마감" if lang == "ko" else "Deadline"


def keyfacts_html(post: dict, lang: str = "ko") -> str:
    facts = post.get("keyfacts") or []
    if not facts:
        return ""
    items = "".join(f"<li>{md_inline(str(x))}</li>" for x in facts)
    title = "요약" if lang == "ko" else "Summary"
    # 글마다 같은 제목이 반복되지 않도록 머리말에서 제목을 바꿀 수 있다(summary_title).
    custom_heading = str(post.get("summary_title", "")).strip()
    heading = custom_heading or ("3줄 핵심 요약" if lang == "ko" else "The short version")
    copy_label = "복사" if lang == "ko" else "Copy"
    return f"""        <section class="key-summary" aria-label="{esc(heading)}">
          <div class="key-summary-head">
            <p class="key-summary-title">{title}</p>
            <button type="button" class="copy-btn" data-copy="key-summary">{copy_label}</button>
          </div>
          <h2 class="key-summary-h">{heading}</h2>
          <ul>{items}</ul>
        </section>"""


def fact_card_html(post: dict, lang: str = "ko") -> str:
    cat = CAT_BY_NAME[post["categories"][0]]
    if lang == "ko":
        head = ("분야", "발행", "확인", "분량")
        read_value = f"약 {post['minutes']}분"
    else:
        head = ("Section", "Published", "Checked", "Length")
        read_value = f"{post['minutes']} min read"
    date_value = fmt_date_short(post["date"])
    updated_value = fmt_date_short(post["updated"])
    rows = [
        f"<div><dt>{head[0]}</dt><dd>{esc(category_name(cat, lang))}</dd></div>",
        f'<div><dt>{head[1]}</dt><dd><time datetime="{iso_date(post["date"])}">{date_value}</time></dd></div>',
        f'<div><dt>{head[2]}</dt><dd><time datetime="{iso_date(post["updated"])}">{updated_value}</time></dd></div>',
        f"<div><dt>{head[3]}</dt><dd>{esc(read_value)}</dd></div>",
    ]
    period = ""
    if post.get("apply_end"):
        start = str(post.get("apply_start", "")).strip()
        if lang == "ko":
            span = (
                f"{fmt_date_short(start)} ~ {fmt_date_short(post['apply_end'])}"
                if start
                else fmt_date_short(post["apply_end"])
            )
            caption = deadline_label(post, lang)
        else:
            span = (
                f"{fmt_date_en_short(start)} – {fmt_date_en_short(post['apply_end'])}"
                if start
                else fmt_date_en_short(post["apply_end"])
            )
            caption = deadline_label(post, lang)
        period = (
            f'<div class="fact-period"><dt>{caption}</dt><dd>'
            f'{dday_badge(post["apply_end"], "", lang, short=True)}'
            f'<span class="fact-dates">{esc(span)}</span></dd></div>'
        )
    return (
        f'        <dl class="fact-card">{"".join(rows)}{period}</dl>'
    )


def faq_html(post: dict, lang: str = "ko") -> str:
    faqs = post.get("faqs") or []
    if not faqs:
        return ""
    title = "자주 묻는 질문" if lang == "ko" else "Frequently asked questions"
    items = "".join(
        f'<details class="faq-item"><summary>{md_inline(q)}</summary><p>{md_inline(a)}</p></details>'
        for q, a in faqs
    )
    return f"""      <section class="faq" aria-labelledby="faq-title">
        <h2 id="faq-title">{title}</h2>
        {items}
      </section>"""


def post_card(post: dict, rel: str, lang: str = "ko", root: str | None = None) -> str:
    """목록(카테고리) 카드 — 홈 카드와 같은 사진·타이포 카드."""
    href = f"{rel}posts/{post['slug']}.html"
    thumb_root = root if root is not None else rel
    date_text = fmt_date(post["date"]) if lang == "ko" else fmt_date_en(post["date"])
    read_text = f"읽기 {post['minutes']}분" if lang == "ko" else f"{post['minutes']} min read"
    badge = ""
    if post.get("apply_end"):
        badge = f'<div class="card-dday">{dday_badge(post["apply_end"], deadline_label(post, lang), lang)}</div>'
    return f"""        <article class="hcard is-list">
          <a class="thumb-link" href="{href}" tabindex="-1" aria-hidden="true">{thumb_html(post, thumb_root, lang)}</a>
          <div class="hcard-body">
            <div class="cats">{post_categories(post, rel, True, lang)}</div>
            <h3><a href="{href}">{esc(post['title'])}</a></h3>
            <p class="sum">{esc(post['summary'])}</p>
            <div class="meta"><span>{date_text}</span><span class="sep">·</span><span>{read_text}</span></div>
            {badge}
          </div>
        </article>"""


EN_NAV_SHORT = {
    "life": "Life",
    "benefits": "Benefits",
    "culture": "Culture",
    "traffic": "Transport",
    "food": "Food",
}


def nav_html(rel: str, active: str, lang: str = "ko") -> str:
    nav_cats = [c for c in CATEGORIES if c["slug"] in NAV_CATEGORY_SLUGS]
    if lang == "ko":
        links = [("index.html", "홈", "home")] + [
            (f'category/{c["slug"]}.html', c["name"], c["slug"]) for c in nav_cats
        ] + [
            ("deadline.html", "마감", "deadline"),
            ("events.html", "행사", "events"),
        ]
    else:
        links = [("index.html", "Home", "home")] + [
            (f'category/{c["slug"]}.html', EN_NAV_SHORT[c["slug"]], c["slug"]) for c in nav_cats
        ] + [
            ("deadline.html", "Deadlines", "deadline"),
        ]
    items = []
    for href, label, key in links:
        current = ' aria-current="page"' if key == active else ""
        items.append(f'<a href="{rel}{href}"{current}>{label}</a>')
    return "\n          ".join(items)


def header_tools_html(rel: str, root: str = "", lang: str = "ko") -> str:
    """머리말 오른쪽 도구: 검색·공항 현황·물때 계산기·주차 계산기 (알약 버튼 + 아이콘)."""
    if lang == "ko":
        search, calc, tide, live = "검색", "주차 계산기", "물때 계산기", "공항 현황"
    else:
        search, calc, tide, live = "Search", "Parking fee", "Tide calculator", "Airport live"
    live_link = (
        f'<a class="tool-btn tool-btn-live" href="{root}airport-live.html">'
        '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M10.2 13.8 3 11.4l1.6-1.6 8.2.7 4.8-4.8a1.7 1.7 0 0 1 2.4 2.4l-4.8 4.8.7 8.2-1.6 1.6-2.4-7.2-3.2 3.2.2 2.6-1.2 1.2-1-3.4-3.4-1 1.2-1.2 2.6.2 1.9-2.2z"/></svg>'
        f'<span>{live}</span></a>'
        if lang == "ko"
        else ""
    )
    tide_link = (
        f'<a class="tool-btn tool-btn-tide" href="{root}tide-calculator.html">'
        '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" aria-hidden="true">'
        '<path d="M2.5 8.5c2.4-2 4.4-2 6.5 0s4.1 2 6.5 0 4.4-2 6 0"/>'
        '<path d="M2.5 13c2.4-2 4.4-2 6.5 0s4.1 2 6.5 0 4.4-2 6 0"/>'
        '<path d="M2.5 17.5c2.4-2 4.4-2 6.5 0s4.1 2 6.5 0 4.4-2 6 0"/></svg>'
        f'<span>{tide}</span></a>'
        if lang == "ko"
        else ""
    )
    return (
        f'<a class="tool-btn" href="{rel}search.html">'
        '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2.1" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="6.6"/>'
        f'<path d="M16 16l4.6 4.6"/></svg><span>{search}</span></a>'
        + live_link
        + tide_link
        + f'<a class="tool-btn tool-btn-calc" href="{root}parking-calculator.html">'
        '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" aria-hidden="true">'
        '<rect x="4.5" y="2.8" width="15" height="18.4" rx="2.4"/>'
        '<rect x="7.6" y="5.8" width="8.8" height="3.4" rx="1"/>'
        f'<path d="M8 13h.01M12 13h.01M16 13h.01M8 17h.01M12 17h.01M16 17h.01"/></svg><span>{calc}</span></a>'
    )


def footer_cols_html(rel: str, root: str = "", lang: str = "ko") -> str:
    """바닥글 오른쪽 세 열 (카테고리·바로가기·영종인포)."""
    cats = "".join(
        f'<li><a href="{rel}category/{c["slug"]}.html">{esc(category_name(c, lang))}</a></li>'
        for c in CATEGORIES
    )
    if lang == "ko":
        heads = ("카테고리", "바로가기", "영종인포")
        quick = [
            ("airport-live.html", "공항 실시간 현황"),
            ("parking-calculator.html", "주차 계산기"),
            ("duty-free-calculator.html", "면세한도 계산기"),
            ("tide-calculator.html", "물때 계산기"),
            ("routine.html", "매일 돈 버는 루틴"),
            ("deadline.html", "마감 캘린더"),
            ("search.html", "검색"),
            ("feed.xml", "RSS"),
        ]
        site = [
            ("about.html", "소개"),
            ("contact.html", "문의"),
            ("privacy.html", "개인정보처리방침"),
            ("en/index.html", "English edition"),
        ]
    else:
        heads = ("Categories", "Shortcuts", "About")
        quick = [
            ("deadline.html", "Deadlines"),
            ("search.html", "Search"),
            ("feed.xml", "RSS"),
        ]
        site = [
            ("about.html", "About"),
            ("contact.html", "Contact"),
            ("privacy.html", "Privacy"),
            ("index.html", "한국어판"),
        ]
    def link(href: str, text: str) -> str:
        # 한국어 루트에만 있는 특수 페이지와 한국어 홈은 root 로 찾아간다.
        if href in ("airport-live.html", "parking-calculator.html", "duty-free-calculator.html", "tide-calculator.html", "routine.html", "index.html"):
            return f'<li><a href="{root}{href}">{text}</a></li>'
        return f'<li><a href="{rel}{href}">{text}</a></li>'

    quick_items = "".join(link(h, text) for h, text in quick)
    site_items = "".join(link(h, text) for h, text in site)
    return f"""      <div class="footer-col">
        <h4>{heads[0]}</h4>
        <ul>{cats}</ul>
      </div>
      <div class="footer-col">
        <h4>{heads[1]}</h4>
        <ul>{quick_items}</ul>
      </div>
      <div class="footer-col">
        <h4>{heads[2]}</h4>
        <ul>{site_items}</ul>
      </div>"""


def sidebar(rel: str, posts: list[dict], active_cat: str = "", lang: str = "ko") -> str:
    recent = "".join(
        f'<li><a href="{rel}posts/{p["slug"]}.html">{esc(p["title"])}</a>'
        f'<time datetime="{iso_date(p["date"])}">'
        f'{fmt_date_short(p["date"])}</time></li>'
        for p in posts[:3]
    )
    cats = "".join(
        f'<li{" class=\"is-active\"" if c["slug"] == active_cat else ""}>'
        f'<a href="{rel}category/{c["slug"]}.html">{esc(category_name(c, lang))}'
        f'<span>{sum(1 for p in posts if c["name"] in p["categories"])}</span></a></li>'
        for c in CATEGORIES
    )
    if lang == "ko":
        titles = ("최근 글", "카테고리", "이 사이트는")
        about_text = (
            "영종도와 인천공항 생활정보를 공식 자료로 확인해 정리합니다. "
            "확인일과 출처를 글마다 남깁니다."
        )
        about_link = "소개 보기"
    else:
        titles = ("Latest articles", "Categories", "About this site")
        about_text = (
            "Yeongjong Island and Incheon Airport guides checked against official sources, "
            "with the date checked and the sources recorded in every article."
        )
        about_link = "About Yeongjong Info"
    return f"""      <aside class="side">
        <section class="side-card">
          <h2 class="side-title">{titles[0]}</h2>
          <ul class="side-recent">{recent}</ul>
        </section>
        <section class="side-card">
          <h2 class="side-title">{titles[1]}</h2>
          <ul class="side-cats">{cats}</ul>
        </section>
        <section class="side-card side-about">
          <h2 class="side-title">{titles[2]}</h2>
          <p>{about_text}</p>
          <a class="text-link" href="{rel}about.html">{about_link}</a>
        </section>
        <!-- 애드센스 광고 슬롯: 사이드바 (승인 후 광고 단위 코드 삽입) -->
      </aside>"""


def toc_html(toc: list[tuple[int, str, str]], lang: str = "ko") -> str:
    if len(toc) < 2:
        return ""
    title = "이 글에서" if lang == "ko" else "In this article"
    aria = "글 목차" if lang == "ko" else "Table of contents"
    return f"""        <nav class="toc" data-toc aria-label="{aria}">
          <p class="toc-h">{title}</p>
          <ol>{toc_items_html(toc)}</ol>
        </nav>"""


def web_page_jsonld(
    title: str, description: str, path: str, page_type: str = "WebPage", lang: str = "ko"
) -> str:
    if lang == "ko":
        site_name, site_url, in_language = CONFIG["name"], BASE_URL + "/", "ko-KR"
    else:
        site_name, site_url, in_language = CONFIG["name_en"], BASE_URL + "/en/", "en"
    data = {
        "@context": "https://schema.org",
        "@type": page_type,
        "name": title,
        "url": url_for(path),
        "description": description,
        "inLanguage": in_language,
        "isPartOf": {"@type": "WebSite", "name": site_name, "url": site_url},
    }
    return json.dumps(data, ensure_ascii=False)


def article_jsonld(post: dict) -> str:
    lang = post.get("lang", "ko")
    canonical = url_for(f"{post.get('path') or 'posts/' + post['slug'] + '.html'}")
    sections = [category_name(CAT_BY_NAME[c], lang) for c in post["categories"]]
    if lang == "ko":
        author, publisher_name = CONFIG["author"], CONFIG["name"]
        home_name, home_url = "홈", BASE_URL + "/"
        in_language = "ko-KR"
    else:
        author, publisher_name = CONFIG["author_en"], CONFIG["name_en"]
        home_name, home_url = "Home", BASE_URL + "/en/"
        in_language = "en"
    cat = CAT_BY_NAME[post["categories"][0]]
    published, modified = post_times(post)
    data = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "@id": canonical,
                "url": canonical,
                "headline": post["title"],
                "description": post["summary"],
                "image": [post_og_image(post, lang)],
                "datePublished": published,
                "dateModified": modified,
                "author": {"@type": "Organization", "name": author},
                "publisher": {
                    "@type": "Organization",
                    "name": publisher_name,
                    "logo": {
                        "@type": "ImageObject",
                        "url": absolute_asset("/static/og/v2/logo.png"),
                        "width": 512,
                        "height": 512,
                    },
                },
                "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
                "articleSection": sections,
                "keywords": post["tags"],
                "inLanguage": in_language,
                "isAccessibleForFree": True,
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": home_name, "item": home_url},
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": category_name(cat, lang),
                        "item": url_for(
                            ("en/" if lang == "en" else "") + f"category/{cat['slug']}.html"
                        ),
                    },
                    {"@type": "ListItem", "position": 3, "name": post["title"], "item": canonical},
                ],
            },
        ],
    }
    if post.get("faqs"):
        data["@graph"].append(
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": question,
                        "acceptedAnswer": {"@type": "Answer", "text": answer},
                    }
                    for question, answer in post["faqs"]
                ],
            }
        )
    return json.dumps(data, ensure_ascii=False)


def site_jsonld(lang: str = "ko") -> str:
    if lang == "ko":
        name, alt, url, desc, in_language, author = (
            CONFIG["name"], CONFIG["name_en"], BASE_URL + "/",
            CONFIG["description"], "ko-KR", CONFIG["author"],
        )
    else:
        name, alt, url, desc, in_language, author = (
            CONFIG["name_en"], CONFIG["name"], BASE_URL + "/en/",
            CONFIG["description_en"], "en", CONFIG["author_en"],
        )
    org_id = BASE_URL + "/#organization"
    organization = {
        "@type": "Organization",
        "@id": org_id,
        "name": author,
        "alternateName": name if lang == "en" else alt,
        "url": BASE_URL + "/",
        "logo": {
            "@type": "ImageObject",
            "url": absolute_asset("/static/og/v2/logo.png"),
            "width": 512,
            "height": 512,
        },
    }
    # 공개 채널(contact_channels)을 비웠으면 sameAs 빈 배열을 내보내지 않는다.
    same_as = [ch["url"] for ch in CONFIG.get("contact_channels", []) if ch.get("url")]
    if same_as:
        organization["sameAs"] = same_as
    email = str(CONFIG.get("contact_email", "")).strip()
    if email:
        organization["contactPoint"] = {
            "@type": "ContactPoint",
            "contactType": "editorial",
            "email": email,
            "availableLanguage": ["ko", "en"],
        }
    website = {
        "@type": "WebSite",
        "@id": url + "#website",
        "name": name,
        "alternateName": alt,
        "url": url,
        "description": desc,
        "inLanguage": in_language,
        "publisher": {"@id": org_id},
        "potentialAction": {
            "@type": "SearchAction",
            "target": f"{BASE_URL}/{'en/' if lang == 'en' else ''}search.html?q={{search_term_string}}",
            "query-input": "required name=search_term_string",
        },
    }
    data = {"@context": "https://schema.org", "@graph": [organization, website]}
    return json.dumps(data, ensure_ascii=False)


def collection_jsonld(cat: dict, posts: list[dict], lang: str = "ko") -> str:
    selected = [p for p in posts if cat["name"] in p["categories"] and post_listed(p)][:10]
    data = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": category_name(cat, lang),
        "description": category_desc(cat, lang),
        "url": url_for(("en/" if lang == "en" else "") + f"category/{cat['slug']}.html"),
        "inLanguage": "en" if lang == "en" else "ko-KR",
        "isPartOf": {
            "@type": "WebSite",
            "url": BASE_URL + ("/en/" if lang == "en" else "/"),
        },
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": index + 1,
                    "name": post["title"],
                    "url": url_for(post["path"]),
                }
                for index, post in enumerate(selected)
            ],
        },
    }
    return json.dumps(data, ensure_ascii=False)


def lang_switch_html(lang: str, path: str, ko_path: str | None, en_path: str | None) -> str:
    ko_target = link_between(path, ko_path or "index.html")
    en_target = link_between(path, en_path or "en/index.html")
    ko_current = ' aria-current="true"' if lang == "ko" else ""
    en_current = ' aria-current="true"' if lang == "en" else ""
    label = "언어 선택" if lang == "ko" else "Language"
    return (
        f'<div class="lang-switch" role="group" aria-label="{label}">'
        f'<a href="{ko_target}" lang="ko" hreflang="ko"{ko_current}>KR</a>'
        f'<a href="{en_target}" lang="en" hreflang="en"{en_current}>EN</a>'
        f"</div>"
    )


def alternate_links(ko_path: str | None, en_path: str | None) -> str:
    if not (ko_path and en_path):
        return ""
    return "\n".join(
        [
            f'  <link rel="alternate" hreflang="ko" href="{esc(url_for(ko_path))}">',
            f'  <link rel="alternate" hreflang="en" href="{esc(url_for(en_path))}">',
            f'  <link rel="alternate" hreflang="x-default" href="{esc(url_for(ko_path))}">',
        ]
    )


def page_shell(
    *,
    path: str,
    title: str,
    description: str,
    body: str,
    jsonld: str,
    active: str = "",
    og_type: str = "website",
    og_image: str = "",
    og_title: str = "",
    og_image_type: str = "",
    article_times: tuple[str, str] | None = None,
    head_extra: str = "",
    robots: str = "",
    lang: str = "ko",
    ko_path: str | None = None,
    en_path: str | None = None,
    canonical_url: str = "",
) -> str:
    rel = lang_rel(path, lang)
    root_rel = rel_prefix(path)
    og_image = og_image or absolute_asset(default_og_path(lang))
    if not og_image_type:
        ext = posixpath.splitext(urlparse(og_image).path)[1].lower()
        og_image_type = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".gif": "image/gif",
        }.get(ext, "image/png")
    head_extras: list[str] = []
    if og_type == "article" and article_times:
        published, modified = article_times
        head_extras.append(
            f'  <meta property="article:published_time" content="{esc(published)}">\n'
            f'  <meta property="article:modified_time" content="{esc(modified)}">'
        )
    ga_id = str(CONFIG.get("ga_measurement_id", "")).strip()
    if ga_id:
        head_extras.append(
            f'  <script async src="https://www.googletagmanager.com/gtag/js?id={esc(ga_id)}"></script>\n'
            "  <script>\n"
            "    window.dataLayer = window.dataLayer || [];\n"
            "    function gtag(){dataLayer.push(arguments);}\n"
            "    gtag('js', new Date());\n"
            f"    gtag('config', '{esc(ga_id)}');\n"
            "  </script>"
        )
    client = str(CONFIG.get("adsense_client", "")).strip()
    if client:
        head_extras.append(
            '  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
            f'?client={esc(client)}" crossorigin="anonymous"></script>'
        )
    if head_extra:
        head_extras.append(head_extra)
    head_extra = "\n".join(head_extras)
    if lang == "ko":
        site_name, site_alt = CONFIG["name"], CONFIG["name_en"]
        tagline, site_desc = CONFIG["tagline"], CONFIG["description"]
        og_locale = "ko_KR"
        skip, nav_label, footer_label = "본문 바로가기", "주요 메뉴", "바닥글 메뉴"
        nav_toggle_label = "메뉴 열기"
        brand_home = f"{CONFIG['name']} 홈"
        rss_title = f"{CONFIG['name']} 새 글 피드"
        footer_note = (
            "공개된 공지와 보도를 확인해 정리하며, 글마다 확인일과 출처를 남깁니다. "
            "게시된 일정·금액은 기관 사정으로 달라질 수 있습니다."
        )
        fav_title, fav_lang = "구글 즐겨찾기에 영종인포 추가", "ko"
        build_notice = CONFIG.get("build_notice", "")
    else:
        site_name, site_alt = CONFIG["name_en"], CONFIG["name"]
        tagline, site_desc = CONFIG["tagline_en"], CONFIG["description_en"]
        og_locale = "en_US"
        skip, nav_label, footer_label = "Skip to content", "Main menu", "Footer menu"
        nav_toggle_label = "Open menu"
        brand_home = f"{CONFIG['name_en']} home"
        rss_title = f"{CONFIG['name_en']} feed"
        footer_note = (
            "We check public notices and press releases and record the date checked and "
            "the sources in every article. Schedules, prices and opening hours can change; "
            "confirm with the organisation before you travel."
        )
        fav_title, fav_lang = "Add YeongjongInfo to Google Favorites", "en"
        build_notice = CONFIG.get("build_notice_en", "")
    return render_template(
        "base.html",
        LANG=lang,
        ROBOTS=esc(robots or DEFAULT_ROBOTS),
        TITLE=esc(title),
        DESCRIPTION=esc(description),
        META_DESCRIPTION=esc(meta_description(description)),
        OG_DESCRIPTION=esc(description),
        CANONICAL=esc(canonical_url or url_for(path)),
        ALTERNATES=alternate_links(ko_path, en_path),
        OG_TYPE=og_type,
        OG_LOCALE=og_locale,
        OG_TITLE=esc(og_title or title),
        OG_IMAGE=esc(og_image),
        OG_IMAGE_TYPE=esc(og_image_type),
        OG_IMAGE_ALT=esc(og_title or title),
        SITE_NAME=esc(site_name),
        SITE_NAME_EN=esc(site_alt),
        SITE_DESC=esc(site_desc),
        TAGLINE=esc(tagline),
        REL=rel,
        ROOT_REL=root_rel,
        FEED_HREF=f"{rel}feed.xml",
        RSS_TITLE=esc(rss_title),
        SKIP=skip,
        NAV_LABEL=nav_label,
        NAV_TOGGLE_LABEL=nav_toggle_label,
        BRAND_HOME=esc(brand_home),
        FOOTER_LABEL=footer_label,
        FOOTER_NOTE=footer_note,
        FAV_TITLE=esc(fav_title),
        FAV_LANG=fav_lang,
        LANG_SWITCH=lang_switch_html(lang, path, ko_path, en_path),
        NAV=nav_html(rel, active, lang),
        HEADER_TOOLS=header_tools_html(rel, root_rel, lang),
        TOPBAR=topbar_html(POSTS_BY_LANG[lang], rel, lang) if POSTS_BY_LANG[lang] else "",
        FOOTER_COLS=footer_cols_html(rel, root_rel, lang),
        BODY=body,
        JSONLD=jsonld,
        HEAD_EXTRA=head_extra,
        YEAR=str(dt.date.today().year),
        BUILD_NOTICE=esc(build_notice),
    )


# ---------------------------------------------------------------------------
# 페이지 생성
# ---------------------------------------------------------------------------
def deadline_data(posts: list[dict]) -> list[str]:
    return sorted({p["apply_end"] for p in posts if p.get("apply_end") and post_listed(p)})


def today_strip_html(rel: str, posts: list[dict], lang: str = "ko", root: str | None = None) -> str:
    dates = deadline_data(posts)
    payload = json.dumps(dates, ensure_ascii=False).replace("</", "<\\/")
    asset_root = root if root is not None else rel
    if lang == "ko":
        eyebrow, count_default, link = "오늘의 영종", "마감 일정", "마감·일정 전체 보기"
    else:
        eyebrow, count_default, link = "Yeongjong today", "Deadlines", "All deadlines"
    return f"""    <section class="today-strip" data-today-strip data-src="{asset_root}static/data/today.json">
      <p class="today-date"><span class="today-eyebrow">{eyebrow}</span><strong data-today>—</strong></p>
      <div class="today-chips">
        <span class="today-chip is-count" data-deadline-count>{count_default}</span>
        <span class="today-chip" data-today-weather hidden></span>
        <span class="today-chip" data-today-air hidden></span>
        <span class="today-chip" data-today-tide hidden></span>
      </div>
      <a class="today-link" href="{rel}deadline.html">{link} →</a>
      <script type="application/json" id="deadline-data">{payload}</script>
    </section>"""


def search_box_html(rel: str, lang: str = "ko", big: bool = False) -> str:
    if lang == "ko":
        placeholder = "주차요금, 심야약국, 통행료 감면…"
        label, button = "사이트에서 찾기", "검색"
    else:
        placeholder = "Parking fees, night pharmacy, bridge tolls…"
        label, button = "Search this site", "Search"
    cls = "search-box search-box-lg" if big else "search-box"
    return f"""<form class="{cls}" action="{rel}search.html" method="get" role="search">
            <label class="sr-only" for="q-{ 'top' if big else 'side' }">{label}</label>
            <input type="search" id="q-{ 'top' if big else 'side' }" name="q" placeholder="{esc(placeholder)}" autocomplete="off">
            <button type="submit">{button}</button>
          </form>"""


def add_table_labels(html_text: str) -> str:
    """표의 머리글을 각 칸 data-label 로 붙여, 좁은 화면에서 카드처럼 접히게 한다."""

    def fix_table(match: re.Match[str]) -> str:
        inner = match.group(1)
        head_m = re.search(r"<thead>.*?</thead>", inner, flags=re.S)
        body_m = re.search(r"<tbody>.*?</tbody>", inner, flags=re.S)
        if not head_m or not body_m:
            return match.group(0)
        heads = [
            re.sub(r"<[^>]+>", "", cell).strip()
            for cell in re.findall(r"<th[^>]*>(.*?)</th>", head_m.group(0), flags=re.S)
        ]
        if not heads:
            return match.group(0)

        def fix_row(row_m: re.Match[str]) -> str:
            counter = [0]

            def fix_cell(cell_m: re.Match[str]) -> str:
                idx = counter[0]
                counter[0] += 1
                label = heads[idx] if idx < len(heads) else ""
                if not label:
                    return cell_m.group(0)
                return f'<td data-label="{esc(label)}">'

            return re.sub(r"<td[^>]*>", fix_cell, row_m.group(0))

        new_body = re.sub(r"<tr>.*?</tr>", fix_row, body_m.group(0), flags=re.S)
        table_open = '<table class="is-wide">' if len(heads) >= 5 else "<table>"
        return table_open + head_m.group(0) + new_body + "</table>"

    return re.sub(r"<table>(.*?)</table>", fix_table, html_text, flags=re.S)

def card_badge_html(post: dict, lang: str = "ko") -> str:
    if post.get("apply_end") and dday_of(post["apply_end"]) <= 60:
        days = dday_of(post["apply_end"])
        text = "마감" if days < 0 else ("D-DAY" if days == 0 else f"D-{days}")
        return f'<span class="badge is-dday" data-until-num="{post["apply_end"]}">{text}</span>'
    if (today_kst() - dt.date.fromisoformat(post["date"])).days == 0:
        return f'<span class="badge">{"새 글" if lang == "ko" else "NEW"}</span>'
    return ""

def home_card_html(post: dict, rel: str, root: str, lang: str = "ko", cat: dict | None = None) -> str:
    """Airbnb 스타일 사진 카드 한 장 (홈 격자·카테고리 띠 공용).

    cat 을 넣으면 그 분야 기준으로 카드의 분야 표시·색을 그린다(홈 카테고리 띠).
    넣지 않으면 글의 대표 카테고리(categories[0])를 쓴다.
    """
    cat = cat or CAT_BY_NAME[post["categories"][0]]
    href = f"{rel}posts/{post['slug']}.html"
    d = dt.date.fromisoformat(post["updated"])
    checked = (
        f"{d.month}월 {d.day}일 확인"
        if lang == "ko"
        else f"checked {fmt_date_en_short(post['updated'])}"
    )
    read_text = f"{post['minutes']}분" if lang == "ko" else f"{post['minutes']} min"
    cat_label = EN_NAV_SHORT[cat["slug"]] if lang == "en" else category_name(cat, lang)
    return f"""        <a class="hcard" href="{href}">
          {thumb_html(post, root, lang, card_badge_html(post, lang), cat)}
          <h3>{esc(post['title'])}</h3>
          <div class="meta"><span class="where">{esc(cat_label)} · {checked}</span><span class="time">{read_text}</span></div>
        </a>"""

def home_search_pill_html(rel: str, lang: str = "ko") -> str:
    """알약형 검색바. 실제 /search.html 로 검색어가 넘어간다."""
    if lang == "ko":
        lab = "무엇이 궁금하세요?"
        placeholder = "주차요금, 심야약국, 통행료 감면…"
        area_lab, area_val = "지역", "영종구 · 인천공항"
        orb = "검색"
    else:
        lab = "What do you need?"
        placeholder = "Parking fees, night pharmacy, bridge tolls…"
        area_lab, area_val = "Where", "Yeongjong, Incheon"
        orb = "Search"
    return f"""      <form class="search-pill" action="{rel}search.html" method="get" role="search">
        <div class="seg seg-main">
          <label class="lab" for="q-home">{lab}</label>
          <input type="search" id="q-home" name="q" placeholder="{esc(placeholder)}" autocomplete="off">
        </div>
        <div class="seg seg-area" aria-hidden="true">
          <span class="lab">{area_lab}</span>
          <span class="val">{area_val}</span>
        </div>
        <button class="orb" type="submit" aria-label="{orb}">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="6.4"/><path d="M15.8 15.8 21 21"/></svg>
        </button>
      </form>"""

def post_hero_html(post: dict, rel: str, lang: str = "ko") -> str:
    cat = CAT_BY_NAME[post["categories"][0]]
    who = CONFIG["author_en"] if lang == "en" else CONFIG["author"]
    checked = fmt_date_short(post["updated"])
    date_short = fmt_date_short(post["date"])
    check_svg = (
        '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M4 12.5 9.2 18 20 6.5"/></svg>'
    )
    clock_svg = (
        '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2.2" stroke-linecap="round" aria-hidden="true">'
        '<path d="M12 7v5l3.2 2"/><circle cx="12" cy="12" r="9"/></svg>'
    )
    if lang == "ko":
        home, crumb_aria = "홈", "위치"
        read_text = f"{post['minutes']}분 읽기"
        badges = [
            f"<span>{check_svg}확인일 {checked}</span>",
            f"<span>{clock_svg}{read_text}</span>",
        ]
        if post["date"] != post["updated"]:
            badges.append(f"<span>{clock_svg}{date_short} 발행</span>")
        byline = (
            f'<span class="av" aria-hidden="true">영</span><b>{esc(who)}</b>'
            f'<span class="dot" aria-hidden="true"></span>'
            f"<span>{fmt_date(post['updated'])} 기준 확인</span>"
        )
    else:
        home, crumb_aria = "Home", "Breadcrumb"
        read_text = f"{post['minutes']} min read"
        badges = [
            f"<span>{check_svg}Checked {checked}</span>",
            f"<span>{clock_svg}{read_text}</span>",
        ]
        if post["date"] != post["updated"]:
            badges.append(f"<span>{clock_svg}Published {date_short}</span>")
        byline = (
            f'<span class="av" aria-hidden="true">Y</span><b>{esc(who)}</b>'
            f'<span class="dot" aria-hidden="true"></span>'
            f"<span>Checked {fmt_date_en(post['updated'])}</span>"
        )
    return f"""  <section class="post-hero">
    <div class="wrap">
      <nav class="crumb" aria-label="{crumb_aria}">
        <a href="{rel}index.html">{home}</a>
        <span class="sep" aria-hidden="true">›</span>
        <a href="{rel}category/{cat['slug']}.html">{esc(category_name(cat, lang))}</a>
        <span class="sep" aria-hidden="true">›</span>
        <span class="cur">{esc(short_title(post['title'], 20))}</span>
      </nav>
      <h1>{esc(post['title'])}</h1>
      <p class="lead">{esc(post['summary'])}</p>
      <div class="badges">{"".join(badges)}</div>
      <div class="byline">{byline}</div>
    </div>
  </section>"""

def rail_cta_html(rel: str, lang: str = "ko", root: str | None = None) -> str:
    if lang == "ko":
        title = "주차요금, 미리 계산해 두세요"
        text = "출차 시각만 넣으면 인천공항·운서역 요금과 감면액이 바로 나옵니다."
        button = "주차요금 계산하기"
        link = "마감 캘린더 보기 →"
    else:
        title = "Price your parking first"
        text = "Enter the exit time to see ICN and Unseo fees with discounts applied."
        button = "Open the calculator"
        link = "All deadlines →"
    root = rel if root is None else root
    return f"""        <div class="rail-cta">
          <h4>{title}</h4>
          <p>{text}</p>
          <a class="btn-pri" href="{root}parking-calculator.html">{button}</a>
          <a class="rail-link" href="{rel}deadline.html">{link}</a>
        </div>"""

def tab_nav_html(rel: str, lang: str = "ko", active: str = "") -> str:
    """홈·카테고리 상단의 카테고리 탭 (Airbnb 아이콘 탭). 글 수가 적은 분야는 빠진다."""
    items = []
    for slug in PORTAL_ORDER:
        if slug not in NAV_CATEGORY_SLUGS:
            continue
        cat = CAT_BY_SLUG[slug]
        label = EN_NAV_SHORT[slug] if lang == "en" else cat["name"]
        is_on = slug == active
        cls = "tab on" if is_on else "tab"
        cur = ' aria-current="page"' if is_on else ""
        items.append(
            f'<a class="{cls}" href="{rel}category/{slug}.html"{cur}>'
            f"{TAB_ICONS[slug]}<span>{esc(label)}</span></a>"
        )
    aria = "카테고리" if lang == "ko" else "Categories"
    return (
        f'    <nav class="tabs" aria-label="{aria}">\n      '
        + "\n      ".join(items)
        + "\n    </nav>"
    )

def thumb_html(post: dict, root: str, lang: str = "ko", extra: str = "", cat: dict | None = None) -> str:
    """카드 썸네일. 대표 사진이 없으면 카테고리 색 타이포 카드로 대신한다."""
    image = str(post.get("image", "")).strip()
    if image:
        # 16:9 도표형 인포그래픽("-diagram.png")은 1:1·4:3 카드에서 글자가 잘리지 않도록
        # 전체를 담아 보여 준다(contain). 사진은 지금처럼 카드를 꽉 채워 자른다(cover).
        diagram = "-diagram" in image.rsplit("/", 1)[-1]
        thumb_cls = "thumb is-diagram" if diagram else "thumb"
        return (
            f'<div class="{thumb_cls}"><img src="{esc(root + image.lstrip("/"))}" alt="" '
            f'width="640" height="640" loading="lazy" decoding="async">{extra}</div>'
        )
    cat = cat or CAT_BY_NAME[post["categories"][0]]
    c1, c2 = CAT_COLORS[cat["slug"]]
    attr = ""
    if post.get("apply_end") and dday_of(post["apply_end"]) <= 60:
        d = dt.date.fromisoformat(post["apply_end"])
        days = dday_of(post["apply_end"])
        value = "마감" if days < 0 else ("D-DAY" if days == 0 else f"D-{days}")
        note = (
            f"{d.month}월 {d.day}일까지"
            if lang == "ko"
            else f"until {fmt_date_en_short(post['apply_end'])}"
        )
        attr = f' data-until-num="{post["apply_end"]}"'
    elif post.get("stat"):
        value, note = post["stat"], post.get("stat_label", "")
    else:
        d = dt.date.fromisoformat(post["updated"])
        value = f"{d.month:02d}.{d.day:02d}"
        note = "최종 확인" if lang == "ko" else "Last checked"
    val_cls = "g-val is-long" if len(value) >= 6 else "g-val"
    return (
        f'<div class="thumb is-ghost" style="--c1:{c1};--c2:{c2}">'
        f'<span class="g-cat">{esc(category_name(cat, lang))}</span>'
        f'<b class="{val_cls}"{attr}>{esc(value)}</b>'
        f'<span class="g-note">{esc(note)}</span>{extra}</div>'
    )

def tiles_html(posts: list[dict], rel: str, root: str, lang: str = "ko") -> str:
    """자주 찾는 것 — 실제 페이지·글로 바로 가는 링크 격자 (6열 × 2행)."""
    by_slug = {p["slug"]: p for p in posts}

    def post_href(key: str) -> str:
        for slug, post in by_slug.items():
            if key in slug:
                return f"{rel}posts/{slug}.html"
        return ""

    if lang == "ko":
        title, sub = "자주 찾는 것", "동네 이름이나 궁금한 것부터 바로 들어가세요"
        rows = [
            (f"{root}airport-live.html", "공항 실시간 현황", "출국장·주차·체크인"),
            (f"{root}parking-calculator.html", "주차 계산기", "출차 시각만 넣으면"),
            (f"{root}duty-free-calculator.html", "면세한도 계산기", "입국 세금 미리"),
            (f"{root}tide-calculator.html", "실미도 바닷길", "지금 건널 수 있나"),
            (f"{rel}deadline.html", "마감 캘린더", "신청 기한 모아보기"),
            (post_href("haerugil"), "소무의도 해루질", "물때·금어기 한눈에"),
            (post_href("daiso"), "다이소 준비물", "TSA 자물쇠 2,000원"),
            (post_href("coat-storage"), "외투보관", "T1·T2 요금 비교"),
            (post_href("arex-timetable"), "공항철도", "T2 시간표와 할인"),
            (post_href("inspire-resort-dining"), "인스파이어", "식당 13곳 동선"),
            (post_href("bridge-toll"), "영종대교 통행료", "감면 대상과 금액"),
            (post_href("clinic-pharmacy"), "야간 약국", "주말 진료·심야 약국"),
            (post_href("airport-parking-guide"), "공항 주차", "단기·장기·예약"),
            (f"{root}fishing-deals.html", "낚시용품 특가", "겨울 장비 할인 모음"),
            (f"{root}routine.html", "돈 버는 루틴", "하루 5분 적립"),
            (f"{root}en/index.html", "English", "영문 안내 모음"),
        ]
    else:
        title, sub = "Find it fast", "Jump straight to the thing you need"
        rows = [
            (f"{root}parking-calculator.html", "Parking fee", "Price your exit time"),
            (f"{rel}deadline.html", "Deadlines", "Applications in date order"),
            (post_href("haerugil"), "Somuido tide", "Low tide and closed season"),
            (post_href("daiso"), "Daiso kit", "TSA locks from 2,000 won"),
            (post_href("coat-storage"), "Coat storage", "T1 and T2 compared"),
            (post_href("arex-timetable"), "Airport rail", "T2 timetable and fares"),
            (post_href("inspire-resort-dining"), "Inspire Resort", "13 restaurants mapped"),
            (post_href("bridge-toll"), "Bridge tolls", "Discounts and amounts"),
            (post_href("clinic-pharmacy"), "Night pharmacy", "Weekend and late care"),
            (post_href("airport-parking-guide"), "Airport parking", "Short, long and booked"),
            (f"{root}routine.html", "Daily rewards", "Five minutes a day"),
            (f"{root}index.html", "한국어판", "Korean edition"),
        ]
    tiles = "".join(
        f'<a class="tile" href="{href}"><span class="n">{esc(name)}</span>'
        f'<span class="s">{esc(note)}</span></a>'
        for href, name, note in rows
        if href and not deals_hidden(href)
    )
    return f"""    <section class="sec">
      <div class="sec-head">
        <h2>{title}<span class="sub">{sub}</span></h2>
      </div>
      <div class="tiles">
        {tiles}
      </div>
    </section>"""

def toc_items_html(toc: list[tuple[int, str, str]]) -> str:
    items = []
    for level, hid, text in toc:
        cls = ' class="toc-sub"' if level == 3 else ""
        items.append(f'<li{cls}><a href="#{hid}">{md_inline(text)}</a></li>')
    return "".join(items)

# 본문 소제목에서 찾는 빠른 이동 묶음. (칩 이름, 소제목에 나오는 낱말)
JUMP_GROUPS: list[tuple[str, str]] = [
    ("주차", r"주차"),
    ("가는 법", r"가는\s*법|오시는\s*길|찾아가|위치|주소|셔틀|버스|지하철|동선|코스|어디서"),
    ("요금", r"요금|가격|비용|얼마|금액|입장료|세금|환급|지원금|할인|무료"),
    ("일정", r"일정|날짜|기간|시기|언제|시간표|운영\s*시간|개통|시행|마감|해제|달력|한눈에"),
    ("문의·예약", r"문의|예약|신청|접수|전화|연락|상담"),
    ("달라지는 것", r"달라지는|바뀌는|개편"),
    ("준비물·주의", r"준비물|주의|유의|놓치|함정|체크|꿀팁"),
    ("비교·선택", r"비교|추천|차이|고르는|어느|뭐가|vs"),
]


def jump_chips_html(toc: list[tuple[int, str, str]], lang: str = "ko") -> str:
    """글 상단 모바일 빠른 이동 칩. 실제 소제목에 있는 주제만 골라 앵커로 잇는다.

    맞는 소제목이 2개 미만이면 만들지 않는다(짧은 글에 억지로 띄우지 않음).
    """
    if lang != "ko" or len(toc) < 2:
        return ""
    plain = lambda text: re.sub(r"<[^>]+>", "", md_inline(text)).strip()
    picked: dict[int, tuple[str, str]] = {}
    used: set[str] = set()
    for label, pattern in JUMP_GROUPS:
        for idx, (_level, hid, text) in enumerate(toc):
            if hid in used:
                continue
            if re.search(pattern, plain(text), re.I):
                used.add(hid)
                picked[idx] = (label, hid)
                break
    if len(picked) < 2:
        return ""
    arrow = (
        '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M6 9l6 6 6-6"/></svg>'
    )
    chips = "".join(
        f'<a class="jump-chip" href="#{hid}">{esc(label)}{arrow}</a>'
        for _idx, (label, hid) in sorted(picked.items())[:6]
    )
    return f"""        <nav class="jump-chips" aria-label="이 글 빠른 이동">
          <span class="jump-chips-label">바로가기</span>
          <div class="jump-track">{chips}</div>
        </nav>
"""


def event_ended_html(post: dict, lang: str = "ko") -> str:
    """행사·일정이 끝난 글의 안내 배너. 서버(KST)와 브라우저가 모두 날짜를 확인한다."""
    event_end = str(post.get("event_end", "")).strip()
    if not event_end:
        return ""
    end = dt.date.fromisoformat(event_end)
    ended = end < today_kst()
    if lang == "ko":
        date_text = f"{end.year}년 {end.month}월 {end.day}일"
        title = "종료된 일정 안내"
        body = (
            f"이 글의 일정은 {date_text}에 끝났습니다. "
            "최신 일정은 공식 안내에서 다시 확인해 주세요."
        )
        more = f'<a href="../events.html">이번 달 행사·마감 보기 →</a>'
    else:
        date_text = fmt_date_en(event_end)
        title = "This event has ended"
        body = (
            f"The schedule in this article ended on {date_text}. "
            "Check the official notice for the latest dates."
        )
        more = ""
    hidden = "" if ended else " hidden"
    return f"""        <div class="event-ended" data-event-end="{esc(event_end)}" role="note"{hidden}>
          <span class="event-ended-ico" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.2 2"/></svg>
          </span>
          <div class="event-ended-txt">
            <strong>{title}</strong>
            <p>{body}</p>
            {more}
          </div>
        </div>"""


def toc_mobile_html(toc: list[tuple[int, str, str]], lang: str = "ko") -> str:
    if len(toc) < 2:
        return ""
    title = "목차" if lang == "ko" else "Contents"
    count = f"{len(toc)}개" if lang == "ko" else f"{len(toc)} sections"
    return f"""      <div class="toc-mobile">
        <button class="toc-toggle" type="button" data-toc-toggle aria-expanded="false" aria-controls="toc-box">
          <span>{title}</span><b>{count}</b>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>
        </button>
        <div class="toc-box" id="toc-box" hidden>
          <ol>{toc_items_html(toc)}</ol>
        </div>
      </div>"""

def tool_cards_html(posts: list[dict], rel: str, root: str, lang: str = "ko") -> str:
    """계산기·물때·루틴 바로가기 (Airbnb 소프트 카드)."""
    tide_href = (
        f"{root}tide-calculator.html"
        if lang == "ko"
        else f"{rel}posts/2026-12-02-yeongjong-haerugil-fishing-guide.html"
    )
    if lang == "ko":
        title = "바로 쓰는 도구"
        sub = "글을 읽지 않아도 바로 쓸 수 있는 여섯 가지"
        items = [
            ("live", "공항 실시간 현황", "출국장 대기·주차장 혼잡도·온라인 체크인 바로가기", "열어보기", f"{root}airport-live.html"),
            ("calc", "주차요금 계산기", "출차 시각만 넣으면 인천공항·운서역 요금이 나옵니다", "계산하기", f"{root}parking-calculator.html"),
            ("bag", "면세한도 계산기", "입국 전 면세 800달러·주류·담배 초과 세금을 미리", "계산하기", f"{root}duty-free-calculator.html"),
            ("tide", "실미도 바닷길·물때", "지금 건널 수 있는지, 소무의도 간조는 언제인지", "확인하기", tide_href),
            ("coin", "매일 돈 버는 루틴", "네이버페이·출석체크를 하루 5분으로 끝냅니다", "루틴 보기", f"{root}routine.html"),
            ("print", "출력용 자료실", "물때 달력·영종도 안내도, 가게에 비치할 A4 1장 PDF", "PDF 보기", f"{root}print.html"),
        ]
    else:
        title = "Tools you can use now"
        sub = "Three things that work without reading a guide"
        items = [
            ("calc", "Parking fee", "Enter your exit time to price ICN and Unseo parking", "Calculate", f"{root}parking-calculator.html"),
            ("tide", "Tide at Somuido", "Low tide, height and the closed season on one screen", "Check", tide_href),
            ("coin", "Daily rewards", "NAVER Pay and check-ins in five minutes a day", "Open", f"{root}routine.html"),
        ]
    items = [row for row in items if not deals_hidden(row[4])]
    # 카드 수에 맞춰 열 수를 정한다(3장→3열, 4장→4열).
    grid_cls = "tool-grid" + (f" tool-grid-{len(items)}" if len(items) > 3 else "")
    cards = "".join(
        f"""        <a class="tool-card" href="{href}">
          <span class="t-ico" aria-hidden="true">{TOOL_ICONS[ico]}</span>
          <b>{esc(name)}</b>
          <span class="t-sub">{esc(text)}</span>
          <span class="t-go">{esc(go)} →</span>
        </a>"""
        for ico, name, text, go, href in items
    )
    return f"""    <section class="sec sec-tools sec-tools-top">
      <div class="sec-head">
        <h2>{title}<span class="sub">{sub}</span></h2>
      </div>
      <div class="{grid_cls}">
{cards}
      </div>
    </section>"""


def home_top_guides_html(posts: list[dict], rel: str, lang: str = "ko") -> str:
    """홈 '핵심 가이드 TOP 5' — 가장 많이 찾는 글 다섯 편으로 바로 들어가는 번호 목록.

    HOME_TOP_GUIDES 의 슬러그를 실제 발행 글과 맞춰 그린다. 없는 글은 빠지고
    번호는 남은 글끼리 1번부터 다시 매긴다.
    """
    if lang != "ko":
        return ""
    by_slug = {p["slug"]: p for p in posts}
    rows = []
    for slug, name, note in HOME_TOP_GUIDES:
        if slug not in by_slug:
            continue
        no = f"{len(rows) + 1:02d}"
        rows.append(
            f'        <li><a href="{rel}posts/{slug}.html">'
            f'<span class="g-no" aria-hidden="true">{no}</span>'
            f'<span class="g-txt"><b>{esc(name)}</b>'
            f'<span>{esc(note)}</span></span>'
            f'<span class="g-go" aria-hidden="true">→</span></a></li>'
        )
    if not rows:
        return ""
    items = "\n".join(rows)
    return f"""    <section class="sec sec-guides">
      <div class="sec-head">
        <h2>핵심 가이드 TOP 5<span class="sub">공항·물때·지원금, 가장 많이 찾는 다섯 편</span></h2>
      </div>
      <ol class="guide-list">
{items}
      </ol>
    </section>"""

# ---------------------------------------------------------------------------
# 포털 홈 (디자인 시안 01 · 뉴스·매거진 포털형)
#   히어로·주요 안내·최신 글·카테고리 카드·마감 배너는 모두 posts/*.md 에서
#   자동으로 만들어집니다. 글 머리말에서 선택적으로 읽는 값:
#     facts: ["라벨 | 값 | 덧붙임", ...]        히어로 아래 팩트 스트립 (최대 3)
#     stat / stat_label: "14.8만 원" / "동절기 월 최대"   사진 없는 글 카드 상단 숫자
#     pick: 1~5                               홈 '주요 안내' 패널 게재 순서
# ---------------------------------------------------------------------------
def today_kst() -> dt.date:
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=9)).date()


def dday_of(value: str) -> int:
    return (dt.date.fromisoformat(value) - today_kst()).days


def short_title(title: str, limit: int = 28) -> str:
    """탭·패널에 넣을 짧은 제목. 가운데 단어 경계에서 자른다."""
    text = title.strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    half = limit // 2
    if " " in cut[half:]:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ·,-—") + "…"


def upcoming_deadlines(posts: list[dict], limit: int = 3) -> list[dict]:
    today = today_kst().isoformat()
    rows = [p for p in posts if p.get("apply_end") and p["apply_end"] >= today and post_listed(p)]
    rows.sort(key=lambda p: (p["apply_end"], p["date"]))
    return rows[:limit]


def topbar_html(posts: list[dict], rel: str, lang: str = "ko") -> str:
    """상단 유틸리티 바: 오늘 날짜 · 마감 임박 타이커 · 날씨/물때."""
    items = []
    for post in [p for p in upcoming_deadlines(posts, 6) if dday_of(p["apply_end"]) <= 60][:3]:
        items.append(
            f'<span class="tb-item" data-until="{esc(post["apply_end"])}">'
            f'<a href="{rel}posts/{post["slug"]}.html">{esc(short_title(post["title"], 26))}</a>'
            f"</span>"
        )
    headline = "마감 임박" if lang == "ko" else "Deadlines"
    if items:
        ticker = f"<b>{headline}</b>" + "<i>·</i>".join(items)
    else:
        fallback = "마감 캘린더" if lang == "ko" else "All deadlines"
        ticker = (
            f'<b>{headline}</b><span class="tb-item">'
            f'<a href="{rel}deadline.html">{fallback}</a></span>'
        )
    if lang == "ko":
        tide_href = f"{rel}tide-calculator.html"
        tide_label = "오늘"
        tide_default = "물때·바닷길"
    else:
        tide_post = next((p for p in posts if "haerugil" in p["slug"]), None)
        tide_href = f"{rel}posts/{tide_post['slug']}.html" if tide_post else f"{rel}deadline.html"
        tide_label = "Today"
        tide_default = "Tide chart"
    return f"""  <div class="topbar">
    <div class="wrap topbar-inner">
      <span class="tb-date" data-today>—</span>
      <span class="tb-sep" aria-hidden="true"></span>
      <div class="tb-ticker">{ticker}</div>
      <div class="tb-right">
        <span class="tb-weather" data-today-weather hidden></span>
        <a class="tb-tide" href="{tide_href}"><span>{tide_label}</span><strong data-today-tide>{tide_default}</strong></a>
      </div>
    </div>
  </div>"""








def quickband_html(posts: list[dict], rel: str, root: str, lang: str = "ko") -> str:
    """계산기·물때·루틴 퀵배너 (히어로 아래)."""
    tide_href = (
        f"{root}tide-calculator.html"
        if lang == "ko"
        else f"{rel}posts/2026-12-02-yeongjong-haerugil-fishing-guide.html"
    )
    if lang == "ko":
        items = [
            ("🧮", "주차 계산기", "출차 시각을 넣으면 요금이 나옵니다", "계산", f"{root}parking-calculator.html"),
            ("🌊", "실미도 바닷길", "지금 건널 수 있는지 바로 확인", "확인", tide_href),
            ("💸", "돈 버는 루틴", "네이버페이·출석체크 하루 5분", "5분", f"{root}routine.html"),
        ]
    else:
        items = [
            ("🧮", "Parking fee", "Enter your exit time", "Calc", f"{root}parking-calculator.html"),
            ("🌊", "Tide at Somuido", "Low tide, size and closed season", "Check", tide_href),
            ("💸", "Daily rewards", "NAVER Pay and check-ins in 5 min", "5 min", f"{root}routine.html"),
        ]
    links = "".join(
        f'<a href="{href}"><span class="ico" aria-hidden="true">{ico}</span>'
        f'<span class="lbl"><b>{title}</b><span>{sub}</span></span>'
        f'<span class="val">{value}</span></a>'
        for ico, title, sub, value, href in items
    )
    return f'    <div class="quickband">{links}</div>'






def catband_html(
    cat: dict,
    chosen: list[dict],
    total: int,
    rel: str,
    root: str,
    lang: str = "ko",
) -> str:
    """카테고리 띠 — 홈 위쪽과 사진이 겹치지 않게 고른 카드만 받는다."""
    cards = "".join(home_card_html(p, rel, root, lang, cat) for p in chosen)
    if not cards:
        empty_text = "아직 이 카테고리에 글이 없습니다." if lang == "ko" else "No articles in this section yet."
        cards = f'<p class="empty">{empty_text}</p>'
    more = "더보기 →" if lang == "ko" else "See all →"
    if lang == "ko":
        count = f"{total}편"
    else:
        count = f"{total} article" + ("" if total == 1 else "s")
    return f"""    <section class="catband" id="cat-{cat['slug']}">
      <div class="sec-head">
        <h2>{esc(category_name(cat, lang))}<span class="sub">{count}</span></h2>
        <a class="more" href="{rel}category/{cat['slug']}.html">{more}</a>
      </div>
      <div class="grid grid-3">
{cards}
      </div>
    </section>"""


def deadline_banner_html(posts: list[dict], rel: str, lang: str = "ko") -> str:
    rows = [p for p in upcoming_deadlines(posts, 6) if dday_of(p["apply_end"]) <= 45][:3]
    chips = []
    for post in rows:
        d = dt.date.fromisoformat(post["apply_end"])
        days = dday_of(post["apply_end"])
        value = "마감" if days < 0 else ("D-DAY" if days == 0 else f"D-{days}")
        until = (
            f"{d.month}월 {d.day}일까지"
            if lang == "ko"
            else f"until {fmt_date_en_short(post['apply_end'])}"
        )
        urgent = " is-urgent" if 0 <= days <= 3 else ""
        chips.append(
            f'<a class="b-chip" href="{rel}posts/{post["slug"]}.html">'
            f'<b{urgent} data-until-num="{post["apply_end"]}">{value}</b>'
            f'<span>{esc(short_title(post["title"], 22))}<br>{until}</span></a>'
        )
    if not chips:
        return ""
    if lang == "ko":
        eyebrow = "마감 캘린더"
        title = f"지금 챙겨야 할 마감 {len(chips)}건"
        text = "신청 기간이 지나면 다음 달로 넘어갑니다. D-day는 화면을 열 때마다 오늘 날짜로 다시 계산합니다."
        more = "마감 일정 전체 보기 →"
    else:
        eyebrow = "Deadline calendar"
        plural = "deadline" if len(chips) == 1 else "deadlines"
        title = f"{len(chips)} {plural} to clear now"
        text = "Once the window closes it moves to next month. D-days are recalculated against today every time the page opens."
        more = "All deadlines →"
    return f"""    <section class="banner">
      <div class="txt">
        <span class="eyebrow">{eyebrow}</span>
        <h3>{title}</h3>
        <p>{text}</p>
        <a class="banner-link" href="{rel}deadline.html">{more}</a>
      </div>
      <div class="chips">{"".join(chips)}</div>
    </section>"""


# ---------------------------------------------------------------------------
# 홈 「오늘의 영종 10초 보드」 — 첫 화면 맨 위 대시보드 (Q1 · Q3)
#   · 인천공항 지금: 실시간 수치를 지어 넣지 않고 airport-live.html 허브로 보낸다.
#   · 오늘 소무의도 물때·갯벌: tide-202612.json(소무의도)에서 빌드 때 압축 데이터를 만들어
#     브라우저가 한국 시간 '오늘'을 다시 계산한다(다음 간조·주간 간조 등급·서해 7물때식).
#   · 서해 7물때식은 바다타임 대조 규칙(음력 24·9=무시, 25·10=1물 … 7·22=13물, 8·23=조금)으로
#     계산한다. tide-202612.json 의 mool8(8물때식)·mool7(매 이름)은 서해 7물때식 표기가 아니므로 쓰지 않는다.
#   · 오늘·이번 주 영종 마감: events.json 을 브라우저에서 오늘 기준으로 다시 줄 세운다.
#   · 10초 보드 아래 한 줄 행동 버튼(.yj10-act)은 내부 도구만 — 승인 전 제휴 링크·광고 박스 없음.
#     수익 자리 설계: records/yeongjong-monetization-layout.md
# ---------------------------------------------------------------------------
YJ10_MOOL7_CYCLE = [
    "무시", "1물", "2물", "3물", "4물", "5물", "6물", "7물",
    "8물", "9물", "10물", "11물", "12물", "13물", "조금",
]
YJ10_GRADE_RULES = ((100, "넓게", "wide"), (200, "보통", "mid"), (300, "좁음", "low"))
YJ10_WEEKDAYS = "월화수목금토일"
YJ10_PHARMACY_SLUG = "2026-12-02-yeongjong-night-weekend-clinic-pharmacy"
YJ10_ICON_PLANE = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
    '<path d="M10.2 13.8 3 11.4l1.6-1.6 8.2.7 4.8-4.8a1.7 1.7 0 0 1 2.4 2.4l-4.8 4.8.7 8.2'
    '-1.6 1.6-2.4-7.2-3.2 3.2.2 2.6-1.2 1.2-1-3.4-3.4-1 1.2-1.2 2.6.2 1.9-2.2z"/></svg>'
)
YJ10_ICON_WAVE = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
    '<path d="M2.5 8.2c1.6-1.6 3.4-1.6 5 0s3.4 1.6 5 0 3.4-1.6 5 0 2.6 1.3 4 .6"/>'
    '<path d="M2.5 13.2c1.6-1.6 3.4-1.6 5 0s3.4 1.6 5 0 3.4-1.6 5 0 2.6 1.3 4 .6"/>'
    '<path d="M2.5 18.2c1.6-1.6 3.4-1.6 5 0s3.4 1.6 5 0 3.4-1.6 5 0 2.6 1.3 4 .6"/></svg>'
)
YJ10_ICON_CAL = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" aria-hidden="true" focusable="false">'
    '<rect x="3.2" y="5" width="17.6" height="15.5" rx="2.6"/>'
    '<path d="M3.2 9.8h17.6M8 3v4M16 3v4"/></svg>'
)


def yj10_mool7(lunar: str) -> str:
    """서해 7물때식(바다타임 기준): 음력 24·9일=무시, 25·10=1물 … 7·22=13물, 8·23=조금."""
    try:
        day = int(str(lunar).split(".")[1])
    except (IndexError, ValueError):
        return ""
    return YJ10_MOOL7_CYCLE[(day - 24) % 15]


def yj10_grade(cm: int | None) -> tuple[str, str]:
    """주간 간조(일출~일몰) 조위 기준 갯벌 노출 등급 — 물때 달력 v3 와 같은 기준."""
    if cm is None:
        return "주간 간조 없음", "none"
    for limit, label, code in YJ10_GRADE_RULES:
        if cm <= limit:
            return label, code
    return "거의 없음", "thin"


def _yj10_minutes(hhmm: str) -> int:
    try:
        h, m = str(hhmm).split(":")
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return -1


def load_yj10_data(min_date: str = "") -> dict:
    """10초 보드가 쓰는 압축 데이터(소무의도 간조 + events.json)를 빌드 때 만든다.

    min_date(오늘)보다 앞선 날과 만조는 싣지 않는다 — 보드는 '오늘 이후 다음 간조'만 본다.
    """
    tides: dict[str, dict] = {}
    tide_path = STATIC / "data" / "tide-202612.json"
    if tide_path.exists():
        raw = json.loads(tide_path.read_text(encoding="utf-8"))
        days = raw.get("stations", {}).get("somuido", {}).get("days", {})
        for iso, row in days.items():
            if min_date and iso < min_date:
                continue
            sunrise = _yj10_minutes(row.get("sunrise", ""))
            sunset = _yj10_minutes(row.get("sunset", ""))
            lows: list[list] = []
            daytime_low: int | None = None
            for t in row.get("tides", []):
                cm = t.get("cm")
                if t.get("type") != "저" or cm is None:
                    continue
                lows.append([t.get("time", ""), cm])
                m = _yj10_minutes(t.get("time", ""))
                if sunrise >= 0 and sunset >= 0 and sunrise <= m <= sunset:
                    if daytime_low is None or cm < daytime_low:
                        daytime_low = cm
            grade, code = yj10_grade(daytime_low)
            tides[iso] = {
                "l": row.get("lunar", ""),
                "m": yj10_mool7(row.get("lunar", "")),
                "g": grade,
                "gc": code,
                "lo": lows,
            }
    events: list[dict] = []
    events_path = STATIC / "data" / "events.json"
    if events_path.exists():
        raw_events = json.loads(events_path.read_text(encoding="utf-8"))
        for e in raw_events.get("events", []):
            events.append({
                "t": e.get("title", ""),
                "s": e.get("start", ""),
                "e": e.get("end", ""),
                "k": e.get("kind", ""),
                "tl": e.get("time_label", ""),
                "l": e.get("link", ""),
                "o": len(events),
            })
    return {"tides": tides, "events": events}


def yj10_today_view(data: dict, today: str, now_hm: str) -> dict:
    """빌드 시점(오늘) 기준 10초 보드 값. 브라우저에서는 yj10-board.js 가 같은 규칙으로 다시 계산한다."""
    view: dict = {
        "tide": "물때 계산기에서 오늘 물때 확인",
        "grade": "",
        "gc": "none",
        "mool": "",
        "lunar": "",
        "events": [],
    }
    tide = data["tides"].get(today)
    if tide:
        view["grade"] = tide["g"]
        view["gc"] = tide["gc"]
        view["mool"] = f"서해 7물때 {tide['m']}" if tide["m"] else ""
        view["lunar"] = f"음력 {tide['l']}" if tide["l"] else ""
        nxt = None
        label = ""
        for t in tide["lo"]:
            if _yj10_minutes(t[0]) >= _yj10_minutes(now_hm):
                nxt = t
                break
        if nxt is None:
            try:
                tomorrow = (dt.date.fromisoformat(today) + dt.timedelta(days=1)).isoformat()
            except ValueError:
                tomorrow = ""
            tm = data["tides"].get(tomorrow)
            if tm and tm["lo"]:
                nxt = tm["lo"][0]
                label = "내일 "
        if nxt is not None:
            view["tide"] = f"다음 간조 {label}{nxt[0]} · {nxt[1]}cm"

    rows = []
    for e in data["events"]:
        if not e["e"] or e["e"] < today:
            continue
        ongoing = e["s"] <= today
        try:
            if ongoing:
                d = (dt.date.fromisoformat(e["e"]) - dt.date.fromisoformat(today)).days
            else:
                d = (dt.date.fromisoformat(e["s"]) - dt.date.fromisoformat(today)).days
        except ValueError:
            continue
        tier = (0 if ongoing else 1) if d <= 7 else (2 if ongoing else 3)
        rows.append((tier, d, e["o"], e, ongoing))
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    for _tier, d, _o, e, ongoing in rows[:2]:
        if d == 0:
            badge = "오늘 마감" if ongoing else "오늘 시작"
        else:
            badge = f"D-{d}"
        view["events"].append({
            "badge": badge,
            "today": d == 0,
            "title": e["t"],
            "small": "" if (ongoing and d == 0) else e["tl"],
            "link": e["l"],
        })
    return view


def _yj10_event_li(ev: dict) -> str:
    cls = " is-today" if ev.get("today") else ""
    link = ev.get("link") or ""
    if link:
        extra = ' target="_blank" rel="noopener"' if link.startswith("http") else ""
        title = f'<a href="{esc(link)}"{extra}>{esc(ev["title"])}</a>'
    else:
        title = f'<span class="yj10-evt">{esc(ev["title"])}</span>'
    small = f'<small>{esc(ev["small"])}</small>' if ev.get("small") else ""
    return f'<li><span class="yj10-dday{cls}">{esc(ev["badge"])}</span>{title}{small}</li>'


def yj10_board_html(rel: str = "") -> str:
    """홈 맨 위 「오늘의 영종 10초 보드」 HTML (한국어 홈 전용)."""
    now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=9)
    today = now.date()
    data = load_yj10_data(today.isoformat())
    view = yj10_today_view(data, today.isoformat(), now.strftime("%H:%M"))
    ev_html = "".join(_yj10_event_li(ev) for ev in view["events"]) or (
        '<li><span class="yj10-evt">이번 주 마감 일정은 없습니다</span></li>'
    )
    payload = json.dumps(
        {"tides": data["tides"], "events": data["events"]},
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("</", "<\\/")
    date_label = f"{today.year}년 {today.month}월 {today.day}일 {YJ10_WEEKDAYS[today.weekday()]}요일"
    grade_hidden = "" if view["grade"] else " hidden"
    grade_text = ""
    if view["grade"]:
        grade_text = view["grade"] if view["grade"] == "주간 간조 없음" else f"갯벌 {view['grade']}"
    pharmacy = f"{rel}posts/{YJ10_PHARMACY_SLUG}.html"
    arex = f"{rel}posts/2026-12-05-incheon-airport-t2-arex-timetable-guide.html"
    return f"""  <section class="yj10" aria-labelledby="yj10-title" data-yj10>
    <div class="wrap">
      <div class="yj10-card">
        <div class="yj10-head">
          <p class="yj10-title" id="yj10-title"><span class="yj10-dot" aria-hidden="true"></span>오늘의 영종 10초 보드</p>
          <p class="yj10-date" data-today>{esc(date_label)}</p>
        </div>
        <div class="yj10-grid">
          <a class="yj10-cell yj10-cell-air" href="{rel}airport-live.html">
            <span class="yj10-ico" aria-hidden="true">{YJ10_ICON_PLANE}</span>
            <span class="yj10-txt">
              <span class="yj10-k">인천공항 지금</span>
              <span class="yj10-v">출국장 대기·주차장 혼잡도</span>
              <span class="yj10-meta">온라인 체크인·운영 정보까지 한곳에서</span>
            </span>
            <span class="yj10-go" aria-hidden="true">→</span>
          </a>
          <a class="yj10-cell yj10-cell-tide" href="{rel}tide-calculator.html">
            <span class="yj10-ico" aria-hidden="true">{YJ10_ICON_WAVE}</span>
            <span class="yj10-txt">
              <span class="yj10-k">오늘 소무의도 물때·갯벌</span>
              <span class="yj10-v" data-yj10-tide>{esc(view["tide"])}</span>
              <span class="yj10-meta"><span class="yj10-grade" data-yj10-grade data-grade="{view["gc"]}"{grade_hidden}>{esc(grade_text)}</span> <span data-yj10-mool>{esc(view["mool"])}</span> <span data-yj10-lunar>{esc(view["lunar"])}</span></span>
            </span>
            <span class="yj10-go" aria-hidden="true">→</span>
          </a>
          <div class="yj10-cell yj10-cell-plan">
            <span class="yj10-ico" aria-hidden="true">{YJ10_ICON_CAL}</span>
            <div class="yj10-txt">
              <span class="yj10-k">오늘·이번 주 영종 마감</span>
              <ul class="yj10-ev" data-yj10-events>{ev_html}</ul>
              <span class="yj10-meta"><a href="{pharmacy}">영종 심야약국·야간진료 안내 →</a></span>
            </div>
            <a class="yj10-go" href="{rel}events.html" aria-label="영종 행사 달력 열기">→</a>
          </div>
        </div>
        <nav class="yj10-quick" aria-label="바로 가기">
          <a href="{rel}airport-live.html">실시간 공항</a>
          <a href="{rel}tide-calculator.html">물때 계산기</a>
          <a href="{rel}print.html">출력용 달력</a>
          <a href="{rel}events.html">행사 달력</a>
        </nav>
      </div>
      <!-- ===== 애드센스 슬롯(승인 후 · 10초 보드 아래 1자리) =====
           지금은 광고 코드를 넣지 않는다(빈 상자·안내 문구 노출 금지). 승인 후 이 주석 자리에
           <ins class="adsbygoogle" style="display:block" data-ad-client="ca-pub-2269115436552694"
                data-ad-slot="승인받은 슬롯ID" data-ad-format="auto" data-full-width-responsive="true"></ins>
           <script>(adsbygoogle = window.adsbygoogle || []).push({{}});</script>
           한 개만 붙여넣는다. 기준: records/yeongjong-monetization-layout.md
      ===== /애드센스 슬롯 ===== -->
      <div class="yj10-act" aria-label="공항 가는 날 한 줄 준비">
        <p class="yj10-act-lead">공항 가는 날 1분 준비</p>
        <a href="{rel}parking-calculator.html">주차요금 계산</a>
        <a href="{rel}duty-free-calculator.html">면세한도 계산</a>
        <a href="{arex}">T2 공항철도 시간표</a>
      </div>
      <script type="application/json" id="yj10-data">{payload}</script>
      <script src="{rel}static/js/yj10-board.js?v=1" defer></script>
    </div>
  </section>
"""


def portal_home_body(posts: list[dict], rel: str, root: str, lang: str = "ko") -> str:
    # 홈 목록에는 색인에서 빼 둔 글(NOINDEX_POST_SLUGS)과 통합한 글(REDIRECT_POSTS)을 싣지 않는다.
    #   글 페이지·영문 짝·개별 URL 은 그대로 만들어 두므로 주소로 직접 들어가면 열린다.
    posts = [p for p in posts if post_listed(p)]
    latest = posts[:8]
    shown = {p["slug"] for p in latest}
    if lang == "ko":
        sec_title = "새로 올라온 글"
        sec_sub = f"최근 {len(latest)}편 · 매일 아침 새 글을 올립니다"
        hero_title = "영종도 생활정보, 여기서 해결하세요"
        hero_sub = "인천공항 · 교통 · 지원금 · 물때 · 지역 소식"
    else:
        sec_title = "Just published"
        sec_sub = f"The latest {len(latest)} guides · new posts every morning"
        hero_title = "Yeongjong Island life, sorted in one place"
        hero_sub = "Incheon Airport · Transit · Benefits · Tides · Local news"
    cards = "\n".join(home_card_html(p, rel, root, lang) for p in latest)
    order = [CAT_BY_SLUG[slug] for slug in PORTAL_ORDER if slug in NAV_CATEGORY_SLUGS]
    # 위 최신 글과 사진이 겹치지 않게, 앞에서 쓴 글은 다음 띠에서 빼고 고른다.
    used = set(shown)
    band_blocks = []
    # 글 수가 적은 영문판은 위 격자와 겹치므로 분야 띠를 두지 않는다.
    for cat in (order if (lang == "ko" or len(posts) > 12) else []):
        # 홈 카테고리 띠에는 그 카테고리를 가진 글을 넣고, 카드의 카테고리 표시·색도
        #   그 섹션 기준(catband_html → home_card_html cat=)으로 그린다. 글의 categories 에
        #   두 분야가 들어 있으면 두 띠에 각각 나도, 카드에 적히는 배지는 그 띠의 분야다.
        in_cat = [p for p in posts if cat["name"] in p["categories"]]
        fresh = [p for p in in_cat if p["slug"] not in used][:3]
        if not fresh:
            # 위 격자에 이미 다 나온 분야, 또는 영문판처럼 글이 없는 분야는 띠를 만들지 않는다.
            continue
        used.update(p["slug"] for p in fresh)
        band_blocks.append(catband_html(cat, fresh, len(in_cat), rel, root, lang))
    bands = "\n".join(band_blocks)
    # 영문판처럼 넣을 글이 없으면 빈 줄도 남기지 않는다.
    guides = home_top_guides_html(posts, rel, lang)
    guides_part = guides + "\n" if guides else ""
    board = yj10_board_html(rel) if lang == "ko" else ""
    return f"""{board}  <div class="search-zone">
    <div class="wrap">
      <div class="home-hero">
        <h1 class="home-title">{esc(hero_title)}</h1>
        <p class="home-sub">{esc(hero_sub)}</p>
      </div>
{home_search_pill_html(rel, lang)}
{tab_nav_html(rel, lang)}
    </div>
  </div>
  <div class="wrap">
{tool_cards_html(posts, rel, root, lang)}
    <section class="sec sec-latest">
      <div class="sec-head">
        <h2>{sec_title}<span class="sub">{sec_sub}</span></h2>
      </div>
      <div class="grid grid-4">
{cards}
      </div>
    </section>
{deadline_banner_html(posts, rel, lang)}
{guides_part}{bands}
{tiles_html(posts, rel, root, lang)}
  </div>"""


def build_index(posts: list[dict]) -> str:
    body = portal_home_body(posts, "", "", "ko")
    return page_shell(
        path="index.html",
        title=f"{CONFIG['name']} — {CONFIG['tagline']}",
        description=CONFIG["description"],
        body=body,
        jsonld=site_jsonld("ko"),
        active="home",
        ko_path="index.html",
        en_path="en/index.html",
    )


def category_hub_html(selected: list[dict], rel: str, cat: dict, lang: str = "ko") -> str:
    if len(selected) < 2 or len(selected) < CATEGORY_HUB_MIN_POSTS.get(cat["slug"], 0):
        return ""
    by_slug = {p["slug"]: p for p in selected}
    fixed = [by_slug[slug] for slug in CATEGORY_PICKS.get(cat["slug"], []) if slug in by_slug]
    picks = (fixed + [p for p in selected if p not in fixed])[:3]
    title = "먼저 읽을 3편" if lang == "ko" else "Start with these"
    items = "".join(
        f'<li><a href="{rel}posts/{p["slug"]}.html">{esc(p["title"])}</a>'
        f'<span>{esc(p["summary"])}</span></li>'
        for p in picks
    )
    return f"""      <section class="hub-picks">
        <h2 class="side-title">{title}</h2>
        <ol>{items}</ol>
      </section>"""


def build_category(cat: dict, posts: list[dict]) -> str:
    rel = "../"
    selected = [p for p in posts if cat["name"] in p["categories"] and post_listed(p)]
    cards = "\n".join(post_card(p, rel) for p in selected)
    if not cards:
        cards = '<p class="empty">아직 이 카테고리에 글이 없습니다.</p>'
    dated = [p for p in selected if p.get("apply_end")]
    meta_extra = f" · 마감·일정이 있는 글 {len(dated)}편" if dated else ""
    body = f"""  <div class="wrap">
{tab_nav_html(rel, "ko", cat['slug'])}
    <header class="page-head">
      <p class="eyebrow">카테고리</p>
      <h1>{esc(cat['name'])}</h1>
      <p>{esc(cat['desc'])}</p>
      <p class="page-head-meta">글 {len(selected)}편{meta_extra}</p>
    </header>
{category_hub_html(selected, rel, cat)}
    <div class="card-list">
{cards}
    </div>
  </div>"""
    return page_shell(
        path=f"category/{cat['slug']}.html",
        title=f"{cat['name']} — {CONFIG['name']}",
        description=cat["desc"],
        body=body,
        jsonld=collection_jsonld(cat, posts, "ko"),
        active=cat["slug"],
        og_image=absolute_asset(category_og_path(cat, "ko")),
        robots=NOINDEX_ROBOTS if listing_noindex(f"category/{cat['slug']}.html", bool(selected)) else "",
        ko_path=f"category/{cat['slug']}.html",
        en_path=f"en/category/{cat['slug']}.html",
    )


def related_posts(post: dict, posts: list[dict], limit: int = 5) -> list[dict]:
    """태그 3점·카테고리 2점 가중 점수로 관련 글을 고른다. 점수가 같으면 최신 글.

    목록에 싣지 않는 글(noindex·통합 리다이렉트)은 관련 글에도 넣지 않는다.
    """
    scored: list[tuple[int, str, dict]] = []
    for other in posts:
        if other["slug"] == post["slug"] or not post_listed(other):
            continue
        tag_hits = len(set(other["tags"]) & set(post["tags"]))
        cat_hits = len(set(other["categories"]) & set(post["categories"]))
        score = 3 * tag_hits + 2 * cat_hits
        scored.append((score, other["date"], other))
    scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
    picked = [row[2] for row in scored if row[0] > 0][:limit]
    if len(picked) < limit:
        rest = [row[2] for row in scored if row[2] not in picked]
        picked += rest[: limit - len(picked)]
    return picked


# 본문의 출처 절(보이는 제목 또는 출처를 담은 접기 박스) 위치.
SOURCES_ANCHOR_RE = re.compile(
    r'<h2 id="sec-\d+">(?=[^<]*(?:출처|Sources))'
    r'|<details class="fold"[^>]*>\s*<summary[^>]*>(?=[^<]*(?:출처|Sources))'
)


def insert_before_sources(body_html: str, block: str) -> str:
    """FAQ 처럼 본문 내용 뒤·출처 앞에 끼워 넣을 때 쓴다."""
    match = SOURCES_ANCHOR_RE.search(body_html)
    if match:
        return body_html[: match.start()] + block + "\n" + body_html[match.start() :]
    return body_html + "\n" + block


def build_post_redirect(
    post: dict, target_slug: str, posts: list[dict], lang: str = "ko"
) -> str:
    """다른 글로 통합한 글의 안내 페이지.

    GitHub Pages 는 서버 301 을 못 쓰므로 canonical·meta refresh 로 대표 글을 가리킨다.
    noindex 는 넣지 않고(엑셀 적용 규칙), 사이트맵·피드·목록·검색 색인에서는 빠진다.
    """
    path = post["path"]
    rel = lang_rel(path, lang)
    target = next((p for p in posts if p["slug"] == target_slug), None)
    target_path = ("en/" if lang == "en" else "") + f"posts/{target_slug}.html"
    target_url = url_for(target_path)
    target_href = link_between(path, target_path)
    target_title = target["title"] if target else target_slug
    if lang == "ko":
        site = CONFIG["name"]
        eyebrow = "통합 안내"
        heading = "이 글이 다른 글로 합쳐졌습니다"
        lead = f"이 글의 내용은 대표 글인 ‘{target_title}’에 합쳐 정리했습니다. 잠시 뒤 그 글로 이동합니다."
        note = "자동으로 이동하지 않으면 아래 링크를 눌러 주세요."
        button = "대표 글 보기"
    else:
        site = CONFIG["name_en"]
        eyebrow = "Merged article"
        heading = "This article has been merged into another guide"
        lead = f"The content of this article now lives in ‘{target_title}’. You will be taken there in a moment."
        note = "If you are not redirected automatically, use the link below."
        button = "Open the guide"
    body = f"""  <div class="wrap page-wrap">
    <header class="page-head">
      <p class="eyebrow">{eyebrow}</p>
      <h1>{esc(heading)}</h1>
      <p class="page-head-meta">{esc(post["title"])}</p>
    </header>
    <div class="prose">
      <p>{esc(lead)}</p>
      <p>{esc(note)}</p>
      <p><a class="button" href="{esc(target_href)}">{esc(button)}</a></p>
    </div>
  </div>"""
    return page_shell(
        path=path,
        title=f"{heading} — {site}",
        description=lead,
        body=body,
        jsonld=web_page_jsonld(heading, lead, path, "WebPage", lang),
        og_image=post_og_image(post, lang),
        lang=lang,
        canonical_url=target_url,
        head_extra=f'  <meta http-equiv="refresh" content="0; url={esc(target_url)}">',
        ko_path=path if lang == "ko" else None,
        en_path=path if lang == "en" else None,
    )


def build_post(post: dict, posts: list[dict], en_slugs: frozenset[str] = frozenset()) -> str:
    target_slug = post_redirect_target(post)
    if target_slug:
        return build_post_redirect(post, target_slug, posts, "ko")
    rel = "../"
    related = related_posts(post, posts, 4)
    related_html = "".join(
        f'<li><a href="{rel}posts/{p["slug"]}.html">{esc(p["title"])}</a>'
        f'<span>{fmt_date(p["date"])} · {esc(category_name(CAT_BY_NAME[p["categories"][0]], "ko"))}</span></li>'
        for p in related
    )
    # 이전·다음 글은 목록에 싣는 글끼리만 잇는다(noindex·통합 글은 건너뜀).
    ordered = [p for p in posts if post_listed(p) or p["slug"] == post["slug"]]
    index = ordered.index(post)
    newer = ordered[index - 1] if index > 0 else None
    older = ordered[index + 1] if index + 1 < len(ordered) else None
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
    if post.get("faqs"):
        body_html = insert_before_sources(body_html, faq_html(post, "ko"))
    if SOURCES_ANCHOR_RE.search(body_html):
        body_html = re.sub(
            SOURCES_ANCHOR_RE,
            lambda m: AD_BOTTOM + "\n" + m.group(0),
            body_html,
            count=1,
        )
    else:
        body_html += "\n" + AD_BOTTOM
    body_html = add_table_labels(body_html)
    published, modified = post_times(post)
    body = f"""{post_hero_html(post, rel, "ko")}
  <div class="wrap">
    <div class="post-layout">
      <article class="post">
{event_ended_html(post, "ko")}
{keyfacts_html(post, "ko")}
{fact_card_html(post, "ko")}
{jump_chips_html(post["toc"], "ko")}{toc_mobile_html(post["toc"], "ko")}
{AD_TOP}
        <div class="post-body">
{body_html}
        </div>
        <div class="post-foot">
          <p class="post-foot-note">이 글은 {fmt_date(post['updated'])} 기준으로 공개된 자료를 확인해 정리했습니다. 일정·영업시간은 사정으로 바뀔 수 있으니 방문 전에 확인하세요.</p>
          <div class="post-tags">{''.join(f'<span class="tag">#{esc(t)}</span>' for t in post['tags'])}</div>
        </div>
        <aside class="related">
          <h2 class="side-title">함께 읽으면 좋은 글</h2>
          <ul>{related_html}</ul>
        </aside>
        <nav class="prev-next" aria-label="이전·다음 글">{''.join(prev_next)}</nav>
      </article>
      <aside class="post-rail">
{toc_html(post["toc"], "ko")}
{rail_cta_html(rel, "ko")}
      </aside>
    </div>
  </div>"""
    return page_shell(
        path=f"posts/{post['slug']}.html",
        title=title_tag(post, CONFIG['name']),
        description=post["summary"],
        body=body,
        jsonld=article_jsonld(post),
        active=CAT_BY_NAME[post["categories"][0]]["slug"],
        og_type="article",
        og_image=post_og_image(post, "ko"),
        article_times=(published, modified),
        robots=NOINDEX_ROBOTS if post_noindex(post) else "",
        ko_path=f"posts/{post['slug']}.html",
        en_path=f"en/posts/{post['slug']}.html" if post["slug"] in en_slugs else None,
    )


def contact_channel_blocks(html_body: str, lang: str = "ko") -> str:
    """문의 페이지의 [[CONTACT_EMAIL]] / [[CONTACT_CHANNELS]] 자리를 실제 안내로 바꾼다."""
    email = str(CONFIG.get("contact_email", "")).strip()
    if email:
        email_html = (
            f'<p><a class="button" href="mailto:{esc(email)}">{esc(email)}</a></p>'
        )
    elif lang == "ko":
        email_html = (
            '<p class="contact-note">공개용 이메일 주소를 준비하고 있습니다. 준비되는 대로 이 자리에 안내합니다.</p>'
        )
    else:
        email_html = (
            '<p class="contact-note">A public email address is being prepared. It will be listed here as soon as it is ready.</p>'
        )
    cards = "".join(
        f'<a class="contact-card" href="{esc(ch["url"])}" rel="noopener">'
        f'<strong>{esc(ch["label_en"] if lang == "en" and ch.get("label_en") else ch["label"])}</strong>'
        f'<span>{esc(ch["url"])}</span></a>'
        for ch in CONFIG.get("contact_channels", [])
    )
    channels_html = f'<div class="contact-grid">{cards}</div>' if cards else ""
    html_body = html_body.replace("<p>[[CONTACT_EMAIL]]</p>", email_html)
    html_body = html_body.replace("<p>[[CONTACT_CHANNELS]]</p>", channels_html)
    return html_body


def build_page(
    page: dict, path: str, description: str | None = None, en_slugs: frozenset[str] = frozenset()
) -> str:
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
        ko_path=path,
        en_path=f"en/{path}" if page["slug"] in en_slugs else None,
    )


def build_404() -> str:
    rel = ""
    cat_links = "\n".join(
        f'        <li><a href="category/{c["slug"]}.html">{esc(c["name"])}</a></li>'
        for c in CATEGORIES
    )
    body = f"""  <div class="wrap page-wrap">
    <header class="page-head">
      <p class="eyebrow">404</p>
      <h1>찾는 쪽이 없습니다</h1>
      <p>주소가 바뀌었거나 글이 내려갔을 수 있습니다. 아래에서 다시 찾아보세요.</p>
    </header>
    <div class="prose">
      <p><a class="button" href="index.html">홈으로</a></p>
      <ul>
{cat_links}
      </ul>
    </div>
  </div>"""
    return page_shell(
        path="404.html",
        title=f"찾는 쪽이 없습니다 — {CONFIG['name']}",
        description="요청한 페이지를 찾을 수 없습니다.",
        body=body,
        jsonld=web_page_jsonld("404", "요청한 페이지를 찾을 수 없습니다.", "404.html"),
        ko_path="404.html",
    )


# ---------------------------------------------------------------------------
# 영문판 페이지 생성
# ---------------------------------------------------------------------------
def build_index_en(posts: list[dict]) -> str:
    path = "en/index.html"
    body = portal_home_body(posts, "", "../", "en")
    return page_shell(
        path=path,
        title=f"{CONFIG['name_en']} — {CONFIG['tagline_en']}",
        description=CONFIG["description_en"],
        body=body,
        jsonld=site_jsonld("en"),
        active="home",
        lang="en",
        ko_path="index.html",
        en_path=path,
    )


def build_category_en(cat: dict, posts: list[dict]) -> str:
    path = f"en/category/{cat['slug']}.html"
    rel = "../"
    selected = [p for p in posts if cat["name"] in p["categories"] and post_listed(p)]
    cards = "\n".join(post_card(p, rel, "en", root="../../") for p in selected)
    if not cards:
        cards = '<p class="empty">No articles in this category yet. The Korean edition has more.</p>'
    dated = [p for p in selected if p.get("apply_end")]
    meta_extra = f" · {len(dated)} with a deadline" if dated else ""
    body = f"""  <div class="wrap">
{tab_nav_html(rel, "en", cat['slug'])}
    <header class="page-head">
      <p class="eyebrow">Category</p>
      <h1>{esc(cat['name_en'])}</h1>
      <p>{esc(cat['desc_en'])}</p>
      <p class="page-head-meta">{len(selected)} article{'s' if len(selected) != 1 else ''}{meta_extra}</p>
    </header>
{category_hub_html(selected, rel, cat, "en")}
    <div class="card-list">
{cards}
    </div>
  </div>"""
    return page_shell(
        path=path,
        title=f"{cat['name_en']} — {CONFIG['name_en']}",
        description=cat["desc_en"],
        body=body,
        jsonld=collection_jsonld(cat, posts, "en"),
        active=cat["slug"],
        og_image=absolute_asset(category_og_path(cat, "en")),
        robots=NOINDEX_ROBOTS if listing_noindex(path, bool(selected)) else "",
        lang="en",
        ko_path=f"category/{cat['slug']}.html",
        en_path=path,
    )


def build_post_en(post: dict, posts: list[dict], ko_slugs: frozenset[str]) -> str:
    target_slug = post_redirect_target(post)
    if target_slug:
        return build_post_redirect(post, target_slug, posts, "en")
    path = post["path"]
    rel = lang_rel(path, "en")
    related = related_posts(post, posts, 4)
    related_html = "".join(
        f'<li><a href="{rel}posts/{p["slug"]}.html">{esc(p["title"])}</a>'
        f'<span>{fmt_date_en(p["date"])} · {esc(category_name(CAT_BY_NAME[p["categories"][0]], "en"))}</span></li>'
        for p in related
    )
    ordered = [p for p in posts if post_listed(p) or p["slug"] == post["slug"]]
    index = ordered.index(post)
    newer = ordered[index - 1] if index > 0 else None
    older = ordered[index + 1] if index + 1 < len(ordered) else None
    prev_next = []
    if newer:
        prev_next.append(
            f'<a class="pn-prev" href="{rel}posts/{newer["slug"]}.html"><span>Newer guide</span>{esc(newer["title"])}</a>'
        )
    if older:
        prev_next.append(
            f'<a class="pn-next" href="{rel}posts/{older["slug"]}.html"><span>Older guide</span>{esc(older["title"])}</a>'
        )
    body_html = post["html"]
    if post.get("faqs"):
        body_html = insert_before_sources(body_html, faq_html(post, "en"))
    if re.search(r'<h2 id="sec-\d+">(?=[^<]*(?:출처|Sources))', body_html):
        body_html = re.sub(
            r'<h2 id="sec-\d+">(?=[^<]*(?:출처|Sources))',
            lambda m: AD_BOTTOM + "\n" + m.group(0),
            body_html,
            count=1,
        )
    else:
        body_html += "\n" + AD_BOTTOM
    body_html = add_table_labels(body_html)
    published, modified = post_times(post)
    body = f"""{post_hero_html(post, rel, "en")}
  <div class="wrap">
    <div class="post-layout">
      <article class="post">
{event_ended_html(post, "en")}
{keyfacts_html(post, "en")}
{fact_card_html(post, "en")}
{jump_chips_html(post["toc"], "en")}{toc_mobile_html(post["toc"], "en")}
{AD_TOP}
        <div class="post-body">
{body_html}
        </div>
        <div class="post-foot">
          <p class="post-foot-note">This guide reflects public notices and reports available on {fmt_date_en(post['updated'])}. Schedules, prices and opening hours are set by the organisations named here and can change, so confirm before you travel or set out.</p>
          <div class="post-tags">{''.join(f'<span class="tag">#{esc(t)}</span>' for t in post['tags'])}</div>
        </div>
        <aside class="related">
          <h2 class="side-title">Read next</h2>
          <ul>{related_html}</ul>
        </aside>
        <nav class="prev-next" aria-label="More guides">{''.join(prev_next)}</nav>
      </article>
      <aside class="post-rail">
{toc_html(post["toc"], "en")}
{rail_cta_html(rel, "en", "../../")}
      </aside>
    </div>
  </div>"""
    return page_shell(
        path=path,
        title=title_tag(post, CONFIG['name_en']),
        description=post["summary"],
        body=body,
        jsonld=article_jsonld(post),
        active=CAT_BY_NAME[post["categories"][0]]["slug"],
        og_type="article",
        og_image=post_og_image(post, "en"),
        article_times=(published, modified),
        robots=NOINDEX_ROBOTS if post_noindex(post) else "",
        lang="en",
        ko_path=f"posts/{post['slug']}.html" if post["slug"] in ko_slugs else None,
        en_path=path,
    )


def build_page_en(page: dict, path: str, ko_slugs: frozenset[str]) -> str:
    rel = lang_rel(path, "en")
    page_html = contact_channel_blocks(page["html"], "en")
    updated = str(page["updated"])
    page_updated = (
        "Last updated " + fmt_date_en(updated)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", updated)
        else esc(updated)
    )
    body = f"""  <div class="wrap page-wrap">
    <header class="page-head">
      <p class="eyebrow">{esc(CONFIG['name_en'])}</p>
      <h1>{esc(page['title'])}</h1>
      <p class="page-head-meta">{page_updated}</p>
    </header>
    <div class="prose">
{page_html}
    </div>
  </div>"""
    return page_shell(
        path=path,
        title=f"{page['title']} — {CONFIG['name_en']}",
        description=page["description"],
        body=body,
        jsonld=web_page_jsonld(page["title"], page["description"], path, "WebPage", "en"),
        active="about" if page["slug"] == "about" else "",
        lang="en",
        ko_path=f"{page['slug']}.html" if page["slug"] in ko_slugs else None,
        en_path=path,
    )


# ---------------------------------------------------------------------------
# SEO 파일
# ---------------------------------------------------------------------------
def deadline_item(post: dict, rel: str, lang: str = "ko") -> str:
    cat = CAT_BY_NAME[post["categories"][0]]
    date_text = ""
    if post.get("apply_start"):
        if lang == "ko":
            date_text = f"{fmt_date_short(post['apply_start'])} ~ {fmt_date_short(post['apply_end'])}"
        else:
            date_text = f"{fmt_date_en_short(post['apply_start'])} – {fmt_date_en_short(post['apply_end'])}"
    elif lang == "ko":
        date_text = f"~ {fmt_date_short(post['apply_end'])}"
    else:
        date_text = f"until {fmt_date_en_short(post['apply_end'])}"
    return f"""        <li class="deadline-item" data-days>
          <div class="deadline-when">{dday_badge(post['apply_end'], deadline_label(post, lang), lang)}<span class="deadline-dates">{esc(date_text)}</span></div>
          <div class="deadline-body">
            <h3><a href="{rel}posts/{post['slug']}.html">{esc(post['title'])}</a></h3>
            <p>{esc(post['summary'])}</p>
            <span class="deadline-meta">{esc(category_name(cat, lang))} · {esc(deadline_label(post, lang))}</span>
          </div>
        </li>"""


def build_deadline(posts: list[dict], lang: str = "ko") -> str:
    rel = "" if lang == "ko" else "../"
    dated = sorted(
        [p for p in posts if p.get("apply_end") and post_listed(p)],
        key=lambda p: (p["apply_end"], p["date"]),
    )
    items = "\n".join(deadline_item(p, rel, lang) for p in dated)
    if not items:
        items = '<li class="empty">마감일이 있는 글이 아직 없습니다.</li>' if lang == "ko" else '<li class="empty">No deadlines listed yet.</li>'
    if lang == "ko":
        title = "영종·인천 신청 마감과 행사 일정 모아보기"
        desc = "영종구·인천의 신청 마감, 행사 종료일을 날짜 순으로 모았습니다. D-day는 오늘 날짜를 기준으로 브라우저에서 계산합니다."
        eyebrow, count_label, note = "마감·일정", "건", (
            "지난 일정은 '마감'으로 표시됩니다. 마감일과 운영 기간은 기관 사정으로 달라질 수 있으니 "
            "신청·방문 전에 해당 기관 안내를 다시 확인하세요."
        )
        empty_hint = "신청 기간이나 행사 기간이 있는 글에 마감일을 붙이면 이 페이지에 자동으로 모입니다."
    else:
        title = "Deadlines and event dates in Yeongjong and Incheon"
        desc = "Application deadlines and event closing dates, in date order. The D-day badge is calculated in your browser from today's date."
        eyebrow, count_label, note = "Deadlines", (" entry" if len(dated) == 1 else " entries"), (
            "Past dates are marked Closed. Deadlines and opening periods are set by the organisations "
            "named in each article and can change, so confirm before you apply or set out."
        )
        empty_hint = "Articles with an application or event period appear here automatically."
    body = f"""  <div class="wrap">
{today_strip_html(rel, posts, lang)}
    <header class="page-head">
      <p class="eyebrow">{eyebrow}</p>
      <h1>{esc(title)}</h1>
      <p>{esc(desc)}</p>
      <p class="page-head-meta">{len(dated)}{count_label}</p>
    </header>
    <ul class="deadline-list">
{items}
    </ul>
    <p class="deadline-note">{esc(note)}</p>
    <p class="deadline-note">{esc(empty_hint)}</p>
  </div>"""
    return page_shell(
        path="deadline.html" if lang == "ko" else "en/deadline.html",
        title=f"{title} — {CONFIG['name'] if lang == 'ko' else CONFIG['name_en']}",
        description=desc,
        body=body,
        jsonld=web_page_jsonld(title, desc, "deadline.html" if lang == "ko" else "en/deadline.html", "CollectionPage", lang),
        active="deadline",
        og_image=absolute_asset(default_og_path(lang)),
        robots=(
            NOINDEX_ROBOTS
            if listing_noindex("deadline.html" if lang == "ko" else "en/deadline.html", bool(dated))
            else ""
        ),
        lang=lang,
        ko_path="deadline.html",
        en_path="en/deadline.html",
    )


# ---------------------------------------------------------------------------
# 영종구 이번 달 신청·행사 마감 (events.html)
# ---------------------------------------------------------------------------
EVENTS_JSON = STATIC / "data" / "events.json"
EVENT_KINDS = {
    "apply": "신청·접수",
    "deadline": "마감·기한",
    "event": "행사·운영",
    "notice": "일정·안내",
    "policy": "제도·시행",
}
EVENT_JS = r"""
(function () {
  var root = document.getElementById('events-app');
  if (!root) { return; }
  function todayKST() {
    return new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Seoul' });
  }
  function parse(iso) { return new Date(iso + 'T00:00:00+09:00'); }
  function diff(a, b) { return Math.round((parse(a) - parse(b)) / 86400000); }
  var today = todayKST();
  var cards = Array.prototype.slice.call(root.querySelectorAll('.ev-card'));
  var list = root.querySelector('[data-ev-list]');
  var empty = root.querySelector('[data-ev-empty]');
  var filters = Array.prototype.slice.call(root.querySelectorAll('[data-ev-filter]'));
  var active = 'all';
  function stateOf(card) {
    if (diff(card.dataset.end, today) < 0) { return 'ended'; }
    if (diff(card.dataset.start, today) > 0) { return 'upcoming'; }
    return 'ongoing';
  }
  function isClosingKind(card) { return card.dataset.kind === 'apply' || card.dataset.kind === 'deadline'; }
  function badgeText(card, state) {
    if (state === 'ended') { return '종료'; }
    if (state === 'ongoing') {
      var left = diff(card.dataset.end, today);
      if (left === 0) { return isClosingKind(card) ? '오늘 마감' : '오늘까지'; }
      return 'D-' + left;
    }
    var until = diff(card.dataset.start, today);
    return until === 1 ? '내일 시작' : 'D-' + until;
  }
  var counts = { all: cards.length, ongoing: 0, closing: 0, upcoming: 0, closingSoon: 0 };
  cards.forEach(function (card) {
    var state = stateOf(card);
    card.dataset.state = state;
    var badge = card.querySelector('[data-ev-badge]');
    if (badge) { badge.textContent = badgeText(card, state); }
    card.classList.remove('is-ended', 'is-ongoing', 'is-upcoming');
    card.classList.add('is-' + state);
    if (state === 'ongoing') { counts.ongoing += 1; }
    if (state === 'upcoming') { counts.upcoming += 1; }
    if (isClosingKind(card) && state !== 'ended') {
      counts.closing += 1;
      var left = diff(card.dataset.end, today);
      if (left >= 0 && left <= 7) { counts.closingSoon += 1; }
    }
  });
  var rank = { ongoing: 0, upcoming: 1, ended: 2 };
  cards.sort(function (a, b) {
    var ra = rank[a.dataset.state], rb = rank[b.dataset.state];
    if (ra !== rb) { return ra - rb; }
    if (a.dataset.state === 'ended') { return a.dataset.end < b.dataset.end ? 1 : -1; }
    if (a.dataset.state === 'upcoming') {
      if (a.dataset.start !== b.dataset.start) { return a.dataset.start < b.dataset.start ? -1 : 1; }
      return a.dataset.end < b.dataset.end ? -1 : 1;
    }
    if (a.dataset.end !== b.dataset.end) { return a.dataset.end < b.dataset.end ? -1 : 1; }
    return a.dataset.start < b.dataset.start ? -1 : 1;
  });
  if (list) { cards.forEach(function (card) { list.appendChild(card); }); }
  function setCount(name, value) {
    root.querySelectorAll('[data-ev-count="' + name + '"]').forEach(function (el) { el.textContent = String(value); });
  }
  setCount('ongoing', counts.ongoing);
  setCount('closingSoon', counts.closingSoon);
  setCount('upcoming', counts.upcoming);
  filters.forEach(function (btn) {
    var n = btn.querySelector('[data-ev-count-f]');
    if (n) { n.textContent = String(counts[btn.dataset.evFilter] || 0); }
  });
  function matches(card, filter) {
    var state = card.dataset.state;
    if (filter === 'all') { return true; }
    if (filter === 'ongoing') { return state === 'ongoing'; }
    if (filter === 'upcoming') { return state === 'upcoming'; }
    if (filter === 'closing') { return isClosingKind(card) && state !== 'ended'; }
    return true;
  }
  function apply() {
    var shown = 0;
    cards.forEach(function (card) {
      if (matches(card, active)) { card.removeAttribute('hidden'); shown += 1; } else { card.setAttribute('hidden', ''); }
    });
    if (empty) { if (shown) { empty.setAttribute('hidden', ''); } else { empty.removeAttribute('hidden'); } }
    filters.forEach(function (btn) {
      var on = btn.dataset.evFilter === active;
      btn.classList.toggle('is-on', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  filters.forEach(function (btn) {
    btn.addEventListener('click', function () { active = btn.dataset.evFilter; apply(); });
  });
  apply();
})();
"""


def event_date_text(start: str, end: str) -> str:
    s = dt.date.fromisoformat(start)
    e = dt.date.fromisoformat(end)
    if s == e:
        return f"{s.year}.{s.month:02d}.{s.day:02d}"
    if s.year == e.year:
        return f"{s.year}.{s.month:02d}.{s.day:02d} ~ {e.month:02d}.{e.day:02d}"
    return f"{s.year}.{s.month:02d}.{s.day:02d} ~ {e.year}.{e.month:02d}.{e.day:02d}"


def load_events() -> list[dict]:
    if not EVENTS_JSON.exists():
        raise SystemExit("static/data/events.json 이 없습니다.")
    data = json.loads(EVENTS_JSON.read_text(encoding="utf-8"))
    events = data.get("events", [])
    for i, ev in enumerate(events):
        for field in ("id", "title", "kind", "start", "end", "note"):
            if not str(ev.get(field, "")).strip():
                raise SystemExit(f"events.json: {i + 1}번째 일정에 '{field}' 가 없습니다.")
        if ev["kind"] not in EVENT_KINDS:
            raise SystemExit(f"events.json: 알 수 없는 kind {ev['kind']!r} ({ev['id']})")
        for field in ("start", "end"):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(ev[field])):
                raise SystemExit(
                    f"events.json: {ev['id']} 의 {field} 는 YYYY-MM-DD 형식이어야 합니다"
                )
        if dt.date.fromisoformat(ev["start"]) > dt.date.fromisoformat(ev["end"]):
            raise SystemExit(f"events.json: {ev['id']} 의 start 가 end 보다 뒤입니다")
    return events


def build_events() -> str:
    events = load_events()
    today = today_kst()

    def state_of(ev: dict) -> str:
        s = dt.date.fromisoformat(ev["start"])
        e = dt.date.fromisoformat(ev["end"])
        if e < today:
            return "ended"
        if s > today:
            return "upcoming"
        return "ongoing"

    def is_closing_kind(ev: dict) -> bool:
        return ev["kind"] in ("apply", "deadline")

    counts = {"all": len(events), "ongoing": 0, "closing": 0, "closingSoon": 0, "upcoming": 0}
    for ev in events:
        st = state_of(ev)
        if st == "ongoing":
            counts["ongoing"] += 1
        if st == "upcoming":
            counts["upcoming"] += 1
        if is_closing_kind(ev) and st != "ended":
            counts["closing"] += 1
            left = (dt.date.fromisoformat(ev["end"]) - today).days
            if 0 <= left <= 7:
                counts["closingSoon"] += 1

    rank = {"ongoing": 0, "upcoming": 1, "ended": 2}

    def sort_key(ev: dict) -> tuple[int, int]:
        st = state_of(ev)
        target = ev["end"] if st in ("ongoing", "ended") else ev["start"]
        ordinal = dt.date.fromisoformat(target).toordinal()
        if st == "ended":
            ordinal = -ordinal
        return (rank[st], ordinal)

    def card_html(ev: dict) -> str:
        st = state_of(ev)
        href = str(ev.get("link", "")).strip()
        rel_attr = " rel=\"noopener\"" if href.startswith("http") else ""
        title_html = (
            f'<a href="{esc(href)}"{rel_attr}>{esc(ev["title"])}</a>'
            if href
            else esc(ev["title"])
        )
        link_label = str(ev.get("link_label", "")).strip()
        extra_link = (
            f'<a class="ev-link" href="{esc(href)}"{rel_attr}>{esc(link_label)} →</a>'
            if href and link_label
            else ""
        )
        meta_bits = []
        if ev.get("time_label"):
            meta_bits.append(esc(str(ev["time_label"])))
        if ev.get("place"):
            meta_bits.append(esc(str(ev["place"])))
        meta_html = (" · " + " · ".join(meta_bits)) if meta_bits else ""
        src = str(ev.get("source", "")).strip()
        src_html = f'<p class="ev-src">근거: {esc(src)}</p>' if src else ""
        return f'''        <article class="ev-card is-{st}" data-id="{esc(ev['id'])}" data-kind="{esc(ev['kind'])}" data-start="{esc(ev['start'])}" data-end="{esc(ev['end'])}" data-state="{st}">
          <div class="ev-top">
            <span class="ev-kind ev-kind-{esc(ev['kind'])}">{esc(EVENT_KINDS[ev['kind']])}</span>
            <span class="ev-badge" data-ev-badge>—</span>
          </div>
          <h3 class="ev-title">{title_html}</h3>
          <p class="ev-note">{esc(ev['note'])}</p>
          <p class="ev-meta"><span class="ev-date">{esc(event_date_text(ev['start'], ev['end']))}</span>{meta_html}</p>
          {src_html}{extra_link}
        </article>'''

    cards = "\n".join(card_html(ev) for ev in sorted(events, key=sort_key))
    title = "영종구 이번 달 신청·행사 마감"
    desc = (
        "영종구·인천의 행사, 신청·접수, 마감 기한을 한곳에 모았습니다. "
        "진행 중·신청 마감 임박·다가오는 일정을 오늘 날짜 기준 D-day로 확인하세요."
    )
    body = f'''  <div class="wrap events-wrap" id="events-app">
    <header class="page-head">
      <p class="eyebrow">행사·신청 마감</p>
      <h1>{esc(title)}</h1>
      <p>{esc(desc)}</p>
      <p class="page-head-meta">일정 {counts['all']}건 · 기준일 {fmt_date(today.isoformat())} · 남은 날짜는 오늘 날짜로 다시 계산됩니다</p>
    </header>
    <section class="ev-summary" aria-label="일정 요약">
      <div class="ev-stat"><span class="ev-stat-label">진행 중</span><strong data-ev-count="ongoing">{counts['ongoing']}</strong><span class="ev-stat-unit">건</span></div>
      <div class="ev-stat is-urgent"><span class="ev-stat-label">신청 마감 임박 (D-7)</span><strong data-ev-count="closingSoon">{counts['closingSoon']}</strong><span class="ev-stat-unit">건</span></div>
      <div class="ev-stat"><span class="ev-stat-label">다가오는 일정</span><strong data-ev-count="upcoming">{counts['upcoming']}</strong><span class="ev-stat-unit">건</span></div>
    </section>
    <div class="ev-filters" role="group" aria-label="일정 분류">
      <button class="ev-filter is-on" type="button" data-ev-filter="all" aria-pressed="true">전체 <b data-ev-count-f>{counts['all']}</b></button>
      <button class="ev-filter" type="button" data-ev-filter="ongoing" aria-pressed="false">진행 중 <b data-ev-count-f>{counts['ongoing']}</b></button>
      <button class="ev-filter" type="button" data-ev-filter="closing" aria-pressed="false">신청·마감 <b data-ev-count-f>{counts['closing']}</b></button>
      <button class="ev-filter" type="button" data-ev-filter="upcoming" aria-pressed="false">다가오는 일정 <b data-ev-count-f>{counts['upcoming']}</b></button>
    </div>
    <div class="ev-grid" data-ev-list>
{cards}
    </div>
    <p class="ev-empty" data-ev-empty hidden>해당하는 일정이 없습니다.</p>
    <p class="deadline-note">일정과 마감일은 기관 사정으로 달라질 수 있으니 신청·방문 전에 해당 기관의 공식 안내를 다시 확인하세요. 이 페이지의 일정은 영종인포 글이나 공식 공지에서 확인한 것만 싣습니다.</p>
    <script>{EVENT_JS}</script>
  </div>'''
    return page_shell(
        path="events.html",
        title=f"{title} — {CONFIG['name']}",
        description=desc,
        body=body,
        jsonld=web_page_jsonld(title, desc, "events.html", "CollectionPage"),
        active="events",
        og_image=absolute_asset(default_og_path("ko")),
        ko_path="events.html",
    )


# ---------------------------------------------------------------------------
# 무료 출력용 자료실 (print.html)
#   static/printables/ 의 A4 1장 PDF·미리보기 PNG 를 카드 3장으로 소개한다.
#   물때 달력을 새 달로 바꿀 때는 아래 PRINTABLES 첫 카드의 파일 이름·문구만
#   고치고 다시 빌드한다(자세한 절차: static/printables/README.md).
# ---------------------------------------------------------------------------
PRINTABLES = [
    {
        "id": "tide",
        "pdf": "2027-01-somuuido-tide-calendar-a4.pdf",
        "png": "2027-01-somuuido-tide-calendar-a4.png",
        "badge": "2027년 1월호 · 서해 7물때식 · 주간 간조 기준 · 2026-12-31 수정 · A4 1장",
        "title": "2027년 1월 소무의도·영종도 물때 달력",
        "desc": (
            "1월 1일부터 31일까지 하루도 빠짐없이 간조·만조 시각과 조위(cm), 서해 7물때식"
            "(무시·1물~13물·조금), 갯벌 노출 등급(넓게·보통·좁음·거의 없음·주간 간조 없음)을 "
            "A4 한 장에 담았습니다. 갯벌 등급은 일출~일몰 사이 주간 간조 기준이며, 월간 물때 "
            "흐름 그래프와 큰 글씨로 한눈에 들어옵니다. 이번 달 가장 낮은 간조인 1/24(일) "
            "12:17 −37cm와 밤·새벽 간조 중 가장 낮은 1/26(화) 01:31 39cm도 표시했습니다."
        ),
        "where": (
            "펜션·게스트하우스·민박·낚시·해루질 가게의 로비나 벽면. "
            "체크인하는 손님이 그 자리에서 내일 물때를 볼 수 있습니다."
        ),
        "alt": (
            "2027년 1월 소무의도·영종도 물때 달력 미리보기 — 월간 물때 흐름 그래프와 "
            "날짜별 간조·만조 시각, 조위, 물때, 갯벌 판정을 담은 A4 한 장"
        ),
    },
    {
        "id": "guide-ko",
        "pdf": "yeongjong-guide-ko-a4.pdf",
        "png": "yeongjong-guide-ko-a4.png",
        "badge": "국문 · 2026. 12 확인 · A4 1장",
        "title": "영종도 한 장 안내도 (국문)",
        "desc": (
            "야간·주말 병원(영종국제병원·영종이엠365의원)과 심야약국, 인천공항↔영종·서울 "
            "교통(공항철도 AREX·심야버스 4개 노선·택시), 영종도 가볼 곳 TOP 5, 긴급 연락처, "
            "Wi-Fi 메모 칸, QR 2개를 A4 한 장에 정리했습니다."
        ),
        "where": (
            "카페·식당·펜션·게스트하우스의 테이블, 안내대, 객실. "
            "Wi-Fi 이름·비밀번호 칸은 손글씨로 적거나 스티커를 붙여 쓰면 됩니다."
        ),
        "alt": (
            "영종도 한 장 안내도(국문) 미리보기 — 야간·주말 병원, 인천공항 교통, "
            "영종도 가볼 곳, 긴급 연락처, QR 2개"
        ),
    },
    {
        "id": "guide-en",
        "pdf": "yeongjong-guide-en-a4.pdf",
        "png": "yeongjong-guide-en-a4.png",
        "badge": "English · checked Dec 2026 · A4 1장",
        "title": "Yeongjong Island & Incheon Airport 1-Page Guide (English)",
        "desc": (
            "외국인 손님용 영문 한 장 안내도입니다. Night & Weekend Care, 인천공항↔영종·서울 "
            "교통, Top 5 on Yeongjong Island, 긴급 번호, Wi-Fi 메모 칸, "
            "QR 2개(공항 실시간 현황·영문판)를 담았습니다."
        ),
        "where": (
            "외국인 손님이 오는 게스트하우스·에어비앤비·카페. "
            "체크인 데스크나 객실에 두면 영어로 묻기 전에 대부분 해결됩니다."
        ),
        "alt": "Yeongjong Island & Incheon Airport 1-page guide preview (English)",
    },
]

PRINT_JS = r"""
  document.querySelectorAll('[data-copy-link]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var text = btn.getAttribute('data-copy-link');
      var done = function () {
        var old = btn.textContent;
        btn.textContent = '복사됨';
        setTimeout(function () { btn.textContent = old; }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () {});
      } else {
        var ta = document.createElement('textarea');
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand('copy'); done(); } catch (e) {}
        document.body.removeChild(ta);
      }
    });
  });
"""

DOWNLOAD_ICON = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
    '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 20h16"/></svg>'
)

PRINT_ICON = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
    '<path d="M6 9V3h12v6"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>'
    '<rect x="6" y="14" width="12" height="8"/></svg>'
)


def build_printables() -> str:
    pdir = STATIC / "printables"
    cards = []
    for item in PRINTABLES:
        pdf_path = pdir / item["pdf"]
        png_path = pdir / item["png"]
        if not pdf_path.is_file() or not png_path.is_file():
            raise SystemExit(
                f"static/printables: {item['pdf']} 또는 {item['png']} 파일이 없습니다."
            )
        kb = max(1, round(pdf_path.stat().st_size / 1024))
        dims = image_size(f"/static/printables/{item['png']}") or (1654, 2339)
        href = f"static/printables/{item['pdf']}"
        anchor = f"{BASE_URL}/print.html#{item['id']}"
        cards.append(
            f'''    <article class="pr-card" id="{esc(item['id'])}">
      <a class="pr-thumb" href="{esc(href)}" target="_blank" rel="noopener" aria-label="{esc(item['title'])} PDF 새 창에서 보기">
        <img src="static/printables/{esc(item['png'])}" alt="{esc(item['alt'])}" width="{dims[0]}" height="{dims[1]}" loading="lazy" decoding="async">
        <span class="pr-zoom">미리보기 · 눌러서 PDF 열기</span>
      </a>
      <div class="pr-body">
        <p class="pr-badge">{esc(item['badge'])} · PDF {kb}KB</p>
        <h2 class="pr-title">{esc(item['title'])}</h2>
        <p class="pr-desc">{esc(item['desc'])}</p>
        <p class="pr-where"><b>이런 곳에 두세요</b>{esc(item['where'])}</p>
        <div class="pr-actions">
          <a class="pr-dl" href="{esc(href)}" download="{esc(item['pdf'])}">{DOWNLOAD_ICON}PDF 내려받기</a>
          <button class="pr-copy" type="button" data-copy-link="{esc(anchor)}">링크 복사</button>
        </div>
        <p class="pr-link"><span class="pr-url">{esc(anchor.replace('https://', ''))}</span>이 주소를 손님에게 보내면 자료실의 최신 호가 열립니다.</p>
      </div>
    </article>'''
        )
    # 가게 이름·와이파이를 넣어 바로 만드는 A4 안내판 자동 생성기 (shop-sign.html)
    sign_png = "shop-sign-preview.png"
    if not (pdir / sign_png).is_file():
        raise SystemExit(f"static/printables: {sign_png} 파일이 없습니다.")
    sign_dims = image_size(f"/static/printables/{sign_png}") or (1436, 2086)
    sign_anchor = f"{BASE_URL}/shop-sign.html"
    cards.append(
        f'''    <article class="pr-card" id="shop-sign">
      <a class="pr-thumb" href="shop-sign.html" aria-label="우리 가게 영종도 안내판 만들기 — A4 QR 안내판 자동 생성기">
        <img src="static/printables/{esc(sign_png)}" alt="우리 가게 영종도 안내판 미리보기 — 가게 이름과 무료 와이파이·물때·야간 병원·인천공항 QR 4개가 든 A4 한 장" width="{sign_dims[0]}" height="{sign_dims[1]}" loading="lazy" decoding="async">
        <span class="pr-zoom">미리보기 · 눌러서 내 가게 안내판 만들기</span>
      </a>
      <div class="pr-body">
        <p class="pr-badge">A4 자동 생성기 · 무료 · 서버 전송 없음 · 2027-01-01 신설</p>
        <h2 class="pr-title">우리 가게 영종도 안내판 (A4 QR 자동 생성기)</h2>
        <p class="pr-desc">가게 이름과 와이파이 이름을 넣으면 <b>무료 Wi-Fi 자동 연결</b>, <b>오늘의 소무의도 물때·갯벌 안전</b>, <b>야간·주말 병원·약국</b>, <b>인천공항 버스·실시간 정보</b> QR 4개가 든 A4 안내판이 브라우저에서 바로 만들어집니다. 컬러/흑백·한·영 병기를 고르고 인쇄하거나 PDF로 저장하세요.</p>
        <p class="pr-where"><b>이런 곳에 두세요</b>카페·식당·펜션·게스트하우스의 카운터, 테이블, 객실 벽면. 와이파이 정보는 서버로 보내지 않고 기기 안에서만 QR로 바뀝니다.</p>
        <div class="pr-actions">
          <a class="pr-dl" href="shop-sign.html">{PRINT_ICON}안내판 만들기</a>
          <button class="pr-copy" type="button" data-copy-link="{esc(sign_anchor)}">링크 복사</button>
        </div>
        <p class="pr-link"><span class="pr-url">{esc(sign_anchor.replace('https://', ''))}</span>가게 이름만 바꿔 다시 열면 언제든 새 안내판을 만들 수 있습니다.</p>
      </div>
    </article>'''
    )
    title = "무료 출력용 자료실 — 물때 달력 · 영종도 한 장 안내도 · 우리 가게 안내판"
    desc = (
        "가게·펜션·게스트하우스·카페 사장님들이 직접 출력해 비치할 수 있는 "
        "A4 1장 무료 자료(회원가입·광고 없음). 무료 PDF 3종과 가게 이름·와이파이를 "
        "넣어 만드는 ‘우리 가게 영종도 안내판’ 자동 생성기."
    )
    body = f'''  <div class="wrap print-wrap">
    <header class="page-head">
      <p class="eyebrow">무료 출력용 자료실</p>
      <h1>{esc(title)}</h1>
      <p>{esc(desc)}</p>
      <p class="page-head-meta">PDF 3종 + 가게 안내판 자동 생성기 1종 · A4 1장 · 2027. 1. 1. 기준 · 자유롭게 출력·배포</p>
    </header>
    <div class="pr-grid">
{chr(10).join(cards)}
    </div>
    <section class="pr-tips" aria-label="인쇄·비치 팁">
      <h2>인쇄·비치 팁</h2>
      <ol>
        <li>A4 용지에 <b>실제 크기(100%)</b> 그대로 인쇄하세요. '페이지에 맞추기'로 줄이면 글씨가 작아집니다.</li>
        <li>코팅하거나 아크릴 거치대에 꽂아 두면 구김이 없어 오래 씁니다.</li>
        <li>QR을 찍으면 공항 실시간 현황·행사 일정·물때 계산기·영문판으로 이어져 늘 최신 정보를 보여 줍니다. 물때 달력은 매달 1일 새 호로 바뀝니다.</li>
      </ol>
      <p class="pr-more">종이에 담기지 않은 오늘 정보는 여기서 확인하세요.</p>
      <ul class="pr-related">
        <li><a href="shop-sign.html">우리 가게 영종도 안내판 만들기</a></li>
        <li><a href="events.html">이번 달 행사·신청 마감</a></li>
        <li><a href="airport-live.html">인천공항 실시간 현황</a></li>
        <li><a href="tide-calculator.html">실미도 바닷길·물때 계산기</a></li>
      </ul>
    </section>
    <p class="pr-note">이 페이지의 PDF는 영종인포가 공식 자료를 확인해 만든 무료 자료입니다. 가게·숙소·카페에서 자유롭게 출력·배포할 수 있고, 광고와 회원가입은 없습니다.</p>
    <script>{PRINT_JS}</script>
  </div>'''
    return page_shell(
        path="print.html",
        title=f"{title} — {CONFIG['name']}",
        description=desc,
        body=body,
        jsonld=web_page_jsonld(title, desc, "print.html", "CollectionPage"),
        active="print",
        og_image=absolute_asset(default_og_path("ko")),
        ko_path="print.html",
    )


def build_search(lang: str = "ko") -> str:
    rel = "" if lang == "ko" else "../"
    if lang == "ko":
        title = "영종인포 통합검색"
        desc = "영종구·인천 생활정보 글을 제목·요약·태그로 한 번에 찾습니다."
        placeholder = "주차요금, 심야약국, 통행료 감면, 해루질…"
        button, hint = "검색", "검색어를 입력하면 제목·요약·태그에서 찾습니다."
        empty, none = "검색어를 입력해 주세요.", "찾는 글이 없습니다. 다른 낱말로 찾아보세요."
        count_label = "건"
    else:
        title = "Search Yeongjong Info"
        desc = "Search every guide by title, summary and tag."
        placeholder = "Parking fees, night pharmacy, bridge tolls…"
        button, hint = "Search", "Type a word; we look in titles, summaries and tags."
        empty, none = "Type something to search.", "Nothing matched. Try another word."
        count_label = "results"
    body = f"""  <div class="wrap page-wrap">
    <header class="page-head">
      <p class="eyebrow">{'검색' if lang == 'ko' else 'Search'}</p>
      <h1>{esc(title)}</h1>
      <p>{esc(desc)}</p>
    </header>
    <form class="search-box search-box-lg" id="search-form" action="search.html" method="get" role="search" data-root="{rel}" data-lang="{lang}">
      <label class="sr-only" for="q">{esc(title)}</label>
      <input type="search" id="q" name="q" placeholder="{esc(placeholder)}" autocomplete="off">
      <button type="submit">{button}</button>
    </form>
    <p class="search-hint" id="search-status" data-empty="{esc(empty)}" data-none="{esc(none)}" data-count="{count_label}">{esc(hint)}</p>
    <ol class="search-results" id="search-results"></ol>
    <p class="search-hint">
      <a href="{rel}deadline.html">{'마감·일정 모아보기' if lang == 'ko' else 'All deadlines'}</a>
      · <a href="{rel}index.html">{'홈' if lang == 'ko' else 'Home'}</a>
    </p>
    <script>
    (function () {{
      var form = document.getElementById('search-form');
      var input = document.getElementById('q');
      var list = document.getElementById('search-results');
      var status = document.getElementById('search-status');
      var root = form.dataset.root || '';
      var lang = form.dataset.lang || 'ko';
      var index = null;
      var pending = null;

      function load() {{
        if (!index) {{
          index = fetch(root + 'search-index.json').then(function (r) {{ return r.json(); }});
        }}
        return index;
      }}

      function render(items, query) {{
        list.innerHTML = '';
        if (!query) {{
          status.textContent = status.dataset.empty;
          return;
        }}
        status.textContent = items.length
          ? query + ' · ' + items.length + ' ' + status.dataset.count
          : status.dataset.none;
        items.slice(0, 40).forEach(function (item) {{
          var li = document.createElement('li');
          var a = document.createElement('a');
          a.href = root + item.p;
          a.textContent = item.t;
          var meta = document.createElement('span');
          meta.className = 'search-meta';
          meta.textContent = (item.c || []).join(' · ') + ' · ' + item.d;
          var p = document.createElement('p');
          p.textContent = item.s;
          li.appendChild(a);
          li.appendChild(meta);
          li.appendChild(p);
          list.appendChild(li);
        }});
      }}

      function search() {{
        var query = (input.value || '').trim();
        history.replaceState(null, '', '?q=' + encodeURIComponent(query));
        if (!query) {{ render([], ''); return; }}
        load().then(function (rows) {{
          var terms = query.toLowerCase().split(' ').filter(Boolean);
          var hits = rows.filter(function (row) {{ return row.l === lang; }}).map(function (row) {{
            var hay = (row.t + ' ' + row.s + ' ' + (row.g || []).join(' ') + ' ' + (row.c || []).join(' ')).toLowerCase();
            var score = 0, matched = true;
            terms.forEach(function (term) {{
              if (hay.indexOf(term) === -1) {{ matched = false; return; }}
              if (row.t.toLowerCase().indexOf(term) !== -1) {{ score += 5; }}
              if ((row.g || []).join(' ').toLowerCase().indexOf(term) !== -1) {{ score += 2; }}
              score += 1;
            }});
            return {{ row: row, score: matched ? score : -1 }};
          }}).filter(function (hit) {{ return hit.score >= 0; }});
          hits.sort(function (a, b) {{ return b.score - a.score || (a.row.d < b.row.d ? 1 : -1); }});
          render(hits.map(function (hit) {{ return hit.row; }}), query);
        }});
      }}

      form.addEventListener('submit', function (event) {{
        event.preventDefault();
        search();
      }});
      input.addEventListener('input', function () {{
        clearTimeout(pending);
        pending = setTimeout(search, 180);
      }});
      var initial = new URLSearchParams(location.search).get('q');
      if (initial) {{ input.value = initial; search(); }}
    }})();
    </script>
  </div>"""
    return page_shell(
        path="search.html" if lang == "ko" else "en/search.html",
        title=f"{title} — {CONFIG['name'] if lang == 'ko' else CONFIG['name_en']}",
        description=desc,
        body=body,
        jsonld=web_page_jsonld(title, desc, "search.html" if lang == "ko" else "en/search.html", "WebPage", lang),
        active="search",
        robots=NOINDEX_ROBOTS,
        og_image=absolute_asset(default_og_path(lang)),
        lang=lang,
        ko_path="search.html",
        en_path="en/search.html",
    )


# ---------------------------------------------------------------------------
# 특수 페이지(special/*.html) 공통 바닥글
#   special/ 원본에는 표식만 두고, build.py 가 실제 바닥글·CSS 를 채워 docs/ 로 내보낸다.
#   → 바닥글 링크(소개·문의·개인정보처리방침)를 한 곳에서 고치면 5개 페이지가 같이 바뀐다.
# ---------------------------------------------------------------------------
FOOTER_HTML_MARK = "<!--SITE-FOOTER-->"
FOOTER_CSS_MARK = "/*SITE-FOOTER-CSS*/"

SITE_FOOTER_HTML = f"""  <footer class="site-foot" aria-label="사이트 안내">
    <p class="site-foot-lead">영종인포 · 영종구·인천 생활소식과 지원금</p>
    <nav class="site-foot-nav" aria-label="영종인포 안내 링크">
      <a href="about.html">사이트 소개</a>
      <a href="contact.html">문의</a>
      <a href="privacy.html">개인정보처리방침</a>
      <a href="deadline.html">마감·일정</a>
      <a href="index.html">영종인포 홈</a>
    </nav>
    <p class="site-foot-note">구청·공공기관 공개 자료를 직접 확인해 정리하고, 글마다 확인일과 근거를 남깁니다. 게시된 일정·금액은 기관 사정으로 달라질 수 있습니다.</p>
  </footer>"""

SITE_FOOTER_CSS = """  .site-foot{margin-top:18px;padding:16px;border:1px solid var(--line);border-radius:16px;background:var(--card);color:var(--sub);text-align:left}
  .site-foot-lead{margin:0 0 10px;font-size:12px;font-weight:800;letter-spacing:-.01em;color:var(--text)}
  .site-foot-nav{display:flex;flex-wrap:wrap;gap:7px;margin:0 0 11px}
  .site-foot-nav a{display:inline-block;font-size:12.5px;font-weight:700;line-height:1.2;text-decoration:none;color:var(--text);background:var(--card2, var(--bg));border:1px solid var(--line);border-radius:999px;padding:7px 11px}
  .site-foot-nav a:hover,.site-foot-nav a:focus{color:var(--accent, var(--primary, #0e5b53));border-color:currentColor}
  .site-foot-note{margin:0;font-size:11.5px;line-height:1.6;color:var(--sub)}"""


def render_special(name: str) -> str:
    """special/ 원본을 읽어 표식 자리에 공통 바닥글과 CSS 를 채운다.

    - 표식(<!--SITE-FOOTER-->, /*SITE-FOOTER-CSS*/)이 있으면 그 자리에 넣는다.
    - 매일 routine.html 을 다시 쓰는 작업이 표식을 지우고 저장해도 빌드가 멈추지 않도록,
      표식이 없으면 .wrap 의 마지막 </div> 앞 · 마지막 </style> 앞에 넣고 경고만 남긴다.
    """
    path = SPECIAL / name
    text = path.read_text(encoding="utf-8")
    if text.count(FOOTER_HTML_MARK) > 1 or text.count(FOOTER_CSS_MARK) > 1:
        raise SystemExit(f"special/{name}: 바닥글 표식이 두 번 이상 있습니다.")

    if FOOTER_HTML_MARK in text:
        text = text.replace(FOOTER_HTML_MARK, SITE_FOOTER_HTML)
    elif "</body>" in text:
        body_end = text.rindex("</body>")
        wrap_end = text.rfind("</div>", 0, body_end)
        at = wrap_end if wrap_end != -1 else body_end
        print(f"주의: special/{name} 에 {FOOTER_HTML_MARK} 표식이 없어 본문 끝에 바닥글을 넣었습니다.")
        text = text[:at] + SITE_FOOTER_HTML + "\n" + text[at:]
    else:
        raise SystemExit(f"special/{name}: {FOOTER_HTML_MARK} 표식도 </body> 도 없습니다.")

    if FOOTER_CSS_MARK in text:
        text = text.replace(FOOTER_CSS_MARK, SITE_FOOTER_CSS)
    elif "</style>" in text:
        at = text.rindex("</style>")
        print(f"주의: special/{name} 에 {FOOTER_CSS_MARK} 표식이 없어 마지막 <style> 끝에 CSS 를 넣었습니다.")
        text = text[:at] + SITE_FOOTER_CSS + "\n" + text[at:]
    elif "</head>" in text:
        at = text.rindex("</head>")
        print(f"주의: special/{name} 에 {FOOTER_CSS_MARK} 표식과 <style> 이 없어 <style> 을 새로 넣었습니다.")
        text = text[:at] + "<style>\n" + SITE_FOOTER_CSS + "\n</style>\n" + text[at:]
    else:
        raise SystemExit(f"special/{name}: {FOOTER_CSS_MARK} 표식도 </style> 도 없습니다.")

    # 애드센스 승인 전에는 특수 페이지 안의 낚시용품 특가 보드 링크도 감춘다.
    # (routine.html 을 매일 다시 쓰는 작업이 링크를 되살려도 빌드가 다시 걸러 낸다)
    if not SHOW_FISHING_DEALS:
        text = re.sub(
            r"\n?\s*<a\b[^>]*href=\"(?:\./|\.\./)?fishing-deals\.html\"[^>]*>.*?</a>",
            "",
            text,
            flags=re.S,
        )
    return text


# ---------------------------------------------------------------------------
# 낚시용품 특가 보드 (special/fishing-deals.html + static/data/fishing-deals.json)
#   상품 값은 JSON 만 고치고 다시 빌드하면 카드·JSON-LD 가 같이 갱신됩니다.
# ---------------------------------------------------------------------------
DEALS_JSON = STATIC / "data" / "fishing-deals.json"
DEALS_TEMPLATE = SPECIAL / "fishing-deals.html"

# 카테고리별 카드 띠 색 (special 페이지 <style> 의 --c-* 와 맞춘다).
DEAL_COLORS = {
    "winter": "var(--c-winter)",
    "rod": "var(--c-rod)",
    "lure": "var(--c-lure)",
    "haerugil": "var(--c-haerugil)",
    "storage": "var(--c-storage)",
    "safety": "var(--c-safety)",
}

DEALS_FAQ = [
    (
        "가격이 페이지에 적힌 것과 다릅니다.",
        "이 페이지의 가격은 마지막 확인 시점의 쿠팡 표시가입니다. 쿠팡은 쿠폰·카드 할인·와우 멤버십·"
        "판매자 변경에 따라 수시로 값을 바꿉니다. 결제 직전 상품 페이지의 최종 금액이 기준입니다.",
    ),
    (
        "링크에 수수료가 붙는다고 들었습니다.",
        "네. 이 페이지의 상품 링크는 쿠팡 파트너스 제휴 링크로, 이 링크를 통해 구매가 이뤄지면 "
        "영종인포가 쿠팡으로부터 일정액의 수수료를 받습니다. 구매자가 내는 가격은 달라지지 않습니다.",
    ),
    (
        "반품·교환은 어디에 문의하나요?",
        "배송·반품·교환은 모두 쿠팡 정책을 따릅니다. 상품 페이지의 반품·교환 안내와 쿠팡 고객센터를 "
        "이용하세요. 영종인포는 판매자가 아니어서 주문을 취소하거나 환불해 드릴 수 없습니다.",
    ),
    (
        "겨울에 꼭 필요한 것만 고르라면?",
        "밤·새벽 조과라면 방한 장갑과 핫팩, 갯벌·방파프라면 스파이크 신발과 헤드랜턴입니다. "
        "갯바위나 선상 낚시를 한다면 구명조끼를 먼저 사고 나머지를 맞추는 편이 안전합니다.",
    ),
    (
        "이 목록은 언제 갱신되나요?",
        "값과 재고가 바뀌면 목록을 다시 확인해 교체합니다. 페이지 위의 '마지막 확인' 시각이 "
        "실제로 확인한 시점입니다. 품절이거나 값이 크게 오른 상품은 다음 갱신 때 빠집니다.",
    ),
]


def won(value: int) -> str:
    return f"{int(value):,}원"


def data_deals_updated() -> str:
    """특가 보드 JSON 의 확인일 (사이트맵 lastmod)."""
    try:
        data = json.loads(DEALS_JSON.read_text(encoding="utf-8"))
        value = str(data.get("checked_date") or data.get("checked_at", "")[:10])
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return value
    except (OSError, ValueError):
        pass
    return dt.date.today().isoformat()


def deal_card(item: dict, cat_name: str) -> str:
    color = DEAL_COLORS.get(item.get("category", ""), "var(--accent)")
    off = (
        f'<span class="off">{int(item["discount"])}% 할인</span>'
        if item.get("discount")
        else ""
    )
    origin = (
        f'<del>{won(item["origin_price"])}</del>' if item.get("origin_price") else ""
    )
    rating = float(item.get("rating") or 0)
    reviews = int(item.get("reviews") or 0)
    rate = ""
    if rating:
        rate = (
            '<div class="rate"><span class="star" aria-hidden="true">★</span>'
            f'<b>{rating:.1f}</b><span class="rev">리뷰 {reviews:,}</span></div>'
        )
    return f"""        <article class="deal" style="--cc:{color}">
          <div class="deal-top"><span class="tag">{esc(cat_name)}</span>{off}</div>
          <h3>{esc(item['name'])}</h3>
          <p class="why">{esc(item.get('note', ''))}</p>
          {rate}
          <div class="price"><strong>{int(item['price']):,}<em>원</em></strong>{origin}</div>
          <a class="cta" href="{esc(item['link'])}" target="_blank" rel="sponsored nofollow noopener">쿠팡에서 보기 ↗</a>
          <span class="stamp">{esc(item.get('checked', ''))} 확인</span>
        </article>"""


def mall_card_html(mall: dict) -> str:
    rows = []
    for item in mall.get("items", []):
        was = f'<s>{won(item["was"])}</s>' if item.get("was") else ""
        rows.append(
            f'<li><span class="nm">{esc(item["name"])}</span>'
            f'<span class="pr">{int(item["price"]):,}원{was}</span></li>'
        )
    items_html = "\n".join(rows)
    link = ""
    if mall.get("url"):
        link = (
            f'<a class="go-btn" href="{esc(mall["url"])}" target="_blank" rel="noopener nofollow">'
            f'{esc(mall.get("url_label") or "사이트 열기")} ↗</a>'
        )
    fine = f'<p class="fine">{esc(mall["fine"])}</p>' if mall.get("fine") else ""
    return f"""        <article class="mall">
          <div class="mall-head"><h3>{esc(mall['name'])}</h3><span class="where">{esc(mall.get('where', ''))}</span></div>
          <p class="desc">{esc(mall.get('desc', ''))}</p>
          <ul class="items">
{items_html}
          </ul>
          {fine}
          {link}
        </article>"""


def jp_card_html(store: dict) -> str:
    facts = "".join(f"<span>{esc(fact)}</span>" for fact in store.get("facts", []))
    return f"""        <article class="mall">
          <div class="mall-head"><h3>{esc(store['name'])}</h3><span class="where">{esc(store.get('where', ''))}</span></div>
          <p class="desc">{esc(store.get('desc', ''))}</p>
          <div class="facts">{facts}</div>
          <a class="go-btn" href="{esc(store['url'])}" target="_blank" rel="noopener nofollow">사이트 열기 ↗</a>
        </article>"""


def extra_sections_html(data: dict) -> str:
    """쿠팡 12선 아래에 붙는 전문몰·알리 할인코드·일본직구 섹션."""
    malls = data.get("malls") or []
    ali = data.get("ali_codes") or {}
    jp = data.get("jp_direct") or {}
    if not malls and not ali and not jp:
        return ""

    parts = []
    if malls:
        cards = "\n".join(mall_card_html(mall) for mall in malls)
        parts.append(
            f"""  <section class="panel" id="malls" aria-labelledby="malls-title">
    <h2 id="malls-title">국내 낚시 전문몰 특가·기획전</h2>
    <p class="sub">쿠팡 말고 전문몰에서 직접 고를 때. 특가 화면에서 확인한 상품만 가격과 함께 적었습니다.</p>
    <div class="mall-grid">
{cards}
    </div>
    <p class="sec-note">표시가는 확인한 시점의 판매가이고, 옵션·쿠폰·재고에 따라 바뀝니다. 이 전문몰 링크들은 제휴 링크가 아니어서 영종인포가 수수료를 받지 않습니다.</p>
  </section>"""
        )

    if ali.get("codes"):
        rows = "\n".join(
            f'      <div class="code-row"><code>{esc(c["code"])}</code>'
            f'<span class="cond">{esc(c["min"])}</span>'
            f'<span class="benefit">{esc(c["off"])}</span></div>'
            for c in ali["codes"]
        )
        tips = "\n".join(f"      <li>{esc(tip)}</li>" for tip in ali.get("tips", []))
        link = (
            f'<a class="go-btn" href="{esc(ali["link"])}" target="_blank" rel="noopener nofollow">알리익스프레스 열기 ↗</a>'
            if ali.get("link")
            else ""
        )
        parts.append(
            f"""  <section class="panel" id="ali" aria-labelledby="ali-title">
    <h2 id="ali-title">알리익스프레스 할인코드</h2>
    <p class="sub">낚시 소품·라이트·태클박스를 알리에서 살 때 쓰는 코드입니다.</p>
    <span class="period">{esc(ali.get('title', ''))} · {esc(ali.get('period', ''))}</span>
    <div class="codes">
{rows}
    </div>
    <ul class="tips">
{tips}
    </ul>
    {link}
  </section>"""
        )

    if jp.get("stores"):
        cards = "\n".join(jp_card_html(store) for store in jp["stores"])
        tips = "\n".join(f"      <li>{esc(tip)}</li>" for tip in jp.get("tips", []))
        rate = (
            f'<span class="period">{esc(jp["rate_note"])}</span>'
            if jp.get("rate_note")
            else ""
        )
        parts.append(
            f"""  <section class="panel" id="jp" aria-labelledby="jp-title">
    <h2 id="jp-title">일본 낚시 직구 (엔저 활용)</h2>
    <p class="sub">같은 JDM 릴·에기를 국내 정식가보다 싸게 사는 길. 영어 주문이 되는 곳만 골랐습니다.</p>
    {rate}
    <div class="mall-grid">
{cards}
    </div>
    <ul class="tips">
{tips}
    </ul>
  </section>"""
        )

    return "\n\n".join(parts)


def fishing_deals_jsonld(data: dict) -> str:
    graph = [
        {
            "@type": "CollectionPage",
            "name": "낚시용품 할인 특가 보드",
            "description": "겨울 서해 낚시·해루질 장비 12선, 국내 전문몰 특가, 알리익스프레스 할인코드, 일본 직구 정보 모음",
            "url": url_for("fishing-deals.html"),
            "inLanguage": "ko",
            "dateModified": data.get("checked_date", ""),
        },
        {
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": question,
                    "acceptedAnswer": {"@type": "Answer", "text": answer},
                }
                for question, answer in DEALS_FAQ
            ],
        },
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "홈", "item": BASE_URL + "/"},
                {
                    "@type": "ListItem",
                    "position": 2,
                    "name": "낚시용품 특가",
                    "item": url_for("fishing-deals.html"),
                },
            ],
        },
    ]
    return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")


def build_fishing_deals() -> str:
    data = json.loads(DEALS_JSON.read_text(encoding="utf-8"))
    cats = data["categories"]
    items = data["items"]
    cat_by_slug = {c["slug"]: c for c in cats}
    checked_at = str(data["checked_at"])
    checked_day = str(data.get("checked_date", checked_at[:10]))
    checked_label = fmt_date(checked_day) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", checked_day) else checked_day

    chips = [
        f'<button type="button" data-cat="all" aria-pressed="true">전체<span class="n">{len(items)}</span></button>'
    ]
    for cat in cats:
        n = sum(1 for item in items if item["category"] == cat["slug"])
        if not n:
            continue
        chips.append(
            f'<button type="button" data-cat="{esc(cat["slug"])}" aria-pressed="false">'
            f'{esc(cat["name"])}<span class="n">{n}</span></button>'
        )

    sections = []
    for cat in cats:
        picked = [item for item in items if item["category"] == cat["slug"]]
        if not picked:
            continue
        cards = "\n".join(deal_card(item, cat["name"]) for item in picked)
        sections.append(
            f"""    <section class="cat" data-cat="{esc(cat['slug'])}" style="--cc:{DEAL_COLORS.get(cat['slug'], 'var(--accent)')}">
      <div class="cat-head">
        <h2><i aria-hidden="true"></i>{esc(cat['name'])}</h2>
        <span class="sub">{esc(cat.get('desc', ''))}</span>
        <span class="count">{len(picked)}개</span>
      </div>
      <div class="cards">
{cards}
      </div>
    </section>"""
        )

    title = f"낚시용품 할인 특가 {len(items)}선 + 전문몰·알리·일본직구 (12월) — 영종인포"
    description = (
        f"서해 낚시·해루질 장비 {len(items)}개의 쿠팡 특가를 평점·리뷰와 함께 정리했습니다. "
        f"방한 장갑·핫팩, 낚싯대·릴, 메탈지그, 갯벌 스파이크 장화, 가슴장화, 태클박스, 구명조끼. "
        f"머털낚시·루어짱·베리잼·신신낚시 특가와 알리익스프레스 할인코드, 일본 직구몰까지 담았습니다. "
        f"{checked_at} 기준 가격입니다."
    )
    og_description = (
        f"겨울 서해 낚시·해루질 장비 {len(items)}선. 평점 4.3 이상, 리뷰 확인한 상품만 골랐습니다. "
        f"{checked_at} 기준. 전문몰 특가·알리 할인코드·일본 직구까지 함께 정리했습니다."
    )

    tpl = DEALS_TEMPLATE.read_text(encoding="utf-8")
    replacements = {
        "TITLE": esc(title),
        "DESCRIPTION": esc(meta_description(description)),
        "OG_TITLE": esc("낚시용품 할인 특가 보드 — 영종인포"),
        "OG_DESCRIPTION": esc(og_description),
        "JSONLD": fishing_deals_jsonld(data),
        # 승인 전에는 검색엔진에 색인하지 않고 링크만 따라가게 한다.
        "ROBOTS": DEFAULT_ROBOTS if SHOW_FISHING_DEALS else NOINDEX_ROBOTS,
        "ITEM_COUNT": str(len(items)),
        "CHECKED_AT": esc(checked_at),
        "CHECKED_DAY": esc(checked_label),
        "FILTER_CHIPS": "\n    ".join(chips),
        "DEAL_SECTIONS": "\n".join(sections),
        "EXTRA_SECTIONS": extra_sections_html(data),
    }
    for key, value in replacements.items():
        tpl = tpl.replace("{{" + key + "}}", value)
    leftovers = sorted(set(re.findall(r"\{\{[A-Z0-9_]+\}\}", tpl)))
    if leftovers:
        raise RuntimeError(f"fishing-deals.html: 채워지지 않은 자리표시자 {leftovers}")
    return tpl


def build_search_index(posts: list[dict]) -> str:
    rows = []
    for post in posts:
        # 검색 색인에서 빼 둔 글(NOINDEX_POST_SLUGS)과 통합한 글(REDIRECT_POSTS)은 검색에서도 뺸다.
        if not post_listed(post):
            continue
        rows.append(
            {
                "t": post["title"],
                "s": post["summary"],
                "p": post["path"],
                "g": post["tags"],
                "c": [category_name(CAT_BY_NAME[c], post["lang"]) for c in post["categories"]],
                "d": post["date"],
                "l": post["lang"],
            }
        )
    # 글은 아니지만 매일 찾는 도구 페이지도 검색에 걸리게 한다.
    for title, path, summary, tags in SEARCH_TOOLS:
        if deals_hidden(path):
            continue
        rows.append(
            {
                "t": title,
                "s": summary,
                "p": path,
                "g": tags,
                "c": ["도구"],
                "d": TOOL_INDEX_DATE,
                "l": "ko",
            }
        )
    return json.dumps(rows, ensure_ascii=False)


# 검색 인덱스에 넣는 도구 페이지 (제목, 경로, 요약, 태그)
SEARCH_TOOLS = [
    (
        "인천공항 실시간 현황 — 출국장 대기·주차장 혼잡도·온라인 체크인",
        "airport-live.html",
        "인천공항 T1·T2 출국장 실시간 대기시간, 주차장 혼잡도와 예약주차, 항공사별 터미널과 온라인 체크인 바로가기를 한 페이지에서 확인합니다.",
        ["인천공항", "혼잡도", "출국장", "대기시간", "주차장", "예약주차", "온라인체크인", "터미널", "T1", "T2"],
    ),
    (
        "실미도 바닷길·영종 물때 계산기",
        "tide-calculator.html",
        "실미도 바닷길 통행 가능 시간과 소무의도·잠진도 만조·간조, 물때, 해루질 추천 시간, 금어기를 확인합니다.",
        ["실미도", "물때", "바닷길", "소무의도", "잠진도", "해루질", "간조", "만조", "금어기"],
    ),
    (
        "인천공항·운서역 주차요금 계산기",
        "parking-calculator.html",
        "출국·귀국 시각을 넣으면 인천공항 단기·장기·예약주차와 운서역 공영주차장 요금을 비교합니다.",
        ["주차", "주차요금", "인천공항", "운서역", "감면"],
    ),
    (
        "인천공항 입국 면세한도 계산기",
        "duty-free-calculator.html",
        "기본 면세 800달러와 주류 2L·400달러, 담배 200개비, 향수 100ml를 넘었는지 확인하고 예상 세액과 자진신고 감면액을 계산합니다.",
        ["면세", "면세한도", "주류", "담배", "향수", "자진신고", "관세", "인천공항"],
    ),
    (
        "매일 돈 버는 루틴",
        "routine.html",
        "네이버페이·출석체크처럼 하루 5분으로 챙기는 포인트 루틴입니다.",
        ["포인트", "출석체크", "루틴"],
    ),
    (
        "영종구 이번 달 신청·행사 마감",
        "events.html",
        "영종구·인천의 행사, 신청·접수, 마감 기한을 모은 달력입니다. 진행 중·신청 마감 임박·다가오는 일정을 오늘 기준 D-day로 보여 줍니다.",
        ["영종구", "행사", "일정", "신청", "마감", "축제", "접수", "달력"],
    ),
    (
        "무료 출력용 자료실 — 물때 달력·영종도 한 장 안내도 PDF·가게 안내판",
        "print.html",
        "가게·펜션·게스트하우스·카페에 비치할 A4 1장 무료 출력물(PDF 3종: 2027년 1월 소무의도 물때 달력, 영종도 한 장 안내도 국문·영문)과 가게 이름·와이파이로 만드는 우리 가게 영종도 안내판 자동 생성기를 제공합니다. 회원가입·광고 없음.",
        ["출력용", "PDF", "물때 달력", "소무의도", "영종도 안내도", "게스트하우스", "펜션", "카페", "A4", "무료"],
    ),
    (
        "우리 가게 영종도 안내판 — A4 무료 출력용 QR 안내판 만들기",
        "shop-sign.html",
        "가게 이름과 와이파이 이름을 넣으면 무료 Wi-Fi 자동 연결, 오늘의 소무의도 물때·갯벌 안전, 야간·주말 병원·약국, 인천공항 버스·실시간 정보 QR 4개가 든 A4 1장 안내판을 만들어 인쇄하거나 PDF로 저장합니다. 입력값은 서버로 전송되지 않습니다.",
        ["가게 안내판", "안내판", "QR", "와이파이", "WiFi", "A4", "출력", "PDF", "카페", "펜션", "게스트하우스", "무료"],
    ),
    (
        "낚시용품 할인 특가 보드",
        "fishing-deals.html",
        "서해 낚시·해루질 장비를 쿠팡 평점·리뷰와 함께 골랐습니다. 방한 장갑·핫팩, 낚싯대·릴, 메탈지그, 갯벌 스파이크 장화, 가슴장화, 태클박스, 구명조끼. 머털낚시·루어짱·베리잼·신신낚시 전문몰 특가, 알리익스프레스 할인코드, 일본 직구몰 안내.",
        ["낚시용품", "할인", "특가", "쿠팡", "해루질", "겨울", "낚시대", "릴", "구명조끼", "머털낚시", "알리익스프레스", "할인코드", "일본직구"],
    ),
]
TOOL_INDEX_DATE = "2027-01-01"


# 생성형 AI 검색·답변 크롤러. robots.txt 에 이름을 적어 두면
# AI 검색이 우리 글을 인용할 수 있다는 뜻이 분명해진다 (GEO).
AI_CRAWLERS = [
    ("GPTBot", "OpenAI 학습·수집"),
    ("OAI-SearchBot", "ChatGPT 검색 색인"),
    ("ChatGPT-User", "ChatGPT 사용자 요청 열람"),
    ("PerplexityBot", "Perplexity 검색"),
    ("Perplexity-User", "Perplexity 사용자 요청 열람"),
    ("ClaudeBot", "Anthropic 수집"),
    ("Claude-SearchBot", "Claude 검색 색인"),
    ("Claude-User", "Claude 사용자 요청 열람"),
    ("Google-Extended", "Gemini 학습·생성"),
    ("Applebot-Extended", "Apple Intelligence 생성"),
    ("CCBot", "Common Crawl 공개 코퍼스"),
    ("meta-webindexer", "Meta AI 검색 색인"),
    ("meta-externalfetcher", "Meta AI 사용자 요청 열람"),
    ("meta-externalagent", "Meta AI 수집"),
    ("Yeti", "네이버 검색"),
    ("Bingbot", "빙 검색·Copilot"),
]


def build_robots() -> str:
    blocks = [f"User-agent: *\nAllow: /\n"]
    blocks.append(
        "# 생성형 AI 검색 크롤러 (GEO: AI 검색에서 인용되도록 허용)\n"
        + "\n".join(
            f"# {note}\nUser-agent: {agent}\nAllow: /\n" for agent, note in AI_CRAWLERS
        )
    )
    blocks.append(f"# 검색엔진에 알려 줄 사이트맵\nSitemap: {BASE_URL}/sitemap.xml")
    blocks.append(f"# AI 검색용 사이트 요약\n# llms.txt: {BASE_URL}/llms.txt")
    return "\n".join(blocks) + "\n"


def llms_note(text: str, limit: int = 140) -> str:
    """llms.txt 목록에 붙일 한 줄 설명. 문장 경계에서 자른다."""
    flat = re.sub(r"\s+", " ", str(text)).strip()
    if len(flat) <= limit:
        return flat
    cut = flat[:limit]
    for mark in (". ", "。"):
        idx = cut.rfind(mark)
        if idx > limit // 3:
            return cut[: idx + 1].strip()
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,·…") + "…"


# llms.txt '대표 글' 에 앞세울 유틸리티·상시 정보 글 (머리표 슬러그).
LLMS_FEATURED = [
    "2026-12-02-incheon-airport-parking-guide",
    "2026-12-05-incheon-airport-t2-arex-timetable-guide",
    "2026-12-05-incheon-airport-to-busan-transport-klook",
    "2026-12-05-incheon-airport-to-gangneung-sokcho-ktx-bus",
    "2026-12-06-unseo-station-public-parking-fee",
    "2026-12-02-yeongjong-haerugil-fishing-guide",
    "2026-12-02-yeongjong-night-weekend-clinic-pharmacy",
]
LLMS_UTILITIES = [
    ("인천공항 실시간 현황 허브", "airport-live.html", "인천공항 T1·T2 출국장 실시간 대기시간, 주차장 혼잡도·예약주차, 항공사별 터미널과 온라인 체크인 바로가기를 한 페이지에 모았습니다."),
    ("실미도 바닷길·영종 물때 계산기", "tide-calculator.html", "실미도 바다갈라짐 예보와 소무의도·잠진도 만조·간조, 물때, 해루질 추천 시간과 금어기를 한 화면에서 확인합니다."),
    ("낚시용품 할인 특가 보드", "fishing-deals.html", "서해 낚시·해루질 장비를 쿠팡 평점·리뷰와 함께 골랐습니다. 방한 장갑·핫팩, 낚싯대·릴, 메탈지그, 갯벌 스파이크 장화, 가슴장화, 태클박스, 구명조끼. 머털낚시·루어짱·베리잼·신신낚시 특가, 알리익스프레스 할인코드, 일본 직구몰."),
    ("주차요금 계산기", "parking-calculator.html", "입차·출차 시각을 넣으면 인천공항·영종구 주차 요금과 할인 적용액을 계산합니다."),
    ("면세한도 계산기", "duty-free-calculator.html", "입국할 때 기본 면세 800달러와 주류 2L·400달러, 담배 200개비, 향수 100ml를 넘었는지 확인하고 예상 세액과 자진신고 감면액을 계산합니다."),
    ("마감 캘린더", "deadline.html", "영종구·인천의 신청 마감과 행사 종료일을 날짜순으로 모았습니다."),
    ("행사·신청 마감 달력", "events.html", "영종구 이번 달 행사와 신청 접수, 마감 기한을 한 화면에서 보고 D-day를 확인합니다."),
    ("무료 출력용 자료실", "print.html", "펜션·게스트하우스·카페에 비치할 A4 1장 무료 출력용 PDF 3종(2027년 1월 소무의도 물때 달력, 영종도 한 장 안내도 국문·영문)과 가게 이름·와이파이로 만드는 우리 가게 영종도 안내판 자동 생성기입니다. 회원가입·광고 없음."),
    ("우리 가게 영종도 안내판 (A4 QR 자동 생성기)", "shop-sign.html", "가게 이름과 와이파이 이름을 넣으면 무료 Wi-Fi 자동 연결, 오늘의 소무의도 물때·갯벌 안전, 야간·주말 병원·약국, 인천공항 버스·실시간 정보 QR 4개가 든 A4 1장 안내판을 만들어 인쇄하거나 PDF로 저장합니다. 입력값은 서버로 전송되지 않습니다."),
    ("통합검색", "search.html", "제목·요약·태그로 사이트 전체 글을 찾습니다."),
    ("매일 돈 버는 루틴", "routine.html", "네이버페이·출석체크처럼 하루 5분으로 챙기는 포인트 루틴입니다."),
    ("사이트 소개", "about.html", "영종인포가 무엇을 어떻게 확인해 쓰는지 밝힙니다."),
]


def llms_txt(posts: list[dict], en_posts: list[dict]) -> str:
    """llmstxt.org 표준 형식의 /llms.txt. 글 목록은 빌드할 때마다 자동으로 갱신된다.

    심사 중 색인에서 빼 둔 글(build.py NOINDEX_POST_SLUGS)은 AI 검색 목록에도 싣지 않는다.
    """
    posts = [p for p in posts if post_listed(p)]
    en_posts = [p for p in en_posts if post_listed(p)]
    lines: list[str] = [
        "# 영종인포 (Yeongjong Info)",
        "",
        f"> {CONFIG['tagline']} — 인천 영종도·인천공항의 실생활 정보를 공식 자료와 현장 사진으로 "
        "확인해 정리하는 지역 생활 매거진입니다.",
        "",
        "영종인포는 인천광역시 영종구 주민과 인천공항을 오가는 여행자를 위한 한국어 정보 사이트입니다. "
        "영종구청·인천시·인천공항공사·인천시설공단 같은 기관의 공개 자료를 직접 확인하고, "
        "현장에서 찍은 사진과 함께 글마다 '확인일'과 출처를 남깁니다. "
        "주차·교통·야간 진료·지원금·해루질 물때처럼 실제로 돈과 시간이 걸리는 문제를 다룹니다.",
        "",
        f"- 운영: {CONFIG['author']} (개인이 직접 확인·작성)",
        f"- 기본 언어: 한국어 ({BASE_URL}/) · English edition ({BASE_URL}/en/)",
        "- 글마다 최초 발행일·최종 확인일·출처 표기",
        f"- 문의: {CONFIG.get('contact_email', '')}",
        "- 인용 시 출처로 사이트 이름(영종인포)과 해당 글 URL을 함께 적어 주세요.",
        "",
        "## 주요 섹션",
    ]
    for cat in CATEGORIES:
        count = sum(1 for p in posts if cat["name"] in p["categories"])
        lines.append(
            f"- [{cat['name']}]({BASE_URL}/category/{cat['slug']}.html): "
            f"{cat['desc']} (글 {count}편)"
        )

    featured = []
    for slug in LLMS_FEATURED:
        post = next((p for p in posts if p["slug"] == slug), None)
        if post and post not in featured:
            featured.append(post)
    if featured:
        lines += ["", "## 대표 글 (교통·주차·생활 상시 정보)"]
        for post in featured:
            lines.append(
                f"- [{post['title']}]({url_for(post['path'])}): "
                f"{iso_date(post['updated'])} 확인 · {llms_note(post['summary'])}"
            )

    lines += ["", "## 유틸리티"]
    for name, path, note in LLMS_UTILITIES:
        if deals_hidden(path):
            continue
        lines.append(f"- [{name}]({url_for(path)}): {note}")

    lines += ["", f"## 전체 글 ({len(posts)}편, 최신순)"]
    for post in posts:
        cat = CAT_BY_NAME[post["categories"][0]]
        lines.append(
            f"- [{post['title']}]({url_for(post['path'])}): "
            f"{iso_date(post['date'])} · {cat['name']} · {llms_note(post['summary'])}"
        )

    if en_posts:
        lines += ["", f"## English edition ({len(en_posts)} guides)"]
        lines.append(
            f"- [{CONFIG['name_en']}]({BASE_URL}/en/): {CONFIG['description_en']}"
        )
        for post in en_posts:
            lines.append(
                f"- [{post['title']}]({url_for(post['path'])}): "
                f"{iso_date(post['updated'])} checked · {llms_note(post['summary'])}"
            )

    lines += [
        "",
        "## 참고",
        f"- [사이트맵]({BASE_URL}/sitemap.xml)",
        f"- [RSS]({BASE_URL}/rss.xml) · [Atom]({BASE_URL}/feed.xml)",
        f"- [개인정보처리방침]({BASE_URL}/privacy.html) · [문의]({BASE_URL}/contact.html)",
        "",
    ]
    return "\n".join(lines)


def build_ads_txt() -> str:
    client = str(CONFIG.get("adsense_client", "")).strip()
    pub = client.replace("ca-", "", 1) if client else ""
    if pub.startswith("pub-"):
        return (
            "# ads.txt — Google AdSense 게시자 인증\n"
            f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n"
        )
    return """# ads.txt — Google AdSense 승인 후 사용하세요.
# 1) 아래 마지막 줄의 주석(#)을 풀고
# 2) pub-0000000000000000 을 애드센스 사이트의 게시자 ID로 바꿉니다.
#    (예: google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0)
# 승인 전에는 이 주석 상태로 두어도 사이트 운영에 문제가 없습니다.

# google.com, pub-0000000000000000, DIRECT, f08c47fec0942fa0
"""


def sitemap_alternates(ko_path: str, en_path: str) -> list[tuple[str, str]]:
    return [
        ("ko", url_for(ko_path)),
        ("en", url_for(en_path)),
        ("x-default", url_for(ko_path)),
    ]


def hidden_listing_paths(
    posts: list[dict], en_posts: list[dict]
) -> set[str]:
    """noindex 로 둔 목록 페이지 경로를 모은다(사이트맵에서 빼기 위한 목록).

    페이지를 만들 때(listing_noindex)와 같은 기준을 쓴다.
    """
    hidden = set(NOINDEX_LISTING_PAGES)
    for cat in CATEGORIES:
        if not any(cat["name"] in p["categories"] and post_listed(p) for p in posts):
            hidden.add(f"category/{cat['slug']}.html")
        if not any(cat["name"] in p["categories"] and post_listed(p) for p in en_posts):
            hidden.add(f"en/category/{cat['slug']}.html")
    if not any(p.get("apply_end") and post_listed(p) for p in posts):
        hidden.add("deadline.html")
    if not any(p.get("apply_end") and post_listed(p) for p in en_posts):
        hidden.add("en/deadline.html")
    return hidden


def build_sitemap(
    posts: list[dict], pages: dict[str, dict], en_posts: list[dict], en_pages: dict[str, dict]
) -> str:
    today = dt.date.today().isoformat()
    ko_post_slugs = {p["slug"] for p in posts}
    en_post_by_slug = {p["slug"]: p for p in en_posts}
    entries: list[tuple[str, str, str, str, list[tuple[str, str]]]] = []
    latest_ko = max((iso_date(p["updated"]) for p in posts), default=today)
    latest_en = max((iso_date(p["updated"]) for p in en_posts), default=today)
    root_alts = sitemap_alternates("index.html", "en/index.html")
    entries.append(("index.html", latest_ko, "daily", "1.0", root_alts))
    entries.append(("en/index.html", latest_en, "daily", "1.0", root_alts))
    for post in posts:
        # 심사 중 색인에서 빼 둔 글·통합한 글은 사이트맵에서도 뺸다(post_listed).
        if not post_listed(post):
            continue
        ko_path = f"posts/{post['slug']}.html"
        en_path = f"en/posts/{post['slug']}.html"
        alts = sitemap_alternates(ko_path, en_path) if post["slug"] in en_post_by_slug else []
        entries.append((ko_path, iso_date(post["updated"]), "monthly", "0.8", alts))
        if post["slug"] in en_post_by_slug:
            en_post = en_post_by_slug[post["slug"]]
            entries.append((en_path, iso_date(en_post["updated"]), "monthly", "0.8", alts))
    for post in en_posts:
        if post["slug"] in ko_post_slugs or not post_listed(post):
            continue
        entries.append((post["path"], iso_date(post["updated"]), "monthly", "0.8", []))
    for cat in CATEGORIES:
        ko_path = f"category/{cat['slug']}.html"
        en_path = f"en/category/{cat['slug']}.html"
        # 영문 카테고리에 글이 없으면 그 페이지는 noindex 이므로 사이트맵에서도 뺸다.
        en_has_posts = any(cat["name"] in p["categories"] and post_listed(p) for p in en_posts)
        alts = sitemap_alternates(ko_path, en_path) if en_has_posts else []
        ko_mod = max(
            (iso_date(p["updated"]) for p in posts if cat["name"] in p["categories"] and post_listed(p)),
            default=latest_ko,
        )
        en_mod = max(
            (iso_date(p["updated"]) for p in en_posts if cat["name"] in p["categories"] and post_listed(p)),
            default=latest_en,
        )
        entries.append((ko_path, ko_mod, "weekly", "0.6", alts))
        if en_has_posts:
            entries.append((en_path, en_mod, "weekly", "0.6", alts))
    deadline_alts = sitemap_alternates("deadline.html", "en/deadline.html")
    entries.append(("deadline.html", latest_ko, "daily", "0.7", deadline_alts))
    entries.append(("en/deadline.html", latest_en, "daily", "0.7", deadline_alts))
    entries.append(("events.html", latest_ko, "daily", "0.7", []))
    entries.append(("routine.html", latest_ko, "daily", "0.6", []))
    entries.append(("print.html", latest_ko, "weekly", "0.8", []))
    entries.append(("shop-sign.html", latest_ko, "weekly", "0.8", []))
    entries.append(("airport-live.html", latest_ko, "weekly", "0.9", []))
    entries.append(("parking-calculator.html", latest_ko, "monthly", "0.8", []))
    entries.append(("duty-free-calculator.html", latest_ko, "monthly", "0.8", []))
    entries.append(("tide-calculator.html", latest_ko, "daily", "0.9", []))
    # 낚시용품 특가 보드는 애드센스 승인 전까지 사이트맵에서 뺀다(build.py SHOW_FISHING_DEALS).
    if SHOW_FISHING_DEALS:
        entries.append(
            (
                "fishing-deals.html",
                str(data_deals_updated()),
                "daily",
                "0.8",
                [],
            )
        )
    # 통합검색 페이지는 noindex 라 사이트맵에 넣지 않는다.
    for slug, page in pages.items():
        ko_path = f"{slug}.html"
        en_path = f"en/{slug}.html"
        alts = sitemap_alternates(ko_path, en_path) if slug in en_pages else []
        ko_mod = (
            iso_date(page["updated"])
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(page["updated"]))
            else today
        )
        entries.append((ko_path, ko_mod, "yearly", "0.3", alts))
        if slug in en_pages:
            en_page = en_pages[slug]
            en_mod = (
                iso_date(en_page["updated"])
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(en_page["updated"]))
                else today
            )
            entries.append((en_path, en_mod, "yearly", "0.3", alts))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml">',
    ]
    # noindex 목록 페이지는 사이트맵에서도 빠지고, 그 페이지를 가리키는 hreflang 도 함께 지운다.
    hidden = hidden_listing_paths(posts, en_posts)
    hidden_urls = {url_for(path) for path in hidden}
    kept: list[tuple[str, str, str, str, list[tuple[str, str]]]] = []
    for path, lastmod, changefreq, priority, alternates in entries:
        if path in hidden:
            continue
        alts = [(hreflang, href) for hreflang, href in alternates if href not in hidden_urls]
        kept.append((path, lastmod, changefreq, priority, alts))
    entries = kept
    for path, lastmod, changefreq, priority, alternates in entries:
        block = ["  <url>", f"    <loc>{esc(url_for(path))}</loc>"]
        for hreflang, href in alternates:
            block.append(
                f'    <xhtml:link rel="alternate" hreflang="{hreflang}" href="{esc(href)}"/>'
            )
        block += [
            f"    <lastmod>{lastmod}</lastmod>",
            f"    <changefreq>{changefreq}</changefreq>",
            f"    <priority>{priority}</priority>",
            "  </url>",
        ]
        lines.append("\n".join(block))
    lines.append("</urlset>\n")
    return "\n".join(lines)


def build_feed(posts: list[dict], lang: str = "ko") -> str:
    if lang == "ko":
        name, tagline = CONFIG["name"], CONFIG["tagline"]
        self_url, site_url = f"{BASE_URL}/feed.xml", f"{BASE_URL}/"
        author = CONFIG["author"]
    else:
        name, tagline = CONFIG["name_en"], CONFIG["tagline_en"]
        self_url, site_url = f"{BASE_URL}/en/feed.xml", f"{BASE_URL}/en/"
        author = CONFIG["author_en"]
    updated = (
        f"{iso_date(posts[0]['updated'])}T09:00:00+09:00"
        if posts
        else dt.datetime.now().isoformat()
    )
    entries = []
    for post in posts:
        # 심사 중 색인에서 빼 둔 글(NOINDEX_POST_SLUGS)은 피드에도 싣지 않는다.
        if not post_listed(post):
            continue
        link = url_for(post.get("path") or f"posts/{post['slug']}.html")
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
        f"  <title>{esc(name)}</title>\n"
        f"  <subtitle>{esc(tagline)}</subtitle>\n"
        f"  <link href=\"{site_url}\"/>\n"
        f"  <link rel=\"self\" href=\"{self_url}\"/>\n"
        f"  <id>{site_url}</id>\n"
        f"  <updated>{updated}</updated>\n"
        f"  <author><name>{esc(author)}</name></author>\n"
        + "\n".join(entries)
        + "\n</feed>\n"
    )


# ---------------------------------------------------------------------------
# RSS 2.0 (네이버 서치어드바이저 RSS 제출용)
# ---------------------------------------------------------------------------
_RSS_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_RSS_MONTHS = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)


def rss_pubdate(value: str) -> str:
    """RFC 822 형식 날짜 (네이버 RSS 제출 기준)."""
    day = dt.date.fromisoformat(iso_date(value))
    return (
        f"{_RSS_WEEKDAYS[day.weekday()]}, {day.day:02d} {_RSS_MONTHS[day.month - 1]} "
        f"{day.year:04d} 09:00:00 +0900"
    )


def absolutize_html(body: str, base: str) -> str:
    """피드 안의 상대 링크를 절대 주소로 바꿉니다."""

    def repl(match: re.Match[str]) -> str:
        attr, target = match.group(1), match.group(2)
        if target.startswith(("http://", "https://", "//", "#", "mailto:", "data:")):
            return match.group(0)
        return f'{attr}="{urljoin(base, target)}"'

    return re.sub(r'(href|src)="([^"]+)"', repl, body)


def feed_light_html(body: str) -> str:
    """RSS 본문에서 인라인 스타일·SVG 같은 무거운 조각을 덜어 냅니다."""
    body = re.sub(r"<style\b.*?</style>", "", body, flags=re.S)
    body = re.sub(r'<svg\b[^>]*role="img"[^>]*>.*?</svg>', "", body, flags=re.S)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def build_rss(posts: list[dict], lang: str = "ko") -> str:
    if lang == "ko":
        name, tagline = CONFIG["name"], CONFIG["tagline"]
        self_url, site_url = f"{BASE_URL}/rss.xml", f"{BASE_URL}/"
    else:
        name, tagline = CONFIG["name_en"], CONFIG["tagline_en"]
        self_url, site_url = f"{BASE_URL}/en/rss.xml", f"{BASE_URL}/en/"
    items: list[str] = []
    for post in posts:
        # 심사 중 색인에서 빼 둔 글(NOINDEX_POST_SLUGS)은 피드에도 싣지 않는다.
        if not post_listed(post):
            continue
        path = post.get("path") or f"posts/{post['slug']}.html"
        link = url_for(path)
        body = ""
        page = OUT / path
        if page.exists():
            match = re.search(
                r'<article class="post">(.*?)</article>',
                page.read_text(encoding="utf-8"),
                re.S,
            )
            if match:
                body = feed_light_html(
                    absolutize_html(match.group(1).strip(), link)
                )
        description = f"{post['summary']}\n{body}" if body else post["summary"]
        items.append(
            "    <item>\n"
            f"      <title>{esc(post['title'])}</title>\n"
            f"      <link>{link}</link>\n"
            f"      <description>{esc(description)}</description>\n"
            f"      <pubDate>{rss_pubdate(post['updated'])}</pubDate>\n"
            f'      <guid isPermaLink="true">{link}</guid>\n'
            "    </item>"
        )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{esc(name)}</title>\n"
        f"    <link>{site_url}</link>\n"
        f"    <description>{esc(tagline)}</description>\n"
        f"    <language>{'ko' if lang == 'ko' else 'en'}</language>\n"
        f'    <atom:link href="{self_url}" rel="self" type="application/rss+xml"/>\n'
        + "\n".join(items)
        + "\n  </channel>\n</rss>\n"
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
        rel = path.relative_to(OUT).as_posix()
        if rel.startswith("en/") and '<html lang="en">' not in text:
            problems.append(f"{rel}: <html lang=\"en\"> 누락")
        for target in href_re.findall(text):
            if target.startswith(("http://", "https://", "#", "mailto:", "//", "data:")):
                continue
            if "'+" in target or "+'" in target:
                # 스크립트 안에서 문자열을 이어 붙이는 href="'+x+'" 자리 — 실제 링크가 아니다.
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            if clean.startswith("/"):
                # 사이트 루트 기준 절대 경로 (예: /static/assets/...)
                resolved = (OUT / clean.lstrip("/")).resolve()
            else:
                resolved = (path.parent / clean).resolve()
            checked += 1
            if not resolved.exists():
                problems.append(f"{path.relative_to(OUT)} → 없는 링크: {target}")
    for required in (
        "index.html", "about.html", "privacy.html", "contact.html",
        "robots.txt", "llms.txt", "sitemap.xml", "ads.txt", "feed.xml", "rss.xml",
        "deadline.html", "search.html", "search-index.json", "routine.html",
        "events.html", "print.html",
        "static/printables/2027-01-somuuido-tide-calendar-a4.pdf",
        "static/printables/yeongjong-guide-ko-a4.pdf",
        "static/printables/yeongjong-guide-en-a4.pdf",
        "airport-live.html",
        "airport-sim.html",
        "parking-calculator.html", "tide-calculator.html", "fishing-deals.html",
        "shop-sign.html",
        "duty-free-calculator.html",
        "static/data/fishing-deals.json",
        "static/data/tide-202612.json",
        "static/og/v2/default.png", "static/og/v2/logo.png",
        "favicon.ico", "favicon.svg", "apple-touch-icon.png", "icon-512.png",
        "en/index.html", "en/about.html", "en/privacy.html", "en/contact.html",
        "en/feed.xml", "en/category/life.html", "en/deadline.html", "en/search.html",
        "category/food.html", "en/category/food.html",
    ):
        if not (OUT / required).exists():
            problems.append(f"필수 파일 누락: {required}")
    for xml_name in ("sitemap.xml", "feed.xml", "rss.xml", "en/feed.xml", "en/rss.xml"):
        target = OUT / xml_name
        if not target.exists():
            continue
        try:
            xml.etree.ElementTree.parse(target)
        except xml.etree.ElementTree.ParseError as exc:
            problems.append(f"{xml_name}: XML 형식 오류 ({exc})")
    robots_path = OUT / "robots.txt"
    if robots_path.exists():
        robots_text = robots_path.read_text(encoding="utf-8")
        for agent, _note in AI_CRAWLERS:
            if f"User-agent: {agent}" not in robots_text:
                problems.append(f"robots.txt: {agent} 허용 항목 누락")
        if f"Sitemap: {BASE_URL}/sitemap.xml" not in robots_text:
            problems.append("robots.txt: Sitemap 줄 누락")
    return checked, problems


# 애드센스 심사 대비 기술 점검 항목
FOOTER_CHECK_PAGES = (
    "airport-live.html",
    "airport-sim.html",
    "duty-free-calculator.html",
    "fishing-deals.html",
    "parking-calculator.html",
    "print.html",
    "routine.html",
    "shop-sign.html",
    "tide-calculator.html",
)
FOOTER_CHECK_LINKS = (
    ("about.html", "소개"),
    ("contact.html", "문의"),
    ("privacy.html", "개인정보처리방침"),
)
NOINDEX_PAGES = ("search.html", "en/search.html", "en/category/benefits.html") + (
    # 낚시용품 특가 보드는 승인 전까지 noindex·사이트맵 제외 대상이다.
    () if SHOW_FISHING_DEALS else ("fishing-deals.html",)
) + tuple(
    # 심사 중 색인에서 빼 둔 글(build.py NOINDEX_POST_SLUGS)도 noindex·사이트맵 제외 대상이다.
    #   영문 짝이 실제로 있는 글만 en/posts 도 함께 점검한다.
    path
    for slug in sorted(NOINDEX_POST_SLUGS)
    for path in ([f"posts/{slug}.html"] + (
        [f"en/posts/{slug}.html"] if (POSTS_EN_DIR / f"{slug}.md").exists() else []
    ))
)
NOINDEX_META = '<meta name="robots" content="noindex, follow">'


def verify_adsense_readiness() -> list[str]:
    """애드센스 심사에서 보는 기술 항목을 확인한다.

    - 특수 페이지 5곳에 소개·문의·개인정보처리방침 링크가 있는가
    - 얇은 페이지 3곳이 noindex 이고 사이트맵에서 빠졌는가
    - 모든 HTML 에 애드센스 게시자 ID 가 들어 있는가
    """
    problems: list[str] = []
    for rel in FOOTER_CHECK_PAGES:
        target = OUT / rel
        if not target.exists():
            problems.append(f"바닥글 점검: {rel} 파일이 없습니다")
            continue
        text = target.read_text(encoding="utf-8")
        for href, label in FOOTER_CHECK_LINKS:
            if f'href="{href}"' not in text:
                problems.append(f"{rel}: 바닥글 {label} 링크 누락")
    sitemap_path = OUT / "sitemap.xml"
    sitemap_text = sitemap_path.read_text(encoding="utf-8") if sitemap_path.exists() else ""
    noindex_meta = NOINDEX_META.replace('"', '&quot;')
    for rel in NOINDEX_PAGES:
        target = OUT / rel
        if not target.exists():
            problems.append(f"noindex 점검: {rel} 파일이 없습니다")
            continue
        text = target.read_text(encoding="utf-8")
        if NOINDEX_META not in text and noindex_meta not in text:
            problems.append(f"{rel}: noindex 메타태그 누락")
        if f"{BASE_URL}/{rel}</loc>" in sitemap_text:
            problems.append(f"{rel}: noindex 페이지가 sitemap.xml 에 들어 있습니다")
    sim = OUT / "airport-sim.html"
    if not sim.exists():
        problems.append("noindex 점검: airport-sim.html 파일이 없습니다")
    else:
        sim_text = sim.read_text(encoding="utf-8")
        if '<meta name="robots" content="noindex, nofollow">' not in sim_text:
            problems.append("airport-sim.html: noindex, nofollow 메타태그 누락")
        if f"{BASE_URL}/airport-sim.html</loc>" in sitemap_text:
            problems.append("airport-sim.html: noindex 페이지가 sitemap.xml 에 들어 있습니다")
    client = str(CONFIG.get("adsense_client", "")).strip()
    if client:
        for path in sorted(OUT.rglob("*.html")):
            if f"client={client}" not in path.read_text(encoding="utf-8"):
                problems.append(
                    f"{path.relative_to(OUT)}: 애드센스 게시자 ID({client}) 누락"
                )
    return problems


def verify_cleanup() -> list[str]:
    """2026-12-25 1차 정리(앵커·빈 sameAs·noindex 목록 제외·통합 리다이렉트·신상 문구) 결과 확인."""
    problems: list[str] = []
    about = OUT / "about.html"
    if about.exists() and 'id="sec-10"' not in about.read_text(encoding="utf-8"):
        problems.append("about.html: #sec-10 앵커가 없습니다")
    for rel in ("index.html", "en/index.html"):
        target = OUT / rel
        if target.exists() and re.search(r'"sameAs"\s*:\s*\[\s*\]', target.read_text(encoding="utf-8")):
            problems.append(f"{rel}: 빈 sameAs 배열이 남아 있습니다")
    sitemap_text = (OUT / "sitemap.xml").read_text(encoding="utf-8") if (OUT / "sitemap.xml").exists() else ""
    search_index = (OUT / "search-index.json").read_text(encoding="utf-8") if (OUT / "search-index.json").exists() else ""
    deadline_text = (OUT / "deadline.html").read_text(encoding="utf-8") if (OUT / "deadline.html").exists() else ""
    category_text = "\n".join(
        p.read_text(encoding="utf-8") for p in sorted((OUT / "category").glob("*.html"))
    )
    for slug in sorted(NOINDEX_POST_SLUGS):
        rel = f"posts/{slug}.html"
        target = OUT / rel
        if not target.exists():
            problems.append(f"noindex 점검: {rel} 파일이 없습니다")
        elif NOINDEX_META not in target.read_text(encoding="utf-8"):
            problems.append(f"{rel}: noindex 메타태그 누락")
        if f"/posts/{slug}.html" in sitemap_text:
            problems.append(f"{slug}: noindex 글인데 sitemap.xml 에 들어 있습니다")
        if f"posts/{slug}.html" in search_index:
            problems.append(f"{slug}: noindex 글인데 search-index.json 에 들어 있습니다")
        if f"/posts/{slug}.html" in deadline_text:
            problems.append(f"{slug}: noindex 글인데 deadline.html 에 들어 있습니다")
        if f"posts/{slug}.html" in category_text:
            problems.append(f"{slug}: noindex 글이 category 목록에 들어 있습니다")
    for slug, dest in sorted(REDIRECT_POSTS.items()):
        rel = f"posts/{slug}.html"
        target = OUT / rel
        if not target.exists():
            problems.append(f"통합 점검: {rel} 파일이 없습니다")
            continue
        text = target.read_text(encoding="utf-8")
        dest_url = url_for(f"posts/{dest}.html")
        if f'<link rel="canonical" href="{dest_url}">' not in text:
            problems.append(f"{rel}: canonical 이 대표 글({dest})을 가리키지 않습니다")
        if 'http-equiv="refresh"' not in text:
            problems.append(f"{rel}: meta refresh 가 없습니다")
        if f"/posts/{slug}.html" in sitemap_text or f"posts/{slug}.html" in search_index:
            problems.append(f"{slug}: 통합 글인데 사이트맵이나 검색 색인에 들어 있습니다")
    for slug in sorted(PENDING_MERGE_POST_SLUGS):
        if not (OUT / f"posts/{slug}.html").exists():
            problems.append(f"통합 예정 점검: posts/{slug}.html 파일이 없습니다")
        if (
            f"posts/{slug}.html" in category_text
            or f"/posts/{slug}.html" in deadline_text
            or f"posts/{slug}.html" in search_index
            or f"/posts/{slug}.html" in sitemap_text
        ):
            problems.append(f"{slug}: 통합 예정 글인데 목록·색인에 들어 있습니다")
    # 개인 채널·개인 서사 문구가 공개 고정 페이지에 남아 있지 않은지.
    banned = (
        "blog.naver.com/2vana",
        "threads.net/@brokn914987",
        "resident of Yeongjong-gu",
        "former backpacker",
        "The person behind the site",
        "Public channels",
        "백팩커",
        "론리플래닛",
        "운영자 이야기",
        "공개 채널",
    )
    for rel in ("about.html", "contact.html", "privacy.html", "en/about.html", "en/contact.html", "en/privacy.html"):
        target = OUT / rel
        if not target.exists():
            continue
        text = target.read_text(encoding="utf-8")
        for needle in banned:
            if needle in text:
                problems.append(f"{rel}: '{needle}' 문구가 남아 있습니다")
    return problems


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------
def build() -> tuple[int, int, int, int]:
    posts = load_posts("ko")
    pages = load_pages("ko")
    en_posts = load_posts("en")
    en_pages = load_pages("en")
    for name in ("about", "privacy", "contact"):
        if name not in pages:
            raise SystemExit(f"pages/{name}.md 가 없습니다.")
        if name not in en_pages:
            raise SystemExit(f"en/pages/{name}.md 가 없습니다.")
    if not en_posts:
        raise SystemExit("en/posts 에 영문 글이 없습니다.")

    POSTS_BY_LANG["ko"] = posts
    POSTS_BY_LANG["en"] = en_posts

    # 배포 전 품질 게이트: ERROR 가 있으면 docs/ 를 지우기 전에 빌드를 멈춘다.
    from tools import quality_gate

    gate_errors, gate_warnings = quality_gate.run_gate(posts + en_posts)
    quality_gate.report(gate_errors, gate_warnings, len(posts) + len(en_posts))
    if gate_errors:
        raise SystemExit(1)

    # 상단 메뉴·홈 분야 띠에 내보일 분야(글 수가 적은 분야는 숨김).
    global NAV_CATEGORY_SLUGS
    NAV_CATEGORY_SLUGS = {
        c["slug"]
        for c in CATEGORIES
        if sum(1 for p in posts if c["name"] in p["categories"] and post_listed(p))
        >= CATEGORY_NAV_MIN_POSTS.get(c["slug"], 0)
    }

    en_slugs = frozenset(p["slug"] for p in en_posts)
    en_page_slugs = frozenset(en_pages)
    ko_page_slugs = frozenset(pages)
    ko_post_slugs = frozenset(p["slug"] for p in posts)

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / "posts").mkdir()
    (OUT / "category").mkdir()
    (OUT / "en").mkdir()
    (OUT / "en" / "posts").mkdir()
    (OUT / "en" / "category").mkdir()
    shutil.copytree(STATIC, OUT / "static")

    # 파비콘·애플 터치 아이콘은 루트에서도 바로 닿게 한 벌 더 둡니다.
    # (iOS·일부 브라우저·검색 크롤러가 /apple-touch-icon.png, /favicon.svg, /favicon.ico 를
    #  <link> 보다 먼저 직접 요청합니다.)
    for icon_name in ("favicon.ico", "favicon.svg", "apple-touch-icon.png", "icon-512.png"):
        icon_src = STATIC / icon_name
        if icon_src.exists():
            shutil.copyfile(icon_src, OUT / icon_name)

    (OUT / "index.html").write_text(build_index(posts), encoding="utf-8")
    for cat in CATEGORIES:
        (OUT / "category" / f"{cat['slug']}.html").write_text(
            build_category(cat, posts), encoding="utf-8"
        )
    for post in posts:
        (OUT / "posts" / f"{post['slug']}.html").write_text(
            build_post(post, posts, en_slugs), encoding="utf-8"
        )
    for slug, page in pages.items():
        (OUT / f"{slug}.html").write_text(
            build_page(page, f"{slug}.html", en_slugs=en_page_slugs), encoding="utf-8"
        )
    (OUT / "404.html").write_text(build_404(), encoding="utf-8")
    (OUT / "deadline.html").write_text(build_deadline(posts, "ko"), encoding="utf-8")
    (OUT / "events.html").write_text(build_events(), encoding="utf-8")
    (OUT / "print.html").write_text(build_printables(), encoding="utf-8")
    (OUT / "routine.html").write_text(render_special("routine.html"), encoding="utf-8")
    (OUT / "airport-live.html").write_text(
        render_special("airport-live.html"), encoding="utf-8"
    )
    (OUT / "airport-sim.html").write_text(
        render_special("airport-sim.html"), encoding="utf-8"
    )
    (OUT / "parking-calculator.html").write_text(
        render_special("parking-calculator.html"), encoding="utf-8"
    )
    (OUT / "tide-calculator.html").write_text(
        render_special("tide-calculator.html"), encoding="utf-8"
    )
    (OUT / "shop-sign.html").write_text(
        render_special("shop-sign.html"), encoding="utf-8"
    )
    (OUT / "duty-free-calculator.html").write_text(
        render_special("duty-free-calculator.html"), encoding="utf-8"
    )
    (OUT / "fishing-deals.html").write_text(build_fishing_deals(), encoding="utf-8")
    (OUT / "search.html").write_text(build_search("ko"), encoding="utf-8")
    (OUT / "search-index.json").write_text(
        build_search_index(posts + en_posts), encoding="utf-8"
    )

    (OUT / "en" / "index.html").write_text(build_index_en(en_posts), encoding="utf-8")
    for cat in CATEGORIES:
        (OUT / "en" / "category" / f"{cat['slug']}.html").write_text(
            build_category_en(cat, en_posts), encoding="utf-8"
        )
    for post in en_posts:
        (OUT / "en" / "posts" / f"{post['slug']}.html").write_text(
            build_post_en(post, en_posts, ko_post_slugs), encoding="utf-8"
        )
    for slug, page in en_pages.items():
        (OUT / "en" / f"{slug}.html").write_text(
            build_page_en(page, f"en/{slug}.html", ko_slugs=ko_page_slugs), encoding="utf-8"
        )
    (OUT / "en" / "deadline.html").write_text(build_deadline(en_posts, "en"), encoding="utf-8")
    (OUT / "en" / "search.html").write_text(build_search("en"), encoding="utf-8")

    (OUT / "robots.txt").write_text(build_robots(), encoding="utf-8")
    (OUT / "llms.txt").write_text(llms_txt(posts, en_posts), encoding="utf-8")
    (OUT / "ads.txt").write_text(build_ads_txt(), encoding="utf-8")
    (OUT / "sitemap.xml").write_text(
        build_sitemap(posts, pages, en_posts, en_pages), encoding="utf-8"
    )
    (OUT / "feed.xml").write_text(build_feed(posts, "ko"), encoding="utf-8")
    (OUT / "en" / "feed.xml").write_text(build_feed(en_posts, "en"), encoding="utf-8")
    (OUT / "rss.xml").write_text(build_rss(posts, "ko"), encoding="utf-8")
    (OUT / "en" / "rss.xml").write_text(build_rss(en_posts, "en"), encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    cname = str(CONFIG.get("cname", "")).strip()
    if cname:
        (OUT / "CNAME").write_text(cname + "\n", encoding="utf-8")
    return len(posts), len(pages), len(CATEGORIES), len(en_posts)


def main() -> None:
    parser = argparse.ArgumentParser(description="영종인포 정적 사이트 빌더")
    parser.add_argument("--serve", action="store_true", help="빌드 후 로컬 미리보기 서버 실행")
    args = parser.parse_args()

    post_count, page_count, cat_count, en_post_count = build()
    checked, problems = verify_output()
    problems += verify_adsense_readiness()
    problems += verify_cleanup()
    print(
        f"빌드 완료: 한국어 글 {post_count}편, 페이지 {page_count}개, 카테고리 {cat_count}개, "
        f"영문 글 {en_post_count}편 → {OUT}"
    )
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
