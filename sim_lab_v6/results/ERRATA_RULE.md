# Rule for the second, corrected score

Written 2026-12-23 after the first scored run (B repeat 1) and before any A, C or D run had finished.

**Why it exists.** Reading B repeat 1 showed mistakes in the gold answers and in the scorer. The frozen test set and the primary scorer
(`evaluate.py`) stay as they are, and the primary score is always shown first. The corrected score is shown next to it, for every condition.

**Gold errata** (`gold_errata.json`)
1. When all runs are finished, every published core value scored `wrong` in any run goes into one list: company, field, value, quote, URL.
   The list carries no condition, repeat or model.
2. An entry is accepted only if the quoted page states that value for that company and that field, in words, on its own.
   A value for another company, an older round when a later total is public, a list page, a number that means something else: rejected.
3. An accepted value is added next to the gold value; if the gold value was "not public", the field becomes known.
4. The change applies to all runs of all conditions, including runs that did not answer (they now count as missed).

**Scorer change**: before founder names are compared, job titles and "@ company" are removed ("Jay Ram Founder/CEO, CEO @ HUD" -> "Jay Ram").
A value that is only a title is still wrong.

**Known bias.** Only gold mistakes that some system answered can be found this way, so the correction can only raise scores of systems that
publish, never of systems that stay silent. That is why it is the second score and not the first.

**Already seen when this rule was written** (all from B repeat 1): Pocket funding stage, Spott funding stage, Spott total funding, Mastra team size;
founder titles for HUD, Mercura and Beyond Reach Labs.

## Addendum, written after 11 of the 12 runs

**Not covered by the rule above, and found only after results were known.** The gold for Kernel's job board says `rejected_collision`, because the
Ashby slug `kernel` belongs to another company. The pipeline did not use that slug. It followed the link on kernel.sh/careers to `usekernel`, which is
Kernel's own board (its postings name the product, the site and the $60M Series B). All runs were therefore right, and the primary score marks all of
them wrong (`collisions: FOOLED`). In the corrected score the Kernel board counts as right when it is `usekernel` and wrong when it is `kernel`.
The change is the same for every condition. Autumn stays as it was: there the board at the slug really is another company's.
