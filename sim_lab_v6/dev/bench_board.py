"""Dev-only bench: who owns this job board? 5 true boards of dev companies + 10 made-up collisions (same name, another dev company's text)."""
import re, time
from .bench_filler import *
X = {"chat_template_kwargs": {"enable_thinking": False}}
if __name__ == "__main__":
    import sys
    from .. import clean, sources as src
    from ..pipeline import Run
    cond = sys.argv[1] if len(sys.argv) > 1 else "B"
    db = DB(); rid = db.one("SELECT run_id r FROM runs ORDER BY started_at DESC LIMIT 1")["r"]
    R = Run([{"id": s, "name": s.title(), "url": f"https://{d}"} for s, d in (("resend", "resend.com"), ("casco", "casco.com"), ("comena", "comena.ai"), ("webflow", "webflow.com"), ("instrument", "www.instrument.com"))], cond, 0, str(rid))
    data = {}
    for c in R.ctx:
        c.entity_id = str(db.one("SELECT id FROM entities WHERE run_id=%s AND seed_id=%s", (rid, c.id))["id"])
        src.fetch(R.net, c, "website"); src.fetch(R.net, c, "website_careers")
        s, p = src.fetch(R.net, c, "ats")[0]
        data[c.id] = (c, R.known(c), clean.to_text("ats", p.body), src.slug_of(p.url), s)
    ids = list(data); pairs = [(a, a) for a in ids] + [(a, ids[(i + k) % 5]) for i, a in enumerate(ids) for k in ((1, 2, 3) if cond == "B" else (1,))]
    t = time.time(); ok = [0, 0]; n = [0, 0]
    for a, b in pairs:
        c, known, _, _, _ = data[a]; own = a == b
        txt = data[b][2] if own else re.sub(data[b][0].name + r"(?!\.)", c.name, data[b][2], flags=re.I)
        r = R.judge.board(c, known, data[b][4], txt, data[b][3]); good = r["board_verified"] == own; ok[not own] += good; n[not own] += 1
        if own or not good: print(a, "<-", b, "OK" if good else "WRONG", r["domain_match"], r["board_company"][:110])
    print(f"{cond}: true boards kept {ok[0]}/{n[0]}, made-up collisions caught {ok[1]}/{n[1]}, {time.time()-t:.0f}s")
