"""Source adapters: how to reach each source for one entity. Code finds candidates; agents choose sources and judge identity."""
from __future__ import annotations
import json, re
from dataclasses import dataclass, field
from urllib.parse import quote, urljoin, urlparse
from .clean import social_links

ATS = {"greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true", "lever": "https://api.lever.co/v0/postings/{}?mode=json",
       "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true", "workable": "https://apply.workable.com/api/v1/widget/accounts/{}",
       "recruitee": "https://{}.recruitee.com/api/offers/"}
ATS_LINK = re.compile(r"(?:boards(?:-api)?|job-boards)\.greenhouse\.io/(?:embed/job_board\?for=)?([\w-]+)|jobs\.lever\.co/([\w-]+)|jobs\.ashbyhq\.com/([\w.%-]+)|apply\.workable\.com/([\w-]+)|([\w-]+)\.recruitee\.com")
LUMA = re.compile(r"https?://(?:lu\.ma|luma\.com)/[\w-]+")
EVENT_LD = re.compile(r'"@type"\s*:\s*"\w*Event"')
NEWS = re.compile(r"\brais(?:e|es|ed|ing)\b|series-?\s?[a-k]\b|\bseed\b|funding|announc", re.I)
MONEY = re.compile(r"\brais(?:e|es|ed|ing)\b|series-?\s?[a-k]\b|\bseed\b|funding", re.I)


@dataclass
class Ctx:
    """Everything known about one seed during a run. Starts with name + url only."""
    id: str
    name: str
    url: str | None
    entity_id: str | None = None
    yc: dict | None = None
    links: list = field(default_factory=list)       # (platform, url, found_on)
    pages: dict = field(default_factory=dict)        # source -> list[(source, Page)]; dropped once Stage 1 is over
    boards: list = field(default_factory=list)       # (provider, slug) links seen on the company's own pages

    @property
    def domain(self):
        return re.sub(r"^www\.", "", urlparse(self.url).netloc) if self.url else None

    @property
    def token(self):
        return re.sub(r"[^a-z0-9]", "", self.name.lower())


def words(s):
    return set(re.findall(r"[a-z0-9]+", s.lower())) - {"inc", "llc", "ltd", "corp", "corporation", "the", "company", "co", "a", "of", "gmbh"}


def slug_of(url):
    """The board name inside an ATS API address."""
    m = re.search(r"/boards/([^/?]+)|/postings/([^/?]+)|/job-board/([^/?]+)|/accounts/([^/?]+)|//([\w-]+)\.recruitee", url)
    return next(g for g in m.groups() if g) if m else ""


def load_yc_index(net):
    p = net.get("https://yc-oss.github.io/api/companies/all.json", agent="fetcher", tool="http_get:yc_index")
    idx = {}
    for x in json.loads(p.body) if p.ok else []:
        d = re.sub(r"^www\.", "", urlparse(x.get("website") or "").netloc)
        if d:
            idx.setdefault(d, x)
    return idx


def fetch(net, c: Ctx, source: str):
    """Returns [(source, Page)]; an empty list means the source has nothing to offer for this entity."""
    get = lambda u, tool=source, **k: net.get(u, agent="fetcher", tool=f"http_get:{tool}", entity_id=c.entity_id, **k)
    base = c.url.split("?")[0].rstrip("/") if c.url else None
    out = []
    if source == "yc" and c.yc:
        out = [(source, get(c.yc["url"]))]
    elif source == "website" and base:
        out = [(source, get(c.url))]
    elif source in ("website_about", "website_careers") and base:
        root = f"{urlparse(base).scheme}://{urlparse(base).netloc}"
        for path in (("/about", "/company", "/team", "/about-us") if source == "website_about" else ("/careers", "/jobs")):
            p = get(root + path)
            out = [(source, p)]
            if p.ok:
                break
    elif source == "website_news" and base:
        root = f"{urlparse(base).scheme}://{urlparse(base).netloc}"
        home = next((p for s, p in c.pages.get("website", [])), None) or get(c.url, "website")
        index = next((p for path in ("/blog", "/news") if (p := get(root + path)).ok), None)
        cand = []
        for pg in filter(None, (index, home)):
            for href, label in re.findall(r'<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', pg.body, re.S | re.I):
                u = urljoin(pg.url, href)
                if NEWS.search(href + " " + re.sub("<[^>]+>", " ", label)) and urlparse(u).netloc.endswith(c.domain) and u.rstrip("/") not in (root, root + "/blog", root + "/news"):
                    cand.append((not MONEY.search(href + " " + label), len(cand), u))
        out = [(source, index)] if index else []
        out += [(source, get(u)) for u in list(dict.fromkeys(u for *_, u in sorted(cand)))[:2]]
        ev = get(root + "/events", "website_events")                       # the company's events page and the Luma events it links to
        out += [("website_events", ev)] if ev.ok and EVENT_LD.search(ev.body) else []
        for u in list(dict.fromkeys(LUMA.findall((ev.body if ev.ok else "") + home.body)))[:3]:
            p = get(u, "website_events")
            out += [("website_events", p)] if p.ok and EVENT_LD.search(p.body) else []
    elif source == "wikipedia":
        s = get("https://en.wikipedia.org/w/rest.php/v1/search/page", params={"q": f"{c.name} company", "limit": 5})
        hits = json.loads(s.body).get("pages", []) if s.ok else []
        t = next((h["title"] for h in hits if words(c.name) <= words(h["title"])), None)
        out = [(source, get("https://en.wikipedia.org/wiki/" + quote(t.replace(" ", "_"))))] if t else []
    elif source == "wikidata" and c.domain:
        vals = " ".join(f"<{s}://{w}{c.domain}{e}>" for s in ("https", "http") for w in ("", "www.") for e in ("", "/"))
        q = ("SELECT ?cLabel ?cDescription ?typeLabel ?inception ?hqLabel ?countryLabel ?founderLabel ?employees ?web WHERE { VALUES ?web {" + vals + "} ?c wdt:P856 ?web. "
             "OPTIONAL{?c wdt:P31 ?type} OPTIONAL{?c wdt:P571 ?inception} OPTIONAL{?c wdt:P159 ?hq} OPTIONAL{?c wdt:P17 ?country} OPTIONAL{?c wdt:P112 ?founder} OPTIONAL{?c wdt:P1128 ?employees} "
             'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } } LIMIT 60')
        p = get("https://query.wikidata.org/sparql", params={"query": q, "format": "json"})
        out = [(source, p)] if p.ok and json.loads(p.body)["results"]["bindings"] else []
    elif source == "sec_form_d":
        s = get("https://efts.sec.gov/LATEST/search-index", params={"q": f'"{c.name}"', "forms": "D"})
        hits = json.loads(s.body).get("hits", {}).get("hits", []) if s.ok else []
        want = words(c.name)
        same = [h for h in hits if words(re.sub(r"\(.*?\)", "", h["_source"]["display_names"][0])) == want]
        for h in sorted(same, key=lambda h: h["_source"]["file_date"], reverse=True)[:2]:
            acc, doc = h["_id"].split(":")
            out.append((source, get(f"https://www.sec.gov/Archives/edgar/data/{int(h['_source']['ciks'][0])}/{acc.replace('-', '')}/{doc}")))
    elif source == "github":
        org = next((u for p, u, _ in c.links if p == "github"), None)
        out = [(source, get(org or f"https://github.com/{(c.domain or c.token).split('.')[0]}"))]
    elif source == "hn" and c.domain:
        out = [(source, get("https://hn.algolia.com/api/v1/search", params={"query": c.domain, "restrictSearchableAttributes": "url", "tags": "story", "hitsPerPage": 10}))]
    elif source == "ats":
        slugs = c.boards
        guess = {(c.domain or "").split(".")[0], c.token, re.sub(r"\s+", "-", c.name.lower())} - {""}
        for prov, slug in list(dict.fromkeys(slugs))[:2] or [(p, s) for p in ATS for s in sorted(guess)]:
            p = get(ATS[prov].format(slug), f"ats:{prov}", tries=1)
            try:
                j = json.loads(p.body) if p.ok else {}
                if (j if isinstance(j, list) else j.get("jobs") or j.get("offers")):
                    out.append((f"ats:{prov}", p))
            except json.JSONDecodeError:
                pass
            if len(out) >= 2:
                break
    for s, p in out:
        if s in ("yc", "website", "website_about"):
            c.links += [(pf, u, p.url) for pf, u in social_links(p.body)]
        if s in ("website", "website_careers"):
            c.boards += [(k, g) for m in ATS_LINK.finditer(p.body) for k, g in zip(ATS, m.groups()) if g and g not in ("www", "embed", "careers")]
    c.pages.setdefault(source, []).extend(out)
    return out
