# 제휴 상품 박스 (`.affiliate-box`) 사용법

`tsurinews.jp` 글 끝의 상품 카드처럼 **왼쪽 정사각 상품 사진 + 오른쪽 상품명·서브텍스트 + 컬러 버튼 4개**를 보여 주는 컴포넌트입니다.
스타일은 `static/style.css`(「제휴 상품 박스」 절)에 있고, `templates/base.html` 의 `style.css?v=7` 로 불러옵니다.

> ⚠️ **지금은 구글 애드센스 심사 중입니다.** 승인이 나기 전까지는 실제 발행된 글(`posts/*.md`)에 이 박스와 제휴 링크를 넣지 마세요.
> 심사가 끝나면 아래 순서대로 쓰면 됩니다.

## 넣는 방법 (발행 글에 붙일 때)

`build.py` 의 마크다운 변환기는 글 본문의 생 HTML 을 그대로 통과시키지 않습니다. 그래서 아래 스니펫을 **`partials/` 폴더에 HTML 파일 하나로 저장**하고, 글 본문에 include 한 줄을 넣습니다.

1. `partials/affiliate-상품명.html` 파일을 만들고 아래 스니펫을 붙여넣습니다. (예: `partials/affiliate-shimano-2500s.html`)
2. 글 마크다운(`posts/YYYY-MM-DD-slug.md`)에서 넣고 싶은 자리에 아래 한 줄을 넣습니다. (앞뒤로 빈 줄)

```markdown
<!--include:affiliate-shimano-2500s.html-->
```

3. `python3 build.py` 로 빌드해 `docs/posts/...html` 에 박스가 나오는지 확인합니다.
   (이미지 파일은 `static/assets/images/` 아래에 두고 `/static/assets/images/...` 경로로 적습니다. 없는 내부 경로가 있으면 빌드 검사에서 실패합니다.)

## 복사용 스니펫

```html
<div class="affiliate-box">
  <div class="affiliate-box__thumb">
    <img src="/static/assets/images/상품사진.jpg" alt="상품명" width="152" height="152" loading="lazy" decoding="async">
  </div>
  <div class="affiliate-box__body">
    <p class="affiliate-box__maker">브랜드·제조사</p>
    <a class="affiliate-box__name" href="https://제휴링크" target="_blank" rel="sponsored nofollow noopener">상품명을 적습니다</a>
    <p class="affiliate-box__sub">모델명·한 줄 설명 (예: 045270 · 2500S)</p>
    <div class="affiliate-box__btns">
      <a class="aff-btn aff-btn--coupang" href="https://제휴링크" target="_blank" rel="sponsored nofollow noopener">쿠팡에서 보기</a>
      <a class="aff-btn aff-btn--ali" href="https://제휴링크" target="_blank" rel="sponsored nofollow noopener">알리에서 보기</a>
      <a class="aff-btn aff-btn--partner" href="https://제휴링크" target="_blank" rel="sponsored nofollow noopener">전문몰에서 보기</a>
      <a class="aff-btn aff-btn--review" href="/fishing-deals.html">리뷰 보기</a>
    </div>
    <p class="affiliate-box__note">이 글에는 제휴 링크가 포함되어 있으며, 링크를 통해 구매하시면 영종인포가 일정 비율의 수수료를 받을 수 있습니다. 구매 가격에는 영향을 주지 않습니다.</p>
  </div>
</div>
```

- 상품이 여러 개면 `.affiliate-box` 를 아래로 이어 붙이면 됩니다(사이 간격 14px, 카드마다 여백 28px).
- 쓰지 않는 버튼은 그 `<a>` 줄을 지우면 됩니다. 버튼은 세로 스택이 기본이고, **2×2 로 놓고 싶을 때만** 버튼 묶음 div 에 클래스를 하나 더합니다:
  `<div class="affiliate-box__btns affiliate-box__btns--grid">`
  (640px 이하 모바일에서는 2×2 도 자동으로 세로 1열이 됩니다.)
- 외부 제휴 링크에는 `target="_blank" rel="sponsored nofollow noopener"` 를 유지합니다. (쿠팡 파트너스·알리 제휴 고지)
- 제휴 고지 문구(`.affiliate-box__note`)는 쿠팡 파트너스 활동 고지 등 실제 제휴 조건에 맞게 다듬어 주세요.

## 클래스 정리

| 클래스 | 역할 |
|---|---|
| `.affiliate-box` | 카드 전체 (테두리 `#d9e2ec`, 둥근 모서리 12px, 연한 배경 `#f8fafc`, 데스크톱 가로 배치) |
| `.affiliate-box__thumb` | 왼쪽 정사각 상품 이미지 상자 (152×152, 모바일 128×128, `object-fit: contain`) |
| `.affiliate-box__body` | 오른쪽/모바일 아래쪽 내용 묶음 |
| `.affiliate-box__maker` | 브랜드·제조사 (작은 회색 글씨) |
| `.affiliate-box__name` | 상품명 링크 (밑줄, hover 초록) |
| `.affiliate-box__sub` | 모델명·한 줄 설명 |
| `.affiliate-box__btns` | 버튼 묶음 (세로 1열, 최대 232px) |
| `.affiliate-box__btns--grid` | 버튼 2×2 배치 (선택) |
| `.aff-btn` | 컬러 버튼 기본형 (흰 글씨, 높이 42px, 4px 라운드) |
| `.aff-btn--coupang` | 쿠팡 — 오렌지/코랄 `#e06c4f` |
| `.aff-btn--ali` | 알리익스프레스 — 로즈레드 `#d64560` |
| `.aff-btn--partner` | 전문몰·파트너 — 블루 `#3b82f6` |
| `.aff-btn--review` | 리뷰·비교 글 — 그린 `#65a30d` |
| `.affiliate-box__note` | 하단 제휴 고지 (작은 회색 글씨) |
