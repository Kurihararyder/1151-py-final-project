"""靜宜課綱查詢系統（公開、免登入）：照網頁送出查詢的方式取課程，並把「時間地點」轉成星期、小時。"""
import html
import re

import pandas as pd
import requests

BASE = "https://mypu.pu.edu.tw/Framework/Academic/CourseCatalogSys/"
COLS = {"selectno": "選課代號", "cla_cn": "班級", "courseName": "課程名稱", "cus_select_cn": "修別",
        "credit": "學分", "tea_name": "授課教師", "placeTime": "時間地點"}
WEEK = "一二三四五六日"


def _session():
    s = requests.Session()
    s.headers.update({"X-Requested-With": "XMLHttpRequest", "Referer": BASE})  # 網頁的 jQuery 也會帶這兩個
    r = s.get(BASE, timeout=20)
    r.raise_for_status()
    return s, r.text


def _post(endpoint, **data):
    """跟網頁一樣：每次先拿 CSRF token 再 POST。"""
    s = _session()[0]
    data["csrf_token"] = s.get(BASE + "getCsrfToken", timeout=20).json()["csrf_token"]
    r = s.post(BASE + endpoint, data=data, timeout=60)
    r.raise_for_status()
    return r.json()


def form():
    """查詢頁所有下拉選單：{'weekand': {'': '不限', '1': '星期一', …}, 'fullYearsem': {'1151': '115-1學期', …}, …}"""
    page = _session()[1]
    return {sid: {v: html.unescape(t) for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>\s*([^<]*?)\s*<', body)}
            for sid, body in re.findall(r'<select[^>]*id="(\w+)"[^>]*>(.*?)</select>', page, re.S)}


def units(sem):
    return {"": "不限"} | {u["dep1"]: html.unescape(u["offerUnitName"]) for u in _post("fetchOfferUnit", fullYearsem=sem)}


def classes(sem, unit):
    return {"": "不限"} | {c["class"] + c["team"]: c["cla_cn"] for c in _post("fetchOfferClass", fullYearsem=sem, offerUnit=unit)}


def search(**criteria):
    """欄位同網頁表單（fullYearsem, selectionCode, weekand, classHour, courseBuilding, courseType, courseName, teaName,
    offerUnit, offerClass, category, language）；跟網頁一樣只送有填的欄位。"""
    rows = _post("fullSearch", **{k: v for k, v in criteria.items() if v})["courseResult"]
    return pd.DataFrame(rows, columns=list(COLS)).rename(columns=COLS).fillna("").map(html.unescape)


def slots(place_time):
    """'一  5：格倫108; 6、 7：格倫127' → [(0, 13), (0, 14), (0, 15)]。星期 0=一；第 1-4 節 = 8-11 點，中午(99) = 12 點，第 5-13 節 = 13-21 點。"""
    out, day = [], None
    for seg in re.split(r";|<br>", html.unescape(place_time)):
        m = re.match(r"\s*([一二三四五六日]?)([\d、\s]+)：", seg)
        if m and (m[1] or day is not None):  # 沒寫星期的段落沿用前一段的星期
            day = WEEK.index(m[1]) if m[1] else day
            out += [(day, p + 7 if p <= 4 else 12 if p == 99 else p + 8) for p in map(int, re.findall(r"\d+", m[2]))]
    return out
