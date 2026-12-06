#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""static/favicon.ico 를 static/icon-512.png(블랙 YJ 마크)에서 만든다.

브라우저·검색 크롤러가 <link> 를 보기 전에 /favicon.ico 를 먼저 요청하는 경우가 있어
사이트 루트에서도 200 으로 답하게 한 벌 둔다.

    python3 tools/make_favicon.py
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "static" / "icon-512.png"
DST = ROOT / "static" / "favicon.ico"


def main() -> None:
    icon = Image.open(SRC).convert("RGB")
    icon.save(DST, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    print(f"{DST} ({DST.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
