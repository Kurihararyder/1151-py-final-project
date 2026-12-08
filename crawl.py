"""命令列爬蟲：不開網頁也能抓課程和即時餘額。

    python crawl.py courses 1151                  整學期課程存成 data/courses_1151.json 和 .csv
    python crawl.py courses 1151 --unit 72        只抓資工系開的課
    python crawl.py courses 1151 --name 程式       課程名稱有「程式」的課
    python crawl.py seats 0793 0800               查即時修課人數
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from pu_course import CourseCatalog, SeatsChecker

DATA = Path(__file__).resolve().parent / "data"


def crawl_courses(args: argparse.Namespace) -> None:
    filters = {"fullYearsem": args.yearsem, "offerUnit": args.unit or "", "courseName": args.name or "",
               "teaName": args.teacher or ""}
    print(f"抓取 {args.yearsem} 學期課程中…", file=sys.stderr)
    result = CourseCatalog().search(filters)
    courses = result["courses"]

    DATA.mkdir(exist_ok=True)
    stem = DATA / f"courses_{args.yearsem}"
    stem.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with stem.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["選課代號", "課程名稱", "上課班級", "修別", "學分", "授課教師", "時間地點", "人數上限", "修課人數", "餘額"])
        for c in courses:
            writer.writerow([c["code"], c["name"], c["className"], c["type"], c["credit"],
                             "、".join(t["name"] for t in c["teachers"]), c["placeTime"],
                             c["capacity"], c["enrolled"], c["remain"]])

    print(f"共 {len(courses)} 門課，已存到 {stem}.json 和 {stem}.csv")


def crawl_seats(args: argparse.Namespace) -> None:
    checker = SeatsChecker()
    print(checker.phase()["phase"])
    for r in checker.check_many(args.codes):
        if not r["found"]:
            print(f"{r['code']}  {r['message']}")
        elif r["kind"] == "enrolled":
            print(f"{r['code']}  {r['name']}  上限 {r['capacity']}  已選 {r['enrolled']}  餘額 {r['remain']}")
        else:  # 初選階段只有登記人數
            wishes = f"  各志願 {r['wishes']}" if r["kind"] == "wishes" else ""
            print(f"{r['code']}  {r['name']}  上限 {r['capacity']}  登記 {r['registered']}{wishes}")


def main() -> None:
    parser = argparse.ArgumentParser(description="靜宜大學課程爬蟲")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("courses", help="抓課綱查詢系統的課程")
    p.add_argument("yearsem", help="學期代碼，例如 1151 是 115-1 學期")
    p.add_argument("--unit", help="開課單位代碼，例如 72 是資工系")
    p.add_argument("--name", help="課程名稱關鍵字")
    p.add_argument("--teacher", help="授課教師姓名")
    p.set_defaults(run=crawl_courses)

    p = sub.add_parser("seats", help="查即時修課人數")
    p.add_argument("codes", nargs="+", help="選課代號（4 碼）")
    p.set_defaults(run=crawl_seats)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
