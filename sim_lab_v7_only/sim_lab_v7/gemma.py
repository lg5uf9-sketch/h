"""Thin client for Google AI Studio: Gemma 4 (JSON-schema constrained) and Gemini Embedding 2.
Rate-limited per model (RPM budget), retries 503/429 with backoff. Every call is logged as live."""
import json, os, threading, time, urllib.request, urllib.error

BASE = "https://generativelanguage.googleapis.com/v1beta/models/"
KEY_FILE = "/tmp/sim7_key"
MODELS = {"26b": "gemma-4-26b-a4b-it", "31b": "gemma-4-31b-it"}
EMBED = "gemini-embedding-2"
RPM = {"26b": 24, "31b": 24, "embed": 90}          # below the published 30 RPM / 100 RPM
_lock = {k: threading.Lock() for k in RPM}
_last = {k: 0.0 for k in RPM}
LOG = {"live": 0, "retries": 0, "calls": 0}
_log_lock = threading.Lock()


def key():
    k = os.environ.get("GEMINI_API_KEY")
    if not k:
        k = open(KEY_FILE).read().strip()
    return k


def _wait(bucket):
    with _lock[bucket]:
        gap = 60.0 / RPM[bucket]
        now = time.time()
        wait = _last[bucket] + gap - now
        if wait > 0:
            time.sleep(wait)
        _last[bucket] = time.time()


def _post(path, body, bucket, tries=14):
    url = BASE + path
    data = json.dumps(body).encode()
    for t in range(tries):
        _wait(bucket)
        req = urllib.request.Request(url, data=data, headers={"x-goog-api-key": key(), "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                with _log_lock:
                    LOG["live"] += 1; LOG["calls"] += 1
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and t < tries - 1:
                with _log_lock:
                    LOG["retries"] += 1
                time.sleep(min(90, 6 * (t + 1)))
                continue
            raise RuntimeError(f"HTTP {e.code}: {e.read()[:200]!r}")
        except urllib.error.URLError:
            if t < tries - 1:
                time.sleep(8 * (t + 1)); continue
            raise


def generate_json(model_key, prompt, schema, temperature=0.0):
    """Returns the parsed JSON object. Retries once more if the reply is not valid JSON."""
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema,
                                 "temperature": temperature}}
    for attempt in range(2):
        r = _post(f"{MODELS[model_key]}:generateContent", body, model_key)
        try:
            text = r["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except (KeyError, IndexError, json.JSONDecodeError):
            if attempt == 1:
                raise
    raise RuntimeError("unreachable")


def embed(texts, task="RETRIEVAL_DOCUMENT"):
    """Batch embeddings, 768 dimensions (Matryoshka). Up to 100 texts per request."""
    out = []
    for i in range(0, len(texts), 100):
        batch = texts[i:i + 100]
        body = {"requests": [{"model": f"models/{EMBED}", "content": {"parts": [{"text": t}]},
                              "taskType": task, "outputDimensionality": 768} for t in batch]}
        r = _post(f"{EMBED}:batchEmbedContents", body, "embed")
        out += [e["values"] for e in r["embeddings"]]
    return out
