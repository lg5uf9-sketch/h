# Sim 7 — status (as of 2026-12-25)

## Where it stands
- Sim 7 has NOT been run. No results_*.json for Sim 7 exist. The test set is NOT frozen (no tag `sim7-test-set-v1`).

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
- Gemma 4 26B/31B and Gemini Embedding 2 via AI Studio, as specified. The API key was given in chat; it is not stored in this folder. It should be rotated after the runs.

## Decisions taken (owner, 2026-12-25)
- Q1 stop companies: one row each, excluded from field accuracy and precision. Used only for stop-decision accuracy.
- Q2 gold unknown: counted in honesty only.
- Q3 coding rules: approved with M1–M4. Four added fields: lead_founder, lead_founder_role, linkedin_url, accelerator_batch.
- Stop companies: keep the six from the test set (not the memo's a16z/sequoia/angellist).
- Honesty: a guess on an unknown field counts as wrong.
- Human review of gold: waived by the owner for this run.

