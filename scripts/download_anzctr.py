"""Download the full ANZCTR registry export (all trials, Excel format).

ANZCTR's search page is an ASP.NET WebForms page. There is no API, but the
"Download ALL" option exports the entire registry. This script:

  1. GETs the search page and copies its hidden form fields,
  2. POSTs a search (any term) to reach the results page,
  3. POSTs the results page's form with the "all.xls" download option.

The result is a zip holding one .xlsx (19 sheets) plus the data dictionary.
Writes data/raw/anzctr_<date>.zip and data/raw/manifest.json (date, size,
sha256), so the exact snapshot is recorded even though the zip is not
committed.

Usage: python scripts/download_anzctr.py
"""

import hashlib
import http.cookiejar
import json
import re
import ssl
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html import unescape
from pathlib import Path

URL = "https://anzctr.org.au/TrialSearch.aspx"
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SEARCH_TERM = "cancer"
UA = "Mozilla/5.0 (research; trial-results-tracker)"


def make_opener():
    # python.org builds on macOS can ship without CA certs; use the system bundle.
    ctx = ssl.create_default_context()
    for bundle in ("/etc/ssl/cert.pem", "/usr/local/etc/openssl/cert.pem"):
        if Path(bundle).exists():
            ctx.load_verify_locations(bundle)
            break
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ctx),
        urllib.request.HTTPCookieProcessor(jar),
    )


def hidden_fields(html: str) -> dict:
    fields = {}
    for tag in re.findall(r"<input[^>]+>", html, flags=re.I):
        if not re.search(r'type="hidden"', tag, flags=re.I):
            continue
        name = re.search(r'name="([^"]*)"', tag)
        value = re.search(r'value="([^"]*)"', tag)
        if name:
            fields[name.group(1)] = unescape(value.group(1)) if value else ""
    return fields


def post(opener, url, fields, action_html):
    # Post to the form's own action, which carries the search query string.
    m = re.search(r'<form[^>]+action="([^"]*)"', action_html, flags=re.I)
    target = urllib.parse.urljoin(url, unescape(m.group(1))) if m else url
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(target, data=data, headers={"User-Agent": UA})
    return opener.open(req, timeout=600), target


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    opener = make_opener()

    print("GET search page")
    req = urllib.request.Request(URL, headers={"User-Agent": UA})
    page = opener.open(req, timeout=120).read().decode("utf-8", "replace")

    fields = hidden_fields(page)
    # The download control only renders once a search has returned results.
    # Any common term works; "Download ALL" ignores the search itself.
    fields["ctl00$body$searchTxtBx"] = SEARCH_TERM
    fields["ctl00$body$btnSearch"] = "SEARCH"
    print("POST search")
    resp, results_url = post(opener, URL, fields, page)
    results = resp.read().decode("utf-8", "replace")

    if "drpDwnLstDownload" not in results:
        sys.exit("Search returned no download control; the page may have changed.")
    fields = hidden_fields(results)
    fields["ctl00$body$searchTxtBx"] = SEARCH_TERM
    fields["ctl00$body$drpDwnLstDownload"] = "all.xls"
    fields["ctl00$body$btnDownload"] = "DOWNLOAD"
    print("POST download (whole registry; ~95 MB, takes a minute or two)")
    resp, _ = post(opener, URL, fields, results)
    ctype = resp.headers.get("Content-Type", "")
    body = resp.read()
    if body[:2] != b"PK":
        sys.exit(f"Expected a zip, got {ctype!r} ({len(body)} bytes)")

    now = datetime.now(timezone.utc)
    out = RAW / f"anzctr_{now:%Y-%m-%d}.zip"
    out.write_bytes(body)
    manifest = {
        "source": "ANZCTR TrialSearch.aspx, download option 'all.xls'",
        "downloaded_utc": now.isoformat(timespec="seconds"),
        "file": out.name,
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
    }
    (RAW / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
