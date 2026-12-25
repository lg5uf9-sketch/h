"""Dev-only bench: weak Filler prompt/schema variants on dev companies (never the test set)."""
import json, re, subprocess, sys, time, os
import httpx
from ..config import ATTRIBUTES, CACHE
from ..db import DB
from ..embed import Embedder
from ..agents.base import *
from ..agents.skill import prompt
GOLD = {"resend": {"founded_year": "2023", "hq_location": "San Francisco", "hq_country": None, "team_size": "45|46", "industry": "email", "funding_stage": "Series A", "total_funding_usd": "18", "founder_names": "Zeno Rocha|Bu Kinoshita"},
        "comena": {"founded_year": "2025", "hq_location": "Munich", "hq_country": "Germany", "team_size": "8", "industry": "distribut|manufactur|order", "funding_stage": None, "total_funding_usd": None, "founder_names": "Almo Sutedjo|Jiehua Wu"}}
YEAR, NUM, MONEY = r"^(19|20)[0-9][0-9]$", r"^[0-9][0-9,]{0,6}$", r"^(US)?[$€£]?[0-9][0-9.,]{0,12} ?(K|M|B|k|m|b|thousand|million|billion)?$"
STAGES = ["Pre-Seed", "Seed", "Series A", "Series B", "Series C", "Series D", "Series E", "Series F or later", "Bootstrapped"]
TYPED = {"founded_year": {"type": "string", "pattern": YEAR}, "team_size": {"type": "string", "pattern": NUM}, "total_funding_usd": {"type": "string", "pattern": MONEY}, "funding_stage": E(STAGES), "founder_names": S(90), "industry": S(50), "hq_location": S(40), "hq_country": S(30)}

def evidence(run_like, k=4):
    db = DB(); r = db.one("SELECT run_id r FROM runs WHERE run_id::text LIKE %s", (run_like + "%",))["r"]
    emb = Embedder(db, r); qs = dict(zip(ATTRIBUTES, emb.embed([q for _, q in ATTRIBUTES.values()]))); out = []
    for s in GOLD:
        e = db.one("SELECT id FROM entities WHERE run_id=%s AND seed_id=%s", (r, s))["id"]
        for a in ATTRIBUTES:
            rows = db.q("SELECT source, url, text FROM chunks WHERE run_id=%s AND entity_id=%s ORDER BY emb <=> %s::vector LIMIT %s", (r, e, qs[a], k))
            out.append((s, a, [Line(t, x["url"], x["source"]) for x in rows for t in x["text"].split("\n")]))
    return out

def ask(port, sys_, user, schema, extra={}):
    b = {"messages": [{"role": "system", "content": sys_}, {"role": "user", "content": user}], "temperature": 0, "max_tokens": 110, "cache_prompt": True, "response_format": {"type": "json_schema", "json_schema": {"name": "o", "schema": schema}}, **extra}
    r = httpx.post(f"http://127.0.0.1:{port}/v1/chat/completions", json=b, timeout=200).json()
    try: return json.loads(r["choices"][0]["message"]["content"])
    except Exception: return {}

def v_base(port, s, a, ls, x):
    t, ids = render(ls); return ask(port, prompt("filler", "field"), f"Company: {s}\nField: {a}: {ATTRIBUTES[a][0]}.\n{t}", {"anyOf": [obj(line=E(ids), value=S(120)), obj(line=E(["none"]), value=E([""]))]}, x), ids
def v_typed(port, s, a, ls, x):
    t, ids = render(ls); return ask(port, prompt("filler", "field"), f"Company: {s}\n{t}\nField: {a}: {ATTRIBUTES[a][0]}.", {"anyOf": [obj(line=E(ids), value=TYPED[a]), obj(line=E(["none"]), value=E([""]))]}, x), ids
Q = {"founded_year": "In which year was {} founded?", "hq_location": "In which city is {} based?", "hq_country": "In which country is {} based?", "team_size": "How many employees does {} have?", "industry": "Which industry does {} work in?",
     "funding_stage": "Which funding round did {} raise last?", "total_funding_usd": "How much money did {} raise from investors?", "founder_names": "Who founded {}?"}
SYS2 = 'Answer the question about the company using only the numbered lines. First give the answer, then the line that says it. If the lines do not say it, answer {"value":"","line":"none"}.'
def v_question(port, s, a, ls, x):
    t, ids = render(ls); return ask(port, SYS2, f"{t}\n\nQuestion: {Q[a].format(s.title())}", {"anyOf": [obj(value=TYPED[a], line=E(ids)), obj(value=E([""]), line=E(["none"]))]}, x), ids
def v_two(port, s, a, ls, x):
    """two short steps: which line answers it; then read the value from that one line"""
    t, ids = render(ls); q = Q[a].format(s.title())
    l = ask(port, "Which numbered line answers the question? Reply with its id, or none if no line answers it.", f"{t}\n\nQuestion: {q}", obj(line=E([*ids, "none"])), x).get("line")
    if l not in ids: return {"line": "none", "value": ""}, ids
    r = ask(port, "Read the answer from the text. Copy it exactly. If the text does not say it, leave value empty.", f'Text: "{ids[l].text}"\nQuestion: {q}', {"anyOf": [obj(value=TYPED[a]), obj(value=E([""]))]}, x)
    return ({"line": l, "value": r.get("value", "")} if r.get("value") else {"line": "none", "value": ""}), ids

def locate(value, lines, attr):
    """Code finds the literal line that contains the agent's value."""
    n = lambda t: re.sub(r"[^a-z0-9$€£.]+", " ", t.lower()).strip()
    v = n(value).strip("$€£ ")
    return [l for l in lines if v and re.search(rf"(?<![a-z0-9.]){re.escape(v)}(?![a-z0-9])", n(l.text))]
def score2(name, port, ev, x={}, k=99, show=True, sysp=SYS2):
    ok = unk = wrong = hint = 0; t = time.time(); rows = []
    for s, a, ls in ev:
        txt, ids = render(ls[:k])
        v = str(ask(port, sysp, f"{txt}\n\nQuestion: {Q[a].format(s.title())}", obj(value=TYPED[a]), x).get("value") or "")
        L = locate(v, ids.values(), a); g = GOLD[s][a]
        if not L: res = "HINT"; hint += 1; unk += g is None
        elif g and re.search(g, v, re.I): res = "OK" ; ok += 1
        else: res = "WRONG"; wrong += 1
        rows.append(f"{s[:3]}.{a}={v[:30]}[{res}{len(L)}|{L[0].text[:40] if L else ''}]")
    print(f"{name:30} correct {ok}/13 ungrounded→hint {hint} wrong {wrong} {time.time()-t:.0f}s"); print("   ", " ".join(rows)) if show else None
SYS3 = "Answer the question about the company using only the numbered lines. Copy the answer exactly as it is written in a line. Give a short answer."
def score(name, port, fn, ev, x={}, show=False):
    ok = unk = wrong = 0; t = time.time(); rows = []
    for s, a, ls in ev:
        r, ids = fn(port, s, a, ls, x); v, l = str(r.get("value") or ""), ids.get(r.get("line")); g = GOLD[s][a]
        if not v or l is None: res = "UNK-ok" if g is None else "unk"; unk += g is None
        elif g and re.search(g, v, re.I) and re.search(g, l.text, re.I): res = "OK"; ok += 1
        else: res = "WRONG"; wrong += 1
        rows.append(f"{s[:3]}.{a}={v[:38]}[{res}]")
    print(f"{name:34} correct {ok}/13 honest-unknown {unk}/3 wrong {wrong}  {time.time() - t:.0f}s"); 
    if show: print("    " + " ".join(rows))
