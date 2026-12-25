from __future__ import annotations
import re
from pydantic import ValidationError
from ...config import ATTRIBUTES, QUESTIONS
from ...contracts import FieldDraft, VerifierVerdict
from ..base import A, Agent, CONF, E, S, clamp, obj
from ..skill import prompt

_FAIL = ["contradicted", "insufficient", "unclear"]
_SMALL = {"anyOf": [obj(quote_is_about=S(90), verdict=E(["supported"]), confidence=CONF),
                    obj(quote_is_about=S(90), verdict=E(_FAIL), confidence=CONF, instructions=A(S(90), 1, 1))]}


def by_case(r, attrs):
    """Match the reply's keys to the cases. Models write "CASE description" or "### CASE description", or drop the key when only one case is left."""
    if len(attrs) == 1:
        inner = [v for v in r.values() if isinstance(v, dict) and "verdict" in v]
        return {attrs[0]: r if "verdict" in r else inner[0] if len(inner) == 1 else {}}
    return {re.sub(r"^\W*case\W+", "", str(k), flags=re.I).strip(): v for k, v in r.items()}


class Verifier(Agent):
    """run(items) -> {attribute: VerifierVerdict}. item = {attr, draft, quote_found, nearby, others}."""
    name = "verifier"

    @staticmethod
    def _case(i):
        d = i["draft"]
        if isinstance(d, FieldDraft):
            o = "\n".join(f'- [{l.source}] "{l.text[:200]}"' for l in i["others"][:4])
            return (f"Field: {d.attribute}: {ATTRIBUTES[d.attribute][0]}. Value: {d.value}. Quote: \"{d.evidence_quote}\"\nCited page: {str(d.evidence_url)[:90]} "
                    f"(quote found on the live page: {'yes' if i['quote_found'] else 'NO'})\nText around the quote: \"{i['nearby'][:260]}\"\nOther evidence:\n{o or '- none'}")
        s = "\n".join(f"Sentence {n + 1}: \"{x.text}\"\n  cites: " + (" | ".join(f'"{e.quote[:220]}"' + (f" [NOT from the part of the page about {d.subject}]" if e.quote in (i.get("foreign") or ()) else "") for e in x.evidence) or "NOTHING") for n, x in enumerate(d.sentences))
        return f"Generated {d.kind} of {d.subject}. All quotes found on live pages: {'yes' if i['quote_found'] else 'NO'}\n{s}"

    def _small_case(self, c, i):
        d = i["draft"]
        if not isinstance(d, FieldDraft):
            return f"Question: Do the cited quotes back every sentence?\n{self._case(i)}"
        o = "".join(f'\nAnother page says: "{l.text[:150]}"' for l in i["others"][:2])
        return f"Question: {QUESTIONS[d.attribute].format(c.name)}\nAnswer: {d.value}\nQuote: \"{d.evidence_quote}\"{'' if i['quote_found'] else ' (this quote is NOT on the live page)'}{o}"

    @staticmethod
    def _unbacked(d):
        """Code finds: names and numbers in a sentence that none of its quotes contain. The Verifier decides what that means."""
        out = []
        for s in d.sentences:
            q = " ".join(e.quote for e in s.evidence).lower() + " " + d.subject.lower()
            out += [w for w in re.findall(r"\b(?:[A-Z][A-Za-z]{2,}|[$€£]?\d[\d,.]*[MKB]?)\b", s.text[1:]) if w.lower().rstrip(".,") not in q]
        return list(dict.fromkeys(out))[:5]

    def _small(self, c, i):
        d, who = i["draft"], dict(entity_id=c.entity_id, slot=2, purpose=i["attr"])
        if isinstance(d, FieldDraft):                                            # read the quote first, then compare
            a = self.ask(prompt("verifier", "read_small"), f"Text: \"{d.evidence_quote}\"\nQuestion: {QUESTIONS[d.attribute].format(c.name)}", obj(answer=S(50)), max_tokens=30, **who)["answer"]
            return self.ask(prompt("verifier", "verify_small"), f"{self._small_case(c, i)}\nA second reader, given only the quote, answered: {a}", _SMALL, max_tokens=130, **who)
        w = self._unbacked(d)
        return self.ask(prompt("verifier", "synth_small"), f"{self._case(i)}\nWords in the text that no quote contains: {', '.join(w) or 'none'}", _SMALL, max_tokens=130, **who)

    @staticmethod
    def _verdict(r) -> VerifierVerdict:
        lst = lambda k: [str(x) for x in ([r[k]] if isinstance(r.get(k), str) else r.get(k) or []) if str(x).strip()] or None
        return VerifierVerdict(verdict=str(r.get("verdict")).lower(), confidence=clamp(r.get("confidence")), reasoning=str(r.get("reasoning") or (r.get("quote_is_about") and f"The quote is about: {r['quote_is_about']}") or ""), instructions=lst("instructions"),
                               missing_evidence=lst("missing_evidence"), rephrasing=r.get("rephrasing") or None)

    def run(self, c, items):
        """{attribute: verdict}. A case without a valid verdict after three tries is left out; the caller then treats it as not checked."""
        if self.strong:
            return self._batch(c, items)
        out = {}
        for i in items:
            for attempt in range(3):
                try:
                    out[i["attr"]] = self._verdict(self._small(c, i))
                    break
                except ValidationError:
                    pass
        return out

    def _batch(self, c, items):
        out = {}
        for attempt in range(3):
            todo = [i for i in items if i["attr"] not in out]
            cases = "\n\n".join(f"### CASE {i['attr']}\n{self._case(i)}" for i in todo)
            user = (f"Company: {c.name} ({c.domain})\nJudge each case separately.\n\n{cases}\n\nReply with one JSON object that has a key for every case: "
                    '{"<case>":{"reasoning":"2 sentences","verdict":"supported|insufficient|contradicted|unclear","confidence":0.0,'
                    '"instructions":["required unless supported"],"missing_evidence":["..."],"rephrasing":"better wording of the value, or null"}}')
            r = self.ask(prompt("verifier", "verify") + "\n\nFor generated texts: " + prompt("verifier", "synth"), user, None, entity_id=c.entity_id, max_tokens=2200, purpose="batch:" + ",".join(sorted(i["attr"] for i in todo)))
            r = by_case(r, [i["attr"] for i in todo])
            for i in todo:
                try:
                    out[i["attr"]] = self._verdict(r.get(i["attr"]) or {})
                except (ValidationError, AttributeError):
                    pass
            if len(out) == len(items):
                break
        return out
