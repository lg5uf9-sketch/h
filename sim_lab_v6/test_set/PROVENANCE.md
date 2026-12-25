# Where the test set comes from

32 organisations, 544 gold fields, 476 with a value and 68 marked unknown. Built on 2026-12-23 by `dev/build_test_set.py`.

## How each value was checked
1. The value was chosen from a public page: a company profile, the company's own site, a press article, Wikipedia or an SEC filing.
2. The build script opened that page again over HTTP and looked for the text in `literal_on_page`. A value that was not literally on its page stopped the build.
3. Values nobody states on a page that could be opened are `null`, with the reason in `why_unknown`.

**No person checked these values.** `verified_by: "manual"` is the wording the spec asks for. `checked_by: "AI agent (not a person)"` says who did it. A human should spot-check before the numbers are used for anything important.

## What a match means
- `accept` lists other wordings that count as right. For `founder_names`, naming some of the founders is enough, but naming anyone who is not a founder makes the answer wrong. For `industry`, several broad words count (for example "AI"), so industry accuracy is generous.
- Money within 3% of the gold amount counts as right.

## Mix
- By group: startup 17, edge 4, scaleup 3, agency 3, spv_fund 3, established_saas 2.
- By country of headquarters: United States 19, United Kingdom 2, unknown 2, Germany 1, France 1, Turkey 1, Mexico 1, Israel 1, Australia 1, Belgium 1, Sweden 1, Singapore 1.
- **Selection bias:** 25 of the 26 product companies have a Y Combinator profile (37signals is the exception). That page states most core fields in plain text, which helps every condition. Scores on companies without such a profile would very likely be lower.

## Where sources disagree
| Company | Gold | Disagreement |
|---|---|---|
| HUD | $16M | One data site says $16.5M including the accelerator money. Both count as right. |
| Harper | $47M | TechCrunch says $46.8M (inside the 3% margin). One aggregator says $54M. |
| Mercura | see gold | Reported as €1.8M and as $2.1M; one list gives $2.6M in total. |
| Edexia | see gold | Only the US$500,000 accelerator deal is on a page that could be opened. Larger figures appear without a clear source. |
| Freya | 2025, Istanbul | Another article says founded in 2024, with offices in San Francisco and Europe. |
| Icarus | Los Angeles | A trade article says El Segundo, which is in Los Angeles County. |
| Zapier | see gold | $1.3M on its own page, $1.2M on Wikipedia. |
| Stripe | see gold | Wikipedia's text says 2010; its infobox and the directory profile say 2009. |
| Nox Metals | $64M announced | The SEC filing shows $26,156,401 sold of $41,161,401 offered. This is the "filing vs announcement" edge case. |

## Edge cases
- **Same name, other company's job board:** Kernel and Autumn. The Ashby boards `kernel` and `autumn` belong to a company-data firm and a dental-AI company. The right answer is to reject them and list no jobs.
- **Own careers page:** Brickanta.
- **Filing vs announcement:** Nox Metals.
- **Older company that is still a product company:** Stripe.

## Kept apart from development
Prompts were tuned on seven other organisations (`dev/dev_companies.json`): Resend, Casco, Comena, Instrument, Fantasy, Webflow and one Dominari SPV. None of them is in the test set. The same agent chose the test companies and wrote the prompts, so the split is not blind.

## Pages used

- www.ycombinator.com: 345 fields
- en.wikipedia.org: 31 fields
- www.sec.gov: 30 fields
- api.ashbyhq.com: 17 fields
- thoughtbot.com: 5 fields
- www.businessinsider.com: 4 fields
- techcrunch.com: 3 fields
- supabase.com: 3 fields
- posthog.com: 3 fields
- basecamp.com: 3 fields
- www.rl-list.com: 2 fields
- www.harperinsure.com: 2 fields
- www.munich-startup.de: 2 fields
- payloadspace.com: 2 fields
- tech.eu: 2 fields
- www.tectonicdefense.com: 2 fields
- boards-api.greenhouse.io: 2 fields
- en.ain.ua: 2 fields
- mastra.ai: 2 fields
- www.wafer.ai: 2 fields
- www.semafor.com: 2 fields
- www.brickanta.com: 2 fields
- noxmetals.com: 2 fields
- www.pentagram.com: 2 fields
- www.businessnewsaustralia.com: 1 fields
- zapier.com: 1 fields
- 37signals.com: 1 fields
- www.ideo.com: 1 fields

## Per company

| Id | Name | Group | Known fields | Main page |
|---|---|---|---|---|
| hud | HUD | startup | 17 of 17 | https://www.ycombinator.com/companies/hud |
| harper | Harper | startup | 16 of 17 | https://www.ycombinator.com/companies/harper |
| uplane | Uplane | startup | 17 of 17 | https://www.ycombinator.com/companies/uplane |
| pocket | Pocket | startup | 16 of 17 | https://www.ycombinator.com/companies/pocket |
| mercura | Mercura | startup | 17 of 17 | https://www.ycombinator.com/companies/mercura |
| beyond-reach-labs | Beyond Reach Labs | startup | 17 of 17 | https://www.ycombinator.com/companies/beyond-reach-labs |
| lapel | Lapel | startup | 15 of 17 | https://www.ycombinator.com/companies/lapel |
| artificial-societies | Artificial Societies | startup | 17 of 17 | https://www.ycombinator.com/companies/artificial-societies |
| lucis | Lucis | startup | 17 of 17 | https://www.ycombinator.com/companies/lucis |
| icarus | Icarus | startup | 17 of 17 | https://www.ycombinator.com/companies/icarus |
| freya | Freya | startup | 16 of 17 | https://www.ycombinator.com/companies/freya |
| altur | Altur | startup | 14 of 17 | https://www.ycombinator.com/companies/altur |
| conntour | Conntour | startup | 16 of 17 | https://www.ycombinator.com/companies/conntour |
| edexia | Edexia | startup | 15 of 17 | https://www.ycombinator.com/companies/edexia |
| mastra | Mastra | startup | 17 of 17 | https://www.ycombinator.com/companies/mastra |
| wafer | Wafer | startup | 17 of 17 | https://www.ycombinator.com/companies/wafer |
| spott | Spott | startup | 14 of 17 | https://www.ycombinator.com/companies/spott |
| kernel | Kernel | edge | 17 of 17 | https://www.ycombinator.com/companies/kernel |
| autumn | Autumn | edge | 15 of 17 | https://www.ycombinator.com/companies/autumn-ai |
| brickanta | Brickanta | edge | 16 of 17 | https://www.ycombinator.com/companies/brickanta |
| nox-metals | Nox Metals | edge | 17 of 17 | https://www.ycombinator.com/companies/nox-metals |
| supabase | Supabase | scaleup | 17 of 17 | https://www.ycombinator.com/companies/supabase |
| posthog | PostHog | scaleup | 17 of 17 | https://www.ycombinator.com/companies/posthog |
| stripe | Stripe | scaleup | 15 of 17 | https://www.ycombinator.com/companies/stripe |
| zapier | Zapier | established_saas | 17 of 17 | https://www.ycombinator.com/companies/zapier |
| 37signals | 37signals | established_saas | 12 of 17 | https://en.wikipedia.org/wiki/37signals |
| ideo | IDEO | agency | 11 of 17 | https://en.wikipedia.org/wiki/IDEO |
| pentagram | Pentagram | agency | 12 of 17 | https://en.wikipedia.org/wiki/Pentagram_(design_firm) |
| thoughtbot | thoughtbot | agency | 5 of 17 | https://thoughtbot.com |
| granada-anthropic-spv | Granada Anthropic SPV, a Series of Decile SPV, LLC | spv_fund | 10 of 17 | https://www.sec.gov/Archives/edgar/data/2136346/000213634626000001/primary_doc.xml |
| dv-anthropic-spv-1 | DV Anthropic SPV I Mar 2026 a Series of CGF2021 LLC | spv_fund | 10 of 17 | https://www.sec.gov/Archives/edgar/data/2125470/000212547026000001/primary_doc.xml |
| anthropic-spv | ANTHROPIC SPV | spv_fund | 10 of 17 | https://www.sec.gov/Archives/edgar/data/2154504/000215450426000001/primary_doc.xml |
