// GitHub Pages 展示版：沒有 Python 伺服器，改讀 build_static.py 先爬好的 JSON。
// app.js 的 api() 看到 window.STATIC_SITE 就會改呼叫這裡，回傳的格式和 app.py 一樣。
(() => {
  "use strict";

  const PLAN_KEY = "pu-plans";
  const cache = new Map();

  function load(file) {
    if (!cache.has(file)) {
      cache.set(file, fetch(`data/${file}`).then((res) => {
        if (!res.ok) throw new Error(`讀不到資料檔 ${file}`);
        return res.json();
      }));
    }
    return cache.get(file);
  }

  const semester = (yearsem) => load(`${yearsem}.json`).catch(() => { throw new Error("這個學期沒有放進展示版"); });

  // 下拉選單類的條件：建置時已查出每個選項有哪些課，這裡取交集
  const INDEXED = ["weekand", "classHour", "courseBuilding", "courseType", "category", "language", "offerUnit", "offerClass"];

  function search(data, filters) {
    const value = (field) => String(filters[field] ?? "").trim();
    const isAny = (field) => value(field) === "" || (field === "category" && value(field) === "1");  // 課程種類的「不限」是 1
    let list = data.courses;
    for (const field of INDEXED) {
      if (isAny(field)) continue;
      if (field === "offerUnit" && !isAny("offerClass")) continue;  // 選了班級就只看班級（通識課也算開給這個班）
      if ((field === "weekand" || field === "classHour") && !isAny("weekand") && !isAny("classHour")) continue;
      const codes = new Set(data.index[field][value(field)] || []);
      list = list.filter((c) => codes.has(c.code));
    }
    // 星期和節次一起選：要「同一堂課」在那一天的那一節，和課綱系統一樣
    if (!isAny("weekand") && !isAny("classHour")) {
      const day = Number(value("weekand"));
      const period = value("classHour") === "99" ? "N" : value("classHour");
      list = list.filter((c) => c.slots.some((s) => s.day === day && s.period === period));
    }
    const code = String(filters.selectionCode ?? "").trim();
    const name = String(filters.courseName ?? "").trim();
    const teacher = String(filters.teaName ?? "").trim();
    if (code) list = list.filter((c) => c.code === code);
    if (name) list = list.filter((c) => (c.baseName || c.name).includes(name));
    if (teacher) list = list.filter((c) => c.teachers.some((t) => t.name.includes(teacher)));
    return list;
  }

  function quick(data, q) {
    return data.courses.filter((c) => (c.baseName || c.name).includes(q) || c.teachers.some((t) => t.name.includes(q)));
  }

  function fail(message) {
    throw new Error(message);
  }

  // ---------- 存檔：放在瀏覽器的 localStorage ----------

  const readPlans = () => { try { return JSON.parse(localStorage.getItem(PLAN_KEY)) || {}; } catch { return {}; } };
  const writePlans = (plans) => localStorage.setItem(PLAN_KEY, JSON.stringify(plans));
  const credits = (courses) => courses.reduce((n, c) => n + (c.credit || 0), 0);

  function stamp() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
  }

  // ---------- 路由 ----------

  async function api(path, { method = "GET", body = {} } = {}) {
    const url = new URL(path, location.href);
    const q = (k) => (url.searchParams.get(k) || "").trim();
    const route = `${method} ${url.pathname.replace(/^.*\/api\//, "/api/")}`;

    if (route === "GET /api/options") {
      const { builtAt, ...options } = await load("options.json");
      return options;
    }
    if (route === "GET /api/units") return (await semester(q("yearsem"))).units;
    if (route === "GET /api/classes") return (await semester(q("yearsem"))).classes[q("unit")] || [];

    if (route === "POST /api/search") {
      const conditions = Object.entries(body).filter(([k, v]) => !["fullYearsem", "category"].includes(k) && String(v).trim());
      if (!conditions.length && String(body.category ?? "1") === "1") fail("請至少填寫一項查詢條件");
      const courses = search(await semester(body.fullYearsem), body);
      return { yearsem: body.fullYearsem, count: courses.length, courses };
    }
    if (route === "GET /api/quick") {
      if (!q("q")) fail("請輸入課程或老師名稱");
      const courses = quick(await semester(q("yearsem")), q("q"));
      return { yearsem: q("yearsem"), count: courses.length, courses };
    }
    if (route === "POST /api/courses/by-code") {
      const data = await semester(body.yearsem);
      const byCode = new Map(data.courses.map((c) => [c.code, c]));
      const codes = [...new Set(body.codes || [])];
      return { yearsem: body.yearsem, courses: codes.filter((c) => byCode.has(c)).map((c) => byCode.get(c)), missing: codes.filter((c) => !byCode.has(c)) };
    }

    if (route === "GET /api/seats/phase") {
      const s = await load("seats.json");
      return { phase: s.phase ? `${s.phase}（${s.checkedAt} 的資料）` : "", yearsem: s.yearsem, term: s.term };
    }
    if (route === "POST /api/seats") {
      const s = await load("seats.json");
      if (body.yearsem && s.yearsem && body.yearsem !== s.yearsem) {
        return body.codes.map((code) => ({ code, found: false, message: `人數只查得到${s.term}` }));
      }
      return body.codes.map((code) => (s.seats[code]
        ? { code, ...s.seats[code], checkedAt: s.checkedAt }
        : { code, found: false, message: "快照裡沒有" }));
    }

    if (route === "GET /api/plans") {
      return Object.values(readPlans())
        .sort((a, b) => b.savedAt.localeCompare(a.savedAt))
        .map((p) => ({ name: p.name, yearsem: p.yearsem, savedAt: p.savedAt, count: p.courses.length, credits: credits(p.courses) }));
    }
    if (route === "POST /api/plans") {
      const name = String(body.name || "").trim();
      if (!name) fail("方案名稱不能是空的");
      const plan = { name, yearsem: body.yearsem, savedAt: stamp(), credits: credits(body.courses || []), courses: body.courses || [] };
      writePlans({ ...readPlans(), [name]: plan });
      return plan;
    }
    const planName = decodeURIComponent(url.pathname.split("/api/plans/")[1] || "");
    if (route.startsWith("GET /api/plans/")) return readPlans()[planName] || fail(`找不到方案「${planName}」`);
    if (route.startsWith("DELETE /api/plans/")) {
      const plans = readPlans();
      delete plans[planName];
      writePlans(plans);
      return { ok: true };
    }
    fail(`展示版不支援 ${route}`);
  }

  // 和 app.py 的 /api/export.csv 一樣的欄位
  function csv(plan) {
    const cell = (v) => `"${String(v ?? "").replaceAll('"', '""')}"`;
    const rows = [["選課代號", "課程名稱", "上課班級", "修別", "學分", "授課教師", "時間地點"]];
    for (const c of plan.courses) {
      rows.push([c.code, c.name, c.className, c.type, c.credit, c.teachers.map((t) => t.name).join("、"), c.placeTime]);
    }
    return new Blob(["﻿" + rows.map((r) => r.map(cell).join(",")).join("\r\n")], { type: "text/csv" });
  }

  window.STATIC_SITE = { api, csv };
})();
