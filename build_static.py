"""做出可以放上 GitHub Pages 的靜態版本。

GitHub Pages 只能放檔案、不能跑 Python，瀏覽器也不能直接連學校網站（跨網域會被擋），
所以改成「先爬好、存成 JSON」：

    python build_static.py            # 輸出到 site/，用 python -m http.server -d site 預覽

做了哪些事：
1. 爬整學期的課程（一次 fullSearch 就拿得到全部）。
2. 查詢條件裡的下拉選單（星期、節次、大樓、修別、課程種類、語言、開課單位、開課班級），
   每個選項都到課綱系統查一次，記下「選這個選項會出現哪些課」。
   網頁上篩選時只要取交集，結果就和課綱系統一模一樣。
   開課班級有八百多個，很花時間，所以這部分存在 .cache/ 裡，20 小時內重跑直接沿用；
   其他選項只要一百多次查詢，每次都重查，學校改了上課時間當天就會跟上。
3. 目前開放的學期，到修課人數查詢抓每門課的人數（快照）。
4. 把網頁、CSS、JS、圖片複製到 site/，網頁改用 static-site.js 讀 JSON。

GitHub Actions（.github/workflows/pages.yml）每天自動跑這支程式並發布。
"""

from __future__ import annotations

import argparse
import json
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from flask import render_template

from app import app
from pu_course import CourseCatalog, SeatsChecker
from pu_course.timeslot import PERIOD_TIMES

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache" / "static-build"

# 每個選項都要查一次的下拉選單
INDEXED_FIELDS = ["weekand", "classHour", "courseBuilding", "courseType", "category", "language"]


def is_any(field: str, value: str) -> bool:
    """「不限」選項：課程種類的不限是 1，其他欄位是空字串（星期的 1 是星期一）。"""
    return value == "" or (field == "category" and value == "1")


def log(message: str) -> None:
    print(time.strftime("%H:%M:%S"), message, flush=True)


def dump(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


class Pool:
    """幾個執行緒各用一個 CourseCatalog（各自的 session），平行查詢但不要太多，免得打爆學校網站。"""

    def __init__(self, workers: int):
        self.workers = workers
        self._local = threading.local()

    def catalog(self) -> CourseCatalog:
        if not hasattr(self._local, "catalog"):
            self._local.catalog = CourseCatalog(cache_seconds=0)
        return self._local.catalog

    def codes(self, filters: dict) -> list[str]:
        result = self.catalog().search(filters)
        return sorted(c["code"] for c in result["courses"])

    def map(self, fn, items):
        with ThreadPoolExecutor(max_workers=self.workers) as ex:
            return list(ex.map(fn, items))


def build_index(pool: Pool, yearsem: str, options: dict) -> dict:
    """星期、節次、大樓、修別、課程種類、語言、開課單位：約 150 次查詢，每次建置都重查，
    學校改了上課時間或語言標記，展示版當天就會跟上。回傳 units、index。"""
    base = {"fullYearsem": yearsem}
    jobs = [(field, o["value"]) for field in INDEXED_FIELDS for o in options[field] if not is_any(field, o["value"])]
    log(f"{yearsem}：查 {len(jobs)} 個一般選項")
    found = pool.map(lambda job: pool.codes({**base, job[0]: job[1]}), jobs)
    index: dict[str, dict[str, list[str]]] = {field: {} for field in INDEXED_FIELDS + ["offerUnit"]}
    for (field, value), codes in zip(jobs, found):
        index[field][value] = codes

    units = list({u["value"]: u for u in pool.catalog().offer_units(yearsem)}.values())
    log(f"{yearsem}：查 {len(units)} 個開課單位")
    for unit, codes in zip(units, pool.map(lambda u: pool.codes({**base, "offerUnit": u["value"]}), units)):
        index["offerUnit"][unit["value"]] = codes
    return {"units": units, "index": index}


def build_class_index(pool: Pool, yearsem: str, units: list[dict]) -> dict:
    """開課班級要查八百多次，結果另外快取。回傳 classes（下拉選單）和 offerClass 索引。"""
    base = {"fullYearsem": yearsem}
    classes = dict(zip([u["value"] for u in units], pool.map(lambda u: pool.catalog().offer_classes(yearsem, u["value"]), units)))
    pairs = [(unit, c["value"]) for unit, rows in classes.items() for c in rows]
    log(f"{yearsem}：查 {len(pairs)} 個開課班級（比較久）")
    done = [0]

    def by_class(pair):
        codes = pool.codes({**base, "offerUnit": pair[0], "offerClass": pair[1]})
        done[0] += 1
        if done[0] % 100 == 0:
            log(f"  {done[0]}/{len(pairs)}")
        return codes

    offer_class = dict(zip([value for _, value in pairs], pool.map(by_class, pairs)))
    return {"classes": classes, "offerClass": offer_class}


def cached_class_index(pool: Pool, yearsem: str, units: list[dict], max_age_hours: float) -> dict:
    path = CACHE / f"{yearsem}-classes.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        age = (time.time() - data.get("builtAt", 0)) / 3600
        if age < max_age_hours:
            log(f"{yearsem}：開課班級沿用 {age:.1f} 小時前的索引（{path.relative_to(ROOT)}）")
            return data
    data = {"builtAt": time.time(), **build_class_index(pool, yearsem, units)}
    dump(path, data)
    return data


def build_semester(pool: Pool, yearsem: str, options: dict, class_hours: float) -> dict:
    catalog = pool.catalog()
    raw = catalog._post("fullSearch", {"fullYearsem": yearsem, "category": "1"})
    courses = catalog._normalise(raw, yearsem)["courses"]
    # 課程名稱後面會加「(實驗)」之類的標記，查詢時要比對原本的名稱
    raw_names = {r["selectno"]: r.get("courseName", "") for r in raw.get("courseResult", [])}
    for c in courses:
        if raw_names.get(c["code"], c["name"]) != c["name"]:
            c["baseName"] = raw_names[c["code"]]
    log(f"{yearsem}：{len(courses)} 門課")
    basic = build_index(pool, yearsem, options)
    by_class = cached_class_index(pool, yearsem, basic["units"], class_hours)
    basic["index"]["offerClass"] = by_class["offerClass"]
    return {"yearsem": yearsem, "courses": courses, "units": basic["units"], "classes": by_class["classes"], "index": basic["index"]}


def build_seats(yearsem: str, codes: list[str], workers: int) -> dict:
    checker = SeatsChecker(workers=workers)
    log(f"{yearsem}：查 {len(codes)} 門課的修課人數")
    rows = checker.check_many(codes)
    seats = {r["code"]: {k: v for k, v in r.items() if k not in ("code", "checkedAt")} for r in rows}
    return seats


def render_page(built_at: str) -> str:
    with app.test_request_context():
        page = render_template("index.html", static_site=True, built_at=built_at)
    # GitHub Pages 的網址在 /專案名稱/ 底下，路徑要改成相對的
    return page.replace('="/static/', '="static/')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="site", help="輸出資料夾（預設 site）")
    parser.add_argument("--semesters", nargs="*", help="要做的學期，例如 1152 1151；預設最新兩個學期")
    parser.add_argument("--workers", type=int, default=3, help="同時查詢幾個（預設 3，別開太多）")
    parser.add_argument("--class-hours", type=float, default=20, help="開課班級索引幾小時內沿用（預設 20，其他選項每次都重查）")
    parser.add_argument("--no-seats", action="store_true", help="不抓修課人數")
    args = parser.parse_args()

    out = ROOT / args.out
    pool = Pool(args.workers)
    options = pool.catalog().options()
    semesters = args.semesters or [o["value"] for o in options["fullYearsem"] if o["label"].endswith("學期")][:2]
    built_at = time.strftime("%Y-%m-%d %H:%M")

    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(ROOT / "static", out / "static")

    labels = {o["value"]: o["label"] for o in options["fullYearsem"]}
    for yearsem in semesters:
        dump(out / "data" / f"{yearsem}.json", build_semester(pool, yearsem, options, args.class_hours))

    seats_info = {"phase": "", "yearsem": "", "term": "", "seats": {}}
    if not args.no_seats:
        phase = SeatsChecker().phase()
        seats_info.update(phase)
        if phase["yearsem"] in semesters:
            data = json.loads((out / "data" / f"{phase['yearsem']}.json").read_text(encoding="utf-8"))
            seats_info["seats"] = build_seats(phase["yearsem"], [c["code"] for c in data["courses"]], args.workers)
    seats_info["checkedAt"] = time.strftime("%m/%d %H:%M")
    dump(out / "data" / "seats.json", seats_info)

    times = {p: {"start": a, "end": b} for p, (a, b) in PERIOD_TIMES.items()}
    site_options = {**options, "fullYearsem": [{"value": s, "label": labels.get(s, s)} for s in semesters], "periodTimes": times}
    dump(out / "data" / "options.json", {**site_options, "builtAt": built_at})
    (out / "index.html").write_text(render_page(built_at), encoding="utf-8")
    log(f"完成：{out}（{sum(f.stat().st_size for f in out.rglob('*') if f.is_file()) // 1024} KB）")


if __name__ == "__main__":
    main()
