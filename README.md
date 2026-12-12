# Results Owed

**A public, trial-by-trial tracker of completed clinical trials that never disclosed their results, for two
major registries that had none: the Australian New Zealand Clinical Trials Registry (ANZCTR) and the
international ISRCTN registry.**

**Live site:** _add the GitHub Pages URL here_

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

<!-- FIGURES -->

## The site

| Page | What it does |
|---|---|
| **Overview** | Headline figures, the pledge, each signatory measured against it, the people affected, the trend since 2017, disease areas, sponsor types and phases |
| **Sponsors** | Every sponsor with 10+ trials due, sortable and filterable, defaulting to trials completed after the pledge. Each sponsor gets a report card |
| **Funders** | Every signatory of the 2017 statement named in the registries' funding fields, each measured only on trials ending after its own policy deadline, plus every other named funder |
| **Look up a trial** | Search all 35,000+ due trials by registration number, title, condition or sponsor. Each trial shows exactly what was checked and what was found |
| **Take action** | For participants (a message to send), sponsors (how to post results on each registry), funders and journalists |
| **Method** | The rule, the registries, the literature search, validation, limitations, who else does this, downloads, how to reproduce it |

Every view is linkable (`?r=ANZCTR`, `?trial=ACTRN…`, `?sponsor=…`). All data is downloadable as CSV and JSON
from `docs/data/`.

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

## How the literature search works

`scripts/link_literature.py` looks for each trial's registration number in four places:

1. PubMed's secondary-ID field: every record tagged with an ANZCTR or ISRCTN number.
2. Europe PMC abstracts: every article mentioning the ID prefix, with IDs read from the abstract.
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
.venv/bin/python scripts/validate_sample.py search 60  # optional: draw the validation sample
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

## Declarations

- **Pre-kickoff work:** on 10 Dec 2026 a feasibility dry run checked that the ANZCTR export and the
  ISRCTN API were reachable, and produced provisional counts. No code or data from it is used here.
  Everything in this repository was written and downloaded after kickoff (12 Dec 2026, 1 PM Eastern).
- **AI tools:** built with Claude Code (Anthropic's Claude), which did research, code and copy, with
  human direction and review.
- **Data:** ANZCTR and ISRCTN records, used for non-commercial research; literature metadata from NLM
  (PubMed, PMC) and Europe PMC; results status from ClinicalTrials.gov. This project is independent and
  not affiliated with any registry, the WHO, any funder or any sponsor.
