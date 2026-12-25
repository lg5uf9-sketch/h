"""python -m sim_lab_v6.summary  ->  results/summary.json and results/SUMMARY.md. Combines the scored runs. Reads files and the database, calls no model."""
from __future__ import annotations
import glob, json, random, re, statistics as st
from collections import Counter, defaultdict
from .config import CONTINUE_CATEGORIES, ROOT
from .db import DB
from .errata import boards, corrected_gold, rescore
from .evaluate import CORE, match

METRICS = ["field_accuracy", "precision", "honesty", "tool_selection_f1", "synthesis", "sentences_with_unbacked_words", "category_accuracy", "routing_accuracy", "board_accuracy",
           "bio_subject_is_founder", "description_on_topic", "linkedin_found", "citation_verification_rate", "hint_usage_rate", "avg_loops", "resolved_within_2_loops", "live_ratio"]


def on_page(g, text):
    """Is the gold value written anywhere in the pages this run fetched?"""
    pats = [re.escape(str(x)) for x in (g["value"], g.get("literal_on_page")) if isinstance(x, (str, int))] + [a for a in g.get("accept") or [] if isinstance(a, str)]
    return any(re.search(p, text, re.I) for p in pats)


def workers(db, res, gold):
    """Who lost each core field? Ordered along the pipeline: the first worker whose failure explains the miss gets it."""
    run, out, filler, ver = res["run_id"], Counter(), Counter(), Counter()
    ents = {e["seed_id"]: e["id"] for e in db.q("SELECT id, seed_id FROM entities WHERE run_id=%s AND kind='company'", (run,))}
    pages, drafts = defaultdict(str), defaultdict(list)
    for r in db.q("SELECT entity_id e, cleaned_text t FROM raw_responses WHERE run_id=%s AND same_entity IS NOT FALSE AND cleaned_text IS NOT NULL", (run,)):
        pages[r["e"]] += "\n" + r["t"]
    for r in db.q("SELECT v.entity_id e, v.attribute a, v.verdict, v.draft, f.loop_index l FROM verifier_verdicts v LEFT JOIN feedback_loops f ON f.verdict_id=v.id WHERE v.run_id=%s ORDER BY v.id", (run,)):
        drafts[r["e"], r["a"]].append(r)
    first = Counter()                                    # what the same run would have published had it stopped after the first answer
    for sid, d in res["detail"].items():
        if gold[sid]["category"]["value"] not in CONTINUE_CATEGORIES or sid not in ents:
            continue
        e = ents[sid]
        for f in CORE:
            g, x = gold[sid][f], d[f]
            known = g["value"] is not None
            ds = [r for r in drafts[e, f] if (r["draft"] or {}).get("value") not in (None, "")]
            good = lambda r: known and match(f, r["draft"]["value"], g)
            for r in ds:
                ver["right" if good(r) else "wrong", "accepted" if r["verdict"] == "supported" else "rejected"] += 1
            if ds:
                filler["first_draft_right" if good(ds[0]) else "first_draft_wrong"] += 1
            one = [r for r in ds if (r["l"] or 1) == 1 and r["verdict"] == "supported"]
            first["correct" if one and good(one[0]) else "wrong" if one else "empty"] += 1
            k = x["result"]
            if k in ("correct", "correct_unknown"):
                continue
            if d["category"]["status"] != "verified":
                out["Fetcher: no identity source" if d["category"]["status"] == "unverified" else "Startup Judge: stopped a company that should continue"] += known
            elif k == "wrong":
                out["Filler wrong, Verifier passed it" + ("" if known else " (value not public)")] += 1
            elif not on_page(g, pages[e]):
                out["Fetcher: value not on any fetched page"] += 1
            elif any(good(r) for r in ds):
                out["Verifier rejected a right answer"] += 1
            elif ds:
                out["Filler only gave wrong answers, Verifier stopped them"] += 1
            else:
                out["Filler or retrieval: value was on a page, no answer given"] += 1
    return out, filler, ver, first


def main():
    db, gold = DB(), json.load(open(ROOT / "test_set" / "gold_answers.json"))
    runs = [json.load(open(p)) for p in sorted(glob.glob(str(ROOT / "results" / "results_*.json")))]
    slots = Counter((r["condition"], r["repeat"]) for r in runs)
    if any(n > 1 for n in slots.values()):
        raise SystemExit(f"FATAL: two scored runs for the same slot: {slots}")
    if len({r["test_set_sha"] for r in runs}) != 1:
        raise SystemExit("FATAL: runs used different test sets")
    by = defaultdict(list)
    for r in sorted(runs, key=lambda r: (r["condition"], r["repeat"])):
        by[r["condition"]].append(r)
    gold2 = corrected_gold(gold)
    S = {"runs": {f"{r['condition']}{r['repeat']}": r["run_id"] for r in runs}, "conditions": {}}
    for c, rs in by.items():
        o = S["conditions"][c] = {"n": len(rs), "metrics": {}, "workers": Counter(), "filler": Counter(), "verifier": Counter(), "first_answer_only": Counter(), "tally": Counter()}
        for m in METRICS:
            v = [r["summary"][m] for r in rs if r["summary"].get(m) is not None]
            o["metrics"][m] = {"mean": round(st.mean(v), 3), "min": round(min(v), 3), "max": round(max(v), 3)} if v else None
        for r in rs:
            w, f, v, one = workers(db, r, gold)
            o["workers"] += w; o["filler"] += f; o["verifier"].update({" ".join(k): n for k, n in v.items()}); o["first_answer_only"] += one; o["tally"] += Counter(r["tally"])
        o["counts"] = {k: [r["counts"][k] for r in rs] for k in rs[0]["counts"]}
        o["guards"] = {k: [len(r["guards"][k]) if isinstance(r["guards"][k], list) else r["guards"][k] for r in rs] for k in rs[0]["guards"]}
        o["arrow_rows"] = [r["arrow"]["rows"] for r in rs]; o["collisions"] = [r["collisions"] for r in rs]
        o["wall_seconds"] = [r["wall_seconds"] for r in rs]; o["errors"] = [len(r["errors"]) for r in rs]; o["model_calls"] = [r["model_calls"] for r in rs]
        t = o["tally"]
        o["pooled"] = {"field_accuracy": round(t["correct"] / t["gold_known"], 4), "honesty": round(t["correct_unknown"] / max(1, t["correct_unknown"] + t["wrong"]), 4), "precision": round(t["correct"] / max(1, t["correct"] + t["wrong"]), 4)}
        fix = [rescore(r, gold2) for r in rs]
        fa, ho = [x["correct"] / x["gold_known"] for x in fix], [x["correct_unknown"] / max(1, x["correct_unknown"] + x["wrong"]) for x in fix]
        o["corrected_score"] = {k: {"mean": round(st.mean(v), 3), "min": round(min(v), 3), "max": round(max(v), 3)} for k, v in (("field_accuracy", fa), ("honesty", ho), ("precision", [x["correct"] / max(1, x["correct"] + x["wrong"]) for x in fix]))}
        bo = [boards(r, db) for r in rs]
        o["corrected_score"]["board_accuracy"] = {"mean": round(st.mean(bo), 3), "min": round(min(bo), 3), "max": round(max(bo), 3)}
        one = o["first_answer_only"]
        o["loop_effect"] = {"correct_after_first_answer": one["correct"], "correct_at_end": t["correct"], "wrong_after_first_answer": one["wrong"], "wrong_at_end": t["wrong"]}

    # ---- company-level bootstrap: the 26 companies that should continue are resampled, repeats of one company stay together
    ids = [i for i, g in gold.items() if g["category"]["value"] in CONTINUE_CATEGORIES]
    def cell(c, i, both=None):
        ok = kn = cu = wr = 0
        for k, r in enumerate(by[c]):
            d = r["detail"].get(i)
            if d is None or both and not all(o[k]["detail"].get(i, {}).get("category", {}).get("status") == "verified" for o in both if k < len(o)):
                continue
            for f in CORE:
                x = d[f]["result"]; kn += gold[i][f]["value"] is not None; ok += x == "correct"; cu += x == "correct_unknown"; wr += x == "wrong"
        return ok, kn, cu, wr
    rate = {"field_accuracy": lambda s: s[0] / s[1] if s[1] else None, "honesty": lambda s: s[2] / (s[2] + s[3]) if s[2] + s[3] else None}
    S["comparisons"] = {}
    for a, b in (("B", "A"), ("C", "B"), ("C", "D"), ("D", "B"), ("D", "A"), ("C", "A")):
        if a not in by or b not in by:
            continue
        for same in (False, True):
            both = [by[a], by[b]] if same else None
            X, Y = {i: cell(a, i, both) for i in ids}, {i: cell(b, i, both) for i in ids}
            for m, fn in rate.items():
                tot = lambda Z, pick: fn([sum(Z[i][j] for i in pick) for j in range(4)])
                rng, ds = random.Random(6), []
                for _ in range(4000):
                    pick = [rng.choice(ids) for _ in ids]
                    u, v = tot(X, pick), tot(Y, pick)
                    if u is not None and v is not None:
                        ds.append(u - v)
                ds.sort(); u, v = tot(X, ids), tot(Y, ids)
                if u is None or v is None or not ds:
                    continue
                S["comparisons"][f"{a}-{b} {m}" + (" (only companies continued in both)" if same else "")] = {a: round(u, 4), b: round(v, 4), "difference": round(u - v, 4), "ci95": [round(ds[int(len(ds) * .025)], 4), round(ds[int(len(ds) * .975)], 4)]}
    if all(k in by for k in "ABD"):
        p = {k: S["conditions"][k]["pooled"]["field_accuracy"] for k in "ABD"}
        S["system_compensation"] = {"definition": "(B - A) / (D - A) on field accuracy: the share of the strong-model gap that the loop wins back for the weak models", "gap_D_minus_A": round(p["D"] - p["A"], 4), "won_back_B_minus_A": round(p["B"] - p["A"], 4), "value": round((p["B"] - p["A"]) / (p["D"] - p["A"]), 3) if p["D"] > p["A"] else None}
    S["per_field"] = {c: {f: {k: sum(r["per_field"][f][k] for r in rs) for k in ("known", "correct", "wrong", "unknown_ok")} for f in CORE} for c, rs in by.items()}
    (ROOT / "results" / "summary.json").write_text(json.dumps(S, indent=1, ensure_ascii=False, default=str))

    L, cs = [], sorted(by)
    L += ["| Metric | " + " | ".join(f"{c} (n={len(by[c])})" for c in cs) + " |", "|---|" + "---|" * len(cs)]
    for m in METRICS:
        L.append(f"| {m} | " + " | ".join((lambda x: "–" if x is None else f"{x['mean']:.3f} ({x['min']:.3f}–{x['max']:.3f})")(S["conditions"][c]["metrics"][m]) for c in cs) + " |")
    for m in ("field_accuracy", "precision", "honesty", "board_accuracy"):
        L.append(f"| {m}, corrected score | " + " | ".join((lambda x: f"{x['mean']:.3f} ({x['min']:.3f}–{x['max']:.3f})")(S["conditions"][c]["corrected_score"][m]) for c in cs) + " |")
    L += ["", "| Lost core fields, all repeats | " + " | ".join(cs) + " |", "|---|" + "---|" * len(cs)]
    for w in sorted({w for c in cs for w in S["conditions"][c]["workers"]}):
        L.append(f"| {w} | " + " | ".join(str(S["conditions"][c]["workers"][w]) for c in cs) + " |")
    L += ["", "| Comparison | first | second | difference | 95% interval |", "|---|---|---|---|---|"]
    for k, x in S["comparisons"].items():
        a, b = k[0], k[2]; L.append(f"| {k} | {x[a]:.3f} | {x[b]:.3f} | {x['difference']:+.3f} | {x['ci95'][0]:+.3f} to {x['ci95'][1]:+.3f} |")
    L += ["", "| Loop effect inside the same runs | " + " | ".join(cs) + " |", "|---|" + "---|" * len(cs)]
    for k in ("correct_after_first_answer", "correct_at_end", "wrong_after_first_answer", "wrong_at_end"):
        L.append(f"| {k} | " + " | ".join(str(S["conditions"][c]["loop_effect"][k]) for c in cs) + " |")
    L += ["", "| Core field: right / known, wrong | " + " | ".join(cs) + " |", "|---|" + "---|" * len(cs)]
    for f in CORE:
        L.append(f"| {f} | " + " | ".join(f"{x['correct']}/{x['known']}, {x['wrong']} wrong" for x in (S["per_field"][c][f] for c in cs)) + " |")
    (ROOT / "results" / "SUMMARY.md").write_text("\n".join(L) + "\n")
    print("\n".join(L)); print(json.dumps(S.get("system_compensation")))


if __name__ == "__main__":
    main()
