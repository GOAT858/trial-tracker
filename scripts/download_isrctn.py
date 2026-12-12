"""Download every ISRCTN record through the registry's public API.

The API has no pagination, so the registry is harvested in windows of
`dateApplied` (which never changes, so no trial can move between windows
mid-harvest). A window whose totalCount exceeds the page size is split in
half until each fits. Requests are sequential and single-threaded, as the
ISRCTN API guidelines ask.

Each record is reduced to the fields the tracker needs and written to
data/raw/isrctn/trials.jsonl.gz, with data/raw/isrctn/manifest.json recording
the date, count and checksum.

Usage: python scripts/download_isrctn.py
"""

import gzip
import hashlib
import json
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "isrctn"
API = "https://www.isrctn.com/api/query/format/default"
NS = {"i": "http://www.67bricks.com/isrctn"}
PAGE = 400
UA = "trial-results-tracker/1.0 (non-commercial research; sequential)"
CTX = ssl.create_default_context()
if Path("/etc/ssl/cert.pem").exists():
    CTX.load_verify_locations("/etc/ssl/cert.pem")


def fetch(q, limit):
    url = API + "?" + urllib.parse.urlencode({"q": q, "limit": limit})
    for i in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, context=CTX, timeout=300) as r:
                return r.read()
        except Exception as e:
            print(f"  retry {i + 1}: {e}")
            time.sleep(10 * (i + 1))
    raise RuntimeError(f"failed: {q}")


def window_q(a, b):
    return f"dateApplied GE {a:%Y-%m-%dT00:00:00} AND dateApplied LT {b:%Y-%m-%dT00:00:00}"


def txt(el, path):
    x = el.find(path, NS)
    return (x.text or "").strip() if x is not None and x.text else ""


def parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    total = int(root.get("totalCount", "0"))
    recs = []
    for ft in root.findall("i:fullTrial", NS):
        t = ft.find("i:trial", NS)
        isrctn = t.find("i:isrctn", NS)
        outputs = [o.get("outputType") for o in t.findall("i:outputs/i:output", NS)]
        sponsors = ft.findall("i:sponsor", NS)
        sp = sponsors[0] if sponsors else None
        # Other registrations (ClinicalTrials.gov, EudraCT...): results may sit there.
        sec = " ".join(filter(None, [txt(t, ".//i:clinicalTrialsGovNumber"), txt(t, ".//i:eudraCTNumber")] +
                       [(n.get("canonicalSecondaryNumber") or "") + " " + (n.text or "")
                        for n in t.findall(".//i:secondaryNumbers/i:secondaryNumber", NS)]))
        recs.append({
            "id": (isrctn.text or "").strip(),
            "nct": sorted(set(re.findall(r"NCT\d{8}", sec, re.I))),
            "registered": (isrctn.get("dateAssigned") or "")[:10],
            "title": txt(t, "i:trialDescription/i:title"),
            "status_override": txt(t, "i:trialDesign/i:overallStatusOverride") or txt(t, ".//i:overallStatusOverride"),
            "recruitment_override": txt(t, ".//i:recruitmentStatusOverride"),
            "end": txt(t, "i:trialDesign/i:overallEndDate")[:10],
            "design": txt(t, "i:trialDesign/i:primaryStudyDesign"),
            "phase": txt(t, ".//i:phase"),
            "target": txt(t, "i:participants/i:targetEnrolment"),
            "final": txt(t, "i:participants/i:totalFinalEnrolment"),
            "countries": [c.text for c in t.findall("i:participants/i:recruitmentCountries/i:country", NS) if c.text],
            "conditions": sorted({c.text for c in t.findall("i:conditions/i:condition/i:diseaseClass1", NS) if c.text}),
            "outputs": outputs,
            "publication_stage": txt(t, "i:results/i:publicationStage"),
            "publication_details": txt(t, "i:results/i:publicationDetails"),
            "basic_report": txt(t, "i:results/i:basicReport"),
            "plain_report": txt(t, "i:results/i:plainEnglishReport"),
            "sponsor": txt(sp, "i:organisation") if sp is not None else "",
            "sponsor_type": txt(sp, "i:sponsorType") if sp is not None else "",
            "commercial": txt(sp, "i:commercialStatus") if sp is not None else "",
            "funders": [txt(f, "i:name") for f in ft.findall("i:funder", NS) if txt(f, "i:name")],
        })
    return total, recs


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    start = datetime(1990, 1, 1)
    end = datetime.now() + timedelta(days=1)
    windows = []
    y = start
    while y < end:
        windows.append((y, min(datetime(y.year + 1, 1, 1), end)))
        y = datetime(y.year + 1, 1, 1)

    records, requests = {}, 0
    CATEGORIES = ["Not Specified", "Cancer", "Circulatory System", "Digestive System",
                  "Ear, Nose and Throat", "Eye Diseases", "Genetic Diseases",
                  "Haematological Disorders", "Infections and Infestations",
                  "Injury, Occupational Diseases, Poisoning", "Mental and Behavioural Disorders",
                  "Musculoskeletal Diseases", "Neonatal Diseases", "Nervous System Diseases",
                  "Not Applicable", "Nutritional, Metabolic, Endocrine", "Oral Health",
                  "Pregnancy and Childbirth", "Respiratory", "Signs and Symptoms",
                  "Skin and Connective Tissue Diseases", "Surgery",
                  "Urological and Genital Diseases"]

    def harvest(q):
        """Fetch one query; returns True if it fit in a page."""
        nonlocal requests
        total, recs = parse(fetch(q, PAGE))
        requests += 1
        time.sleep(1.0)
        if total > len(recs):
            return False, total
        for r in recs:
            records[r["id"]] = r
        return True, total

    def split_dates(field, a, b, base=""):
        """Adaptive bisection on a date field; returns windows that overflow
        even at one day (to be split on another dimension)."""
        stuck, stack = [], [(a, b)]
        while stack:
            x, y = stack.pop(0)
            q = (base + " AND " if base else "") + window_q(x, y).replace("dateApplied", field)
            ok, total = harvest(q)
            if ok:
                if total:
                    print(f"  {field} {x:%Y-%m-%d}..{y:%Y-%m-%d}{' within ' + base[:40] if base else ''}: "
                          f"{total:4} (have {len(records)})", flush=True)
                continue
            if (y - x).days <= 1:
                stuck.append(q)
                continue
            mid = x + (y - x) / 2
            mid = datetime(mid.year, mid.month, mid.day)
            stack[:0] = [(x, mid), (mid, y)]
        return stuck

    for a, b in windows:
        for q1 in split_dates("dateApplied", a, b):
            print(f"  splitting {q1} on lastEdited", flush=True)
            for q2 in split_dates("lastEdited", start, end, base=q1):
                print(f"  splitting {q2} on conditionCategory", flush=True)
                for cat in CATEGORIES:
                    ok, total = harvest(f'{q2} AND conditionCategory:"{cat}"')
                    if not ok:
                        sys.exit(f"Still over {PAGE}: {q2} / {cat} ({total})")

    now = datetime.now(timezone.utc)
    body = "\n".join(json.dumps(records[k], sort_keys=True) for k in sorted(records)).encode()
    path = OUT / "trials.jsonl.gz"
    with gzip.open(path, "wb") as f:
        f.write(body)
    # Completeness check: the registry's own count of all records.
    registry_total, _ = parse(fetch("dateApplied LT 2100-01-01T00:00:00", 1))
    manifest = {
        "registry_reported_total": registry_total,
        "source": "ISRCTN API, /api/query/format/default, windows of dateApplied",
        "downloaded_utc": now.isoformat(timespec="seconds"),
        "file": path.name,
        "records": len(records),
        "requests": requests,
        "sha256_uncompressed": hashlib.sha256(body).hexdigest(),
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
