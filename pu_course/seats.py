"""即時修課人數爬蟲。

網址：https://alcat.pu.edu.tw/choice/q_person.php
表單只有一個欄位 selectno（選課代號），POST 之後回傳一張小表格：
人數上限、修課人數；「人數餘額」那一列被學校註解掉了，所以自己算。
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from bs4 import BeautifulSoup

SEATS_URL = "https://alcat.pu.edu.tw/choice/q_person.php"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36"
CODE_PATTERN = re.compile(r"^[0-9A-Za-z]{4}$")


class SeatsError(RuntimeError):
    pass


class SeatsChecker:
    def __init__(self, timeout: float = 15, cache_seconds: int = 60, workers: int = 4):
        self.timeout = timeout
        self.cache_seconds = cache_seconds
        self.workers = workers
        self._cache: dict[str, tuple[float, dict]] = {}

    def phase(self) -> str:
        """目前開放查詢的階段，例如「115上學期第三階段（加退選）」。"""
        try:
            r = requests.get(SEATS_URL, headers={"User-Agent": USER_AGENT}, timeout=self.timeout)
            r.raise_for_status()
        except requests.RequestException as exc:
            raise SeatsError(f"連不上修課人數查詢：{exc}") from exc
        font = BeautifulSoup(r.text, "lxml").find("font", color=re.compile("#ff0000", re.I))
        return font.get_text(strip=True) if font else ""

    def check(self, code: str) -> dict:
        code = code.strip()
        if not CODE_PATTERN.match(code):
            return {"code": code, "found": False, "message": "選課代號是 4 碼"}
        hit = self._cache.get(code)
        if hit and time.time() - hit[0] < self.cache_seconds:
            return hit[1]
        try:
            r = requests.post(SEATS_URL, data={"selectno": code},
                              headers={"User-Agent": USER_AGENT}, timeout=self.timeout)
            r.raise_for_status()
        except requests.RequestException as exc:
            raise SeatsError(f"連不上修課人數查詢：{exc}") from exc
        result = parse_seats_page(code, r.text)
        result["checkedAt"] = time.strftime("%H:%M:%S")
        self._cache[code] = (time.time(), result)
        return result

    def check_many(self, codes: list[str]) -> list[dict]:
        unique = list(dict.fromkeys(c.strip() for c in codes if c.strip()))

        def safe(code: str) -> dict:
            try:
                return self.check(code)
            except SeatsError as exc:
                return {"code": code, "found": False, "message": str(exc)}

        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            return list(pool.map(safe, unique))


def parse_seats_page(code: str, page: str) -> dict:
    soup = BeautifulSoup(page, "lxml")
    headings = [h.get_text(strip=True) for h in soup.find_all("h2")]
    if any("不存在" in h for h in headings):
        return {"code": code, "found": False, "message": "選課代號不存在"}

    cells: dict[str, int] = {}
    for tr in soup.find_all("tr"):
        tds = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(tds) == 2 and tds[1].lstrip("-").isdigit():
            cells[tds[0]] = int(tds[1])

    capacity, enrolled = cells.get("人數上限"), cells.get("修課人數")
    if capacity is None or enrolled is None:
        return {"code": code, "found": False, "message": "目前不開放查詢"}

    name = next((h.split("：", 1)[1] for h in headings if h.startswith("科目名稱")), "")
    return {
        "code": code,
        "found": True,
        "name": name,
        "capacity": capacity,
        "enrolled": enrolled,
        "remain": max(capacity - enrolled, 0),
    }
