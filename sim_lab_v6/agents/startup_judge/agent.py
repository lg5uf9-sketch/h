import re
from ...contracts import CATEGORIES, EvidenceRef, StartupJudgment
from ..base import A, Agent, B, CONF, E, S, clamp, obj, render
from ..skill import prompt


# Short words a small model can choose between -> the spec's categories.
WORDS = {"startup": "startup", "scaleup": "scaleup", "mature software company": "established_saas", "agency": "agency", "fund": "spv_fund", "acquired": "acquired", "closed": "dead", "cannot tell": "unclear"}
ENDED = re.compile(r"acquired by|been acquired|was acquired|acquisition by|now part of|(?:is |has |have |are )?joining forces|shut(?:ting)? down|ceased operations|winding down|no longer operat", re.I)
_w = lambda t: set(re.findall(r"[a-z0-9]{4,}", t.lower()))


class StartupJudge(Agent):
    name = "startup_judge"

    def _judge_small(self, c, lines) -> StartupJudgment:
        """Three short steps: say in one sentence what the organisation is, say whether it makes its own product, then name its kind. One big JSON answer got 0 of 7 dev companies right."""
        shown = lines[:9]
        n, text = c.name, "\n".join(f"- {l.text[:220]}" for l in shown)
        d = str(self.ask(prompt("startup_judge", "describe_small"), f"{text}\n\nQuestion: What does {n} do, for whom, and how is it funded?", obj(answer=S(200)), entity_id=c.entity_id, slot=0, max_tokens=80, purpose="describe")["answer"]).strip()
        own = self.ask(prompt("startup_judge", "product_small"), f'Text: "{d}"\nDoes this organisation make its own software product?', obj(answer=E(["yes", "no"])), entity_id=c.entity_id, slot=0, max_tokens=10, purpose="own_product")["answer"] == "yes"
        said = any(ENDED.search(l.text) for l in shown)                          # spec 5.1: acquired or dead needs an explicit statement
        words = [w for w in WORDS if not (own and w in ("agency", "fund")) and (said or w not in ("acquired", "closed"))]      # its own answer narrows its own choice
        r = self.ask(prompt("startup_judge", "label_small"), f'Text: "{d}"', obj(answer=E(words), confidence=CONF), entity_id=c.entity_id, slot=0, max_tokens=30, purpose="judge")
        cat = WORDS[r["answer"]]
        ev = sorted(shown, key=lambda l: -len(_w(l.text) & _w(d)))[:3]          # code finds the shown lines the sentence was read from
        return StartupJudgment(is_startup=cat in ("startup", "scaleup"), category=cat, reasoning=f"{d} This reads as: {r['answer']}.", confidence=clamp(r["confidence"]),
                               evidence=[EvidenceRef(quote=l.text, url=l.url, source=l.source) for l in ev], signals_used=["what it does", "for whom", "how it is funded", "own product: " + ("yes" if own else "no")])

    def judge(self, c, lines) -> StartupJudgment:
        if not self.strong:
            return self._judge_small(c, lines)
        text, ids = render(lines, 6000)
        schema = obj(reasoning=S(220), signals_used=A(S(40), 1, 3), lines=A(E(ids), 1, 3), category=E(CATEGORIES), is_startup=B, confidence=CONF)
        r = self.ask(prompt("startup_judge", "judge"), f"Organisation: {c.name} ({c.domain or 'no website'})\n{text}\nJSON keys: reasoning, signals_used, lines, category, is_startup, confidence",
                     schema, entity_id=c.entity_id, slot=0, max_tokens=260, purpose="judge")
        ev = [ids[k] for k in dict.fromkeys(r.get("lines") or []) if k in ids]
        return StartupJudgment(is_startup=bool(r["is_startup"]), category=r["category"], reasoning=r["reasoning"], confidence=clamp(r["confidence"]),
                               evidence=[EvidenceRef(quote=l.text, url=l.url, source=l.source) for l in ev], signals_used=[str(s) for s in r["signals_used"]])

    def _board_small(self, c, known, source, text, link):
        """One plain question per call. When code found a literal link, the agent reads that line; otherwise it compares what the two businesses do."""
        ask = lambda sec, user, schema, step, n=60: self.ask(prompt("startup_judge", sec), user, schema, entity_id=c.entity_id, slot=0, max_tokens=n, purpose=f"board:{source}:{step}")["answer"]
        about = " ".join(l for l in text.split("\n") if not re.match(r"Open job|Web addresses", l))[:700]
        does = str(ask("board_employer", f'Job post: "{about}"\n\nQuestion: What does the employer {c.name} do?', obj(answer=S(140)), "employer")).strip()
        if link:
            same = ask("board_link", f"Company website: {c.domain}\nWebsite found by a text search ({link[0]}): {link[1]}\nAre these two websites the same?", obj(answer=E(["yes", "no"])), "link", 20) == "yes"
            return {"board_company": does, "name_match": same, "domain_match": same, "confidence": 0.9 if same else 0.5}
        ours = str(ask("board_employer", f'Text: "{known[:300]}"\n\nQuestion: What does {c.name} do?', obj(answer=S(140)), "ours")).strip()
        it = lambda t: re.sub(re.escape(c.name), "It", t, flags=re.I)          # both carry the same name, so the name says nothing
        same = ask("board_compare", f'A: "{it(ours)}" B: "{it(does)}"', obj(answer=E(["yes", "no"])), "compare", 20) == "yes"
        return {"board_company": does, "name_match": same, "domain_match": False, "confidence": 0.8 if same else 0.5}

    def board(self, c, known, source, text, slug=""):
        # Code finds the literal link lines; whether they settle the question is the agent's call.
        head = next((l for l in text.split("\n") if l.startswith("Web addresses")), "")
        named = re.search(rf"(?<![\w.-]){re.escape(c.domain or '~')}(?![\w-])", head)
        link = ("written in the job posts", named.group(0)) if named else ("the site that links to this job board", c.domain) if any(g.lower() == slug.lower() for _, g in c.boards) else None
        if self.strong:
            r = self.ask(prompt("startup_judge", "board"), f'Ours: "{c.name} ({c.domain}): {known[:300]}"\nLink found by a text search: {": ".join(link) if link else "none"}\nBoard [{source}]: "{text[:1400]}"\nJSON keys: board_company, name_match, domain_match, confidence',
                         obj(board_company=S(90), name_match=B, domain_match=B, confidence=CONF), entity_id=c.entity_id, slot=0, max_tokens=90, purpose=f"board:{source}")
        else:
            r = self._board_small(c, known, source, text, link)
        # Spec 5.3 rules 4-6 are a definition of the label, applied to the agent's own two judgments.
        name, dom = bool(r["name_match"]), bool(r["domain_match"])
        return {"board_verified": name, "board_company": r["board_company"], "name_match": name, "domain_match": dom, "confidence": clamp(r["confidence"]),
                "missing_evidence": ["domain_link"] if name and not dom else []}
