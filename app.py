"""靜宜排班神器網頁版：streamlit run app.py"""
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import streamlit as st
from matplotlib.colors import LinearSegmentedColormap

import ga
import pu

# 查詢條件：跟課綱查詢頁同排、同順序。在 TEXT 裡的是文字框（提示字, 字數上限），其他是下拉選單
FORM = [[("fullYearsem", "學期別"), ("selectionCode", "選課代號"), ("weekand", "星期"), ("classHour", "節次"),
         ("courseBuilding", "大樓"), ("courseType", "修別")],
        [("courseName", "課程名稱"), ("teaName", "授課教師")],
        [("offerUnit", "開課單位"), ("offerClass", "開課班級"), ("category", "課程種類"), ("language", "語言")]]
TEXT = {"selectionCode": ("輸入代號", 10), "courseName": ("輸入查詢課程", 50), "teaName": ("輸入查詢教師", 20)}
WARM, TEAL = "#f4dccd", "#dcebe7"  # 衝突／缺人用暖色，有排課／班用淡青綠
FREE_CMAP = LinearSegmentedColormap.from_list("free", ["#e8b49a", "#f6f3ed", "#1d6b64"])  # 人少偏橘、人多偏青綠
CSS = """<style>
[data-testid=stMainBlockContainer]{padding-top:2.5rem}
.hero{height:300px;border-radius:1rem;padding:2.25rem 2.5rem;margin-bottom:1.75rem;color:#fff;position:relative;
  display:flex;flex-direction:column;justify-content:flex-end;
  background:linear-gradient(90deg,rgba(12,38,36,.9),rgba(12,38,36,.6) 45%,rgba(12,38,36,0) 78%),
             url(app/static/campus.jpg) center 32%/cover}
.hero small{letter-spacing:.22em;font-size:.78rem;opacity:.8}
.hero .title{font:700 2.8rem/1.2 "Noto Serif TC","Songti TC","PMingLiU",serif;margin:.35rem 0 .6rem}
.hero p{max-width:32rem;margin:0;opacity:.9}
.hero .credit{position:absolute;right:1rem;bottom:.75rem;font-size:.7rem;padding:.1rem .5rem;border-radius:1rem;background:rgba(12,38,36,.45)}
.step{display:flex;gap:1rem;align-items:baseline;margin:0 0 .75rem}
.step span{font:700 2rem/1 "Noto Serif TC","Songti TC","PMingLiU",serif;color:#1d6b64}
.step b{font-size:1.3rem}
.step em{font-style:normal;color:#6b7472;font-size:.92rem;margin-left:.5rem}
[class*="st-key-step"]{background:#fff;padding:1.5rem 1.75rem;box-shadow:0 1px 2px rgba(31,42,43,.05),0 10px 30px rgba(31,42,43,.05)}
</style>"""
form = st.cache_data(ttl=86400, show_spinner=False)(pu.form)
units = st.cache_data(ttl=86400, show_spinner=False)(pu.units)
classes = st.cache_data(ttl=86400, show_spinner=False)(pu.classes)
search = st.cache_data(ttl=3600, show_spinner="查詢中…")(pu.search)
st.session_state.setdefault("seen", {})    # 查過的課：標籤 → (課名, 時間地點)
st.session_state.setdefault("people", {})  # 用勾選課程建立的人：姓名 → busy


def step(n, title, sub):
    st.html(f'<div class="step"><span>{n:02d}</span><div><b>{title}</b><em>{sub}</em></div></div>')


def clear_form():
    st.session_state.qid = st.session_state.get("qid", 0) + 1  # 換一組新的 key，所有欄位回到預設


def add_picked():
    f = st.session_state.found.iloc[st.session_state[f"res{st.session_state.n}"].selection.rows]
    labels = f["選課代號"] + " " + f["課程名稱"] + "｜" + f["時間地點"]
    st.session_state.seen.update(zip(labels, zip(f["課程名稱"], f["時間地點"])))
    st.session_state.cart = list(dict.fromkeys(st.session_state.get("cart", []) + labels.tolist()))


def cells_of(cart):
    """預選課程 → {(星期, 小時): [課名…]}"""
    cells = {}
    for label in cart:
        name, place_time = st.session_state.seen[label]
        for k in pu.slots(place_time):
            cells.setdefault(k, []).append(name)
    return cells


def add_person():
    b = np.zeros((7, 24), bool)
    for d, h in cells_of(st.session_state.cart):
        b[d, h] = True
    who = st.session_state.who.strip()
    st.session_state.people[who] = b[:5]
    st.session_state.cart, st.session_state.who = [], ""  # 清空，換下一個人
    st.toast(f"已把 {who} 加入排班", icon=":material/person_add:")


def catalog():
    try:
        opts = form()
    except (requests.RequestException, TypeError) as e:
        return st.error(f"連不到靜宜課綱系統：{e}")
    q, qid = {}, st.session_state.get("qid", 0)
    for row in FORM:
        for col, (k, label) in zip(st.columns(len(row)), row):
            if k in TEXT:
                q[k] = col.text_input(label, key=f"q{qid}_{k}", placeholder=TEXT[k][0], max_chars=TEXT[k][1])
                continue
            o = (units(q["fullYearsem"]) if k == "offerUnit" else
                 (classes(q["fullYearsem"], q["offerUnit"]) if q["offerUnit"] else {"": "請先選擇開課單位"}) if k == "offerClass"
                 else opts[k])
            q[k] = col.selectbox(label, list(o), format_func=o.get, key=f"q{qid}_{k}", disabled=k == "offerClass" and not q["offerUnit"])
    c = st.columns([4, 1, 1])
    c[1].button("清除條件", on_click=clear_form, width="stretch")
    if c[2].button("送出查詢", type="primary", icon=":material/search:", width="stretch"):
        if q["category"] == "1" and not any(v for k, v in q.items() if k not in ("fullYearsem", "category")):
            st.warning("學期以外至少要再選一個條件（課綱系統的規定）。")
        else:
            try:
                st.session_state.found = search(**q)
                st.session_state.n = st.session_state.get("n", 0) + 1  # 新查詢用新的表格 key，勾選才不會沿用上一次的列號
            except (requests.RequestException, ValueError, KeyError) as e:
                st.error(f"查詢失敗：{e}")
    if "found" in st.session_state:
        st.caption(f"找到 {len(st.session_state.found)} 門課。勾選左邊的框再按「加入預選」，可以換條件再查、繼續加。")
        st.dataframe(st.session_state.found, on_select="rerun", selection_mode="multi-row", hide_index=True, key=f"res{st.session_state.n}")
        st.button("加入預選", icon=":material/add:", on_click=add_picked)
    st.divider()
    cart = st.multiselect("預選課程", list(st.session_state.seen), key="cart", placeholder="還沒有預選課程，從上面勾選加入")
    cells = cells_of(cart)
    if cells:
        clash = [f"星期{pu.WEEK[d]} {h:02d}:10" for (d, h), v in cells.items() if len(v) > 1]
        if clash:
            st.warning("衝堂：" + "、".join(clash), icon=":material/warning:")
        table = pd.DataFrame("", index=[f"{h:02d}:10" for h in range(8, 22)], columns=[f"星期{d}" for d in pu.WEEK])
        for (d, h), v in cells.items():
            table.iat[h - 8, d] = "、".join(v)
        st.dataframe(table.style.map(lambda v: f"background-color:{WARM}" if "、" in v else f"background-color:{TEAL}" if v else ""))
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        c1.text_input("這是誰的課表？", key="who", placeholder="輸入姓名")
        c2.button("加入排班人員", icon=":material/person_add:", on_click=add_person, disabled=not st.session_state.who.strip(), width="stretch")


st.set_page_config("靜宜排班神器", ":material/calendar_month:", layout="wide")
st.html(CSS)
st.html('<div class="hero"><small>PROVIDENCE UNIVERSITY · 打工與值班排班</small><div class="title">靜宜排班神器</div>'
        '<p>從課綱系統勾選每個人的課，自動排出不衝堂、不連上兩班、每班都有老手帶的班表。</p>'
        '<span class="credit">照片：LegoLee</span></div>')

with st.container(border=True, key="step1"):
    step(1, "建立人員課表", "每個人勾選自己的課，或上傳 e 校園課表")
    tab_pu, tab_csv = st.tabs(["從靜宜課綱系統勾選", "上傳課表 CSV"])
    with tab_pu:
        catalog()
    files = tab_csv.file_uploader("e 校園匯出的課表 CSV，一人一檔，檔名就是姓名", type="csv", accept_multiple_files=True)
    names, busy = list(st.session_state.people), list(st.session_state.people.values())
    for f in files:
        try:
            busy.append(ga.busy_from_csv(f))
            names.append(Path(f.name).stem)
        except Exception as e:
            st.error(f"{f.name} 不是 e 校園課表格式：{e}")
    if names:
        st.markdown("**已加入排班**　" + " ".join(f":green-badge[{n}]" for n in names))

with st.container(border=True, key="step2"):
    step(2, "排班設定", "要排哪些時段、每班幾人、誰是老手")
    if not names:
        st.caption(":material/arrow_upward: 先在 01 加入至少一位排班人員，這裡就會出現設定。")
        st.stop()
    c1, c2 = st.columns(2)
    h0, h1 = c1.slider("排班時段（幾點那一節）", 8, 20, (8, 17))
    K = c2.slider("每班人數", 1, 4, 2)
    H = h1 - h0 + 1
    times = [f"{h:02d}:10" for h in range(h0, h1 + 1)]
    busy = np.array(busy)[:, :, h0:h1 + 1]  # [人, 星期, 時段]
    c1, c2 = st.columns([1, 2])
    people = c1.data_editor(pd.DataFrame({"姓名": names, "老手": False}), disabled=["姓名"], hide_index=True, width="stretch")
    c1.caption("勾選老手後，每班至少會有一位老手帶新手；都不勾就不檢查這條。")
    free = pd.DataFrame((~busy).sum(0).T, index=times, columns=[f"星期{d}" for d in ga.DAYS])
    c2.dataframe(free.style.background_gradient(FREE_CMAP, vmin=0, vmax=len(names)))
    c2.caption("每個時段沒課的人數，越橘越缺人")
    with st.expander("指定固定班（選填）", icon=":material/push_pin:"):
        locks = st.data_editor(pd.DataFrame(columns=["姓名", "星期", "時段"]), num_rows="dynamic", hide_index=True,
                               column_config={"姓名": st.column_config.SelectboxColumn(options=names),
                                              "星期": st.column_config.SelectboxColumn(options=ga.DAYS),
                                              "時段": st.column_config.SelectboxColumn(options=times)})
    locks = locks.dropna().drop_duplicates()
    locks = pd.DataFrame({"s": locks["星期"].map(ga.DAYS.index) * H + locks["時段"].map(times.index),
                          "p": locks["姓名"].map(names.index)})
    locks.insert(1, "k", locks.groupby("s").cumcount())
    if (locks.k >= K).any():
        st.warning("有時段指定的人數超過每班人數，多出來的已忽略。")

with st.container(border=True, key="step3"):
    step(3, "自動排班", "按下開始，幾秒內排出衝突最少的班表")
    c1, c2, _ = st.columns([1, 1, 3])
    run = c1.button("開始排班", type="primary", icon=":material/play_arrow:", width="stretch")
    with c2.popover("演算法參數", icon=":material/tune:", width="stretch"):
        pop_size = st.slider("族群大小", 50, 1000, 200, 50)
        gens = st.slider("世代數", 50, 2000, 500, 50)
        pm = st.slider("突變率", 0.0, 0.1, 0.02, 0.005)
    if run:
        with st.spinner("排班中…"):
            best, hist = ga.evolve(busy.reshape(len(names), -1), people["老手"].to_numpy(bool), K, H,
                                   locks[locks.k < K].to_numpy(), pop_size, gens, pm)
        load = pd.Series(np.bincount(best.ravel(), minlength=len(names)), index=names, name="班數")
        st.session_state.result = ga.to_table(best, names, H, h0), load, hist  # 存起來，按下載重跑頁面時才不會消失
    if "result" in st.session_state:
        table, load, hist = st.session_state.result
        left = [f"{label} {n} 個" for label, n in zip(["上課時間被排班", "連上兩班", "缺老手", "同一班重複排人"], hist[-1]) if n]
        if left:
            st.warning("還有衝突：" + "、".join(left) + "。可以多勾老手、減少每班人數或縮短排班時段。", icon=":material/warning:")
        else:
            st.success("排班完成：沒有上課衝突、沒有連上兩班，每班都有老手。", icon=":material/check_circle:")
        c1, c2 = st.columns([4, 1])
        c1.dataframe(table.style.map(lambda v: f"background-color:{WARM}" if "缺" in v else ""))
        c2.dataframe(load)
        st.download_button("下載 Excel 班表", ga.to_excel(table, load), "班表.xlsx", icon=":material/download:")
        with st.expander("演算法收斂過程", icon=":material/show_chart:"):
            st.pyplot(ga.plot(hist))
