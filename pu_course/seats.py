"""即時修課人數爬蟲。

網址：https://alcat.pu.edu.tw/choice/q_person.php
表單只有一個欄位 selectno（選課代號），POST 之後回傳一張小表格。
表格內容會隨選課階段改變：

- 一階（初選）一般課程：人數上限、一階加選人數（只是登記，還要經過優先權排序）
- 一階（初選）通識：人數上限、一階第 1～10 志願各有幾個人
- 加退選：人數上限、修課人數（「人數餘額」那一列被學校註解掉了，所以自己算）

這個網站只查得到「目前這個學期」，查詢首頁會寫「目前查詢年度為 115下學期第一階段」。
選課代號每學期會重新編，所以別的學期不能拿這裡的數字。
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
TERM_PATTERN = re.compile(r"(\d{2,3})\s*([上下])學期")
STAGE_PATTERN = re.compile(r"第.階段（[^）]*）")
REGISTER_ROW = re.compile(r"^.階加選人數$")
WISH_ROW = re.compile(r"^.階第(\d+)志願$")


class SeatsError(RuntimeError):
    pass


class SeatsChecker:
    def __init__(self, timeout: float = 15, cache_seconds: int = 60, workers: int = 4):
        self.timeout = timeout
        self.cache_seconds = cache_seconds
        self.workers = workers
        self._cache: dict[str, tuple[float, dict]] = {}
        self._phase: tuple[float, dict] | None = None

    def phase(self) -> dict:
        """目前開放查詢的學期和階段，例如 {"phase": "115下學期第一階段", "yearsem": "1152"}。"""
        if self._phase and time.time() - self._phase[0] < 300:
            return self._phase[1]
        try:
            r = requests.get(SEATS_URL, headers={"User-Agent": USER_AGENT}, timeout=self.timeout)
            r.raise_for_status()
        except requests.RequestException as exc:
            raise SeatsError(f"連不上修課人數查詢：{exc}") from exc
        font = BeautifulSoup(r.text, "lxml").find("font", color=re.compile("#ff0000", re.I))
        text = font.get_text(strip=True) if font else ""
        term = TERM_PATTERN.search(text)
        info = {"phase": text, "yearsem": yearsem_of(text), "term": term.group(0) if term else ""}
        self._phase = (time.time(), info)
        return info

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


def yearsem_of(text: str) -> str:
    """「115下學期第一階段」→「1152」；看不懂就回傳空字串。"""
    m = TERM_PATTERN.search(text)
    return f"{m.group(1)}{1 if m.group(2) == '上' else 2}" if m else ""


def parse_seats_page(code: str, page: str) -> dict:
    """回傳的 kind 說明數字的意思：
    enrolled  加退選階段，enrolled 是已選上的人數，remain 是餘額
    registered 初選階段，registered 是登記人數，還沒排序，不是選上的人數
    wishes    通識初選，wishes 是第 1～N 志願各幾人，registered 是加總
    """
    soup = BeautifulSoup(page, "lxml")
    headings = [h.get_text(strip=True) for h in soup.find_all("h2")]
    if any("不存在" in h for h in headings):
        return {"code": code, "found": False, "message": "選課代號不存在"}

    cells: dict[str, int] = {}
    for tr in soup.find_all("tr"):
        tds = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(tds) == 2 and tds[1].lstrip("-").isdigit():
            cells[tds[0]] = int(tds[1])

    capacity = cells.get("人數上限")
    if capacity is None:
        return {"code": code, "found": False, "message": "目前不開放查詢"}

    stage = STAGE_PATTERN.search(soup.get_text(" ", strip=True))
    result = {
        "code": code,
        "found": True,
        "name": next((h.split("：", 1)[1] for h in headings if h.startswith("科目名稱")), ""),
        "stage": stage.group(0) if stage else "",
        "capacity": capacity,
    }

    if "修課人數" in cells:
        enrolled = cells["修課人數"]
        return {**result, "kind": "enrolled", "enrolled": enrolled, "remain": max(capacity - enrolled, 0)}

    wishes = sorted((int(m.group(1)), n) for label, n in cells.items() if (m := WISH_ROW.match(label)))
    if wishes:
        counts = [n for _, n in wishes]
        return {**result, "kind": "wishes", "wishes": counts, "registered": sum(counts)}

    registered = next((n for label, n in cells.items() if REGISTER_ROW.match(label)), None)
    if registered is not None:
        return {**result, "kind": "registered", "registered": registered}

    return {"code": code, "found": False, "message": "看不懂這個階段的人數表"}
