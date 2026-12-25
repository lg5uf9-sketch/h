"""A small dev-only gold file, to try the scoring path of evaluate.py on dev runs before any scored run exists."""
def g(v, *accept):
    return {"value": v, "accept": list(accept)}


CASES = {
    "resend": ("startup", "2023", "San Francisco", None, "45", "email", "Series A", "$18M", "Zeno Rocha", ("Bu Kinoshita",), "ashby:resend", "email"),
    "casco": ("startup", "2025", "San Francisco", "United States", "20", "security", "Series A", "$17M", "Rene Brandel", ("Ian Saultz",), "ashby:casco", "security"),
    "comena": ("startup", "2025", "Munich", "Germany", "8", "distribut", "Seed", None, "Almo Sutedjo", ("Jiehua Wu",), "ashby:comena", "distribut"),
    "webflow": ("established_saas", "2013", "San Francisco", "United States", "600", "web", None, None, "Vlad Magdalin", ("Sergie Magdalin", "Bryant Chou"), "ashby:webflow", "web"),
}


def build():
    gold, cos = {}, []
    for k, (cat, y, city, country, team, ind, stage, money, f, more, board, term) in CASES.items():
        gold[k] = {"category": g(cat, "scaleup"), "founded_year": g(y), "hq_location": g(city), "hq_country": g(country, r"US\b"), "team_size": g(team), "industry": g(ind), "funding_stage": g(stage), "total_funding_usd": g(money), "founder_names": g(f, *more),
                   "lead_founder": g(f, *more), "ats_board": g(board), "description_term": g(term), "linkedin_url": g(None)}
        cos.append({"id": k, "group": "scaleup" if cat != "startup" else "startup", "expected_category": cat})
    for k, cat in (("instrument", "agency"), ("fantasy", "agency"), ("dominari", "spv_fund")):
        gold[k] = {"category": g(cat)}
        cos.append({"id": k, "group": cat, "expected_category": cat})
    return cos, gold


if __name__ == "__main__":
    import json, sys
    from ..config import ROOT
    from ..db import DB
    from ..evaluate import evaluate
    cos, gold = build()
    r = evaluate(DB(), sys.argv[1], cos, gold, json.load(open(ROOT / "test_set" / "ideal_paths.json")), check_live=False)
    print(json.dumps(r["summary"], indent=0), r["tally"], r["collisions"])
    for k, d in r["detail"].items():
        print(k, {f: (x.get("result", x.get("ok")), x.get("got")) for f, x in d.items() if isinstance(x, dict)})
