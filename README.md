# Results Owed

**A public, trial-by-trial tracker of completed clinical trials that never disclosed their results, for two
major registries that had none: the Australian New Zealand Clinical Trials Registry (ANZCTR) and the
international ISRCTN registry.**

**Live site:** https://results-owed.pages.dev (mirror: https://goat858.github.io/trial-tracker/)

## After the headlines

On **18 May 2017** the WHO announced that about half of all clinical trials go unreported. The world's
biggest health research funders, including the Gates Foundation, Wellcome, the UK Medical Research Council
and NIHR, the Indian Council of Medical Research and Médecins Sans Frontières, signed a
[joint statement](https://www.who.int/news/item/18-05-2017-joint-statement-on-registration). They pledged:

- results disclosed within **12 months** of a trial's primary completion;
- monitoring of it; and, in the statement's last line, *"the outputs from the monitoring process will be
  publicly available."*

New Zealand's Health Research Council joined in 2020. Then the story left the news. The US got the FDAAA
TrialsTracker and the EU got the EU Trials Tracker. For ANZCTR and ISRCTN we found no live public monitor
that names trials. This project is that monitor, rebuilt from public data by scripts anyone can run.

## What it found

Snapshots of 12 Dec 2026: every record on both registries (58,332 trials). The figures below cover
completed trials whose primary completion was more than 12 months before the snapshot.

| | ANZCTR | ISRCTN | Both |
|---|---:|---:|---:|
| Completed trials past the 12-month deadline | 11,142 | 23,904 | **35,046** |
| Results in a registry | 22.2% | 66.2% | 52.2% |
| No registry results, but a paper carrying the trial ID | 44.8% | 1.9% | 15.6% |
| **Nothing found anywhere** | **3,672 (33.0%)** | **7,620 (31.9%)** | **11,292 (32.2%)** |
| Volunteers in interventional trials with nothing found | 342,739 | 1,273,007 | **1,615,746** |
| Completed 2018 on (after the pledge): nothing found | 2,121 (34.8%) | 3,315 (34.8%) | **5,436 (34.8%)** |
| Stopped early: nothing found | 52.5% | 82.5% | 64.1% |

- **After the headlines, nothing improved.** Trials completed since the pledge do no better than the
  historical record: 34.8% have nothing found, against 32.2% across all years. On ANZCTR, registry
  disclosure rose after the registry added a results section in late 2018, peaking at 36% for trials
  completed in 2021. It has fallen every year since, to 23% for trials completed in 2024.
- **The signatories, on their own terms.** Each is measured only on trials that ended after its policy
  deadline (12 months after signing):
  - **NIHR:** 77.6% of 1,685 trials have registry results.
  - **Wellcome:** 68.6% of 159.
  - **UK MRC:** 68.2% of 261.
  - **Gates Foundation:** 62.5% of 64.
  - **Health Research Council of New Zealand:** 33.8% of 74, with 23 trials having nothing found anywhere.
- **Our own search mattered.** 1,285 trials moved out of "nothing found" only because of the PubMed, Europe PMC
  and PubMed Central full-text search; the registries showed nothing for them. Another 29 had results only
  on ClinicalTrials.gov.
- **How often "nothing found" is wrong.** A random sample of 100 "nothing found" trials per registry was
  searched by title instead of ID. A paper that reports the trial turned up for 5 of 100 on ANZCTR (5.0%,
  95% CI 2.2–11.2%) and 8 of 100 on ISRCTN (8.0%, 95% CI 4.1–15.0%). One ISRCTN miss carried its ID in its
  title, which exposed a bug (titles weren't scanned for IDs); it is fixed, and the miss is still counted. So roughly 30% of due trials have no public results at all, and every one of
  them still has no results in its registry. The review was done by the AI assistant that built the
  site, not by independent humans. All decisions are in `data/validation/`.

## The site

| Page | What it does |
|---|---|
| **Home** | A registry front page: one search box, the four headline counts (each a link to that set of trials), and entry points to every tool |
| **Search trials** | All 37,174 due trial records with registry-style filters: outcome, registry, status, completion year, sponsor type, phase, study type, condition area and sponsor, each with live counts. Sort, page, and download the whole filtered set as CSV, JSON or a summary table (counts by registry, year and outcome). Click a trial for its record: verdict, details, what was checked, linked articles, and buttons to download the record, copy a citation, ask for the results, or report a result we missed (opens a pre-filled GitHub issue) |
| **Check a list** | For systematic reviews and guidelines: paste a reference list, search export or trial IDs (ACTRN, ISRCTN, or NCT for dual-registered trials) and get each trial's status, a sentence for the paper, and a CSV. Runs entirely in the browser |
| **Preprints** | A moderated, public list of preprints and results for trials, including trials that were never registered. Anyone can submit through a form that checks the entry (required fields, ID format and register lookup, links, DOI, dates, no emails or phone numbers) and opens it as a GitHub issue. A person reviews every submission; nothing is listed automatically. Listings are marked "not peer reviewed" and never change a trial's outcome in the register |
| **Data & downloads** | Every data file with row counts, sizes and SHA-256 checksums; ready-made subsets (e.g. completed trials with nothing found); the data dictionary; R and Python code that loads the data; a methods paragraph for papers; citation text and BibTeX |
| **Findings** | The full analysis: key findings, the pledge and its signatories, change since 2017, the people affected, disease areas, sponsor types, phases, the two registries compared, the literature search |
| **Sponsors** | Every sponsor with 10+ trials due, sortable and filterable, defaulting to trials completed after the pledge. Each sponsor gets a report card, a link to all its trials in the search, and a button that drafts a factual letter to the sponsor listing its trials with nothing found (the site never sends anything) |
| **Funders** | Every signatory of the 2017 statement named in the registries' funding fields, each measured only on trials ending after its own policy deadline, plus every other named funder |
| **Take action** | For participants (a message to send), sponsors (how to post results on each registry), funders and journalists |
| **Method** | The rule, the registries, the literature search, validation, limitations, who else does this, downloads, how to reproduce it |

Every view is linkable: search filters live in the address (`trials.html?tier=none&status=Completed&from=2018&r=ANZCTR`),
as do single records (`?trial=ACTRN…`) and sponsor cards (`sponsors.html?sponsor=…`). All data is downloadable as CSV and JSON
from `docs/data/`, described in `docs/data/manifest.json` and `docs/data/data_dictionary.csv`.

## Moderating submissions

Submissions arrive as GitHub issues (from the form on `preprints.html`, or the issue form in
`.github/ISSUE_TEMPLATE/submission.yml`). After reviewing one against the checklist on that page:

```bash
python3 scripts/accept_submission.py 12 --close           # list issue #12, comment, close
python3 scripts/accept_submission.py 12 --decline "reason" # close without listing
git add docs/data/submissions.json && git commit -m "List submission #12" && git push
```

## The rule

The threshold is the one the funders signed, not ours.

1. **Due:** the registry marks the trial completed (stopped-early trials are reported separately), and its
   primary completion date is more than 12 months before the snapshot.
2. **Results in a registry:** the registry record carries results (summary results, results article,
   plain-language summary and similar, but not a protocol or analysis plan). Or the trial is also
   registered on ClinicalTrials.gov, names that NCT number, and results are posted there.
3. **Paper only:** no registry results, but a publication exists. That means a paper the registry linked,
   a citation in the registry's free-text publication field, or an article our search found carrying the
   trial's registration number, published no earlier than the trial's end and not a review or protocol.
4. **Nothing found:** none of the above.

Every judgement call is made in the trial's favour, so "nothing found" is a floor.

These definitions, the outcomes and the validation protocol are fixed for future weekly snapshots in
[`ANALYSIS_PLAN.md`](ANALYSIS_PLAN.md). Any change gets a new version and is applied to past snapshots too.

## How the literature search works

`scripts/link_literature.py` looks for each trial's registration number in four places:

1. PubMed's secondary-ID field: every record tagged with an ANZCTR or ISRCTN number.
2. Europe PMC: every article mentioning the ID prefix, with IDs read from its title and abstract.
3. PubMed Central full text (NCBI): an exact-ID search for every due trial still without evidence.
   Registration numbers usually sit in a paper's methods section, where abstract searches can't see them.
   Trials are searched again after 90 days.
4. PubMed publication types for full-text hits, so that reviews (including Cochrane reviews, whose titles
   look like trials') aren't counted as results.

`scripts/link_ctgov.py` checks the ClinicalTrials.gov v2 API for every NCT number a registry record names.

## What it can't do

- **"Nothing found" does not mean "hidden".** A paper that never prints the trial's registration number
  is invisible to this method. The claim is precisely: no results in a registry, and no article
  linked to the trial through its ID. The validation section of the Method page estimates how often a
  paper exists anyway.
- **It is generous on purpose.** Any registry-linked paper counts, even though some are protocols. A
  full-text match counts even if the article only cites the trial.
- **Dates are self-reported**, and completed trials with no date are left out (and counted).
- **ISRCTN computes its status.** A trial shows as completed once its planned end date passes, unless the
  trialist updates it.
- **Other registrations** are seen only when the record names an NCT number. Results on the EU register or
  a national registry are not checked.
- **It measures practice against the WHO standard, not law-breaking.** Duties differ by country and
  trial type.
- **Sponsor names are merged by rule.** Individual investigators are never named.

## Reproduce it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/download_anzctr.py            # whole ANZCTR registry (Excel export, ~95 MB)
.venv/bin/python scripts/download_isrctn.py            # whole ISRCTN registry (public API, ~250 requests)
.venv/bin/python scripts/link_literature.py anzctr     # PubMed, Europe PMC, PMC full text (cached)
.venv/bin/python scripts/link_literature.py isrctn
.venv/bin/python scripts/link_ctgov.py                 # ClinicalTrials.gov results for dual-registered trials
.venv/bin/python scripts/build.py                      # writes docs/data/*
.venv/bin/python scripts/validate_sample.py search 100 # optional: draw the validation sample
python3 -m http.server -d docs                         # then open http://localhost:8000
```

Raw registry snapshots are not committed because of their size. `data/raw/manifest.json` and
`data/raw/isrctn/manifest.json` record each snapshot's date, size and SHA-256. The literature caches in
`data/literature/` are committed, so rebuilds are incremental.

Downloads are polite:
- ANZCTR has no API. The script requests its "Download ALL trials to Excel" export once, in a single
  session.
- ISRCTN asks automated users to use its API rather than scrape pages. The script does that,
  sequentially, at one request a second.
- NCBI requests stay under its three-a-second limit.

`.github/workflows/refresh.yml` reruns everything weekly and commits the result, so the tracker stays
a live monitor and its history is kept in git.

## Who else is working on this

| What exists | Coverage | Why it leaves the gap |
|---|---|---|
| FDAAA TrialsTracker | US FDA-regulated trials | US only. Reported about 78% compliance in April 2025 |
| EU Trials Tracker | EU Clinical Trials Register | EU only |
| ANZCTR's own reporting tools and auto-linking | ANZCTR | Help sponsors report. Not a public per-trial list of what's overdue |
| UK Health Research Authority | UK-approved research | Requires a final report. No public per-trial tracker found |
| Published studies (e.g. MJA 2023, J Clin Epidemiol 2025) | ANZCTR and ISRCTN samples | One-off snapshots, not live tools |
| Commercial disclosure vendors | Many registries | Private and paid, sold to the sponsors being measured |
| WHO ICTRP | Aggregates registries | A search portal, not a compliance tracker |

## Licence

Code: MIT (see `LICENSE`). Data: see `DATA_LICENSE.md`. Derived data in `docs/data/` and `data/`: CC BY 4.0, credit "Results Owed
(https://results-owed.pages.dev)". Registry text from ANZCTR and ISRCTN records stays under those registries'
own terms.

## Declarations

- **Pre-kickoff work:** on 10 Dec 2026 a feasibility dry run checked that the ANZCTR export and the
  ISRCTN API were reachable, and produced provisional counts. No code or data from it is used here.
  Everything in this repository was written and downloaded after kickoff (12 Dec 2026, 1 PM Eastern).
- **AI tools:** I chose the problem, directed the project and made the decisions; Claude Code
  (Anthropic's Claude) did much of the research, code and copy under that direction. Who did what is
  set out in [AI_USAGE.md](AI_USAGE.md).
- **Data:** ANZCTR and ISRCTN records, used for non-commercial research; literature metadata from NLM
  (PubMed, PMC) and Europe PMC; results status from ClinicalTrials.gov. This project is independent and
  not affiliated with any registry, the WHO, any funder or any sponsor.
