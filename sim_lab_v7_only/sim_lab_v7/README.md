# sim_lab_v7 — layout

- `STATUS.md` — what is done, what is not, deviations, decisions. Read this first.
- `CODING_RULES.md` — gold rules for the 12 fields and the category, with examples and a changelog.
- `scorers.py`, `evaluate7.py`, `tests/` — scoring with the owner's denominators.
- `gemma.py` — Gemma 4 (26B, 31B) and Gemini Embedding 2 client with rate limits and retries. Reads the key from the env var `GEMINI_API_KEY` or `/tmp/sim7_key`. No key is stored here.
- `pipeline.py` — judge, fetch, clean, retrieve, fill, verify, loop, publish.
- `run.py` — CLI: `python -m sim_lab_v7.run --condition A --repeat 1 --run-id ID` (not yet run).
- `test_set/` — Sim 7 copy of the 32-company test set and gold, with the stop-company rows changed. NOT yet frozen.
- `review/` — review sheet (162 rows), the old draft rules, and the AI check.
- `reports/` — AI check report, CODING_RULES copy.


Run from `/home/user` with `PYTHONPATH=/home/user` and `.venv/bin/python`.
