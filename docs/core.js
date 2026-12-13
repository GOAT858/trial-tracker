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
    ["trials.html", "Search trials"], ["check.html", "Check a list"], ["preprints.html", "Preprints"], ["data.html", "Data & downloads"], ["findings.html", "Findings"],
    ["sponsors.html", "Sponsors"], ["funders.html", "Funders"], ["method.html", "Method"],
  ];
  const REPO = "https://github.com/GOAT858/trial-tracker";
  function chrome(summary) {
    // Hosts with clean URLs (e.g. Cloudflare Pages) serve "/trials" for "trials.html".
    const last = location.pathname.split("/").pop();
    const here = !last ? "index.html" : /\.html$/.test(last) ? last : last + ".html";
    const snap = summary ? Object.values(summary.registries).map(m => m.snapshot_date).sort().pop() : "";
    const hdr = document.createElement("header");
    hdr.className = "site";
    hdr.innerHTML = `<a class="skip" href="#main">Skip to content</a>
    <div class="topbar"><div class="wrap"><span>Independent register of overdue clinical trial results · ANZCTR and ISRCTN</span>
      <span>${snap ? `Data snapshot ${esc(snap)} · ` : ""}<a href="data.html">Download data</a></span></div></div>
    <div class="wrap mast">
      <a class="brand" href="index.html" aria-label="Results Owed, home"><svg class="mark" viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" rx="9" fill="#0B3D6E"/><circle cx="20" cy="20" r="11" fill="none" stroke="#fff" stroke-width="5.5" stroke-dasharray="45.6 23.5" transform="rotate(-90 20 20)"/><circle cx="20" cy="20" r="11" fill="none" stroke="#FF5A4E" stroke-width="5.5" stroke-dasharray="19.5 49.6" stroke-dashoffset="-47.8" transform="rotate(-90 20 20)"/></svg><span class="wm"><b>Results <em>Owed</em></b><small>Overdue Results Register</small></span></a>
      ${here === "index.html" ? "" : `<form class="hsearch" action="trials.html" role="search"><label class="visually-hidden" for="hq">Search trials</label><input id="hq" name="q" type="search" placeholder="Search trials by ID, title, sponsor"><button type="submit">Search</button></form>`}
    </div>
    <nav class="main" aria-label="Main"><div class="wrap">${PAGES.map(([h, l]) =>
        `<a href="${h}${location.search.includes("r=") ? location.search.replace(/.*?(r=[A-Z]+).*/, "?$1") : ""}"${h === here ? ' aria-current="page"' : ""}>${l}</a>`).join("")}</div></nav>`;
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
    ftr.innerHTML = `<div class="wrap cols">
      <div><b>Results Owed</b><p>An independent register of clinical trials whose results are overdue under the WHO's 2017 joint
        statement on public disclosure of results. Not affiliated with any registry, the WHO or any funder.</p></div>
      <div><b>Data</b><p>${regs.map(m => `${esc(m.name)} snapshot ${esc(m.snapshot_date)}`).join("<br>")}<br>
        <a href="data.html">Downloads and data dictionary</a><br><a href="data.html#cite">How to cite</a></p></div>
      <div><b>Help</b><p><a href="act.html">If you took part in a trial</a><br><a href="act.html#sponsors">If you run trials</a><br>
        <a href="method.html">Method</a> · <a href="method.html#validation">Validation</a> · <a href="method.html#limits">Limitations</a></p></div>
      <div><b>Source</b><p><a href="${REPO}">Code and history on GitHub</a><br>Rebuilt weekly from public data.</p></div>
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
    const id = row[idx.trial_id], ev = row[idx.ev], tier = row[idx.tier], reg = row[idx.registry];
    const WHERE = { pubmed_si: "ID in PubMed's registry field", epmc_abstract: "ID in the title or abstract",
      epmc_search: "ID found by Europe PMC", pmc_fulltext: "ID in the full text (may be only a citation)" };
    const papers = (await load("papers").catch(() => ({})))[id] || [];
    const subs = ((await load("submissions").catch(() => ({}))).items || []).filter(x => (x.trial_id || "").toUpperCase() === id.toUpperCase() ||
      (row[idx.nct] || "").split("; ").includes((x.trial_id || "").toUpperCase()));
    const v = verdict(row, idx);
    const rec = recordObject(row, idx);
    const cite = `Results Owed. Trial record ${id}: ${v.head.toLowerCase()}. Data snapshot ${rec.snapshot || ""}. ${location.origin}${location.pathname.replace(/[^/]*$/, "")}trials.html?trial=${id}`;
    dlg.innerHTML = `<div class="inner">
      <div class="rechead"><span class="recid">${esc(id)}</span><span class="tag ${v.cls}">${v.head}</span>
        <button class="close" type="button" aria-label="Close">Close</button></div>
      <h2>${esc(row[idx.title])}</h2>
      <div class="verdict ${v.cls}"><b>${v.head}</b><span>${esc(v.text)}</span></div>
      <h3>Trial details</h3>
      <table class="kv"><tbody>
        <tr><th>Registry</th><td>${esc(reg)} · <a href="${esc(row[idx.url])}" target="_blank" rel="noopener">view the registry record</a></td></tr>
        <tr><th>Sponsor</th><td>${esc(row[idx.sponsor])}${row[idx.sponsor_type] ? ` <span class="muted">(${esc(row[idx.sponsor_type])})</span>` : ""}</td></tr>
        <tr><th>Status</th><td>${esc(row[idx.status])}</td></tr>
        <tr><th>Completed</th><td>${esc(row[idx.completion])} · ${fmt(row[idx.months_since])} months before the snapshot</td></tr>
        <tr><th>Phase</th><td>${esc(row[idx.phase])}</td></tr>
        <tr><th>Study type</th><td>${esc(row[idx.study_type])}</td></tr>
        <tr><th>Participants</th><td>${row[idx.participants] > 0 ? fmt(row[idx.participants]) : "Not stated"}</td></tr>
        ${row[idx.conditions] ? `<tr><th>Condition area</th><td>${esc(row[idx.conditions])}</td></tr>` : ""}
        ${row[idx.nct] ? `<tr><th>Also registered</th><td>${row[idx.nct].split("; ").map(n => `<a href="https://clinicaltrials.gov/study/${esc(n)}" target="_blank" rel="noopener">${esc(n)}</a>`).join(", ")}</td></tr>` : ""}
      </tbody></table>
      <h3>What was checked</h3>
      <ul class="evlist">${EV.filter(([bit]) => bit !== 16 || row[idx.nct]).map(([bit, l]) => `<li><span class="mark ${ev & bit ? "yes" : "no"}">${ev & bit ? "✓" : "–"}</span><span>${l}${ev & bit ? "" : ": <span class='muted'>none found</span>"}</span></li>`).join("")}</ul>
      ${papers.length ? `<h3>Articles carrying this trial's ID</h3><ul class="evlist">${papers.map(p => `<li><span class="mark ${p[4] ? "yes" : "no"}">${p[4] ? "✓" : "·"}</span><span>${p[0] || p[1] ? `<a href="${p[0] ? `https://pubmed.ncbi.nlm.nih.gov/${esc(p[0])}/` : `https://doi.org/${esc(p[1])}`}" target="_blank" rel="noopener">${esc(p[2] || "Untitled")}</a>` : esc(p[2])} <span class="muted">${esc(p[3])}${WHERE[p[5]] ? ` · ${WHERE[p[5]]}` : ""}</span>${p[4] ? "" : `<br><span class="small">Not counted as this trial's results: a review, protocol, or published before the trial ended.</span>`}</span></li>`).join("")}</ul>` : ""}
      ${subs.length ? `<h3>Community submissions</h3><ul class="evlist">${subs.map(x => `<li><span class="mark no">↗</span><span><a href="${esc(x.link)}" target="_blank" rel="noopener">${esc(x.title)}</a>
        <span class="muted">· ${esc(x.org)} · listed ${esc(x.accepted)}</span><br><span class="small">Preprint or results submitted by the ${esc((x.relationship || "").toLowerCase())}; not peer reviewed and not counted in this trial's outcome.
        <a href="${esc(x.issue)}" target="_blank" rel="noopener">Review record</a></span></span></li>`).join("")}</ul>` : ""}
      <div class="actions">
        ${tier !== "registry" ? `<a class="btn primary" href="act.html?trial=${encodeURIComponent(id)}#participants">Ask for the results</a>` : ""}
        <button type="button" class="btn" data-act="json">Download record (JSON)</button>
        <button type="button" class="btn" data-act="cite">Copy citation</button>
        <button type="button" class="btn" data-act="link">Copy link</button>
        ${tier !== "registry" ? `<a class="btn" href="preprints.html?trial=${encodeURIComponent(id)}#submit">Submit a preprint or results</a>` : ""}
        <a class="btn" target="_blank" rel="noopener" href="${REPO}/issues/new?title=${encodeURIComponent(`Correction: ${id}`)}&body=${encodeURIComponent(`Trial: ${id}\nCurrently shown as: ${v.head}\nData snapshot: ${rec.snapshot}\n\nWhat we missed (link to the results, the paper's PMID or DOI, or the registry record):\n\n\nYour relationship to the trial (optional):\n`)}">Report a missed result</a>
      </div>
      <p class="small">"Nothing found" means nothing in the registry and no article we could link through the trial ID. It does not prove
        results were withheld. If results exist that we missed, the sponsor can add them to the registry record and the next weekly rebuild will pick them up.</p>
    </div>`;
    dlg.querySelector(".close").onclick = () => dlg.close();
    const link = `${location.origin}${location.pathname.replace(/[^/]*$/, "")}trials.html?trial=${id}`;
    dlg.querySelectorAll("[data-act]").forEach(b => b.onclick = async () => {
      if (b.dataset.act === "json") return download(`${id}.json`, JSON.stringify({ ...rec, articles: papers.map(p => ({ pmid: p[0], doi: p[1], title: p[2], year: p[3], counted_as_results: !!p[4], found_via: p[5] })) }, null, 2), "application/json");
      const text = b.dataset.act === "cite" ? cite : link;
      try { await navigator.clipboard.writeText(text); b.textContent = "Copied"; } catch { prompt("Copy this", text); }
    });
    if (!dlg.open) dlg.showModal();
    const u = new URL(location.href); u.searchParams.set("trial", id); history.replaceState(null, "", u);
    dlg.addEventListener("close", () => { const w = new URL(location.href); w.searchParams.delete("trial"); history.replaceState(null, "", w); }, { once: true });
  }

  // ---------------------------------------------------------- exports
  // One trial as a flat record with the same columns as trials.csv (completion_source aside).
  const EVCOLS = [["registry_results", 4], ["linked_paper", 2], ["legacy_citation", 1], ["literature_match", 8], ["ctgov_results", 16]];
  const CSVCOLS = ["registry", "trial_id", "title", "sponsor", "sponsor_type", "status", "phase", "study_type", "completion",
    "months_since", "participants", "conditions", "tier", ...EVCOLS.map(c => c[0]), "nct", "url"];
  let SNAP = "";
  function recordObject(row, idx) {
    const o = {};
    CSVCOLS.forEach(c => {
      const ec = EVCOLS.find(x => x[0] === c);
      o[c] = ec ? !!(row[idx.ev] & ec[1]) : row[idx[c]] ?? "";
    });
    o.snapshot = SNAP;
    return o;
  }
  function toCSV(rows, idx) {
    const q = v => { const s = String(v ?? ""); return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
    const lines = [CSVCOLS.join(",")];
    rows.forEach(r => { const o = recordObject(r, idx); lines.push(CSVCOLS.map(c => q(o[c])).join(",")); });
    return lines.join("\r\n") + "\r\n";
  }
  function download(name, text, type = "text/csv") {
    const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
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
    if (summary) SNAP = Object.values(summary.registries).map(m => m.snapshot_date).sort().pop();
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
           trialPanel, verdict, recordObject, toCSV, download, CSVCOLS, REPO, boot, SNAP: () => SNAP };
})();
