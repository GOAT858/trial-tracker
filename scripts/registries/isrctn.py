"""ISRCTN adapter: harvested API records -> the common trial table."""

import gzip
import json
import re
from pathlib import Path

import pandas as pd

from common import TRIAL_COLUMNS

NAME = "ISRCTN"
LONG_NAME = "ISRCTN registry"
RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "isrctn"
TRIAL_URL = "https://www.isrctn.com/ISRCTN{}"

# Output types that are not results. Everything else attached to the record
# (results article, basic results, plain-English results, interim results,
# funder report, abstract, dataset, other publications...) counts: generous.
NON_RESULT_OUTPUTS = {
    "protocolarticle", "protocolfile", "protocolother", "protocolpreprint", "sap",
    "pis", "hrasummary", "trialwebsite", "consentform", "participantinfo",
}
# A citation in the free-text publication plan. Stricter than ANZCTR's rule:
# ISRCTN's field is mostly plans ("Planned publication in a peer-reviewed
# journal in 2020"), so a bare year is not enough.
CITATION_LIKE = re.compile(
    r"doi|https?://|www\.|pmid|pubmed|\b\d+\s*\(\d+\)\s*:\s*\d+|\b(?:19|20)\d\d\s*;\s*\d+", re.I)
PLANNED = re.compile(r"^\s*(planned|plan to|to be|will be|we (will|plan|intend)|intention|current publication and dissemination plan)", re.I)
# The field lists the record's outputs one per line; protocol and other
# non-results lines are not results.
NON_RESULT_LINE = re.compile(r"protocol|statistical analysis plan|participant information|"
                             r"hra research summary|trial website|consent form", re.I)
PLACEHOLDER_REPORT = re.compile(r"^\s*(not provided|not applicable|n/?a|none|nil|-)\s*\.?\s*$", re.I)

SPONSOR_TYPES = {
    "University/education": "University",
    "Hospital/treatment centre": "Hospital",
    "Industry": "Industry",
    "Government": "Government",
    "Research council": "Government",
    "Charity": "Charity / foundation",
    "Research organisation": "Research organisation",
    "Other": "Other",
    "Not defined": "Not stated",
}


def manifest():
    return json.loads((RAW / "manifest.json").read_text())


def load():
    m = manifest()
    with gzip.open(RAW / m["file"], "rt") as f:
        recs = [json.loads(line) for line in f if line.strip()]
    r = pd.DataFrame(recs)
    snapshot = pd.Timestamp(m["downloaded_utc"][:10])

    end = pd.to_datetime(r["end"], errors="coerce")
    override = r["status_override"].fillna("")
    due_status = pd.Series(None, index=r.index, dtype=object)
    due_status[(override == "") & end.notna() & (end <= snapshot)] = "Completed"
    due_status[override.str.lower() == "stopped"] = "Stopped early"
    status = override.where(override != "", end.map(
        lambda d: "Completed" if pd.notna(d) and d <= snapshot else "Ongoing"))

    def has_results(row):
        if any(o not in NON_RESULT_OUTPUTS for o in row["outputs"]):
            return True
        for k in ("basic_report", "plain_report"):
            v = row[k] or ""
            if len(v) > 15 and not PLACEHOLDER_REPORT.match(v):
                return True
        return False

    pub = r["publication_details"].fillna("")
    legacy = pub.map(lambda p: not PLANNED.match(p) and any(
        CITATION_LIKE.search(l) and not NON_RESULT_LINE.search(l) for l in p.splitlines()))

    final = pd.to_numeric(r["final"], errors="coerce")
    target = pd.to_numeric(r["target"], errors="coerce")
    part_src = pd.Series("target", index=r.index).where(final.isna() | (final <= 0), "final")
    part_src[(final.isna() | (final <= 0)) & target.isna()] = None
    participants = final.where(final > 0, target)

    design = r["design"].fillna("")
    df = pd.DataFrame({
        "registry": NAME,
        "trial_id": "ISRCTN" + r["id"],
        "id_digits": r["id"],
        "url": r["id"].map(TRIAL_URL.format),
        "title": r["title"].fillna("").str.strip(),
        "sponsor_raw": r["sponsor"].fillna("").str.strip(),
        "sponsor_type": r["sponsor_type"].map(SPONSOR_TYPES).fillna("Not stated"),
        "sponsor_country": "",
        "status": status,
        "due_status": due_status,
        # ANZCTR's labels, so the two registries share one phase vocabulary.
        "phase": r["phase"].replace({"": "Not stated", "Not Specified": "Not stated", "Not Applicable": "Not Applicable",
                                     "Phase I": "Phase 1", "Phase II": "Phase 2", "Phase III": "Phase 3", "Phase IV": "Phase 4",
                                     "Phase I/II": "Phase 1 / Phase 2", "Phase II/III": "Phase 2 / Phase 3",
                                     "Phase III/IV": "Phase 3 / Phase 4"}).fillna("Not stated"),
        "study_type": design.where(design != "", "Not stated"),
        "pc": end,
        "pc_source": "overall end date",
        "registered": pd.to_datetime(r["registered"], errors="coerce"),
        "participants": participants,
        "participants_source": part_src,
        "conditions": r["conditions"],
        "funders": r["funders"],
        "registry_results": r.apply(has_results, axis=1),
        "linked_paper": False,
        "legacy_citation": legacy,
        "nct": r["nct"] if "nct" in r else [[] for _ in range(len(r))],
    })[TRIAL_COLUMNS]

    quality = {
        "records_reported_by_registry": m.get("registry_reported_total"),
        "stopped": int((override.str.lower() == "stopped").sum()),
        "suspended": int((override.str.lower() == "suspended").sum()),
        "industry_sponsored": int((r["commercial"] == "Commercial").sum()),
        "publication_plan_only": int((pub.str.len() > 0).sum() - legacy.sum()),
    }
    meta = {
        "name": NAME, "long_name": LONG_NAME, "snapshot": m,
        "snapshot_date": m["downloaded_utc"][:10],
        "source_note": "Every record, via the ISRCTN public API.",
        "registry_results_label": "an output attached to the registry record that is not a protocol, "
                                  "analysis plan, participant sheet or HRA summary, or a basic or "
                                  "plain-English results report",
        "linked_paper_label": "(ISRCTN does not auto-match papers; its results-article links count as registry results)",
        "legacy_label": "a citation (DOI, URL, PMID or journal reference) in the publication-details field, not counting protocol and other non-results lines",
    }
    return df, quality, meta
