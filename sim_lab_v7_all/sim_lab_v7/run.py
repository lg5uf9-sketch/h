"""CLI: python -m sim_lab_v7.run --condition A --repeat 1 --run-id ID. Writes sim_lab_v7/results/results_{run_id}.json."""
import argparse, json, os, time, uuid
from . import pipeline, gemma, evaluate7

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def guard():
    """Refuse to run unless the frozen tag exists and the test set is unchanged since it (memo section 4)."""
    import subprocess
    tag = subprocess.run(["git", "tag", "-l", "sim7-test-set-v1"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    if tag != "sim7-test-set-v1":
        raise SystemExit("tag sim7-test-set-v1 is missing: freeze the test set first")
    diff = subprocess.run(["git", "diff", "--quiet", "sim7-test-set-v1", "--", "sim_lab_v7/test_set"], cwd=ROOT).returncode
    if diff != 0:
        raise SystemExit("sim_lab_v7/test_set differs from the frozen tag: run invalid")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True, choices=list(pipeline.CONDITIONS))
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    guard()
    run_id = a.run_id or str(uuid.uuid4())
    companies = json.load(open(os.path.join(HERE, "test_set/companies_30.json")))
    gold = json.load(open(os.path.join(HERE, "test_set/gold_answers.json")))
    t0 = time.time()
    done = []
    results = pipeline.run(companies, a.condition, workers=a.workers, on_progress=lambda cid: done.append(cid) or print("done", cid, len(done), flush=True))
    # retry companies that failed on infrastructure errors (not model judgments), up to two more passes
    for _ in range(2):
        bad = [c for c in companies if any(r["id"] == c["id"] and r.get("error") for r in results)]
        if not bad:
            break
        print("retry", [c["id"] for c in bad], flush=True)
        redo = pipeline.run(bad, a.condition, workers=a.workers)
        results = [next((n for n in redo if n["id"] == r["id"]), r) if r.get("error") else r for r in results]
    infra_errors = sum(1 for r in results if r.get("error"))
    wall = round(time.time() - t0)
    out = {"run_id": run_id, "condition": a.condition, "repeat": a.repeat, "config": pipeline.CONDITIONS[a.condition],
           "wall_seconds": wall, "infra_errors_after_retries": infra_errors, "live_calls": gemma.LOG["live"], "http_retries": gemma.LOG["retries"], "companies": results}
    ev = evaluate7.evaluate(results, gold)
    out["score"] = ev
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    path = os.path.join(HERE, "results", f"results_{run_id}.json")
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: ev[k] for k in ("field_accuracy", "precision", "honesty", "routing_accuracy", "counts")}, default=str), path, flush=True)


if __name__ == "__main__":
    main()
