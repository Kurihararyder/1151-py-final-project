"""靜宜排班神器網頁版：streamlit run app.py"""
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import ga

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
files = st.file_uploader("e 校園匯出的課表 CSV，一人一檔，檔名就是姓名", type="csv", accept_multiple_files=True)
names, busy = [], []
for f in files:
    try:
        busy.append(ga.busy_from_csv(f))
        names.append(Path(f.name).stem)
    except Exception as e:
        st.error(f"{f.name} 不是 e 校園課表格式：{e}")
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
