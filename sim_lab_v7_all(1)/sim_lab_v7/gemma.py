"""Model client for Sim 7 without AI Studio.
Generation: Kilo gateway (free models, no login): F = nvidia/nemotron-3.5-lightning:free (Filler),
            V = upstage/solar-mini-4-5-free (Verifier and Judge). Kilo's free allowance is shared and resets hourly
            (about 100 answered calls per fixed hour), so calls are paced and wait for the next hour instead of failing.
Embeddings: local bge-small-en-v1.5 (384-d) on 127.0.0.1:8103 (llama.cpp), cached on disk by text hash."""
import datetime, hashlib, json, os, re, threading, time, urllib.request, urllib.error

KILO = "https://api.kilo.ai/api/gateway/chat/completions"
EMBED_URL = "http://127.0.0.1:8103/v1/embeddings"
MODELS = {"F": "nvidia/nemotron-3.5-lightning:free", "V": "upstage/solar-mini-4-5-free"}
CACHE_DIR = os.path.expanduser("~/.cache/sim7")
HOUR_CAP = 90                     # below the ~100 answered calls per fixed hour
_lock = threading.Lock()
LOG = {"live": 0, "retries": 0, "calls": 0, "waits_for_hour": 0}
_log_lock = threading.Lock()
_last = [0.0]


def _hour_file():
    return os.path.join(CACHE_DIR, "kilo_hour.json")


def _hour_state():
    try:
        return json.load(open(_hour_file()))
    except Exception:
        return {"start": 0, "n": 0}


def _hour_take():
    """Reserve one call in the current fixed hour; if the hour is full, wait for the next one."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    while True:
        with _lock:
            st = _hour_state()
            now = time.time()
            if now - st["start"] >= 3600:
                st = {"start": now, "n": 0}
            if st["n"] < HOUR_CAP:
                st["n"] += 1
                json.dump(st, open(_hour_file(), "w"))
                return
            wait = st["start"] + 3600 - now + 5
        with _log_lock:
            LOG["waits_for_hour"] += 1
        time.sleep(max(5, wait))


def key():
    return os.environ.get("KILO_KEY") or "anonymous"


def schema_hint(schema):
    """Plain description of the wanted JSON shape (the gateway accepts only json_object mode)."""
    def h(s):
        t = s.get("type")
        if t == "OBJECT":
            return "{" + ", ".join(f'"{k}": {h(v)}' for k, v in s.get("properties", {}).items()) + "}"
        if t == "ARRAY":
            return "[" + h(s["items"]) + ", ...]"
        return {"STRING": '"string"', "BOOLEAN": "true/false", "NUMBER": "number", "INTEGER": "integer"}.get(t, '"value"')
    return h(schema)


def _post(body, tries=8):
    data = json.dumps(body).encode()
    for t in range(tries):
        _hour_take()
        req = urllib.request.Request(KILO, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                with _log_lock:
                    LOG["live"] += 1; LOG["calls"] += 1
                return json.load(r)
        except urllib.error.HTTPError as e:
            retry_after = int(e.headers.get("retry-after") or 0)
            if e.code in (429, 500, 502, 503, 504) and t < tries - 1:
                with _log_lock:
                    LOG["retries"] += 1
                if e.code == 429 and retry_after:
                    time.sleep(min(retry_after + 5, 3600))
                else:
                    time.sleep(min(60, 5 * (t + 1)))
                continue
            raise RuntimeError(f"HTTP {e.code}: {e.read()[:200]!r}")
        except (urllib.error.URLError, TimeoutError):
            if t < tries - 1:
                time.sleep(5 * (t + 1)); continue
            raise


def generate_json(role, prompt, schema, temperature=0.0):
    full = (prompt + "\n\nReturn only one JSON object shaped like this (use the same keys; no text outside the JSON):\n"
            + schema_hint(schema))
    body = {"model": MODELS[role], "messages": [{"role": "user", "content": full}],
            "response_format": {"type": "json_object"}, "temperature": temperature, "max_tokens": 4000}
    if "nemotron" in MODELS[role]:
        body["reasoning"] = {"enabled": False}
    for attempt in range(3):
        r = _post(body)
        try:
            text = r["choices"][0]["message"].get("content") or ""
            m = re.search(r"\{.*\}", text, re.S)
            return json.loads(m.group(0) if m else text)
        except (KeyError, IndexError, json.JSONDecodeError, AttributeError):
            if attempt == 2:
                raise RuntimeError("model did not return valid JSON")
    raise RuntimeError("unreachable")


def _cache_path(task):
    return os.path.join(CACHE_DIR, f"emb_bge_{task}.json")


def embed(texts, task="RETRIEVAL_DOCUMENT"):
    """384-d bge-small embeddings from the local server, cached on disk by text hash."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    try:
        cache = json.load(open(_cache_path(task)))
    except Exception:
        cache = {}
    prefix = "Represent this sentence for searching relevant passages: " if task == "RETRIEVAL_QUERY" else ""
    texts = [t[:1200] for t in texts]     # long unbroken strings exceed the server's token limit
    keys = [hashlib.sha256((prefix + t).encode()).hexdigest() for t in texts]
    todo = [(k, prefix + t) for k, t in zip(keys, texts) if k not in cache]
    def call(batch_texts):
        data = json.dumps({"input": batch_texts}).encode()
        req = urllib.request.Request(EMBED_URL, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return [e["embedding"] for e in json.load(r)["data"]]
        except urllib.error.HTTPError as e:
            if e.code == 400 and len(batch_texts) > 1:       # split a rejected batch and retry the halves
                h = len(batch_texts) // 2
                return call(batch_texts[:h]) + call(batch_texts[h:])
            if e.code == 400:                                   # single text still too long: cut harder
                return call([batch_texts[0][:400]])
            raise
    for i in range(0, len(todo), 8):
        batch = todo[i:i + 8]
        for (k, _), vec in zip(batch, call([t for _, t in batch])):
            cache[k] = vec
    if todo:
        json.dump(cache, open(_cache_path(task), "w"))
    return [cache[k] for k in keys]
