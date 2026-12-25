from __future__ import annotations
import re
from ...config import ATTRIBUTES, QUESTIONS
from ...contracts import EvidenceRef, FieldDraft, SynthDraft, SynthSentence
from ..base import A, Agent, B, E, S, obj, render
from ..skill import prompt


# Output *formats* for the small model's grammar. They constrain how an answer is written, not which answer is right.
_STAGES = ["Pre-Seed", "Seed", "Series A", "Series B", "Series C", "Series D", "Series E", "Series F", "Series G", "Series H", "Bootstrapped"]
_COUNTRIES = ("United States|US|USA|United Kingdom|UK|Germany|France|Sweden|Israel|Belgium|India|Turkey|Türkiye|Mexico|Australia|Canada|Ireland|Denmark|Singapore|Spain|Portugal|Italy|Netherlands|Switzerland|Austria|Poland|Norway|Finland|Estonia|"
              "Lithuania|Latvia|Czech Republic|Czechia|Romania|Greece|Hungary|Ukraine|Japan|China|South Korea|Taiwan|Hong Kong|Indonesia|Vietnam|Philippines|Malaysia|Thailand|Pakistan|Bangladesh|New Zealand|Brazil|Argentina|Chile|Colombia|Peru|Egypt|Morocco|"
              "Nigeria|Kenya|Ghana|South Africa|United Arab Emirates|UAE|Saudi Arabia|Luxembourg|Iceland|Croatia|Serbia|Bulgaria|Slovenia|Slovakia|Cyprus|Malta").split("|")
FORMAT = {"founded_year": {"type": "string", "pattern": r"^(19|20)[0-9][0-9]$"}, "team_size": {"type": "string", "pattern": r"^([1-9][0-9,]{0,6}|not stated)$"},
          "total_funding_usd": {"type": "string", "pattern": r"^((US)?[$€£]?[0-9][0-9.,]{0,12} ?(K|M|B|k|m|b|thousand|million|billion)?|not stated)$"},
          "funding_stage": E(_STAGES), "founder_names": A(S(40), 1, 4), "industry": S(50), "hq_location": S(40), "hq_country": E(_COUNTRIES)}


_ids = lambda s: re.findall(r"L\d+", " ".join(map(str, s.get("lines") or [])))


def locate(value, lines):
    """Code finds: the evidence lines that literally contain the value the agent gave."""
    if re.fullmatch(r"[A-Z]{2,3}", str(value)):              # "US" is a country, "us" is a pronoun
        return [l for l in lines if re.search(rf"(?<![A-Za-z0-9]){value}(?![A-Za-z0-9])", l.text)]
    n = lambda t: re.sub(r"[^a-z0-9$€£.]+", " ", t.lower()).strip()
    v = n(str(value)).strip("$€£ ")
    return [l for l in lines if v and re.search(rf"(?<![a-z0-9.]){re.escape(v)}(?![a-z0-9])", n(l.text))]


class Filler(Agent):
    """run(items) -> {attribute: (draft, guess)}. Weak models get one call per item, strong models one call per entity."""
    name = "filler"

    def run(self, c, items):
        if self.strong:
            return self._batch(c, items)
        return {i["attr"]: (self._synth if i["kind"] == "synth" else self._field)(c, i) for i in items}

    # -- shared pieces -------------------------------------------------------------------------------------------
    @staticmethod
    def _notes(i):
        out = ""
        if i.get("hints"):
            out += "\nUnverified hints (check them against the lines): " + "; ".join(f"{h['value']}" for h in i["hints"][:3])
        if i.get("feedback"):
            out += "\nFeedback from the checker: " + i["feedback"][:350]
        return out

    @staticmethod
    def _own(i, ids):
        """For a text about one person: the ids of the lines that are about that person."""
        mine = {(l.text, l.url) for l in i.get("own") or []}
        k = [n for n, l in ids.items() if (l.text, l.url) in mine]
        return f" Use only these lines: {', '.join(k) or 'none'}." if "own" in i else ""

    @staticmethod
    def _draft(attr, r, ids, hints):
        """A value that no shown line contains is a guess: it is returned separately and becomes a hint, never a claim (spec 0.2, 4.4)."""
        cited, v = ids.get(str(r.get("line"))), r.get("value")
        v = ", ".join(map(str, v)) if isinstance(v, list) else "" if v is None else str(v).strip()
        unknown = FieldDraft(attribute=attr, declared_unknown=True)
        if not v or v.lower() in ("none", "unknown", "n/a", "not stated"):
            return unknown, str(r.get("guess") or "").strip()
        found, left_out = locate(v, ids.values()), ""
        if attr == "founder_names" and len(names := [n.strip() for n in re.split(r",| and |&", v) if n.strip()]) > 1:
            best = max(ids.values(), key=lambda l: sum(bool(locate(n, [l])) for n in names))      # one claim has one quote: keep the names that quote contains
            kept = [n for n in names if locate(n, [best])]
            found, v, left_out = [best] if kept else [], ", ".join(kept or names), ", ".join(n for n in names if n not in kept)
        inferred = bool(r.get("is_inferred")) and cited is not None
        l = cited if cited in found else (found[0] if found else cited if inferred else None)
        if l is None:
            return unknown, v
        used = [str(h["id"]) for h in hints or [] if str(h["value"]).lower() in v.lower() or v.lower() in str(h["value"]).lower()]
        return FieldDraft(attribute=attr, value=v, evidence_quote=l.text, evidence_url=l.url, source=l.source, is_inferred=inferred, hint_used=used or None), left_out

    @staticmethod
    def _synthdraft(i, r, ids):
        sents = []
        for s in (r.get("sentences") or [])[:4]:
            ev = [ids[k] for k in dict.fromkeys(_ids(s)) if k in ids]
            if str(s.get("text") or "").strip():
                sents.append(SynthSentence(text=s["text"].strip(), evidence=[EvidenceRef(quote=l.text, url=l.url, source=l.source) for l in ev]))
        return SynthDraft(kind=i["attr"], subject=i["subject"], sentences=sents, used_quote_ids=[k for s in (r.get("sentences") or [])[:4] for k in _ids(s) if k in ids]), ""

    # -- weak path: one item per call, output constrained by a grammar --------------------------------------------
    def _field(self, c, i):
        text, ids = render(i["lines"])
        if not ids:
            return FieldDraft(attribute=i["attr"], declared_unknown=True), ""
        rule = ' If no line states it, answer "not stated".' if "not stated" in str(FORMAT[i["attr"]]) else ""
        r = self.ask(prompt("filler", "field_small") + rule, f"{text}{self._notes(i)}\n\nQuestion: {QUESTIONS[i['attr']].format(c.name)}", obj(value=FORMAT[i["attr"]]),
                     entity_id=c.entity_id, slot=0, max_tokens=60, purpose=i["attr"])
        return self._draft(i["attr"], r, ids, i.get("hints"))

    def _synth(self, c, i):
        """Two sentences, each written from a pair of facts that come from two different pages where possible. The pair is what the sentence cites."""
        by = {}
        for l in i["lines"]:
            by.setdefault(l.url, []).append(l)
        cols = sorted(by.values(), key=len, reverse=True)[:2]
        pairs = [[col[n] for col in cols if n < len(col)] for n in range(2)] if len(cols) > 1 else [cols[0][n:n + 2] for n in (0, 2)] if cols else []
        sents, used = [], []
        for n, pair in enumerate(p for p in pairs if p):
            facts = "\n".join(f'- "{l.text[:240]}"' for l in pair)
            r = self.ask(prompt("filler", "synth_small"), f"{facts}{self._notes(i)}\n\nWrite one sentence about {i['subject']}.", obj(text=S(230)), entity_id=c.entity_id, slot=0, max_tokens=90, purpose=i["attr"])
            if str(r.get("text") or "").strip():
                sents.append(SynthSentence(text=r["text"].strip(), evidence=[EvidenceRef(quote=l.text, url=l.url, source=l.source) for l in pair]))
                used += [f"S{n + 1}.{k + 1}" for k in range(len(pair))]
        return SynthDraft(kind=i["attr"], subject=i["subject"], sentences=sents, used_quote_ids=used), ""

    # -- strong path: same instructions, one request per entity (keyless quota is counted per request) ------------
    def _batch(self, c, items):
        lines = list({(l.text, l.url): l for i in items for l in i["lines"]}.values())
        text, ids = render(lines, 14000)
        f = [i for i in items if i["kind"] == "field"]
        s = [i for i in items if i["kind"] == "synth"]
        user = f"Company: {c.name} ({c.domain})\nEvidence lines:\n{text}\n\n"
        if f:
            user += "FIELDS. Fill each one separately:\n" + "\n".join(f"- {i['attr']}: {ATTRIBUTES[i['attr']][0]}. Copy the value exactly as written in the line.{self._notes(i)}" for i in f) + "\n"
        if s:
            user += "TEXTS. Write 2 to 3 sentences each:\n" + "\n".join(f"- {i['attr']}: {i['task']}{self._own(i, ids)}{self._notes(i)}" for i in s) + "\n"
        user += ('Reply with one JSON object: {"fields":{"<field>":{"line":"L# or none","value":"...","is_inferred":false,"guess":"only when line is none"}},'
                 '"texts":{"<text>":{"sentences":[{"lines":["L# from one page","L# from another page"],"text":"one sentence that joins both lines"},{"lines":["L#"],"text":"..."}]}}}. For each text, first pick the two lines, then write.')
        r = self.ask(prompt("filler", "field") + "\n\n" + prompt("filler", "synth"), user, None, entity_id=c.entity_id, max_tokens=1600, purpose="batch:" + ",".join(i["attr"] for i in items))
        F, T = r.get("fields") or {}, r.get("texts") or {}
        out = {i["attr"]: self._draft(i["attr"], F.get(i["attr"]) or {}, ids, i.get("hints")) for i in f}
        out.update({i["attr"]: self._synthdraft(i, T.get(i["attr"]) or {}, ids) for i in s})
        return out
