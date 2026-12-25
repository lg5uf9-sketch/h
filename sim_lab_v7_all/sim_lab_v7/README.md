# sim_lab_v7 — layout

- `STATUS.md` — what is done, what is not, deviations, decisions. Read this first.
- `CODING_RULES.md` — gold rules for the 12 fields and the category, with examples and a changelog.
- `scorers.py`, `evaluate7.py`, `tests/` — scoring with the owner's denominators.
- `gemma.py` — model client: Filler `gemini-3.1-flash-lite-preview`, Verifier/Judge `gemini-3.5-flash-lite`, and `gemini-embedding-2` with an on-disk cache. Rate limits and daily caps. Reads the key from `GEMINI_API_KEY` or `/tmp/sim7_key`. No key is stored here.
- `invalid_runs/` — an aborted run kept for the record, not scored.
- `results/` — scored Sim 7 runs (`results_{run_id}.json`).
- `pipeline.py` — judge, fetch, clean, retrieve, fill, verify, loop, publish.
- `run.py` — CLI: `python -m sim_lab_v7.run --condition A --repeat 1`. Refuses to run unless the tag `sim7-test-set-v1` exists and the test set is unchanged.
- `test_set/` — Sim 7 copy of the frozen Sim 6 companies and gold, with the stop-company rows changed. NOT yet frozen.
- `review/` — review sheet (162 rows), the old draft rules, and the AI check.
- `reports/` — AI check report, CODING_RULES copy.
- `sim6/` — complete Sim 6 archive: code, report, results, Arrow output.

Run from `/home/user` with `PYTHONPATH=/home/user` and `.venv/bin/python`.
