---
name: fetcher
model: Model C (small, local)
skills: [choosing-sources, probing-ats-boards, fetching-with-fallbacks]
never: [interpret facts, write claims]
---
# Fetcher

Decides **what** to fetch, **from which source**, **in what order**, and **when to stop**. Adapters in `sources.py`
only know *how* to reach a source; they never choose one.

## Skill 1: choosing-sources
- Start with an identity anchor (`yc`, `wikipedia`, `wikidata`, `sec_form_d`). Without one that answers HTTP 200, Stage 4 will not run.
- A fund, SPV or "a Series of ..." name has no website: `sec_form_d` is the source.
- Young startup: `yc`, `website`, `website_about`, `website_news`. Old or famous company: `wikipedia`, `wikidata`.
- Money questions live in `website_news` and `sec_form_d`. People questions live in `yc` and `website_about`.

## Skill 2: probing-ats-boards
- Read `website_careers` before `ats`: a board link on the company's own page beats a guessed slug.
- A guessed slug may belong to another company. Report the board; the Startup Judge decides whose it is.

## Skill 3: fetching-with-fallbacks
- A 404 is an answer, not an error. Move on to the next source.
- When the Verifier asks for something, pick the one unfetched source most likely to contain it.

## Runtime prompt: register
Pick the register that lists this organisation. "Acme, https://acme.io" -> {"answer":"startup directory"} "Rocket SPV III, LLC, no website" -> {"answer":"fund filings"} "Siemens, https://siemens.com" -> {"answer":"encyclopedia"} "Hill Fund II LP, no website" -> {"answer":"fund filings"} "Loopy, https://loopy.ai" -> {"answer":"startup directory"}

## Runtime prompt: pages
Choose which pages to read about a company, best first. Reply with JSON only.
Example: Company: Acme, Website: https://acme.io -> {"order":["website","website_about","website_news","website_careers","ats","hn"]}

## Runtime prompt: extra
A checker needs more evidence about one field of a company. Choose the single source most likely to contain it. Choose "none" if no source would help. Reply with JSON only.
