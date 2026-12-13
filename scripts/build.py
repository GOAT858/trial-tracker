"""Build the tracker's data files from registry snapshots + literature links.

For each registry adapter in scripts/registries/ whose snapshot is present:

  * A trial is DUE if it is Completed (or Stopped early) and its primary
    completion was more than 12 months before that registry's snapshot date
    (WHO joint statement on public disclosure of results, 18 May 2017).
  * Each due trial is put in exactly one tier:
      registry    results posted in the registry itself
      paper_only  no registry results, but a publication exists: one the
                  registry links, a citation in a free-text publication field,
                  or an article our own literature search found that carries
                  the trial ID (PubMed / Europe PMC) and plausibly reports it
      none        none of the above

Every judgement call is made in the trial's favour, so "none" is a floor.

Writes JSON + CSV into docs/data/ (docs/ is served by GitHub Pages).

Usage: python scripts/build.py
"""

import csv
import importlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TIERS, is_results_candidate, norm, pct, tier_counts  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data"
LIT = ROOT / "data" / "literature"
REGISTRY_MODULES = ["anzctr", "isrctn"]
MIN_SPONSOR_TRIALS = 10
RECENT_FROM = pd.Timestamp("2018-01-01")  # first full year after the WHO joint statement
MIN_FUNDER_TRIALS = 10
FUNDER_ALIASES = [
    (r"\bNHMRC\b|national health (and|&) medical research council", "National Health and Medical Research Council (NHMRC)"),
    (r"\bMRFF\b|medical research future fund", "Medical Research Future Fund (MRFF)"),
    (r"australian research council|\bARC\b", "Australian Research Council"),
]
NOT_A_FUNDER = re.compile(r"^\s*(un-?funded|self[- ]?funded|none|nil|no funding|not applicable|n/?a|investigator[- ]initiated|internal)\b", re.I)
# Trials bigger than this are usually population campaigns or record-linkage
# studies; they are counted separately so they don't swamp the volunteer total.
MAX_PARTICIPANTS = 5000


def load_registries():
    out = []
    for name in REGISTRY_MODULES:
        mod = importlib.import_module(f"registries.{name}")
        try:
            df, quality, meta = mod.load()
        except FileNotFoundError as e:
            print(f"[{name}] skipped: no snapshot ({e})")
            continue
        out.append((df, quality, meta))
        print(f"[{meta['name']}] {len(df)} trials, snapshot {meta['snapshot_date']}")
    return out


def load_links(registry):
    """Literature links: trial id digits -> list of article dicts."""
    p = LIT / registry.lower() / "links.csv"
    links = defaultdict(list)
    if not p.exists():
        return links
    for r in csv.DictReader(p.open()):
        links[r["id_digits"]].append(r)
    return links


def sponsor_keys(due):
    """Merge spelling variants; keep same-named organisations in different
    countries apart; never name individuals."""
    is_indiv = due["sponsor_type"] == "Individual"
    due["name_key"] = due["sponsor_raw"].map(norm)
    country = due["sponsor_country"].fillna("")
    usual = (due.assign(c=country)[country != ""].groupby(["registry", "name_key"])["c"]
             .agg(lambda s: s.value_counts().index[0]))
    fill = pd.Series([usual.get((r, n), "") for r, n in zip(due["registry"], due["name_key"])],
                     index=due.index)
    country = country.where(country != "", fill)
    due["sponsor_key"] = due["registry"] + "|" + due["name_key"] + "|" + country
    display = (due[~is_indiv].groupby("sponsor_key")["sponsor_raw"]
               .agg(lambda s: s.value_counts().index[0]))
    shared = due[~is_indiv].groupby(["registry", "name_key"])["sponsor_key"].nunique()
    for key in display.index:
        reg, name_key, ctry = key.split("|", 2)
        if shared.get((reg, name_key), 1) > 1 and ctry:
            display[key] = f"{display[key]} ({ctry})"
    due["sponsor"] = due["sponsor_key"].map(display)
    due.loc[is_indiv, "sponsor"] = "Individual investigator"
    due.loc[is_indiv, "sponsor_key"] = ""
    return due


def participants_block(df):
    """Volunteers in interventional trials, by tier (floor: big trials apart)."""
    iv = df[df["study_type"].str.lower().str.startswith("interventional")]
    p = iv["participants"]
    ok = p.notna() & (p > 0) & (p <= MAX_PARTICIPANTS)
    out = {"max_per_trial": MAX_PARTICIPANTS,
           "interventional_trials": len(iv),
           "trials_counted": int(ok.sum()),
           "trials_over_cap": int((p > MAX_PARTICIPANTS).sum()),
           "trials_unknown": int((p.isna() | (p <= 0)).sum())}
    for t in TIERS:
        sel = ok & (iv["tier"] == t)
        out[t] = int(p[sel].sum())
        out[t + "_trials"] = int(sel.sum())
    out["total"] = sum(out[t] for t in TIERS)
    out["final_share"] = pct(int((ok & (iv["participants_source"] == "final")).sum()), int(ok.sum()))
    return out


def group_stats(df, col, min_n=1):
    rows = []
    for k, g in df.groupby(col, dropna=False):
        if len(g) >= min_n:
            rows.append({"group": "Not stated" if pd.isna(k) or k == "" else str(k), **tier_counts(g)})
    return sorted(rows, key=lambda r: -r["due"])


def summarise(comp, due, snapshot):
    """Aggregate block for one registry (or the combined set)."""
    out = {
        "headline": tier_counts(comp),
        "headline_24m": tier_counts(comp[comp["pc"] <= snapshot - pd.DateOffset(months=24)])
        if snapshot is not None else None,
        "stopped_early": tier_counts(due[due["due_status"] == "Stopped early"]),
        # Trials that completed after the 2017 statement: the pledge's own era.
        "since_pledge": tier_counts(comp[comp["pc"] >= RECENT_FROM]),
        "participants_since_pledge": participants_block(comp[comp["pc"] >= RECENT_FROM]),
        "participants": participants_block(comp),
        "participants_stopped_early": participants_block(due[due["due_status"] == "Stopped early"]),
        "evidence": {
            "registry_results": int(comp["registry_results"].sum()),
            "linked_paper": int(comp["linked_paper"].sum()),
            "legacy_citation": int(comp["legacy_citation"].sum()),
            "ctgov_results": int(comp["ctgov_results"].sum()),
            "ctgov_only": int((comp["ctgov_results"] & ~comp["registry_results"]).sum()),
            "names_nct": int(comp["nct"].map(bool).sum()),
            "lit_results": int(comp["lit_results"].sum()),
            "lit_other_only": int((comp["lit_other"] & ~comp["lit_results"]).sum()),
            # trials our own search moved out of "nothing found"
            "rescued_by_search": int((comp["lit_results"] & ~comp["registry_results"] & ~comp["ctgov_results"]
                                      & ~comp["linked_paper"] & ~comp["legacy_citation"]).sum()),
        },
        "by_year": [{"year": int(y), **tier_counts(g)}
                    for y, g in comp.groupby("year") if len(g) >= 20],
        "by_sponsor_type": group_stats(comp, "sponsor_type"),
        "by_phase": group_stats(comp, "phase"),
        "by_study_type": group_stats(comp, "study_type"),
    }
    cond = comp[["conditions", "tier"]].explode("conditions").dropna()
    out["by_condition"] = group_stats(cond, "conditions", min_n=20)
    return out


def funder_tables(comp, due):
    sig = json.loads((ROOT / "data" / "pledge_signatories.json").read_text())
    fl = comp[["registry", "trial_id", "funders", "tier", "pc"]].explode("funders").dropna(subset=["funders"])
    fl = fl[fl["funders"].astype(str).str.strip() != ""]
    names = fl["funders"].astype(str)
    signatories, trial_lists = [], {}
    for s in sig["signatories"]:
        m = names.str.contains(s["pattern"], case=False, regex=True)
        if s["exclude"]:
            m &= ~names.str.contains(s["exclude"], case=False, regex=True)
        hit = fl[m].drop_duplicates("trial_id")
        if hit.empty:
            continue
        hit = comp[comp["trial_id"].isin(set(hit["trial_id"]))]
        joined = pd.Timestamp(s["joined"])
        deadline = joined + pd.DateOffset(months=12)  # policy due 12 months after signing
        after = hit[hit["pc"] >= deadline]
        trial_lists[s["name"]] = sorted(hit["trial_id"].tolist())
        signatories.append({
            "funder": s["name"], "joined": s["joined"],
            "policy_deadline": str(deadline.date()),
            "registries": sorted(hit["registry"].unique().tolist()),
            "matched_names": int(names[m].nunique()),
            "all": tier_counts(hit),
            "after": tier_counts(after),
        })
    signatories.sort(key=lambda r: -r["all"]["due"])

    # Canonical funder keys: a signatory pattern wins; then known aliases;
    # then the generic name normaliser. "Unfunded"-type entries are dropped.
    canon = [(re.compile(s["pattern"], re.I), re.compile(s["exclude"], re.I) if s["exclude"] else None, s["name"])
             for s in sig["signatories"]]
    canon += [(re.compile(p, re.I), None, n) for p, n in FUNDER_ALIASES]

    def fkey(name):
        for pat, exc, label in canon:
            if pat.search(name) and not (exc and exc.search(name)):
                return label
        return norm(name)

    fl["fkey"] = fl["funders"].astype(str).map(fkey)
    fl = fl[~fl["funders"].astype(str).str.contains(NOT_A_FUNDER, regex=True)]
    other = []
    for key, g in fl.groupby("fkey"):
        g = g.drop_duplicates("trial_id")
        if len(g) < MIN_FUNDER_TRIALS or not key:
            continue
        hit = comp[comp["trial_id"].isin(set(g["trial_id"]))]
        is_canon = any(key == c[2] for c in canon)
        other.append({
            "funder": key if is_canon else g["funders"].value_counts().index[0],
            "registries": sorted(hit["registry"].unique().tolist()),
            "spellings": int(g["funders"].nunique()),
            **tier_counts(hit),
        })
    other.sort(key=lambda r: (-r["none"], -r["due"]))
    return {"pledge_text": sig["pledge"], "source": sig["source"],
            "signatories": signatories, "all_funders": other}, trial_lists


def load_ctgov():
    """NCT number -> results posted on ClinicalTrials.gov (scripts/link_ctgov.py)."""
    p = ROOT / "data" / "literature" / "ctgov.json"
    if not p.exists():
        return {}, None
    d = json.loads(p.read_text())
    return {k: v for k, v in d["studies"].items() if v["has_results"]}, d["checked_utc"][:10]


def main():
    regs = load_registries()
    ctgov, ctgov_date = load_ctgov()
    if not regs:
        sys.exit("No registry snapshots found. Run the download scripts first.")

    frames, registry_info = [], {}
    papers = {}
    for df, quality, meta in regs:
        snapshot = pd.Timestamp(meta["snapshot_date"])
        cutoff = snapshot - pd.DateOffset(months=12)
        links = load_links(meta["name"])
        completed = df["due_status"] == "Completed"
        quality.update({
            "records": len(df),
            "completed_total": int(completed.sum()),
            "completed_no_date": int((completed & df["pc"].isna()).sum()),
            "completed_not_yet_due": int((completed & (df["pc"] > cutoff)).sum()),
            "completed_date_in_future": int((completed & (df["pc"] > snapshot)).sum()),
            "literature_links": sum(len(v) for v in links.values()),
            "literature_trials": len(links),
        })
        due = df[df["due_status"].notna() & df["pc"].notna() & (df["pc"] <= cutoff)].copy()
        due["snapshot"] = snapshot
        lit_res, lit_oth = [], []
        for tid, digits, pc in zip(due["trial_id"], due["id_digits"], due["pc"]):
            arts = links.get(digits, [])
            res = [a for a in arts if is_results_candidate(a["title"], a["pubtypes"], a["year"], pc.year)]
            lit_res.append(bool(res))
            lit_oth.append(len(arts) > len(res))
            if arts:
                papers[tid] = [[a.get("pmid") or "", a.get("doi") or "", a["title"][:220],
                                str(a["year"])[:4], int(a in res), a["where"]] for a in arts[:6]]
        due["lit_results"] = lit_res
        due["lit_other"] = lit_oth
        due["ctgov_results"] = due["nct"].map(lambda v: any(n in ctgov for n in (v or [])))
        quality["names_nct"] = int(due["nct"].map(bool).sum())
        frames.append(due)
        registry_info[meta["name"]] = {**meta, "quality": quality, "cutoff_date": str(cutoff.date())}

    due = pd.concat(frames, ignore_index=True)
    due["tier"] = "none"
    due.loc[due["linked_paper"] | due["legacy_citation"] | due["lit_results"], "tier"] = "paper_only"
    # Results posted on ClinicalTrials.gov for a dual-registered trial count as
    # registry results: they are public, structured and on a WHO-recognised
    # registry, even if not on the registry this trial is listed under here.
    due.loc[due["registry_results"] | due["ctgov_results"], "tier"] = "registry"
    due["months_since"] = ((due["snapshot"] - due["pc"]).dt.days / 30.44).round().astype(int)
    due["year"] = due["pc"].dt.year
    due = sponsor_keys(due)
    comp = due[due["due_status"] == "Completed"]

    summary = {"built": datetime.now().isoformat(timespec="seconds"),
               "registries": {}, "min_sponsor_trials": MIN_SPONSOR_TRIALS,
               "min_funder_trials": MIN_FUNDER_TRIALS}
    for name, info in registry_info.items():
        c, d = comp[comp["registry"] == name], due[due["registry"] == name]
        summary["registries"][name] = {**info, **summarise(c, d, pd.Timestamp(info["snapshot_date"]))}
    summary["combined"] = summarise(comp, due, None)
    summary["combined"]["registries"] = list(registry_info)
    summary["funders"], funder_trials = funder_tables(comp, due)

    sponsors = []
    for key, g in comp[comp["sponsor_key"] != ""].groupby("sponsor_key"):
        if len(g) < MIN_SPONSOR_TRIALS:
            continue
        early = g["phase"].astype(str).str.contains(r"Phase 0|Phase 1\b|Phase I\b", regex=True)
        iv = g[g["study_type"].str.lower().str.startswith("interventional")]
        p = iv["participants"]
        vol_ok = p.notna() & (p > 0) & (p <= MAX_PARTICIPANTS)
        vol = int(p[(iv["tier"] == "none") & vol_ok].sum())
        rec = g[g["pc"] >= RECENT_FROM]
        rec_vol = int(p[(iv["tier"] == "none") & vol_ok & (iv["pc"] >= RECENT_FROM)].sum())
        sponsors.append({
            "reg": g["registry"].iat[0],
            "sponsor": g["sponsor"].iat[0],
            "type": g["sponsor_type"].mode().iat[0],
            "country": g["sponsor_country"].mode().iat[0] if (g["sponsor_country"] != "").any() else "",
            "spellings": int(g["sponsor_raw"].nunique()),
            "pct_early_phase": pct(int(early.sum()), len(g)),
            "volunteers_none": vol,
            "oldest_none": str(g.loc[g["tier"] == "none", "pc"].min().date()) if (g["tier"] == "none").any() else "",
            **tier_counts(g),
            # The same figures for trials completed after the 2017 statement.
            "recent": {**tier_counts(rec), "volunteers_none": rec_vol},
        })
    sponsors.sort(key=lambda r: (-r["none"], -r["due"]))
    summary["sponsors_ranked"] = len(sponsors)
    summary["recent_from"] = str(RECENT_FROM.date())
    summary["ctgov_checked"] = ctgov_date

    # --- write ---------------------------------------------------------------
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=str))
    (OUT / "sponsors.json").write_text(json.dumps(sponsors, separators=(",", ":")))
    (OUT / "papers.json").write_text(json.dumps(papers, separators=(",", ":")))
    (OUT / "funder_trials.json").write_text(json.dumps(funder_trials, separators=(",", ":")))

    due = due.sort_values("months_since", ascending=False)
    trials = pd.DataFrame({
        "registry": due["registry"], "trial_id": due["trial_id"], "title": due["title"],
        "sponsor": due["sponsor"], "sponsor_type": due["sponsor_type"],
        "status": due["due_status"], "phase": due["phase"], "study_type": due["study_type"],
        "completion": due["pc"].dt.strftime("%Y-%m-%d"), "completion_source": due["pc_source"],
        "months_since": due["months_since"],
        "participants": due["participants"].fillna(-1).astype(int),
        "conditions": due["conditions"].map(lambda v: "; ".join(v)),
        "tier": due["tier"],
        "registry_results": due["registry_results"], "linked_paper": due["linked_paper"],
        "legacy_citation": due["legacy_citation"], "literature_match": due["lit_results"],
        "ctgov_results": due["ctgov_results"], "nct": due["nct"].map(lambda v: "; ".join(v or [])),
        "url": due["url"],
    })
    trials.to_csv(OUT / "trials.csv", index=False)
    pd.DataFrame(sponsors).to_csv(OUT / "sponsors.csv", index=False)
    pd.DataFrame([{**{k: v for k, v in s.items() if k not in ("all", "after")},
                   **{f"all_{k}": v for k, v in s["all"].items()},
                   **{f"after_{k}": v for k, v in s["after"].items()}}
                  for s in summary["funders"]["signatories"]]).to_csv(OUT / "pledge_signatories.csv", index=False)

    compact = trials[["registry", "trial_id", "title", "sponsor", "status", "phase", "study_type",
                      "completion", "months_since", "participants", "conditions", "tier"]].copy()
    compact["ev"] = (trials["registry_results"].astype(int) * 4 + trials["linked_paper"].astype(int) * 2
                     + trials["legacy_citation"].astype(int) + trials["literature_match"].astype(int) * 8
                     + trials["ctgov_results"].astype(int) * 16)
    compact["url"] = trials["url"]
    compact["nct"] = trials["nct"]
    compact["sponsor_type"] = trials["sponsor_type"]
    (OUT / "trials.json").write_text(json.dumps(
        {"columns": list(compact.columns), "rows": compact.values.tolist()},
        separators=(",", ":"), default=str))

    # Ready-made subset for researchers: completed trials with nothing found.
    nf = trials[(trials["tier"] == "none") & (trials["status"] == "Completed")]
    nf.to_csv(OUT / "trials_nothing_found.csv", index=False)
    write_dictionary()
    write_manifest(summary)

    # History: one entry per distinct set of snapshot dates, so successive
    # weekly rebuilds show whether anything is changing.
    hist_p = OUT / "history.json"
    history = json.loads(hist_p.read_text()) if hist_p.exists() else []
    entry = {"snapshots": {n: r["snapshot_date"] for n, r in summary["registries"].items()},
             "headline": {n: {k: r["headline"][k] for k in ("due", "registry", "paper_only", "none", "pct_registry", "pct_none")}
                          for n, r in summary["registries"].items()}}
    history = [h for h in history if h["snapshots"] != entry["snapshots"]] + [entry]
    hist_p.write_text(json.dumps(history, indent=1))

    for name, r in summary["registries"].items():
        h, e, p = r["headline"], r["evidence"], r["participants"]
        print(f"\n[{name}] due {h['due']}: registry {h['pct_registry']}% · paper only "
              f"{h['pct_paper_only']}% · nothing {h['none']} ({h['pct_none']}%)")
        print(f"  search rescued {e['rescued_by_search']} trials; volunteers in 'nothing found' "
              f"interventional trials: {p['none']:,} across {p['none_trials']} trials")
    print(f"\nSponsors ranked: {len(sponsors)} · signatory funders matched: "
          f"{len(summary['funders']['signatories'])}")
    for s in summary["funders"]["signatories"]:
        print(f"  {s['funder'][:45]:45} {s['all']['due']:5} due · after deadline {s['after']['due']:4} "
              f"→ registry {s['after']['pct_registry']}% · none {s['after']['pct_none']}%")


DICTIONARY = [
    ("registry", "text", "Registry the trial is listed on: ANZCTR or ISRCTN."),
    ("trial_id", "text", "Registration number, e.g. ACTRN12612000966897 or ISRCTN23732000."),
    ("title", "text", "Public or scientific title as registered."),
    ("sponsor", "text", "Primary sponsor, with spelling variants merged by rule (see sponsor normalisation in the method)."),
    ("sponsor_type", "text", "Sponsor category as recorded by the registry (University, Hospital, Industry, Government, ...)."),
    ("status", "text", "Completed, or Stopped early (terminated, suspended or withdrawn after recruitment started)."),
    ("phase", "text", "Trial phase as registered; ISRCTN roman numerals are mapped to ANZCTR's arabic labels."),
    ("study_type", "text", "Interventional, Observational or Other."),
    ("completion", "date", "Primary completion date (ANZCTR) or overall end date (ISRCTN), YYYY-MM-DD."),
    ("completion_source", "text", "Which registry field the completion date came from."),
    ("months_since", "integer", "Whole months between completion and the registry snapshot date."),
    ("participants", "integer", "Final enrolment where recorded, otherwise target sample size. Blank if neither is stated."),
    ("conditions", "text", "Registry condition categories, separated by '; '. Each registry has its own vocabulary."),
    ("tier", "text", "Outcome: registry (results posted), paper_only (a paper but no registry results) or none (nothing found)."),
    ("registry_results", "boolean", "Results are posted in the registry record."),
    ("linked_paper", "boolean", "The registry links a publication to the trial."),
    ("legacy_citation", "boolean", "The registry's free-text publication field cites a results article (protocols excluded)."),
    ("literature_match", "boolean", "Our search found an article carrying the trial ID that plausibly reports results."),
    ("ctgov_results", "boolean", "The trial names an NCT number and ClinicalTrials.gov has results posted for it."),
    ("nct", "text", "ClinicalTrials.gov NCT numbers named in the record, separated by '; '."),
    ("url", "url", "Public registry page for the trial."),
]


def write_dictionary():
    with (OUT / "data_dictionary.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["column", "type", "description"])
        w.writerows(DICTIONARY)


def write_manifest(summary):
    """Every downloadable file with its size, row count and SHA-256, so a
    researcher can cite and verify exactly what they used."""
    import hashlib
    import io
    files = [
        ("trials.csv", "Every due trial (completed or stopped early, 12+ months past completion), one row each."),
        ("trials_nothing_found.csv", "Subset: completed trials with nothing found."),
        ("sponsors.csv", "Sponsors with 10+ completed due trials, with tier counts for all years and for 2018 on."),
        ("pledge_signatories.csv", "Signatories of the 2017 WHO joint statement, measured before and after their policy deadline."),
        ("data_dictionary.csv", "Column definitions for trials.csv."),
        ("summary.json", "All aggregate figures shown on the site, per registry and combined."),
        ("papers.json", "Articles linked to each trial ID, with PMID, DOI, title, year and whether counted as results."),
        ("validation.json", "Validation sample results: how often 'nothing found' missed a paper."),
    ]
    out = []
    for name, desc in files:
        p = OUT / name
        if not p.exists():
            continue
        b = p.read_bytes()
        rows = sum(1 for _ in csv.reader(io.StringIO(b.decode("utf-8")))) - 1 if name.endswith(".csv") else None
        out.append({"file": name, "description": desc, "bytes": len(b), "rows": rows,
                    "sha256": hashlib.sha256(b).hexdigest()})
    snaps = {n: r["snapshot_date"] for n, r in summary["registries"].items()}
    (OUT / "manifest.json").write_text(json.dumps({"built": summary["built"], "snapshots": snaps, "files": out}, indent=1))


if __name__ == "__main__":
    main()
