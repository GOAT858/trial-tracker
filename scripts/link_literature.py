"""Find published papers that carry a trial's registration ID.

Registries link some papers themselves. This script adds an independent search
of the literature, so a trial is only called "nothing found" after its ID has
been looked for in:

  1. PubMed's secondary-source ID field ([si]): registration numbers the journal
     or NLM attached to the article record. Harvested in bulk.
  2. Europe PMC abstracts: every article matching the registry's ID prefix,
     with IDs pulled out of the abstract text. Harvested in bulk.
  3. Europe PMC exact-ID search, which also covers open-access full text
     (methods sections, where registration numbers usually sit). Run only for
     due trials still without any evidence, using group testing: up to 20 IDs
     are OR-ed into one query; a batch with no hits clears all of them, and a
     batch with hits is split in halves until each hit is pinned to its trial.

Everything is cached under data/literature/<registry>/ so reruns are
incremental. Output: data/literature/<registry>/links.csv

Usage: python scripts/link_literature.py anzctr|isrctn [pubmed|epmc|pmc|search|combine|all]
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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
UA = "trial-results-tracker/1.0 (non-commercial research)"
CTX = ssl.create_default_context()
if Path("/etc/ssl/cert.pem").exists():
    CTX.load_verify_locations("/etc/ssl/cert.pem")
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/"

REGISTRIES = {
    "anzctr": {
        "si_term": "ANZCTR[si] OR ACTRN*[si]",
        "epmc_query": 'ACTRN* OR ANZCTR OR "Australian New Zealand Clinical Trials Registry"',
        # 14 digits starting 126, written ACTRN12612000966897 / ACTRN 126... / ANZCTR 126...
        "id_re": re.compile(r"(?:ACTRN|ANZCTR)?[\s:#\-]{0,3}(126\d{11})(?!\d)", re.I),
        "search_id": lambda d: f"ACTRN{d}",
    },
    "isrctn": {
        "si_term": "ISRCTN[si]",
        "epmc_query": "ISRCTN*",
        # ISRCTN + 8 digits; bare 8-digit numbers are too common to trust.
        "id_re": re.compile(r"ISRCTN[\s:#\-]{0,3}(\d{8})(?!\d)", re.I),
        "search_id": lambda d: f"ISRCTN{d}",
    },
}


def fetch(url, params=None, tries=5, timeout=120):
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
            # 429 = rate limited: a short pause is enough.
            print(f"    retry {i + 1}: HTTP {e.code}", file=sys.stderr, flush=True)
            time.sleep(1.5 if e.code == 429 else 3 * (i + 1))
        except Exception as e:
            print(f"    retry {i + 1}: {type(e).__name__} {e}"[:160], file=sys.stderr, flush=True)
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"failed: {url[:200]}")


class Linker:
    def __init__(self, reg):
        self.reg = reg
        self.cfg = REGISTRIES[reg]
        self.dir = ROOT / "data" / "literature" / reg
        self.dir.mkdir(parents=True, exist_ok=True)

    def ids_in(self, text):
        return sorted({m.group(1) for m in self.cfg["id_re"].finditer(text or "")})

    # ---------------------------------------------------------- PubMed [si]
    def pubmed(self):
        d = json.loads(fetch(EUTILS + "esearch.fcgi", {
            "db": "pubmed", "term": self.cfg["si_term"], "retmode": "json",
            "usehistory": "y", "retmax": 0}))["esearchresult"]
        count, webenv, qk = int(d["count"]), d["webenv"], d["querykey"]
        print(f"[{self.reg}] PubMed: {count} records with a registration ID")
        rows = []
        for start in range(0, count, 200):
            xml = fetch(EUTILS + "efetch.fcgi", {
                "db": "pubmed", "query_key": qk, "WebEnv": webenv,
                "retstart": start, "retmax": 200, "retmode": "xml"})
            for art in ET.fromstring(xml).iter("PubmedArticle"):
                t = art.find(".//ArticleTitle")
                acc = [a.text or "" for db in art.iter("DataBank") for a in db.iter("AccessionNumber")]
                abstract = " ".join("".join(a.itertext()) for a in art.iter("AbstractText"))
                rows.append({
                    "pmid": art.findtext(".//PMID"),
                    "doi": next((i.text for i in art.iter("ArticleId") if i.get("IdType") == "doi"), None),
                    "title": "".join(t.itertext()) if t is not None else "",
                    "year": art.findtext(".//JournalIssue/PubDate/Year")
                            or (art.findtext(".//JournalIssue/PubDate/MedlineDate") or "")[:4],
                    "pubtypes": [p.text for p in art.iter("PublicationType")],
                    "ids": sorted(set(self.ids_in(" ".join(acc))) | set(self.ids_in(abstract))),
                    "where": "pubmed_si"})
            print(f"  {min(start + 200, count)}/{count}", end="\r", flush=True)
            time.sleep(0.4)
        (self.dir / "pubmed.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        print()

    # ---------------------------------------------------------- Europe PMC bulk
    def epmc(self):
        rows, cursor, n = [], "*", 0
        while True:
            d = json.loads(fetch(EPMC + "search", {
                "query": self.cfg["epmc_query"], "format": "json", "resultType": "core",
                "pageSize": 1000, "cursorMark": cursor}))
            res = d["resultList"]["result"]
            for r in res:
                rows.append(self._epmc_row(r, self.ids_in(r.get("title", "") + " " + r.get("abstractText", "")), "epmc_abstract"))
            n += len(res)
            print(f"  [{self.reg}] Europe PMC: {n}/{d['hitCount']}", end="\r", flush=True)
            nxt = d.get("nextCursorMark")
            if not res or not nxt or nxt == cursor:
                break
            cursor = nxt
            time.sleep(0.3)
        (self.dir / "epmc.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        print()

    @staticmethod
    def _epmc_row(r, ids, where):
        pts = r.get("pubTypeList", {}).get("pubType", [])
        return {"pmid": r.get("pmid"), "pmcid": r.get("pmcid"), "doi": r.get("doi"),
                "title": r.get("title", ""), "year": r.get("pubYear"),
                "pubtypes": pts if isinstance(pts, list) else [pts], "ids": ids, "where": where}

    # ---------------------------------------------------------- exact-ID search
    def candidates(self):
        """Due trials (12m+ past completion) with no evidence of results yet."""
        mod = __import__(f"registries.{self.reg}", fromlist=["load"])
        df, _, meta = mod.load()
        cutoff = pd.Timestamp(meta["snapshot_date"]) - pd.DateOffset(months=12)
        due = df[df["due_status"].notna() & df["pc"].notna() & (df["pc"] <= cutoff)]
        bare = due[~due["registry_results"] & ~due["linked_paper"] & ~due["legacy_citation"]]
        found = {r[0] for r in self._bulk_links()}
        return sorted(set(bare["id_digits"]) - found)

    def search(self):
        cache_p = self.dir / "epmc_idsearch.jsonl"
        done = set()
        if cache_p.exists():
            for line in cache_p.read_text().splitlines():
                if line.strip():
                    done.update(json.loads(line)["searched"])
        todo = [d for d in self.candidates() if d not in done]
        print(f"[{self.reg}] exact-ID search: {len(done)} done, {len(todo)} to search")
        sid = self.cfg["search_id"]

        def query(ids, page=25):
            q = " OR ".join(sid(d) for d in ids)
            return json.loads(fetch(EPMC + "search", {
                "query": q, "format": "json", "resultType": "core", "pageSize": page}))

        def resolve(ids):
            """Group test: returns (hits, failed) where hits is a list of
            (digits, article rows) and failed lists IDs whose query errored."""
            try:
                d = query(ids, 25 if len(ids) == 1 else 1)
            except RuntimeError:
                if len(ids) == 1:
                    return [], ids
                d = {"hitCount": -1}  # unknown: split and retry smaller
            if d["hitCount"] == 0:
                return [], []
            if len(ids) == 1:
                return [(ids[0], [self._epmc_row(r, [ids[0]], "epmc_search")
                                  for r in d["resultList"]["result"]])], []
            mid = len(ids) // 2
            h1, f1 = resolve(ids[:mid])
            h2, f2 = resolve(ids[mid:])
            return h1 + h2, f1 + f2

        batches = [todo[i:i + 20] for i in range(0, len(todo), 20)]
        hits_total = failed_total = 0
        with cache_p.open("a") as f, ThreadPoolExecutor(max_workers=8) as pool:
            for i, (batch, (hits, failed)) in enumerate(zip(batches, pool.map(resolve, batches)), 1):
                hits_total += len(hits)
                failed_total += len(failed)
                # failed IDs are not marked searched, so a rerun retries them
                f.write(json.dumps({"searched": [b for b in batch if b not in failed], "hits": [
                    {"id": d, "articles": arts} for d, arts in hits]}) + "\n")
                f.flush()
                print(f"  batch {i}/{len(batches)} · trials with hits {hits_total} · failed {failed_total}",
                      flush=True)
        print()

    # ---------------------------------------------------------- PMC full text
    def pmc(self):
        """Exact-ID search of PubMed Central full text (NCBI), in groups of four.

        Same idea as search(), on NCBI's PMC index, which covers the full text
        of every PMC article and answers in a fraction of a second. Sequential,
        within NCBI's three-requests-a-second limit for keyless clients."""
        cache_p = self.dir / "pmc_idsearch.jsonl"
        # Papers keep appearing, so a trial searched over 90 days ago is
        # searched again; its earlier hits stay in the cache either way.
        fresh_after = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 90 * 86400))
        today = time.strftime("%Y-%m-%d", time.gmtime())
        done = set()
        if cache_p.exists():
            for line in cache_p.read_text().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    if rec.get("at", today) >= fresh_after:
                        done.update(rec["searched"])
        todo = [d for d in self.candidates() if d not in done]
        print(f"[{self.reg}] PMC full-text ID search: {len(done)} done, {len(todo)} to search")
        sid = self.cfg["search_id"]

        # Several requests in flight, but request *starts* spaced so the total
        # stays under NCBI's three a second: slow answers no longer stall us.
        import threading
        gate, last = threading.Lock(), [0.0]

        def pace():
            with gate:
                wait = last[0] + 0.4 - time.time()
                if wait > 0:
                    time.sleep(wait)
                last[0] = time.time()

        def esearch(ids):
            term = " OR ".join(f'"{sid(d)}"' for d in ids)
            pace()
            return json.loads(fetch(EUTILS + "esearch.fcgi", {
                "db": "pmc", "term": term, "retmode": "json", "retmax": 50}))["esearchresult"]

        def one(d):
            r = esearch([d])
            return (d, r["idlist"]) if int(r["count"]) else None

        def resolve(ids):
            # Dorfman group testing: one query per group of 4, and each ID
            # alone only when its group hits. At the ~7% hit rate seen here
            # that halves the requests. NCBI answers parallel keyless
            # clients with 429s, so everything is sequential.
            out = []
            for i in range(0, len(ids), 4):
                group = ids[i:i + 4]
                if len(group) > 1 and int(esearch(group)["count"]) == 0:
                    continue
                out += [h for h in map(one, group) if h]
            return out

        def summarise(pmcids):
            pace()
            res = json.loads(fetch(EUTILS + "esummary.fcgi", {
                "db": "pmc", "id": ",".join(pmcids), "retmode": "json"}))["result"]
            out = []
            for u in pmcids:
                a = res.get(u, {})
                ids = {x.get("idtype"): x.get("value") for x in a.get("articleids", [])}
                out.append({"pmid": ids.get("pmid"), "pmcid": "PMC" + u, "doi": ids.get("doi"),
                            "title": a.get("title", ""), "year": (a.get("pubdate") or "")[:4],
                            "pubtypes": [], "ids": [], "where": "pmc_fulltext"})
            return out

        batches = [todo[i:i + 50] for i in range(0, len(todo), 50)]
        hits_total = 0
        with cache_p.open("a") as f:
            for i, batch in enumerate(batches, 1):
                hits = resolve(batch)
                rows = [{"id": d, "articles": summarise(p[:20])} for d, p in hits]
                hits_total += len(rows)
                f.write(json.dumps({"searched": batch, "hits": rows, "at": today}) + "\n")
                f.flush()
                print(f"  batch {i}/{len(batches)} · trials with hits {hits_total}", flush=True)

    # ---------------------------------------------------------- combine
    def _bulk_links(self):
        out = []
        for fname in ("pubmed.jsonl", "epmc.jsonl"):
            p = self.dir / fname
            if p.exists():
                for line in p.read_text().splitlines():
                    if line.strip():
                        r = json.loads(line)
                        # IDs in the title count too (older caches only scanned abstracts).
                        for i in sorted(set(r["ids"]) | set(self.ids_in(r.get("title", "")))):
                            out.append((i, r))
        return out

    def _pubmed_types(self, pmids):
        """PubMed publication types for these PMIDs; Cochrane reviews are
        also tagged Review whatever PubMed says. Cached across runs."""
        cache_p = self.dir / "pubmed_types.json"
        cache = json.loads(cache_p.read_text()) if cache_p.exists() else {}
        todo = sorted(p for p in pmids if p not in cache)
        for i in range(0, len(todo), 200):
            time.sleep(0.36)
            res = json.loads(fetch(EUTILS + "esummary.fcgi", {
                "db": "pubmed", "id": ",".join(todo[i:i + 200]), "retmode": "json"}))["result"]
            for u in todo[i:i + 200]:
                a = res.get(u, {})
                types = list(a.get("pubtype", []))
                if "cochrane" in (a.get("fulljournalname") or a.get("source") or "").lower():
                    types.append("Review")
                cache[u] = types
        if todo:
            cache_p.write_text(json.dumps(cache))
        return cache

    def combine(self):
        links = self._bulk_links()
        for name in ("epmc_idsearch.jsonl", "pmc_idsearch.jsonl"):
            p = self.dir / name
            if p.exists():
                for line in p.read_text().splitlines():
                    if line.strip():
                        for h in json.loads(line)["hits"]:
                            for a in h["articles"]:
                                links.append((h["id"], a))
        # PMC summaries carry no publication type, and Cochrane reviews have
        # titles like any trial's, so look the types up in PubMed (cached).
        meta = self._pubmed_types({a.get("pmid") for _, a in links
                                   if a.get("where") == "pmc_fulltext" and a.get("pmid")})
        for _, a in links:
            if a.get("where") == "pmc_fulltext" and a.get("pmid") in meta:
                a["pubtypes"] = meta[a["pmid"]]
        seen, rows = set(), []
        for digits, r in links:
            key = (digits, r.get("pmid") or r.get("doi") or r.get("title"))
            if key in seen:
                continue
            seen.add(key)
            rows.append([digits, r["where"], r.get("pmid") or "", r.get("doi") or "",
                         r.get("title") or "", r.get("year") or "", ";".join(p for p in r["pubtypes"] if p)])
        with (self.dir / "links.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id_digits", "where", "pmid", "doi", "title", "year", "pubtypes"])
            w.writerows(rows)
        print(f"[{self.reg}] links.csv: {len(rows)} trial-article links, "
              f"{len({r[0] for r in rows})} distinct trials")


if __name__ == "__main__":
    reg = sys.argv[1]
    step = sys.argv[2] if len(sys.argv) > 2 else "all"
    L = Linker(reg)
    if step in ("all", "pubmed"):
        L.pubmed()
    if step in ("all", "epmc"):
        L.epmc()
    if step == "search":
        L.search()  # Europe PMC exact-ID search (slow; optional)
    if step in ("all", "pmc"):
        L.pmc()
    L.combine()
