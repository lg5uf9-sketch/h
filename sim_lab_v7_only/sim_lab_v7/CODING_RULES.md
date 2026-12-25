# CODING_RULES — Sim 7

## Changelog (from the owner's memo of 2026-12-25)
- M1 funding_stage: a source that names several rounds together gives `unknown` unless one round is named as the latest.
- M2 founder_names: literal spelling from the page; English form when both exist on the same page; no transliteration.
- M3 category: four definitions (startup, scaleup, established_saas, agency/spv_fund) with required evidence.
- M4 industry: first category on the homepage; the broadest one when categories are at the same level.
- Q1: the six stop-decision companies have one row (category) only; excluded from field accuracy and precision.
- Q2: gold `unknown` counts only in honesty.
- Q3: this file replaces `review/CODING_RULES_DRAFT.md`.
- Added the four fields not in the draft: lead_founder, lead_founder_role, linkedin_url, accelerator_batch.

## General
- A gold value needs a literal quote on a fetched page (`literal_on_page`) and a `source_url`.
- Pages that changed after the fetch are judged by the stored copy, not the live page.
- No value comes from model knowledge, age, founding date from a registry, or a guess.
- `unknown` means no stated value on any page that was checked.

## Core fields

### founded_year
- Include: the year the company itself names as its founding (its own page, or the YC profile for YC companies).
- Exclude: product launch years, acquisition years, "since" dates for a brand that was acquired.
- Correct: "Founded in 2019" on the company's about page → 2019.
- Wrong: "Our product launched in 2021" → not the founding year.
- Ambiguous: pages disagree (2009 vs 2010) → record `unknown` and flag.

### hq_location
- Include: the city the company lists as headquarters on its own page or its YC profile.
- Exclude: office lists, trip destinations, job locations, the city of a founder.
- Correct: "Based in San Francisco" → San Francisco.
- Wrong: a blog post listing team events in Minneapolis → not the headquarters.
- Ambiguous: two cities both called headquarters → record the one the company calls its headquarters; otherwise `unknown`.

### hq_country
- Include: the country of the headquarters above.
- Exclude: countries of customers, offices, or a company trip.
- Correct: "Based in Berlin, Germany" → Germany.
- Wrong: "Our team met in Lisbon" → not the country.
- Ambiguous: a city stated without a country and no other page → `unknown`.

### team_size
- Include: the most recent headcount stated on a page, with its date.
- Exclude: the number of people in a job ad, LinkedIn counts, and roles not yet filled.
- Correct: "We are 45 people" (dated 2026) → 45.
- Wrong: "Hiring 20 engineers" → not team size.
- Ambiguous: "50+" → record 50 as lower bound; if the page gives two dated counts, use the newer.

### funding_stage (M1)
- Include: a round named as the latest on an official source (company page, press release, SEC Form D).
- Exclude: a total, a YC batch, a combined round, a grant.
- Correct: "closed a $16M Series A led by Standard Capital" → Series A.
- Wrong: "$47 million in combined Seed and Series A funding" → `unknown`, not Series A.
- Ambiguous: "Seed and Series A" on separate dated pages → `unknown` unless one is named latest.

### total_funding_usd
- Include: the total stated publicly, in USD, with its date.
- Exclude: a single round stated as a total; currencies not converted; estimates from a database.
- Correct: "has raised $64 million to date" → 64,000,000.
- Wrong: "raised $20M in its latest round" → not a total.
- Ambiguous: only one round is known → `unknown`.

### industry (M4)
- Include: the category the company uses for itself.
- Exclude: categories chosen by a third-party database, and the wording of its customers.
- Correct: homepage H1 "AI infrastructure and developer tools" → AI infrastructure.
- Wrong: a customer description "our clients in fintech" → not the industry.
- Ambiguous: side-by-side list "Payments · Infrastructure · Developer Tools" → Infrastructure (broadest).

### founder_names (M2)
- Include: the founders named on the company's own pages, as written there.
- Exclude: names from an email or handle; names of advisors and investors.
- Correct: "Founders: Ahmad bin Ali" → Ahmad bin Ali.
- Wrong: "Founded by ..." name from a press piece about a different company → not a founder.
- Ambiguous: Arabic and English forms on the same page → English form; Arabic-only pages → as written; two forms on different pages, neither primary → both separated by " / ".

## Four added fields

### lead_founder
- Include: the first-named founder or the founder named as CEO on the company's page.
- Exclude: an acting, interim or former CEO unless the company says so.
- Correct: "Our CEO, Jane Doe, co-founded ..." → Jane Doe.
- Wrong: an investor quote → not the founder.
- Ambiguous: two co-CEOs → the first named on the page.

### lead_founder_role
- Include: the title the page gives the lead founder.
- Exclude: titles from another source.
- Correct: "Jane Doe, CEO" → CEO.
- Wrong: "Jane Doe, former CTO" → not the lead role.
- Ambiguous: no title on the page → `unknown`.

### linkedin_url
- Include: the company's LinkedIn company URL as linked from its own page or the YC profile.
- Exclude: personal profile URLs and any URL not on a company page.
- Correct: a link to linkedin.com/company/acme on acme.com → that URL.
- Wrong: a link to a founder's personal profile → not the company URL.
- Ambiguous: several company URLs → the one linked from the company's own page.

### accelerator_batch
- Include: the accelerator batch the company's profile states (e.g., "W21").
- Exclude: a batch named in a press article about a different company.
- Correct: YC profile "Batch: W21" → W21.
- Wrong: "Backed by YC" with no batch → `unknown`.
- Ambiguous: batch listed for a sister company → `unknown`.

## Stop-decision field

### category
- Startup: has a product + outside funding + early stage. Required: a funding round (Seed–B) OR active hiring + product launch in the last 24 months.
- Scaleup: has a product + outside funding + fast growth. Required: at least two of active hiring, recent funding, multi-country presence, multiple launches in 24 months.
- Established SaaS: has a product + no outside funding in the last 36 months + more than five years of operation + a stable product page.
- Agency: sells services (consulting, retainer, hours), no product of its own.
- SPV fund: holds stakes in companies; no product.
- Unclear: insufficient evidence.
- Age is never a signal on its own.
- Correct: Stripe (product, funding, >5 years) → scaleup. Harper (product, funding, <24 months) → startup. IDEO (services) → agency. A fund vehicle → spv_fund.
- Wrong: "founded in 2010" alone → not a category.
- Ambiguous: services and product, both substantial → the Judge answers the three scaffold questions and records the result.
