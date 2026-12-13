"""Validation: how often does "nothing found" miss a real publication?

Draws a fixed random sample of completed "nothing found" trials per registry
and searches PubMed for each by title keywords (not by trial ID), limited to
papers published from the trial's completion year on. Candidate papers are
written to data/validation/<registry>_candidates.csv with a title-similarity
score for human review. Reviewer decisions go in
data/validation/<registry>_review.csv (columns: trial_id, pmid, match = yes/no,
note); `python scripts/validate_sample.py report` turns those into
docs/data/validation.json.

Usage:
  python scripts/validate_sample.py search [n_per_registry]
  python scripts/validate_sample.py report
"""

import csv
import json
import math
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
VAL = ROOT / "data" / "validation"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
SEED = 20261212
CTX = ssl.create_default_context()
if Path("/etc/ssl/cert.pem").exists():
    CTX.load_verify_locations("/etc/ssl/cert.pem")
STOP = set("""a an and are as at be by for from in into is of on or the to with without vs versus
study trial trials randomised randomized controlled pilot feasibility effect effects efficacy
effectiveness safety evaluation evaluating evaluate compare comparing comparison investigate
investigating investigation assess assessing assessment among patients people participants adults
children using use based single double blind placebo phase open label multicentre multicenter
prospective clinical healthy volunteers determine whether improve improving does impact following
after before during within between their this that than""".split())
AFFIL = {"ANZCTR": "(Australia[ad] OR New Zealand[ad])", "ISRCTN": ""}


def fetch(url, params):
    url += "?" + urllib.parse.urlencode(params)
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "trial-results-tracker/1.0"}),
                                        context=CTX, timeout=60) as r:
                return r.read()
        except Exception:
            time.sleep(2 * (i + 1))
    raise RuntimeError(url[:200])


def fetch_abstracts(pmids):
    """PMID -> abstract text (first part), so a reviewer can judge the match."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(fetch(EUTILS + "efetch.fcgi", {"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"}))
    time.sleep(0.35)
    out = {}
    for art in root.findall(".//PubmedArticle"):
        pmid = art.findtext(".//PMID") or ""
        out[pmid] = " ".join("".join(a.itertext()) for a in art.findall(".//Abstract/AbstractText"))
    return out


def words(title):
    w = [x for x in re.findall(r"[a-z][a-z0-9\-]{3,}", title.lower()) if x not in STOP]
    seen = []
    for x in w:
        if x not in seen:
            seen.append(x)
    return seen


def jaccard(a, b):
    a, b = set(words(a)), set(words(b))
    return len(a & b) / len(a | b) if a and b else 0.0


def search():
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    VAL.mkdir(parents=True, exist_ok=True)
    t = pd.read_csv(ROOT / "docs" / "data" / "trials.csv")
    for reg in sorted(t["registry"].unique()):
        pool = t[(t["registry"] == reg) & (t["status"] == "Completed") & (t["tier"] == "none")]
        sample = pool.sample(min(n, len(pool)), random_state=SEED)
        rows = []
        for i, r in enumerate(sample.itertuples(index=False), 1):
            w = words(r.title)
            year = int(str(r.completion)[:4])
            pmids, used = [], []
            for k in (6, 5, 4):
                used = w[:k]
                if len(used) < 3:
                    break
                term = " AND ".join(f"{x}[tiab]" for x in used) + f" AND {year}:3000[dp]"
                if AFFIL[reg]:
                    term += f" AND {AFFIL[reg]}"
                d = json.loads(fetch(EUTILS + "esearch.fcgi", {"db": "pubmed", "term": term, "retmode": "json", "retmax": 5}))
                pmids = d["esearchresult"]["idlist"]
                time.sleep(0.35)
                if pmids:
                    break
            cands = []
            if pmids:
                s = json.loads(fetch(EUTILS + "esummary.fcgi", {"db": "pubmed", "id": ",".join(pmids), "retmode": "json"}))["result"]
                time.sleep(0.35)
                abstracts = fetch_abstracts(pmids)
                for p in pmids:
                    c = s.get(p, {})
                    cands.append((p, c.get("title", ""), c.get("pubdate", "")[:4],
                                  round(jaccard(r.title, c.get("title", "")), 3), abstracts.get(p, "")[:900]))
            if not cands:
                rows.append([r.trial_id, r.title, r.sponsor, r.completion, " ".join(used), "", "", "", 0, ""])
            for p, ti, yr, sim, ab in cands:
                rows.append([r.trial_id, r.title, r.sponsor, r.completion, " ".join(used), p, ti, yr, sim, ab])
            print(f"  [{reg}] {i}/{len(sample)}", end="\r", flush=True)
        with (VAL / f"{reg.lower()}_candidates.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["trial_id", "trial_title", "sponsor", "completion", "query_words", "pmid", "paper_title", "paper_year",
                        "similarity", "abstract"])
            w.writerows(rows)
        print(f"\n[{reg}] sample {len(sample)} → {sum(1 for x in rows if x[5])} candidate papers")


def wilson(k, n, z=1.96):
    if not n:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(100 * max(0, c - h), 1), round(100 * min(1, c + h), 1))


def report():
    out, parts = {"registries": {}}, []
    for p in sorted(VAL.glob("*_review.csv")):
        reg = p.stem.split("_")[0].upper()
        rev = pd.read_csv(p)
        cand = pd.read_csv(VAL / f"{reg.lower()}_candidates.csv")
        n = cand["trial_id"].nunique()
        matched = rev[rev["match"].str.lower() == "yes"]["trial_id"].nunique()
        lo, hi = wilson(matched, n)
        examples = rev[rev["match"].str.lower() == "yes"].head(5)[["trial_id", "pmid", "note"]].to_dict("records")
        out["registries"][reg] = {"sample": n, "missed": int(matched), "pct": round(100 * matched / n, 1) if n else None,
                                  "ci95": [lo, hi], "reviewed_candidates": len(rev), "examples": examples}
        parts.append(f"<li><b>{reg}:</b> of {n} randomly sampled \"nothing found\" trials, <b>{matched}</b> "
                     f"({out['registries'][reg]['pct']}%, 95% CI {lo}–{hi}%) had a paper we judged to report the trial "
                     f"but that does not carry its registration number in a way we could link.</li>")
    out["html"] = (
        "<p>The method can only link papers through a trial's registration number. To estimate how often that misses a real "
        "publication, we drew a fixed random sample of completed \"nothing found\" trials from each registry and searched PubMed "
        "for each by its title keywords instead (from the trial's completion year onward; ANZCTR trials limited to Australian or New "
        "Zealand author affiliations). Every candidate's title was read, and the abstract (and, where needed, the author affiliations) "
        "of any that could be the same trial; a candidate was judged a match only if the paper plainly reports the same trial (same "
        "intervention, comparison, population and setting). The reviewing was done by the AI assistant "
        "that helped build this site, not by an independent human panel; every decision and its reason is published so anyone can "
        "check or redo it.</p>"
        f"<ul>{''.join(parts)}</ul>"
        "<p>So some \"nothing found\" trials do have a paper; the true share of trials with no public results at all is lower than "
        "the headline \"nothing found\" figure by roughly this proportion. Every one of those trials still has no results in its "
        "registry, which is what the 2017 pledge required. Title search misses papers too, so this check is itself an estimate.</p>"
        "<p class='small'>Candidates and decisions: <code>data/validation/</code> in the repository. Sample seed "
        f"{SEED}.</p>")
    (ROOT / "docs" / "data" / "validation.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out["registries"].items()}, indent=1))


if __name__ == "__main__":
    {"search": search, "report": report}[sys.argv[1]]()
