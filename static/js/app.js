// 靜宜預排課：前端。資料都從 Flask 的 /api 拿，Flask 再去爬學校網站。

const DAYS = ["一", "二", "三", "四", "五", "六", "日"];
const PERIOD_ORDER = ["1", "2", "3", "4", "N", "5", "6", "7", "8", "9", "10", "11", "12", "13"];
const PAGE_SIZE = 50;
const STORAGE_KEY = "pu-plan";
const FILTER_IDS = ["fullYearsem", "selectionCode", "weekand", "classHour", "courseBuilding", "courseType",
  "courseName", "teaName", "offerUnit", "offerClass", "category", "language"];

const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = {
  semesters: {},          // "1151" → "115-1學期"
  results: null,          // { yearsem, courses, label }
  shown: PAGE_SIZE,
  plan: { yearsem: "", courses: [] },
  live: {},               // "學期:選課代號" → alcat 即時人數
  liveYearsem: "",        // 修課人數查詢目前開放的學期，例如 "1152"
  checking: new Set(),
  preview: null,
  undo: null,
  periodTimes: {},        // 節次 → { start, end }，由 /api/options 提供
};

function periodRange(first, last = first) {
  const a = state.periodTimes[first], b = state.periodTimes[last];
  return a && b ? `${a.start}–${b.end}` : "";
}

// ---------- API ----------

async function api(path, options = {}) {
  if (window.STATIC_SITE) return window.STATIC_SITE.api(path, options);  // GitHub Pages 版：讀 JSON，不連伺服器
  const init = { ...options, headers: { "Content-Type": "application/json", ...(options.headers || {}) } };
  if (init.body && typeof init.body !== "string") init.body = JSON.stringify(init.body);
  const res = await fetch(path, init);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `伺服器回應 ${res.status}`);
  return data;
}

// ---------- 查詢條件 ----------

function fillSelect(select, options) {
  select.replaceChildren(...options.map((o) => new Option(o.label, o.value)));
}

async function loadUnits(yearsem) {
  const unit = $("#offerUnit");
  const units = await api(`/api/units?yearsem=${encodeURIComponent(yearsem)}`);
  fillSelect(unit, [{ value: "", label: "不限" }, ...units]);
  resetClasses();
}

function resetClasses(label = "請先選擇開課單位") {
  const cls = $("#offerClass");
  fillSelect(cls, [{ value: "", label }]);
  cls.disabled = true;
}

async function loadClasses(yearsem, unit) {
  if (!unit) return resetClasses();
  const classes = await api(`/api/classes?yearsem=${encodeURIComponent(yearsem)}&unit=${encodeURIComponent(unit)}`);
  if (!classes.length) return resetClasses("此學期無任何班級開課");
  const cls = $("#offerClass");
  fillSelect(cls, [{ value: "", label: "不限" }, ...classes]);
  cls.disabled = false;
}

function readFilters() {
  const filters = {};
  for (const id of FILTER_IDS) {
    const el = document.getElementById(id);
    const value = el.value.trim();
    if (value && !(id === "category" && value === "1")) filters[id] = value;
  }
  return filters;
}

function countActive(filters) {
  return Object.keys(filters).filter((k) => k !== "fullYearsem").length;
}

function updateFilterCount() {
  const n = countActive(readFilters());
  const badge = $("#filter-count");
  badge.textContent = n;
  badge.hidden = n === 0;
}

function validate(filters) {
  if (countActive(filters) === 0) return "請至少填寫一項查詢條件";
  if ((filters.courseName || "").length > 50 || (filters.teaName || "").length > 20) return "文字太長，請輸入短一點再查詢";
  if (filters.selectionCode && !/^\d{4}$/.test(filters.selectionCode)) return "選課代號是 4 位數字";
  return "";
}

function describe(filters) {
  const parts = [];
  for (const [id, value] of Object.entries(filters)) {
    if (id === "fullYearsem") continue;
    const el = document.getElementById(id);
    const text = el.tagName === "SELECT" ? el.selectedOptions[0]?.text : `「${value}」`;
    parts.push(`${$(`label[for="${id}"]`).textContent} ${text}`);
  }
  return parts.join("，");
}

// ---------- 查詢 ----------

async function runSearch(filters) {
  const yearsem = filters.fullYearsem;
  setUrl(filters);
  await loadResults(() => api("/api/search", { method: "POST", body: filters }), yearsem, describe(filters));
}

async function runQuick(q) {
  const yearsem = $("#fullYearsem").value;
  setUrl({ q, yearsem });
  await loadResults(() => api(`/api/quick?yearsem=${encodeURIComponent(yearsem)}&q=${encodeURIComponent(q)}`), yearsem, `「${q}」`);
}

async function loadResults(fetcher, yearsem, label) {
  const box = $("#results");
  box.setAttribute("aria-busy", "true");
  box.innerHTML = `<div class="skeleton" aria-label="查詢中">${"<span></span>".repeat(6)}</div>`;
  $("#results-meta").textContent = "查詢中…";
  $("#result-toggles").hidden = true;
  $(".results-bar").hidden = false;
  try {
    const data = await fetcher();
    state.results = { yearsem, courses: data.courses, label };
    state.shown = PAGE_SIZE;
    renderResults();
  } catch (err) {
    state.results = null;
    $(".results-bar").hidden = true;
    box.innerHTML = `<div class="state state--error"><h3>課綱系統沒有回應</h3><p>${esc(err.message)}。學校網站偶爾會忙，等幾秒再試。</p><button class="btn" type="button" id="retry">再試一次</button></div>`;
    $("#retry").addEventListener("click", () => loadResults(fetcher, yearsem, label));
  } finally {
    box.removeAttribute("aria-busy");
  }
}

function setUrl(params) {
  const qs = new URLSearchParams(params).toString();
  history.replaceState(null, "", qs ? `?${qs}` : location.pathname);
}

// ---------- 衝堂 ----------

function occupancy(courses) {
  const map = new Map();
  for (const c of courses) {
    for (const key of new Set(c.slots.map((s) => `${s.day}-${s.period}`))) {
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(c.code);
    }
  }
  return map;
}

function clashesWith(course, courses) {
  const taken = occupancy(courses.filter((c) => c.code !== course.code));
  const hit = new Set();
  for (const s of course.slots) (taken.get(`${s.day}-${s.period}`) || []).forEach((code) => hit.add(code));
  return [...hit];
}

function clashCount(courses) {
  let n = 0;
  for (const codes of occupancy(courses).values()) if (codes.length > 1) n += 1;
  return n;
}

// ---------- 畫面：查詢結果 ----------

function teacherHtml(teachers) {
  const first = teachers[0] || { name: "" };
  const name = first.url ? `<a href="${esc(first.url)}" target="_blank" rel="noopener">${esc(first.name)}</a>` : esc(first.name);
  return teachers.length > 1 ? `${name} 等 ${teachers.length} 位` : name;
}

// ---------- 即時人數 ----------

const liveKey = (yearsem, code) => `${yearsem}:${code}`;
const hasLiveData = (yearsem) => !state.liveYearsem || yearsem === state.liveYearsem;

// 修課人數查詢的表格會隨選課階段改變，統一整理成一格要顯示的內容
function seatSummary(live) {
  if (live.kind === "enrolled") {
    return { main: live.remain === 0 ? "額滿" : `餘 ${live.remain}`, detail: `${live.enrolled}/${live.capacity} 人`, tone: live.remain === 0 ? "full" : "" };
  }
  // 初選階段：登記不代表選上，之後還要依優先權排序
  const what = live.kind === "wishes" ? "志願" : "登記";
  const notes = [`${live.stage || "初選"}：登記不代表選上`];
  if (live.kind === "wishes") notes.push(`第 1～${live.wishes.length} 志願：${live.wishes.join("、")} 人`);
  if (!live.capacity) return { main: `${what} ${live.registered}`, detail: "上限未定", title: notes.join("\n") };
  const over = live.registered > live.capacity;
  if (over) notes.push("登記人數超過上限，要依優先權排序");
  return { main: `${live.registered}/${live.capacity}`, detail: `${what}/上限`, tone: over ? "full" : "", title: notes.join("\n") };
}

function isFull(c, yearsem) {
  const live = state.live[liveKey(yearsem, c.code)];
  if (live && live.found) return live.kind === "enrolled" ? live.remain === 0 : live.capacity > 0 && live.registered >= live.capacity;
  return c.remain === 0;
}

function remainHtml(c, yearsem) {
  const key = liveKey(yearsem, c.code);
  const live = state.live[key];
  if (live && live.found) {
    const { main, detail, tone, title } = seatSummary(live);
    return `<span class="seat${tone ? ` seat--${tone}` : ""}"${title ? ` title="${esc(title)}"` : ""}>${esc(main)}<small>${esc(detail)}</small></span>`;
  }
  if (live) return `<span class="no-time">${esc(live.message)}</span>`;
  if (state.checking.has(key)) return `<span class="no-time">查詢中</span>`;
  if (c.remain !== null && c.remain !== undefined) return c.remain === 0 ? `<span class="full">額滿</span>` : String(c.remain);
  return `<span class="no-time">${hasLiveData(yearsem) ? "…" : "無資料"}</span>`;
}

// 結果表捲到哪查到哪，不要一次對學校網站送幾百個查詢
const seatQueue = new Set();
let seatTimer = 0;
const seatObserver = new IntersectionObserver((entries) => {
  for (const entry of entries) {
    if (!entry.isIntersecting) continue;
    seatObserver.unobserve(entry.target);
    seatQueue.add(entry.target.dataset.code);
  }
  clearTimeout(seatTimer);
  seatTimer = setTimeout(() => {
    const codes = [...seatQueue];
    seatQueue.clear();
    if (state.results && codes.length) checkSeats(codes, state.results.yearsem, { quiet: true });
  }, 200);
}, { rootMargin: "200px 0px" });

function watchResultSeats() {
  seatObserver.disconnect();
  seatQueue.clear();
  if (!state.results || !hasLiveData(state.results.yearsem)) return;
  const { yearsem } = state.results;
  document.querySelectorAll("#results tr[data-code]").forEach((row) => {
    const key = liveKey(yearsem, row.dataset.code);
    if (!state.live[key] && !state.checking.has(key)) seatObserver.observe(row);
  });
}

function updateResultSeats(codes) {
  if (!state.results) return;
  if ($("#only-open").checked) { renderResults(); return; }
  const byCode = new Map(state.results.courses.map((c) => [c.code, c]));
  for (const code of codes) {
    const cell = $(`#results tr[data-code="${CSS.escape(code)}"] .col-seat`);
    if (cell && byCode.has(code)) cell.innerHTML = remainHtml(byCode.get(code), state.results.yearsem);
  }
}

function visibleResults() {
  let list = state.results.courses;
  if ($("#only-free").checked) list = list.filter((c) => inPlan(c.code) || !clashesWith(c, state.plan.courses).length);
  if ($("#only-open").checked) list = list.filter((c) => !isFull(c, state.results.yearsem));
  return list;
}

function renderResults() {
  const box = $("#results");
  if (!state.results) return;
  const { courses, yearsem, label } = state.results;
  const sem = state.semesters[yearsem] || yearsem;
  const list = visibleResults();

  $("#results-meta").innerHTML = `${esc(sem)}，${esc(label)}：<strong>${courses.length}</strong> 門` +
    (list.length !== courses.length ? `，篩選後 ${list.length} 門` : "");
  $("#result-toggles").hidden = courses.length === 0;

  if (!courses.length || !list.length) {
    const filtered = courses.length > 0;
    box.innerHTML = `<div class="state"><h3>${filtered ? "篩選後沒有課" : "沒有符合的課程"}</h3>
      <p>${filtered ? "目前的課都會衝堂或已額滿，取消上面的勾選就會再出現。" : "放寬條件再試一次，例如拿掉節次、大樓或開課班級。"}</p>
      <button class="btn" type="button" data-open-filters>修改查詢條件</button></div>`;
    return;
  }

  const rows = list.slice(0, state.shown).map((c) => {
    const added = inPlan(c.code);
    const clash = added ? [] : clashesWith(c, state.plan.courses);
    const sub = [c.className, c.coTeaching ? "合授" : "", c.note].filter(Boolean).map(esc).join("，");
    return `<tr data-code="${esc(c.code)}" class="${added ? "is-added" : ""}">
      <td class="col-code col-num">${esc(c.code)}</td>
      <td class="col-course"><div class="course-name">${esc(c.name)}</div>${sub ? `<div class="course-sub" title="${sub}">${sub}</div>` : ""}</td>
      <td data-label="修別"><span class="tag tag--${c.group}">${esc(c.type)}</span></td>
      <td class="col-num" data-label="學分">${c.credit}</td>
      <td class="teacher" data-label="教師">${teacherHtml(c.teachers)}</td>
      <td class="col-time" data-label="時間">${c.placeTime ? esc(c.placeTime) : `<span class="no-time">未排時間</span>`}
        ${clash.length ? `<span class="clash-note">和 ${clash.map(esc).join("、")} 衝堂</span>` : ""}</td>
      <td class="col-num col-seat" data-label="名額">${remainHtml(c, yearsem)}</td>
      <td><button class="btn btn--small" type="button" data-toggle="${esc(c.code)}" aria-label="${added ? "移除" : "加入"} ${esc(c.name)}">${added ? "移除" : "加入"}</button></td>
    </tr>`;
  }).join("");

  const more = list.length > state.shown
    ? `<div class="more"><button class="btn" type="button" id="show-more">再顯示 ${Math.min(PAGE_SIZE, list.length - state.shown)} 筆（還有 ${list.length - state.shown} 筆）</button></div>` : "";

  box.innerHTML = `<table class="course-table">
    <thead><tr><th scope="col">代號</th><th scope="col">課程名稱</th><th scope="col">修別</th><th scope="col">學分</th>
    <th scope="col">授課教師</th><th scope="col">時間地點</th><th scope="col">名額</th><th scope="col"><span class="visually-hidden">動作</span></th></tr></thead>
    <tbody>${rows}</tbody></table>${more}`;
  watchResultSeats();
}

// ---------- 畫面：課表 ----------

function runsOf(course, periods) {
  // 把同一天連續的節次合成一塊
  const byDay = new Map();
  for (const s of course.slots) {
    const idx = periods.indexOf(s.period);
    if (idx < 0) continue;
    if (!byDay.has(s.day)) byDay.set(s.day, new Map());
    byDay.get(s.day).set(idx, s.room);
  }
  const runs = [];
  for (const [day, cells] of byDay) {
    const idxs = [...cells.keys()].sort((a, b) => a - b);
    let start = idxs[0], prev = idxs[0];
    for (const i of idxs.slice(1).concat(Infinity)) {
      if (i !== prev + 1) {
        const rooms = [...new Set(idxs.filter((x) => x >= start && x <= prev).map((x) => cells.get(x)))];
        runs.push({ course, day, start, end: prev, rooms, periods });
        start = i;
      }
      prev = i;
    }
  }
  return runs;
}

function assignLanes(runs) {
  // 同一天時間重疊的課並排顯示
  const byDay = new Map();
  runs.forEach((r) => (byDay.get(r.day) || byDay.set(r.day, []).get(r.day)).push(r));
  for (const list of byDay.values()) {
    list.sort((a, b) => a.start - b.start || b.end - a.end);
    let cluster = [], clusterEnd = -1;
    const close = () => { const n = Math.max(...cluster.map((r) => r.lane)) + 1; cluster.forEach((r) => (r.lanes = n)); };
    for (const r of list) {
      if (cluster.length && r.start > clusterEnd) { close(); cluster = []; }
      const used = new Set(cluster.filter((o) => o.end >= r.start).map((o) => o.lane));
      r.lane = 0;
      while (used.has(r.lane)) r.lane += 1;
      cluster.push(r);
      clusterEnd = Math.max(clusterEnd, r.end);
    }
    if (cluster.length) close();
  }
}

function renderTimetable() {
  const courses = state.plan.courses;
  const preview = state.preview && !inPlan(state.preview.code) ? state.preview : null;
  const all = preview ? [...courses, preview] : courses;
  const usedDays = new Set(all.flatMap((c) => c.slots.map((s) => s.day)));
  const usedPeriods = new Set(all.flatMap((c) => c.slots.map((s) => s.period)));

  const days = [1, 2, 3, 4, 5, ...[6, 7].filter((d) => usedDays.has(d))];
  const last = Math.max(9, ...[...usedPeriods].filter((p) => p !== "N").map(Number));
  const periods = PERIOD_ORDER.filter((p) => (p === "N" ? usedPeriods.has("N") : Number(p) <= last));

  const grid = $("#timetable");
  grid.style.setProperty("--days", days.length);
  grid.style.setProperty("--rows", periods.length);

  const parts = [`<div class="tt-corner" role="presentation"></div>`];
  days.forEach((d, i) => parts.push(`<div class="tt-day" role="columnheader" style="grid-column:${i + 2};grid-row:1">${DAYS[d - 1]}</div>`));
  periods.forEach((p, r) => {
    const time = state.periodTimes[p];
    const label = p === "N" ? "午" : p;
    parts.push(`<div class="tt-period${p === "N" ? " tt-period--noon" : ""}" role="rowheader" style="grid-column:1;grid-row:${r + 2}"${time ? ` title="第 ${label} 節 ${time.start}–${time.end}"` : ""}>${label}${time ? `<small>${time.start}</small>` : ""}</div>`);
    days.forEach((_, i) => parts.push(`<div class="tt-cell" style="grid-column:${i + 2};grid-row:${r + 2}"></div>`));
  });

  const taken = occupancy(courses);
  const runs = courses.flatMap((c) => runsOf(c, periods));
  assignLanes(runs);
  for (const run of runs) {
    const clash = periods.slice(run.start, run.end + 1).some((p) => (taken.get(`${run.day}-${p}`) || []).length > 1);
    parts.push(blockHtml(run, days, clash ? "is-clash" : "", `block--${run.course.group}`));
  }

  if (preview) {
    const hits = clashesWith(preview, courses);
    for (const run of runsOf(preview, periods)) {
      const clash = periods.slice(run.start, run.end + 1).some((p) => taken.has(`${run.day}-${p}`));
      parts.push(blockHtml({ ...run, lane: 0, lanes: 1 }, days, clash ? "is-clash" : "", "block--ghost", clash ? `和 ${hits.join("、")} 衝堂` : "預覽"));
    }
  }

  if (!courses.length && !preview) {
    parts.push(`<p class="tt-empty">按「加入」把課排進來。滑過查詢結果，可以先看它落在哪一格。</p>`);
  }
  grid.innerHTML = parts.join("");
}

function blockHtml(run, days, clashClass, kind, badge = "") {
  const c = run.course;
  const col = days.indexOf(run.day) + 2;
  const periods = run.periods || [];
  const when = periodRange(periods[run.start], periods[run.end]);
  const title = `${c.code} ${c.name}｜${c.placeTime}${when ? `｜${when}` : ""}`;
  const tag = badge || (clashClass ? "衝堂" : "");
  return `<div class="block ${kind} ${clashClass}" role="cell" title="${esc(title)}"
    style="grid-column:${col};grid-row:${run.start + 2} / ${run.end + 3};--lane:${run.lane};--lanes:${run.lanes}">
    ${tag ? `<span class="block__clash">${esc(tag)}</span>` : ""}
    <span class="block__name">${esc(c.name)}</span>
    <span class="block__room">${esc(run.rooms.join("、"))}</span></div>`;
}

// ---------- 畫面：已選課程 ----------

function seatsHtml(c) {
  const key = liveKey(state.plan.yearsem, c.code);
  if (state.checking.has(key)) return `查詢中…`;
  const live = state.live[key];
  if (live && live.found) {
    const { main, detail, tone, title } = seatSummary(live);
    return `<span class="${tone === "full" ? "full" : ""}"${title ? ` title="${esc(title)}"` : ""}>${esc(main)}</span><small>${esc(detail)}，${esc(live.checkedAt)}</small>`;
  }
  if (live && !live.found) return `<small>${esc(live.message)}</small>`;
  if (c.remain !== null && c.remain !== undefined) return `餘 ${c.remain}<small>課綱資料</small>`;
  return `<small>尚未查詢</small>`;
}

function renderPlan() {
  const { courses, yearsem } = state.plan;
  $("#fig-count").textContent = courses.length;
  $("#fig-credit").textContent = courses.reduce((n, c) => n + (c.credit || 0), 0);
  const clashes = clashCount(courses);
  $("#fig-clash").textContent = clashes;
  $(".figures").classList.toggle("has-clash", clashes > 0);
  $("#plan-sem").textContent = yearsem ? state.semesters[yearsem] || yearsem : "";

  const list = $("#plan-courses");
  list.innerHTML = courses.length
    ? courses.map((c) => `<li class="plan-item">
        <span class="plan-item__code">${esc(c.code)}</span>
        <span class="plan-item__name">${esc(c.name)}<small>${esc(c.placeTime || "未排時間")}，${c.credit} 學分</small></span>
        <span class="plan-item__seats">${seatsHtml(c)}</span>
        <button class="btn btn--small" type="button" data-toggle="${esc(c.code)}" aria-label="移除 ${esc(c.name)}">移除</button>
      </li>`).join("")
    : `<li class="plan-empty">還沒有選課。</li>`;

  $("#refresh-seats").disabled = courses.length === 0;
  $("#export-csv").disabled = courses.length === 0;
  $("#print-plan").disabled = courses.length === 0;
  $("#clear-plan").disabled = courses.length === 0;
  renderTimetable();
}

function renderAll() {
  renderPlan();
  renderResults();
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state.plan));
}

function setStatus(message, { undo = null, error = false } = {}) {
  const box = $("#plan-status");
  box.className = `status${error ? " status--error" : ""}`;
  box.textContent = message;
  clearTimeout(state.undoTimer);
  state.undo = undo;
  if (undo) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "link-btn";
    btn.textContent = "復原";
    btn.addEventListener("click", () => {
      state.plan = undo;
      state.undo = null;
      setStatus("已復原。");
      renderAll();
    });
    box.append(btn);
    state.undoTimer = setTimeout(() => btn.remove(), 8000);
  }
}

// ---------- 加入／移除 ----------

const inPlan = (code) => state.plan.courses.some((c) => c.code === code);
const snapshot = () => JSON.parse(JSON.stringify(state.plan));

function toggleCourse(code) {
  if (inPlan(code)) {
    const before = snapshot();
    const course = state.plan.courses.find((c) => c.code === code);
    state.plan.courses = state.plan.courses.filter((c) => c.code !== code);
    if (!state.plan.courses.length) state.plan.yearsem = "";
    setStatus(`已移除 ${course.name}。`, { undo: before });
    renderAll();
    return;
  }
  const course = state.results?.courses.find((c) => c.code === code);
  if (!course) return;
  const yearsem = state.results.yearsem;
  if (state.plan.courses.length && state.plan.yearsem !== yearsem) {
    setStatus(`課表裡是${state.semesters[state.plan.yearsem]}的課，這門是${state.semesters[yearsem]}。先清空課表再加。`, { error: true });
    return;
  }
  const clash = addToPlan(course, yearsem);
  setStatus(clash.length ? `已加入 ${course.name}，但和 ${clash.join("、")} 衝堂。` : `已加入 ${course.name}。`, { error: clash.length > 0 });
  state.preview = null;
  renderAll();
  checkSeats([code]);
}

// 放進課表，回傳和它衝堂的選課代號
function addToPlan(course, yearsem) {
  state.plan.yearsem = yearsem;
  const clash = clashesWith(course, state.plan.courses);
  state.plan.courses.push(course);
  return clash;
}

// 用選課代號一次加好幾門
async function addByCodes(text) {
  const input = $("#code-input");
  const hint = $("#code-hint");
  const tokens = text.split(/[\s,，、]+/).filter(Boolean);
  const bad = tokens.filter((t) => !/^\d{4}$/.test(t));
  const fail = (msg) => { input.setAttribute("aria-invalid", "true"); hint.textContent = msg; hint.classList.add("code-add__hint--error"); input.focus(); };
  if (!tokens.length) return fail("請輸入選課代號，例如 0793。");
  if (bad.length) return fail(`選課代號是 4 位數字，這些不對：${bad.join("、")}`);

  const yearsem = state.plan.yearsem || $("#fullYearsem").value;
  const codes = [...new Set(tokens)].filter((c) => !inPlan(c));
  const already = tokens.length - codes.length;
  if (!codes.length) return fail("這些課都已經在課表裡了。");

  input.setAttribute("aria-invalid", "false");
  hint.classList.remove("code-add__hint--error");
  hint.textContent = `查詢 ${codes.length} 門課中…`;
  const button = $("#code-form button");
  await withBusy(button, async () => {
    try {
      const data = await api("/api/courses/by-code", { method: "POST", body: { yearsem, codes } });
      const before = snapshot();
      const clashes = [];
      for (const course of data.courses) {
        const clash = addToPlan(course, yearsem);
        if (clash.length) clashes.push(`${course.code} 和 ${clash.join("、")}`);
      }
      const parts = [];
      if (data.courses.length) parts.push(`已加入 ${data.courses.length} 門：${data.courses.map((c) => c.name).join("、")}。`);
      if (data.missing.length) parts.push(`${state.semesters[yearsem] || yearsem}找不到：${data.missing.join("、")}。`);
      if (already) parts.push(`有 ${already} 門已經在課表裡，略過。`);
      if (clashes.length) parts.push(`衝堂：${clashes.join("；")}。`);
      setStatus(parts.join(""), { undo: data.courses.length ? before : null, error: data.missing.length > 0 || clashes.length > 0 });
      hint.textContent = "一次可以輸入多個，用空白或逗號隔開。";
      if (data.courses.length) input.value = data.missing.join(" ");
      renderAll();
      checkSeats(data.courses.map((c) => c.code));
    } catch (err) {
      fail(`查詢失敗：${err.message}`);
    }
  });
}

// 到修課人數查詢抓即時人數；quiet 是結果表自動查的，失敗不跳訊息
async function checkSeats(codes, yearsem = state.plan.yearsem, { quiet = false } = {}) {
  if (!codes.length) return;
  const keys = codes.map((c) => liveKey(yearsem, c));
  keys.forEach((k) => state.checking.add(k));
  renderPlan();
  try {
    for (let i = 0; i < codes.length; i += 40) {
      const rows = await api("/api/seats", { method: "POST", body: { codes: codes.slice(i, i + 40), yearsem } });
      rows.forEach((r) => (state.live[liveKey(yearsem, r.code)] = r));
    }
  } catch (err) {
    if (!quiet) setStatus(`查不到即時人數：${err.message}`, { error: true });
  } finally {
    keys.forEach((k) => state.checking.delete(k));
    renderPlan();
    if (state.results && state.results.yearsem === yearsem) updateResultSeats(codes);
  }
}

// ---------- 方案存檔 ----------

async function loadPlanList() {
  const select = $("#plan-select");
  const button = $("#load-form button");
  try {
    const plans = await api("/api/plans");
    if (!plans.length) {
      fillSelect(select, [{ value: "", label: "還沒有存檔" }]);
    } else {
      fillSelect(select, plans.map((p) => ({ value: p.name, label: `${p.name}（${p.count} 門，${p.credits} 學分）` })));
    }
    select.disabled = button.disabled = plans.length === 0;
  } catch {
    fillSelect(select, [{ value: "", label: "讀不到存檔" }]);
    select.disabled = button.disabled = true;
  }
}

async function withBusy(button, task) {
  button.setAttribute("aria-busy", "true");
  button.disabled = true;
  try { await task(); } finally { button.removeAttribute("aria-busy"); button.disabled = false; }
}

// ---------- 事件 ----------

function openFilters() {
  $("#filter-error").textContent = "";
  $("#filters").showModal();
}

function bindEvents() {
  const dialog = $("#filters");

  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-open-filters]")) openFilters();
    const toggle = e.target.closest("[data-toggle]");
    if (toggle) toggleCourse(toggle.dataset.toggle);
    if (e.target.id === "show-more") { state.shown += PAGE_SIZE; renderResults(); }
  });
  $("#open-filters").addEventListener("click", openFilters);
  dialog.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => dialog.close()));
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });

  $("#fullYearsem").addEventListener("change", async (e) => {
    try { await loadUnits(e.target.value); } catch (err) { $("#filter-error").textContent = err.message; }
  });
  $("#offerUnit").addEventListener("change", async (e) => {
    try { await loadClasses($("#fullYearsem").value, e.target.value); } catch (err) { $("#filter-error").textContent = err.message; }
  });
  $("#filter-form").addEventListener("input", updateFilterCount);
  $("#filter-form").addEventListener("change", updateFilterCount);

  $("#reset-filters").addEventListener("click", async () => {
    for (const id of FILTER_IDS) {
      const el = document.getElementById(id);
      if (el.tagName === "SELECT") el.selectedIndex = 0; else el.value = "";
    }
    $("#filter-error").textContent = "";
    await loadUnits($("#fullYearsem").value).catch(() => {});
    updateFilterCount();
  });

  $("#filter-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const filters = readFilters();
    const problem = validate(filters);
    $("#filter-error").textContent = problem;
    if (problem) return;
    dialog.close();
    runSearch(filters);
  });

  $("#quick-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("#quick-q");
    const q = input.value.trim();
    input.setAttribute("aria-invalid", q ? "false" : "true");
    if (!q) { $(".results-bar").hidden = false; $("#results-meta").textContent = "請輸入課程或老師名稱。"; input.focus(); return; }
    runQuick(q);
  });

  $("#only-free").addEventListener("change", () => { state.shown = PAGE_SIZE; renderResults(); });
  $("#only-open").addEventListener("change", () => { state.shown = PAGE_SIZE; renderResults(); });

  // 滑到某一列，就在課表上預覽那門課的位置
  const results = $("#results");
  const preview = (e) => {
    const row = e.target.closest("tr[data-code]");
    const course = row && state.results?.courses.find((c) => c.code === row.dataset.code);
    if ((course || null) === state.preview) return;
    results.querySelector("tr.is-previewing")?.classList.remove("is-previewing");
    row?.classList.add("is-previewing");
    state.preview = course || null;
    renderTimetable();
  };
  results.addEventListener("mouseover", preview);
  results.addEventListener("focusin", preview);
  results.addEventListener("mouseleave", () => { state.preview = null; results.querySelector("tr.is-previewing")?.classList.remove("is-previewing"); renderTimetable(); });

  $("#code-form").addEventListener("submit", (e) => {
    e.preventDefault();
    addByCodes($("#code-input").value);
  });

  $("#refresh-seats").addEventListener("click", () => checkSeats(state.plan.courses.map((c) => c.code)));

  $("#save-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("#plan-name").value.trim();
    if (!state.plan.courses.length) return setStatus("課表是空的，先加幾門課再存。", { error: true });
    await withBusy(e.submitter || $("#save-form button"), async () => {
      try {
        await api("/api/plans", { method: "POST", body: { name, ...state.plan } });
        setStatus(`已存成「${name}」，${window.STATIC_SITE ? "存在這台電腦的瀏覽器裡" : "檔案在 data/plans 資料夾"}。`);
        await loadPlanList();
        $("#plan-select").value = name;
      } catch (err) { setStatus(`存檔失敗：${err.message}`, { error: true }); }
    });
  });

  $("#load-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("#plan-select").value;
    if (!name) return;
    await withBusy(e.submitter || $("#load-form button"), async () => {
      try {
        const plan = await api(`/api/plans/${encodeURIComponent(name)}`);
        const before = snapshot();
        state.plan = { yearsem: plan.yearsem, courses: plan.courses };
        $("#plan-name").value = plan.name;
        setStatus(`已載入「${plan.name}」（${plan.savedAt} 存的）。`, { undo: before });
        renderAll();
      } catch (err) { setStatus(`載入失敗：${err.message}`, { error: true }); }
    });
  });

  $("#export-csv").addEventListener("click", async () => {
    const blob = window.STATIC_SITE
      ? window.STATIC_SITE.csv(state.plan)
      : await (await fetch("/api/export.csv", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(state.plan) })).blob();
    const url = URL.createObjectURL(blob);
    const a = Object.assign(document.createElement("a"), { href: url, download: `${$("#plan-name").value.trim() || "課表"}.csv` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  $("#print-plan").addEventListener("click", () => window.print());
  $("#clear-plan").addEventListener("click", () => {
    const before = snapshot();
    state.plan = { yearsem: "", courses: [] };
    setStatus("課表已清空。", { undo: before });
    renderAll();
  });
}

// ---------- 啟動 ----------

async function restoreFromUrl() {
  const params = new URLSearchParams(location.search);
  if (params.get("yearsem")) $("#fullYearsem").value = params.get("yearsem");
  if (params.get("fullYearsem")) $("#fullYearsem").value = params.get("fullYearsem");
  await loadUnits($("#fullYearsem").value);
  if (params.get("q")) {
    $("#quick-q").value = params.get("q");
    return runQuick(params.get("q"));
  }
  if (![...params.keys()].some((k) => FILTER_IDS.includes(k) && k !== "fullYearsem")) return;
  if (params.get("offerUnit")) {
    $("#offerUnit").value = params.get("offerUnit");
    await loadClasses($("#fullYearsem").value, params.get("offerUnit"));
  }
  for (const id of FILTER_IDS) {
    if (["fullYearsem", "offerUnit"].includes(id) || !params.has(id)) continue;
    document.getElementById(id).value = params.get(id);
  }
  updateFilterCount();
  runSearch(readFilters());
}

async function init() {
  bindEvents();
  try {
    state.plan = JSON.parse(localStorage.getItem(STORAGE_KEY)) || state.plan;
  } catch { /* 壞掉的暫存就不管它 */ }

  api("/api/seats/phase")
    .then((d) => {
      $("#phase").textContent = d.phase || "目前不開放查詢";
      state.liveYearsem = d.yearsem || "";
      if (state.results) renderResults();
    })
    .catch(() => ($("#phase").textContent = "連不上修課人數查詢"));
  loadPlanList();

  try {
    const { periodTimes, ...options } = await api("/api/options");
    state.periodTimes = periodTimes || {};
    options.classHour = options.classHour.map((o) => (state.periodTimes[o.value] ? { ...o, label: `${o.label}（${periodRange(o.value)}）` } : o));
    for (const [id, list] of Object.entries(options)) {
      if (id !== "offerUnit") fillSelect(document.getElementById(id), list);
    }
    options.fullYearsem.forEach((o) => (state.semesters[o.value] = o.label));
    renderPlan();
    await restoreFromUrl();
  } catch (err) {
    $("#results").innerHTML = `<div class="state state--error"><h3>讀不到課綱系統</h3><p>${esc(err.message)}。確認電腦能連上 mypu.pu.edu.tw，再重新整理這一頁。</p><button class="btn" type="button" onclick="location.reload()">重新整理</button></div>`;
    renderPlan();
  }
}

init();
