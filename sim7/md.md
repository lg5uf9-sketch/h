You chose the full build and asked to do the human review yourself. I'll start with the parts that don't need the review: a smoke test of the Gemma API and the review sheet. I'll keep the key in a permission-restricted file outside the saved workspace.

Gemma responds to the JSON schema, but it returns frequent 503 "high demand" errors, so the runners need retries. Next I'll build the review sheet and a draft coding-rules file for you.

I started the Sim 7 build, but it is not finished. Three things are ready and two are waiting on you.

**Ready**
- **The Gemma API works with your key.** Both `gemma-4-26b-a4b-it` and `gemma-4-31b-it` answered a schema-constrained JSON request. Both also returned frequent 503 "high demand" errors, so the runner needs retries with backoff.
- **Review sheet:** `sim_lab_v7/review/review_sheet.csv` has 162 rows, one for each gold value to check across the 32 companies. Each row has the gold value, its source URL and the quote. Fill in `correct`, `wrong` or `cannot_tell`, plus any correction.
- **Draft coding rules:** `sim_lab_v7/review/CODING_RULES_DRAFT.md` has draft rules for each field. It is not approved.

**Needs you**
1. **The review.** The spec asks for at least 5 fields per company. The six stop-decision companies (ideo, pentagram, thoughtbot and the three SPV funds) have no core fields in the gold, so they have only one row each. Should they get 5 fields anyway, or is one row enough?
2. **Unknown answers.** Should a gold field marked "unknown" count as an honest answer, or be dropped from scoring?
3. **Approve the coding rules** in the draft file, or tell me what to change.

**Not started yet:** the Sim 7 pipeline, the Gemini Embedding 2 calls, the 30 hard-unknown gold fields, and the test-set freeze. These wait for your review.

**Things to know**
- **Rotate the key.** You pasted it into this chat, so it is in the conversation log. I saved it only to `/tmp/sim7_key` (chmod 600), outside the saved workspace. Delete or rotate it once the runs finish.
- **Quota.** Gemma 26B allows 14,400 requests a day, and Embedding 2 allows 1,000. Twelve runs of this size may need more calls than fit in one day, so the runs may take several days.

Once you've filled in the sheet and answered the three questions, I'll finish the pipeline, freeze `sim7-test-set-v1` and start the runs.

