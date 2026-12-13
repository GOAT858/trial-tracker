#!/usr/bin/env python3
"""List a reviewed submission (preprint or unregistered trial) on the site.

A person reviews each GitHub issue against the checklist on preprints.html ("How review works").
Only after that review, run:

    python3 scripts/accept_submission.py 12            # add issue #12 to docs/data/submissions.json
    python3 scripts/accept_submission.py 12 --close    # ...and comment on and close the issue
    python3 scripts/accept_submission.py 12 --decline "Link is not publicly readable"

Then commit and push docs/data/submissions.json. Needs the GitHub CLI (`gh`), logged in.
"""
import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

REPO = "GOAT858/trial-tracker"
OUT = Path(__file__).resolve().parent.parent / "docs" / "data" / "submissions.json"
FIELDS = {
    "Submission type": "type",
    "Trial registration number": "trial_id",
    "Title": "title",
    "Link to the preprint or results": "link",
    "DOI": "doi",
    "Lead organisation": "org",
    "Country": "country",
    "Condition": "condition",
    "Number of participants": "participants",
    "Completion date": "completion",
    "Summary of results": "summary",
    "Your relationship to the trial": "relationship",
}


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def parse(body):
    """Read '### Heading' sections, the format of both the site's form and the GitHub issue form."""
    out = {}
    for head, text in re.findall(r"^###\s+(.+?)\s*\n(.*?)(?=^###\s|\Z)", body, flags=re.S | re.M):
        key = FIELDS.get(head.strip())
        val = text.strip()
        if key and val and val != "_No response_":
            out[key] = val
    return out


def problems(x):
    p = []
    for k in ("type", "title", "link", "org", "summary", "relationship"):
        if not x.get(k):
            p.append(f"missing {k}")
    if x.get("type") not in ("Results for a registered trial", "Unregistered trial"):
        p.append("unknown submission type")
    if x.get("type") == "Results for a registered trial" and not x.get("trial_id"):
        p.append("registered trial without a registration number")
    if x.get("link") and not re.match(r"^https?://\S+$", x["link"]):
        p.append("link is not a web address")
    if x.get("participants"):
        if re.fullmatch(r"\d{1,7}", x["participants"].replace(",", "")):
            x["participants"] = int(x["participants"].replace(",", ""))
        else:
            p.append("participants is not a number")
    if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", x.get("summary", "")):
        p.append("summary contains an email address")
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("issue", type=int)
    ap.add_argument("--close", action="store_true", help="comment on and close the issue after listing it")
    ap.add_argument("--decline", metavar="REASON", help="close the issue as declined, with this reason, without listing it")
    a = ap.parse_args()

    if a.decline:
        gh("issue", "close", str(a.issue), "--repo", REPO, "--reason", "not planned",
           "--comment", f"Thank you for the submission. It has not been listed: {a.decline}")
        print(f"Declined #{a.issue}.")
        return

    issue = json.loads(gh("issue", "view", str(a.issue), "--repo", REPO, "--json", "number,body,createdAt,url,state"))
    x = parse(issue["body"] or "")
    if x.get("trial_id"):
        x["trial_id"] = re.sub(r"\s+", "", x["trial_id"]).upper()
    if x.get("doi"):
        x["doi"] = re.sub(r"^https?://(dx\.)?doi\.org/", "", x["doi"])
    bad = problems(x)
    if bad:
        sys.exit(f"Not listed. Issue #{a.issue}: " + "; ".join(bad))

    data = json.loads(OUT.read_text()) if OUT.exists() else {"items": []}
    if any(i.get("issue") == issue["url"] for i in data["items"]):
        sys.exit(f"Issue #{a.issue} is already listed.")
    x.update(submitted=issue["createdAt"][:10], accepted=date.today().isoformat(), issue=issue["url"])
    data["items"].append(x)
    data["items"].sort(key=lambda i: i["accepted"], reverse=True)
    data["updated"] = date.today().isoformat()
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"Listed #{a.issue}: {x.get('trial_id') or 'Unregistered'} {x['title']}")
    print(f"Now commit and push {OUT.relative_to(OUT.parents[2])}.")

    if a.close:
        gh("issue", "close", str(a.issue), "--repo", REPO, "--reason", "completed",
           "--comment", "Reviewed and listed on https://goat858.github.io/trial-tracker/preprints.html (live after the next push). "
                        "It is marked as not peer reviewed and does not change the trial's outcome in the register.")


if __name__ == "__main__":
    main()
