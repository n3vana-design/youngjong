#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""실미도 바닷길·소무의도(잠진도) 조석 데이터 수집기.

국립해양조사원(KHOA) 공식 자료만 받아서 static/data/tide-202612.json 으로 저장합니다.
값을 계산하거나 추정하지 않습니다. 받아 온 값만 그대로 옮깁니다.

  바다갈라짐 예보(실미도)  https://www.khoa.go.kr/kcom/cnt/sub.do?cmsCd=CM1059&rid=6
  스마트 조석예보          https://www.khoa.go.kr/swtc/main.do  (getCalendarData.do)

사용법
    python3 tools/build_tide_data.py                # 2026-12, 2027-01
    python3 tools/build_tide_data.py --months 2026-12 2027-01
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import math
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "static" / "data" / "tide-202612.json"

UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Referer": "https://www.khoa.go.kr/",
    "Accept-Language": "ko-KR,ko;q=0.9",
}

SEA_PATH_URL = "https://www.khoa.go.kr/kcom/cnt/sub.do?cmsCd=CM1059&rid=6"
SEA_PATH_MONTH_URL = (
    "https://www.khoa.go.kr/kcom/cnt/sub.do?rid=6&sgrp=&siteCmsCd=&topCmsCd="
    "&cmsCd=CM1059&pnum=&cnum=&cd=&ye={ye}&mon={mon}"
)
TIDE_CAL_URL = "https://www.khoa.go.kr/swtc/getCalendarData.do"
SWTC_REFERER = "https://www.khoa.go.kr/swtc/main.do"

# 스마트 조석예보 지점 코드 (gisDataList.do 에서 확인)
STATIONS = {
    "somuido": {
        "id": "DT_0093",
        "name": "소무의도",
        "address": "인천광역시 중구 무의동",
        "lat": 37.373069,
        "lon": 126.440066,
    },
    "jamjindo": {
        "id": "SO_1258",
        "name": "잠진도",
        "address": "인천광역시 중구 잠진도길",
        "lat": 37.415556,
        "lon": 126.415278,
    },
}


def fetch(url: str, data: dict | None = None, tries: int = 3) -> str:
    payload = urllib.parse.urlencode(data).encode() if data else None
    headers = dict(UA)
    if data:
        headers.update({"Referer": SWTC_REFERER, "X-Requested-With": "XMLHttpRequest"})
    last: Exception | None = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, data=payload, headers=headers)
            with urllib.request.urlopen(req, timeout=40) as response:
                return response.read().decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001 - 재시도 후 마지막 오류를 올린다
            last = exc
            time.sleep(1.5)
    raise SystemExit(f"요청 실패: {url} ({last})")


# ---------------------------------------------------------------- 실미도 바닷길
def to_min(value: str) -> int:
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def sea_path_month(year: int, month: int) -> dict[str, list[list[int]]]:
    """그 달 실미도 바다갈라짐 시간표를 날짜별 통행 가능 구간(분)으로 돌려준다.

    KHOA 표는 전날 밤에 시작한 구간을 붉은색(p_day), 다음 날로 넘어가는 구간을
    푸른색(n_day)으로 표시한다. 그래서 하루치 구간을 00:00~24:00 으로 잘라 담는다.
    """
    html = fetch(SEA_PATH_MONTH_URL.format(ye=year, mon=month))
    start = html.find("divide_cal_tbs")
    if start < 0:
        raise SystemExit(f"{year}-{month:02d}: 바다갈라짐 달력 표를 찾지 못했습니다.")
    fragment = html[start : html.find("</table>", start)]
    days: dict[str, list[list[int]]] = {}
    for cell in re.split(r"<td(?:\s[^>]*)?>", fragment)[1:]:
        body = cell.split("</td>")[0]
        day_match = re.search(r"<p>(\d+)</p>", body)
        if not day_match:
            continue
        day = int(day_match.group(1))
        windows: list[list[int]] = []
        for chunk in body.split("<br/>"):
            chunk = chunk.strip()
            if not re.search(r"\d{2}:\d{2}", chunk):
                continue
            times = re.findall(r"\d{2}:\d{2}", chunk)
            if len(times) < 2:
                continue
            begin, end = to_min(times[0]), to_min(times[1])
            if "p_day" in chunk:
                begin = 0          # 전날 시작 → 오늘 00:00 부터
            elif end <= begin:
                end = 1440         # 다음 날로 넘어가는 구간 → 오늘 자정까지
            windows.append([begin, end])
        windows.sort()
        days[dt.date(year, month, day).isoformat()] = windows
    return days


# ------------------------------------------------------------------- 조석예보
def tide_month(station: dict, year: int, month: int) -> dict[str, dict]:
    last = calendar.monthrange(year, month)[1]
    # enDate 는 그날을 포함하지 않아 하루 넉넉히 더 요청한다.
    end = dt.date(year, month, last) + dt.timedelta(days=1)
    raw = fetch(
        TIDE_CAL_URL,
        {
            "obsPostId": station["id"],
            "stDate": dt.date(year, month, 1).strftime("%Y%m%d"),
            "enDate": end.strftime("%Y%m%d"),
            "year": str(year + 1),
        },
    )
    rows = json.loads(raw)["calendarData"]
    out: dict[str, dict] = {}
    for row in rows:
        date = f"{row['predDate'][0:4]}-{row['predDate'][4:6]}-{row['predDate'][6:8]}"
        if not date.startswith(f"{year}-{month:02d}"):
            continue
        tides = []
        for index in (1, 2, 3, 4):
            clock = (row.get(f"tideTime{index}") or "").strip()
            height = (row.get(f"tideHeight{index}") or "").strip()
            if not re.fullmatch(r"\d{2}:\d{2}", clock):
                continue
            digits = re.sub(r"[^0-9-]", "", height)
            tides.append(
                {
                    "type": row.get(f"tideChar{index}"),   # 고 / 저
                    "time": clock,
                    "cm": int(digits) if digits not in ("", "-") else None,
                }
            )
        moon = (row.get("dateMoon") or "").split("/")
        out[date] = {
            "lunar": f"{int(moon[1])}.{int(moon[2]):02d}" if len(moon) == 3 else "",
            "mool": row.get("moolNormal") or "",
            "mool7": row.get("mool7") or "",
            "mool8": row.get("mool8") or "",
            "phase": row.get("moonState") or "",
            "tides": tides,
        }
    return out


# --------------------------------------------------------------- 일출 · 일몰
def sun_times(date: dt.date, lat: float, lon: float) -> tuple[str, str]:
    """일출·일몰 시각(한국 표준시). 표준 태양 위치식(NOAA)으로 계산한다.

    KHOA 화면에 표시되는 같은 날 값(12/01 07:29·17:16, 12/08 07:35·17:15)과
    1분 이내로 맞는 것을 확인하고 쓴다. 조석 값과 달리 화면에 숫자로만 뜨는
    값이라 계산으로 채운다.
    """
    n = date.timetuple().tm_yday
    lng_hour = lon / 15.0
    gamma = 2 * math.pi / 365 * (n - 1 + (12 - 12) / 24)

    def eqtime():
        return 229.18 * (
            0.000075
            + 0.001868 * math.cos(gamma)
            - 0.032077 * math.sin(gamma)
            - 0.014615 * math.cos(2 * gamma)
            - 0.040849 * math.sin(2 * gamma)
        )

    def decl():
        return (
            0.006918
            - 0.399912 * math.cos(gamma)
            + 0.070257 * math.sin(gamma)
            - 0.006758 * math.cos(2 * gamma)
            + 0.000907 * math.sin(2 * gamma)
            - 0.002697 * math.cos(3 * gamma)
            + 0.00148 * math.sin(3 * gamma)
        )

    lat_rad = math.radians(lat)
    zenith = math.radians(90.833)
    cos_ha = (
        math.cos(zenith) / (math.cos(lat_rad) * math.cos(decl()))
        - math.tan(lat_rad) * math.tan(decl())
    )
    cos_ha = max(-1.0, min(1.0, cos_ha))
    ha = math.degrees(math.acos(cos_ha))

    def clock(minutes_from_utc: float) -> str:
        # UTC 분 → KST(+9)
        value = (minutes_from_utc + 9 * 60) % 1440
        return f"{int(value // 60):02d}:{int(round(value % 60)) % 60:02d}"

    sunrise = 720 - 4 * (lng_hour * 15 + ha) - eqtime() + 9 * 60
    sunset = 720 - 4 * (lng_hour * 15 - ha) - eqtime() + 9 * 60
    return clock(sunrise - 9 * 60), clock(sunset - 9 * 60)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--months", nargs="+", default=["2026-12", "2027-01"])
    args = parser.parse_args()

    payload = {
        "generated": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d"),
        "source": {
            "silmido": {
                "title": "국립해양조사원 바다갈라짐 예보 — 실미도",
                "url": SEA_PATH_URL,
                "note": "지면 관계로 표시된 통행 가능 시간대를 그대로 옮겼습니다.",
            },
            "tide": {
                "title": "국립해양조사원 스마트 조석예보",
                "url": "https://www.khoa.go.kr/swtc/main.do",
                "note": "예보지점별 만조·간조 시각과 조위(cm), 물때 이름을 그대로 옮겼습니다.",
            },
            "sun": {
                "title": "일출·일몰",
                "note": "표준 태양 위치식(NOAA)으로 소무의도 좌표에서 계산했습니다.",
            },
        },
        "silmido": {"name": "실미도", "address": "인천광역시 중구 무의동", "months": {}},
        "stations": {},
    }

    for month_tag in args.months:
        year, month = (int(part) for part in month_tag.split("-"))
        days = sea_path_month(year, month)
        payload["silmido"]["months"][f"{year}-{month:02d}"] = days
        print(f"실미도 {year}-{month:02d}: {len(days)}일")

    somuido = tide_month(STATIONS["somuido"], 2026, 12)
    for month_tag in args.months:
        year, month = (int(part) for part in month_tag.split("-"))
        if f"{year}-{month:02d}" == "2026-12":
            month_rows = somuido
        else:
            month_rows = tide_month(STATIONS["somuido"], year, month)
        for date, row in month_rows.items():
            day = dt.date.fromisoformat(date)
            sunrise, sunset = sun_times(day, STATIONS["somuido"]["lat"], STATIONS["somuido"]["lon"])
            row["sunrise"] = sunrise
            row["sunset"] = sunset

    for key, station in STATIONS.items():
        days: dict[str, dict] = {}
        for month_tag in args.months:
            year, month = (int(part) for part in month_tag.split("-"))
            if key == "somuido" and f"{year}-{month:02d}" == "2026-12":
                month_rows = somuido
            else:
                month_rows = tide_month(station, year, month)
                for date, row in month_rows.items():
                    day = dt.date.fromisoformat(date)
                    row["sunrise"], row["sunset"] = sun_times(
                        day, station["lat"], station["lon"]
                    )
            days.update(month_rows)
        payload["stations"][key] = {
            "id": station["id"],
            "name": station["name"],
            "address": station["address"],
            "lat": station["lat"],
            "lon": station["lon"],
            "days": days,
        }
        print(f"{station['name']} ({station['id']}): {len(days)}일")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("저장:", OUT)


if __name__ == "__main__":
    main()
