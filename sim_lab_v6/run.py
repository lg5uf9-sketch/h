"""python -m sim_lab_v6.run --test-set sim_lab_v6/test_set --condition B --repeat 1 [--run-id …] [--filler-model …] [--verifier-model …] --output sim_lab_v6/results/"""
from __future__ import annotations
import argparse, hashlib, json, subprocess, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from . import arrow_writer, serve
from .config import CONDITIONS, MODEL_C, MODELS, ROOT, WORK
from .evaluate import evaluate
from .llm import assert_different_models
from .pipeline import Run

TAG = "sim6-test-set-v1"


def set_sha(d: Path) -> str:
    return hashlib.sha256(b"".join(p.read_bytes() for p in sorted(d.glob("*.json")))).hexdigest()


def assert_frozen():
    git = lambda *a: subprocess.run(["git", *a], cwd=WORK, capture_output=True, text=True)
    if git("rev-parse", "-q", "--verify", f"refs/tags/{TAG}").returncode:
        raise SystemExit(f"FATAL: tag {TAG} does not exist. Freeze the test set first.")
    if git("diff", "--quiet", TAG, "--", "sim_lab_v6/test_set").returncode or git("status", "--porcelain", "sim_lab_v6/test_set").stdout.strip():
        raise SystemExit("FATAL: the test set changed after it was frozen: run invalid")
    return git("rev-parse", "HEAD").stdout.strip()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--test-set", default=str(ROOT / "test_set")); a.add_argument("--condition", required=True, choices=list(CONDITIONS)); a.add_argument("--repeat", type=int, default=1)
    a.add_argument("--run-id"); a.add_argument("--filler-model", choices=list(MODELS)); a.add_argument("--verifier-model", choices=list(MODELS)); a.add_argument("--output", default=str(ROOT / "results"))
    a.add_argument("--dev", action="store_true", help="dev companies, no gold, not a scored run")
    a = a.parse_args()
    f, v, loop = CONDITIONS[a.condition]
    f, v = a.filler_model or f, a.verifier_model or v
    assert_different_models(f, v)
    T = Path(a.test_set) if Path(a.test_set).is_dir() else Path(a.test_set).parent
    commit = "dev" if a.dev else assert_frozen()
    seeds = json.load(open(ROOT / "dev" / "dev_companies.json" if a.dev else T / "companies_30.json"))
    run_id = str(uuid.UUID(a.run_id)) if a.run_id else str(uuid.uuid4())
    serve.main()
    t0 = time.time()
    run = Run([{k: s.get(k) for k in ("id", "name", "url")} for s in seeds], a.condition, a.repeat, run_id, f, v, workers=2 if "kilo" in (MODELS[f].backend, MODELS[v].backend) else 1, log=lambda m: print(m, flush=True))
    if run.db.one("SELECT 1 FROM runs WHERE run_id=%s", (run_id,)):
        raise SystemExit("FATAL: run_id was used before; every run needs a fresh one")
    run.db.insert("runs", run_id=run_id, condition=a.condition, repeat=a.repeat, filler_model=f, verifier_model=v, model_c=MODEL_C, feedback_loop=loop, test_set_sha=set_sha(T) if not a.dev else None, status="dev" if a.dev else "running")
    run.execute()
    arrow = arrow_writer.write(run.db, run_id)
    gold = {} if a.dev else json.load(open(T / "gold_answers.json"))
    res = evaluate(run.db, run_id, None if a.dev else seeds, gold, None if a.dev else json.load(open(T / "ideal_paths.json")))
    if not a.dev:
        assert_frozen()
    timing = run.db.one("SELECT meta FROM runs WHERE run_id=%s", (run_id,))["meta"]
    calls = {r["tool"]: {"calls": r["n"], "errors": r["e"], "seconds": r["s"]} for r in run.db.q("SELECT tool, count(*) n, sum((status<>'ok')::int) e, (sum(duration_ms)/1000)::int s FROM tool_call_log WHERE run_id=%s AND tool LIKE 'llm:%%' GROUP BY 1", (run_id,))}
    out = {"run_id": run_id, "condition": a.condition, "repeat": a.repeat, "filler_model": f, "verifier_model": v, "model_c": MODEL_C, "feedback_loop": loop, "commit": commit, "test_set_sha": None if a.dev else set_sha(T), "finished_at": datetime.now(timezone.utc).isoformat(),
           "wall_seconds": round(time.time() - t0), "report_label": "LIVE" if res["summary"]["live_ratio"] == 1 else "SIMULATED", "model_calls": calls, "arrow": arrow, "timing": timing["timing_s"], "errors": run.errors, **res}
    Path(a.output).mkdir(parents=True, exist_ok=True)
    p = Path(a.output) / f"results_{run_id}.json"
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    if not a.dev:
        run.db.q("UPDATE runs SET status='done', finished_at=now() WHERE run_id=%s", (run_id,))
    print("DONE", a.condition, a.repeat, p.name, json.dumps(res["summary"]), json.dumps(arrow["rows"]), "errors", len(run.errors), flush=True)


if __name__ == "__main__":
    main()
