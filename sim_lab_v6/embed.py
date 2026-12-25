"""Stage 3. Keyless public embeddings API first; the same bge-small weights on localhost if it refuses."""
from __future__ import annotations
import hashlib, threading, time
import httpx, numpy as np
from .config import EMBED_LOCAL_PORT, EMBED_MODEL

BASE = "https://run.huggingbay.xyz"


def vec(a):
    return "[" + ",".join(f"{x:.6f}" for x in a) + "]"


class Embedder:
    def __init__(self, db, run_id):
        self.db, self.run_id, self.http, self.token, self.api_ok = db, run_id, httpx.Client(timeout=90), None, True
        self._lock = threading.Lock()

    def _log(self, tool, n, status, ms, err=None):
        self.db.insert("tool_call_log", run_id=self.run_id, agent="embedder", tool=tool, target=f"{n} texts", status="ok" if status == 200 else "error",
                       http_status=status, duration_ms=ms, tool_label="live", meta={"model": EMBED_MODEL, "error": err})

    def _api(self, texts):
        if not self.token:
            r = self.http.post(BASE + "/oauth/token", json={"grant_type": "urn:bay-run:grant-type:demo", "scope": "mcp:demo", "resource": BASE})
            r.raise_for_status()
            self.token = r.json()["access_token"]
        t = time.monotonic()
        r = self.http.post(BASE + "/v1/embeddings", headers={"Authorization": f"Bearer {self.token}"}, json={"model": EMBED_MODEL, "input": texts})
        self._log("embed:bayrun", len(texts), r.status_code, int((time.monotonic() - t) * 1000), None if r.status_code == 200 else r.text[:200])
        r.raise_for_status()
        return [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]

    def _local(self, texts):
        t = time.monotonic()
        r = self.http.post(f"http://127.0.0.1:{EMBED_LOCAL_PORT}/v1/embeddings", json={"input": texts})
        self._log("embed:local", len(texts), r.status_code, int((time.monotonic() - t) * 1000))
        r.raise_for_status()
        return [d["embedding"] for d in r.json()["data"]]

    def embed(self, texts, prefer_local=False):
        """Returns unit vectors, reading and writing a content-addressed cache."""
        shas = [hashlib.sha256((EMBED_MODEL + "\0" + t).encode()).hexdigest() for t in texts]
        have = {r["sha"]: r["emb"] for r in self.db.q("SELECT sha, emb::text AS emb FROM embedding_cache WHERE sha = ANY(%s)", (list(set(shas)),))}
        todo = list({s: t for s, t in zip(shas, texts) if s not in have}.items())
        with self._lock:
            for i in range(0, len(todo), 48):
                batch = todo[i:i + 48]
                tx, provider, vs = [t for _, t in batch], "bayrun", None
                if self.api_ok and not prefer_local:
                    try:
                        vs = self._api(tx)
                    except (httpx.HTTPError, KeyError):
                        self.token = None
                        self.api_ok = i > 0
                if vs is None:
                    vs, provider = self._local(tx), "local"
                for (s, _), v in zip(batch, vs):
                    v = np.asarray(v, dtype=float)
                    have[s] = vec(v / (np.linalg.norm(v) or 1))
                    self.db.q("INSERT INTO embedding_cache (sha, provider, emb) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (s, provider, have[s]))
        return [have[s] for s in shas]
