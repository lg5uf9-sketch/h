"""Second, corrected score. The rule is in results/ERRATA_RULE.md. `python -m sim_lab_v6.errata` prints the blinded review list."""
from __future__ import annotations
import glob, json, re
from collections import Counter
from .config import CONTINUE_CATEGORIES, ROOT
from .evaluate import CORE, match

TITLE = re.compile(r"@\s*[\w.&' -]+?(?=\(|,|;|$)|\([^)]*\)|\b(?:co-?\s?founders?|founders?|founding|active|chief \w+ officer|c[etopfr]o|president|ph\.?d|dr)\b\.?|/", re.I)


def strip_titles(v):
    parts = [re.sub(r"\s+", " ", p).strip(" ,-–") for p in re.split(r",|;| and |&", TITLE.sub(" ", str(v)))]
    return ", ".join(p for p in parts if p)


def corrected_gold(gold):
    """The frozen gold plus the accepted errata. The frozen file is not changed."""
    p = ROOT / "results" / "gold_errata.json"
    out = json.loads(json.dumps(gold))
    for e in json.load(open(p))["accepted"] if p.exists() else []:
        g = out[e["company"]][e["field"]]
        if g["value"] is None:
            g["value"] = e["value"]
        else:
            g.setdefault("also", []).append(e["value"])
    return out


def right(field, got, g):
    got = strip_titles(got) if field == "founder_names" else got
    return bool(got) and any(match(field, got, {**g, "value": v, "accept": g.get("accept") if v == g["value"] else []}) for v in [g["value"], *g.get("also", [])])


def rescore(res, gold2):
    t = Counter()
    for sid, d in res["detail"].items():
        if gold2[sid]["category"]["value"] not in CONTINUE_CATEGORIES:
            continue
        went = d["category"]["status"] == "verified"
        for f in CORE:
            g, got = gold2[sid][f], d[f]["got"]
            known = g["value"] is not None
            t["gold_known"] += known
            t["correct" if got is not None and known and right(f, got, g) else "wrong" if got is not None else "missed" if known else "correct_unknown" if went else "not_reached"] += 1
    return t


def boards(res, db):
    """Board accuracy with the Kernel correction (addendum in ERRATA_RULE.md)."""
    url = (db.one("SELECT board_verdict->>'url' u FROM entities WHERE run_id=%s AND seed_id='kernel' AND kind='company'", (res["run_id"],)) or {}).get("u") or ""
    d = {i: x["ats_board"]["ok"] for i, x in res["detail"].items() if "ats_board" in x}
    if "kernel" in d and "verified=True" in res["detail"]["kernel"]["ats_board"]["got"]:
        d["kernel"] = "/usekernel" in url
    return sum(d.values()) / len(d)


def main():
    rows = {}
    for p in glob.glob(str(ROOT / "results" / "results_*.json")):
        for sid, d in json.load(open(p))["detail"].items():
            for f in CORE:
                x = d.get(f) or {}
                if x.get("result") == "wrong":
                    rows[sid, f, str(x["got"]), x["quote"], x["url"]] = x["gold"]
    for (sid, f, got, quote, url), g in sorted(rows.items(), key=lambda kv: kv[0]):
        print(f"{sid} | {f} | {got} | gold: {g} | \"{quote}\" | {url}")
    print(len(rows), "distinct entries")


if __name__ == "__main__":
    main()
