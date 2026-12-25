"""Model client for Sim 7 (Google AI Studio). Gemma 4 was replaced because the service returned sustained 503s.
Roles: "F" = gemini-3.1-flash-lite, "V" = gemini-3.5-flash-lite (both 15 RPM, 250K TPM, 500 RPD per model).
Also Gemini Embedding 2 (768-d) with an on-disk cache. Every call is a live call and is counted."""
import datetime, hashlib, json, os, threading, time, urllib.request, urllib.error

BASE = "https://generativelanguage.googleapis.com/v1beta/models/"
KEY_FILE = "/tmp/sim7_key"
CACHE_DIR = os.path.expanduser("~/.cache/sim7")
MODELS = {"F": "gemini-3.1-flash-lite-preview", "V": "gemini-3.5-flash-lite"}  # F: the non-preview 3.1 id stalled on every call
EMBED = "gemini-embedding-2"
RPM = {"F": 14, "V": 14, "embed": 90}          # below the published 15 RPM for the models
RPD_CAP = {"F": 480, "V": 480, "embed": 900}    # stop before the published 500 / 1K per day
_lock = {k: threading.Lock() for k in RPM}
_last = {k: 0.0 for k in RPM}
_count_lock = threading.Lock()
LOG = {"live": 0, "retries": 0, "calls": 0}
_log_lock = threading.Lock()


def key():
    k = os.environ.get("GEMINI_API_KEY")
    return k or open(KEY_FILE).read().strip()


def _day_file():
    return os.path.join(CACHE_DIR, "daily_counts.json")


def _count(bucket, inc=0):
    os.makedirs(CACHE_DIR, exist_ok=True)
    today = datetime.datetime.utcnow().strftime("%Y-%m-%d")
    with _count_lock:
        try:
            d = json.load(open(_day_file()))
        except Exception:
            d = {}
        if d.get("day") != today:
            d = {"day": today}
        d[bucket] = d.get(bucket, 0) + inc
        json.dump(d, open(_day_file(), "w"))
        return d[bucket]


def _wait(bucket):
    with _lock[bucket]:
        gap = 60.0 / RPM[bucket]
        wait = _last[bucket] + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[bucket] = time.time()


def _post(path, body, bucket, tries=12):
    if _count(bucket) >= RPD_CAP[bucket]:
        raise RuntimeError(f"daily cap reached for {bucket}; stop and resume tomorrow (UTC)")
    url = BASE + path
    data = json.dumps(body).encode()
    for t in range(tries):
        _wait(bucket)
        req = urllib.request.Request(url, data=data, headers={"x-goog-api-key": key(), "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                _count(bucket, 1)
                with _log_lock:
                    LOG["live"] += 1; LOG["calls"] += 1
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and t < tries - 1:
                with _log_lock:
                    LOG["retries"] += 1
                time.sleep(30 if e.code == 429 else min(60, 5 * (t + 1)))
                continue
            raise RuntimeError(f"HTTP {e.code}: {e.read()[:200]!r}")
        except urllib.error.URLError:
            if t < tries - 1:
                time.sleep(5 * (t + 1)); continue
            raise


def generate_json(role, prompt, schema, temperature=0.0):
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema,
                                 "temperature": temperature}}
    for attempt in range(2):
        r = _post(f"{MODELS[role]}:generateContent", body, role)
        try:
            return json.loads(r["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, json.JSONDecodeError):
            if attempt == 1:
                raise
    raise RuntimeError("unreachable")


def _cache_load(task):
    p = os.path.join(CACHE_DIR, f"emb_{task}.json")
    try:
        return json.load(open(p))
    except Exception:
        return {}


def _cache_save(task, data):
    os.makedirs(CACHE_DIR, exist_ok=True)
    json.dump(data, open(os.path.join(CACHE_DIR, f"emb_{task}.json"), "w"))


def embed(texts, task="RETRIEVAL_DOCUMENT"):
    """768-d embeddings, cached on disk by text hash; batches of 100 per request."""
    cache = _cache_load(task)
    keys = [hashlib.sha256(t.encode()).hexdigest() for t in texts]
    todo = [(k, t) for k, t in zip(keys, texts) if k not in cache]
    for i in range(0, len(todo), 100):
        batch = todo[i:i + 100]
        body = {"requests": [{"model": f"models/{EMBED}", "content": {"parts": [{"text": t}]},
                              "taskType": task, "outputDimensionality": 768} for _, t in batch]}
        r = _post(f"{EMBED}:batchEmbedContents", body, "embed")
        for (k, _), e in zip(batch, r["embeddings"]):
            cache[k] = e["values"]
    if todo:
        _cache_save(task, cache)
    return [cache[k] for k in keys]
