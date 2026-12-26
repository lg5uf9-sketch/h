"""Sim 7 pipeline. Stages: judge (stop/continue) -> fetch -> clean -> embed+BM25 retrieval -> fill -> verify -> loop (max 3) -> publish.
Agents: Startup Judge, Filler and Verifier use the two Flash-Lite roles F (gemini-3.1-flash-lite) and V (gemini-3.5-flash-lite); the Filler and Verifier are always different models. Code only fetches, cleans,
retrieves, checks that quotes exist in the stored page, and applies the gate. Code never sets a confidence threshold."""
import hashlib, html, json, math, re, time, urllib.request, urllib.error
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from . import gemma

CONDITIONS = {
    "A": dict(filler="F", judge="V", verifier="V", scaffold=False, dual=False),
    "B": dict(filler="F", judge="V", verifier="V", scaffold=False, dual=True),
    "C": dict(filler="F", judge="V", verifier="V", scaffold=True, dual=True),
    "D": dict(filler="V", judge="F", verifier="F", scaffold=True, dual=True),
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


class Company:
    def __init__(self, c):
        self.id, self.name, self.url = c["id"], c["name"], c["url"]
        self.pages, self.chunks, self.vecs = [], [], []

    def gather(self):
        base = (self.url or "").rstrip("/")
        urls = [base, base + "/about", base + "/careers"] if base else []
        urls.append(f"https://www.ycombinator.com/companies/{self.id}")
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
        qv = gemma.embed([query], task="RETRIEVAL_QUERY")[0]
        dense = sorted(range(len(self.chunks)), key=lambda i: -cos(qv, self.vecs[i]))
        fused = Counter()
        for rank, i in enumerate(bm[:30]): fused[i] += 1 / (60 + rank)
        for rank, i in enumerate(dense[:30]): fused[i] += 1 / (60 + rank)
        top = [i for i, _ in fused.most_common(k)]
        return [{"id": f"c{i}", **self.chunks[i]} for i in top]


def judge(co, cond, judge_role):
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
    return gemma.generate_json(judge_role, prompt, schema)


FILL_SCHEMA = {"type": "OBJECT", "properties": {"items": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "attr": {"type": "STRING"}, "value": {"type": "STRING", "nullable": True}, "quote": {"type": "STRING"},
    "chunk_id": {"type": "STRING"}, "declared_unknown": {"type": "BOOLEAN"}},
    "required": ["attr", "declared_unknown", "quote", "chunk_id"]}}}, "required": ["items"]}
VERIFY_SCHEMA = {"type": "OBJECT", "properties": {"items": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "attr": {"type": "STRING"}, "verdict": {"type": "STRING", "enum": ["supported", "insufficient", "contradicted"]},
    "counterfactual_still_supports": {"type": "BOOLEAN"}, "confidence": {"type": "NUMBER"},
    "reasoning": {"type": "STRING"}, "instructions": {"type": "STRING"}, "missing_evidence": {"type": "STRING"}},
    "required": ["attr", "verdict", "reasoning", "instructions", "missing_evidence"]}}}, "required": ["items"]}


def norm_ws(s):
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip()


def build_fill_prompt(co, todo, excerpts, instructions):
    parts = [f"Company: {co.name}.",
             "For EACH attribute below, use ONLY its excerpts. Do not use your own knowledge.",
             "Return one item per attribute: the value, the quote copied word for word from one excerpt of THAT attribute, and that excerpt's id.",
             "If no excerpt states the value, return declared_unknown true, value null and an empty quote."]
    for a in todo:
        extra = f"\n  Reviewer instructions: {instructions[a]}" if instructions.get(a) else ""
        parts.append(f"\nAttribute {a} — {ATTRS[a]}{extra}")
        for c in excerpts[a]:
            parts.append(f"  [{c['id']}] (from {c['url']}) {c['text']}")
    return "\n".join(parts)


def build_verify_prompt(co, items, cond):
    parts = [f"Company: {co.name}.",
             "For each item, read the quote and its source excerpt. Be skeptical: what is WRONG with this quote as support "
             "for the claimed value for THIS company? Is it stale, about another entity, incomplete, or contradicted elsewhere? "
             "verdict: supported only if the quote states the value for this company; insufficient if not; contradicted if it says otherwise. "
             "If insufficient, give concrete next steps in instructions (which page or search to try)."]
    if cond["dual"]:
        parts.append("Counterfactual test per item: if the company name were replaced by another company in the same industry, "
                     "would the quote still support the same value? Set counterfactual_still_supports.")
    for it in items:
        parts.append(f"\nItem {it['attr']} — {ATTRS[it['attr']]}\n  Claimed value: {it['value']}\n  Quote: \"{it['quote']}\"\n"
                     f"  Source excerpt (from {it['url']}): {it['text']}")
    return "\n".join(parts)


def fill_company(co, cond, attrs):
    """Batched fill/verify loop for one company. Returns claims, unsure, conflicts, declared, verifier_log."""
    out = {"claims": [], "unsure": [], "conflicts": [], "declared_unknown": [], "verifier_log": []}
    pending = list(attrs)
    instructions = {}
    for loop in range(1, 4):
        if not pending:
            break
        excerpts = {a: co.retrieve(a + " " + instructions.get(a, ""), k=5) for a in pending}
        by_id = {c["id"]: c for a in pending for c in excerpts[a]}
        if not by_id:
            break
        fill = gemma.generate_json(cond["filler"], build_fill_prompt(co, pending, excerpts, instructions), FILL_SCHEMA)
        checked, next_pending = [], []
        seen = set()
        for it in fill.get("items", []):
            a = it.get("attr")
            if a not in pending or a in seen:
                continue
            seen.add(a)
            if it.get("declared_unknown") or not it.get("value"):
                out["declared_unknown"].append(a); continue
            ch = by_id.get(it.get("chunk_id"))
            ok = bool(ch) and bool(norm_ws(it.get("quote"))) and norm_ws(it["quote"]) in norm_ws(ch["text"]) and ch in excerpts.get(a, [])
            if not ok:
                instructions[a] = "The quote must be copied word for word from one excerpt that states the value."
                out["verifier_log"].append({"attr": a, "loop": loop, "gate": "quote_not_in_excerpt"})
                next_pending.append(a); continue
            checked.append({"attr": a, "value": it["value"], "quote": it["quote"], "chunk": ch, "url": ch["url"], "text": ch["text"]})
        for a in pending:
            if a not in seen:
                next_pending.append(a)
        if checked:
            ver = gemma.generate_json(cond["verifier"], build_verify_prompt(co, checked, cond), VERIFY_SCHEMA)
            vmap = {v.get("attr"): v for v in ver.get("items", [])}
            for it in checked:
                v = vmap.get(it["attr"], {"verdict": "insufficient", "instructions": "Re-check the page for this attribute."})
                verdict = v.get("verdict")
                if verdict == "supported" and cond["dual"] and v.get("counterfactual_still_supports"):
                    verdict = "insufficient"
                    v["instructions"] = v.get("instructions") or "The quote is not specific to this company; find a page naming it."
                out["verifier_log"].append({"attr": it["attr"], "loop": loop, "verdict": verdict,
                                            "confidence": v.get("confidence"), "reasoning": (v.get("reasoning") or "")[:300]})
                if verdict == "supported":
                    out["claims"].append({"attr": it["attr"], "value": it["value"], "quote": it["quote"], "url": it["url"],
                                          "fetched_at": it["chunk"]["fetched_at"], "loops": loop,
                                          "confidence": v.get("confidence"), "verdict": "supported"})
                elif verdict == "contradicted":
                    out["conflicts"].append({"attr": it["attr"], "value": it["value"], "quote": it["quote"], "url": it["url"],
                                             "reasoning": v.get("reasoning", ""), "loops": loop})
                else:
                    instructions[it["attr"]] = v.get("instructions") or v.get("missing_evidence") or "Find a page that states the value."
                    next_pending.append(it["attr"])
        pending = [a for a in dict.fromkeys(next_pending) if a not in {c["attr"] for c in out["claims"]} | {c["attr"] for c in out["conflicts"]} | set(out["declared_unknown"])]
    for a in pending:
        out["unsure"].append({"attr": a, "status": "unsure", "loops": 3})
    return out


def run_company(co, cond, judge_role):
    co.gather()
    jd = judge(co, cond, judge_role)
    out = {"judgment": jd, "claims": [], "unsure": [], "conflicts": [], "declared_unknown": [], "verifier_log": []}
    if jd["category"] in ("agency", "spv_fund", "unclear"):
        return out
    got = fill_company(co, cond, cond.get("attrs", CORE))
    out.update(got)
    return out


def run(companies, cond_name, workers=2, on_progress=None):
    cond = dict(CONDITIONS[cond_name], _name=cond_name, attrs=CORE)
    objs = [Company(c) for c in companies]

    def work(co):
        try:
            res = run_company(co, cond, cond["judge"])
        except Exception as e:
            res = {"error": f"{type(e).__name__}: {str(e)[:200]}", "claims": [], "unsure": [], "conflicts": [], "declared_unknown": [], "verifier_log": []}
        res["id"] = co.id
        res["pages"] = [{k: p[k] for k in ("url", "status", "fetched_at", "sha")} for p in co.pages]
        if on_progress:
            on_progress(co.id)
        return res

    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(work, objs))
