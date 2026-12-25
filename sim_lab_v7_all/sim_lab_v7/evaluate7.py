"""Scores one Sim 7 run against the v7 gold copy. Uses Sim 6's matching rules (evaluate.match) and the scorers.py denominators."""
import json, sys
from . import scorers
from sim_lab_v6.evaluate import match as v6match

CORE = ["founded_year", "hq_location", "hq_country", "team_size", "industry", "funding_stage", "total_funding_usd", "founder_names"]
CONTINUE = {"startup", "scaleup", "established_saas"}


def evaluate(result, gold):
    gold_rows, published, routing = [], {}, {}
    for cid, g in gold.items():
        cat = g["category"]["value"]
        routing[cid] = {"gold": cat, "gold_continue": cat in CONTINUE}
        if cat not in CONTINUE:
            continue
        for f in CORE:
            x = g.get(f) or {}
            row = {"company": cid, "field": f, "value": x.get("value") if x.get("value") is not None else "unknown", "_g": x}
            gold_rows.append(row)
    res = {r["id"]: r for r in result}
    for cid, r in res.items():
        j = r.get("judgment") or {}
        if cid in routing:
            routing[cid]["pred"] = j.get("category")
            routing[cid]["pred_continue"] = j.get("category") in CONTINUE
        for c in r.get("claims", []):
            published[(cid, c["attr"])] = {"value": c["value"], "declared_unknown": False}
        for a in r.get("declared_unknown", []):
            published[(cid, a)] = {"value": None, "declared_unknown": True}

    def matches(row, pv):
        return v6match(row["field"], pv, row["_g"]) if row["_g"] else False
    sc = scorers.score(gold_rows, published, matches)
    right = sum(1 for k, v in routing.items() if v.get("pred_continue") == v["gold_continue"])
    return {**sc, "routing_accuracy": right / len(routing), "routing": routing,
            "errors": {r["id"]: r["error"] for r in result if r.get("error")}}


if __name__ == "__main__":
    res = json.load(open(sys.argv[1]))
    gold = json.load(open(sys.argv[2]))
    out = evaluate(res["companies"], gold)
    print(json.dumps({k: v for k, v in out.items() if k != "routing"}, indent=1, default=str))
