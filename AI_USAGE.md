# Who did what

This project was built by one person with an AI assistant, Claude Code (Anthropic's Claude). I owned
the project: I chose the problem, steered every decision and am responsible for everything it publishes.
Claude did much of the hands-on building under my direction. This page sets that out plainly.

## What I did

- **Picked the problem.** Overdue clinical trial results on registries that nobody tracks in public,
  tied to the 2017 WHO pledge and to the hackathon's phrase, "After the headlines".
- **Set the scope and the rule.** Two registries (ANZCTR and ISRCTN), measured against the funders'
  own 12-month promise rather than a rule of our own.
- **Decided what the site is for.** Who it serves and what each page should do: trial search,
  "Check a list" for systematic reviewers, sponsor report cards and letters, funder scores, and a page
  where trial teams can deposit missing results.
- **Made the key judgement calls.** For example, I rejected AI review of community submissions and
  required that a person reviews every one before anything is listed.
- **Set the look.** The registry-style blue design, the logo and the simple slide style. I reviewed each
  version and sent it back until it was right.
- **Put it online.** I set up hosting on Cloudflare Pages at https://results-owed.pages.dev.
- **Chose the licence**, made the demo video and wrote the submission.

## What Claude did

- Wrote most of the code: the data pipeline, the literature search and the site's pages.
- Did much of the background research (existing trackers, the WHO statement, registry data access) and
  drafted the text on the site, in this README and on the slides.
- Judged the 200-trial validation sample. Its decisions are published in `data/validation/` so anyone
  can check them.
- Ran the tests and checks. Commits it helped write are marked `Co-Authored-By: Claude`.

## Why you can check the result

Every number on the site is rebuilt from public data by the code in this repository, and the method,
limits and validation are published. "Nothing found" is a floor, not proof that results were hidden.
