# sim7-test-set-v1 (frozen 2026-12-25)

- 32 companies (`companies_30.json`), 26 product companies, 6 stop-decision companies.
- Gold: `gold_answers.json`. Six stop-decision companies have one row (category), excluded from field accuracy and precision.
- Unknown gold values: 17 in the core and new fields. Each is already recorded as unknown with a reason (from Sim 6).

## Deviation from the memo
The memo asks for 30 hard-unknown fields, each checked and listed with its sources. Not done: only 17 candidates exist, and a real check of each was not completed. No hard-unknown rows were added. The honesty result must say so.

## Review
Human review was waived by the owner. Quotes were checked by an AI agent (see reports/AI_REVIEW_CHECK.md).
