"""ANZCTR adapter: the registry's full Excel export -> the common trial table."""

import json
import re
import zipfile
from pathlib import Path

import pandas as pd

from common import TRIAL_COLUMNS

NAME = "ANZCTR"
LONG_NAME = "Australian New Zealand Clinical Trials Registry"
RAW = Path(__file__).resolve().parents[2] / "data" / "raw"
TRIAL_URL = "https://www.anzctr.org.au/Trial/Registration/TrialReview.aspx?ACTRN={}"
NON_RESULT_TYPES = {"Protocol", "Statistical analysis plan"}

# A legacy PUBLICATION entry only counts if it looks like a citation.
CITATION_LIKE = re.compile(
    r"doi|https?://|www\.|pmid|pubmed|\b(?:19|20)\d\d\b|journal|vol\.|\d+\s*\(\d+\)", re.I)
# Presentations count too, unless the sentence is saying there were none.
PRESENTED = re.compile(r"poster|presented|presentation|conference|seminar|symposium", re.I)
NEGATED = re.compile(r"\b(?:no|not|nil|none|yet)\b", re.I)

SPONSOR_TYPES = {
    "University": "University",
    "Hospital": "Hospital",
    "Commercial sector/Industry": "Industry",
    "Government body": "Government",
    "Charities/Societies/Foundations": "Charity / foundation",
    "Other Collaborative groups": "Collaborative group",
    "Individual": "Individual",
    "Other": "Other",
}
SHEETS = ["TRIAL", "STUDY RESULTS", "EXTERNAL PUBLICATIONS", "FUNDING SOURCE", "CONDITION  CODE",
          "ADDITIONAL TRIAL IDENTIFIERS"]


def manifest():
    return json.loads((RAW / "manifest.json").read_text())


def load():
    """The trial table, cached as a pickle keyed by the snapshot's checksum
    (parsing the 19-sheet Excel export takes about a minute)."""
    import pickle
    m = manifest()
    import hashlib
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:8]  # parsing rules changed -> new cache
    cache = RAW / "extracted" / f"anzctr_{m['sha256'][:12]}_{code}.pkl"
    if cache.exists():
        with cache.open("rb") as f:
            return pickle.load(f)
    out = _load(m)
    cache.parent.mkdir(parents=True, exist_ok=True)
    with cache.open("wb") as f:
        pickle.dump(out, f)
    return out


def _load(m):
    with zipfile.ZipFile(RAW / m["file"]) as z:
        xlsx = next(n for n in z.namelist() if n.endswith(".xlsx"))
        with z.open(xlsx) as f:
            sh = pd.read_excel(f, sheet_name=SHEETS, engine="openpyxl")
    t = sh["TRIAL"]

    sr = sh["STUDY RESULTS"]
    has_registry = set(sr.loc[~sr["TYPE"].isin(NON_RESULT_TYPES), "TRIAL ID"])
    ext = sh["EXTERNAL PUBLICATIONS"]
    has_ext = set(ext["TRIAL ID"])

    pub = t["PUBLICATION"].fillna("").astype(str).str.strip()
    legacy = (pub.str.len() >= 20) & (
        pub.str.contains(CITATION_LIKE) | (pub.str.contains(PRESENTED) & ~pub.str.contains(NEGATED)))

    conds = sh["CONDITION  CODE"].groupby("TRIAL ID")["CONDITION CATEGORY"].agg(
        lambda s: sorted({str(x).strip() for x in s.dropna()}))
    funders = sh["FUNDING SOURCE"].groupby("TRIAL ID")["FUNDING SOURCE NAME"].agg(
        lambda s: sorted({str(x).strip() for x in s.dropna()}))

    other_ids = sh["ADDITIONAL TRIAL IDENTIFIERS"]
    nct = other_ids.groupby("TRIAL ID")["ADDITIONAL TRIAL IDENTIFIERS"].agg(
        lambda s: sorted({m.upper() for x in s.dropna() for m in re.findall(r"NCT\d{8}", str(x), re.I)}))

    pc = t["ACTUAL LAST VISIT DATE"].fillna(t["ACTUAL END DATE"])
    pc_source = pd.Series(None, index=t.index, dtype=object)
    pc_source[t["ACTUAL END DATE"].notna()] = "actual end date"
    pc_source[t["ACTUAL LAST VISIT DATE"].notna()] = "actual last visit date"

    final = pd.to_numeric(t["FINAL SAMPLE SIZE"], errors="coerce")
    target = pd.to_numeric(t["TARGET SAMPLE SIZE"], errors="coerce")
    part_src = pd.Series("target", index=t.index).where(final.isna(), "final")
    part_src[final.isna() & target.isna()] = None

    digits = t["ACTRN"].astype("int64").astype(str)
    status = t["RECRUITMENT STATUS"].astype(str)
    df = pd.DataFrame({
        "registry": NAME,
        "trial_id": "ACTRN" + digits,
        "id_digits": digits,
        "url": digits.map(TRIAL_URL.format),
        "title": t["STUDY TITLE"].astype(str).str.strip(),
        "sponsor_raw": t["PRIMARY SPONSOR NAME"].astype(str).str.strip(),
        "sponsor_type": t["PRIMARY SPONSOR TYPE"].map(SPONSOR_TYPES).fillna("Not stated"),
        "sponsor_country": t["PRIMARY SPONSOR COUNTRY"].fillna("").astype(str),
        "status": status,
        "due_status": status.where(status.isin(["Completed", "Stopped early"]), None),
        "phase": t["PHASE"].fillna("Not stated").astype(str),
        "study_type": t["STUDY TYPE"].fillna("").astype(str),
        "pc": pc,
        "pc_source": pc_source,
        "registered": t["APPROVAL DATE"],
        "participants": final.fillna(target),
        "participants_source": part_src,
        "conditions": t["TRIAL ID"].map(conds).apply(lambda v: v if isinstance(v, list) else []),
        "funders": t["TRIAL ID"].map(funders).apply(lambda v: v if isinstance(v, list) else []),
        "registry_results": t["TRIAL ID"].isin(has_registry),
        "linked_paper": t["TRIAL ID"].isin(has_ext),
        "legacy_citation": legacy,
        "nct": t["TRIAL ID"].map(nct).apply(lambda v: v if isinstance(v, list) else []),
    })[TRIAL_COLUMNS]

    ext_titles = ext["TITLE"].astype(str)
    quality = {
        "legacy_placeholder_entries": int(((pub != "") & ~legacy).sum()),
        "linked_papers_total": len(ext),
        "linked_papers_protocol_titled": int(ext_titles.str.contains(
            r"protocol|rationale and design", case=False).sum()),
    }
    meta = {
        "name": NAME, "long_name": LONG_NAME, "snapshot": m,
        "snapshot_date": m["downloaded_utc"][:10],
        "source_note": "Full registry export ('Download ALL trials to Excel').",
        "registry_results_label": "a results entry in the registry's study-results section "
                                  "(not a protocol or statistical analysis plan)",
        "linked_paper_label": "a paper ANZCTR itself matched to the trial ID (Embase / Dimensions)",
        "legacy_label": "a citation in the older free-text publication field",
    }
    return df, quality, meta
