"""python -m sim_lab_v6.citations -> results/citations.csv: every published claim and every sentence of every scored run, with its quote and page."""
from __future__ import annotations
import csv, glob, json
from .config import ROOT
from .db import DB


def main():
    db, n = DB(), 0
    with open(ROOT / "results" / "citations.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["run", "company", "field", "value", "quote", "url", "source", "confidence_from_agent", "loops", "verifier_verdict_id", "found_again_at_scoring"])
        for p in sorted(glob.glob(str(ROOT / "results" / "results_*.json"))):
            r = json.load(open(p)); R, tag = r["run_id"], f"{r['condition']}{r['repeat']}"
            gone = {(m["url"], m["quote"]) for m in r["citations"]["missing"]}
            for x in db.q("SELECT e.seed_id s, c.* FROM claims c JOIN entities e ON e.id=c.entity_id WHERE c.run_id=%s ORDER BY 1, c.attribute", (R,)):
                w.writerow([tag, x["s"], x["attribute"], x["value"], x["evidence_quote"], x["evidence_url"], x["source"], round(x["confidence"], 2), x["loops"], x["verifier_verdict_id"], (x["evidence_url"], x["evidence_quote"][:140]) not in gone]); n += 1
            for x in db.q("SELECT e.seed_id s, g.* FROM generated_content g JOIN entities e ON e.id=g.entity_id WHERE g.run_id=%s ORDER BY 1, g.kind", (R,)):
                for k, s in enumerate(x["sentences"], 1):
                    for ev in s["evidence"]:
                        w.writerow([tag, x["s"], f"{x['kind']} sentence {k}", s["text"], ev["quote"], ev["url"], ev["source"], "", "", x["verifier_verdict_id"], (ev["url"], ev["quote"][:140]) not in gone]); n += 1
    print(n, "citations")


if __name__ == "__main__":
    main()
