# 영종인포 (yeongjonginfo.com)

영종구·인천 생활소식과 지원금을 정리하는 정적 웹매거진입니다. 서버·데이터베이스 없이
`posts/` 의 마크다운 글을 `build.py` 로 HTML 로 바꿔 `docs/` 에 내보냅니다.

## 폴더 구조

```
yeongjong-site/
├── site.json            사이트 이름·주소·문의 채널 설정
├── build.py             정적 사이트 생성기 (파이썬 표준 라이브러리만 사용)
├── posts/               글 원본 (마크다운 + 머리말)
├── pages/               소개·개인정보처리방침·문의 (마크다운)
├── en/posts/            영문 글 원본
├── en/pages/            영문 소개·개인정보처리방침·문의
├── templates/base.html  공통 뼈대 (머리말·바닥글·메타 태그·KR/EN 전환)
├── static/              CSS·파비콘 (docs/ 로 복사됨)
├── docs/                생성된 사이트 — 이 폴더를 배포합니다
│   ├── index.html
│   ├── posts/*.html
│   ├── category/{life,benefits,culture,traffic,food}.html
│   ├── about.html privacy.html contact.html 404.html
│   ├── robots.txt sitemap.xml ads.txt feed.xml .nojekyll
│   ├── static/
│   └── en/              영문판 (같은 구조 + feed.xml)
│       ├── index.html
│       ├── posts/*.html
│       ├── category/*.html
│       └── about.html privacy.html contact.html
└── README.md
```

## 빌드

```bash
cd yeongjong-site
python3 build.py          # docs/ 새로 생성 + 내부 링크·필수 파일 검사
python3 build.py --serve  # 빌드 후 http://localhost:8000 미리보기
```

빌드는 `docs/` 를 통째로 다시 만듭니다. `docs/` 안의 파일은 직접 고치지 말고
`posts/`·`pages/`·`static/`·`templates/` 를 고친 뒤 다시 빌드하세요.

## 새 글 추가

`posts/` 에 `YYYY-MM-DD-영문-슬러그.md` 파일을 만들고 맨 위에 머리말을 씁니다.

```markdown
---
title: "인천공항 주차요금·예약주차·무료 셔틀 총정리 (2026년, T1·T2)"
date: 2026-12-05
updated: 2026-12-05
summary: "목록과 검색 결과에 나갈 한두 문장 요약"
categories: [생활소식, 문화·행사]
tags: [영종구, 무료행사]
featured: false
keyfacts:
  - "핵심 사실 1 — 글 본문에 있는 내용만"
  - "핵심 사실 2"
  - "핵심 사실 3"
faq:
  - "질문? | 답변. 본문에 있는 사실만."
apply_start: 2026-12-01   # 신청·행사 기간이 있으면
apply_end: 2026-12-31     # 마감·종료일. /deadline.html 과 D-day 배지에 쓰임
deadline_label: "신청 마감"   # 생략하면 '신청 마감'
image: "/static/assets/images/.../photo.jpg"   # 대표 사진(og:image·목록 썸네일)
facts:                    # (선택) 첫 화면 히어로 아래 큰 숫자 3칸
  - "서울역 직통열차 | 51분 | · 13,000원"
stat: "14.8만 원"          # (선택) 사진 없는 글 카드의 큰 숫자
stat_label: "동절기 월 최대"  # (선택) 그 숫자 아래 한 줄
pick: 1                  # (선택) 홈 '주요 안내' 게재 순서 (1~4)
---
```

- `categories` 는 `생활소식`, `지원금·혜택`, `문화·행사`, `교통·공고`, `로컬 식도락` 중에서 고릅니다. 두 개 이상도 됩니다.
- **첫 화면(포털형)은 글이 올라오는 대로 자동으로 바뀝니다.** 가장 최근 글이 히어로 기사(사진·제목·요약·팩트 3칸)가 되고, 오른쪽 '주요 안내'는 `pick: 1~4` 를 붙인 글, '최신 글'은 최근 4편, 아래 네 갈래 카드 띠는 카테고리별 최근 3편으로 채워집니다. 히어로에 올라간 글은 같은 사진이 반복되지 않도록 카드 띠에서 한 번 빠집니다.
- **`facts`** 는 히어로 아래 큰 숫자 3칸(`라벨 | 값 | 덧붙임`), **`stat`/`stat_label`** 은 사진이 없는 글이 목록·홈 카드 위에 크게 보여 줄 숫자입니다. 비워 두면 `facts` 는 분야·확인일·분량, `stat` 은 확인일로 대신합니다.
- 옛 `featured: true` 표시는 이제 쓰지 않습니다(남아 있어도 무해).
- 파일 이름의 날짜와 `date` 가 다르면 `date` 를 기준으로 정렬합니다.
- **`keyfacts`**(3줄 권장)는 제목 아래 '3줄 핵심 요약' 상자가 되고, **`faq`** 는 본문 끝 '자주 묻는 질문' 접이식 블록과 `FAQPage` 구조화 데이터가 됩니다. 둘 다 본문에 없는 사실을 새로 쓰지 마세요.
- **`apply_end`** 가 있으면 목록 카드에 D-day 배지가 붙고 `/deadline.html`(영문 `/en/deadline.html`)에 자동으로 모입니다. 배지 숫자는 빌드 시점이 아니라 **브라우저에서 오늘 날짜로 계산**합니다.
- **`image`** 를 넣지 않으면 카테고리 기본 공유 이미지(`static/og/v2/<카테고리>.png`)를 씁니다. 사진이 있는 글은 대표 사진을 지정하는 편이 좋습니다.
- **제목 규칙**: `[영종 생활]` 같은 대괄호 접두어를 붙이지 않고, `{핵심 키워드} + {연도·숫자} + 총정리·방법·기준` 순서로 45자 안쪽에서 끝냅니다. 카테고리는 이미 칩과 브레드크럼에 보입니다.

### 본문에서 쓸 수 있는 문법

| 문법 | 결과 |
| --- | --- |
| `## 제목` / `### 소제목` | 목차에 자동으로 들어갑니다 |
| `**굵게**`, `*강조*`, `` `코드` `` | 인라인 서식 |
| `[문구](https://...)` | 링크 |
| `| 표 | ... |` | 표 (헤더 구분선 필요) |
| `- 항목` / `1. 항목` | 목록 |
| `> 인용` | 인용문 |
| `<!--AD-->` | 그 자리에 본문 중간 애드센스 슬롯 주석 삽입 |
| `::: note 한눈에 보기` … `:::` | 강조 상자 (`note`, `warn`) |

글 상단·중간·하단 애드센스 슬롯은 빌드할 때 자동으로 주석과 함께 들어갑니다.

## 영문판 (`/en/`)

영문 글은 `en/posts/`, 영문 페이지는 `en/pages/` 에 둡니다. 빌드하면 `docs/en/` 에 영문 사이트가
함께 나오고, 모든 페이지 머리말에 `KR / EN` 전환 버튼이 붙습니다.

- **짝 맞추기**: 영문 글의 파일 이름(슬러그)을 한국어 글과 같게 지으면 번역 짝으로 보고,
  `KR / EN` 버튼과 `<link rel="alternate" hreflang>` 이 서로의 글을 가리킵니다.
  짝이 없는 글은 반대 언어의 홈(`/` 또는 `/en/`)으로 갑니다.
- **카테고리**: 영문 글의 머리말에는 카테고리를 슬러그로 적습니다(`life`, `benefits`, `culture`,
  `traffic`, `food`). 한국어 이름(`생활소식` 등)으로 적어도 됩니다.
- **머리말**: 한국어 글과 같은 형식(`title`, `date`, `updated`, `summary`, `categories`, `tags`)을 쓰고,
  제목·요약은 영문으로 적습니다. 요약은 그대로 `<meta name="description">` 과 목록 카드에 나갑니다.
- **사이트 문구**: `site.json` 의 `name_en`, `tagline_en`, `description_en`, `author_en`,
  `build_notice_en`, `contact_channels[].label_en` 을 씁니다.
- **색인**: 영문 페이지는 `sitemap.xml` 에 함께 들어가고(hreflang 대체 링크 포함),
  `docs/en/feed.xml` 이 따로 생성됩니다.

영문판도 `en/about.md`, `en/contact.md`, `en/privacy.md` 세 페이지가 모두 있어야 빌드가 됩니다.

## 배포

빌드 결과(`docs/`)에는 다음이 함께 생성됩니다.

| 파일 | 내용 |
| --- | --- |
| `search-index.json` | 통합검색용 색인(국문+영문). `/search.html`, `/en/search.html` 이 읽습니다 |
| `deadline.html`, `en/deadline.html` | `apply_end` 가 있는 글을 날짜순으로 모은 마감·일정 페이지 |
| `static/og/v2/*.png` | 공유 카드(1200×630)와 로고(512×512) — 블랙+민트 궤도+흰 YJ. `tools/make_og_images.py` 로 생성 |
| `static/favicon.ico` | 16·32·48·64 아이콘. `tools/make_favicon.py` 로 생성(루트에도 복사됨) |
| `static/data/today.json` | 홈 '오늘의 영종' 스트립의 날씨·미세먼지·물때 값(매일 갱신되면 표시) |

### 공유 이미지 다시 만들기

```bash
python3 tools/make_og_images.py --font /path/to/NotoSansCJKkr-Bold.otf
```

한글 폰트(Noto Sans CJK KR Bold, OFL)는 저장소에 넣지 않습니다. 스크립트는 `--font`, 환경변수
`YEONGJONG_FONT`, `../downloads/yeongjong-og-font/`, 시스템 폰트 순서로 찾습니다.

### '오늘의 영종' 스트립

`static/data/today.json` 형식입니다. `date` 가 오늘(한국 시간)과 같을 때만 `weather`·`air`·`tide` 를
보여 주고, 다르면 날짜와 마감 건수만 남깁니다(어제 날씨가 남는 일을 막습니다).

```json
{"date": "2026-12-04", "weather": "맑음 3°C", "air": "보통", "tide": "간조 09:12 · 만조 21:40", "updated": "2026-12-04T10:30:00+09:00"}
```

### Cloudflare Pages

1. 이 폴더를 GitHub 저장소에 올립니다.
2. Cloudflare Pages → Create a project → 저장소 연결.
3. Build command: `python3 build.py` (빌드 이미지에 파이썬이 없으면 `exit 0` 으로 두고, 미리 빌드해 둔 `docs` 를 그대로 배포해도 됩니다)
4. Build output directory: `docs`
5. 커스텀 도메인에 `yeongjonginfo.com` 을 연결합니다.

### GitHub Pages

1. 저장소 Settings → Pages → Source: `Deploy from a branch`.
2. Branch: `main`, Folder: `/docs`.
3. `docs/.nojekyll` 가 포함되어 있어 Jekyll 처리 없이 그대로 배포됩니다.
4. 커스텀 도메인을 쓰려면 `docs/CNAME` 파일에 `yeongjonginfo.com` 을 넣고 저장소 Settings → Pages 에 도메인을 입력합니다.

배포 후 `site.json` 의 `base_url` 이 실제 주소와 같은지 확인하고 다시 빌드하세요.
canonical, OpenGraph URL, `sitemap.xml`, `robots.txt`, `feed.xml` 이 모두 이 값을 씁니다.

## 설정 (`site.json`)

| 키 | 설명 |
| --- | --- |
| `name`, `name_en` | 사이트 이름 |
| `tagline`, `description` | 머리말·검색 설명·구조화 데이터 |
| `base_url` | 배포 주소 (끝에 `/` 없이). canonical·sitemap·feed 가 이 값을 씁니다 |
| `asset_base_url` | og:image·로고처럼 절대 주소가 필요한 정적 파일의 기준 주소. 커스텀 도메인 연결 전에는 GitHub Pages 주소를 넣어 두면 공유 카드가 바로 뜹니다. 비우면 `base_url` 을 씁니다 |
| `contact_email` | 문의 페이지에 공개할 이메일. 비우면 "준비 중" 안내와 공개 채널만 표시 |
| `contact_channels` | 문의 페이지에 노출할 공개 채널 목록 |
| `adsense_client` | 애드센스 게시자 ID(`ca-pub-...`). 값을 넣으면 빌드할 때 사이트 전체 광고 스크립트가 자동으로 들어갑니다 |
| `ga_measurement_id` | 구글 애널리틱스 4 측정 ID(`G-...`). 값을 넣으면 한국어·영문 모든 페이지 `<head>`에 `gtag.js` 스니펫이 자동으로 들어갑니다 |
| `cname` | GitHub Pages 커스텀 도메인용 `docs/CNAME` 내용. 비우면 CNAME 파일을 만들지 않습니다(도메인 연결 전 기본값). `yeongjonginfo.com` 연결 후 `yeongjonginfo.com`을 넣고 다시 빌드하세요 |

> 직장 메일 등 개인 연락처는 공개 사이트에 넣지 않습니다. 공개용 주소가 정해지면
> `contact_email` 에 넣고 `python3 build.py` 만 다시 실행하면 됩니다.

## 애드센스 신청 순서

1. 사이트를 배포하고 `https://yeongjonginfo.com` 이 열리는지 확인합니다.
2. `docs/ads.txt` 의 마지막 줄 주석을 풀고 `pub-...` 를 실제 게시자 ID로 바꾼 뒤 다시 배포합니다.
3. 애드센스에서 사이트를 추가하고 소유 확인을 합니다. 메타 태그가 필요하면
   `templates/base.html` 의 `{{HEAD_EXTRA}}` 자리에 넣거나, `ads.txt` 방식으로 확인합니다.
4. 승인 후 `site.json` 의 `adsense_client` 에 게시자 ID를 넣고, 각 글의
   `애드센스 광고 슬롯` 주석 안에 광고 단위 코드를 넣은 뒤 다시 빌드합니다.
5. `sitemap.xml` 을 Search Console·네이버 서치어드바이저에 제출합니다.

## 글 작성 원칙

- 확인일과 출처를 글 끝에 남깁니다.
- 확인되지 않은 내용, 추측, 과장은 쓰지 않습니다.
- 일정·금액은 "기관 사정으로 바뀔 수 있다"는 안내를 함께 둡니다.
