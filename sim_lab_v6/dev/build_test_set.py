"""Builds test_set/ once, before any scored run. Values were chosen by reading the pages; this script re-opens every source_url and refuses a
value whose literal text (`needle`) is not on the page. It never looks at pipeline output. After tag sim6-test-set-v1 it must not be run again."""
import html, json, re, sys, time
from collections import defaultdict
import httpx
from .. import clean
from ..config import ROOT, USER_AGENT
H = httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=40)
DAY = "2026-12-23"
YC, ASH, GH = "https://www.ycombinator.com/companies/", "https://api.ashbyhq.com/posting-api/job-board/", "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"
WIKI = "https://en.wikipedia.org/wiki/"
FIELDS = ["name", "domain", "category", "accelerator_batch", "founded_year", "hq_location", "hq_country", "team_size", "industry", "funding_stage", "total_funding_usd", "founder_names", "lead_founder", "lead_founder_role", "linkedin_url", "ats_board", "description_term"]
NONE = lambda why: {"value": None, "why": why}
V = lambda value, url, needle=None, accept=(), note=None: {"value": value, "source_url": url, "needle": needle or str(value), "accept": list(accept), **({"note": note} if note else {})}
NR = NONE("no round or total was found on a company page, press article or SEC filing")
C = []
def yc(id, name, url, slug, kind, industry, term, stage=None, total=None, ats=None, country_acc=(), hq_acc=(), team_acc=(), year_acc=(), edge=None, note=None, category="startup"):
    C.append(dict(id=id, name=name, url=url, slug=slug, kind=kind, industry=industry, term=term, stage=stage, total=total, ats=ats, hq_acc=hq_acc, team_acc=team_acc, year_acc=year_acc, edge=edge, note=note, category=category))

# id, name, url, YC slug, group, (industry literal on the YC page, accepted wordings), (description literal, accepted wordings), stage, total, board
yc("hud", "HUD", "https://www.hud.ai", "hud", "startup", ("Reinforcement Learning", ["reinforcement", "AI", "RL ", "Engineering", "data"]), ("RL environments", ["environment", "RL"]),
   V("Series A", "https://www.rl-list.com/vendors/hud", "$16M Series A led by Standard Capital"), V("$16M", "https://www.rl-list.com/vendors/hud", "$16M", ["16.5"]), ("ashby", "hud", "https://www.hud.ai/"))
yc("harper", "Harper", "https://www.harperinsure.com", "harper", "startup", ("Insurance", ["insur"]), ("insurance brokerage", ["insurance"]),
   V("Series A", "https://www.harperinsure.com/news/series-a-announcement", "$47 million in combined Seed and Series A funding"), V("$47 million", "https://www.harperinsure.com/news/series-a-announcement", "$47 million", ["46.8"], "TechCrunch says $46.8 million"), ("ashby", "harperinsure", "Harper is an AI-native commercial insurance brokerage"))
yc("uplane", "Uplane", "https://uplane.com", "uplane", "startup", ("Marketing", ["market", "advert"]), ("marketing", ["market", "ad"]),
   V("Seed", "https://www.businessinsider.com/pitch-deck-uplane-raised-funding-to-replace-marketing-agencies-ai-2026-4", "$4.5 million in seed funding", ["seed"]), V("$4.5 million", "https://www.businessinsider.com/pitch-deck-uplane-raised-funding-to-replace-marketing-agencies-ai-2026-4", "$4.5 million", ["4.5"]), ("ashby", "uplane", "ABOUT UPLANE"))
yc("pocket", "Pocket", "https://heypocket.com", "pocket", "startup", ("Consumer", ["consumer", "hardware", "note", "AI"]), ("Notes", ["note", "record", "transcri"]),
   NONE("the TechCrunch article gives the amount and investors but no round name"), V("$11 million", "https://techcrunch.com/2026/06/29/pocket-raises-11m-in-bet-on-rising-demand-for-ai-note-taking-devices/", "$11 million in funding", ["11"]), ("ashby", "pocket", "About Pocket"))
yc("mercura", "Mercura", "https://www.mercura.ai", "mercura", "startup", ("distributors", ["distribut", "manufactur", "sales", "industr", "construction"]), ("quote", ["quot", "order"]),
   V("Seed", "https://www.munich-startup.de/en/news/mercura-secures-e1-8-million", "seed funding round", ["seed"]), V("2.1 million dollars", "https://www.munich-startup.de/en/news/mercura-secures-e1-8-million", "2.1 million dollars", ["2.1", "1.8", "2.6"], "EUR 1.8 million in the same sentence"), ("ashby", "mercura", "Mercura (YC W25)"),
   hq_acc=["Munich", "Germany"], note="The YC page gives only the country. munich-startup.de says Munich-based.")
yc("beyond-reach-labs", "Beyond Reach Labs", "https://www.beyondreachlabs.com", "beyond-reach-labs", "startup", ("Space", ["space", "aerospace", "solar"]), ("solar arrays", ["solar"]),
   V("Seed", "https://payloadspace.com/beyond-reach-labs-raises-10m-seed-moves-to-nyc/", "$10M seed round", ["seed"]), V("$10M", "https://payloadspace.com/beyond-reach-labs-raises-10m-seed-moves-to-nyc/", "$10M", ["10"]), ("ashby", "beyondreachlabs", "At Beyond Reach Labs"), hq_acc=["New York", "Brooklyn", "NYC"])
yc("lapel", "Lapel", "https://lapel.com", "lapel", "startup", ("Customer Success", ["customer", "support", "sales", "AI"]), ("customer interaction", ["customer"]), None, None, ("ashby", "lapel", "At Lapel"))
yc("artificial-societies", "Artificial Societies", "https://societies.ai", "artificial-societies", "startup", ("Market Research", ["market research", "AI", "research", "simulat"]), ("societies", ["societ", "simulat", "audience"]),
   V("Seed", "https://www.businessinsider.com/artificial-societies-seed-funding-pitch-deck-y-combinator-2025-8", "$5.35 million in seed funding", ["seed"]), V("$5.35 million", "https://www.businessinsider.com/artificial-societies-seed-funding-pitch-deck-y-combinator-2025-8", "$5.35 million", ["5.35"]), ("ashby", "artificial-societies", "Artificial Societies helps organisations"))
yc("lucis", "Lucis", "https://www.lucis.life", "lucis", "startup", ("Healthcare", ["health"]), ("Europe", ["health", "prevent"]),
   V("Series A", "https://tech.eu/2026/05/26/lucis-raises-20m-series-a-to-expand-ai-driven-preventive-healthcare-platform/", "$20 million Series A"), V("$28 million", "https://tech.eu/2026/05/26/lucis-raises-20m-series-a-to-expand-ai-driven-preventive-healthcare-platform/", "bringing total funding to $28 million", ["28"]), ("ashby", "lucis", "At Lucis"))
yc("icarus", "Icarus", "https://www.icarus.one", "icarus", "startup", ("Defense", ["defen", "aero", "drone"]), ("Stratospheric", ["stratospher", "solar", "aircraft", "bird"]),
   V("Seed", "https://www.tectonicdefense.com/icarus-raises-25m-to-build-the-modern-day-u-2-spy-plane/", "seed round (led by Initialized Capital)", ["seed"]), V("$25M", "https://www.tectonicdefense.com/icarus-raises-25m-to-build-the-modern-day-u-2-spy-plane/", "$25M", ["25"]), ("greenhouse", "icarus", "Why the Stratosphere?"), hq_acc=["Los Angeles", "El Segundo"])
yc("freya", "Freya", "https://freyavoice.ai", "freya", "startup", ("Voice AI", ["voice", "AI", "fintech"]), ("Voice AI", ["voice"]),
   V("Seed", "https://en.ain.ua/2025/11/05/freya-raises-35m/", "$3.5 million seed round", ["seed"]), V("$3.5 million", "https://en.ain.ua/2025/11/05/freya-raises-35m/", "$3.5 million", ["3.5"]), None, hq_acc=["Istanbul", "San Francisco"], year_acc=["2024"], note="ain.ua says founded in 2024")
yc("altur", "Altur", "https://altur.io", "altur", "startup", ("Debt Collection", ["debt", "collection", "fintech", "voice", "AI"]), ("Debt Collection", ["debt", "collection"]), None, None, None)
yc("conntour", "Conntour", "https://www.conntour.com", "conntour", "startup", ("Defense", ["defen", "security", "surveillance", "vision", "video"]), ("video", ["video"]),
   V("Seed", "https://techcrunch.com/2026/03/26/conntour-raises-7m-from-general-catalyst-yc-to-build-an-ai-search-engine-for-security-video-systems/", "$7 million seed round", ["seed"]), V("$7 million", "https://techcrunch.com/2026/03/26/conntour-raises-7m-from-general-catalyst-yc-to-build-an-ai-search-engine-for-security-video-systems/", "$7 million", ["7"]), None, hq_acc=["Tel Aviv", "Miami"])
yc("edexia", "Edexia", "https://www.edexia.com", "edexia", "startup", ("Education", ["educat", "teach", "learning"]), ("Grading", ["grad", "teach", "essay"]),
   NONE("only the accelerator deal is reported; no named round on a source that was opened"), V("US$500,000", "https://www.businessnewsaustralia.com/articles/brisbane-ai-edtech-edexia-accepted-into-y-combinator-for-2025.html", "US$500,000", ["500,?000", "500 ?K"]), None)
yc("mastra", "Mastra", "https://mastra.ai", "mastra", "startup", ("Developer Tools", ["develop", "AI", "agent", "framework"]), ("framework", ["agent", "framework"]),
   V("Series A", "https://mastra.ai/blog/series-a", "$22M Series A"), V("$35M", "https://mastra.ai/blog/series-a", "total funding to $35M", ["35"]), ("ashby", "mastra", "Founding Security Engineer"))
yc("wafer", "Wafer", "https://www.wafer.ai", "wafer", "startup", ("AI", ["AI", "inference", "infrastructure"]), ("AI fast", ["AI", "inference"]),
   V("Series A", "https://www.wafer.ai/ai-info", "$40 million co-led by Marathon and Chemistry"), V("$40 million", "https://www.wafer.ai/ai-info", "$40 million", ["40", "44"], "latest round; $4 million seed is listed separately and no total is stated"), ("ashby", "wafer", "At Wafer"))
yc("spott", "Spott", "https://spott.io", "spott", "startup", ("Recruiting", ["recruit", "HR", "talent"]), ("recruiting firms", ["recruit", "ATS"]), None, None, None)
yc("kernel", "Kernel", "https://www.kernel.sh", "kernel", "edge", ("Developer Tools", ["develop", "infra", "browser", "AI", "cloud"]), ("infra for AI agents", ["agent", "browser"]),
   V("Series B", "https://www.semafor.com/article/11/30/2026/ai-browser-startup-kernel-raises-60m", "$60 million in Series B funding"), V("$60 million", "https://www.semafor.com/article/11/30/2026/ai-browser-startup-kernel-raises-60m", "$60 million", ["60", "82"], "latest round; $22 million seed + Series A came before; no total is stated"),
   ("collision", "kernel", "which company is this?"), edge="ats_slug_collision", note="Ashby slug `kernel` belongs to a different Kernel (company data for sales agents), not to the browser company.")
yc("autumn", "Autumn", "https://autumn.ai", "autumn-ai", "edge", ("people-intelligence", ["people", "intelligence", "data", "infra", "AI"]), ("people-intelligence", ["people", "research"]), None, None, ("collision", "autumn", "dentists"), edge="ats_slug_collision", note="Ashby slug `autumn` belongs to a dental-AI company.")
yc("brickanta", "Brickanta", "https://www.brickanta.com", "brickanta", "edge", ("Construction", ["construct", "build"]), ("Agentic AI", ["construct", "build", "agentic"]),
   V("Seed", "https://www.brickanta.com/blog-posts/brickanta-seed-announcement", "$8M Seed", ["seed"]), V("$8M", "https://www.brickanta.com/blog-posts/brickanta-seed-announcement", "$8M", ["8", "75 million SEK"]), None, edge="custom_careers_page", note="Jobs are on brickanta.com/careers, not on an ATS we can read.")
yc("nox-metals", "Nox Metals", "https://noxmetals.com", "nox-metals", "edge", ("Manufacturing", ["manufactur", "metal", "industr", "steel"]), ("Industrial Base", ["metal", "industrial"]),
   V("Series A", "https://noxmetals.com/blog/nox-metals-series-a", "$64 million Series A"), V("$64 million", "https://noxmetals.com/blog/nox-metals-series-a", "$64 million", ["64", "75.5"], "latest round announced by the company; seed was $11.5M"), ("ashby", "nox-metals", "About Nox Metals"), hq_acc=["Detroit", "Ferndale", "Livonia"],
   edge="sec_vs_announcement", note="Form D filed the same day (CIK 2168056) shows $26,156,401 sold of $41,161,401. That number is one offering, not the total raised, so it counts as wrong for total_funding_usd.")
yc("supabase", "Supabase", "https://supabase.com", "supabase", "scaleup", ("Developer Tools", ["develop", "database", "open source", "postgres"]), ("scale to millions", ["postgres", "database", "develop", "build"]),
   V("Series F", "https://supabase.com/blog/supabase-series-f", "$500M Series F"), V("$500M", "https://supabase.com/blog/supabase-series-f", "$500M", ["500"], "latest round; no total is stated"), ("ashby", "supabase", "Supabase is the Postgres development platform"), hq_acc=["Singapore", "San Francisco"], category="scaleup")
yc("posthog", "PostHog", "https://posthog.com", "posthog", "scaleup", ("Analytics", ["analytic", "develop", "open source"]), ("analyze", ["analy", "product", "develop"]),
   V("Series E", "https://posthog.com/blog/series-e", "Series E – $75M"), V("$75M", "https://posthog.com/blog/series-e", "$75M", ["75"], "latest round; no total is stated"), ("ashby", "posthog", "ABOUT POSTHOG"), category="scaleup")
yc("stripe", "Stripe", "https://stripe.com", "stripe", "scaleup", ("Fintech", ["fintech", "financ", "payment"]), ("Economic infrastructure", ["payment", "financ", "infrastructure"]), NONE("no page that was opened names the latest round as such"), NONE("no page that was opened states a total"), ("greenhouse", "stripe", "Stripe is a financial infrastructure platform"),
   hq_acc=["South San Francisco", "Dublin"], team_acc=["8,?500"], year_acc=["2010"], category="scaleup", note="The known old company in the set. Wikipedia prose says founded in 2010, its infobox and YC say 2009; both are accepted.")
yc("zapier", "Zapier", "https://zapier.com", "zapier", "established_saas", ("Automation", ["automat", "SaaS", "software", "productiv"]), ("automate your work", ["automat"]), V("Seed", WIKI + "Zapier", "$1.2 million seed round", ["seed"]), V("$1.3 million", "https://zapier.com/about", "raising $1.3 million", ["1.3", "1.2"]), ("ashby", "zapier", "AT ZAPIER"),
   team_acc=["730", "800"], category="established_saas")

# Founders the directory profile leaves out (it lists active founders only), with the page that names them.
MORE_FOUNDERS = {"zapier": ["Bryan Helmig", "Mike Knoop"], "lucis": ["Max G", "Maxime Berthelot"]}
EXTRA_URL = {"zapier": "https://zapier.com/about (names all three cofounders)", "lucis": "https://www.ycombinator.com/companies/lucis (\"We're Max B, Baptiste, and Max G - co-founders of Lucis\") and tech.eu"}


def simple(id_, name_, url, kind, cat, **f):
    C.append(dict(id=id_, name=name_, url=url, kind=kind, category=cat, fields=f))
W = WIKI + "37signals"
simple("37signals", "37signals", "https://37signals.com", "established_saas", "established_saas", category=V("established_saas", W, "American web software company"), founded_year=V("1999", W, "co ‑ founded in 1999"), hq_location=V("Chicago", W), hq_country=V("United States", W), team_size=V("34", W, "34 (2021)"),
       industry=V("web software", W, None, ["software", "project management"]), funding_stage=NONE("no round is reported; basecamp.com says bootstrapped"), total_funding_usd=NONE("no amount is published"), founder_names=V("Jason Fried", W, None, ["Jason Fried", "Carlos Segura", "Ernest Kim"]),
       lead_founder=V("Jason Fried", "https://basecamp.com/about"), lead_founder_role=V("Co-founder & CEO", "https://basecamp.com/about", None, ["CEO", "founder"]), linkedin_url=NONE("not on a page that was opened"), ats_board=NONE("jobs are on 37signals.com/jobs"), description_term=V("project", "https://basecamp.com/about", "manage projects", ["project", "software"]))
W = WIKI + "IDEO"
simple("ideo", "IDEO", "https://www.ideo.com", "agency", "agency", category=V("agency", W, "design and consulting firm"), founded_year=V("1991", W), hq_location=V("San Francisco", W), hq_country=NONE("infobox gives city and state only"), team_size=V("500+", W, None, ["500"]), industry=V("Design firm", W, None, ["design"]), funding_stage=NONE("agency, no rounds"),
       total_funding_usd=NONE("agency, no rounds"), founder_names=V("David Kelley", W, None, ["David Kelley", "Bill Moggridge", "Mike Nuttall"]), lead_founder=V("David Kelley", W), lead_founder_role=V("Founder", W, "founded by Stanford University professor David Kelley"), linkedin_url=NONE("not on a page that was opened"), ats_board=NONE("not checked: agencies stop before jobs"), description_term=V("design", W, None, ["design"]))
W = WIKI + "Pentagram_(design_firm)"
simple("pentagram", "Pentagram", "https://www.pentagram.com", "agency", "agency", category=V("agency", W, "Pentagram is a design firm"), founded_year=V("1972", W), hq_location=V("London", W), hq_country=V("United Kingdom", W), team_size=V("24 partners", "https://www.pentagram.com/about", None, ["24"]), industry=V("Design", W, None, ["design"]), funding_stage=NONE("agency, no rounds"),
       total_funding_usd=NONE("agency, no rounds"), founder_names=V("Alan Fletcher", W, None, ["Alan Fletcher", "Theo Crosby", "Colin Forbes", "Kenneth Grange", "Mervyn Kurlansky"]), lead_founder=V("Alan Fletcher", W), lead_founder_role=V("Founder", W, "founded in 1972 by Alan Fletcher"), linkedin_url=NONE("not on a page that was opened"), ats_board=NONE("not checked: agencies stop before jobs"), description_term=V("design", W, None, ["design"]))
W = "https://thoughtbot.com"
simple("thoughtbot", "thoughtbot", "https://thoughtbot.com", "agency", "agency", category=V("agency", W, "a design and development agency"), founded_year=NONE("not on a page that was opened"), hq_location=NONE("not on a page that was opened"), hq_country=NONE("not on a page that was opened"), team_size=NONE("not on a page that was opened"),
       industry=V("design and development agency", W, None, ["design", "develop", "consult"]), funding_stage=NONE("agency, no rounds"), total_funding_usd=NONE("agency, no rounds"), founder_names=NONE("not on a page that was opened"), lead_founder=NONE("not on a page that was opened"), lead_founder_role=NONE("not on a page that was opened"),
       linkedin_url=NONE("not on a page that was opened"), ats_board=NONE("not checked: agencies stop before jobs"), description_term=V("design", W, None, ["design"]))
def spv(id, name, cik, acc, city, state, year, sold, sold_date, person, fund):
    U = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/primary_doc.xml"
    simple(id, name, None, "spv_fund", "spv_fund", name=V(name, U), category=V("spv_fund", U, "Pooled Investment Fund"), founded_year=V(year, U), hq_location=V(city, U, city, [city.title()]), hq_country=V("United States", U, state, ["US", "USA"], "Form D gives the state: " + state), team_size=NONE("a fund has no team"), industry=V(fund, U, None, ["fund"]),
           funding_stage=NONE("a fund has no rounds"), total_funding_usd=V(sold, U, sold, [sold]), founder_names=NONE("Form D lists officers, not founders"), lead_founder=V(person, U, person.split()[-1]), lead_founder_role=V("Executive Officer", U), linkedin_url=NONE("none"), ats_board=NONE("none"), description_term=V("Pooled Investment Fund", U, None, ["fund"]))
spv("granada-anthropic-spv", "Granada Anthropic SPV, a Series of Decile SPV, LLC", 2136346, "000213634626000001", "PARAMUS", "NEW JERSEY", "2026", "1099001", "2026-05-07", "Mohammed Kamal", "Venture Capital Fund")
spv("dv-anthropic-spv-1", "DV Anthropic SPV I Mar 2026 a Series of CGF2021 LLC", 2125470, "000212547026000001", "CLAYMONT", "DELAWARE", "2026", "2000000", "2026-03-12", "Brett Sagan", "Venture Capital Fund")
spv("anthropic-spv", "ANTHROPIC SPV", 2154504, "000215450426000001", "DOVER", "DELAWARE", "2024", "828544", "2024-01-16", "Elena Maley", "Other Investment Fund")

_pages = {}
def page(u):
    if u not in _pages:
        for n in range(3):
            r = H.get(u)
            if r.status_code == 200: break
            time.sleep(3)
        raw = r.text
        _pages[u] = (r.status_code, clean.norm(clean.html_to_text(raw) if "<html" in raw[:3000].lower() else raw) + " ||| " + clean.norm(html.unescape(html.unescape(raw))) + " ||| " + clean.norm(html.unescape(html.unescape(raw)).replace("\\n", " ").replace("\\/", "/")), raw)
        time.sleep(0.6)
    return _pages[u]
bad = []
def seal(cid, f, g):
    if g is None: g = NR
    if g.get("value") is None:
        return {"value": None, "source_url": None, "verified_by": "manual", "checked_by": "AI agent (not a person)", "verified_at": DAY, "why_unknown": g["why"]}
    st, text, _ = page(g["source_url"])
    ok = st == 200 and clean.norm(g["needle"]).lower() in text.lower()
    if not ok: bad.append((cid, f, g["needle"], g["source_url"], st))
    return {"value": g["value"], "source_url": g["source_url"], "literal_on_page": g["needle"], "accept": g["accept"], "verified_by": "manual", "checked_by": "AI agent (not a person)", "verified_at": DAY, **({"note": g["note"]} if g.get("note") else {})}
COUNTRY = {"US": "United States", "DE": "Germany", "GB": "United Kingdom", "FR": "France", "TR": "Turkey", "MX": "Mexico", "IL": "Israel", "AU": "Australia", "SE": "Sweden", "SG": "Singapore", "BE": "Belgium"}
def from_yc(c):
    u = YC + c["slug"]; _, text, raw = page(u)
    co = json.loads(html.unescape(re.search(r'data-page="([^"]+)"', raw)[1]))["props"]["company"]; fs = co["founders"]
    q = lambda k: f'"{k}":{json.dumps(co[k], ensure_ascii=False)}'
    lead, city = fs[0], co.get("city") or co["location"]
    cty = COUNTRY[co["country"]]
    li = co.get("linkedin_url")
    a = c["ats"]
    api = a and (GH.format(a[1]) if a[0] == "greenhouse" else ASH + a[1])
    ats = NONE("no public board was found on the providers this system reads") if not a else V("rejected_collision" if a[0] == "collision" else f"{a[0]}:{a[1]}", api, a[2], [], "same slug, different business" if a[0] == "collision" else None)
    cat = {"startup": V("startup", u, co["batch_name"] if "batch_name" in co else co.get("batch", "Active")), "scaleup": c["stage"] if c["stage"] and c["stage"].get("value") else V("scaleup", WIKI + "Stripe,_Inc.", "largest privately owned financial technology company"), "established_saas": V("established_saas", WIKI + "Zapier", "became profitable in 2014")}[c["category"]]
    return dict(name=V(co["name"], u), domain=V(re.sub(r"^https?://(www\.)?|/.*$", "", c["url"]), u, q("website")), category={**cat, "value": c["category"], "accept": ["scaleup"] if c["category"] == "established_saas" else []}, accelerator_batch=V(c["batch"], u), founded_year=V(str(co["year_founded"]), u, q("year_founded"), c["year_acc"]),
                hq_location=V(city, u, None, c["hq_acc"]), hq_country=V(cty, u, q("country"), [co["country"] + r"\b"]), team_size=V(str(co["team_size"]), u, q("team_size"), c["team_acc"]), industry=V(c["industry"][0], u if c["id"] != "freya" else u, None, c["industry"][1]),
                funding_stage=c["stage"], total_funding_usd=c["total"], founder_names=V(", ".join(f["full_name"] for f in fs), u, fs[0]["full_name"], [f["full_name"] for f in fs] + MORE_FOUNDERS.get(c["id"], []), "naming some of the founders is enough; naming anyone else is wrong. Extra names come from " + (EXTRA_URL.get(c["id"]) or "no other page")), lead_founder=V(lead["full_name"], u, None, [f["full_name"] for f in fs]),
                lead_founder_role=V(lead["title"], u, None, ["founder", "CEO"]), linkedin_url=V(li, u, li) if li else NONE("the YC page has none"), ats_board=ats, description_term=V(c["term"][0], u, None, c["term"][1]))

def main():
    if "--force" not in sys.argv and (ROOT / "test_set" / "gold_answers.json").exists(): raise SystemExit("test set already built")
    comp, gold = [], {}
    dump = {re.sub(".*/", "", x["url"]): x for x in httpx.get("https://yc-oss.github.io/api/companies/all.json", timeout=60).json()}
    for c in C:
        if "slug" in c: c["batch"] = dump[c["slug"]]["batch"]
        f = from_yc(c) if "slug" in c else c["fields"]
        f.setdefault("name", V(c["name"], next(g["source_url"] for g in f.values() if g.get("source_url")), c["name"]))
        f.setdefault("domain", V(re.sub(r"^https?://(www\.)?", "", c["url"]), c["url"], c["name"]) if c["url"] else NONE("a fund has no website")); f.setdefault("accelerator_batch", NONE("not in an accelerator"))
        gold[c["id"]] = {k: seal(c["id"], k, f.get(k)) for k in FIELDS}
        comp.append({"id": c["id"], "name": c["name"], "url": c["url"], "group": c["kind"], "expected_category": c["category"], "edge_case": c.get("edge"), "note": c.get("note")})
        print(c["id"], sum(g["value"] is not None for g in gold[c["id"]].values()), "known", flush=True)
    for b in bad: print("NOT ON PAGE", b)
    if bad and "--draft" not in sys.argv: raise SystemExit(f"{len(bad)} values are not literally on their page")
    T = ROOT / "test_set"
    json.dump(comp, open(T / "companies_30.json", "w"), indent=1, ensure_ascii=False); json.dump(gold, open(T / "gold_answers.json", "w"), indent=1, ensure_ascii=False)
    print(len(comp), "companies", sum(len(g) for g in gold.values()), "gold fields", sum(x["value"] is not None for g in gold.values() for x in g.values()), "with a value")
if __name__ == "__main__": main()
