#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""영종인포 공유 카드(og:image)와 로고를 만드는 스크립트.

2026-12-06에 바뀐 블랙 + 민트 궤도 + 흰 YJ 아이콘(static/icon-512.png)에 맞춰
공유 카드 전체를 다시 그린다. 예전 초록 바탕 + '영' 글자 카드는 카카오톡·문자·SNS
링크 미리보기에 그대로 남아 있었기 때문에, 파일 이름도 `static/og/v2/` 아래로 새로
쓰고 build.py 가 v2 경로를 가리키게 해서 각 플랫폼의 이미지 캐시를 비껴가게 했다.

    python3 tools/make_og_images.py
    python3 tools/make_og_images.py --font /path/to/NotoSansCJKkr-Bold.otf

한글 폰트가 필요하다( Noto Sans CJK KR Bold, OFL 라이선스 ). 폰트 파일은 저장소에 넣지
않고 아래 순서로 찾는다.
    1) --font 로 준 경로
    2) 환경변수 YEONGJONG_FONT
    3) ../downloads/yeongjong-og-font/NotoSansCJKkr-Bold.otf (작업 공간 기준)
    4) /usr/share/fonts/pickle-hwp/NotoSansCJKkr-Bold.otf (굵기 보정해서 사용)

YJ 마크는 Inter Black(없으면 한글 볼드 폰트)으로 그린다.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "static" / "og" / "v2"

W, H = 1200, 630
BLACK = (9, 11, 14)          # #090B0E — 아이콘 바탕
BLACK_SOFT = (18, 22, 28)    # 카드 안쪽 그라데이션 끝
TEAL = (20, 184, 166)        # #14B8A6 — 아이콘 궤도
WHITE = (255, 255, 255)
MUTED = (154, 172, 178)

CARDS = [
    {
        "slug": "default",
        "label_ko": "영종·인천 생활정보",
        "sub_ko": "구청 공지·지원금·행사·교통을 직접 확인해 정리합니다",
        "label_en": "Yeongjong & Incheon",
        "sub_en": "Notices, benefits, events and transport, checked and explained",
        "brand_only": True,
    },
    {
        "slug": "life",
        "label_ko": "생활소식",
        "sub_ko": "영종구에서 실제로 달라지는 일",
        "label_en": "Life in Yeongjong",
        "sub_en": "What actually changes for residents",
    },
    {
        "slug": "benefits",
        "label_ko": "지원금·혜택",
        "sub_ko": "신청 기간을 놓치기 쉬운 지원금과 감면",
        "label_en": "Grants & Benefits",
        "sub_en": "Deadlines worth catching",
    },
    {
        "slug": "culture",
        "label_ko": "문화·행사",
        "sub_ko": "도서관·청년공간·계절 행사",
        "label_en": "Culture & Events",
        "sub_en": "Libraries, youth spaces, seasonal events",
    },
    {
        "slug": "traffic",
        "label_ko": "교통·공고",
        "sub_ko": "버스·철도·도로 변화와 모집 공고",
        "label_en": "Transport & Notices",
        "sub_en": "Bus, rail and road changes, public notices",
    },
    {
        "slug": "food",
        "label_ko": "로컬 식도락",
        "sub_ko": "광고 없이 적는 단골 밥상과 바다 음식",
        "label_en": "Local Food",
        "sub_en": "Neighbourhood tables and seafood from the catch",
    },
]


def find_font(explicit: str | None) -> tuple[Path, int]:
    """폰트 경로와 굵기 보정값(굵은 폰트면 0)을 돌려준다."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env = os.environ.get("YEONGJONG_FONT", "").strip()
    if env:
        candidates.append(Path(env))
    candidates += [
        ROOT.parent / "downloads" / "yeongjong-og-font" / "NotoSansCJKkr-Bold.otf",
        Path("/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Bold.otf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJKkr-Bold.otf"),
        Path("/usr/share/fonts/noto-cjk/NotoSansCJKkr-Bold.otf"),
        Path("/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf"),
    ]
    for path in candidates:
        if path.exists():
            bold = "Bold" in path.name
            return path, 0 if bold else 2
    raise SystemExit(
        "한글 폰트를 찾지 못했습니다. --font 로 NotoSansCJKkr-Bold.otf 경로를 넘겨 주세요."
    )


def find_latin_font(fallback: Path) -> Path:
    """YJ 마크용 라틴 블랙 폰트. 없으면 한글 볼드로 대신한다."""
    candidates = [
        ROOT.parent / "work" / "icon-build" / "fonts" / "Inter-Black.ttf",
        Path("/usr/share/fonts/truetype/inter/Inter-Black.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return path
    return fallback


def gradient(size: tuple[int, int]) -> Image.Image:
    """검정 바탕에 아주 옅은 대각선 명암만 준다(아이콘과 같은 톤)."""
    small = Image.new("RGB", (48, 24))
    px = small.load()
    for y in range(24):
        for x in range(48):
            t = (x / 47) * 0.6 + (y / 23) * 0.4
            px[x, y] = tuple(
                int(BLACK[i] + (BLACK_SOFT[i] - BLACK[i]) * t) for i in range(3)
            )
    return small.resize(size, Image.LANCZOS)


def glow(size: tuple[int, int], center: tuple[float, float], radius: float,
         color: tuple[int, int, int], strength: int) -> Image.Image:
    """부드러운 원형 발광. 작게 그려 늘린다."""
    small = Image.new("L", (80, 80), 0)
    d = ImageDraw.Draw(small)
    for i in range(38, 0, -1):
        r = 40 * i / 38
        d.ellipse((40 - r, 40 - r, 40 + r, 40 + r), fill=int(strength * (1 - i / 38) ** 1.6))
    mask = small.resize(size, Image.LANCZOS)
    layer = Image.new("RGBA", (size[0], size[1]), color + (0,))
    layer.putalpha(mask)
    return layer


def decorate(img: Image.Image) -> None:
    """궤도 링·점 장식. 아이콘의 민트 궤도 문법을 카드로 넓힌 것."""
    img.alpha_composite(glow(img.size, (W - 150, 120), 420, TEAL, 46))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse((W - 470, -250, W + 190, 410), outline=TEAL + (54,), width=2)
    d.ellipse((W - 570, -170, W + 300, 700), outline=(255, 255, 255, 24), width=2)
    # 궤도 위의 민트 점 — 아이콘의 그 점과 같은 자리(오른쪽 위)
    import math
    cx, cy, r = W - 140, 80, 330
    a = math.radians(44)
    px, py = cx + r * math.sin(a), cy - r * math.cos(a)
    d.ellipse((px - 7, py - 7, px + 7, py + 7), fill=TEAL + (255,))
    for i in range(6):
        for j in range(4):
            x = W - 320 + i * 24
            y = 330 + j * 24
            d.ellipse((x, y, x + 3, y + 3), fill=(255, 255, 255, 30))
    img.alpha_composite(layer)


def draw_yj_mark(d: ImageDraw.ImageDraw, box: tuple[int, int, int, int],
                 latin: Path, fallback: Path, stroke: int) -> None:
    """아이콘과 같은 YJ 마크 — 민트 원 궤도 + 흰 YJ."""
    x0, y0, x1, y1 = box
    size = x1 - x0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    # static/icon-512.png(512px 기준 궤도 r=190, YJ 폭 약 0.50S)와 같은 비율
    r = size * 0.371
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=TEAL + (255,), width=max(2, int(size * 0.0127)))
    import math
    a = math.radians(44)
    dx, dy, dr = cx + r * math.sin(a), cy - r * math.cos(a), size * 0.0234
    d.ellipse((dx - dr, dy - dr, dx + dr, dy + dr), fill=TEAL + (255,))
    font_path = latin if latin.exists() else fallback
    target_w = size * 0.50
    font_size = int(target_w * 1.05)
    while font_size > 6:
        font = ImageFont.truetype(str(font_path), font_size)
        tb = d.textbbox((0, 0), "YJ", font=font, stroke_width=stroke)
        if (tb[2] - tb[0]) <= target_w:
            break
        font_size -= 1
    font = ImageFont.truetype(str(font_path), font_size)
    tb = d.textbbox((0, 0), "YJ", font=font, stroke_width=stroke)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    d.text((cx - tw / 2 - tb[0], cy - th / 2 - tb[1]), "YJ", font=font,
           fill=WHITE, stroke_width=stroke, stroke_fill=WHITE)


def fit_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
             max_width: int) -> str:
    """폭을 넘으면 끝을 잘라 … 를 붙인다."""
    if draw.textlength(text, font=font) <= max_width:
        return text
    cut = text
    while cut and draw.textlength(cut + "…", font=font) > max_width:
        cut = cut[:-1]
    return cut.rstrip() + "…"


def draw_card(card: dict, lang: str, font_path: Path, latin: Path,
              stroke: int) -> Image.Image:
    img = gradient((W, H)).convert("RGBA")
    decorate(img)
    d = ImageDraw.Draw(img)

    label = card[f"label_{lang}"]
    sub = card[f"sub_{lang}"]
    big = ImageFont.truetype(str(font_path), 92 if lang == "ko" else 78)
    mid = ImageFont.truetype(str(font_path), 30 if lang == "ko" else 28)
    small = ImageFont.truetype(str(font_path), 24)
    brand = ImageFont.truetype(str(font_path), 34)

    # 브랜드 마크 + 이름
    draw_yj_mark(d, (70, 56, 158, 144), latin, font_path, stroke)
    name = "영종인포" if lang == "ko" else "Yeongjong Info"
    d.text((176, 74), name, font=brand, fill=WHITE, stroke_width=stroke, stroke_fill=WHITE)
    d.text((177, 118), "yeongjonginfo.com", font=small, fill=MUTED)

    # 큰 갈래 이름
    top = 250 if not card.get("brand_only") else 260
    d.rounded_rectangle((80, top - 24, 88, top + 120), radius=4, fill=TEAL)
    label_text = fit_text(d, label, big, W - 210)
    d.text((112, top), label_text, font=big, fill=WHITE, stroke_width=stroke, stroke_fill=WHITE)

    sub_text = fit_text(d, sub, mid, W - 200)
    d.text((114, top + 140), sub_text, font=mid, fill=(206, 218, 222),
           stroke_width=stroke, stroke_fill=(206, 218, 222))

    # 아래쪽 한 줄
    d.line((80, H - 96, W - 80, H - 96), fill=(255, 255, 255, 40), width=1)
    foot = "영종구 · 인천 생활 매거진" if lang == "ko" else "A local guide to Yeongjong Island, Incheon"
    d.text((80, H - 76), foot, font=small, fill=MUTED, stroke_width=stroke, stroke_fill=MUTED)
    site = "yeongjonginfo.com"
    sw = d.textlength(site, font=small)
    d.text((W - 80 - sw, H - 76), site, font=small, fill=MUTED, stroke_width=stroke, stroke_fill=MUTED)

    return img.convert("RGB")


def draw_logo(font_path: Path, latin: Path, stroke: int) -> Image.Image:
    """static/icon-512.png 와 같은 마크(검정 바탕 + 민트 궤도 + 흰 YJ)."""
    size = 512
    img = Image.new("RGBA", (size, size), BLACK + (255,))
    d = ImageDraw.Draw(img)
    draw_yj_mark(d, (0, 0, size, size), latin, font_path, stroke)
    return img.convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser(description="영종인포 og:image·로고 생성")
    parser.add_argument("--font", help="Noto Sans CJK KR Bold 파일 경로")
    args = parser.parse_args()

    font_path, stroke = find_font(args.font)
    latin = find_latin_font(font_path)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "en").mkdir(exist_ok=True)

    for card in CARDS:
        draw_card(card, "ko", font_path, latin, stroke).save(
            OUT / f"{card['slug']}.png", optimize=True
        )
        draw_card(card, "en", font_path, latin, stroke).save(
            OUT / "en" / f"{card['slug']}.png", optimize=True
        )
    draw_logo(font_path, latin, stroke).save(OUT / "logo.png", optimize=True)
    print(f"폰트: {font_path} / 마크: {latin}")
    print(f"{len(CARDS) * 2}장 + 로고 1장을 {OUT} 에 만들었습니다.")


if __name__ == "__main__":
    main()
