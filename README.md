# Results Owed

A public tracker of completed clinical trials in the **Australian New Zealand Clinical Trials Registry
(ANZCTR)** that have disclosed no results. It measures them against the 12-month deadline that the
world's largest medical research funders signed up to in 2017.

**Live site:** _add the GitHub Pages URL here_

## After the headlines

On **18 May 2017** the WHO announced that "about 50% of clinical trials go unreported". Funders including
the Gates Foundation, Wellcome, the UK MRC and the Indian Council of Medical Research signed a
[joint statement](https://www.who.int/news/item/18-05-2017-joint-statement-on-registration). They pledged
results disclosure within 12 months of primary completion, and public systems to monitor it. The
**Health Research Council of New Zealand**, whose trials are registered on ANZCTR, joined on
**27 July 2020**.

Then the story left the news. The US got the FDAAA TrialsTracker and the EU got the EU Trials Tracker.
ANZCTR, the registry for Australia and New Zealand, has no public tracker that we could find. This
project is that tracker.

## What it found (snapshot 12 Dec 2026, 29,155 registered trials)

| Completed trials whose primary completion was more than 12 months ago | 11,142 | |
|---|---:|---:|
| Results posted in the registry | 2,459 | 22.1% |
| No registry results, but a linked paper or citation exists | 4,181 | 37.5% |
| **No results found anywhere** | **4,502** | **40.4%** |

- **77.9% have no results in the registry**, which is the WHO statement's 12-month standard.
- **The pledge check:** of 95 HRC-funded trials completed *after* the Council signed, 32 (33.7%) posted
  results in the registry. The pledge covers all of them.
- Disclosure in the registry rose after ANZCTR added a structured results section (Oct 2018), peaked
  at about 36% for trials completed in 2021, and has slid back since.
- Commercial sponsors: 13.8% registry results, 63.3% nothing found. The single largest sponsor with
  nothing found is a phase-1 contract research organisation (152 of 153 trials). Early-phase trials have
  weaker reporting norms, so the site shows each sponsor's early-phase share alongside its figures.

## The rule

Taken from the WHO statement itself, so the threshold is the one funders signed rather than ours:

1. **Due:** status Completed (Stopped early is reported separately), and primary completion more than
   12 months before the snapshot. Primary completion = `ACTUAL LAST VISIT DATE` ("last visit of the
   last subject"), falling back to `ACTUAL END DATE`.
2. **Registry results:** any entry in the STUDY RESULTS sheet except Protocol or Statistical analysis plan.
3. **Paper only:** no registry results, but an EXTERNAL PUBLICATIONS match (ANZCTR's own Embase /
   Dimensions match on the trial ID), or a citation-like entry in the legacy free-text PUBLICATION field.
   Placeholders such as "nil", "none to date" and "not applicable" (1,141 of them) don't count.
4. **Nothing found:** none of the above.

Every judgement call is made in the trial's favour, so "nothing found" is a floor.

## What it can't do

- **"Nothing found" does not mean "hidden".** A paper that never prints its ACTRN can't be matched.
  The claim is that results were not disclosed in the registry or anywhere linked to it. **Next step:**
  link registry entries to PubMed by title and investigator, to separate "never published" from
  "published but not linked".
- **It's generous on purpose.** Any matched paper counts, though 1,777 of 12,548 auto-matched papers
  have "protocol" or "rationale and design" in the title.
- **Completion dates are self-reported.** 1,819 of 13,238 Completed trials have no completion date and
  are excluded from every figure, which is itself a data-quality finding.
- **It can't see *when* results were posted**, only whether they exist now.
- **Sponsor names are merged by rule** (case, punctuation, "The", company suffixes, plus a short alias
  list in `scripts/build.py`). Same-named organisations in different countries are kept apart.
  Individual investigators are never named or ranked.
- **One registry.** Reporting duties differ by jurisdiction, so this measures disclosure practice, not
  law-breaking.
- **Spot-checked, not audited:** five trials (three "nothing found", two "registry results") were checked
  by hand against their live registry pages, and all five matched.

## Who else is working on this

| What exists | Coverage | Why it leaves the gap |
|---|---|---|
| FDAAA TrialsTracker | US FDA-regulated trials | US only |
| EU Trials Tracker | EU Clinical Trials Register | EU only |
| *J Clin Epidemiol* 2025 study | ANZCTR + ISRCTN | One-off snapshot (about 10% of ANZCTR records had results), not a live tool |
| Commercial disclosure vendors | Many registries | Private and paid, sold to the sponsors being measured |
| WHO ICTRP | Aggregates registries | A search portal, not a compliance tracker |

## Rebuild it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/download_anzctr.py   # whole registry, ~95 MB zip, about 2 minutes
.venv/bin/python scripts/build.py             # writes docs/data/*
python3 -m http.server -d docs                # then open http://localhost:8000
```

The raw zip is not committed (it's 95 MB). `data/raw/manifest.json` records the snapshot's date, size
and sha256. ANZCTR has no API: the download script fills in the search form and requests its
"Download ALL trials to Excel" export, in a single sequential session.

## Declarations

- **Pre-kickoff work:** on 10 Dec 2026 a feasibility dry run checked that the ANZCTR export and the
  ISRCTN API were reachable, and produced provisional counts. No code or data from it is used here.
  Everything in this repository was written and downloaded after kickoff (12 Dec 2026, 1 PM Eastern).
- **AI tools:** built with Claude Code (Anthropic's Claude), which did research, code and copy, with
  human direction and review.
- **Data:** ANZCTR, used for non-commercial research. This project is not affiliated with ANZCTR, the
  WHO or any funder.
