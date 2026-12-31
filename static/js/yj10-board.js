/* 영종인포 홈 「오늘의 영종 10초 보드」
   - 정적 빌드 때 박아 둔 값은 빌드한 날 기준이다. 이 스크립트가 방문자의 한국 시간 '오늘'로 다시 계산한다.
   - 물때 데이터: static/data/tide-202612.json 의 소무의도(일출·일몰·간조·조위) — build.py 가 홈에 압축해 넣는다.
   - 서해 7물때식: 음력 24·9=무시, 25·10=1물 … 7·22=13물, 8·23=조금 (바다타임 대조 규칙, build.py 에서 계산).
   - 갯벌 등급: 주간 간조(일출~일몰 사이 가장 낮은 간조) 기준 — ≤100 넓게, ≤200 보통, ≤300 좁음, 그 밖은 거의 없음, 없으면 주간 간조 없음.
   - 일정: events.json — 오늘 기준 진행 중/임박 2줄. */
(function () {
  'use strict';
  var el = document.getElementById('yj10-data');
  if (!el) { return; }
  var data;
  try { data = JSON.parse(el.textContent); } catch (e) { return; }
  var tides = data.tides || {};
  var events = data.events || [];

  // 한국 시간 기준 오늘 날짜·현재 시각
  var parts = {};
  try {
    new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
    }).formatToParts(new Date()).forEach(function (p) { parts[p.type] = p.value; });
  } catch (e) { return; }
  if (!parts.year) { return; }
  var iso = parts.year + '-' + parts.month + '-' + parts.day;
  var nowMinutes = parseInt(parts.hour, 10) * 60 + parseInt(parts.minute, 10);

  function dayNumber(s) { return Math.floor(Date.parse(s + 'T00:00:00Z') / 86400000); }
  function addDay(s, n) { return new Date((dayNumber(s) + n) * 86400000).toISOString().slice(0, 10); }
  function minutes(t) {
    var a = String(t || '').split(':');
    return a.length === 2 ? parseInt(a[0], 10) * 60 + parseInt(a[1], 10) : -1;
  }
  function setText(sel, text) {
    var n = document.querySelector(sel);
    if (n && text !== null && text !== undefined) { n.textContent = text; }
  }
  function updateTodayDate() {
    // base.html 이 [data-today] 를 오늘 날짜로 채운다. 그 스크립트보다 먼저 돌아도 되도록 여기서도 맞춘다.
    var label;
    try {
      label = new Intl.DateTimeFormat('ko-KR', {
        timeZone: 'Asia/Seoul', year: 'numeric', month: 'long', day: 'numeric', weekday: 'long'
      }).format(new Date());
    } catch (e) { return; }
    var nodes = document.querySelectorAll('.yj10-date[data-today]');
    for (var i = 0; i < nodes.length; i++) { nodes[i].textContent = label; }
  }

  updateTodayDate();

  // 1) 오늘 소무의도 물때·갯벌
  var today = tides[iso] || null;
  var gradeEl = document.querySelector('[data-yj10-grade]');
  if (today) {
    if (gradeEl) {
      gradeEl.textContent = today.g === '주간 간조 없음' ? today.g : '갯벌 ' + today.g;
      gradeEl.setAttribute('data-grade', today.gc || 'none');
      gradeEl.hidden = false;
    }
    setText('[data-yj10-mool]', today.m ? '서해 7물때 ' + today.m : '');
    setText('[data-yj10-lunar]', today.l ? '음력 ' + today.l : '');
    var next = null;
    var label = '';
    var list = today.lo || [];
    var i;
    for (i = 0; i < list.length; i++) {
      if (minutes(list[i][0]) >= nowMinutes) { next = list[i]; break; }
    }
    if (!next) {
      var tm = tides[addDay(iso, 1)] || null;
      if (tm && tm.lo && tm.lo.length) { next = tm.lo[0]; label = '내일 '; }
    }
    setText('[data-yj10-tide]', next
      ? ('다음 간조 ' + label + next[0] + ' · ' + next[1] + 'cm')
      : '물때 계산기에서 오늘 물때 확인');
  } else {
    if (gradeEl) { gradeEl.hidden = true; }
    setText('[data-yj10-mool]', '');
    setText('[data-yj10-lunar]', '');
    setText('[data-yj10-tide]', '물때 계산기에서 오늘 물때 확인');
  }

  // 2) 오늘·이번 주 영종 마감 (오늘 기준 진행 중/임박 2줄)
  var rows = [];
  for (var j = 0; j < events.length; j++) {
    var e = events[j];
    if (!e.e || e.e < iso) { continue; }
    var ongoing = e.s <= iso;
    var d = dayNumber(ongoing ? e.e : e.s) - dayNumber(iso);
    var tier = d <= 7 ? (ongoing ? 0 : 1) : (ongoing ? 2 : 3);
    rows.push({ tier: tier, d: d, o: (typeof e.o === 'number' ? e.o : j), e: e, ongoing: ongoing });
  }
  rows.sort(function (a, b) { return a.tier - b.tier || a.d - b.d || a.o - b.o; });

  var ul = document.querySelector('[data-yj10-events]');
  if (!ul) { return; }
  ul.innerHTML = '';
  if (!rows.length) {
    var li0 = document.createElement('li');
    var sp0 = document.createElement('span');
    sp0.className = 'yj10-evt';
    sp0.textContent = '이번 주 마감 일정은 없습니다';
    li0.appendChild(sp0);
    ul.appendChild(li0);
    return;
  }
  rows.slice(0, 2).forEach(function (r) {
    var li = document.createElement('li');
    var badge = document.createElement('span');
    badge.className = 'yj10-dday' + (r.d === 0 ? ' is-today' : '');
    badge.textContent = r.d === 0 ? (r.ongoing ? '오늘 마감' : '오늘 시작') : 'D-' + r.d;
    li.appendChild(badge);
    var title;
    if (r.e.l) {
      title = document.createElement('a');
      title.href = r.e.l;
      if (/^https?:/i.test(r.e.l)) { title.target = '_blank'; title.rel = 'noopener'; }
    } else {
      title = document.createElement('span');
      title.className = 'yj10-evt';
    }
    title.textContent = r.e.t;
    li.appendChild(title);
    if (r.e.tl && !(r.ongoing && r.d === 0)) {
      var sm = document.createElement('small');
      sm.textContent = r.e.tl;
      li.appendChild(sm);
    }
    ul.appendChild(li);
  });
})();
