"""Stage 2, code half: HTML/JSON/XML -> deterministic text, segments, chunks, and the literal quote check."""
from __future__ import annotations
import html, json, re
from collections import Counter
import xml.etree.ElementTree as ET

_DROP = re.compile(r"<(script|style|noscript|svg|iframe|template|head|nav)\b.*?</\1\s*>", re.S | re.I)
_BLOCK = re.compile(r"</?(p|div|li|ul|ol|h[1-6]|tr|td|th|table|section|article|header|footer|main|nav|aside|br|hr|dt|dd|dl|button|form|figure|figcaption|blockquote|option)\b[^>]*>", re.I)
_INLINE = re.compile(r"</?(b|i|em|strong|a|code|u|sup|sub|mark|small)\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\r\f\v\u00a0\u200b\u200d\ufeff]+")


def _meta(h, name):
    m = re.search(rf'<meta[^>]+(?:name|property)=["\']{name}["\'][^>]*>', h, re.I)
    c = m and re.search(r'content=(["\'])(.*?)\1', m.group(0), re.S)
    return html.unescape(c.group(2)).strip() if c else ""


def html_to_text(h: str) -> str:
    title = re.search(r"<title[^>]*>(.*?)</title>", h, re.S | re.I)
    top = [html.unescape(title.group(1)).strip() if title else "", _meta(h, "description") or _meta(h, "og:description")]
    b = re.sub(r"<!--.*?-->", "", h, flags=re.S)
    b = _DROP.sub("\n", b)
    b = _INLINE.sub("", _BLOCK.sub("\n", b))
    b = html.unescape(_TAG.sub(" ", b))
    return tidy("\n".join(top) + "\n" + b)


def tidy(t: str) -> str:
    lines = (_WS.sub(" ", x).strip() for x in t.split("\n"))
    return "\n".join(x for x in lines if x)


def flatten_json(o, prefix="") -> list[str]:
    if isinstance(o, dict):
        return [x for k, v in o.items() for x in flatten_json(v, f"{prefix}{k}: " if not isinstance(v, (dict, list)) else "")]
    if isinstance(o, list):
        return [x for v in o for x in flatten_json(v)]
    return [f"{prefix}{o}"] if o not in (None, "", False) else []


def sparql_to_text(body: str) -> str:
    rows = json.loads(body)["results"]["bindings"]
    seen = {}
    for r in rows:
        for k, v in r.items():
            seen.setdefault(k.replace("Label", ""), [])
            if v["value"] not in seen[k.replace("Label", "")]:
                seen[k.replace("Label", "")].append(v["value"])
    names = {"c": "Wikidata item", "cDescription": "description", "type": "instance of", "inception": "founded (inception)", "hq": "headquarters location",
             "country": "country", "founder": "founded by", "employees": "number of employees", "web": "official website"}
    return "\n".join(f"{names[k]}: {', '.join(vs)}" for k, vs in seen.items() if k in names and not (k == "c" and vs[0].startswith("Q") is False and vs[0].startswith("http")))


def formd_to_text(body: str) -> str:
    r = ET.fromstring(body)
    g = lambda p: (r.findtext(p) or "").strip()
    addr = "primaryIssuer/issuerAddress/"
    out = [f"SEC Form D issuer name: {g('primaryIssuer/entityName')}, entity type {g('primaryIssuer/entityType')}, jurisdiction {g('primaryIssuer/jurisdictionOfInc')}",
           f"Issuer address: {g(addr + 'street1')}, {g(addr + 'city')}, {g(addr + 'stateOrCountryDescription')}",
           f"Year of incorporation: {g('primaryIssuer/yearOfInc/value') or 'over five years ago'}",
           f"Industry group: {g('offeringData/industryGroup/industryGroupType')} {g('offeringData/industryGroup/investmentFundInfo/investmentFundType')}".strip()]
    for p in r.findall("relatedPersonsList/relatedPersonInfo"):
        n = " ".join(x for x in [p.findtext("relatedPersonName/firstName"), p.findtext("relatedPersonName/lastName")] if x and x.upper() != "N/A")
        out.append(f"Related person: {n}, {', '.join(x.text for x in p.findall('relatedPersonRelationshipList/relationship') if x.text)}")
    s = "offeringData/offeringSalesAmounts/"
    out += [f"Total offering amount in US dollars: {g(s + 'totalOfferingAmount')}",
            f"Total amount sold in US dollars: {g(s + 'totalAmountSold')}, date of first sale {g('offeringData/typeOfFiling/dateOfFirstSale/value')}",
            f"Total number of investors already invested: {g('offeringData/investors/totalNumberAlreadyInvested')}",
            f"Signed on: {r.findtext('offeringData/signatureBlock/signature/signatureDate') or ''}"]
    return "\n".join(out)


def hn_to_text(body: str) -> str:
    return "\n".join(f"Hacker News story: {h.get('title')} ({(h.get('created_at') or '')[:10]}, {h.get('points') or 0} points) {h.get('url') or ''}".strip()
                     for h in json.loads(body).get("hits", []) if h.get("title"))


_HOST = re.compile(r"(?:https?://|@)(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})", re.I)
_ATS_HOST = re.compile(r"ashby|greenhouse|lever\.co|workable|recruitee|linkedin|google|youtu|twitter|^x\.com|w3\.org|amazonaws|cloudfront", re.I)


def ats_to_text(body: str) -> str:
    j = json.loads(body)
    jobs = j if isinstance(j, list) else j.get("jobs") or j.get("offers") or []
    out = [f"Job board name: {j['name']}" for _ in [0] if isinstance(j, dict) and j.get("name")]
    hosts = Counter(h.lower() for h in _HOST.findall(html.unescape(json.dumps(jobs))) if not _ATS_HOST.search(h))
    if hosts:
        out.append(f"Web addresses named in the job posts: {', '.join(h for h, _ in hosts.most_common(6))}")
    out.append(f"Open job postings on this board: {len(jobs)}")
    for x in jobs[:8]:
        loc = x.get("location") or (x.get("categories") or {}).get("location") or x.get("city") or ""
        out.append(f"Open job: {x.get('title') or x.get('text')} in {loc.get('name') if isinstance(loc, dict) else loc}")
    for x in jobs[:2]:
        d = x.get("descriptionPlain") or x.get("content") or x.get("description") or ""
        out.append(tidy(_TAG.sub(" ", html.unescape(html.unescape(d))))[:900])
    return tidy("\n".join(out))


RENDER = {"wikidata": sparql_to_text, "sec_form_d": formd_to_text, "hn": hn_to_text, "ats": ats_to_text}


def to_text(source: str, body: str) -> str:
    """The same function renders the page at fetch time and at citation-check time."""
    return tidy(RENDER.get(source, html_to_text)(body)) if body else ""


def norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def quote_in(quote: str, text: str) -> bool:
    q = norm(quote)
    return len(q) >= 20 and q in norm(text)


def segments(text: str, lo=25, hi=240) -> list[str]:
    """Contiguous pieces of the text, each a literal substring (whitespace-normalised) of at least `lo` characters."""
    out, buf = [], ""
    for line in text.split("\n"):
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“$€£])", line) if len(line) > hi else [line]
        for p in parts:
            while len(p) > hi:
                cut = p.rfind(" ", 80, hi)
                cut = cut if cut > 0 else hi
                out.append((buf + " " + p[:cut]).strip()); buf, p = "", p[cut:].strip()
            buf = (buf + " " + p).strip()
            if len(buf) >= lo:
                out.append(buf); buf = ""
    if len(buf) >= 20:
        out.append(buf)
    seen, uniq = set(), []
    for s in out:
        if s not in seen:
            seen.add(s); uniq.append(s)
    return uniq


def chunks(text: str, max_chunks=24, size=420) -> list[list[str]]:
    out, cur, n = [], [], 0
    for s in segments(text):
        if cur and n + len(s) > size:
            out.append(cur); cur, n = [], 0
        cur.append(s); n += len(s)
    if cur:
        out.append(cur)
    return out[:max_chunks]


SOCIAL = {"linkedin": r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/(?:company|in|school)/[\w%.-]+", "github": r"https?://github\.com/[\w.-]+(?=[\"'/?#\s])",
          "twitter": r"https?://(?:www\.)?(?:twitter|x)\.com/\w+", "youtube": r"https?://(?:www\.)?youtube\.com/(?:@|c/|channel/)[\w-]+"}
_SKIP = re.compile(r"/(intent|share|home|features|login|sponsors|about|sharer|search|hashtag|i|apps|marketplace|ycombinator|company/y-combinator)$", re.I)


def social_links(body: str) -> list[tuple[str, str]]:
    out = []
    for p, rx in SOCIAL.items():
        for u in dict.fromkeys(re.findall(rx, body)):
            if not _SKIP.search(u.rstrip("/")):
                out.append((p, u))
    return out


_NAME = r"[A-Z][\w.'’-]+(?: (?:[a-z]{1,3} )?[A-Z][\w.'’-]+){1,3}"
FOUNDERS = re.compile(rf"(?:[Ff]ounded (?:in \d{{4}} )?by:?|[Cc]o-?[Ff]ounders?:) ({_NAME}(?:(?:, | and |, and ){_NAME})*)")
PATTERNS = {  # Code finds; these only ever become hint_claims.
    "founded_year": r"(?:founded|established|started|launched|inception)\D{0,24}((?:19|20)\d{2})",
    "total_funding_usd": r"(?:raised|raises|raising|total amount sold in US dollars:?|round of|secured)\D{0,30}\$?\s?([\d.,]+\s?(?:million|billion|M|B|m|k|K)?)\b",
    "funding_stage": r"\b(pre-?seed|seed round|seed funding|series [a-k])\b",
    "team_size": r"(?:team size:?\s*(\d[\d,]*)|(\d[\d,]*)\+?\s(?:employees|people|team members))",
}


def pattern_hints(text: str):
    for attr, rx in PATTERNS.items():
        for m in list(re.finditer(rx, text, re.I))[:3]:
            yield attr, next(g for g in m.groups() if g), m.start()
    for m in list(FOUNDERS.finditer(text))[:1]:
        yield "founder_names", m.group(1), m.start()
