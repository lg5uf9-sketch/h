"""Stage 6: Arrow/Parquet output (spec section 8). A row without sources is rejected, and jobs from an unverified board are skipped."""
from __future__ import annotations
import hashlib, json, re
from datetime import datetime, timezone
import pyarrow as pa, pyarrow.parquet as pq
from . import clean
from .config import ARROW_LAKE

s, i32, i64, b, f = pa.string(), pa.int32(), pa.int64(), pa.bool_(), pa.float32()
ts = pa.timestamp("us", tz="UTC")
SOURCE = pa.struct([("source", s), ("url", s), ("fetched_at", ts)])
EVIDENCE = pa.struct([("quote", s), ("url", s), ("source", s)])
VERDICT = pa.struct([("verdict", s), ("confidence", f), ("reasoning", s), ("is_inferred", b)])
LINKS = pa.list_(pa.struct([("platform", s), ("url", s)]))
JUDG = pa.struct([("is_startup", b), ("category", s), ("confidence", f)])
SRC = pa.field("sources", pa.list_(SOURCE), nullable=False)
SCHEMAS = {
    "startups": pa.schema([("id", s), ("url", s), ("domain", s), ("name", s), ("description", s), ("description_evidence", pa.list_(EVIDENCE)), ("description_verdict", VERDICT), ("industry", s), ("sub_industry", s),
                           ("hq_location", s), ("hq_country", s), ("employee_range", s), ("founded_year", i32), ("funding_stage", s), ("total_funding_usd", i64), ("subscription_model", s), ("website_status", s),
                           ("social_links", LINKS), ("startup_judgment", JUDG), ("verification_status", s), SRC]),
    "founders": pa.schema([("id", s), ("url", s), ("name", s), ("role", s), ("role_type", s), ("company_domain", s), ("bio", s), ("bio_evidence", pa.list_(EVIDENCE)), ("bio_verdict", VERDICT), ("specialization", s),
                           ("previous_companies", pa.list_(s)), ("education", s), ("email", s), ("email_verified", b), ("email_verification_method", s), ("email_evidence_url", s), ("social_links", LINKS), SRC]),
    "jobs": pa.schema([("id", s), ("url", s), ("title", s), ("company_domain", s), ("location", s), ("remote_type", s), ("department", s), ("employment_type", s), ("salary_min", f), ("salary_max", f), ("salary_currency", s),
                       ("posted_at", s), ("ats_source", s), ("board_verified", b), ("description_md", s), SRC]),
    "deals": pa.schema([("id", s), ("company_domain", s), ("amount_usd", i64), ("amount_original", s), ("currency", s), ("round_type", s), ("lead_investor", s), ("investors", pa.list_(s)), ("announced_at", s), ("source", s),
                        ("source_url", s), ("verification_status", s), ("is_inferred", b), ("rephrasing", s), SRC]),
    "news": pa.schema([("id", s), ("company_domain", s), ("title", s), ("source", s), ("source_url", s), ("published_at", s), ("event_type", s), ("content_snippet", s), ("corroboration_count", i32), SRC]),
    "events": pa.schema([("id", s), ("title", s), ("event_date", s), ("location", s), ("organizer", s), ("event_type", s), ("url", s), ("related_company_domain", s), SRC]),
}
COUNTRY = {"united states": "US", "usa": "US", "us": "US", "united kingdom": "GB", "uk": "GB", "germany": "DE", "france": "FR", "sweden": "SE", "israel": "IL", "belgium": "BE", "india": "IN", "turkey": "TR", "türkiye": "TR",
           "mexico": "MX", "australia": "AU", "canada": "CA", "ireland": "IE", "denmark": "DK"}
MAX_JOBS = 40


def money(v):
    m = re.search(r"([\d][\d,.]*)\s*(k|m|b|thousand|million|billion)?\b", str(v).lower())
    if not m:
        return None
    try:
        n = float(m.group(1).replace(",", "").rstrip("."))
    except ValueError:
        return None
    return int(n * {"k": 1e3, "t": 1e3, "m": 1e6, "b": 1e9}.get((m.group(2) or " ")[0], 1))


def year(v):
    m = re.search(r"\b(19|20)\d{2}\b", str(v))
    return int(m.group(0)) if m else None


def names(v):
    return [n.strip() for n in re.split(r",| and |;|&", str(v)) if re.fullmatch(r"[\w.'’\- ]{4,50}", n.strip()) and " " in n.strip()]


hid = lambda *a: hashlib.sha1("|".join(map(str, a)).encode()).hexdigest()[:16]


def _jobs(db, r, dom, status):
    """Path A: ATS payloads whose board the Startup Judge verified. Path B: JSON-LD postings on the company's own careers page."""
    out = []
    if r["source"].startswith("ats:") and status:
        try:
            j = json.loads(r["raw"])
        except json.JSONDecodeError:
            return []
        for x in (j if isinstance(j, list) else j.get("jobs") or j.get("offers") or [])[:MAX_JOBS]:
            loc = x.get("location") or (x.get("categories") or {}).get("location") or x.get("city") or ""
            pay = ((x.get("compensation") or {}).get("summaryComponents") or [{}])[0]
            out.append(dict(url=x.get("jobUrl") or x.get("absolute_url") or x.get("hostedUrl") or x.get("url") or x.get("careers_url"), title=x.get("title") or x.get("text"), location=loc.get("name") if isinstance(loc, dict) else str(loc),
                            remote_type="remote" if x.get("isRemote") else x.get("workplaceType"), department=x.get("department") if isinstance(x.get("department"), str) else (x.get("categories") or {}).get("team"),
                            employment_type=x.get("employmentType") or (x.get("categories") or {}).get("commitment"), salary_min=pay.get("minValue"), salary_max=pay.get("maxValue"), salary_currency=pay.get("currencyCode"),
                            posted_at=str(x.get("publishedAt") or x.get("updated_at") or x.get("createdAt") or "") or None, ats_source=r["source"][4:], board_verified=True,
                            description_md=(x.get("descriptionPlain") or clean.html_to_text(x.get("content") or x.get("description") or ""))[:4000]))
    elif r["source"] == "website_careers":
        for blob in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', r["raw"], re.S):
            try:
                o = json.loads(blob)
            except json.JSONDecodeError:
                continue
            for x in o if isinstance(o, list) else o.get("@graph", [o]) if isinstance(o, dict) else []:
                if isinstance(x, dict) and x.get("@type") == "JobPosting":
                    out.append(dict(url=x.get("url") or r["url"], title=x.get("title"), posted_at=x.get("datePosted"), ats_source="custom", board_verified=False, description_md=clean.html_to_text(x.get("description") or "")[:4000]))
        if not out:                                       # no JSON-LD: same-site links under the careers path
            seen = set()
            for href, label in re.findall(r'<a\b[^>]*href=["\']([^"\']*/(?:careers|jobs)/[\w%-]{3,}[^"\']*)["\'][^>]*>(.*?)</a>', r["raw"], re.S)[:MAX_JOBS]:
                t = clean.norm(clean.html_to_text(label))
                u = re.sub(r"^/", re.match(r"https?://[^/]+", r["url"]).group(0) + "/", href)
                if 5 < len(t) < 120 and u not in seen:
                    seen.add(u); out.append(dict(url=u, title=t, ats_source="custom", board_verified=False))
    return out


def _events(r):
    """schema.org Event records on the company's events page or on a Luma page it links to."""
    out = []
    for blob in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', r["raw"], re.S):
        try:
            o = json.loads(blob)
        except json.JSONDecodeError:
            continue
        for x in o if isinstance(o, list) else o.get("@graph", [o]) if isinstance(o, dict) else []:
            if isinstance(x, dict) and str(x.get("@type", "")).endswith("Event") and x.get("name"):
                loc, org = x.get("location") or {}, x.get("organizer") or {}
                loc, org = (loc[0] if isinstance(loc, list) and loc else loc), (org[0] if isinstance(org, list) and org else org)
                out.append(dict(title=x["name"], event_date=str(x.get("startDate") or "") or None, location=loc.get("name") or loc.get("url") if isinstance(loc, dict) else str(loc), organizer=org.get("name") if isinstance(org, dict) else str(org),
                                event_type="online" if "Online" in str(x.get("eventAttendanceMode")) else "in_person" if x.get("eventAttendanceMode") else None, url=x.get("url") or x.get("@id") or r["url"]))
    return out


def write(db, run_id):
    rej, rows = {"no_sources": 0, "unverified_board_jobs": 0}, {k: [] for k in SCHEMAS}
    for e in db.q("SELECT * FROM entities WHERE run_id=%s AND kind='company' ORDER BY seed_id", (run_id,)):
        raw = db.q("SELECT source, url, fetched_at, http_status, raw_body raw, cleaned_text t, same_entity FROM raw_responses WHERE run_id=%s AND entity_id=%s ORDER BY id", (run_id, e["id"]))
        src = [dict(source=r["source"], url=r["url"], fetched_at=r["fetched_at"]) for r in raw if r["http_status"] == 200 and r["same_entity"]]
        by = {x["url"]: x for x in src}
        cl = {c["attribute"]: c for c in db.q("SELECT * FROM claims WHERE run_id=%s AND entity_id=%s", (run_id, e["id"]))}
        gen = {g["kind"]: g for g in db.q("SELECT g.*, v.verdict, v.confidence, v.reasoning FROM generated_content g JOIN verifier_verdicts v ON v.id=g.verifier_verdict_id WHERE g.run_id=%s AND g.entity_id=%s", (run_id, e["id"]))}
        links = [dict(platform=x["platform"], url=x["url"]) for x in db.q("SELECT DISTINCT platform, url FROM social_links WHERE run_id=%s AND entity_id=%s", (run_id, e["id"]))]
        val = lambda a: cl[a]["value"] if a in cl else None
        ev = lambda g: [q for x in g["sentences"] for q in x["evidence"]] if g else None
        vd = lambda g: dict(verdict=g["verdict"], confidence=g["confidence"], reasoning=g["reasoning"], is_inferred=False) if g else None
        ju, dom = e["startup_judgment"], e["domain"]
        base = f"https://{dom}" if dom else None
        home = next((r["http_status"] for r in raw if r["source"] == "website"), None)
        rows["startups"].append(dict(id=str(e["id"]), url=base, domain=dom, name=e["canonical_name"], description=gen.get("description", {}).get("text"), description_evidence=ev(gen.get("description")), description_verdict=vd(gen.get("description")),
            industry=val("industry"), hq_location=val("hq_location"), hq_country=COUNTRY.get(str(val("hq_country")).lower().strip(), None), employee_range=val("team_size"), founded_year=year(val("founded_year")) if val("founded_year") else None,
            funding_stage=val("funding_stage"), total_funding_usd=money(val("total_funding_usd")) if val("total_funding_usd") else None, website_status={None: None, 200: "live"}.get(home, f"http_{home}"),
            social_links=[l for l in links if "/in/" not in l["url"]], startup_judgment={k: ju[k] for k in ("is_startup", "category", "confidence")} if ju else None, verification_status=e["verification_status"], sources=src))
        for n in names(val("founder_names") or ""):
            g = gen.get("bio") if gen.get("bio", {}).get("subject", "").lower() == n.lower() else None
            q = cl["founder_names"]
            tok = n.lower().split()[-1]
            rows["founders"].append(dict(id=hid(e["id"], n), url=q["evidence_url"], name=n, role="founder", role_type="founder", company_domain=dom, bio=g and g["text"], bio_evidence=ev(g), bio_verdict=vd(g), email_verified=False,
                social_links=[l for l in links if "/in/" in l["url"] and tok in l["url"].lower()], sources=[by.get(q["evidence_url"]) or dict(source=q["source"], url=q["evidence_url"], fetched_at=q["created_at"])]))
        for r in raw:
            if r["http_status"] != 200:
                continue
            one = [dict(source=r["source"], url=r["url"], fetched_at=r["fetched_at"])]
            if r["source"].startswith("ats:") and not r["same_entity"]:
                rej["unverified_board_jobs"] += 1; continue
            if r["source"].startswith("ats:") or r["source"] == "website_careers":
                for j in _jobs(db, {**r, "raw": r["raw"]}, dom, r["same_entity"]):
                    rows["jobs"].append(dict(id=hid(j["url"], j["title"]), company_domain=dom, sources=one, **j))
            if r["source"] == "website_events" and r["same_entity"]:
                rows["events"] += [dict(id=hid(x["url"], x["title"]), related_company_domain=dom, sources=one, **x) for x in _events(r)]
            if r["source"] == "sec_form_d" and r["same_entity"]:
                sold = re.search(r"Total amount sold in US dollars: (\d+), date of first sale (\S*)", r["t"])
                if sold:
                    rows["deals"].append(dict(id=hid(r["url"]), company_domain=dom, amount_usd=int(sold[1]), amount_original=sold[1], currency="USD", round_type=None, announced_at=sold[2] or None, source="sec_form_d", source_url=r["url"],
                                              verification_status="official_filing", is_inferred=False, sources=one))
            if r["source"] == "hn":
                for t, d, u in re.findall(r"^Hacker News story: (.*) \((\d{4}-\d\d-\d\d), \d+ points\) ?(\S*)", r["t"], re.M):
                    rows["news"].append(dict(id=hid(t, d), company_domain=dom, title=t, source="hn", source_url=u or r["url"], published_at=d, event_type="launch" if "launch hn" in t.lower() or "show hn" in t.lower() else "story", corroboration_count=1, sources=one))
        if "total_funding_usd" in cl:
            q = cl["total_funding_usd"]
            rows["deals"].append(dict(id=hid(q["id"]), company_domain=dom, amount_usd=money(q["value"]), amount_original=str(q["value"]), currency="USD" if "$" in str(q["value"]) else None, round_type=val("funding_stage"), source=q["source"], source_url=q["evidence_url"],
                                      verification_status="agent_supported", is_inferred=q["is_inferred"], rephrasing=q["rephrasing"], sources=[by.get(q["evidence_url"]) or dict(source=q["source"], url=q["evidence_url"], fetched_at=q["created_at"])]))
    out = ARROW_LAKE / str(run_id)
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for k, sch in SCHEMAS.items():
        ok = [r for r in rows[k] if r.get("sources")]
        rej["no_sources"] += len(rows[k]) - len(ok)
        ok = [{n: r.get(n) for n in sch.names} for r in ok]
        assert all(len(r["sources"]) > 0 and all(x["source"] and x["url"] and x["fetched_at"] for x in r["sources"]) for r in ok), "sources missing"
        pq.write_table(pa.Table.from_pylist(ok, schema=sch), out / f"{k}.parquet")
        counts[k] = len(ok)
    return {"rows": counts, "rejected": rej, "dir": str(out.relative_to(ARROW_LAKE.parents[1]))}
