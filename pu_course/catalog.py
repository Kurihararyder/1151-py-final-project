"""靜宜大學課綱查詢系統爬蟲。

網址：https://mypu.pu.edu.tw/Framework/Academic/CourseCatalogSys/

網站本身是 jQuery + AJAX，流程是：
  1. GET 首頁，拿到 PHPSESSID / ci_session 兩個 cookie
  2. GET getCsrfToken 拿一次性的 csrf_token（每次查詢都要重拿）
  3. POST fullSearch / simpleSearch / fetchOfferUnit / fetchOfferClass
AJAX 端點會檢查 X-Requested-With 與 Referer，少了會回 403。
"""

from __future__ import annotations

import base64
import html
import threading
import time

import requests
from bs4 import BeautifulSoup

from .timeslot import parse_place_time, readable_place_time, slots_as_dicts

BASE_URL = "https://mypu.pu.edu.tw/Framework/Academic/CourseCatalogSys/"
TEACHER_URL = "https://alcat.pu.edu.tw/_research/search/t_research.php?"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)

# 查詢表單欄位 id → 畫面上的名稱（和課綱系統的查詢條件一一對應）
FILTER_FIELDS = {
    "fullYearsem": "學期別",
    "selectionCode": "選課代號",
    "weekand": "星期",
    "classHour": "節次",
    "courseBuilding": "大樓",
    "courseType": "修別",
    "courseName": "課程名稱",
    "teaName": "授課教師",
    "offerUnit": "開課單位",
    "offerClass": "開課班級",
    "category": "課程種類",
    "language": "語言",
}

# 修別歸成三類，課表用三種顏色區分
TYPE_GROUP = {
    "必修": "required", "教必": "required",
    "選修": "elective", "教選": "elective",
    "通識": "general", "通必": "general", "通選": "general",
}


class CatalogError(RuntimeError):
    """連不上課綱系統或回傳格式不對。"""


class CourseCatalog:
    def __init__(self, timeout: float = 20, cache_seconds: int = 600):
        self.timeout = timeout
        self.cache_seconds = cache_seconds
        self._session: requests.Session | None = None
        self._lock = threading.Lock()
        self._cache: dict[tuple, tuple[float, object]] = {}

    # ---------- 連線 ----------

    def _new_session(self) -> requests.Session:
        s = requests.Session()
        s.headers.update({"User-Agent": USER_AGENT, "Referer": BASE_URL})
        s.get(BASE_URL, timeout=self.timeout).raise_for_status()
        return s

    def _post(self, endpoint: str, data: dict) -> object:
        """拿新的 csrf_token 後 POST；session 過期就重建一次再試。"""
        ajax = {"X-Requested-With": "XMLHttpRequest"}
        with self._lock:
            for attempt in range(2):
                try:
                    if self._session is None:
                        self._session = self._new_session()
                    token = self._session.get(BASE_URL + "getCsrfToken", headers=ajax, timeout=self.timeout)
                    token.raise_for_status()
                    payload = {**data, "csrf_token": token.json()["csrf_token"]}
                    r = self._session.post(BASE_URL + endpoint, data=payload, headers=ajax, timeout=self.timeout)
                    r.raise_for_status()
                    return r.json()
                except (requests.RequestException, ValueError, KeyError) as exc:
                    self._session = None
                    if attempt == 1:
                        raise CatalogError(f"課綱系統沒有回應（{endpoint}）：{exc}") from exc
        raise CatalogError(endpoint)  # 不會到這裡，只是讓型別檢查安心

    def _cached(self, key: tuple, fetch):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < self.cache_seconds:
            return hit[1]
        value = fetch()
        self._cache[key] = (time.time(), value)
        return value

    # ---------- 下拉選單 ----------

    def options(self) -> dict:
        """從課綱系統首頁爬出所有下拉選單的選項。"""
        return self._cached(("options",), self._scrape_options)

    def _scrape_options(self) -> dict:
        try:
            r = requests.get(BASE_URL, headers={"User-Agent": USER_AGENT}, timeout=self.timeout)
            r.raise_for_status()
        except requests.RequestException as exc:
            raise CatalogError(f"讀不到課綱系統首頁：{exc}") from exc
        soup = BeautifulSoup(r.text, "lxml")

        def pick(select_id: str) -> list[dict]:
            select = soup.find("select", id=select_id)
            if select is None:
                return []
            return [
                {"value": o.get("value", ""), "label": o.get_text(strip=True)}
                for o in select.find_all("option")
            ]

        return {
            "fullYearsem": pick("fullYearsem"),
            "weekand": pick("weekand"),
            "classHour": pick("classHour"),
            "courseBuilding": pick("courseBuilding"),
            "courseType": pick("courseType"),
            "offerUnit": pick("offerUnit"),
            "category": pick("category"),
            "language": pick("language"),
        }

    def offer_units(self, yearsem: str) -> list[dict]:
        def fetch():
            rows = self._post("fetchOfferUnit", {"fullYearsem": yearsem})
            return [{"value": u["dep1"], "label": html.unescape(u["offerUnitName"]),
                     "college": u.get("college_cn", "")} for u in rows]
        return self._cached(("units", yearsem), fetch)

    def offer_classes(self, yearsem: str, unit: str) -> list[dict]:
        def fetch():
            rows = self._post("fetchOfferClass", {"fullYearsem": yearsem, "offerUnit": unit})
            return [{"value": f"{c['class']}{c['team']}", "label": c["cla_cn"]} for c in rows]
        return self._cached(("classes", yearsem, unit), fetch)

    # ---------- 查詢課程 ----------

    def search(self, filters: dict) -> dict:
        """完整查詢。filters 的 key 就是 FILTER_FIELDS 的欄位 id。"""
        data = {k: str(v).strip() for k, v in filters.items() if k in FILTER_FIELDS and str(v).strip()}
        data.setdefault("category", "1")  # 課程種類「不限」的值是 1
        if "fullYearsem" not in data:
            raise ValueError("缺少學期別")
        key = ("search",) + tuple(sorted(data.items()))
        raw = self._cached(key, lambda: self._post("fullSearch", data))
        return self._normalise(raw, data["fullYearsem"])

    def by_codes(self, yearsem: str, codes: list[str]) -> dict:
        """用選課代號一門一門查，回傳找到的課和找不到的代號。"""
        found, missing = [], []
        for code in codes:
            result = self.search({"fullYearsem": yearsem, "selectionCode": code})
            match = next((c for c in result["courses"] if c["code"] == code), None)
            if match:
                found.append(match)
            else:
                missing.append(code)
        return {"yearsem": yearsem, "courses": found, "missing": missing}

    def quick_search(self, yearsem: str, keyword: str) -> dict:
        """課綱系統首頁那個「輸入課程或老師名稱」的快速查詢。"""
        data = {"simpleYearsem": yearsem, "searchName": keyword.strip()}
        raw = self._cached(("quick", yearsem, keyword.strip()), lambda: self._post("simpleSearch", data))
        return self._normalise(raw, yearsem)

    def _normalise(self, raw: dict, yearsem: str) -> dict:
        show_remain = bool(raw.get("showRemain"))
        merged: dict[str, dict] = {}
        for row in raw.get("courseResult", []):
            course = to_course(row, show_remain)
            same = merged.get(course["code"])
            if same is None:
                merged[course["code"]] = course
            else:  # 合授課程：同一個選課代號每位老師一列，合併成一筆
                known = {t["name"] for t in same["teachers"]}
                same["teachers"] += [t for t in course["teachers"] if t["name"] not in known]
        courses = list(merged.values())
        return {"yearsem": yearsem, "showRemain": show_remain, "count": len(courses), "courses": courses}


def to_course(row: dict, show_remain: bool = True) -> dict:
    """把課綱系統的一筆原始資料整理成前端好用的格式。"""
    name = html.unescape(row.get("courseName") or "").strip()
    if row.get("tea_mark") == "1":
        name += "(實習)"
    elif row.get("tea_mark") == "2":
        name += "(實驗)"

    class_name = (row.get("cla_cn") or "").strip()
    if row.get("designClass"):
        class_name += f"({row['designClass']})"

    capacity = _int(row.get("cour_person"))
    enrolled = _int(row.get("stdCount"))
    remain = max(capacity - enrolled, 0) if show_remain and capacity is not None and enrolled is not None else None

    teacher_url = None
    if row.get("emp_untcode") and row.get("emp_id"):
        token = base64.b64encode(f"{row['emp_untcode']}&{row['emp_id']}".encode()).decode()
        teacher_url = TEACHER_URL + token

    course_type = (row.get("cus_select_cn") or "").strip()
    return {
        "code": (row.get("selectno") or "").strip(),
        "name": name,
        "className": class_name,
        "type": course_type,
        "group": TYPE_GROUP.get(course_type, "elective"),
        "credit": _int(row.get("credit")) or 0,
        "teachers": [{"name": (row.get("tea_name") or "").strip(), "url": teacher_url}],
        "coTeaching": (row.get("tea_status") or "").strip() == "*",
        "placeTime": readable_place_time(row.get("placeTime")),
        "slots": slots_as_dicts(parse_place_time(row.get("placeTime"))),
        "capacity": capacity,
        "enrolled": enrolled,
        "remain": remain,
        "note": _plain_text(row.get("course_note")),
    }


def _plain_text(value: str | None) -> str:
    """備註欄有時候是跳脫過的 HTML（例如超連結），只留文字。"""
    if not value or not value.strip():
        return ""
    return BeautifulSoup(html.unescape(value), "lxml").get_text(" ", strip=True)


def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
