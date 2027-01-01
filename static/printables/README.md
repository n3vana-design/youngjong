# 출력용 자료실(`print.html`) PDF·PNG — 갱신 안내

`print.html` 카드 4장이 내려받거나 바로 만들게 하는 A4 1장 PDF·자동 생성기와 미리보기 PNG입니다.
`python3 build.py` 가 `static/` 폴더를 `docs/static/` 로 그대로 복사하므로, 파일을 바꾼 뒤 빌드·커밋하면 사이트에 올라갑니다.

| 파일 | 내용 | 갱신 |
|---|---|---|
| `2027-01-somuuido-tide-calendar-a4.pdf` · `.png` | 2027년 1월 소무의도·영종도 물때 달력 | 매달 1일 새 호로 교체 |
| `yeongjong-guide-ko-a4.pdf` · `.png` | 영종도 한 장 안내도(국문) | 내용이 바뀔 때 점검 |
| `yeongjong-guide-en-a4.pdf` · `.png` | 영종도·인천공항 영문 안내도 | 국문판과 함께 점검 |
| `shop-sign-preview.png` | `shop-sign.html`(우리 가게 영종도 안내판 자동 생성기) 카드 썸네일 | 안내판 디자인을 고칠 때 `docs/shop-sign.html`의 `#sheet`를 예시 값으로 다시 캡처 |

미리보기 PNG는 200dpi(1654×2339)입니다. PDF는 1쪽, A4(595.276×841.89pt).
`shop-sign-preview.png`는 `docs/shop-sign.html`을 브라우저(1280px 화면)에서 열어 ‘예시 채우기’를 누른 뒤 안내판(`#sheet`)만 캡처한 것입니다(1340×1948, 팔레트 128색).

## 매달 1일 — 물때 달력 갈아 끼우기

생성 스크립트(ReportLab·Noto CJK·qrcode)는 워크스페이스 `downloads/printables/src/` 에 있습니다.

1. 그달 조석 자료 받기 — `python3 yeongjong-site/tools/build_tide_data.py --months YYYY-MM`
   (국립해양조사원 스마트 조석예보 소무의도 DT_0093. `yeongjong-site/static/data/tide-202612.json` 에 그달 날짜가 쌓입니다.)
2. `downloads/printables/src/tide_v3.py` 의 그달 값 고치기 (7물때식 표는 바다타임 그달 표와 31일 대조, 갯벌 등급은 주간 간조 기준)
   - `YEAR, MONTH`, `HOLIDAYS`(그달 공휴일)
   - `load_days()` 의 날짜 범위(지금은 1~31 하드코딩 → 그달 일수에 맞게), `n_rows`(5행이면 5)
   - 달력 제목·부제, 오른쪽 강조 카드(가장 낮은 간조 날짜·시각·조위), 하단 "달력에 찍을 날" 문구, 각주 출처의 확인 날짜, `c.setTitle/subject`
   - 강조 테두리로 표시하는 날짜 `is_today=(date == dt.date(2027, 1, 24))`
3. `python3 tide.py` → PDF 생성. `python3 render.py <pdf> <png> 200` → PNG 미리보기와 QR 확인.
4. 새 파일을 이 폴더에 복사(이름은 `YYYY-MM-somuuido-tide-calendar-a4.pdf`·`.png`)하고 지난달 파일은 지웁니다.
5. `yeongjong-site/build.py` 의 `PRINTABLES` 첫 카드에서 `pdf`·`png`·`badge`(호)·`title`·`desc`(가장 낮은 간조 날짜·값·−37cm 같은 숫자)를 새 달로 고친 뒤 `python3 build.py`.
6. `git add` → commit → `origin/main` push. GitHub Actions 가 `docs/` 를 다시 빌드합니다.

## 안내도(국문·영문) 고칠 때

- 원본은 `src/guide_ko.py` · `src/guide_en.py`. 확인 시점 표기(`2026. 12 확인`·`Yeongjong Info · 2027.01`), 연락처·운임·운영 시간을 공식 자료로 다시 확인해 고친 뒤 `python3 guide_ko.py` / `guide_en.py` → `render.py`.
- 파일 이름은 그대로 두면 `print.html` 카드 링크를 바꿀 필요가 없습니다. 내용만 바뀌면 `PRINTABLES` 의 `badge`(확인 시점)만 갱신합니다.

## 규칙

- 광고 슬롯 없음, 회원가입 없음 — PDF 안에도 광고를 넣지 않습니다.
- PDF·PNG·이 문서는 공개 주소(`/static/printables/`)로 배포됩니다. 실명·직장·근무지 유추 문구를 넣지 않습니다.
