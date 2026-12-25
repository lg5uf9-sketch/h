"""The only HTTP door for evidence. Every call is live and is logged; there is no mock path."""
from __future__ import annotations
import hashlib, threading, time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse
import httpx
from .config import FORBIDDEN_SOURCE, USER_AGENT

SPACING = defaultdict(lambda: 0.12, {"www.sec.gov": 0.2, "efts.sec.gov": 0.25, "en.wikipedia.org": 0.25, "query.wikidata.org": 0.6,
                                     "github.com": 0.4, "www.ycombinator.com": 0.25})


@dataclass
class Page:
    url: str
    status: int
    body: str
    fetched_at: datetime
    content_hash: str
    error: str = ""

    @property
    def ok(self):
        return self.status == 200 and bool(self.body)


class Net:
    def __init__(self, db, run_id):
        self.db, self.run_id = db, run_id
        self.client = httpx.Client(headers={"User-Agent": USER_AGENT, "Accept-Language": "en"}, timeout=25, follow_redirects=True)
        self._next, self._lock = defaultdict(float), threading.Lock()

    def _wait(self, host):
        with self._lock:
            t = max(time.monotonic(), self._next[host])
            self._next[host] = t + SPACING[host]
        time.sleep(max(0, t - time.monotonic()))

    def get(self, url, *, agent, tool, entity_id=None, params=None, headers=None, tries=3) -> Page:
        host = urlparse(url).netloc
        if FORBIDDEN_SOURCE in url.lower():
            raise RuntimeError("forbidden source")
        status, body, err, final = 0, "", "", url
        t0 = time.monotonic()
        for i in range(tries):
            self._wait(host)
            try:
                r = self.client.get(url, params=params, headers=headers)
                status, body, final = r.status_code, r.text, str(r.request.url if not r.history else r.history[0].request.url)
                if status in (429, 500, 502, 503) and i < tries - 1:
                    time.sleep(min(20, float(r.headers.get("retry-after") or 2 ** (i + 1)) if (r.headers.get("retry-after") or "1").replace(".", "").isdigit() else 3))
                    continue
                break
            except httpx.HTTPError as e:
                err = type(e).__name__
                time.sleep(1 + i)
        page = Page(final, status, body, datetime.now(timezone.utc), hashlib.sha256(body.encode("utf8", "ignore")).hexdigest(), err)
        self.db.insert("tool_call_log", run_id=self.run_id, entity_id=entity_id, agent=agent, tool=tool, target=final[:1000],
                       status="ok" if status == 200 else (err or "http_error"), http_status=status,
                       duration_ms=int((time.monotonic() - t0) * 1000), tool_label="live")
        return page
