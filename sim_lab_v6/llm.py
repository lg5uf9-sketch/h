"""LLM access. Two backends: llama.cpp on localhost and the keyless Kilo gateway (third-party lists say 200 free requests/hour/IP; our log shows 100)."""
from __future__ import annotations
import fcntl, json, os, re, threading, time
import httpx
from . import serve
from .config import CACHE, MODELS

KILO_URL = "https://api.kilo.ai/api/gateway/chat/completions"
KILO_PER_HOUR = 99   # one under the 100 answered calls seen per hour
_RESTART = threading.Lock()
_LEDGER = CACHE / "kilo_calls.json"


class ModelUnavailable(RuntimeError):
    pass


def assert_different_models(filler: str, verifier: str):
    a, b = MODELS[filler], MODELS[verifier]
    if a.key == b.key or a.family == b.family:
        raise SystemExit(f"FATAL: Filler ({a.key}) and Verifier ({b.key}) share a model family: epistemic entanglement")


def _kilo_window(event):
    """The keyless allowance is 100 answered calls per fixed hour; the hour starts at the first call after the last one ended.
    Inferred from our own call log on 2026-12-23 (three windows, each cut off after 99 or 100 answers), not from documentation.
    "ask" waits until a call fits, "limit" records that the gateway said the hour is used up. The ledger is shared by every process on this machine."""
    CACHE.mkdir(exist_ok=True)
    while True:
        with open(_LEDGER, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            now, w = time.time(), json.loads(f.read() or "{}")
            if not isinstance(w, dict) or now > w.get("start", 0) + 3610:
                w = {"start": now, "n": 0}
            if event == "limit":
                w["n"] = KILO_PER_HOUR
                w["start"] = max(w["start"], now - 3600 + 60)              # look again after a minute at the earliest
            ok = event == "limit" or w["n"] < KILO_PER_HOUR
            w["n"] += event == "ask" and ok
            f.seek(0); f.truncate(); f.write(json.dumps(w))
            if ok:
                return
            wait = w["start"] + 3611 - now
        time.sleep(max(1, min(wait, 30)))


def close_brackets(t):
    """Syntax only: append closers a complete answer forgot (Solar drops the last '}' of nested JSON). No content is added or changed."""
    stack, instr, esc = [], False, False
    for ch in t:
        if instr:
            esc, instr = (ch == "\\" and not esc), not (ch == '"' and not esc)
        elif ch == '"':
            instr = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]" and stack:
            stack.pop()
    return t if instr else t + "".join(reversed(stack))


def parse_json(text: str, complete=False):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        if complete:
            try:
                return json.loads(close_brackets(text))
            except json.JSONDecodeError:
                pass
        m = re.search(r"(\{.*\}|\[.*\])", text, flags=re.S)
        if m:
            return json.loads(m.group(1))
        raise


class LLM:
    def __init__(self, db, run_id, seed=0, temperature=0.2):
        self.db, self.run_id, self.seed, self.temperature = db, run_id, seed, temperature
        self.http = httpx.Client(timeout=180)
        self._locks = {k: threading.Lock() for k in MODELS}

    def call(self, model_key, *, agent, system, user, schema=None, max_tokens=300, entity_id=None, slot=0, purpose=""):
        m = MODELS[model_key]
        body = {"model": m.remote_id, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "temperature": self.temperature, "max_tokens": max_tokens, "seed": self.seed, **dict(m.extra)}
        last = ""
        attempt = 0
        while attempt < 6:
            t0, status, out, usage, served, raw = time.monotonic(), 0, None, {}, m.remote_id, ""
            try:
                if m.backend == "local":
                    if schema:
                        body["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "schema": schema}}
                    body.update(id_slot=slot, cache_prompt=True, seed=self.seed + attempt)
                    with self._locks[m.key]:
                        r = self.http.post(f"http://127.0.0.1:{m.port}/v1/chat/completions", json=body)
                else:
                    _kilo_window("ask")
                    r = self.http.post(KILO_URL, json=body)
                status = r.status_code
                d = r.json()
                if status == 200 and "choices" in d:
                    usage, served = d.get("usage") or {}, d.get("model") or m.remote_id
                    if m.backend == "kilo" and served.split(":")[0] != m.remote_id.split(":")[0]:
                        raise ModelUnavailable(f"gateway served {served}, not {m.remote_id}")   # would break A != B
                    raw = d["choices"][0]["message"].get("content") or ""
                    out = parse_json(raw, d["choices"][0].get("finish_reason") == "stop")
                else:
                    last = json.dumps(d)[:200]
            except (httpx.HTTPError, json.JSONDecodeError, ValueError) as e:
                last = f"{type(e).__name__}: {str(e)[:120]}"
            ok = out is not None
            self.db.insert("tool_call_log", run_id=self.run_id, entity_id=entity_id, agent=agent, tool=f"llm:{m.key}", target=purpose or agent,
                           status="ok" if ok else "error", http_status=status, duration_ms=int((time.monotonic() - t0) * 1000), tool_label="live",
                           meta={"served_model": served, "usage": {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens")}, "error": None if ok else last, "raw": None if ok else raw[:3000]})
            if ok:
                return out
            if m.backend == "local" and "Connect" in last or "RemoteProtocol" in last or "ReadError" in last:
                with _RESTART:                 # the server died (usually killed for memory): start it again, then retry
                    serve.main()
            if "PROMOTION_MODEL_LIMIT" in last:                    # not a failed attempt: the shared hour is used up, so wait for the next one
                _kilo_window("limit")
                continue
            if m.backend == "kilo":
                time.sleep(min(30, 3 * 2 ** attempt))
            attempt += 1
        raise ModelUnavailable(f"{m.key}: {last}")
