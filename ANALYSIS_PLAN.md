# Analysis plan for weekly snapshots

Version 1.0, fixed 12 December 2026, before any snapshot after the first
(12 December 2026) was taken. The code in `scripts/` at the commit that adds
this file is the reference implementation. Any change to a definition below
gets a new version number, a dated entry in the change log at the end, and a
note on the method page. Past snapshots are then re-run under the new rule
too, so that the series stays comparable.

## 1. Question

Of clinical trials registered on ANZCTR and ISRCTN that finished more than a
year ago, how many have no results public anywhere we can check, and is that
share falling?

## 2. Data

- **ANZCTR:** the full public Excel export, one file per snapshot.
- **ISRCTN:** every record from the public API (`/api/query/format/default`),
  harvested page by page. The site's HTML pages are never scraped.
- **ClinicalTrials.gov:** the v2 API, for trials whose ANZCTR or ISRCTN
  record names an NCT number.
- **Literature:** PubMed, Europe PMC and PubMed Central full text, searched
  for each trial's registration ID (section 5).

Each snapshot's raw files are hashed (SHA-256), and the hash is published in
`docs/data/summary.json`.

## 3. Which trials are due

A trial is **due** on a snapshot date if both hold:

1. it is *Completed* or *Stopped early*. On ANZCTR this is the recruitment
   status. On ISRCTN a trial is Completed when its overall end date has
   passed and the record carries no status override, and Stopped early when
   the override is "Stopped". Stopped-early trials are always reported
   separately and never pooled into the headline figure.
2. its primary completion date (ISRCTN: overall end date) is at least 12
   months before the snapshot date. This is the expectation in the WHO joint
   statement on public disclosure of results from clinical trials (18 May 2017).

Trials with no completion date are counted in the data-quality tables, not
in the denominator.

## 4. Tiers

Each due trial is put in exactly one tier, checked in this order:

| Tier | Rule |
|---|---|
| `registry` | Results are posted in the registry record. Results posted on ClinicalTrials.gov also count here, but only for a trial whose ANZCTR or ISRCTN record names that NCT number. |
| `paper_only` | No registry results, but at least one of: a publication linked from the registry record; a free-text citation in the record that is not a protocol line; or a literature match that passes the rule in section 5. |
| `none` | Neither of the above. |

Every judgement call is made in the trial's favour, so `none` is a floor on
non-disclosure, not an estimate of it.

## 5. Literature matches

An article is matched to a trial when its PubMed secondary-ID field, its
Europe PMC title or abstract, or its PubMed Central full text contains the trial's
registration number (digits matched exactly). An article counts as a
**result** only if all of these hold:

- its title does not mark it as a review, meta-analysis, protocol, design
  paper or statistical analysis plan (the `REVIEW_OR_PROTOCOL` regex in
  `scripts/common.py`);
- its PubMed publication types include no review type. Articles from a
  journal whose name contains "Cochrane" are treated as reviews;
- it was published in or after the trial's primary completion year.

Full-text searches are repeated for a trial at most every 90 days.

## 6. Sponsors

- Sponsor names are normalised by `norm()` in `scripts/common.py`: lower
  case; brackets, punctuation and legal suffixes removed; the alias table
  applied; legacy ISRCTN import prefixes stripped.
- The sponsor key is registry + normalised name + country, so sponsors are
  never merged across registries or countries. Individuals named as sponsors
  are not ranked.
- A funder counts as a joint-statement signatory from the date it signed;
  its policy deadline is 12 months after that date.

## 7. Outcomes

**Primary.** The share of due *Completed* trials in tier `none`, reported
for each registry separately, in every snapshot.

**Secondary.**

1. The primary outcome restricted to trials with primary completion on or
   after 1 January 2018 (`RECENT_FROM`, the first full year after the joint
   statement).
2. The share in tier `registry`.
3. Volunteers enrolled in `none` trials: interventional trials only, using
   actual enrolment where given and the target otherwise. Trials listing more
   than 5,000 participants are left out of the sum (`MAX_PARTICIPANTS`).
4. The share in tier `none` for stopped-early trials.
5. The share in tier `none` for each sponsor, among sponsors with at least
   10 due trials.
6. Week-on-week change: trials that moved out of `none`, and through which
   tier and evidence source they moved.

**Trend test.** After 26 weekly snapshots, the primary outcome for each
registry is regressed on snapshot week (ordinary least squares), and the
slope is reported with a 95% confidence interval. No other trend tests will
be run, and none will be reported as confirmatory.

## 8. Validation

Each snapshot that changes a rule, and at least every 13 weeks otherwise,
gets a fresh validation run:

1. Draw a random sample of `none` Completed trials for each registry with
   `scripts/validate_sample.py search N` (seed `20261212`; N = 100 from
   version 1.0).
2. Search PubMed by title words and the trial's completion year. ANZCTR
   searches are restricted to authors with an Australian or New Zealand
   affiliation.
3. For every candidate article, a reviewer reads the title and, where it
   could be the same trial, the abstract and the author affiliations, then
   records `yes` (same trial) or `no` with a reason in `data/validation/*_review.csv`.
4. Report the share of sampled trials with a matching article, with a Wilson
   95% interval. That share is the estimated rate at which `none` misses a
   publication.

The first validation runs were carried out by an AI reviewer, and this is
disclosed on the method page. Two independent human reviewers, with
disagreements settled by a third, are the standard for any run cited in a
publication.

## 9. What would change the headline

- If the validated miss rate for a registry is above 15%, the headline for
  that registry is reported alongside a miss-adjusted figure,
  `none × (1 − miss rate)`.
- If a registry changes its export format or its status vocabulary, the
  affected snapshots are flagged and the series is broken at that point, not
  bridged.

## Change log

| Version | Date | Change |
|---|---|---|
| 1.0 | 12 Dec 2026 | First version. |
