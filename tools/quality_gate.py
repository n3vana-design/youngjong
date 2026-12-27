#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""배포 전 품질 게이트 — build.py 가 docs/ 를 새로 쓰기 전에 글을 검사한다.

    ERROR → 빌드 중단 (docs/ 는 그대로 둔다)
    WARN  → 안내만 하고 빌드는 계속

검사 항목
    ERROR
      · 제목(title) 누락
      · 메타 설명(summary) 누락 — summary 가 <meta name="description"> 로 나간다
      · 메타 설명이 다른 글과 완전히 같음
      · 공항 근무자·겸업 금지에 걸릴 수 있는 표현

    WARN
      · AI 상투어
      · 제목 길이 (10자 미만 / 60자 초과)
      · 메타 설명 길이 (30자 미만 / 160자 초과)
      · 이미지 대체텍스트(alt) 누락
      · 제목 중복

개인정보 목록 (저장소에 넣지 않는다)
    실명·가족·연락처·주소처럼 공개 저장소에 적을 수 없는 말은 이 파일에 적지 않는다.
    대신 아래 순서로 '로컬 전용' 목록 파일을 찾아 읽고, 있으면 ERROR/WARN 으로 검사한다.
      1) 환경변수 QUALITY_GATE_PRIVATE_FILE 이 가리키는 파일
      2) tools/quality_gate.private.txt  (.gitignore 에 들어 있어 깃에 올라가지 않는다)
    목록 파일은 한 줄에 한 표현. `#` 로 시작하면 주석.
      term        → 발견하면 ERROR (빌드 중단)
      warn:term   → 발견하면 WARN
    목록 파일이 없으면(예: GitHub Actions) 개인정보 검사는 건너뛴다.

단독 실행
    python3 tools/quality_gate.py
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE_FILE_ENV = "QUALITY_GATE_PRIVATE_FILE"
PRIVATE_FILE_DEFAULT = ROOT / "tools" / "quality_gate.private.txt"

TITLE_MIN_LEN = 10
TITLE_MAX_LEN = 60
SUMMARY_MIN_LEN = 30
SUMMARY_MAX_LEN = 160

# 공항 근무자·겸업 금지에 걸릴 수 있는 표현 (일반 문구만 — 개인정보 아님).
AIRPORT_WORK_PHRASES: tuple[str, ...] = (
    "오늘 아침 직접 촬영",
    "출근길에 찍",
    "출근길에 촬영",
    "근무 중",
    "교대근무",
    "야간근무",
    "사원증",
    "출입증",
)

# AI가 쓴 티가 나는 상투어.
AI_CLICHES: tuple[str, ...] = (
    "결론적으로",
    "알아보겠습니다",
    "살펴보겠습니다",
    "함께 알아보아요",
    "총정리해 보았습니다",
    "도움이 되셨길",
    "알아보도록 하겠습니다",
    "살펴보도록 하겠습니다",
    "도움이 되었으면 좋겠습니다",
    "도움이 되셨으면 좋겠습니다",
    "이번 글에서는",
    "이번 포스팅에서는",
)

MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
HTML_IMG_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
HTML_ALT_RE = re.compile(r"""\balt\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)


def _norm(text: object) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _display_path(post: dict) -> str:
    source = post.get("source")
    if isinstance(source, Path):
        try:
            return source.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            return source.name
    return str(source or post.get("slug") or "?")


def _raw_text(post: dict) -> str:
    """머리말(keyfacts·faq 포함)까지 다 보도록 원본 마크다운을 읽는다."""
    source = post.get("source")
    if isinstance(source, Path) and source.exists():
        return source.read_text(encoding="utf-8")
    parts = [str(post.get("title", "")), str(post.get("summary", "")), str(post.get("body", ""))]
    parts += [str(x) for x in post.get("keyfacts", []) or []]
    for row in post.get("faqs", []) or []:
        parts += [str(x) for x in row]
    return "\n".join(parts)


def load_private_terms() -> tuple[list[str], list[str], str]:
    """로컬 전용 개인정보 목록을 읽는다. (error_terms, warn_terms, 읽은 파일 경로)"""
    candidates: list[Path] = []
    env = os.environ.get(PRIVATE_FILE_ENV, "").strip()
    if env:
        candidates.append(Path(env).expanduser())
    candidates.append(PRIVATE_FILE_DEFAULT)
    path = next((p for p in candidates if p.is_file()), None)
    if path is None:
        return [], [], ""
    errors: list[str] = []
    warns: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("warn:"):
            term = line.split(":", 1)[1].strip()
            if term:
                warns.append(term)
        else:
            errors.append(line)
    return errors, warns, str(path)


def _snippet(text: str, needle: str, around: int = 18) -> str:
    idx = text.lower().find(needle.lower())
    if idx < 0:
        return ""
    start = max(0, idx - around)
    end = min(len(text), idx + len(needle) + around)
    piece = re.sub(r"\s+", " ", text[start:end]).strip()
    return ("…" if start > 0 else "") + piece + ("…" if end < len(text) else "")


def run_gate(posts: list[dict]) -> tuple[list[str], list[str]]:
    """글 목록(load_posts 결과)을 검사해 (errors, warnings) 를 돌려준다."""
    errors: list[str] = []
    warnings: list[str] = []
    private_errors, private_warns, _ = load_private_terms()

    seen_summaries: dict[str, str] = {}
    seen_titles: dict[str, str] = {}

    for post in posts:
        rel = _display_path(post)
        title = _norm(post.get("title", ""))
        summary = _norm(post.get("summary", ""))
        raw = _raw_text(post)
        lowered = raw.lower()

        # --- ERROR: 제목·메타 설명 누락 ---
        if not title:
            errors.append(f"[제목 누락] {rel}: 제목(title)이 비어 있습니다")
        if not summary:
            errors.append(f"[메타 설명 누락] {rel}: summary(메타 description)가 비어 있습니다")

        # --- ERROR: 메타 설명 완전 중복 ---
        if summary:
            first = seen_summaries.get(summary)
            if first:
                errors.append(f"[메타 설명 중복] {rel}: {first} 와 summary 가 완전히 같습니다")
            else:
                seen_summaries[summary] = rel
        if title:
            first_title = seen_titles.get(title)
            if first_title:
                warnings.append(f"[제목 중복] {rel}: {first_title} 와 제목이 같습니다")
            else:
                seen_titles[title] = rel

        # --- ERROR: 공항 근무·겸업 금지 암시 표현 ---
        for phrase in AIRPORT_WORK_PHRASES:
            if phrase.lower() in lowered:
                errors.append(
                    f"[공항 근무·겸업 금지 표현] {rel}: '{phrase}' — {_snippet(raw, phrase)}"
                )

        # --- ERROR/WARN: 로컬 전용 개인정보 목록 ---
        for term in private_errors:
            if term.lower() in lowered:
                errors.append(f"[개인정보] {rel}: 금지 표현 '{term}' — {_snippet(raw, term)}")
        for term in private_warns:
            if term.lower() in lowered:
                warnings.append(f"[개인정보 주의] {rel}: '{term}' — {_snippet(raw, term)}")

        # --- WARN: AI 상투어 ---
        for phrase in AI_CLICHES:
            count = lowered.count(phrase.lower())
            if count:
                warnings.append(f"[AI 상투어] {rel}: '{phrase}' ×{count}")

        # --- WARN: 제목·메타 설명 길이 ---
        if title:
            if len(title) < TITLE_MIN_LEN:
                warnings.append(f"[제목 길이] {rel}: {len(title)}자 ({TITLE_MIN_LEN}자 미만)")
            elif len(title) > TITLE_MAX_LEN:
                warnings.append(f"[제목 길이] {rel}: {len(title)}자 ({TITLE_MAX_LEN}자 초과)")
        if summary:
            if len(summary) < SUMMARY_MIN_LEN:
                warnings.append(f"[메타 설명 길이] {rel}: {len(summary)}자 ({SUMMARY_MIN_LEN}자 미만)")
            elif len(summary) > SUMMARY_MAX_LEN:
                warnings.append(f"[메타 설명 길이] {rel}: {len(summary)}자 ({SUMMARY_MAX_LEN}자 초과)")

        # --- WARN: 이미지 대체텍스트(alt) 누락 ---
        missing_alt: list[str] = []
        for match in MD_IMAGE_RE.finditer(raw):
            if not match.group(1).strip():
                missing_alt.append(match.group(2).strip())
        for match in HTML_IMG_RE.finditer(raw):
            alt = HTML_ALT_RE.search(match.group(0))
            if not alt or not (alt.group(1) or alt.group(2) or "").strip():
                missing_alt.append(match.group(0)[:80])
        if missing_alt:
            first_src = missing_alt[0].split("/")[-1] or missing_alt[0]
            warnings.append(f"[이미지 alt 누락] {rel}: {len(missing_alt)}개 (예: {first_src})")

    return errors, warnings


def report(errors: list[str], warnings: list[str], post_count: int) -> None:
    _, _, source = load_private_terms()
    note = (
        f"개인정보 목록 적용: {Path(source).name} (로컬 전용)"
        if source
        else "개인정보 목록 없음 (로컬 전용 검사 건너뜀)"
    )
    print(
        f"[품질 게이트] 글 {post_count}편 검사 — 오류 {len(errors)}건, "
        f"경고 {len(warnings)}건 · {note}"
    )
    if errors:
        print("품질 게이트 오류 (빌드 중단):")
        for item in errors:
            print("  ✗", item)
    if warnings:
        counts: dict[str, int] = {}
        for item in warnings:
            tag = item.split("]", 1)[0].lstrip("[")
            counts[tag] = counts.get(tag, 0) + 1
        print("  경고 요약: " + " · ".join(f"{k} {v}" for k, v in counts.items()))
        print("품질 게이트 경고 (빌드는 계속 진행):")
        for item in warnings:
            print("  !", item)


def main() -> int:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import build  # 같은 저장소의 build.py — 글 읽기 규칙(머리말·카테고리)을 그대로 쓴다.

    if hasattr(build, "POSTS_EN_DIR"):
        posts = build.load_posts("ko") + build.load_posts("en")
    else:
        posts = build.load_posts()
    errors, warnings = run_gate(posts)
    report(errors, warnings, len(posts))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
