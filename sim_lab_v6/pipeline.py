"""Stages 1-6 for one run. Routing reads agent labels (verdict, category); nothing here compares a confidence to a number."""
from __future__ import annotations
import json, re, threading, time, traceback, uuid
from concurrent.futures import ThreadPoolExecutor
from . import clean, sources as src
from .agents.base import Line
from .agents.cleaner.agent import Cleaner
from .agents.fetcher.agent import Fetcher
from .agents.filler.agent import Filler
from .agents.startup_judge.agent import StartupJudge
from .agents.verifier.agent import Verifier
from .config import ANCHORS, ATTRIBUTES, CONDITIONS, EMBED_MODEL, MAX_LOOPS, MODEL_C, SOURCES, SYNTH_QUERIES, TOP_K
from .contracts import ContractViolation, FieldDraft, HintClaim, SynthDraft
from .db import DB, J
from .embed import Embedder
from .llm import LLM, ModelUnavailable, assert_different_models
from .net import Net
from .supervisor import next_stage

JUDGE_QUERIES = {"funding": "raised a funding round led by investors", "hiring": "we are hiring, open roles, join the team", "own product": "our product platform software customers use",
                 "client services": "we design and build for clients, case studies, consulting services", "exit": "acquired by, acquisition announced, shut down", "fund": "pooled investment fund private equity SPV"}
SELF_EVIDENT = ("yc", "website", "website_about", "website_careers", "website_news", "website_events", "wikidata", "hn")   # reached through the company's own domain
RAW_CAP = {"ats": 8_000_000, "website_events": 400_000, "website_careers": 400_000}      # job boards and event pages are parsed again later, so they are kept whole
norm = lambda v: re.sub(r"[^a-z0-9]", "", str(v).lower())


def own_block(lines, who, others):
    """Code finds the lines that are about one person: a line that names them, and the lines under it on the same page until another founder is named."""
    names = lambda n: re.compile("|".join(rf"\b{re.escape(w)}\b" for w in {n.split()[0], n.split()[-1]}), re.I)
    me, rest, out, on = names(who), [names(n) for n in others], [], None
    for l in lines:
        if me.search(l.text):
            on = l.chunk_id; out.append(l)
        elif on is None or l.chunk_id != on or any(r.search(l.text) for r in rest):
            on = None
        else:
            out.append(l)
    return out


class Run:
    def __init__(self, seeds, condition, repeat, run_id, filler=None, verifier=None, workers=1, log=print):
        f, v, self.loop = CONDITIONS.get(condition, (None, None, True))
        self.filler_model, self.verifier_model = filler or f, verifier or v
        assert_different_models(self.filler_model, self.verifier_model)
        self.db, self.run_id, self.condition, self.repeat, self.workers, self.log = DB(), run_id, condition, repeat, workers, log
        self.db.migrate()
        self.net = Net(self.db, run_id)
        self.llm = LLM(self.db, run_id, seed=1000 * repeat + 7)
        self.emb = Embedder(self.db, run_id)
        self.fetcher, self.cleaner = Fetcher(self.llm, MODEL_C), Cleaner(self.llm, MODEL_C)
        self.judge, self.filler, self.verifier = StartupJudge(self.llm, self.filler_model), Filler(self.llm, self.filler_model), Verifier(self.llm, self.verifier_model)
        self.ctx = [src.Ctx(s["id"], s["name"], s.get("url")) for s in seeds]
        self.live, self._live_lock, self.errors = {}, threading.Lock(), []

    # ------------------------------------------------------------------ Stage 1: fetch
    def _fetch_one(self, c, source, pos, by):
        n = 0
        try:
            got = src.fetch(self.net, c, source)
        except (ValueError, KeyError, AttributeError, TypeError) as e:
            self.errors.append(f"fetch {c.id}/{source}: {type(e).__name__} {e}"); got = []
        for s, p in got:
            text = ""
            if p.ok:
                try:
                    text = clean.to_text(s.split(":")[0], p.body)
                except Exception as e:
                    self.errors.append(f"clean {c.id}/{s}: {type(e).__name__} {e}")
            self.db.insert("raw_responses", run_id=self.run_id, entity_id=c.entity_id, source=s, url=p.url, fetched_at=p.fetched_at, http_status=p.status, raw_body=p.body[:RAW_CAP.get(s.split(":")[0], 40_000)],
                           content_hash=p.content_hash, tool_label="live", cleaned_text=text[:60000])
            n += p.ok
        self.db.insert("ingestion_queue", run_id=self.run_id, entity_id=c.entity_id, source=source, position=pos, state="fetched" if n else "empty", planned_by=by,
                       content_hash=got[0][1].content_hash if got else None)
        return n

    def fetch(self, c, yc):
        c.yc = yc.get(c.domain) if c.domain else None
        c.entity_id = str(uuid.uuid4())
        self.db.insert("entities", id=c.entity_id, run_id=self.run_id, seed_id=c.id, kind="company", canonical_name=c.name, domain=c.domain)
        plan = self.fetcher.plan(c)
        for i, s in enumerate(plan):
            self._fetch_one(c, s, i, "fetcher")
        c.pages = {}

    def _anchored(self, c):
        return bool(self.db.one("SELECT 1 FROM raw_responses WHERE run_id=%s AND entity_id=%s AND source = ANY(%s) AND http_status=200 AND same_entity LIMIT 1", (self.run_id, c.entity_id, list(ANCHORS))))

    # ------------------------------------------------------------------ Stage 2: clean + identity + board ownership
    def known(self, c):
        rows = self.db.q("SELECT source, cleaned_text t FROM raw_responses WHERE run_id=%s AND entity_id=%s AND http_status=200 AND source IN ('yc','website','website_about') ORDER BY id", (self.run_id, c.entity_id))
        segs = [s for r in sorted(rows, key=lambda r: r["source"] != "yc") for s in clean.segments(r["t"])[:3]]
        return " ".join(segs)[:300] or "no description known"

    def clean_and_anchor(self, c):
        self.clean(c)
        tried = {r["source"] for r in self.db.q("SELECT source FROM ingestion_queue WHERE run_id=%s AND entity_id=%s", (self.run_id, c.entity_id))}
        for i, s in enumerate(a for a in ANCHORS if a not in tried):      # spec 5.2: Stage 4 needs one confirmed identity anchor
            if self._anchored(c):
                break
            if self._fetch_one(c, s, 50 + i, "anchor_policy"):
                self.clean(c)

    def clean(self, c):
        known = self.known(c)
        seen = set()
        for r in self.db.q("SELECT id, source, url, content_hash h, cleaned_text t FROM raw_responses WHERE run_id=%s AND entity_id=%s AND http_status=200 AND same_entity IS NULL ORDER BY id", (self.run_id, c.entity_id)):
            s = r["source"]
            if r["h"] in seen or not r["t"]:
                self.db.update("raw_responses", r["id"], same_entity=False, identity_note="duplicate or empty"); continue
            seen.add(r["h"])
            if s in SELF_EVIDENT:
                same, note = True, "own domain"
            elif s.startswith("ats:"):
                b = self.judge.board(c, known, s, r["t"], src.slug_of(r["url"]))
                same, note = b["board_verified"], b["board_company"]
                have = self.db.one("SELECT board_verified b FROM entities WHERE id=%s", (c.entity_id,))
                if not have["b"]:
                    self.db.update("entities", c.entity_id, board_verified=same, ats_provider=s[4:] if same else "rejected_collision", board_verdict={**b, "url": r["url"]})
            elif not c.url:                                  # a fund or SPV: its exact legal name was searched at the SEC
                same, note = True, "exact legal name"
            else:
                same, note = self.cleaner.same_company(c, known, s, " ".join(clean.segments(r["t"])[:6]))
            self.db.update("raw_responses", r["id"], same_entity=same, identity_note=note[:200])
        for pf, u, on in dict.fromkeys(c.links):
            self.db.insert("social_links", run_id=self.run_id, entity_id=c.entity_id, platform=pf, url=u, found_on=on)
        c.links = []

    # ------------------------------------------------------------------ Stage 3: embed
    def embed(self, cs):
        rows = self.db.q("SELECT r.id, r.entity_id e, r.source s, r.url u, r.cleaned_text t FROM raw_responses r WHERE r.run_id=%s AND r.same_entity AND r.entity_id = ANY(%s) "
                         "AND NOT EXISTS (SELECT 1 FROM chunks c WHERE c.raw_id=r.id) ORDER BY r.id", (self.run_id, [c.entity_id for c in cs]))
        todo = [(r, i, "\n".join(ch)) for r in rows for i, ch in enumerate(clean.chunks(r["t"]))]
        if not todo:
            return 0
        for (r, i, t), v in zip(todo, self.emb.embed([t for *_, t in todo])):
            cid = self.db.insert("chunks", run_id=self.run_id, entity_id=r["e"], raw_id=r["id"], source=r["s"], url=r["u"], ord=i, text=t, emb=v)
            for attr, val, pos in clean.pattern_hints(t.replace("\n", " ")):
                h = HintClaim(entity_id=str(r["e"]), attribute=attr, value=val, hint_type="pattern", source="regex_pattern", confidence=0.3)
                self.db.insert("hint_claims", run_id=self.run_id, chunk_id=cid, **{**h.model_dump(), "value": J(h.value)})
        return len(todo)

    def lines(self, c, qvec, k=TOP_K, exclude=(), exclude_url=None):
        rows = self.db.q("SELECT id, source, url, text FROM chunks WHERE run_id=%s AND entity_id=%s AND NOT (id = ANY(%s)) AND url <> %s ORDER BY emb <=> %s::vector LIMIT %s",
                         (self.run_id, c.entity_id, list(exclude), exclude_url or "", qvec, k))
        return [Line(t, r["url"], r["source"], r["id"]) for r in rows for t in r["text"].split("\n")]

    # ------------------------------------------------------------------ Stage 0: startup judgment
    def judge_one(self, c):
        ls, seen = [], set()
        heads = self.db.q("SELECT id, source, url, text FROM chunks WHERE run_id=%s AND entity_id=%s AND ord=0 AND source IN ('yc','website','sec_form_d','wikipedia') ORDER BY id", (self.run_id, c.entity_id))
        for r in heads:
            ls += [Line(t, r["url"], r["source"], r["id"]) for t in r["text"].split("\n")[:4 if r["source"] == "sec_form_d" else 2]]
        for v in self.emb.embed(list(JUDGE_QUERIES.values())):
            ls += self.lines(c, v, k=1)[:2]
        ls = [l for l in ls if not (l.text in seen or seen.add(l.text))]
        if not ls:
            self.db.update("entities", c.entity_id, verification_status="unverified", category="unclear", verification_evidence={"reason": "no usable page was fetched"}); return "unverified"
        for attempt in range(3):
            try:
                j = self.judge.judge(c, ls); break
            except ValueError as e:
                err = e
        else:
            raise ContractViolation(f"judge {c.id}: {err}")
        anchored = self._anchored(c)
        stage = next_stage("judged", j.category, anchored)
        self.db.update("entities", c.entity_id, category=j.category, startup_judgment=j.model_dump(mode="json"), verification_evidence=[e.model_dump(mode="json") for e in j.evidence],
                       verification_status={"field_fill": "verified", "stop": "rejected", "human_queue": "human_queue", "unverified": "unverified"}[stage])
        return stage

    # ------------------------------------------------------------------ Stage 5 helper: the Verifier's http_get
    def live_text(self, url, source, entity_id):
        with self._live_lock:
            lock = self.live.setdefault(url, [threading.Lock(), None])
        with lock[0]:
            if lock[1] is None:
                p = self.net.get(url, agent="verifier", tool="http_get", entity_id=entity_id)
                try:
                    lock[1] = clean.norm(clean.to_text(source.split(":")[0], p.body)) if p.ok else ""
                except Exception:
                    lock[1] = ""
            return lock[1]

    def _case(self, c, attr, d, qvec, own=None):
        if isinstance(d, SynthDraft):
            ev = [e for s in d.sentences for e in s.evidence]
            return {"attr": attr, "draft": d, "quote_found": bool(ev) and all(clean.quote_in(e.quote, self.live_text(str(e.url), e.source, c.entity_id)) for e in ev), "nearby": "", "others": [],
                    "foreign": [e.quote for e in ev if own is not None and e.quote not in {l.text for l in own}]}
        t = self.live_text(str(d.evidence_url), d.source, c.entity_id)
        q = clean.norm(d.evidence_quote)
        at = t.find(q)
        # Spec 4.4: hints flag contradictions. Code shows lines with a *different* value for the same field; the Verifier decides what they mean.
        others = []
        for h in self.db.q("SELECT h.value v, c.text t, c.url u, c.source s FROM hint_claims h JOIN chunks c ON c.id=h.chunk_id WHERE h.run_id=%s AND h.entity_id=%s AND h.attribute=%s ORDER BY h.id", (self.run_id, c.entity_id, attr)):
            line = next((x for x in h["t"].split("\n") if str(h["v"]) in x), None)
            if line and line != d.evidence_quote and norm(h["v"]) not in norm(d.value) and norm(d.value) not in norm(line) and line not in [o.text for o in others]:
                others.append(Line(line, h["u"], h["s"]))
        if self.verifier.strong:
            others = others[:3] + [l for l in self.lines(c, qvec, k=2, exclude_url=str(d.evidence_url))][:3]
        return {"attr": attr, "draft": d, "quote_found": at >= 0, "nearby": t[max(0, at - 90):at + len(q) + 90] if at >= 0 else "(not on the live page)", "others": others}

    # ------------------------------------------------------------------ Stages 4, 5, 5b, 6 for one entity
    def fill(self, c):
        rid, eid = self.run_id, c.entity_id
        qv = dict(zip([*ATTRIBUTES, *SYNTH_QUERIES], self.emb.embed([q for _, q in ATTRIBUTES.values()] + list(SYNTH_QUERIES.values()))))
        lead = self.db.one("SELECT value v FROM hint_claims WHERE run_id=%s AND entity_id=%s AND attribute='founder_names' ORDER BY id LIMIT 1", (rid, eid))
        founders = [n.strip() for n in re.split(r",| and ", lead["v"]) if n.strip()] if lead else []
        lead = founders[0] if founders else None
        tasks = {"description": (c.name, f"what {c.name} does, for whom, and one more fact about it.")}
        if lead:
            tasks["bio"] = (lead, f"who {lead} is: role at {c.name} and background. Write only about {lead}; leave out facts about other people.")
            qv["bio"] = self.emb.embed([f"{lead} {SYNTH_QUERIES['bio']}"], prefer_local=not self.emb.api_ok)[0]
        else:
            self.db.insert("unsure_claims", run_id=rid, entity_id=eid, attribute="bio", reason="no founder name was found in the evidence", missing_evidence=["founder name"])
        pending = {a: {"attr": a, "kind": "field"} for a in ATTRIBUTES} | {a: {"attr": a, "kind": "synth", "subject": s, "task": t} for a, (s, t) in tasks.items()}
        shown, last = {a: set() for a in pending}, {}
        for loop in range(1, (MAX_LOOPS if self.loop else 1) + 1):
            for a, i in pending.items():
                q = qv[a]
                if i.get("feedback"):
                    q = self.emb.embed([f"{ATTRIBUTES[a][1] if a in ATTRIBUTES else SYNTH_QUERIES[a]}. {i['feedback'][:200]}"], prefer_local=True)[0]
                i["hints"] = self.db.q("SELECT id, value, chunk_id FROM hint_claims WHERE run_id=%s AND entity_id=%s AND attribute=%s AND hint_type='pattern' AND NOT resolved ORDER BY id LIMIT 3", (rid, eid, a))
                ls = self.lines(c, q) if loop == 1 else self.lines(c, q, k=TOP_K - 1, exclude=shown[a] if i["kind"] == "field" else ())
                if loop > 1:                              # a later loop starts from the place where a hint was seen
                    ids = [h["chunk_id"] for h in i["hints"] if h["chunk_id"]][:2]
                    ls = [Line(t, r["url"], r["source"], r["id"]) for r in self.db.q("SELECT id, source, url, text FROM chunks WHERE id = ANY(%s)", (ids,)) for t in r["text"].split("\n")] + ls
                if a == "bio":                            # only the part of a page that is about this person can support a sentence about them
                    ls = i["own"] = own_block(ls, i["subject"], [n for n in founders if n != i["subject"]])
                if a == "description" and loop == 1:      # start from what the profile and the homepage say first, then what retrieval found
                    top = self.db.q("SELECT source, url, text, id FROM chunks WHERE run_id=%s AND entity_id=%s AND ord=0 AND source IN ('yc','website','website_about','wikipedia') ORDER BY id", (rid, eid))
                    ls = [Line(t, r["url"], r["source"], r["id"]) for r in top for t in r["text"].split("\n")[:2]] + ls
                elif a == "description":
                    ls = ls[:6] + [l for l in self.lines(c, q, k=2, exclude_url=ls[0].url)[:4]] if ls else ls
                i["lines"] = list({(l.text, l.url): l for l in ls}.values())
                shown[a] |= {l.chunk_id for l in ls}
            inv = {a: str(uuid.uuid4()) for a in pending}
            drafts = self.filler.run(c, list(pending.values()))
            cases, nxt = [], {}
            for a, (d, guess) in drafts.items():
                if guess:
                    self.db.insert("hint_claims", run_id=rid, entity_id=eid, attribute=a, value=J(guess), hint_type="weak_model", source=f"{self.filler_model}_guess", confidence=0.3)
                empty = d.declared_unknown if isinstance(d, FieldDraft) else not d.sentences
                if empty:
                    unread = [h for h in pending[a]["hints"] if h["chunk_id"] not in shown[a]]
                    if self.loop and loop < MAX_LOOPS and unread:         # weak output is not wasted: point the next loop at the hint
                        nxt[a] = {**pending[a], "feedback": f"A text search saw \"{unread[0]['value']}\". Check the lines around it."}
                        self.db.insert("feedback_loops", run_id=rid, entity_id=eid, attribute=a, loop_index=loop, filler_invocation_id=inv[a])
                    else:
                        self.db.insert("unsure_claims", run_id=rid, entity_id=eid, attribute=a, reason="Filler declared unknown: no evidence line states the value" + (f" (after {loop} loops)" if loop > 1 else ""),
                                       missing_evidence=[a], verifier_verdict_id=last.get(a))
                else:
                    if isinstance(d, FieldDraft):
                        for h in d.hint_used or []:
                            self.db.update("hint_claims", int(h), used_by=inv[a])
                        if d.is_inferred:
                            self.db.insert("hint_claims", run_id=rid, entity_id=eid, attribute=a, value=J(d.value), hint_type="indirect", source="inferred_by_filler", confidence=0.5, used_by=inv[a])
                    cases.append(self._case(c, a, d, qv[a], pending[a].get("own")))
            verdicts = self.verifier.run(c, cases) if cases else {}
            for i in cases:
                a, d, v = i["attr"], i["draft"], verdicts.get(i["attr"])
                if v is None:                             # no usable verdict means nobody checked it, so it cannot be published
                    self.db.insert("unsure_claims", run_id=rid, entity_id=eid, attribute=a, reason="The Verifier gave no usable verdict", missing_evidence=[a], verifier_verdict_id=None)
                    self.errors.append(f"no verdict {c.id}/{a}"); continue
                vid = self.db.insert("verifier_verdicts", run_id=rid, entity_id=eid, attribute=a, verdict=v.verdict, confidence=v.confidence, reasoning=v.reasoning, instructions=v.instructions,
                                     missing_evidence=v.missing_evidence, rephrasing=v.rephrasing, quote_found=i["quote_found"], draft=d.model_dump(mode="json"), model=self.verifier_model)
                last[a] = vid
                self.db.insert("feedback_loops", run_id=rid, entity_id=eid, attribute=a, loop_index=loop, filler_invocation_id=inv[a], verdict_id=vid)
                if v.verdict == "supported" and i["quote_found"]:
                    self._publish(c, a, d, v, vid, loop)
                    continue
                if v.verdict == "supported":
                    note = "The quote was not found on the live page. Cite a different line."
                else:
                    note = f"Do not answer \"{d.value}\" again, it was rejected. " if isinstance(d, FieldDraft) else "The text was rejected. "
                    note += f"{v.reasoning} {' '.join(v.instructions)}"
                if self.loop and loop < MAX_LOOPS:
                    nxt[a] = {**pending[a], "feedback": note, "missing": v.missing_evidence}
                else:
                    self.db.insert("unsure_claims", run_id=rid, entity_id=eid, attribute=a, reason=f"{v.verdict}: {v.reasoning}", missing_evidence=v.missing_evidence, verifier_verdict_id=vid)
                    if isinstance(d, FieldDraft):
                        self.db.insert("hint_claims", run_id=rid, entity_id=eid, attribute=a, value=J(d.value), hint_type="weak_model", source="rejected_draft", confidence=0.3)
                if v.verdict == "contradicted" and a not in nxt:
                    self.db.insert("conflict_log", run_id=rid, entity_id=eid, attribute=a, draft=d.model_dump(mode="json"), reasoning=v.reasoning, verifier_verdict_id=vid)
            for a in nxt:
                self.db.q("UPDATE feedback_loops SET next_filler_invocation_id=%s WHERE run_id=%s AND entity_id=%s AND attribute=%s AND loop_index=%s", (str(uuid.uuid4()), rid, eid, a, loop))
            if not nxt:
                break
            tried = {r["source"] for r in self.db.q("SELECT source FROM ingestion_queue WHERE run_id=%s AND entity_id=%s", (rid, eid))}
            remaining = [s for s in SOURCES if s not in tried]
            if remaining:                                 # the Verifier may only ask; the Fetcher decides and fetches
                s = self.fetcher.extra(c, " | ".join(f"{a}: {i['feedback']}"[:130] for a, i in list(nxt.items())[:3]), remaining)
                if s and self._fetch_one(c, s, 100 + loop, "verifier_instruction"):
                    self.clean(c); self.embed([c])
            pending = nxt

    def _publish(self, c, a, d, v, vid, loop):
        if isinstance(d, SynthDraft):
            self.db.insert("generated_content", run_id=self.run_id, entity_id=c.entity_id, kind=a, subject=d.subject, text=" ".join(s.text for s in d.sentences), sentences=[s.model_dump(mode="json") for s in d.sentences],
                           used_quote_ids=d.used_quote_ids, verifier_verdict_id=vid, status="published")
            return
        self.db.insert("claims", run_id=self.run_id, entity_id=c.entity_id, attribute=a, value=J(d.value), evidence_quote=d.evidence_quote, evidence_url=str(d.evidence_url), source=d.source, confidence=v.confidence,
                       rephrasing=v.rephrasing, loops=loop, produced_by=f"filler:{self.filler_model}", is_inferred=d.is_inferred, verifier_verdict_id=vid)
        for h in self.db.q("SELECT id, value FROM hint_claims WHERE run_id=%s AND entity_id=%s AND attribute=%s AND NOT resolved", (self.run_id, c.entity_id, a)):
            x, y = norm(h["value"]), norm(d.value)
            if x and (x == y or (len(x) > 3 and x in y)):
                self.db.update("hint_claims", h["id"], resolved=True)

    # ------------------------------------------------------------------ the whole run
    def execute(self):
        t0, mark = time.time(), {}
        def pool(fn, items, n):
            def safe(c):
                try:
                    return fn(c)
                except (ModelUnavailable, ContractViolation) as e:
                    self.errors.append(f"{fn.__name__} {c.id}: {e}")
                except Exception as e:
                    self.errors.append(f"{fn.__name__} {c.id}: {type(e).__name__} {e}"); self.log(traceback.format_exc()[-900:])
            with ThreadPoolExecutor(n) as ex:
                return list(ex.map(safe, items))
        yc = src.load_yc_index(self.net)
        pool(lambda c: self.fetch(c, yc), self.ctx, 6); mark["fetch"] = round(time.time() - t0)
        pool(self.clean_and_anchor, self.ctx, max(1, self.workers)); mark["clean"] = round(time.time() - t0)
        n = self.embed(self.ctx); mark["embed"] = round(time.time() - t0)
        self.log(f"[{self.condition}{self.repeat}] {n} chunks at {mark['embed']}s")
        stages = dict(zip([c.id for c in self.ctx], pool(self.judge_one, self.ctx, max(1, self.workers)))); mark["judge"] = round(time.time() - t0)
        go = [c for c in self.ctx if stages[c.id] == "field_fill"]
        self.log(f"[{self.condition}{self.repeat}] judged at {mark['judge']}s: {len(go)} continue; {stages}")
        done = [0]
        def step(c):
            self.fill(c); done[0] += 1
            self.log(f"[{self.condition}{self.repeat}] {done[0]}/{len(go)} {c.id} at {round(time.time() - t0)}s")
        pool(step, go, self.workers); mark["fill"] = round(time.time() - t0)
        self.db.update("runs", self.run_id, key="run_id", meta={"timing_s": mark, "errors": self.errors, "embed_model": EMBED_MODEL, "stages": stages})
        return stages
