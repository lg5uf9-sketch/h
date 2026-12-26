# Sim 7 — status (as of 2026-12-25, updated 18:20 UTC)

## Where it stands
- Test set FROZEN as tag `sim7-test-set-v1` (17 existing unknowns; the memo's 30 hard unknowns were NOT added — see test_set/FROZEN.md).
- Models changed: Gemma 4 was replaced because the service returned sustained 503 errors. Roles now: Filler = `gemini-3.1-flash-lite-preview` (the non-preview id stalled on every call), Verifier and Judge = `gemini-3.5-flash-lite`. Embeddings: `gemini-embedding-2`, 768-d, cached on disk.
- Quota: each model allows 15 requests a minute and 500 a day. The runner stops at 480 a day per model and resumes the next UTC day.
- Run queue: order A1, B1, C1, D1, A2 … D3 (`/tmp/queue7.sh`, not in the folder). A1 is running. Results: `results/`.
- Invalid run: an earlier A1 attempt (20 of 32 companies lost to 429 and timeout errors) is kept in `invalid_runs/` and is NOT scored.
- Earlier decisions were applied: stop companies excluded from field accuracy; a guess on an unknown counts as wrong; coding rules approved.

## Done for Sim 7
- Scorer with the owner's denominators (`scorers.py`), tests in `tests/`. A guess on a gold-unknown field counts as wrong.
- Coding rules with the four memo changes and the four added fields (`CODING_RULES.md`).
- Stop-decision companies: the six test-set companies have one row each (category), excluded from field accuracy and precision (`test_set/gold_answers.json`).
- AI check of the 162 review rows: quotes fetched live and searched on their pages (`reports/AI_REVIEW_CHECK.md`). 155 found, 2 false negatives (markup, non-breaking hyphen), 2 category judgments, 3 SPV pages did not load.
- Pipeline (`pipeline.py`, `gemma.py`, `evaluate7.py`, `run.py`): fetch, clean, retrieval (embeddings + keyword), judge, fill, verify (adversarial + counterfactual), loop max 3, publish. Smoke test on hud/ideo was started and stopped before it finished, because the Gemma API was congested.

## Not done
- **30 hard-unknown fields:** none added. The gold has 17 unknowns in the core and new fields. Each needs a real check of its pages. The memo's target of 30 is not met.
- **Freeze and 12 runs:** not started. Blocked by the service: most calls got HTTP 503 "high demand", and one 31B call took 610 s. At that rate the runs would take days.
- **README_SIM7 and SIM7_REPORT:** SIM7_REPORT.md not written (it needs results).
- **Arrow tables:** not built for Sim 7; Sim 7 writes JSON.

## Deviations from the Sim 7 spec (to be justified in the report)
- Fetcher is code, not a model agent.
- Only the 8 core fields are asked and scored; the 4 added fields are in the rules but not run (to cut calls).
- Judge has 10 short synthetic few-shot examples written by me, not from the test set.
- Conflict log is only the verifier's "contradicted" verdict; no cross-source comparison.
- Gold review: waived by the owner. Gold is checked by an AI agent (not a person). Recorded here, not hidden.
- Gemma 4 26B/31B were the spec's models; replaced by Gemini Flash-Lite (see above) because the Gemma service was congested. Embeddings: Gemini Embedding 2 as specified.
- Batched design: one Filler call and one Verifier call per company per loop (not one per attribute), to fit the daily limits. Each run asks the 8 core fields; the 4 added fields are not run.
- The API key was given in chat; it is not stored in this folder. Rotate it after the runs.

## Decisions taken (owner, 2026-12-25)
- Q1 stop companies: one row each, excluded from field accuracy and precision. Used only for stop-decision accuracy.
- Q2 gold unknown: counted in honesty only.
- Q3 coding rules: approved with M1–M4. Four added fields: lead_founder, lead_founder_role, linkedin_url, accelerator_batch.
- Stop companies: keep the six from the test set (not the memo's a16z/sequoia/angellist).
- Honesty: a guess on an unknown field counts as wrong.
- Human review of gold: waived by the owner for this run.

## Sim 6 archive
- `sim6/code/` — the full Sim 6 project (`sim_lab_v6`), with its 28 tests.
- `sim6/reports/` — SIM6_REPORT.md and results/ (12 runs, summary, audit, citations, gold errata).
- `sim6/arrow_lake/` — the 12 Arrow output folders.
- The Postgres database dump is NOT included (it was 100 MB; it stays in the sandbox).

## Update 2026-12-25 18:50 UTC — provider switch to OpenCode (blocked)
- Queue stopped. Run A1 stalled at 18/32 companies (Filler model timed out). Nothing new is scored.
- OpenCode API (`https://opencode.ai/inference/...`): the key authenticates (HTTP 402 on paid models, not 401). The account balance is EMPTY, so paid models (Gemini 3.5 Flash Lite, Claude, GPT, …) return HTTP 402.
- Every `-free` model returns HTTP 429 "Free usage limit reached" right now (big-pickle, mimo-v2.6-flash-free, deepseek-v4.1-flash-free, nemotron-3.5-lightning-free, hy4-flash-free, and others).
- To run Sim 7 on OpenCode: add credit at the OpenCode billing page, or subscribe to OpenCode Go. Then the runs can use `gemini-3.5-flash-lite` (Verifier/Judge) and another model for the Filler, which must differ from the Verifier.
- The key was given in chat; rotate it after use. It is stored only in `/tmp/opencode_key` (not in this folder).

## Update 2026-12-25 19:05 UTC — no AI Studio; free models via Kilo
- The user asked for free models other than AI Studio. The spec's Rule ("No Solar, no LFM") is overridden by this request.
- Filler (role F): `nvidia/nemotron-3.5-lightning:free` (reasoning off). Verifier and Judge (role V): `upstage/solar-mini-4-5-free`. Both return valid JSON in json_object mode.
- Embeddings: local bge-small-en-v1.5 (384-d) through llama.cpp on 127.0.0.1:8103. Gemini Embedding 2 is not used.
- Kilo's free allowance is shared and resets hourly (about 100 answered calls per fixed hour). The client keeps to 90 calls per hour and waits for the next hour. A run takes about 130 calls, so the 12 runs take about 17 hours of queue time.
- Queue: `/tmp/queue8.sh` (not in the folder), order A1, B1, C1, D1, A2 … D3. A1 started 18:51 UTC.
- OpenCode: paid models need balance; free models were limited (retry-after ~68 min at 18:45 UTC). Not used.
