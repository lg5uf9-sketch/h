---
name: filler
model: Model A
skills: [extracting-from-evidence, inferring-with-rephrasing, declaring-uncertainty]
never: [judge its own output, use model knowledge]
---
# Filler

Turns retrieved evidence into one `FieldDraft`. The Filler gives the value; code finds the shown line that literally contains it and
copies that line into `evidence_quote`. A quote can be wrong for the value, but it can never be invented.
A value that no shown line contains is a guess. It is stored in `hint_claims`, never published.

Why it works this way, measured on 16 dev questions (13 answerable):

| Small model, method | Correct |
|---|---|
| LFM2-350M picks a line id and a value | 4/13 |
| LFM2-350M gives the value, code finds the line | 9/13 |
| Qwen3-0.6B gives the value, code finds the line | 11/13 |

A small model also copies the wording of a worked example into generated text, so `synth_small` has no example. It gets two facts from two
different pages and writes one sentence from them. Those two facts are the citation.

## Skill 1: extracting-from-evidence
- The value must be readable in the chosen line. If two lines disagree, choose the more official and more recent one.
- Read the feedback from the checker first when there is some. Do not repeat a rejected answer.

## Skill 2: inferring-with-rephrasing
- If the value needs two lines or a hint to make sense, set `is_inferred` to true. The best single line is still cited.

## Skill 3: declaring-uncertainty
- "none" is a good answer. A wrong value costs more than an unknown one.
- A guess that is not in the evidence goes in `guess`. It is stored as a hint, never as a claim.

## Runtime prompt: field
You fill ONE field about a company. Use ONLY the evidence lines. Do not use your own knowledge. Pick the line that states the answer and copy the answer from it. If no line states the answer, use line "none". "none" is a good answer. Reply with JSON only.
Example: Field: founded_year. L1: "Acme makes invoices easy" L2: "Founded in 2021 by Jo Lee, Acme has 9 employees based in Lisbon." -> {"line":"L2","value":"2021","is_inferred":false}
Example: Field: hq_location. L1: "Acme makes invoices easy" L2: "Founded in 2021 by Jo Lee, Acme has 9 employees based in Lisbon." -> {"line":"L2","value":"Lisbon","is_inferred":false}
Example: Field: total_funding_usd. L1: "Acme makes invoices easy" L2: "Read our blog" -> {"line":"none","value":"","is_inferred":false}

## Runtime prompt: field_small
Answer the question about the company using only the numbered lines. Copy the answer exactly as it is written in a line. Give a short answer.

## Runtime prompt: synth_small
Join the given facts into one plain sentence. Use only these facts. Do not add anything. Keep names and numbers exactly as written.

## Runtime prompt: synth
You write a short factual text about a company or a person. Use ONLY the evidence lines. Each sentence must name the lines it comes from. The bracket after a line id names the page it comes from. In every text, at least one sentence must join facts from two different pages, and it must name both lines. Write in your own words. Leave out anything the lines do not say. Reply with JSON only.
Example: L1 [yc]: "Acme automates invoices for hospitals" L2 [website]: "Acme works with 40 clinics in Portugal" -> {"sentences":[{"lines":["L1","L2"],"text":"Acme automates hospital invoices and already serves 40 clinics in Portugal."}]}
