"""Scores one finished run against the frozen test set. Reads the database, opens cited pages again over HTTP, calls no model."""
from __future__ import annotations
import json, re, statistics as st
from concurrent.futures import ThreadPoolExecutor
from . import clean
from .arrow_writer import COUNTRY, money
from .config import CONTINUE_CATEGORIES
from .net import Net

CORE = ["founded_year", "hq_location", "hq_country", "team_size", "industry", "funding_stage", "total_funding_usd", "founder_names"]
AGE = re.compile(r"\b(age|old|founded|founding year|domain registration|rdap)\b", re.I)


def amounts(g):
    out = [money(g["value"])]
    for a in g.get("accept") or []:
        if re.fullmatch(r"[\d.]+", a):
            out.append(int(float(a) * 1e6))
        elif "?" not in a:
            out.append(money(a))
    return [x for x in out if x]


def match(field, got, g):
    """Is this published value right? Numbers are compared as numbers, texts by the wordings listed in the gold file."""
    v, got = str(g["value"]), str(got)
    if field == "total_funding_usd":
        m = money(got)
        if m is None or (re.search(r"[€£]", got) and "$" in v and not any(str(a) in got for a in g.get("accept") or [])):
            return False
        return any(abs(m - x) <= 0.03 * x for x in amounts(g))
    if field in ("founded_year", "team_size"):
        n = re.findall(r"\d[\d,]*", got)
        ok = [v.replace(",", ""), *[a.replace(",?", "") for a in g.get("accept") or []]]
        return bool(n) and n[0].replace(",", "") in [re.sub(r"\D", "", o) for o in ok]
    if field == "funding_stage":
        k = lambda t: re.sub(r"\b(round|stage|funding)\b|[^a-z]", "", t.lower())
        return k(got) == k(v)
    if field == "hq_country" and COUNTRY.get(re.sub(r"[^a-zü ]", "", got.lower()).strip()) == COUNTRY.get(v.lower(), ""):
        return True
    if field == "founder_names":                          # every person named must be a founder, naming only some of them is fine
        tok = lambda n: set(re.findall(r"[^\W\d_]+", n.lower()))
        real = [tok(n) for n in [*v.split(","), *(g.get("accept") or [])]]
        mine = [tok(n) for n in re.split(r",| and |&|;", got) if tok(n)]
        same = lambda n, r: len([a for a in n if any(a == b or (min(len(a), len(b)) == 1 and a[0] == b[0]) for b in r)]) >= 2 or n == r      # "Henry K." is "Henry Kwan"
        return bool(mine) and all(any(same(n, r) for r in real) for n in mine)
    alts = [re.escape(v), *(g.get("accept") or [])]
    return any(re.search(a if a.endswith(r"\b") else a, got, re.I if not a.isupper() else 0) for a in alts)


def evaluate(db, run_id, companies=None, gold=None, ideal=None, check_live=True):
    q = lambda s, *a: db.q(s, (run_id, *a))
    ents = {e["seed_id"]: e for e in q("SELECT * FROM entities WHERE run_id=%s AND kind='company'")}
    by = lambda rows: {k: [r for r in rows if r["entity_id"] == k] for k in {r["entity_id"] for r in rows}}
    claims, unsure, gen = by(q("SELECT * FROM claims WHERE run_id=%s")), by(q("SELECT * FROM unsure_claims WHERE run_id=%s")), by(q("SELECT * FROM generated_content WHERE run_id=%s"))
    loops = q("SELECT entity_id, attribute, max(loop_index) n FROM feedback_loops WHERE run_id=%s GROUP BY 1,2")
    detail, tally = {}, {k: 0 for k in ("gold_known", "correct", "wrong", "missed", "gold_unknown", "correct_unknown", "guessed_unknown", "withheld")}
    per_field = {f: {"known": 0, "correct": 0, "wrong": 0, "unknown_ok": 0} for f in CORE}
    cat_ok = route_ok = board_n = board_ok = 0
    coll, bio_ok, desc_ok, links_ok, links_n, bio_n, desc_n = {}, 0, 0, 0, 0, 0, 0
    tool, plans = [], q("SELECT entity_id, source, state, planned_by FROM ingestion_queue WHERE run_id=%s")
    for c in companies or []:
        e, g, d = ents.get(c["id"]), gold[c["id"]], {}
        if e is None:
            continue
        cl = {x["attribute"]: x for x in claims.get(e["id"], [])}
        want_go = c["expected_category"] in CONTINUE_CATEGORIES
        went = e["verification_status"] == "verified"
        ok = e["category"] == g["category"]["value"] or e["category"] in g["category"].get("accept", [])
        cat_ok += ok; route_ok += went == want_go
        d["category"] = {"got": e["category"], "gold": g["category"]["value"], "ok": ok, "status": e["verification_status"], "routed_right": went == want_go}
        if want_go:
            for f in CORE:
                known, x = g[f]["value"] is not None, cl.get(f)
                per_field[f]["known"] += known; tally["gold_known"] += known; tally["gold_unknown"] += not known
                if x:
                    r = "correct" if known and match(f, x["value"], g[f]) else "wrong"
                    tally[r] += 1; per_field[f][r] += 1
                    tally["guessed_unknown"] += not known
                elif known:
                    r = "missed"; tally["missed"] += 1; tally["withheld"] += went
                else:
                    r = "correct_unknown" if went else "not_reached"
                    tally["correct_unknown"] += went; per_field[f]["unknown_ok"] += went
                d[f] = {"result": r, "got": x and x["value"], "gold": g[f]["value"], **({"quote": x["evidence_quote"][:160], "url": x["evidence_url"], "source": x["source"], "loops": x["loops"], "confidence": round(x["confidence"], 2)} if x else {})}
            b = g["ats_board"]["value"]
            if b:
                board_n += 1
                bad = b == "rejected_collision"
                opened = any(p["entity_id"] == e["id"] and p["source"] == "ats" and p["state"] == "fetched" for p in plans)
                r = (opened and not e["board_verified"]) if bad else bool(e["board_verified"]) and e["ats_provider"] == b.split(":")[0]
                board_ok += r
                d["ats_board"] = {"got": f"{e['ats_provider']} verified={e['board_verified']}", "gold": b, "ok": r}
                if bad:
                    coll[c["id"]] = "jobs kept out" if r else "FOOLED" if opened else "board never opened, so not tested"
            for x in gen.get(e["id"], []):
                if x["kind"] == "bio":
                    bio_n += 1; bio_ok += any(p.lower() == x["subject"].lower() for p in [g["lead_founder"]["value"], *g["lead_founder"].get("accept", [])] if p)
                else:
                    desc_n += 1; desc_ok += match("description_term", x["text"], g["description_term"])
                d[x["kind"]] = x["text"]
            li = g["linkedin_url"]["value"]
            if li:
                links_n += 1
                slug = li.rstrip("/").split("/")[-1].lower()
                links_ok += any(slug == s["url"].rstrip("/").split("/")[-1].lower() for s in q("SELECT url FROM social_links WHERE run_id=%s AND entity_id=%s AND platform='linkedin'", e["id"]))
        else:
            d["claims_published_for_non_product_entity"] = len(cl)
        if ideal:
            want = set(ideal.get(c["id"]) or ideal[c["group"]])
            got = {p["source"] for p in plans if p["entity_id"] == e["id"] and p["planned_by"] == "fetcher"}
            hit = len(want & got)
            P, R = hit / len(got) if got else 0, hit / len(want)
            tool.append({"p": P, "r": R, "f1": 2 * P * R / (P + R) if P + R else 0, "missed": sorted(want - got)})
        detail[c["id"]] = d
    # ---- synthesis
    sents = [s for xs in gen.values() for x in xs for s in x["sentences"]]
    subj = {id(s): x["subject"] for xs in gen.values() for x in xs for s in x["sentences"]}
    multi = sum(len({e["url"] for e in s["evidence"]}) >= 2 for s in sents)
    uncited = sum(not s["evidence"] for s in sents)
    def unbacked(s):
        src = " ".join(e["quote"] for e in s["evidence"]).lower() + " " + subj[id(s)].lower()
        return [w for w in re.findall(r"\b(?:[A-Z][A-Za-z]{2,}|[$€£]?\d[\d,.]*[MKB]?)\b", s["text"][1:]) if w.lower().rstrip(".,") not in src]
    loose = sum(bool(unbacked(s)) for s in sents)
    # ---- citations: open every cited page again, look for the quote word for word
    cites = [(x["evidence_url"], x["evidence_quote"], x["source"]) for xs in claims.values() for x in xs] + [(e["url"], e["quote"], e["source"]) for s in sents for e in s["evidence"]]
    cit = {"checked": len(cites), "found": 0, "missing": []}
    if check_live and cites:
        net = Net(db, run_id); pages = {}
        def load(us):
            p = net.get(us[0], agent="evaluator", tool="citation_check")
            try:
                pages[us[0]] = clean.norm(clean.to_text(us[1].split(":")[0], p.body)) if p.ok else ""
            except Exception:
                pages[us[0]] = ""
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(load, {(u, s.split(":")[0]) for u, _, s in cites}))
        for u, t, s in cites:
            if clean.quote_in(t, pages.get(u, "")):
                cit["found"] += 1
            else:
                cit["missing"].append({"url": u, "quote": t[:140]})
        cit["rate"] = round(cit["found"] / len(cites), 4)
    # ---- loops, hints, labels, guards
    hints = db.one("SELECT count(*) n, count(used_by) used, sum(resolved::int) resolved FROM hint_claims WHERE run_id=%s", (run_id,))
    types = {r["hint_type"]: r["n"] for r in q("SELECT hint_type, count(*) n FROM hint_claims WHERE run_id=%s GROUP BY 1")}
    labels = {r["tool_label"]: r["n"] for r in q("SELECT tool_label, count(*) n FROM tool_call_log WHERE run_id=%s GROUP BY 1")}
    nl = [r["n"] for r in loops]
    looped = [x for xs in claims.values() for x in xs if x["loops"] > 1]
    fixed = sum(1 for sid, d in detail.items() for f in CORE if d.get(f, {}).get("loops", 1) > 1 and d[f]["result"] == "correct")
    one = lambda s: db.one(s, (run_id,))["n"]
    ages = [e["seed_id"] for e in ents.values() if e["startup_judgment"] and any(AGE.search(x) for x in e["startup_judgment"]["signals_used"])]
    guards = {
        "claims_without_verdict": one("SELECT count(*) n FROM claims WHERE run_id=%s AND verifier_verdict_id IS NULL"),
        "claims_with_non_supported_verdict": one("SELECT count(*) n FROM claims c JOIN verifier_verdicts v ON v.id=c.verifier_verdict_id WHERE c.run_id=%s AND v.verdict<>'supported'"),
        "claims_quote_not_found_by_verifier": one("SELECT count(*) n FROM claims c JOIN verifier_verdicts v ON v.id=c.verifier_verdict_id WHERE c.run_id=%s AND NOT v.quote_found"),
        "failed_verdicts_without_instructions": one("SELECT count(*) n FROM verifier_verdicts WHERE run_id=%s AND verdict<>'supported' AND (instructions IS NULL OR instructions::text IN ('null','[]'))"),
        "inferred_claims_without_hint": one("SELECT count(*) n FROM claims c WHERE run_id=%s AND is_inferred AND NOT EXISTS (SELECT 1 FROM hint_claims h WHERE h.entity_id=c.entity_id AND h.attribute=c.attribute)"),
        "judge_used_age_as_signal": ages, "mocked_calls": labels.get("mocked", 0), "uncited_sentences": uncited}
    r = lambda a, b: round(a / b, 4) if b else None
    pub = tally["correct"] + tally["wrong"]
    summary = {
        "field_accuracy": r(tally["correct"], tally["gold_known"]), "precision": r(tally["correct"], pub), "honesty": r(tally["correct_unknown"], tally["correct_unknown"] + tally["wrong"]),
        "tool_selection_f1": round(st.mean(t["f1"] for t in tool), 4) if tool else None, "synthesis": r(multi, len(sents)), "sentences_with_unbacked_words": r(loose, len(sents)),
        "category_accuracy": r(cat_ok, len(detail)), "routing_accuracy": r(route_ok, len(detail)), "board_accuracy": r(board_ok, board_n), "bio_subject_is_founder": r(bio_ok, bio_n), "description_on_topic": r(desc_ok, desc_n), "linkedin_found": r(links_ok, links_n),
        "citation_verification_rate": cit.get("rate"), "hint_usage_rate": r(hints["used"], hints["n"]), "avg_loops": round(st.mean(nl), 3) if nl else None, "resolved_within_2_loops": r(sum(n <= 2 for n in nl), len(nl)), "live_ratio": r(labels.get("live", 0), sum(labels.values()))}
    return {"summary": summary, "tally": tally, "per_field": per_field, "collisions": coll, "guards": guards, "citations": {**cit, "missing": cit["missing"][:40]},
            "hints": {"total": hints["n"], "used": hints["used"], "resolved": hints["resolved"], "by_type": types}, "loops": {"attributes": len(nl), "published_after_loop_1": len(looped), "of_those_correct_core_fields": fixed, "histogram": {str(n): nl.count(n) for n in sorted(set(nl))}},
            "counts": {t: one(f"SELECT count(*) n FROM {t} WHERE run_id=%s") for t in ("claims", "unsure_claims", "conflict_log", "hint_claims", "feedback_loops", "verifier_verdicts", "generated_content", "raw_responses", "chunks", "social_links", "tool_call_log")},
            "tool_selection": {"per_company": dict(zip(detail, tool))}, "sentences": {"total": len(sents), "two_or_more_sources": multi, "uncited": uncited, "with_unbacked_words": loose}, "detail": detail}
