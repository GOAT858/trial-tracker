"""Results posted on ClinicalTrials.gov for trials that are also registered there.

Many trials, industry trials above all, are registered in more than one
registry and post results only on ClinicalTrials.gov. A trial counts as
having registry results if any ClinicalTrials.gov record its own registry
entry names (an NCT number) has results posted. Generous on purpose.

Reads every registry adapter's `nct` column, asks the ClinicalTrials.gov v2
API about those NCT numbers in batches, and writes data/literature/ctgov.json:
    {"NCT01234567": {"has_results": true, "results_posted": "2014-09-15",
                     "status": "COMPLETED"}, ...}

Usage: python scripts/link_ctgov.py
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from link_literature import fetch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "literature" / "ctgov.json"
API = "https://clinicaltrials.gov/api/v2/studies"
BATCH = 200


def nct_ids():
    ids = set()
    for reg in ("anzctr", "isrctn"):
        mod = __import__(f"registries.{reg}", fromlist=["load"])
        try:
            df, _, _ = mod.load()
        except FileNotFoundError:
            continue
        for v in df["nct"]:
            ids.update(v or [])
        print(f"[{reg}] {sum(1 for v in df['nct'] if v)} trials name an NCT number")
    return sorted(ids)


def main():
    ids = nct_ids()
    out = {}
    for i in range(0, len(ids), BATCH):
        chunk = ids[i:i + BATCH]
        body = json.loads(fetch(API, {
            "filter.ids": ",".join(chunk),
            "fields": "NCTId,HasResults,OverallStatus,ResultsFirstPostDate",
            "pageSize": 1000}))
        for s in body.get("studies", []):
            p = s["protocolSection"]
            nct = p["identificationModule"]["nctId"]
            st = p.get("statusModule", {})
            out[nct] = {"has_results": bool(s.get("hasResults")),
                        "results_posted": st.get("resultsFirstPostDateStruct", {}).get("date", ""),
                        "status": st.get("overallStatus", "")}
        print(f"  {min(i + BATCH, len(ids))}/{len(ids)} NCT numbers checked", flush=True)
        time.sleep(0.5)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "source": API, "checked_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "asked": len(ids), "found": len(out),
        "with_results": sum(v["has_results"] for v in out.values()),
        "studies": out}, indent=0))
    print(f"ClinicalTrials.gov: {len(out)} of {len(ids)} found, "
          f"{sum(v['has_results'] for v in out.values())} with results posted")


if __name__ == "__main__":
    main()
