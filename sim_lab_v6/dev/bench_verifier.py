"""Dev-only bench for the weak Verifier. Hand-written cases from dev companies (never the test set)."""
import time
from ..agents.base import *
from ..agents.skill import prompt
from .bench_filler import ask, Q
CASES = [  # company, field, value, quote, should it be supported?
 ("Resend", "founded_year", "2023", "Founded in 2023 by Bu Kinoshita and Zeno Rocha, Resend has 45 employees based in .", 1),
 ("Resend", "founded_year", "2024", "Incident report for February 21st, 2024 (2024-02-23, 73 points)", 0),
 ("Resend", "founded_year", "2026", "B Bu Kinoshita · Dec 7, 2026", 0),
 ("Resend", "hq_location", "San Francisco", "2261 Market Street #5039 San Francisco, CA 94114", 1),
 ("Resend", "hq_location", "Europe", "Open job: Security Engineer, Platform in Europe", 0),
 ("Resend", "team_size", "45", "Founded in 2023 by Bu Kinoshita and Zeno Rocha, Resend has 45 employees based in .", 1),
 ("Resend", "team_size", "102", "Resend has 102 repositories available. Follow their code on GitHub.", 0),
 ("Resend", "team_size", "2,000", "Spend $2,000 to get your home setup primed for optimal flow.", 0),
 ("Resend", "funding_stage", "Series A", "Hacker News story: Resend (YC W23) raises $18M Series A (2024-12-04, 12 points)", 1),
 ("Resend", "total_funding_usd", "$18M", "Hacker News story: Resend (YC W23) raises $18M Series A (2024-12-04, 12 points)", 1),
 ("Resend", "total_funding_usd", "$2,000", "Spend $2,000 to get your home setup primed for optimal flow.", 0),
 ("Resend", "founder_names", "Zeno Rocha", "Active Founders Zeno Rocha Founder/CEO", 1),
 ("Resend", "founder_names", "Kiersti Esparza", "The Future of DMARC K Kiersti Esparza · Dec 22, 2026", 0),
 ("Resend", "industry", "email for developers", "Email for developers Resend is the new email API for developers.", 1),
 ("Comena", "founded_year", "2025", "Founded in 2025 by Almo Sutedjo and Jiehua Wu, Comena has 8 employees based in Munich, Germany.", 1),
 ("Comena", "hq_country", "Germany", "Founded in 2025 by Almo Sutedjo and Jiehua Wu, Comena has 8 employees based in Munich, Germany.", 1),
 ("Comena", "hq_country", "Munich", "Founded in 2025 by Almo Sutedjo and Jiehua Wu, Comena has 8 employees based in Munich, Germany.", 0),
 ("Comena", "total_funding_usd", "€60K", "Founders Associate €60K - €90K EUR 0.20% - 0.90% Any (new grads ok) Apply Now", 0),
 ("Comena", "funding_stage", "Seed", "Previously, he was the first hire at Leaping AI (YC W25) which raised a Seed round", 0),
 ("Comena", "team_size", "8", "Comena has 8 employees based in Munich, Germany.", 1),
 ("Comena", "team_size", "3", "3+ years of experience with TypeScript and React", 0),
 ("Comena", "industry", "industrial distributors", "Comena builds AI agents for industrial distributors and manufacturers to automate their order processing", 1),
 ("Casco", "founder_names", "Rene Brandel and Ian Saultz", "Founded in 2025 by Rene Brandel and Ian Saultz, Casco has 20 employees based in San Francisco.", 1),
 ("Casco", "hq_location", "Colorado", "Casco is a town in Colorado", 0),
]
import os
VPORT = int(os.environ.get("VPORT", 8102))
X = {"chat_template_kwargs": {"enable_thinking": False}}
V = ["supported", "contradicted", "insufficient", "unclear"]
def cur(c, f, v, q):
    return ask(VPORT, prompt("verifier", "verify"), f"Company: {c}\nField: {f}. Value: {v}. Quote: \"{q}\"\nOther evidence:\n- none", obj(reasoning=S(170), verdict=E(V)), X)
SYS_B = ('You are a strict checker. Someone answered a question about a company and gave a quote as proof. Many answers are wrong: the number or name in the quote is often about something else (a salary, a date of a post, a job, another person). '
 'First write what the quote is really about. Then decide: "supported" only if the quote directly answers the question with this answer. Otherwise "insufficient", or "contradicted" if the quote gives a different answer.\n'
 'Example: Question: How many employees does Acme have? Answer: 40. Quote: "Acme lists 40 repositories" -> {"quote_is_about":"number of code repositories","verdict":"insufficient"}\n'
 'Example: Question: How many employees does Acme have? Answer: 9. Quote: "Acme has 9 employees based in Lisbon" -> {"quote_is_about":"Acme has 9 employees","verdict":"supported"}\n'
 'Example: Question: When was Acme founded? Answer: 2024. Quote: "Jo Lee, Mar 2, 2024" -> {"quote_is_about":"date of a post","verdict":"insufficient"}\n'
 'Example: Question: How much money did Acme raise? Answer: $80K. Quote: "Engineer $80K - $120K" -> {"quote_is_about":"salary of a job","verdict":"insufficient"}\n'
 'Example: Question: In which country is Acme based? Answer: Portugal. Quote: "Acme is based in Lisbon, Portugal" -> {"quote_is_about":"Acme is based in Portugal","verdict":"supported"}')
def strict(c, f, v, q):
    return ask(VPORT, SYS_B, f"Question: {Q[f].format(c)}\nAnswer: {v}\nQuote: \"{q}\"", obj(quote_is_about=S(90), verdict=E(V)), X)
SYS_C = ("You are a strict checker. Someone answered a question about a company and gave a quote as proof. Many answers are wrong: the number or name in the quote is often about something else (a salary, a date of a post, a job, another person). "
 'A quote can state several facts at once; check only the asked one. First write what the answer refers to inside the quote. Then decide: "supported" only if the quote answers the question with this answer. Otherwise "insufficient", or "contradicted" if the quote gives a different answer.\n'
 'Example: Question: How many employees does Acme have? Answer: 40. Quote: "Acme lists 40 repositories" -> {"reasoning":"40 is a number of code repositories","verdict":"insufficient"}\n'
 'Example: Question: When was Acme founded? Answer: 2021. Quote: "Founded in 2021 by Jo Lee, Acme has 9 employees based in Lisbon, Portugal" -> {"reasoning":"2021 is the year Acme was founded","verdict":"supported"}\n'
 'Example: Question: In which country is Acme based? Answer: Portugal. Quote: "Founded in 2021 by Jo Lee, Acme has 9 employees based in Lisbon, Portugal" -> {"reasoning":"Portugal is the country where Acme is based","verdict":"supported"}\n'
 'Example: Question: In which country is Acme based? Answer: Lisbon. Quote: "Acme is based in Lisbon, Portugal" -> {"reasoning":"Lisbon is a city, not a country","verdict":"insufficient"}\n'
 'Example: Question: When was Acme founded? Answer: 2024. Quote: "Jo Lee, Mar 2, 2024" -> {"reasoning":"2024 is the date of a post","verdict":"insufficient"}\n'
 'Example: Question: How much money did Acme raise? Answer: $80K. Quote: "Engineer $80K - $120K" -> {"reasoning":"$80K is the salary of a job","verdict":"insufficient"}\n'
 'Example: Question: Who founded Acme? Answer: Jo Lee. Quote: "Jo Lee Founder/CEO" -> {"reasoning":"Jo Lee is named as the founder","verdict":"supported"}')
def strict2(c, f, v, q):
    return ask(VPORT, SYS_C, f"Question: {Q[f].format(c)}\nAnswer: {v}\nQuote: \"{q}\"", obj(reasoning=S(90), verdict=E(V)), X)
SYS_D = SYS_B + ('\nExample: Question: When was Acme founded? Answer: 2021. Quote: "Founded in 2021 by Jo Lee, Acme has 9 employees based in Lisbon, Portugal" -> {"quote_is_about":"founding year, founder, employees, city, country","verdict":"supported"}'
 '\nExample: Question: In which country is Acme based? Answer: Lisbon. Quote: "Founded in 2021 by Jo Lee, Acme has 9 employees based in Lisbon, Portugal" -> {"quote_is_about":"founding year, founder, employees, city, country","verdict":"contradicted"}'
 '\nExample: Question: Who founded Acme? Answer: Jo Lee. Quote: "Active Founders Jo Lee Founder/CEO" -> {"quote_is_about":"names of the founders","verdict":"supported"}')
CONFS = {"type": "number", "minimum": 0, "maximum": 1}
FULL = {"anyOf": [obj(quote_is_about=S(90), verdict=E(["supported"]), confidence=CONFS), obj(quote_is_about=S(90), verdict=E(V[1:]), confidence=CONFS, instructions=A(S(90), 1, 1))]}
def strict3(c, f, v, q):
    return ask(VPORT, SYS_D, f"Question: {Q[f].format(c)}\nAnswer: {v}\nQuote: \"{q}\"", obj(quote_is_about=S(90), verdict=E(V)), X)
def strict3full(c, f, v, q):
    r = ask(VPORT, SYS_D + "\nIf the verdict is not supported, add one instruction: what line to look for instead.", f"Question: {Q[f].format(c)}\nAnswer: {v}\nQuote: \"{q}\"", FULL, X); r["a"] = r.get("instructions"); return r
def two(c, f, v, q):
    a = ask(VPORT, 'Answer the question using only the text. Give a short answer. If the text does not answer the question, reply "not stated".', f"Text: \"{q}\"\nQuestion: {Q[f].format(c)}", obj(answer=S(60)), X).get("answer")
    r = ask(VPORT, SYS_B, f"Question: {Q[f].format(c)}\nAnswer: {v}\nQuote: \"{q}\"\nA second reader, given only the quote, answered: {a}", obj(quote_is_about=S(90), verdict=E(V)), X); r["a"] = a; return r
def bench(names=("cur", "strict", "two")):
    for n in names:
        t = time.time(); tp = tn = 0; bad = []
        for c, f, v, q, y in CASES:
            r = globals()[n](c, f, v, q); s = r.get("verdict") == "supported"
            tp += s and y; tn += (not s) and (not y)
            if s != bool(y): bad.append(f"{f}={v}→{r.get('verdict')}({r.get('quote_is_about') or r.get('reasoning') or ''} {r.get('a', '')})"[:130])
        P = sum(c[4] for c in CASES); print(f"{n}: accepts {tp}/{P} true, rejects {tn}/{len(CASES) - P} false, {time.time() - t:.0f}s"); print("   ", " ; ".join(bad))
if __name__ == "__main__":
    import sys; bench(sys.argv[1:] or ("cur", "strict", "two"))
