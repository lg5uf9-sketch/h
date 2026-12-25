# AI review of review_sheet.csv (waived human review, 2026-12-25)

Method: each row's `source_url` was fetched live and `literal_on_page` was searched in the page text (HTML entities unescaped).

- 162 rows, 54 distinct URLs.
- 155 rows: quote found on the page.
- 2 rows: quote not matched by the substring test, but the text is on the page once markup and a non-breaking hyphen are handled:
  - zapier / funding_stage: "$1.2 million seed round" (Wikipedia; gold "Seed" follows from it).
  - 37signals / founded_year: "co‑founded in 1999" (Wikipedia; the page's categories also say "established in 1999").
- 2 rows: `category` is a judgment, not a quote (pentagram: "design firm" → agency; stripe: "largest privately owned financial technology company" → scaleup). These rows need a human decision under CODING_RULES.
- 3 rows: source page did not load (granada-anthropic-spv, dv-anthropic-spv-1, anthropic-spv category). Those are stop-decision rows and cannot be checked by this method.

Not done: the human judgment that the review requires. The waiver is the owner's and is recorded in the report.
