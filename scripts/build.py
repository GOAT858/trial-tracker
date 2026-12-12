"""Build the tracker's data files from an ANZCTR snapshot.

Reads data/raw/anzctr_<date>.zip (from download_anzctr.py), applies the
overdue rule, and writes JSON + CSV into docs/data/ for the static site (docs/ is served by GitHub Pages).

The rule (WHO joint statement on public disclosure of results, 18 May 2017):
  * A trial is DUE if its status is Completed (or Stopped early) and its
    primary completion was more than 12 months before the snapshot date.
  * Primary completion = ACTUAL LAST VISIT DATE ("last visit of the last
    subject"), falling back to ACTUAL END DATE.
  * Each due trial is put in exactly one tier:
      registry    - a results entry exists in the registry's STUDY RESULTS
                    sheet (any type except Protocol / Statistical analysis plan)
      paper_only  - no registry results, but a publication exists: either a
                    paper ANZCTR auto-matched by the trial ID (EXTERNAL
                    PUBLICATIONS) or a citation-like entry in the legacy
                    free-text PUBLICATION field
      none        - none of the above

Every judgement call is made in the trial's favour: any linked paper counts,
even one that may be a protocol paper, and any non-placeholder legacy
publication text counts. So "none" is a lower bound on non-disclosure.

Usage: python scripts/build.py
"""

import csv
import json
import re
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "docs" / "data"

DUE_STATUSES = ["Completed", "Stopped early"]
NON_RESULT_TYPES = {"Protocol", "Statistical analysis plan"}
TRIAL_URL = "https://www.anzctr.org.au/Trial/Registration/TrialReview.aspx?ACTRN={}"
MIN_SPONSOR_TRIALS = 10
# Health Research Council of New Zealand joined the WHO statement on this date.
HRC_JOINED = pd.Timestamp("2020-07-27")

# A legacy PUBLICATION entry only counts if it looks like a citation.
CITATION_LIKE = re.compile(
    r"doi|https?://|www\.|pmid|pubmed|\b(?:19|20)\d\d\b|journal|vol\.|\d+\s*\(\d+\)",
    re.I,
)
# Presentations count too, unless the sentence is saying there were none.
PRESENTED = re.compile(r"poster|presented|presentation|conference|seminar|symposium", re.I)
NEGATED = re.compile(r"\b(?:no|not|nil|none|yet)\b", re.I)

# Sponsor names: same organisation, different spellings. Only merges where the
# two strings unambiguously name one legal entity. Keys are post-norm().
ALIASES = {
    "unsw sydney": "university of new south wales",
    "unsw": "university of new south wales",
    "the university of new south wales": "university of new south wales",
    "university of new south wales sydney": "university of new south wales",
    "zenith technology corp": "zenith technology",
    "zenith technology corporation": "zenith technology",
    "anu": "australian national university",
    "the australian national university": "australian national university",
    "university of sydney nsw": "university of sydney",
    "sydney university": "university of sydney",
    "uts": "university of technology sydney",
    "qut": "queensland university of technology",
    "aut university": "auckland university of technology",
    "university of western sydney": "western sydney university",  # renamed 2015
}
SUFFIXES = re.compile(
    r"\b(pty|ltd|limited|inc|incorporated|corporation|corp|co|llc|plc|gmbh|ag|sa|bv)\b"
)


def norm(name) -> str:
    s = str(name or "").lower().replace("&", " and ")
    s = re.sub(r"\(.*?\)", " ", s)  # drop parentheticals like "(UNSW)"
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^the ", "", s)
    s = SUFFIXES.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return ALIASES.get(s, s)


def load_snapshot():
    manifest = json.loads((RAW / "manifest.json").read_text())
    with zipfile.ZipFile(RAW / manifest["file"]) as z:
        xlsx = next(n for n in z.namelist() if n.endswith(".xlsx"))
        with z.open(xlsx) as f:
            sheets = pd.read_excel(
                f,
                sheet_name=["TRIAL", "STUDY RESULTS", "EXTERNAL PUBLICATIONS",
                            "FUNDING SOURCE"],
                engine="openpyxl",
            )
    return manifest, sheets


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def tier_counts(df):
    c = Counter(df["tier"])
    n = len(df)
    return {
        "due": n,
        "registry": c["registry"],
        "paper_only": c["paper_only"],
        "none": c["none"],
        "pct_registry": pct(c["registry"], n),
        "pct_paper_only": pct(c["paper_only"], n),
        "pct_none": pct(c["none"], n),
    }


def main():
    manifest, sh = load_snapshot()
    snapshot = pd.Timestamp(manifest["downloaded_utc"][:10])
    cutoff = snapshot - pd.DateOffset(months=12)
    t = sh["TRIAL"].copy()
    total_records = len(t)

    # --- evidence sources -------------------------------------------------
    sr = sh["STUDY RESULTS"]
    sr_results = sr[~sr["TYPE"].isin(NON_RESULT_TYPES)]
    has_registry = set(sr_results["TRIAL ID"])

    ext = sh["EXTERNAL PUBLICATIONS"]
    has_ext = set(ext["TRIAL ID"])
    ext_protocol_titled = ext[ext["TITLE"].astype(str).str.contains(
        r"protocol|rationale and design", case=False, regex=True)]

    pub = t["PUBLICATION"].fillna("").astype(str).str.strip()
    legacy_citation = (pub.str.len() >= 20) & (
        pub.str.contains(CITATION_LIKE)
        | (pub.str.contains(PRESENTED) & ~pub.str.contains(NEGATED)))
    has_legacy = set(t.loc[legacy_citation, "TRIAL ID"])

    # --- primary completion and due status ----------------------------------
    t["pc"] = t["ACTUAL LAST VISIT DATE"].fillna(t["ACTUAL END DATE"])
    t["pc_source"] = t["ACTUAL LAST VISIT DATE"].notna().map(
        {True: "last visit", False: "end date"})
    t.loc[t["pc"].isna(), "pc_source"] = None

    in_status = t["RECRUITMENT STATUS"].isin(DUE_STATUSES)
    completed = t["RECRUITMENT STATUS"] == "Completed"
    quality = {
        "completed_total": int(completed.sum()),
        "completed_no_date": int((completed & t["pc"].isna()).sum()),
        "completed_future_date": int((completed & (t["pc"] > snapshot)).sum()),
        "completed_not_yet_due": int(
            (completed & (t["pc"] > cutoff) & (t["pc"] <= snapshot)).sum()),
        "legacy_placeholder_entries": int(((pub != "") & ~legacy_citation).sum()),
        "external_pubs_total": len(ext),
        "external_pubs_protocol_titled": len(ext_protocol_titled),
    }

    due = t[in_status & t["pc"].notna() & (t["pc"] <= cutoff)].copy()
    due["has_registry"] = due["TRIAL ID"].isin(has_registry)
    due["has_ext"] = due["TRIAL ID"].isin(has_ext)
    due["has_legacy"] = due["TRIAL ID"].isin(has_legacy)
    due["tier"] = "none"
    due.loc[due["has_ext"] | due["has_legacy"], "tier"] = "paper_only"
    due.loc[due["has_registry"], "tier"] = "registry"
    due["months_since"] = ((snapshot - due["pc"]).dt.days / 30.44).round().astype(int)
    due["year"] = due["pc"].dt.year

    is_indiv = due["PRIMARY SPONSOR TYPE"] == "Individual"
    # Key on name + country: "Ministry of Health" in NZ and in Malaysia are
    # different organisations. A blank country falls in with the name's most
    # common country, so a missing field doesn't split one institution.
    due["name_key"] = due["PRIMARY SPONSOR NAME"].map(norm)
    country = due["PRIMARY SPONSOR COUNTRY"].fillna("")
    usual = (due.assign(c=country)[country != ""].groupby("name_key")["c"]
             .agg(lambda s: s.value_counts().index[0]))
    country = country.where(country != "", due["name_key"].map(usual)).fillna("")
    due["sponsor_key"] = due["name_key"] + "|" + country
    # Most common original spelling becomes the display name; names shared by
    # organisations in several countries get the country appended.
    display = (due[~is_indiv].groupby("sponsor_key")["PRIMARY SPONSOR NAME"]
               .agg(lambda s: s.astype(str).str.strip().value_counts().index[0]))
    shared = due[~is_indiv].groupby("name_key")["sponsor_key"].nunique()
    for key in display.index:
        name_key, ctry = key.split("|", 1)
        if shared.get(name_key, 1) > 1 and ctry:
            display[key] = f"{display[key]} ({ctry})"
    due["sponsor"] = due["sponsor_key"].map(display)
    # Individuals are private people; never name them in the tracker.
    due.loc[is_indiv, "sponsor"] = "Individual investigator"
    due.loc[is_indiv, "sponsor_key"] = ""

    comp = due[due["RECRUITMENT STATUS"] == "Completed"]

    # --- funders: did signing the pledge change anything? ------------------
    fs = sh["FUNDING SOURCE"]
    fname = fs["FUNDING SOURCE NAME"].astype(str)
    funders = {
        "hrc_nz": ("Health Research Council of New Zealand (signed 27 Jul 2020)",
                   fname.str.contains(r"health resea?r?ch council|\bHRC\b", case=False)
                   & ~fname.str.contains(r"medical research council", case=False)),
        "nhmrc": ("NHMRC, Australia (not a signatory)",
                  fname.str.contains(r"nhmrc|national health and medical research council",
                                     case=False)),
    }
    funder_stats = {}
    for key, (label, mask) in funders.items():
        ids = set(fs.loc[mask, "TRIAL ID"])
        f = comp[comp["TRIAL ID"].isin(ids)]
        # "After" = trials whose completion was after signing, so the 12-month
        # registry deadline fell entirely inside the pledge period.
        funder_stats[key] = {
            "label": label,
            "all": tier_counts(f),
            "before": tier_counts(f[f["pc"] < HRC_JOINED]),
            "after": tier_counts(f[f["pc"] >= HRC_JOINED]),
        }

    # --- aggregates ----------------------------------------------------------
    by_year = []
    for y, g in comp.groupby("year"):
        if len(g) >= 20:
            by_year.append({"year": int(y), **tier_counts(g)})

    def group_stats(col):
        rows = []
        for k, g in comp.groupby(col, dropna=False):
            rows.append({"group": "Not stated" if pd.isna(k) else str(k), **tier_counts(g)})
        return sorted(rows, key=lambda r: -r["due"])

    sponsors = []
    for key, g in comp[comp["sponsor_key"] != ""].groupby("sponsor_key"):
        if len(g) < MIN_SPONSOR_TRIALS:
            continue
        early = g["PHASE"].astype(str).str.contains(r"Phase 0|Phase 1\b", regex=True)
        sponsors.append({
            "sponsor": display[key],
            "type": g["PRIMARY SPONSOR TYPE"].mode().iat[0],
            "country": str(g["PRIMARY SPONSOR COUNTRY"].mode().iat[0])
                       if g["PRIMARY SPONSOR COUNTRY"].notna().any() else "",
            "spellings": int(g["PRIMARY SPONSOR NAME"].astype(str).str.strip().nunique()),
            "pct_early_phase": pct(int(early.sum()), len(g)),
            **tier_counts(g),
        })
    sponsors.sort(key=lambda r: (-r["none"], -r["due"]))

    summary = {
        "snapshot": manifest,
        "snapshot_date": str(snapshot.date()),
        "cutoff_date": str(cutoff.date()),
        "total_records": total_records,
        "headline": tier_counts(comp),
        # WHO's indicative deadline for a journal paper is 24 months, so the
        # fairest "nothing anywhere" figure uses trials at least that old.
        "headline_24m": tier_counts(comp[comp["pc"] <= snapshot - pd.DateOffset(months=24)]),
        "stopped_early": tier_counts(due[due["RECRUITMENT STATUS"] == "Stopped early"]),
        "evidence_sources": {
            "registry_results": int(comp["has_registry"].sum()),
            "external_publication": int(comp["has_ext"].sum()),
            "legacy_citation": int(comp["has_legacy"].sum()),
        },
        "quality": quality,
        "by_year": by_year,
        "by_sponsor_type": group_stats("PRIMARY SPONSOR TYPE"),
        "by_phase": group_stats("PHASE"),
        "by_study_type": group_stats("STUDY TYPE"),
        "funders": funder_stats,
        "min_sponsor_trials": MIN_SPONSOR_TRIALS,
        "sponsors_ranked": len(sponsors),
        "built": datetime.now().isoformat(timespec="seconds"),
    }

    # --- write ---------------------------------------------------------------
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    (OUT / "sponsors.json").write_text(json.dumps(sponsors, separators=(",", ":")))

    clean = pd.DataFrame({
        "actrn": "ACTRN" + due["ACTRN"].astype("int64").astype(str),
        "title": due["STUDY TITLE"].astype(str).str.strip(),
        "sponsor": due["sponsor"],
        "sponsor_type": due["PRIMARY SPONSOR TYPE"].fillna(""),
        "status": due["RECRUITMENT STATUS"],
        "phase": due["PHASE"].fillna(""),
        "study_type": due["STUDY TYPE"].fillna(""),
        "completion": due["pc"].dt.strftime("%Y-%m-%d"),
        "completion_source": due["pc_source"],
        "months_since": due["months_since"],
        "tier": due["tier"],
        "registry_results": due["has_registry"],
        "external_publication": due["has_ext"],
        "legacy_citation": due["has_legacy"],
    })
    clean["url"] = clean["actrn"].str[5:].map(TRIAL_URL.format)
    clean = clean.sort_values(["months_since"], ascending=False)
    clean.to_csv(OUT / "trials.csv", index=False, quoting=csv.QUOTE_MINIMAL)
    pd.DataFrame(sponsors).to_csv(OUT / "sponsors.csv", index=False)

    compact = clean.drop(columns=["url", "registry_results", "external_publication",
                                  "legacy_citation"])
    compact["ev"] = (clean["registry_results"].astype(int) * 4
                     + clean["external_publication"].astype(int) * 2
                     + clean["legacy_citation"].astype(int))
    (OUT / "trials.json").write_text(json.dumps(
        {"columns": list(compact.columns), "rows": compact.values.tolist()},
        separators=(",", ":"), default=str))

    h = summary["headline"]
    print(f"Snapshot {summary['snapshot_date']}: {total_records} records")
    print(f"Completed, due (primary completion before {summary['cutoff_date']}): {h['due']}")
    print(f"  registry results {h['registry']} ({h['pct_registry']}%)")
    print(f"  paper only       {h['paper_only']} ({h['pct_paper_only']}%)")
    print(f"  nothing found    {h['none']} ({h['pct_none']}%)")
    h2 = summary["headline_24m"]
    print(f"  24m+ subset: {h2['due']} due, nothing found {h2['none']} ({h2['pct_none']}%), registry {h2['pct_registry']}%")
    print("Quality:", json.dumps(quality))
    print("Funders:", json.dumps(funder_stats, indent=1))
    print(f"Sponsors ranked (>= {MIN_SPONSOR_TRIALS} due trials): {len(sponsors)}")


if __name__ == "__main__":
    main()
