"""Dev-only bench: weak Startup Judge variants on the dev companies of the last dev run."""
import sys, time
from .bench_filler import *
from ..pipeline import JUDGE_QUERIES
GOLDJ = {"resend": "startup|scaleup", "casco": "startup", "comena": "startup", "instrument": "agency", "fantasy": "agency", "webflow": "scaleup|established_saas", "dominari": "spv_fund"}
NAMES = {"dominari": "Dominari Master SPV QP LLC, Series III Anthropic"}
def ev_judge(rid=None):
    db = DB(); r = rid or db.one("SELECT run_id r FROM runs WHERE status='dev' ORDER BY started_at DESC LIMIT 1")["r"]; emb = Embedder(db, r); qs = emb.embed(list(JUDGE_QUERIES.values())); out = {}
    for s in GOLDJ:
        e = db.one("SELECT id FROM entities WHERE run_id=%s AND seed_id=%s", (r, s))["id"]; ls = []
        for x in db.q("SELECT source, url, text FROM chunks WHERE run_id=%s AND entity_id=%s AND ord=0 AND source IN ('yc','website','website_about','sec_form_d') ORDER BY id", (r, e)):
            ls += [Line(t, x["url"], x["source"]) for t in x["text"].split("\n")[:4 if x["source"] == "sec_form_d" else 2]]
        head = list(ls); per = {}
        for k, v in zip(JUDGE_QUERIES, qs):
            rows = db.q("SELECT source, url, text FROM chunks WHERE run_id=%s AND entity_id=%s ORDER BY emb <=> %s::vector LIMIT 2", (r, e, v))
            per[k] = [Line(t, x["url"], x["source"]) for x in rows for t in x["text"].split("\n")[:3]]; ls += per[k][:2]
        out[s] = (head, per, list({l.text: l for l in ls}.values()))
    return out
OPT = {"an early-stage company that builds its own product": "startup", "a large fast-growing company with its own product": "scaleup", "a mature profitable software company": "established_saas",
       "a design or consulting studio that works for client brands": "agency", "an investment fund or special purpose vehicle": "spv_fund", "a company that was acquired": "acquired", "a company that shut down": "dead"}
def j_options(port, s, h, per, ls, x):
    n = NAMES.get(s, s.title()); t = "\n".join(f"- {l.text[:220]}" for l in (h + ls)[:9])
    r = ask(port, "Read the lines and answer the question about the organisation.", f"{t}\n\nQuestion: What kind of organisation is {n}?", obj(answer=E(OPT)), x); return OPT.get(r.get("answer")), ""
def j_does(port, s, h, per, ls, x):
    n = NAMES.get(s, s.title()); t = "\n".join(f"- {l.text[:220]}" for l in (h + ls)[:9])
    r = ask(port, "Read the lines and answer the question about the organisation.", f"{t}\n\nQuestion: What does {n} do and who pays it? Then: what kind of organisation is it?", obj(does=S(120), answer=E(OPT)), x); return OPT.get(r.get("answer")), r.get("does")
SIG = {"client services": "Does {} do design or consulting projects for client brands?", "own product": "Does {} sell its own software or product?", "fund": "Is {} an investment fund?", "exit": "Was {} acquired by another company or shut down?", "funding": "Did {} raise a late round such as Series C or later?"}
def j_signals(port, s, h, per, ls, x):
    n = NAMES.get(s, s.title()); got = {}
    for k, q in SIG.items():
        t = "\n".join(f"- {l.text[:220]}" for l in list({l.text: l for l in h[:3] + per[k][:4]}.values()))
        got[k] = ask(port, "Answer yes or no. Use only the lines.", f"{t}\n\nQuestion: {q.format(n)}", obj(answer=E(["yes", "no"])), x).get("answer")
    t = "\n".join(f"- {l.text[:200]}" for l in h[:3]) + "\n" + "\n".join(f"- {SIG[k].format(n)} {v}" for k, v in got.items())
    r = ask(port, "Read the lines and answer the question about the organisation.", f"{t}\n\nQuestion: What kind of organisation is {n}?", obj(answer=E(OPT)), x); return OPT.get(r.get("answer")), "/".join(f"{k}:{v}" for k, v in got.items())
W = {"startup": "startup", "scaleup": "scaleup", "mature software company": "established_saas", "agency": "agency", "fund": "spv_fund", "acquired": "acquired", "closed": "dead"}
QW = 'Which word fits {} best? startup = small young company with its own product. scaleup = large company with its own product and late funding. mature software company = old, profitable. agency = studio or consultancy working for clients. fund = pooled investment vehicle. acquired = now owned by another company. closed = shut down.'
def j_free(port, s, h, per, ls, x):
    n = NAMES.get(s, s.title()); t = "\n".join(f"- {l.text[:220]}" for l in (h + ls)[:9])
    d = ask(port, "Read the lines and answer the question about the organisation in one sentence.", f"{t}\n\nQuestion: What does {n} do?", obj(answer=S(160)), x).get("answer")
    r = ask(port, "Answer with one of the given words.", f"{d}\n\n{QW.format(n)}", obj(answer=E(W)), x); return W.get(r.get("answer")), d
def j_words(port, s, h, per, ls, x):
    n = NAMES.get(s, s.title()); t = "\n".join(f"- {l.text[:220]}" for l in (h + ls)[:9])
    r = ask(port, "Read the lines and answer the question about the organisation.", f"{t}\n\n{QW.format(n)}", obj(does=S(120), answer=E(W)), x); return W.get(r.get("answer")), r.get("does")
SHOT = [("Bright Oak designs campaigns and websites for Nike and other brands", "agency"), ("Rowan Fund II LP is a pooled investment vehicle", "fund"), ("Tally (YC S24) builds an API that automates invoices, 6 people", "startup"), ("Orbit runs a cloud data platform, raised a Series E and has 900 employees", "scaleup"), ("Pagewell has sold help-desk software since its first version and is profitable", "mature software company"), ("Nimbus is now part of Oracle after the acquisition closed", "acquired")]
def j_shot(port, s, h, per, ls, x, cut=6):
    n = NAMES.get(s, s.title()); d = " | ".join(l.text[:170] for l in (h + ls)[:cut])
    r = ask(port, "Say what kind of organisation the text describes. " + " ".join(f'Text: "{a}" -> {{"answer":"{b}"}}' for a, b in SHOT), f'Text: "{n}: {d}"', obj(answer=E(W)), x); return W.get(r.get("answer")), ""
def j_does_shot(port, s, h, per, ls, x):
    n = NAMES.get(s, s.title()); t = "\n".join(f"- {l.text[:220]}" for l in (h + ls)[:9])
    d = ask(port, "Read the lines and answer the question about the organisation in one sentence.", f"{t}\n\nQuestion: What does {n} do, for whom, and how is it funded?", obj(answer=S(200)), x).get("answer")
    r = ask(port, "Say what kind of organisation the text describes. " + " ".join(f'Text: "{a}" -> {{"answer":"{b}"}}' for a, b in SHOT), f'Text: "{d}"', obj(answer=E(W)), x); return W.get(r.get("answer")), d
if __name__ == "__main__":
    ev = ev_judge()
    for nm, port, x in (("LFM2", 8101, {}), ("Qwen", 8102, {"chat_template_kwargs": {"enable_thinking": False}})):
        for fn in (j_free, j_words, j_shot, j_does_shot):
            t = time.time(); res = {s: fn(port, s, *e, x) for s, e in ev.items()}
            print(f"{nm} {fn.__name__}: {sum(bool(re.search(GOLDJ[s], str(v[0]))) for s, v in res.items())}/7 {time.time()-t:.0f}s"); print("   ", {s: v for s, v in res.items()})
