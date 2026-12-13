/* Results Owed — shared helpers for every page. Plain JS, no build step. */
"use strict";

const RO = (() => {
  const TIERS = [
    { key: "registry", label: "Results posted", short: "Results posted", cls: "bg-registry", css: "--t-registry" },
    { key: "paper_only", label: "Paper only, nothing in the registry", short: "Paper only", cls: "bg-paper", css: "--t-paper" },
    { key: "none", label: "Nothing found", short: "Nothing found", cls: "bg-none", css: "--t-none" },
  ];
  const fmt = n => (n == null || Number.isNaN(n) ? "–" : Number(n).toLocaleString("en"));
  const pct = v => (v == null ? "–" : `${v}%`);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const $ = id => document.getElementById(id);
  const get = (o, path) => path.split(".").reduce((a, k) => (a == null ? a : a[k]), o);
  const params = () => new URLSearchParams(location.search);

  // ---------------------------------------------------------- registry choice
  const REG_KEY = "ro-registry";
  function registry() {
    const p = params().get("r");
    if (p) return p;
    try { return localStorage.getItem(REG_KEY) || "all"; } catch { return "all"; }
  }
  function setRegistry(r) {
    try { localStorage.setItem(REG_KEY, r); } catch { /* storage unavailable */ }
    const u = new URL(location.href);
    if (r === "all") u.searchParams.delete("r"); else u.searchParams.set("r", r);
    history.replaceState(null, "", u);
    document.dispatchEvent(new CustomEvent("ro:registry", { detail: r }));
  }

  // ---------------------------------------------------------- data
  const cache = {};
  function load(name) {
    if (!cache[name]) cache[name] = fetch(`data/${name}.json`).then(r => {
      if (!r.ok) throw new Error(`${name}.json: HTTP ${r.status}`);
      return r.json();
    });
    return cache[name];
  }
  async function trials() {
    const j = await load("trials");
    if (!j._ready) {
      j.idx = Object.fromEntries(j.columns.map((c, i) => [c, i]));
      const I = j.idx;
      j.rows.forEach(r => (r._s = `${r[I.trial_id]} ${r[I.title]} ${r[I.sponsor]}`.toLowerCase()));
      j._ready = true;
    }
    return j;
  }
  function block(summary, r) {
    return r === "all" ? summary.combined : summary.registries[r] || summary.combined;
  }
  function regNames(summary) { return Object.keys(summary.registries); }

  // ---------------------------------------------------------- chrome
  const PAGES = [
    ["index.html", "Search"], ["findings.html", "Findings"], ["sponsors.html", "Sponsors"],
    ["funders.html", "Funders"], ["method.html", "How it works"],
  ];
  function chrome(summary) {
    const page = location.pathname.split("/").pop() || "index.html";
    const here = page === "trials.html" ? "index.html" : page === "act.html" ? "" : page;
    const hdr = document.createElement("header");
    hdr.className = "site";
    hdr.innerHTML = `<a class="skip" href="#main">Skip to content</a><div class="wrap">
      <a class="brand" href="index.html"><span class="mark" aria-hidden="true"><i></i><i></i><i></i></span>Results Owed</a>
      <nav class="main" aria-label="Main">${PAGES.map(([h, l]) =>
        `<a href="${h}${location.search}"${h === here ? ' aria-current="page"' : ""}>${l}</a>`).join("")}</nav>
    </div>`;
    document.body.prepend(hdr);
    // keep ?r= when navigating
    document.addEventListener("ro:registry", () => {
      hdr.querySelectorAll("nav a").forEach(a => {
        const u = new URL(a.href); const r = registry();
        if (r === "all") u.searchParams.delete("r"); else u.searchParams.set("r", r);
        a.href = u.pathname.split("/").pop() + u.search;
      });
    });
    const ftr = document.createElement("footer");
    ftr.className = "site";
    const regs = summary ? Object.values(summary.registries) : [];
    ftr.innerHTML = `<div class="wrap">
      <p><b>Results Owed</b> is an independent tracker of clinical trials whose results are overdue under the WHO's 2017 joint
        statement. Not affiliated with any registry, the WHO or any funder.</p>
      <p>${regs.map(m => `${esc(m.name)} snapshot ${esc(m.snapshot_date)}`).join(" · ")} · Rebuilt weekly ·
        <a href="act.html">Take action</a> · <a href="method.html#downloads">Download the data</a> · <a href="method.html#validation">How often we're wrong</a></p>
    </div>`;
    document.body.append(ftr);
    if (!$("tip")) { const t = document.createElement("div"); t.className = "tip"; t.id = "tip"; document.body.append(t); }
  }

  function regSwitch(el, summary, { label = "Registry" } = {}) {
    const names = regNames(summary);
    const opts = [["all", names.length > 1 ? "Both registries" : names[0]], ...(names.length > 1 ? names.map(n => [n, n]) : [])];
    el.className = "regbar";
    el.innerHTML = `<span>${label}</span><div class="regswitch" role="group" aria-label="${label}">${opts.map(([k, l]) =>
      `<button type="button" data-r="${k}" aria-pressed="${registry() === k}">${esc(l)}</button>`).join("")}</div>`;
    el.querySelectorAll("button").forEach(b => b.addEventListener("click", () => {
      el.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b));
      setRegistry(b.dataset.r);
    }));
  }

  function fill(root, data) {
    root.querySelectorAll("[data-k]").forEach(el => {
      const v = get(data, el.dataset.k);
      el.textContent = typeof v === "number" && !el.dataset.k.includes("pct") ? fmt(v) : (v ?? "–");
    });
  }

  // ---------------------------------------------------------- tooltip
  function showTip(html, ev) {
    const tip = $("tip");
    tip.innerHTML = html;
    tip.style.display = "block";
    const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
    let x = ev.pageX + pad, y = ev.pageY - h - pad;
    if (x + w > window.scrollX + document.documentElement.clientWidth - 8) x = ev.pageX - w - pad;
    if (y < window.scrollY + 8) y = ev.pageY + pad;
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  const hideTip = () => { const t = $("tip"); if (t) t.style.display = "none"; };
  function tierTip(title, c) {
    return `<div><b>${esc(title)}</b></div>` + TIERS.map(t =>
      `<div class="row"><span class="sw ${t.cls}"></span>${t.short}: <b>${fmt(c[t.key])}</b> (${pct(c["pct_" + t.key])})</div>`
    ).join("") + `<div class="small">${fmt(c.due)} trials past the deadline</div>`;
  }

  // ---------------------------------------------------------- marks
  function segBar(c, { thin = false, labels = true, title = "" } = {}) {
    const wrap = document.createElement("div");
    const bar = document.createElement("div");
    bar.className = "seg" + (thin ? " thin" : "");
    bar.setAttribute("role", "img");
    bar.setAttribute("aria-label", TIERS.map(t => `${t.short} ${pct(c["pct_" + t.key])}`).join(", "));
    TIERS.forEach(t => {
      const d = document.createElement("div");
      d.className = t.cls;
      d.style.flex = `${c[t.key] || 0} 0 0`;
      if (!c[t.key]) d.style.display = "none";
      bar.appendChild(d);
    });
    bar.addEventListener("mousemove", ev => showTip(tierTip(title || "Trials", c), ev));
    bar.addEventListener("mouseleave", hideTip);
    wrap.appendChild(bar);
    if (labels) {
      const lab = document.createElement("div");
      lab.className = "seglabels";
      lab.innerHTML = TIERS.map(t => `<span><i class="sw ${t.cls}"></i>${t.short} <b>${pct(c["pct_" + t.key])}</b></span>`).join("");
      wrap.appendChild(lab);
    }
    return wrap;
  }
  function legend(el) {
    el.className = "legend";
    el.innerHTML = TIERS.map(t => `<span><i class="sw ${t.cls}"></i>${t.short}</span>`).join("");
  }

  // Horizontal bars of one measure (share "nothing found"), with a reference line.
  function hbars(el, rows, { value = r => r.pct_none, label = r => r.group, sub = r => `${fmt(r.due)} trials`, ref = null, tipTitle = r => r.group } = {}) {
    const max = Math.max(...rows.map(value), ref ?? 0, 1);
    el.className = "hbars";
    el.innerHTML = "";
    rows.forEach(r => {
      const d = document.createElement("div");
      d.className = "hbar" + (ref != null ? " ref" : "");
      if (ref != null) d.style.setProperty("--ref", `${(ref / max) * 100}%`);
      d.innerHTML = `<div class="lbl">${esc(label(r))}<small>${esc(sub(r))}</small></div>
        <div class="track"><div class="fill" style="width:${(value(r) / max) * 100}%"></div></div>
        <div class="val">${pct(value(r))}</div>`;
      d.addEventListener("mousemove", ev => showTip(tierTip(tipTitle(r), r), ev));
      d.addEventListener("mouseleave", hideTip);
      el.appendChild(d);
    });
  }

  // 100% stacked columns by year, with annotations.
  function yearChart(el, data, { notes = [] } = {}) {
    el.innerHTML = "";
    if (!data.length) { el.innerHTML = `<p class="small">Not enough data.</p>`; return; }
    const W = 960, H = 320, m = { t: 16 + 14 * Math.max(1, notes.length), r: 8, b: 28, l: 40 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b, band = iw / data.length, bw = Math.min(24, band * 0.7);
    const y = v => m.t + ih - (v / 100) * ih;
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Share of completed trials in each tier, by year of completion");
    const add = (tag, attrs, text) => {
      const e = document.createElementNS(ns, tag);
      for (const k in attrs) e.setAttribute(k, attrs[k]);
      if (text != null) e.textContent = text;
      svg.appendChild(e); return e;
    };
    [0, 25, 50, 75, 100].forEach(v => {
      add("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: "grid" });
      add("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, v + "%");
    });
    const step = data.length > 24 ? 4 : data.length > 12 ? 2 : 1;
    data.forEach((d, i) => {
      const cx = m.l + band * i + band / 2;
      let acc = 0;
      TIERS.forEach((t, ti) => {
        const v = d["pct_" + t.key] || 0, y0 = y(acc), y1 = y(acc + v);
        acc += v;
        const hgt = Math.max(0, y0 - y1 - (ti === 0 ? 0 : 2));
        if (ti === TIERS.length - 1) {
          const r = Math.min(4, hgt, bw / 2), x0 = cx - bw / 2;
          add("path", { d: `M${x0},${y1 + hgt} V${y1 + r} Q${x0},${y1} ${x0 + r},${y1} H${x0 + bw - r} Q${x0 + bw},${y1} ${x0 + bw},${y1 + r} V${y1 + hgt} Z`, fill: `var(${t.css})` });
        } else add("rect", { x: cx - bw / 2, y: y1, width: bw, height: hgt, fill: `var(${t.css})` });
      });
      if ((d.year % step) === 0 || data.length <= 12) add("text", { x: cx, y: H - 8, "text-anchor": "middle" }, String(d.year));
      const hit = add("rect", { x: cx - band / 2, y: m.t, width: band, height: ih, fill: "transparent" });
      hit.addEventListener("mousemove", ev => showTip(tierTip(`Completed in ${d.year}`, d), ev));
      hit.addEventListener("mouseleave", hideTip);
    });
    notes.forEach(([yr, txt], k) => {
      const i = data.findIndex(d => d.year === yr);
      if (i < 0) return;
      const lx = m.l + band * i;
      // Labels stack upward so neighbouring notes never overlap.
      const ty = m.t - 8 - 14 * (notes.length - 1 - k);
      add("line", { x1: lx, x2: lx, y1: ty - 10, y2: m.t + ih, class: "annot" });
      add("text", { x: lx + 4, y: ty, class: "annot-text" }, txt);
    });
    el.appendChild(svg);
  }

  function yearTable(el, data) {
    el.innerHTML = `<table><thead><tr><th>Year</th><th class="num">Trials</th>${TIERS.map(t => `<th class="num">${t.short}</th>`).join("")}</tr></thead><tbody>` +
      data.map(d => `<tr><td>${d.year}</td><td class="num">${fmt(d.due)}</td>${TIERS.map(t => `<td class="num">${fmt(d[t.key])} (${pct(d["pct_" + t.key])})</td>`).join("")}</tr>`).join("") +
      "</tbody></table>";
  }

  // ---------------------------------------------------------- trial detail
  const EV = [
    [4, "Results posted in the registry"],
    [16, "Results posted on ClinicalTrials.gov, where the trial is also registered"],
    [2, "A paper the registry itself linked to the trial"],
    [1, "A citation in the registry's free-text publication field"],
    [8, "A paper carrying the trial ID, found by our PubMed / Europe PMC / PMC full-text search"],
  ];
  // One plain-language sentence saying where this trial stands.
  function verdict(row, idx) {
    const tier = row[idx.tier], m = row[idx.months_since], yrs = Math.floor(m / 12);
    const ago = yrs >= 2 ? `${yrs} years` : `${fmt(m)} months`;
    if (tier === "registry") return { cls: "v-ok", head: "Results posted", text: "Results for this trial are public in a registry." };
    if (tier === "paper_only") return { cls: "v-part", head: "Paper only", text: `A paper exists, but no results were posted to the registry, as funders pledged. Ended ${ago} ago.` };
    return { cls: "v-bad", head: "Nothing found", text: `No results found anywhere, ${ago} after this trial ended.` };
  }

  async function trialPanel(row, idx) {
    let dlg = $("trialPanel");
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.className = "panel"; dlg.id = "trialPanel";
      document.body.append(dlg);
      dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); });
    }
    const id = row[idx.trial_id], ev = row[idx.ev], tier = row[idx.tier];
    const t = TIERS.find(x => x.key === tier);
    const WHERE = { pubmed_si: "ID in PubMed's registry field", epmc_abstract: "ID in the abstract",
      epmc_search: "ID found by Europe PMC", pmc_fulltext: "ID in the full text (may be only a citation)" };
    const papers = (await load("papers").catch(() => ({})))[id] || [];
    const reg = row[idx.registry];
    dlg.innerHTML = `<div class="inner">
      <button class="close" type="button" aria-label="Close">Close</button>
      <p class="kicker">${esc(reg)} · <span class="tid">${esc(id)}</span></p>
      <h2 style="margin-right:70px">${esc(row[idx.title])}</h2>
      ${(v => `<div class="verdict ${v.cls}"><b>${v.head}</b><span>${esc(v.text)}</span></div>`)(verdict(row, idx))}
      <dl class="facts">
        <dt>Sponsor</dt><dd>${esc(row[idx.sponsor])}</dd>
        <dt>Status</dt><dd>${esc(row[idx.status])}</dd>
        <dt>Completed</dt><dd>${esc(row[idx.completion])} · ${fmt(row[idx.months_since])} months ago</dd>
        <dt>Phase · type</dt><dd>${esc(row[idx.phase])} · ${esc(row[idx.study_type])}</dd>
        <dt>Participants</dt><dd>${row[idx.participants] > 0 ? fmt(row[idx.participants]) : "Not stated"}</dd>
        ${row[idx.nct] ? `<dt>Also registered</dt><dd>${row[idx.nct].split("; ").map(n => `<a href="https://clinicaltrials.gov/study/${esc(n)}" target="_blank" rel="noopener">${esc(n)}</a>`).join(", ")}</dd>` : ""}
        ${row[idx.conditions] ? `<dt>Condition area</dt><dd>${esc(row[idx.conditions])}</dd>` : ""}
      </dl>
      <h3>What we checked</h3>
      <ul class="evlist">${EV.filter(([bit]) => bit !== 16 || row[idx.nct]).map(([bit, l]) => `<li><span class="mark ${ev & bit ? "yes" : "no"}">${ev & bit ? "✓" : "–"}</span><span>${l}${ev & bit ? "" : ": <span class='muted'>none found</span>"}</span></li>`).join("")}</ul>
      ${papers.length ? `<h3>Articles carrying this trial's ID</h3><ul class="evlist">${papers.map(p => `<li><span class="mark ${p[4] ? "yes" : "no"}">${p[4] ? "✓" : "·"}</span><span>${p[0] || p[1] ? `<a href="${p[0] ? `https://pubmed.ncbi.nlm.nih.gov/${esc(p[0])}/` : `https://doi.org/${esc(p[1])}`}" target="_blank" rel="noopener">${esc(p[2] || "Untitled")}</a>` : esc(p[2])} <span class="muted">${esc(p[3])}${WHERE[p[5]] ? ` · ${WHERE[p[5]]}` : ""}</span>${p[4] ? "" : `<br><span class="small">Not counted as this trial's results: a review, protocol, or published before the trial ended.</span>`}</span></li>`).join("")}</ul>` : ""}
      <p style="margin-top:18px">${tier !== "registry" ? `<a class="btn primary" href="act.html?trial=${encodeURIComponent(id)}#participants">Ask for the results</a> ` : ""}<a class="btn" href="${esc(row[idx.url])}" target="_blank" rel="noopener">Open the registry record</a></p>
      <p class="small">"Nothing found" means nothing in the registry and no article we could link through the trial ID. It does not prove results were withheld. If you know of results we missed, the sponsor can add them to the registry record.</p>
    </div>`;
    dlg.querySelector(".close").onclick = () => dlg.close();
    if (!dlg.open) dlg.showModal();
    const u = new URL(location.href); u.searchParams.set("trial", id); history.replaceState(null, "", u);
    dlg.addEventListener("close", () => { const v = new URL(location.href); v.searchParams.delete("trial"); history.replaceState(null, "", v); }, { once: true });
  }

  // Fade sections' cards in as they scroll into view (skipped for reduced motion).
  function reveal() {
    if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const els = [...document.querySelectorAll("main > section:not(:first-child) .card, main > section:not(:first-child) h2, main > section:not(:first-child) .tablewrap")]
      .filter(el => el.getBoundingClientRect().top > innerHeight);
    const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { rootMargin: "0px 0px -8% 0px" });
    els.forEach(el => { el.classList.add("reveal"); io.observe(el); });
  }

  async function boot(fn) {
    let summary = null;
    try { summary = await load("summary"); } catch (e) { console.error(e); }
    chrome(summary);
    if (!summary) {
      document.querySelector("main").insertAdjacentHTML("afterbegin",
        `<div class="wrap callout warn">Couldn't load the data files. If you opened this page from disk, serve the folder instead: <code>python3 -m http.server -d docs</code>.</div>`);
      return;
    }
    try { await fn(summary); } catch (e) {
      console.error(e);
      document.querySelector("main").insertAdjacentHTML("afterbegin", `<div class="wrap callout warn">Something went wrong drawing this page: ${esc(e.message)}</div>`);
    }
  }

  return { TIERS, fmt, pct, esc, $, get, params, registry, setRegistry, load, trials, block, regNames,
           regSwitch, fill, showTip, hideTip, tierTip, segBar, legend, hbars, yearChart, yearTable,
           trialPanel, verdict, boot };
})();
