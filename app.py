"""靜宜大學預排課系統：Flask 伺服器。

執行：python app.py，然後打開 http://localhost:5000（換埠：PORT=5001 python app.py）
"""

from __future__ import annotations

import csv
import io
import os
import re
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request

from pu_course import CatalogError, CourseCatalog, PlanStore, SeatsChecker, SeatsError, find_conflicts
from pu_course.catalog import FILTER_FIELDS
from pu_course.timeslot import PERIOD_TIMES

ROOT = Path(__file__).resolve().parent

app = Flask(__name__)
app.json.ensure_ascii = False

catalog = CourseCatalog()
seats = SeatsChecker()
plans = PlanStore(ROOT / "data" / "plans")


@app.errorhandler(CatalogError)
@app.errorhandler(SeatsError)
def upstream_error(exc):
    return jsonify(error=str(exc)), 502


@app.errorhandler(ValueError)
def bad_request(exc):
    return jsonify(error=str(exc)), 400


@app.get("/")
def index():
    return render_template("index.html")


# ---------- 查詢條件 ----------

@app.get("/api/options")
def options():
    times = {p: {"start": a, "end": b} for p, (a, b) in PERIOD_TIMES.items()}
    return jsonify({**catalog.options(), "periodTimes": times})


@app.get("/api/units")
def units():
    return jsonify(catalog.offer_units(request.args.get("yearsem", "")))


@app.get("/api/classes")
def classes():
    return jsonify(catalog.offer_classes(request.args.get("yearsem", ""), request.args.get("unit", "")))


# ---------- 查詢課程 ----------

@app.post("/api/search")
def search():
    filters = request.get_json(silent=True) or {}
    conditions = [k for k in FILTER_FIELDS if k not in ("fullYearsem", "category") and str(filters.get(k, "")).strip()]
    if not conditions and str(filters.get("category", "1")) == "1":
        raise ValueError("請至少填寫一項查詢條件")
    if len(str(filters.get("courseName", ""))) > 50 or len(str(filters.get("teaName", ""))) > 20:
        raise ValueError("文字太長，請輸入短一點再查詢")
    return jsonify(catalog.search(filters))


@app.get("/api/quick")
def quick():
    keyword = request.args.get("q", "").strip()
    if not keyword:
        raise ValueError("請輸入課程或老師名稱")
    if len(keyword) > 50:
        raise ValueError("文字太長，請輸入短一點再查詢")
    return jsonify(catalog.quick_search(request.args.get("yearsem", ""), keyword))


@app.post("/api/courses/by-code")
def courses_by_code():
    body = request.get_json(silent=True) or {}
    codes = list(dict.fromkeys(str(c).strip() for c in body.get("codes", []) if str(c).strip()))
    if not codes:
        raise ValueError("請輸入選課代號")
    if len(codes) > 20:
        raise ValueError("一次最多加 20 門課")
    bad = [c for c in codes if not re.fullmatch(r"\d{4}", c)]
    if bad:
        raise ValueError(f"選課代號是 4 位數字：{'、'.join(bad)}")
    return jsonify(catalog.by_codes(str(body.get("yearsem", "")), codes))


# ---------- 即時餘額（alcat.pu.edu.tw） ----------

@app.get("/api/seats/phase")
def seats_phase():
    return jsonify(seats.phase())


@app.post("/api/seats")
def seats_many():
    body = request.get_json(silent=True) or {}
    codes = body.get("codes", [])
    if not isinstance(codes, list) or len(codes) > 40:
        raise ValueError("一次最多查 40 門課")
    codes = [str(c) for c in codes]
    # 修課人數查詢只有目前這個學期；別的學期同一個代號是另一門課，不能拿來用
    try:
        current = seats.phase()
    except SeatsError:
        current = {"yearsem": ""}
    yearsem = str(body.get("yearsem", ""))
    if yearsem and current["yearsem"] and yearsem != current["yearsem"]:
        message = f"即時人數只查得到{current['term']}"
        return jsonify([{"code": c, "found": False, "message": message} for c in codes])
    return jsonify(seats.check_many(codes))


# ---------- 方案存檔 ----------

@app.get("/api/plans")
def plan_list():
    return jsonify(plans.list())


@app.get("/api/plans/<name>")
def plan_load(name):
    try:
        return jsonify(plans.load(name))
    except FileNotFoundError:
        return jsonify(error=f"找不到方案「{name}」"), 404


@app.post("/api/plans")
def plan_save():
    body = request.get_json(silent=True) or {}
    courses = body.get("courses", [])
    plan = plans.save(str(body.get("name", "")), str(body.get("yearsem", "")), courses, find_conflicts(courses))
    return jsonify(plan)


@app.delete("/api/plans/<name>")
def plan_delete(name):
    plans.delete(name)
    return jsonify(ok=True)


@app.post("/api/export.csv")
def export_csv():
    body = request.get_json(silent=True) or {}
    out = io.StringIO()
    out.write("﻿")  # 讓 Excel 正確顯示中文
    writer = csv.writer(out)
    writer.writerow(["選課代號", "課程名稱", "上課班級", "修別", "學分", "授課教師", "時間地點"])
    for c in body.get("courses", []):
        teachers = "、".join(t.get("name", "") for t in c.get("teachers", []))
        writer.writerow([c.get("code"), c.get("name"), c.get("className"), c.get("type"),
                         c.get("credit"), teachers, c.get("placeTime")])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=schedule.csv"})


if __name__ == "__main__":
    # PORT：5000 被占用時換一個埠。
    # HOST：WSL 裡的伺服器 Windows 瀏覽器連不到時，改成 0.0.0.0。
    # 只有在本機（127.0.0.1）才開 debug，對外開放時關掉，避免別人透過錯誤頁執行程式碼。
    host = os.environ.get("HOST", "127.0.0.1")
    app.run(host=host, port=int(os.environ.get("PORT", 5000)), debug=host in ("127.0.0.1", "localhost"))
