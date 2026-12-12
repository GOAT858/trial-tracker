"use strict";

const TIERS = [
  { key: "registry", label: "Registry results", cls: "bg-registry", css: "--t-registry" },
  { key: "paper_only", label: "Paper only", cls: "bg-paper", css: "--t-paper" },
  { key: "none", label: "Nothing found", cls: "bg-none", css: "--t-none" },
];
const TIER_LABEL = Object.fromEntries(TIERS.map(t => [t.key, t.label]));
const fmt = n => (n == null ? "–" : Number(n).toLocaleString("en"));
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = id => document.getElementById(id);
const get = (o, path) => path.split(".").reduce((a, k) => (a == null ? a : a[k]), o);
const tip = $("tip");

function showTip(html, ev) {
  tip.innerHTML = html;
  tip.style.display = "block";
  const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
  let x = ev.pageX + pad, y = ev.pageY - h - pad;
  if (x + w > window.scrollX + document.documentElement.clientWidth - 8) x = ev.pageX - w - pad;
  if (y < window.scrollY + 8) y = ev.pageY + pad;
  tip.style.left = x + "px";
  tip.style.top = y + "px";
}
const hideTip = () => (tip.style.display = "none");

function tierTip(title, c) {
  return `<div><b>${esc(title)}</b></div>` + TIERS.map(t =>
    `<div class="row"><span class="sw ${t.cls}"></span>${t.label}: <b>${fmt(c[t.key])}</b> (${c["pct_" + t.key]}%)</div>`
  ).join("") + `<div class="small">${fmt(c.due)} trials due</div>`;
}

// Segmented bar (one whole split into tiers). Direct labels under the bar where they fit.
function segBar(c, { thin = false, labels = true, title = "" } = {}) {
  const wrap = document.createElement("div");
  const bar = document.createElement("div");
  bar.className = "seg" + (thin ? " thin" : "");
  bar.setAttribute("role", "img");
  bar.setAttribute("aria-label", TIERS.map(t => `${t.label} ${c["pct_" + t.key]}%`).join(", "));
  TIERS.forEach(t => {
    const d = document.createElement("div");
    d.className = t.cls;
    d.style.flex = `${c[t.key] || 0} 0 0`;
    if (!c[t.key]) d.style.display = "none";
    bar.appendChild(d);
  });
  bar.addEventListener("mousemove", ev => showTip(tierTip(title || "All trials", c), ev));
  bar.addEventListener("mouseleave", hideTip);
  wrap.appendChild(bar);
  if (labels) {
    // One wrapping line of keyed values instead of labels pinned under segments,
    // so narrow bars never collide or force the page wider.
    const lab = document.createElement("div");
    lab.className = "seglabels";
    lab.innerHTML = TIERS.map(t =>
      `<span><i class="sw ${t.cls}"></i>${t.label} <b>${c["pct_" + t.key]}%</b></span>`).join("");
    wrap.appendChild(lab);
  }
  return wrap;
}

function legend(el) {
  el.innerHTML = TIERS.map(t => `<span><i class="sw ${t.cls}"></i>${t.label}</span>`).join("");
}

// ---------------------------------------------------------------- summary
function renderSummary(s) {
  const h = s.headline;
  s.noRegistry = h.due - h.registry;
  s.noRegistryPct = (100 - h.pct_registry).toFixed(1);
  document.querySelectorAll("[data-k]").forEach(el => {
    const v = get(s, el.dataset.k);
    el.textContent = typeof v === "number" && !el.dataset.k.includes("pct") && !String(v).includes(".") ? fmt(v) : (v ?? "–");
  });
  $("heroSeg").appendChild(segBar(h, { title: "Completed trials past the deadline" }));
}

function renderPledge(s) {
  const box = $("pledgeCards");
  ["hrc_nz", "nhmrc"].forEach(k => {
    const f = s.funders[k];
    const card = document.createElement("div");
    card.className = "card";
    const a = f.after, b = f.before;
    const sentence = k === "hrc_nz"
      ? `Of <b>${fmt(a.due)}</b> HRC-funded trials completed after it signed, <b>${fmt(a.registry)}</b> (${a.pct_registry}%) posted results in the registry. The pledge said all of them.`
      : `For comparison: <b>${a.pct_registry}%</b> of ${fmt(a.due)} NHMRC-funded trials completed in the same period posted registry results.`;
    card.innerHTML = `<h3 style="margin-top:0">${esc(f.label)}</h3><p style="margin:0 0 8px">${sentence}</p>`;
    [["Completed before 27 Jul 2020", b], ["Completed on or after 27 Jul 2020", a]].forEach(([lbl, c]) => {
      const row = document.createElement("div");
      row.className = "row";
      row.innerHTML = `<div class="hd"><span>${lbl}</span><span class="small">${fmt(c.due)} trials</span></div>`;
      row.appendChild(segBar(c, { title: `${f.label}: ${lbl.toLowerCase()}` }));
      card.appendChild(row);
    });
    box.appendChild(card);
  });
}

// ---------------------------------------------------------------- trend chart
function renderTrend(s) {
  legend($("trendLegend"));
  const data = s.by_year;
  const W = 960, H = 320, m = { t: 28, r: 8, b: 28, l: 40 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const band = iw / data.length;
  const bw = Math.min(24, band * 0.7);
  const y = v => m.t + ih - (v / 100) * ih;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Stacked columns: share of completed trials in each tier, by completion year");
  const el = (tag, attrs, text) => {
    const e = document.createElementNS(ns, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    svg.appendChild(e);
    return e;
  };
  [0, 25, 50, 75, 100].forEach(v => {
    el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: "grid" });
    el("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, v + "%");
  });
  const GAP = 2;
  data.forEach((d, i) => {
    const cx = m.l + band * i + band / 2;
    let acc = 0;
    TIERS.forEach((t, ti) => {
      const v = d["pct_" + t.key];
      const y0 = y(acc), y1 = y(acc + v);
      acc += v;
      const top = ti === TIERS.length - 1;
      // every segment above the baseline gives up GAP px at its bottom edge
      const hgt = Math.max(0, y0 - y1 - (ti === 0 ? 0 : GAP));
      if (top) {
        // rounded data-end on the top segment only
        const r = Math.min(4, hgt, bw / 2), x0 = cx - bw / 2, yy = y1;
        el("path", {
          d: `M${x0},${yy + hgt} V${yy + r} Q${x0},${yy} ${x0 + r},${yy} H${x0 + bw - r} Q${x0 + bw},${yy} ${x0 + bw},${yy + r} V${yy + hgt} Z`,
          fill: `var(${t.css})`,
        });
      } else {
        el("rect", { x: cx - bw / 2, y: y1, width: bw, height: hgt, fill: `var(${t.css})` });
      }
    });
    if (d.year % 2 === 1 || data.length < 14) el("text", { x: cx, y: H - 8, "text-anchor": "middle" }, String(d.year));
    const hit = el("rect", { x: cx - band / 2, y: m.t, width: band, height: ih, fill: "transparent" });
    hit.addEventListener("mousemove", ev => showTip(tierTip(`Completed in ${d.year}`, d), ev));
    hit.addEventListener("mouseleave", hideTip);
  });
  // annotations
  const ax = yr => {
    const i = data.findIndex(d => d.year === yr);
    return i < 0 ? null : m.l + band * i + band / 2;
  };
  [[2017, "WHO statement"], [2020, "HRC NZ signs"]].forEach(([yr, txt]) => {
    const x = ax(yr);
    if (x == null) return;
    const lx = x - band / 2;
    el("line", { x1: lx, x2: lx, y1: m.t - 18, y2: m.t + ih, class: "annot" });
    el("text", { x: lx + 4, y: m.t - 8, class: "annot-text" }, txt);
  });
  $("trendChart").appendChild(svg);

  $("trendTable").innerHTML = `<table><thead><tr><th>Year</th><th class="num">Due</th>${TIERS.map(t => `<th class="num">${t.label}</th>`).join("")}</tr></thead><tbody>` +
    data.map(d => `<tr><td>${d.year}</td><td class="num">${fmt(d.due)}</td>${TIERS.map(t => `<td class="num">${fmt(d[t.key])} (${d["pct_" + t.key]}%)</td>`).join("")}</tr>`).join("") +
    "</tbody></table>";
}

// ---------------------------------------------------------------- sponsors
const SP_COLS = [
  { key: "sponsor", label: "Sponsor" },
  { key: "type", label: "Type", cls: "hide-sm" },
  { key: "due", label: "Due", num: true },
  { key: "bar", label: "Breakdown", sortKey: "pct_none" },
  { key: "none", label: "Nothing found", num: true },
  { key: "pct_none", label: "% nothing", num: true },
  { key: "pct_registry", label: "% registry", num: true },
  { key: "pct_early_phase", label: "Early phase", num: true, cls: "hide-sm" },
];
let spSort = { key: "none", dir: -1 };
let spAll = false;
const SP_SHOW = 25;

function renderSponsors(sponsors) {
  legend($("spLegend"));
  const types = [...new Set(sponsors.map(s => s.type))].sort();
  $("spType").insertAdjacentHTML("beforeend", types.map(t => `<option>${esc(t)}</option>`).join(""));
  const table = $("spTable");
  const draw = () => {
    const q = $("spSearch").value.trim().toLowerCase();
    const type = $("spType").value, min = +$("spMin").value;
    const rows = sponsors
      .filter(s => s.due >= min && (!type || s.type === type) && (!q || s.sponsor.toLowerCase().includes(q)))
      .sort((a, b) => {
        const k = spSort.key, va = a[k], vb = b[k];
        return (typeof va === "string" ? va.localeCompare(vb) : (va ?? -1) - (vb ?? -1)) * spSort.dir || b.due - a.due;
      });
    table.innerHTML = `<thead><tr>${SP_COLS.map(c => {
      const sk = c.sortKey || c.key, on = spSort.key === sk;
      return `<th class="sortable ${c.num ? "num" : ""} ${c.cls || ""}" data-sort="${sk}" aria-sort="${on ? (spSort.dir > 0 ? "ascending" : "descending") : "none"}">${c.label} <span class="arrow">${on ? (spSort.dir > 0 ? "▲" : "▼") : ""}</span></th>`;
    }).join("")}</tr></thead><tbody></tbody>`;
    const tb = table.querySelector("tbody");
    const more = $("spMore");
    more.hidden = spAll || rows.length <= SP_SHOW;
    more.textContent = `Show all ${rows.length} sponsors`;
    if (!rows.length) tb.innerHTML = `<tr><td colspan="${SP_COLS.length}">No sponsors match.</td></tr>`;
    (spAll ? rows : rows.slice(0, SP_SHOW)).forEach(s => {
      const tr = document.createElement("tr");
      tr.className = "clickable";
      tr.title = "Show this sponsor's trials";
      tr.innerHTML = SP_COLS.map(c => {
        if (c.key === "bar") return `<td class="barcell"></td>`;
        if (c.key === "sponsor") return `<td>${esc(s.sponsor)}${s.spellings > 1 ? ` <span class="small">· ${s.spellings} spellings</span>` : ""}</td>`;
        const v = s[c.key];
        const txt = c.key.startsWith("pct") ? (v == null ? "–" : v + "%") : (c.num ? fmt(v) : esc(v));
        return `<td class="${c.num ? "num" : ""} ${c.cls || ""}">${txt}</td>`;
      }).join("");
      tr.querySelector(".barcell").appendChild(segBar(s, { thin: true, labels: false, title: s.sponsor }));
      tr.addEventListener("click", () => filterTrialsBySponsor(s.sponsor));
      tb.appendChild(tr);
    });
    table.querySelectorAll("th.sortable").forEach(th => th.addEventListener("click", () => {
      const k = th.dataset.sort;
      spSort = { key: k, dir: spSort.key === k ? -spSort.dir : (k === "sponsor" || k === "type" ? 1 : -1) };
      draw();
    }));
  };
  ["spSearch", "spType", "spMin"].forEach(id => $(id).addEventListener("input", draw));
  $("spMore").addEventListener("click", () => { spAll = true; draw(); });
  draw();
}

// ---------------------------------------------------------------- trials
let TR = null, trPage = 0, trSponsor = "";
const PAGE = 50;

function filterTrialsBySponsor(name) {
  trSponsor = name;
  $("trSearch").value = "";
  $("trTier").value = "";
  $("trStatus").value = "Completed";
  trPage = 0;
  drawTrials();
  $("trials").scrollIntoView({ behavior: "smooth" });
}

function drawTrials() {
  if (!TR) return;
  const { idx, rows } = TR;
  const q = $("trSearch").value.trim().toLowerCase();
  const tier = $("trTier").value, status = $("trStatus").value;
  const out = rows.filter(r =>
    (!tier || r[idx.tier] === tier) &&
    (!status || r[idx.status] === status) &&
    (!trSponsor || r[idx.sponsor] === trSponsor) &&
    (!q || r._s.includes(q)));
  $("trChip").innerHTML = trSponsor ? `<span class="chip">Sponsor: ${esc(trSponsor)} <button aria-label="Clear sponsor filter" id="chipX">×</button></span>` : "";
  if (trSponsor) $("chipX").onclick = () => { trSponsor = ""; trPage = 0; drawTrials(); };
  const pages = Math.max(1, Math.ceil(out.length / PAGE));
  trPage = Math.min(trPage, pages - 1);
  const slice = out.slice(trPage * PAGE, trPage * PAGE + PAGE);
  const ev = r => {
    const e = r[idx.ev], b = [];
    if (e & 4) b.push(["bg-registry", "Registry results"]);
    if (e & 2) b.push(["bg-paper", "Linked paper"]);
    if (e & 1) b.push(["bg-paper", "Publication note"]);
    if (!b.length) b.push(["bg-none", "Nothing found"]);
    return b.map(([c, l]) => `<span class="badge"><i class="sw ${c}"></i>${l}</span>`).join("<br>");
  };
  $("trTable").innerHTML = `<thead><tr><th>Trial</th><th>Title</th><th class="hide-sm">Sponsor</th><th class="num">Completed</th><th class="num hide-sm">Months since</th><th>Found</th></tr></thead><tbody>` +
    (slice.length ? slice.map(r => {
      const id = r[idx.actrn];
      return `<tr><td><a href="https://www.anzctr.org.au/Trial/Registration/TrialReview.aspx?ACTRN=${id.slice(5)}" target="_blank" rel="noopener">${id}</a><div class="small">${esc(r[idx.phase] || r[idx.study_type])}</div></td>` +
        `<td class="trialtitle">${esc(r[idx.title])}</td><td class="hide-sm">${esc(r[idx.sponsor])}</td>` +
        `<td class="num">${r[idx.completion]}</td><td class="num hide-sm">${r[idx.months_since]}</td><td>${ev(r)}</td></tr>`;
    }).join("") : `<tr><td colspan="6">No trials match.</td></tr>`) + "</tbody>";
  $("trPager").innerHTML = `<span>${fmt(out.length)} trials · page ${trPage + 1} of ${fmt(pages)}</span>` +
    `<button id="prev" ${trPage === 0 ? "disabled" : ""}>Previous</button><button id="next" ${trPage >= pages - 1 ? "disabled" : ""}>Next</button>`;
  $("prev").onclick = () => { trPage--; drawTrials(); };
  $("next").onclick = () => { trPage++; drawTrials(); };
}

async function loadTrials() {
  const j = await (await fetch("data/trials.json")).json();
  const idx = Object.fromEntries(j.columns.map((c, i) => [c, i]));
  j.rows.forEach(r => (r._s = `${r[idx.actrn]} ${r[idx.title]} ${r[idx.sponsor]}`.toLowerCase()));
  TR = { idx, rows: j.rows };
  ["trSearch", "trTier", "trStatus"].forEach(id => $(id).addEventListener("input", () => { trPage = 0; drawTrials(); }));
  drawTrials();
}

(async function main() {
  try {
    const [s, sp] = await Promise.all([
      fetch("data/summary.json").then(r => r.json()),
      fetch("data/sponsors.json").then(r => r.json()),
    ]);
    renderSummary(s);
    renderPledge(s);
    renderTrend(s);
    renderSponsors(sp);
    loadTrials();
  } catch (e) {
    document.querySelector("main").insertAdjacentHTML("afterbegin",
      `<div class="wrap callout">Couldn't load the data files (${esc(e.message)}). If you opened this file directly, serve the folder instead: <code>python3 -m http.server -d docs</code>.</div>`);
  }
})();
