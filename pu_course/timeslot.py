"""解析課綱系統的「時間地點」字串，並找出衝堂。

課綱系統回傳的格式長這樣：

    "三 11、12、13：主顧313"
    "五  3：靜安127; 4：一研101"                 同一天、不同節在不同教室
    "二  3、 4：伯鐸313&lt;br&gt;四  6：伯鐸313"  一門課分在兩天
    ""                                            沒有固定上課時間
"""

from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass

WEEKDAYS = "一二三四五六日"
NOON = "N"  # 課綱系統的「中午」節次（查詢參數是 99）

# 節次 → 上課時間。對照學校選課系統匯出的個人課表（myCourse.csv）與課綱系統的節次編號整理而成。
# 第 1 節、中午、第 11～13 節在那份課表裡沒有出現，確認之前先不填，畫面上只顯示節次。
PERIOD_TIMES: dict[str, tuple[str, str]] = {
    "2": ("09:10", "10:00"),
    "3": ("10:10", "11:00"),
    "4": ("11:10", "12:00"),
    "5": ("13:10", "14:00"),
    "6": ("14:10", "15:00"),
    "7": ("15:10", "16:00"),
    "8": ("16:10", "17:00"),
    "9": ("17:10", "18:00"),
    "10": ("18:05", "18:55"),
}

_DAY_SEGMENT = re.compile(r"^\s*([一二三四五六日])\s*(.*)$")
_LINE_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)


@dataclass(frozen=True)
class Slot:
    day: int      # 1 = 星期一 … 7 = 星期日
    period: str   # "1"…"13"，中午為 "N"
    room: str

    def key(self) -> tuple[int, str]:
        return (self.day, self.period)


def _period(token: str) -> str | None:
    token = token.strip()
    if token.isdigit():
        return str(int(token))
    if token == "中午":
        return NOON
    return None


def parse_place_time(text: str | None) -> list[Slot]:
    """把「時間地點」字串轉成 Slot 清單；看不懂的片段直接略過。"""
    if not text:
        return []
    slots: list[Slot] = []
    for segment in _LINE_BREAK.split(html.unescape(text)):
        match = _DAY_SEGMENT.match(segment)
        if not match:
            continue
        day = WEEKDAYS.index(match.group(1)) + 1
        for part in match.group(2).split(";"):
            periods, _, room = part.partition("：")
            for token in periods.split("、"):
                period = _period(token)
                if period:
                    slots.append(Slot(day, period, room.strip()))
    return slots


def readable_place_time(text: str | None) -> str:
    """給畫面用的時間地點：去掉 HTML 跳脫字元，多段用「／」分開。"""
    if not text:
        return ""
    parts = _LINE_BREAK.split(html.unescape(text))
    return " ／ ".join(re.sub(r"\s+", " ", p).strip() for p in parts if p.strip())


def find_conflicts(courses: list[dict]) -> list[dict]:
    """回傳所有衝堂：[{day, period, codes: [選課代號, …]}]。

    courses 的每一筆至少要有 "code" 與 "slots"（Slot 或 dict 皆可）。
    """
    occupied: dict[tuple[int, str], list[str]] = {}
    for course in courses:
        seen: set[tuple[int, str]] = set()
        for slot in course.get("slots", []):
            key = slot.key() if isinstance(slot, Slot) else (slot["day"], slot["period"])
            if key in seen:  # 同一門課同一節只算一次
                continue
            seen.add(key)
            occupied.setdefault(key, []).append(course["code"])
    return [
        {"day": day, "period": period, "codes": codes}
        for (day, period), codes in sorted(occupied.items(), key=lambda kv: (kv[0][0], _order(kv[0][1])))
        if len(codes) > 1
    ]


def _order(period: str) -> float:
    return 4.5 if period == NOON else float(period)


def slots_as_dicts(slots: list[Slot]) -> list[dict]:
    return [asdict(s) for s in slots]
