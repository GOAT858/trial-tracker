"""Find published papers that mention an ANZCTR trial ID.

ANZCTR already links some papers itself (Embase / Dimensions). This script
adds an independent search of the literature, so a trial is only called
"nothing found" after its ID has been looked for in:

  1. PubMed, secondary-source ID field ([si]): registration numbers that the
     journal or NLM attached to the article record.
  2. Europe PMC abstracts: every article matching ACTRN* or ANZCTR, with trial
     IDs pulled out of the abstract text.
  3. Europe PMC open-access full text: for those articles whose abstract
     did not carry the ID, the full text is fetched and searched (methods
     sections are where registration numbers usually sit).

Everything is cached under data/literature/ so reruns are incremental.
Output: data/literature/links.csv  (one row per trial-ID / article pair).

Usage: python scripts/link_literature.py [--skip-fulltext]
"""

import csv
import json
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIT = ROOT / "data" / "literature"
UA = "trial-results-tracker/1.0 (non-commercial research)"
CTX = ssl.create_default_context()
for _b in ("/etc/ssl/cert.pem",):
    if Path(_b).exists():
        CTX.load_verify_locations(_b)

# ANZCTR numbers are 14 digits starting 126 (registered 2005 onwards), usually
# written ACTRN12612000966897, sometimes with a space, colon or "ANZCTR" prefix.
ID_RE = re.compile(r"(?:ACTRN|ANZCTR)?[\s:#\-]{0,3}(126\d{11})(?!\d)", re.I)


def fetch(url, params=None, tries=4, timeout=90):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, context=CTX, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 * (i + 1))
        except Exception:
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"failed: {url[:200]}")


def ids_in(text):
    return sorted({m.group(1) for m in ID_RE.finditer(text or "")})


# --------------------------------------------------------------- PubMed
def pubmed_harvest():
    out = LIT / "pubmed.jsonl"
    E = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    d = json.loads(fetch(E + "esearch.fcgi", {
        "db": "pubmed", "term": "ANZCTR[si] OR ACTRN*[si]",
        "retmode": "json", "usehistory": "y", "retmax": 0}))["esearchresult"]
    count, webenv, qk = int(d["count"]), d["webenv"], d["querykey"]
    print(f"PubMed: {count} records with an ANZCTR secondary ID")
    rows = []
    for start in range(0, count, 200):
        xml = fetch(E + "efetch.fcgi", {
            "db": "pubmed", "query_key": qk, "WebEnv": webenv,
            "retstart": start, "retmax": 200, "retmode": "xml"})
        root = ET.fromstring(xml)
        for art in root.iter("PubmedArticle"):
            pmid = art.findtext(".//PMID")
            title = "".join(art.find(".//ArticleTitle").itertext()) if art.find(".//ArticleTitle") is not None else ""
            year = art.findtext(".//JournalIssue/PubDate/Year") or (art.findtext(".//JournalIssue/PubDate/MedlineDate") or "")[:4]
            ptypes = [p.text for p in art.iter("PublicationType")]
            acc = []
            for db in art.iter("DataBank"):
                acc += [a.text or "" for a in db.iter("AccessionNumber")]
            abstract = " ".join("".join(a.itertext()) for a in art.iter("AbstractText"))
            doi = next((i.text for i in art.iter("ArticleId") if i.get("IdType") == "doi"), None)
            ids = sorted(set(ids_in(" ".join(acc))) | set(ids_in(abstract)))
            rows.append({"pmid": pmid, "doi": doi, "title": title, "year": year,
                         "pubtypes": ptypes, "ids": ids, "where": "pubmed_si"})
        print(f"  {min(start + 200, count)}/{count}", end="\r")
        time.sleep(0.4)
    out.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    print(f"\nPubMed: {sum(1 for r in rows if r['ids'])} records carry a parseable ANZCTR ID")


# --------------------------------------------------------------- Europe PMC
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/"


def epmc_harvest():
    out = LIT / "epmc.jsonl"
    rows, cursor, n = [], "*", 0
    while True:
        d = json.loads(fetch(EPMC + "search", {
            "query": "ACTRN* OR ANZCTR OR \"Australian New Zealand Clinical Trials Registry\"",
            "format": "json", "resultType": "core", "pageSize": 1000, "cursorMark": cursor}))
        res = d["resultList"]["result"]
        for r in res:
            pts = r.get("pubTypeList", {}).get("pubType", [])
            rows.append({
                "id": r.get("id"), "source": r.get("source"), "pmid": r.get("pmid"),
                "pmcid": r.get("pmcid"), "doi": r.get("doi"), "title": r.get("title", ""),
                "year": r.get("pubYear"), "pubtypes": pts if isinstance(pts, list) else [pts],
                "oa": r.get("isOpenAccess") == "Y" and bool(r.get("pmcid")),
                "ids": ids_in(r.get("abstractText", "")), "where": "epmc_abstract"})
        n += len(res)
        print(f"  Europe PMC: {n}/{d['hitCount']}", end="\r")
        nxt = d.get("nextCursorMark")
        if not res or not nxt or nxt == cursor:
            break
        cursor = nxt
        time.sleep(0.3)
    out.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    print(f"\nEurope PMC: {len(rows)} articles, {sum(1 for r in rows if r['ids'])} with an ID in the abstract")


def epmc_fulltext():
    cache = LIT / "epmc_fulltext.jsonl"
    done = {}
    if cache.exists():
        for line in cache.read_text().splitlines():
            if line.strip():
                j = json.loads(line)
                done[j["pmcid"]] = j["ids"]
    todo = [r for r in map(json.loads, (LIT / "epmc.jsonl").read_text().splitlines())
            if r["oa"] and not r["ids"] and r["pmcid"] not in done]
    print(f"Full text: {len(done)} cached, {len(todo)} to fetch")
    with cache.open("a") as f:
        for i, r in enumerate(todo, 1):
            xml = fetch(f"{EPMC}{r['pmcid']}/fullTextXML")
            ids = ids_in(xml.decode("utf-8", "replace")) if xml else []
            f.write(json.dumps({"pmcid": r["pmcid"], "ids": ids, "ok": xml is not None}) + "\n")
            if i % 50 == 0:
                f.flush()
                print(f"  {i}/{len(todo)}", end="\r")
            time.sleep(0.15)
    print()


# --------------------------------------------------------------- combine
def combine():
    links = []
    for r in map(json.loads, (LIT / "pubmed.jsonl").read_text().splitlines()):
        for i in r["ids"]:
            links.append((i, r["where"], r["pmid"], r["doi"], r["title"], r["year"], ";".join(r["pubtypes"])))
    ep = LIT / "epmc.jsonl"
    epmc = [json.loads(l) for l in ep.read_text().splitlines() if l.strip()] if ep.exists() else []
    ft = {}
    if (LIT / "epmc_fulltext.jsonl").exists():
        for l in (LIT / "epmc_fulltext.jsonl").read_text().splitlines():
            if l.strip():
                j = json.loads(l)
                ft[j["pmcid"]] = j["ids"]
    for r in epmc:
        where, ids = r["where"], r["ids"]
        if not ids and r["pmcid"] in ft:
            where, ids = "epmc_fulltext", ft[r["pmcid"]]
        for i in ids:
            links.append((i, where, r["pmid"], r["doi"], r["title"], r["year"], ";".join(r["pubtypes"])))
    seen, uniq = set(), []
    for l in links:
        key = (l[0], l[2] or l[3] or l[4])
        if key not in seen:
            seen.add(key)
            uniq.append(l)
    with (LIT / "links.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["actrn_digits", "where", "pmid", "doi", "title", "year", "pubtypes"])
        w.writerows(uniq)
    print(f"links.csv: {len(uniq)} trial-article links, {len({u[0] for u in uniq})} distinct trial IDs")


if __name__ == "__main__":
    LIT.mkdir(parents=True, exist_ok=True)
    step = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "all"
    if step in ("all", "pubmed"):
        pubmed_harvest()
    if step in ("all", "epmc"):
        epmc_harvest()
    if step in ("all", "fulltext") and "--skip-fulltext" not in sys.argv:
        epmc_fulltext()
    combine()
