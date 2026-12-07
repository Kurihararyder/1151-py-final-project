"""靜宜排班神器：基因演算法核心。五個區塊對應五人分工。"""
import io

import matplotlib
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

matplotlib.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "PingFang TC", "Noto Sans CJK TC", "WenQuanYi Zen Hei", "DejaVu Sans"]
DAYS = list("一二三四五")


# ① 資料匯入：e 校園課表 CSV → busy[星期, 小時]（True = 有課）
def busy_from_csv(f):
    df = pd.read_csv(f, encoding="utf-8-sig")
    t = pd.to_datetime(df["Start Date"] + " " + df["Start Time"], format="%Y/%m/%d %H:%M:%S")
    busy = np.zeros((7, 24), bool)
    busy[t.dt.dayofweek, t.dt.hour] = True
    return busy[:5]


def demo(n, seed=0):
    """示範資料：每人 4 門隨機的 3 小時課。"""
    rng = np.random.default_rng(seed)
    busy = np.zeros((n, 5, 24), bool)
    for p in range(n):
        for d, h in zip(rng.integers(0, 5, 4), rng.integers(8, 16, 4)):
            busy[p, d, h:h + 3] = True
    return busy


# ② 適應度：染色體 pop[N, 時段S, 每班K] = 人員編號
def fitness(pop, busy, vet, H):
    """回傳 (各類硬衝突 [4, N], 成本 [N])；成本越低越好。busy: [P, S]，vet: [P] bool，H: 每天時段數。"""
    N, S, K = pop.shape
    X = np.zeros((N, len(busy), S), bool)  # X[n, 人, 時段] = 有排班
    X[np.arange(N)[:, None, None], pop, np.arange(S)[:, None]] = True
    D = X.reshape(N, len(busy), -1, H)
    parts = np.stack([
        (X & busy).sum((1, 2)),                              # 上課時間被排班
        (D[..., 1:] & D[..., :-1]).sum((1, 2, 3)),           # 同一天連上兩班
        (~X[:, vet].any(1)).sum(1) if vet.any() else np.zeros(N, int),  # 該班沒有老手
        S * K - X.sum((1, 2)),                               # 同一班重複排同一人
    ])
    return parts, parts.sum(0) * 100 + X.sum(2).std(1)       # 軟限制：班數越平均越好


# ③ 演化核心：選擇 → 交配 → 突變，保留菁英
def evolve(busy, vet, K, H, locks=(), pop_size=200, gens=300, pm=0.02, seed=None):
    """locks: [(時段, 第幾位, 人員)] 預選固定班。回傳 (最佳班表 [S, K], 每代最佳的各類硬衝突 [gens, 4])。"""
    rng = np.random.default_rng(seed)
    P, S = busy.shape
    ls, lk, lp = np.array(locks, int).reshape(-1, 3).T
    pop = rng.integers(0, P, (pop_size, S, K))
    hist = []
    for _ in range(gens):
        pop[:, ls, lk] = lp
        parts, cost = fitness(pop, busy, vet, H)
        best = cost.argmin()
        hist.append(parts[:, best])
        elite = pop[best].copy()
        i, j = rng.integers(0, pop_size, (2, pop_size))
        parents = pop[np.where(cost[i] < cost[j], i, j)]              # 二元競賽選擇
        pop = np.where(rng.random((pop_size, S, 1)) < 0.5, parents, parents[::-1])  # 以時段為單位均勻交配
        m = rng.random(pop.shape) < pm
        pop[m] = rng.integers(0, P, m.sum())                           # 突變：隨機換人
        pop[0] = elite
    return elite, np.array(hist)


# ④ 前端在 app.py

# ⑤ 收斂分析與 Excel 匯出
def plot(hist):
    total = hist.sum(1)
    zero = np.flatnonzero(total == 0)
    end = f"第 {zero[0] + 1} 代歸零" if len(zero) else f"第 {len(total)} 代剩 {total[-1]} 個"
    fig = Figure(figsize=(8, 3.5), layout="constrained")
    ax = fig.subplots()
    ax.plot(np.arange(1, len(total) + 1), total)
    ax.set(title=f"第 1 代衝突 {total[0]} 個 → {end}", xlabel="世代", ylabel="硬限制衝突數")
    ax.grid(alpha=0.3)
    return fig


def to_table(best, names, H, h0):
    grid = [["、".join(dict.fromkeys(names[p] for p in best[d * H + i])) for d in range(5)] for i in range(H)]
    return pd.DataFrame(grid, index=[f"{h0 + i:02d}:10" for i in range(H)], columns=[f"星期{d}" for d in DAYS])


def to_excel(table, load):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as w:
        table.to_excel(w, sheet_name="班表")
        load.to_excel(w, sheet_name="班數統計")
    return buf.getvalue()
