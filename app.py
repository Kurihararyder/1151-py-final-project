"""靜宜排班神器網頁版：streamlit run app.py"""
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import streamlit as st

import ga
import pu

PERIODS = {"": "不限"} | {p: "中午" if p == "99" else f"第{p}節" for p in "1 2 3 4 99 5 6 7 8 9 10 11 12 13".split()}
search = st.cache_data(ttl=3600, show_spinner="查詢中…")(pu.search)
semesters = st.cache_data(ttl=86400)(pu.semesters)
st.session_state.setdefault("seen", {})    # 查過的課：標籤 → (課名, 時間地點)
st.session_state.setdefault("people", {})  # 用勾選課程建立的人：姓名 → busy


def add_picked():
    f = st.session_state.found.iloc[st.session_state[f"res{st.session_state.n}"].selection.rows]
    labels = f["選課代號"] + " " + f["課程名稱"] + "｜" + f["時間地點"]
    st.session_state.seen.update(zip(labels, zip(f["課程名稱"], f["時間地點"])))
    st.session_state.cart = list(dict.fromkeys(st.session_state.get("cart", []) + labels.tolist()))


def catalog():
    try:
        sems = semesters()
    except requests.RequestException as e:
        return st.error(f"連不到靜宜課綱系統：{e}")
    c = st.columns(6)
    q = dict(fullYearsem=c[0].selectbox("學期別", list(sems), format_func=sems.get),
             selectionCode=c[1].text_input("選課代號", max_chars=10),
             weekand=c[2].selectbox("星期", ["", *"1234567"], format_func=lambda v: f"星期{pu.WEEK[int(v) - 1]}" if v else "不限"),
             classHour=c[3].selectbox("節次", list(PERIODS), format_func=PERIODS.get),
             courseName=c[4].text_input("課程名稱", max_chars=50),
             teaName=c[5].text_input("授課教師", max_chars=20))
    if st.button("送出查詢"):
        if not any(v for k, v in q.items() if k != "fullYearsem"):
            st.warning("學期以外至少要填一個條件（課綱系統的規定）。")
        else:
            try:
                st.session_state.found = search(**q)
                st.session_state.n = st.session_state.get("n", 0) + 1  # 新查詢用新的表格 key，勾選才不會沿用上一次的列號
            except (requests.RequestException, ValueError, KeyError) as e:
                st.error(f"查詢失敗：{e}")
    if "found" in st.session_state:
        st.caption(f"{len(st.session_state.found)} 筆，勾選左邊的框再按「加入預選」，可以換條件再查、繼續加。")
        st.dataframe(st.session_state.found, on_select="rerun", selection_mode="multi-row", hide_index=True, key=f"res{st.session_state.n}")
        st.button("➕ 勾選的課加入預選", on_click=add_picked)
    cart = st.multiselect("預選課程（按 × 移除）", list(st.session_state.seen), key="cart")
    cells = {}
    for label in cart:
        name, place_time = st.session_state.seen[label]
        for k in pu.slots(place_time):
            cells.setdefault(k, []).append(name)
    if not cells:
        return
    clash = [f"星期{pu.WEEK[d]} {h:02d}:10" for (d, h), v in cells.items() if len(v) > 1]
    if clash:
        st.warning("衝堂：" + "、".join(clash))
    table = pd.DataFrame("", index=[f"{h:02d}:10" for h in range(8, 22)], columns=[f"星期{d}" for d in pu.WEEK])
    for (d, h), v in cells.items():
        table.iat[h - 8, d] = "、".join(v)
    st.dataframe(table)
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    who = c1.text_input("這是誰的課表？")
    if c2.button("加入排班人員", disabled=not who):
        b = np.zeros((7, 24), bool)
        b[tuple(np.array(list(cells)).T)] = True
        st.session_state.people[who] = b[:5]


st.set_page_config("靜宜排班神器", "🧬", layout="wide")
st.title("🧬 靜宜大學自動排班神器")
st.caption("基因演算法：先隨機產生一群班表，衝突少的留下來交配、突變，一代代演化出衝突最少的班表。")

with st.sidebar:
    st.header("排班設定")
    h0, h1 = st.slider("排班時段（幾點那一節）", 8, 20, (8, 17))
    K = st.slider("每班人數", 1, 4, 2)
    n_demo = st.slider("示範人員數", 0, 20, 10, help="用隨機課表的假人員，沒課表檔也能示範")
    st.header("演化參數")
    pop_size = st.slider("族群大小", 50, 1000, 200, 50)
    gens = st.slider("世代數", 50, 2000, 500, 50)
    pm = st.slider("突變率", 0.0, 0.1, 0.02, 0.005)
H = h1 - h0 + 1
times = [f"{h:02d}:10" for h in range(h0, h1 + 1)]

st.subheader("① 匯入課表")
tab_csv, tab_pu = st.tabs(["上傳課表 CSV", "從靜宜課綱系統勾選"])
files = tab_csv.file_uploader("e 校園匯出的課表 CSV，一人一檔，檔名就是姓名", type="csv", accept_multiple_files=True)
with tab_pu:
    catalog()
names, busy = [], []
for f in files:
    try:
        busy.append(ga.busy_from_csv(f))
        names.append(Path(f.name).stem)
    except Exception as e:
        st.error(f"{f.name} 不是 e 校園課表格式：{e}")
names += list(st.session_state.people)
busy += list(st.session_state.people.values())
busy += list(ga.demo(n_demo))
names += [f"示範{i + 1}" for i in range(n_demo)]
if not names:
    st.info("請上傳課表，或在側欄加入示範人員。")
    st.stop()
busy = np.array(busy)[:, :, h0:h1 + 1]  # [人, 星期, 時段]

st.subheader("② 人員與老手")
c1, c2 = st.columns([1, 2])
people = c1.data_editor(pd.DataFrame({"姓名": names, "老手": [i % 3 == 0 for i in range(len(names))]}),
                        disabled=["姓名"], hide_index=True)
c1.caption("每班至少要有一位老手帶新手；都不勾就不檢查這條。")
free = pd.DataFrame((~busy).sum(0).T, index=times, columns=[f"星期{d}" for d in ga.DAYS])
c2.dataframe(free.style.background_gradient("RdYlGn", vmin=0, vmax=len(names)))
c2.caption("每個時段沒課的人數")

st.subheader("③ 預選固定班（選填）")
locks = st.data_editor(pd.DataFrame(columns=["姓名", "星期", "時段"]), num_rows="dynamic", hide_index=True,
                       column_config={"姓名": st.column_config.SelectboxColumn(options=names),
                                      "星期": st.column_config.SelectboxColumn(options=ga.DAYS),
                                      "時段": st.column_config.SelectboxColumn(options=times)})
locks = locks.dropna().drop_duplicates()
locks = pd.DataFrame({"s": locks["星期"].map(ga.DAYS.index) * H + locks["時段"].map(times.index),
                      "p": locks["姓名"].map(names.index)})
locks.insert(1, "k", locks.groupby("s").cumcount())
if (locks.k >= K).any():
    st.warning("有時段的預選人數超過每班人數，多出來的已忽略。")

st.subheader("④ 演化")
if st.button("🚀 開始演化", type="primary"):
    with st.spinner("演化中…"):
        best, hist = ga.evolve(busy.reshape(len(names), -1), people["老手"].to_numpy(bool), K, H,
                               locks[locks.k < K].to_numpy(), pop_size, gens, pm)
    load = pd.Series(np.bincount(best.ravel(), minlength=len(names)), index=names, name="班數")
    st.session_state.result = ga.to_table(best, names, H, h0), load, hist  # 存起來，按下載重跑頁面時才不會消失

if "result" in st.session_state:
    table, load, hist = st.session_state.result
    for col, label, first, last in zip(st.columns(4), ["上課衝突", "連上兩班", "缺老手", "重複排人"], hist[0], hist[-1]):
        col.metric(label, int(last), int(last) - int(first), delta_color="inverse")
    st.pyplot(ga.plot(hist))
    c1, c2 = st.columns([4, 1])
    c1.dataframe(table)
    c2.dataframe(load)
    st.download_button("📥 下載 Excel 班表", ga.to_excel(table, load), "班表.xlsx")
