"""Shared pieces: the normalised trial table, name normalisation, tiering."""

import re
from collections import Counter

import pandas as pd

# Columns every registry adapter must return (one row per registered trial).
TRIAL_COLUMNS = [
    "registry",          # "ANZCTR" / "ISRCTN"
    "trial_id",          # display ID, e.g. ACTRN12612000966897
    "id_digits",         # the key used to match literature links
    "url",               # public registry page
    "title",
    "sponsor_raw",
    "sponsor_type",      # normalised: University / Hospital / Industry / ...
    "sponsor_country",
    "status",            # registry's own status text
    "due_status",        # "Completed" / "Stopped early" / None
    "phase",
    "study_type",        # Interventional / Observational / ...
    "pc",                # primary completion (Timestamp or NaT)
    "pc_source",
    "registered",        # registration date (Timestamp or NaT)
    "participants",      # final enrolment if reported, else target
    "participants_source",
    "conditions",        # list of condition categories
    "funders",           # list of raw funder names
    "registry_results",  # bool: results posted in the registry itself
    "linked_paper",      # bool: paper linked by the registry
    "legacy_citation",   # bool: citation in a free-text publication field
    "nct",               # list of ClinicalTrials.gov IDs the record gives
]

SUFFIXES = re.compile(
    r"\b(pty|ltd|limited|inc|incorporated|corporation|corp|co|llc|plc|gmbh|ag|sa|bv|nhs trust|nhs foundation trust)\b"
)

# Same organisation, different spellings. Keys are post-norm(); only merges
# where both strings unambiguously name one legal entity.
ALIASES = {
    "unsw sydney": "university of new south wales",
    "unsw": "university of new south wales",
    "university of new south wales sydney": "university of new south wales",
    "zenith technology corp": "zenith technology",
    "zenith technology corporation": "zenith technology",
    "anu": "australian national university",
    "university of sydney nsw": "university of sydney",
    "sydney university": "university of sydney",
    "uts": "university of technology sydney",
    "qut": "queensland university of technology",
    "aut university": "auckland university of technology",
    "university of western sydney": "western sydney university",  # renamed 2015
    "ucl": "university college london",
    "oxford university": "university of oxford",
    "the university of oxford": "university of oxford",
    "cambridge university": "university of cambridge",
    "kcl": "king s college london",
    "imperial college of science technology and medicine": "imperial college london",
    "lshtm": "london school of hygiene and tropical medicine",
}


# ISRCTN's 2004-07 imports from UK registers name the register batch rather
# than the sponsor ("Record Provided by the NHSTCT Register - 2006 Update -
# Department of Health"). Keep only the organisation.
IMPORT_PREFIX = re.compile(
    r"^(?:sponsor (?:not defined|to be confirmed)\s*-\s*)?(?:record (?:provided|supplied) by (?:the )?)?"
    r"(?:nhstct register\s*-\s*\d{4} update\s*-\s*|nhs r&d .*?register\s*-\s*)?", re.I)
IMPORT_HINT = re.compile(r"record (?:provided|supplied) by|nhstct register|programme register", re.I)


def norm(name) -> str:
    s = str(name or "")
    if IMPORT_HINT.search(s):
        s = IMPORT_PREFIX.sub("", s)
    s = s.lower().replace("&", " and ")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^the ", "", s)
    s = SUFFIXES.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return ALIASES.get(s, s)


def pct(a, b):
    return round(100 * a / b, 1) if b else None


TIERS = ["registry", "paper_only", "none"]


def tier_counts(df):
    c = Counter(df["tier"])
    n = len(df)
    out = {"due": n}
    for t in TIERS:
        out[t] = c[t]
        out["pct_" + t] = pct(c[t], n)
    return out


REVIEW_OR_PROTOCOL = re.compile(
    r"systematic review|meta-?analys|scoping review|umbrella review|protocol|"
    r"rationale and design|study design|design and methods|statistical analysis plan",
    re.I,
)
REVIEW_TYPES = {"Review", "Systematic Review", "Meta-Analysis", "review-article",
                "Systematic Review; Review", "Scoping Review"}


def is_results_candidate(title, pubtypes, year, pc_year):
    """Would this matched article plausibly report the trial's own results?

    Excludes reviews (which cite many trials), protocol/design papers, and
    anything published before the trial's primary completion year.
    """
    if REVIEW_OR_PROTOCOL.search(title or ""):
        return False
    types = {p.strip() for p in str(pubtypes or "").split(";") if p.strip()}
    if types & REVIEW_TYPES:
        return False
    try:
        if pc_year and year and int(str(year)[:4]) < int(pc_year):
            return False
    except ValueError:
        pass
    return True
