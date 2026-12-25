"""python -m sim_lab_v6.audit -> results/audit.json. Checks the "done when" list and the guards of the spec against the stored rows of every scored run."""
from __future__ import annotations
import glob, json, re, subprocess
import pyarrow.parquet as pq
from .config import MODELS, ROOT, WORK
from .db import DB
from .evaluate import AGE


def grep(pattern, *skip):
    r = subprocess.run(["grep", "-rniE", pattern, "sim_lab_v6", "--include=*.py", "--include=*.md", "--include=*.json", "--include=*.sql"], cwd=WORK, capture_output=True, text=True)
    return [l[:200] for l in r.stdout.splitlines() if not any(s in l for s in skip)]


def main():
    db, out = DB(), {"runs": {}}
    for p in sorted(glob.glob(str(ROOT / "results" / "results_*.json"))):
        res = json.load(open(p)); R = res["run_id"]
        n = lambda sql: db.one(sql, (R,))["n"]
        o = {
            "same_model": MODELS[res["filler_model"]].family == MODELS[res["verifier_model"]].family,
            "claims": n("SELECT count(*) n FROM claims WHERE run_id=%s"),
            "claims_without_verdict_or_quote": n("SELECT count(*) n FROM claims WHERE run_id=%s AND (verifier_verdict_id IS NULL OR length(evidence_quote)<20 OR evidence_url='')"),
            "claims_whose_verdict_is_from_another_run": n("SELECT count(*) n FROM claims c JOIN verifier_verdicts v ON v.id=c.verifier_verdict_id WHERE c.run_id=%s AND v.run_id<>c.run_id"),
            "claims_citing_a_page_that_was_not_stored": n("SELECT count(*) n FROM claims c WHERE run_id=%s AND NOT EXISTS (SELECT 1 FROM raw_responses r WHERE r.run_id=c.run_id AND r.entity_id=c.entity_id AND rtrim(r.url,'/')=rtrim(c.evidence_url,'/'))"),
            "unsure_claims": n("SELECT count(*) n FROM unsure_claims WHERE run_id=%s"),
            "insufficient_without_instructions": n("SELECT count(*) n FROM verifier_verdicts WHERE run_id=%s AND verdict='insufficient' AND (instructions IS NULL OR instructions::text IN ('null','[]'))"),
            "claims_of_stopped_companies": n("SELECT count(*) n FROM claims c JOIN entities e ON e.id=c.entity_id WHERE c.run_id=%s AND e.verification_status<>'verified'"),
            "texts_without_used_quotes": n("SELECT count(*) n FROM generated_content WHERE run_id=%s AND (used_quote_ids IS NULL OR used_quote_ids::text IN ('null','[]'))"),
            "mocked_calls": n("SELECT count(*) n FROM tool_call_log WHERE run_id=%s AND tool_label='mocked'"),
            "live_calls": n("SELECT count(*) n FROM tool_call_log WHERE run_id=%s AND tool_label='live'"),
            "http_calls_without_status": n("SELECT count(*) n FROM tool_call_log WHERE run_id=%s AND tool LIKE 'http_get%%' AND status='ok' AND coalesce(http_status,0)=0"),
        }
        js = db.q("SELECT seed_id s, startup_judgment->>'reasoning' r, startup_judgment->>'signals_used' u FROM entities WHERE run_id=%s AND startup_judgment IS NOT NULL", (R,))
        o["judge_lists_age_as_signal"] = [x["s"] for x in js if AGE.search(x["u"] or "")]
        o["judge_names_founding_date_in_reasoning"] = [x["s"] for x in js if re.search(r"\bfounded (recently|in \d{4}|\d{4})|\b(founding year|years? old|company age)\b", x["r"] or "", re.I)]
        rows = bad = jobs_unverified = own = 0
        for f in glob.glob(str(WORK / "platform_v6" / "arrow_lake" / R / "**" / "*.parquet"), recursive=True):
            t = pq.read_table(f).to_pylist(); rows += len(t)
            bad += sum(not r.get("sources") or any(not (s.get("source") and s.get("url") and s.get("fetched_at")) for s in r["sources"]) for r in t)
            jobs_unverified += sum(1 for r in t if "jobs" in f and r.get("board_verified") is False and r.get("ats_source") != "custom")
            own += sum(1 for r in t if "jobs" in f and r.get("ats_source") == "custom")
        o.update(arrow_rows=rows, arrow_rows_without_full_sources=bad, ats_jobs_with_unverified_board=jobs_unverified, jobs_from_own_careers_page=own)
        out["runs"][f"{res['condition']}{res['repeat']}"] = o
    word = "crunch" + "base"
    diff = subprocess.run(["git", "diff", "--stat", "sim6-test-set-v1", "--", "sim_lab_v6/test_set"], cwd=WORK, capture_output=True, text=True).stdout.strip()
    out["code"] = {"forbidden_source_hits": grep(word), "confidence_threshold_hits": [l for l in grep(r"confidence[\"'\]]*\s*(>=|>|<|<=)\s*[0-9.]", "test_guards.py", "audit.py", "ERRATA", "REPORT")], "test_set_diff_since_tag": diff}
    (ROOT / "results" / "audit.json").write_text(json.dumps(out, indent=1))
    for k, o in out["runs"].items():
        print(k, json.dumps(o))
    print(json.dumps(out["code"], indent=1))


if __name__ == "__main__":
    main()
