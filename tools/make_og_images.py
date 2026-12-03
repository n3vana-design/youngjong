#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""영종인포 공유 카드(og:image)와 로고를 만드는 스크립트.

한 번만 돌리면 static/og/ 아래에 PNG 가 생깁니다. 사이트 빌드(build.py)는 이미 만들어진
이미지를 그대로 docs/ 로 복사하므로, 문구나 색을 바꿀 때만 다시 실행하면 됩니다.

    python3 tools/make_og_images.py
    python3 tools/make_og_images.py --font /path/to/NotoSansCJKkr-Bold.otf

한글 폰트가 필요합니다( Noto Sans CJK KR Bold, OFL 라이선스 ). 폰트 파일은 저장소에 넣지
않고 아래 순서로 찾습니다.
    1) --font 로 준 경로
    2) 환경변수 YEONGJONG_FONT
    3) ../downloads/yeongjong-og-font/NotoSansCJKkr-Bold.otf (작업 공간 기준)
    4) /usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf (굵기 보정해서 사용)
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "static" / "og"

W, H = 1200, 630
GREEN_DARK = (11, 70, 60)
GREEN = (15, 91, 78)
GREEN_LIGHT = (26, 117, 99)
CREAM = (246, 242, 229)
MUTED = (168, 192, 182)
WARM = (181, 104, 63)

CARDS = [
    {
        "slug": "default",
        "label_ko": "영종·인천 생활정보",
        "sub_ko": "구청 공지·지원금·행사·교통을 직접 확인해 정리합니다",
        "label_en": "Yeongjong & Incheon",
        "sub_en": "Local notices, benefits, events and transport, checked and explained",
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


def gradient(size: tuple[int, int]) -> Image.Image:
    """대각선 그라데이션 배경. 작은 이미지를 늘려 부드럽게 만든다."""
    small = Image.new("RGB", (48, 24))
    px = small.load()
    for y in range(24):
        for x in range(48):
            t = (x / 47) * 0.55 + (y / 23) * 0.45
            r = int(GREEN_DARK[0] + (GREEN_LIGHT[0] - GREEN_DARK[0]) * t)
            g = int(GREEN_DARK[1] + (GREEN_LIGHT[1] - GREEN_DARK[1]) * t)
            b = int(GREEN_DARK[2] + (GREEN_LIGHT[2] - GREEN_DARK[2]) * t)
            px[x, y] = (r, g, b)
    return small.resize(size, Image.LANCZOS)


def decorate(img: Image.Image) -> None:
    """가장자리 장식. 사진이 없어도 빈 카드로 보이지 않게 한다."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse((W - 300, -180, W + 180, 300), outline=(255, 255, 255, 40), width=2)
    d.ellipse((W - 380, -110, W + 260, 530), outline=(255, 255, 255, 26), width=2)
    d.ellipse((W - 120, H - 320, W + 320, H + 120), fill=(WARM[0], WARM[1], WARM[2], 46))
    d.ellipse((W + 40, H - 220, W + 300, H + 40), fill=(WARM[0], WARM[1], WARM[2], 34))
    for i in range(7):
        for j in range(5):
            x = W - 250 + i * 22
            y = 210 + j * 22
            d.ellipse((x, y, x + 4, y + 4), fill=(255, 255, 255, 34))
    img.alpha_composite(layer)


def fit_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
             max_width: int) -> str:
    """폭을 넘으면 끝을 잘라 … 를 붙인다."""
    if draw.textlength(text, font=font) <= max_width:
        return text
    cut = text
    while cut and draw.textlength(cut + "…", font=font) > max_width:
        cut = cut[:-1]
    return cut.rstrip() + "…"


def draw_card(card: dict, lang: str, font_path: Path, stroke: int) -> Image.Image:
    img = gradient((W, H)).convert("RGBA")
    decorate(img)
    d = ImageDraw.Draw(img)

    label = card[f"label_{lang}"]
    sub = card[f"sub_{lang}"]
    big = ImageFont.truetype(str(font_path), 92 if lang == "ko" else 82)
    mid = ImageFont.truetype(str(font_path), 30)
    small = ImageFont.truetype(str(font_path), 24)
    brand_size = 34
    brand = ImageFont.truetype(str(font_path), brand_size)

    # 브랜드 마크 — 크림색 바탕에 진한 초록 글자
    d.rounded_rectangle((74, 58, 150, 134), radius=21, fill=CREAM)
    mark_font = ImageFont.truetype(str(font_path), 50)
    mb = d.textbbox((0, 0), "영", font=mark_font, stroke_width=stroke)
    mw, mh = mb[2] - mb[0], mb[3] - mb[1]
    d.text((112 - mw / 2 - mb[0], 96 - mh / 2 - mb[1]), "영", font=mark_font,
           fill=GREEN_DARK, stroke_width=stroke, stroke_fill=GREEN_DARK)

    name = "영종인포" if lang == "ko" else "Yeongjong Info"
    d.text((168, 78), name, font=brand, fill=CREAM, stroke_width=stroke, stroke_fill=CREAM)
    d.text((169, 120), "yeongjonginfo.com", font=small, fill=(198, 216, 207))

    # 큰 갈래 이름
    top = 250 if not card.get("brand_only") else 260
    d.rounded_rectangle((80, top - 26, 88, top + 118), radius=4, fill=WARM)
    label_text = fit_text(d, label, big, W - 210)
    d.text((112, top), label_text, font=big, fill=CREAM, stroke_width=stroke, stroke_fill=CREAM)

    sub_text = fit_text(d, sub, mid, W - 200)
    d.text((114, top + 136), sub_text, font=mid, fill=(206, 222, 214),
           stroke_width=stroke, stroke_fill=(206, 222, 214))

    # 아래쪽 한 줄
    d.line((80, H - 96, W - 80, H - 96), fill=(255, 255, 255, 40), width=1)
    foot = "영종구 · 인천 생활 매거진" if lang == "ko" else "A local guide to Yeongjong Island, Incheon"
    d.text((80, H - 76), foot, font=small, fill=(214, 226, 219), stroke_width=stroke, stroke_fill=(214, 226, 219))
    site = "yeongjonginfo.com"
    sw = d.textlength(site, font=small)
    d.text((W - 80 - sw, H - 76), site, font=small, fill=(214, 226, 219))

    return img.convert("RGB")


def draw_logo(font_path: Path, stroke: int) -> Image.Image:
    size = 512
    img = gradient((size, size)).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=96, outline=(255, 255, 255, 40), width=6)
    font = ImageFont.truetype(str(font_path), 300)
    glyph = "영"
    gb = d.textbbox((0, 0), glyph, font=font, stroke_width=stroke)
    x = (size - (gb[2] - gb[0])) / 2 - gb[0]
    y = (size - (gb[3] - gb[1])) / 2 - gb[1] - 10
    d.text((x, y), glyph, font=font, fill=CREAM, stroke_width=stroke, stroke_fill=CREAM)
    return img.convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser(description="영종인포 og:image·로고 생성")
    parser.add_argument("--font", help="Noto Sans CJK KR Bold 파일 경로")
    args = parser.parse_args()

    font_path, stroke = find_font(args.font)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "en").mkdir(exist_ok=True)

    for card in CARDS:
        ko = draw_card(card, "ko", font_path, stroke)
        ko.save(OUT / f"{card['slug']}.png", optimize=True)
        en = draw_card(card, "en", font_path, stroke)
        en.save(OUT / "en" / f"{card['slug']}.png", optimize=True)
    logo = draw_logo(font_path, stroke)
    logo.save(OUT / "logo.png", optimize=True)
    print(f"폰트: {font_path}")
    print(f"{len(CARDS) * 2}장 + 로고 1장을 {OUT} 에 만들었습니다.")


if __name__ == "__main__":
    main()
