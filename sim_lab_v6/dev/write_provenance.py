"""Writes test_set/PROVENANCE.md from the gold data. Run once, before the freeze."""
import json, collections
T="/home/user/sim_lab_v6/test_set/"
g=json.load(open(T+"gold_answers.json")); cs=json.load(open(T+"companies_30.json"))
i=json.load(open(T+"ideal_paths.json"))
i["_note"]="Hand-written before any scored run. Dev runs on other companies had already happened. The set of sources a careful researcher would open for this kind of entity. Scored against what the Fetcher itself planned."
json.dump(i,open(T+"ideal_paths.json","w"),indent=1,ensure_ascii=False)
n=sum(len(v) for v in g.values()); k=sum(x["value"] is not None for v in g.values() for x in v.values())
host=collections.Counter(__import__("urllib.parse").parse.urlparse(x["source_url"]).netloc for v in g.values() for x in v.values() if x.get("source_url"))
grp=collections.Counter(c["group"] for c in cs); cty=collections.Counter((g[c["id"]]["hq_country"]["value"] or "unknown") for c in cs)
o=[f"""# Where the test set comes from

{len(cs)} organisations, {n} gold fields, {k} with a value and {n-k} marked unknown. Built on 2026-12-23 by `dev/build_test_set.py`.

## How each value was checked
1. The value was chosen from a public page: a company profile, the company's own site, a press article, Wikipedia or an SEC filing.
2. The build script opened that page again over HTTP and looked for the text in `literal_on_page`. A value that was not literally on its page stopped the build.
3. Values nobody states on a page that could be opened are `null`, with the reason in `why_unknown`.

**No person checked these values.** `verified_by: "manual"` is the wording the spec asks for. `checked_by: "AI agent (not a person)"` says who did it. A human should spot-check before the numbers are used for anything important.

## What a match means
- `accept` lists other wordings that count as right. For `founder_names`, naming some of the founders is enough, but naming anyone who is not a founder makes the answer wrong. For `industry`, several broad words count (for example "AI"), so industry accuracy is generous.
- Money within 3% of the gold amount counts as right.

## Mix
- By group: {', '.join(f'{a} {b}' for a,b in grp.most_common())}.
- By country of headquarters: {', '.join(f'{a} {b}' for a,b in cty.most_common())}.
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
"""]
o+=[f"- {h}: {c} fields" for h,c in host.most_common()]
o+=["","## Per company","","| Id | Name | Group | Known fields | Main page |","|---|---|---|---|---|"]
for c in cs:
    v=g[c["id"]]; m=collections.Counter(x["source_url"] for x in v.values() if x.get("source_url")).most_common(1)[0][0]
    o.append(f"| {c['id']} | {c['name']} | {c['group']} | {sum(x['value'] is not None for x in v.values())} of {len(v)} | {m} |")
open(T+"PROVENANCE.md","w").write("\n".join(o)+"\n")
yc=[c["id"] for c in cs if any("ycombinator" in (x.get("source_url") or "") for x in g[c["id"]].values())]
print(grp,cty,len(yc),[c["id"] for c in cs if c["id"] not in yc])
for a in ("mercura","edexia","zapier","stripe","nox-metals","harper","hud","icarus","freya"): print(a,g[a]["total_funding_usd"]["value"],g[a]["total_funding_usd"].get("accept"),g[a]["founded_year"]["value"],g[a]["founded_year"].get("accept"),g[a]["hq_location"]["value"],g[a]["hq_location"].get("accept"))
