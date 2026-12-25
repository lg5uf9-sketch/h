"""Sim 7 pipeline. Stages: judge (stop/continue) -> fetch -> clean -> embed+BM25 retrieval -> fill -> verify -> loop (max 3) -> publish.
Agents: Startup Judge (31B or 26B), Filler (26B or 31B), Verifier (the other family/size). Code only fetches, cleans,
retrieves, checks that quotes exist in the stored page, and applies the gate. Code never sets a confidence threshold."""
import hashlib, html, json, math, re, time, urllib.request, urllib.error
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from . import gemma

CONDITIONS = {
    "A": dict(filler="26b", judge="31b", verifier="31b", scaffold=False, dual=False),
    "B": dict(filler="26b", judge="31b", verifier="31b", scaffold=False, dual=True),
    "C": dict(filler="26b", judge="31b", verifier="31b", scaffold=True, dual=True),
    "D": dict(filler="31b", judge="26b", verifier="26b", scaffold=True, dual=True),
}
ATTRS = {
    "founded_year": "The year the company itself names as its founding year.",
    "hq_location": "The city the company gives as its headquarters.",
    "hq_country": "The country of the headquarters.",
    "team_size": "The most recent headcount stated on a page (a number).",
    "industry": "The category the company uses to describe itself, first on the homepage.",
    "funding_stage": "The LATEST round explicitly named on a source (e.g. Seed, Series A). Unknown if several rounds are combined.",
    "total_funding_usd": "The total publicly stated funding, in USD with the amount as written.",
    "founder_names": "The founders named on the company's own pages, as written there.",
    "lead_founder": "The first-named founder or the founder named as CEO on the company's page.",
    "lead_founder_role": "The title the page gives the lead founder.",
    "linkedin_url": "The company's LinkedIn company URL linked from its own page or profile.",
    "accelerator_batch": "The accelerator batch the company's profile states (for example W21).",
}
CORE = ["founded_year", "hq_location", "hq_country", "team_size", "industry", "funding_stage", "total_funding_usd", "founder_names"]

FEW_SHOT = """Examples (synthetic, for calibration only):
1. "We help law firms with paid consulting; billed by the hour." -> sells_services yes, has_product no, funding no -> agency
2. "Acme is an API for sending invoices. Seed round of $4M led by a16z." -> product yes, funding yes -> startup
3. "Northwind Partners holds stakes in portfolio companies via a single SPV." -> product no, funding yes -> spv_fund
4. "Our platform, used by 2,000 companies, closed a Series C of $80M and is hiring 40 engineers in three countries." -> scaleup
5. "Founded in 1998, our accounting software is subscribed by 30,000 businesses; we have not raised outside capital." -> established_saas
6. "Studio that designs brand identities for clients." -> agency
7. "Lattice Labs ships an open-source model router; it raised a $1.5M pre-seed." -> startup
8. "Venture fund investing in climate tech; see our portfolio." -> spv_fund
9. "We build software for logistics and have a product in beta, self-funded so far." -> startup (bootstrapped, lower confidence)
10. "A marketing consultancy with a retainer model and a small SaaS dashboard used internally only." -> agency
"""

JUDGE_SCHEMA = {"type": "OBJECT", "properties": {
    "sells_services": {"type": "BOOLEAN"}, "has_product": {"type": "BOOLEAN"},
    "has_outside_funding": {"type": "BOOLEAN"},
    "category": {"type": "STRING", "enum": ["startup", "scaleup", "established_saas", "agency", "spv_fund", "unclear"]},
    "reasoning": {"type": "STRING"}, "signals_used": {"type": "ARRAY", "items": {"type": "STRING"}}},
    "required": ["category", "reasoning", "signals_used"]}
JUDGE_SCHEMA_PLAIN = {"type": "OBJECT", "properties": {
    "category": {"type": "STRING", "enum": ["startup", "scaleup", "established_saas", "agency", "spv_fund", "unclear"]},
    "reasoning": {"type": "STRING"}, "signals_used": {"type": "ARRAY", "items": {"type": "STRING"}}},
    "required": ["category", "reasoning", "signals_used"]}
FILL_SCHEMA = {"type": "OBJECT", "properties": {
    "value": {"type": "STRING", "nullable": True}, "quote": {"type": "STRING"},
    "chunk_id": {"type": "STRING"}, "declared_unknown": {"type": "BOOLEAN"}},
    "required": ["declared_unknown", "quote", "chunk_id"]}
VERIFY_SCHEMA = {"type": "OBJECT", "properties": {
    "verdict": {"type": "STRING", "enum": ["supported", "insufficient", "contradicted"]},
    "counterfactual_still_supports": {"type": "BOOLEAN"},
    "confidence": {"type": "NUMBER"}, "reasoning": {"type": "STRING"},
    "instructions": {"type": "STRING"}, "missing_evidence": {"type": "STRING"}},
    "required": ["verdict", "reasoning", "instructions", "missing_evidence"]}

UA = {"User-Agent": "Mozilla/5.0 (Sim7 research bench)"}


def fetch(url, timeout=40):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", "replace")
            return {"url": url, "status": r.status, "body": body, "sha": hashlib.sha256(body.encode()).hexdigest(),
                    "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "live": True}
    except urllib.error.HTTPError as e:
        return {"url": url, "status": e.code, "body": "", "sha": None, "fetched_at": None, "live": True}
    except Exception as e:
        return {"url": url, "status": str(e)[:40], "body": "", "sha": None, "fetched_at": None, "live": True}


def clean(raw):
    t = re.sub(r"(?is)<(script|style|svg|noscript)[^>]*>.*?</\1>", " ", raw)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = html.unescape(t)
    return re.sub(r"\s+", " ", t).strip()


def chunks_of(text, size=700, step=600):
    out, seen = [], set()
    for i in range(0, max(1, len(text)), step):
        c = text[i:i + size].strip()
        h = hashlib.sha256(c.encode()).hexdigest()
        if len(c) > 80 and h not in seen:
            seen.add(h); out.append(c)
    return out


def _tok(s):
    return re.findall(r"[a-z0-9$]+", s.lower())


def bm25_rank(query, docs):
    q = set(_tok(query)); N = len(docs); avg = sum(len(d) for d in docs) / max(1, N)
    df = Counter(w for d in docs for w in set(d))
    scores = []
    for d in docs:
        tf = Counter(d); s = 0.0
        for w in q:
            if w in tf:
                idf = math.log(1 + (N - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * tf[w] * 2.2 / (tf[w] + 1.2 * (0.25 + 0.75 * len(d) / avg))
        scores.append(s)
    return sorted(range(N), key=lambda i: -scores[i])


def cos(a, b):
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb or 1)


QCACHE = {}


class Company:
    def __init__(self, c):
        self.id, self.name, self.url = c["id"], c["name"], c["url"]
        self.pages, self.chunks, self.vecs = [], [], []

    def gather(self):
        base = self.url.rstrip("/")
        urls = [base, base + "/about", base + "/careers", f"https://www.ycombinator.com/companies/{self.id}"]
        with ThreadPoolExecutor(4) as ex:
            self.pages = list(ex.map(fetch, urls))
        for p in self.pages:
            if p["status"] == 200:
                txt = clean(p["body"])
                for c in chunks_of(txt):
                    self.chunks.append({"text": c, "url": p["url"], "fetched_at": p["fetched_at"], "sha": p["sha"]})
        if self.chunks:
            self.vecs = gemma.embed([c["text"] for c in self.chunks])

    def retrieve(self, query, k=8):
        if not self.chunks:
            return []
        bm = bm25_rank(query, [_tok(c["text"]) for c in self.chunks])
        qv = QCACHE.get(query)
        if qv is None:
            qv = QCACHE[query] = gemma.embed([query], task="RETRIEVAL_QUERY")[0]
        dense = sorted(range(len(self.chunks)), key=lambda i: -cos(qv, self.vecs[i]))
        fused = Counter()
        for rank, i in enumerate(bm[:30]): fused[i] += 1 / (60 + rank)
        for rank, i in enumerate(dense[:30]): fused[i] += 1 / (60 + rank)
        top = [i for i, _ in fused.most_common(k)]
        return [{"id": f"c{i}", **self.chunks[i]} for i in top]


def judge(co, cond, judge_model):
    home = next((p for p in co.pages[:1] if p["status"] == 200), None)
    yc = next((p for p in co.pages if "ycombinator" in p["url"] and p["status"] == 200), None)
    ctx = clean(home["body"])[:3000] if home else "(no homepage)"
    if yc:
        ctx += "\nYC profile: " + clean(yc["body"])[:1500]
    if cond["scaffold"]:
        q = ("Answer three yes/no questions first, from the text only:\n"
             "Q1 Does the company sell services (consulting, retainer, hours)?\n"
             "Q2 Does it have a product of its own (software, app, API)?\n"
             "Q3 Has it received outside investment funding (seed/Series)?\n"
             "Then assign a category: startup (product + funding, early), scaleup (product + funding + fast growth), "
             "established_saas (product, no recent funding, long operating history), agency (services, no product), "
             "spv_fund (holds stakes, no product), unclear (not enough evidence). Age is never a signal.\n" + FEW_SHOT)
        schema = JUDGE_SCHEMA
    else:
        q = ("Assign a category: startup, scaleup, established_saas, agency, spv_fund, or unclear. "
             "Give 2-4 sentences of reasoning. Age is never a signal.\n" + FEW_SHOT)
        schema = JUDGE_SCHEMA_PLAIN
    prompt = f"Company: {co.name} ({co.url})\n\n{ctx}\n\n{q}"
    return gemma.generate_json(judge_model, prompt, schema)


def build_fill_prompt(co, attr, chunks, instructions=None):
    cs = "\n".join(f"[{c['id']}] (from {c['url']}) {c['text']}" for c in chunks)
    extra = f"\nA reviewer found the previous attempt unsupported. Follow these instructions:\n{instructions}\n" if instructions else ""
    return (f"Company: {co.name}\nAttribute: {attr} — {ATTRS[attr]}\n"
            "Use ONLY the excerpts below. Do not use your own knowledge. "
            "Return the value, the exact quote copied from one excerpt (verbatim), and that excerpt's id. "
            "If no excerpt states the value, return value null, declared_unknown true, and quote empty.\n"
            f"{extra}\nExcerpts:\n{cs}")


def build_verify_prompt(co, attr, value, quote, chunk, cond):
    q = (f"Company: {co.name}\nAttribute: {attr} — {ATTRS[attr]}\nClaimed value: {value}\nQuote: \"{quote}\"\n"
         f"Source excerpt (from {chunk['url']}): {chunk['text']}\n\n"
         "Be skeptical. What is WRONG with this quote as support for the claimed value for THIS company? "
         "Is it stale, incomplete, about another entity, or contradicted elsewhere? "
         "verdict: supported only if the quote states the value for this company; insufficient if not; contradicted if it says otherwise.\n")
    if cond["dual"]:
        q += ("Counterfactual test: if the company name were replaced by another company in the same industry, "
              "would this quote still support the same value? Set counterfactual_still_supports accordingly.\n")
    q += "If verdict is insufficient, give concrete next steps in instructions (which page or search to try) and what is missing."
    return q


def find_chunk(co, chunk_id, quote):
    for c in co.chunks_for_run:
        if c["id"] == chunk_id:
            return c
    return None


def norm_ws(s):
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip()


def fill_attribute(co, attr, cond, verifier_log, max_loops=3):
    instructions = None
    query = ATTRS[attr]
    for loop in range(1, max_loops + 1):
        chunks = co.retrieve(query if not instructions else f"{attr} {instructions}")
        if not chunks:
            break
        co.chunks_for_run = chunks
        fill = gemma.generate_json(cond["filler"], build_fill_prompt(co, attr, chunks, instructions), FILL_SCHEMA)
        if fill.get("declared_unknown") or not fill.get("value"):
            return {"status": "declared_unknown", "loops": loop}
        ch = next((c for c in chunks if c["id"] == fill.get("chunk_id")), None)
        quote_ok = bool(ch) and norm_ws(fill.get("quote")) != "" and norm_ws(fill["quote"]) in norm_ws(ch["text"])
        if not quote_ok:
            instructions = "The quote must be copied word for word from one excerpt that states the value."
            verifier_log.append({"attr": attr, "loop": loop, "gate": "quote_not_in_excerpt"})
            continue
        v = gemma.generate_json(cond["verifier"], build_verify_prompt(co, attr, fill["value"], fill["quote"], ch, cond), VERIFY_SCHEMA)
        verdict = v.get("verdict")
        if verdict == "supported" and cond["dual"] and v.get("counterfactual_still_supports"):
            verdict = "insufficient"
            v["instructions"] = v.get("instructions") or "The quote is not specific to this company; find a page naming it."
        verifier_log.append({"attr": attr, "loop": loop, "verdict": verdict, "confidence": v.get("confidence"),
                             "reasoning": v.get("reasoning", "")[:300]})
        if verdict == "supported":
            return {"status": "claim", "value": fill["value"], "quote": fill["quote"], "url": ch["url"],
                    "fetched_at": ch["fetched_at"], "loops": loop, "confidence": v.get("confidence"), "verdict": "supported"}
        if verdict == "contradicted":
            return {"status": "conflict", "value": fill["value"], "quote": fill["quote"], "url": ch["url"],
                    "reasoning": v.get("reasoning", ""), "loops": loop}
        instructions = v.get("instructions") or v.get("missing_evidence") or "Find a page that states the value."
    return {"status": "unsure", "loops": max_loops}


def run_company(co, cond, judge_model_key):
    co.gather()
    jd = judge(co, cond, judge_model_key)  # the judge reads the fetched homepage and profile
    out = {"judgment": jd, "claims": [], "unsure": [], "conflicts": [], "verifier_log": []}
    if jd["category"] in ("agency", "spv_fund", "unclear"):
        return out
    for attr in cond.get('attrs', CORE):
        r = fill_attribute(co, attr, cond_all[cond["_name"]], out["verifier_log"])
        if r["status"] == "declared_unknown":
            out.setdefault("declared_unknown", []).append(attr)
        elif r["status"] == "claim":
            out["claims"].append({"attr": attr, **r})
        elif r["status"] == "conflict":
            out["conflicts"].append({"attr": attr, **r})
        elif r["status"] == "unsure":
            out["unsure"].append({"attr": attr, **r})
    return out


cond_all = {}


def run(companies, cond_name, workers=2, on_progress=None):
    cond = dict(CONDITIONS[cond_name], _name=cond_name, attrs=CORE)
    cond_all[cond_name] = cond
    objs = [Company(c) for c in companies]

    def work(co):
        try:
            res = run_company(co, cond, cond["judge"])
        except Exception as e:  # keep the run going; the company is recorded as failed
            res = {"error": f"{type(e).__name__}: {str(e)[:200]}", "claims": [], "unsure": [], "conflicts": [], "verifier_log": []}
        res["id"] = co.id
        res["pages"] = [{k: p[k] for k in ("url", "status", "fetched_at", "sha")} for p in co.pages]
        if on_progress: on_progress(co.id)
        return res

    with ThreadPoolExecutor(workers) as ex:
        results = list(ex.map(work, objs))
    return results
