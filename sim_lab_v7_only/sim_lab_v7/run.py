"""CLI: python -m sim_lab_v7.run --condition A --repeat 1 --run-id ID. Writes sim_lab_v7/results/results_{run_id}.json."""
import argparse, json, os, time, uuid
from . import pipeline, gemma, evaluate7

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True, choices=list(pipeline.CONDITIONS))
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    run_id = a.run_id or str(uuid.uuid4())
    companies = json.load(open(os.path.join(HERE, "test_set/companies_30.json")))
    gold = json.load(open(os.path.join(HERE, "test_set/gold_answers.json")))
    t0 = time.time()
    done = []
    results = pipeline.run(companies, a.condition, workers=a.workers, on_progress=lambda cid: done.append(cid) or print("done", cid, len(done), flush=True))
    wall = round(time.time() - t0)
    out = {"run_id": run_id, "condition": a.condition, "repeat": a.repeat, "config": pipeline.CONDITIONS[a.condition],
           "wall_seconds": wall, "live_calls": gemma.LOG["live"], "http_retries": gemma.LOG["retries"], "companies": results}
    ev = evaluate7.evaluate(results, gold)
    out["score"] = ev
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    path = os.path.join(HERE, "results", f"results_{run_id}.json")
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: ev[k] for k in ("field_accuracy", "precision", "honesty", "routing_accuracy", "counts")}, default=str), path, flush=True)


if __name__ == "__main__":
    main()
