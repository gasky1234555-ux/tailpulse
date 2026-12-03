"""Tiny paced JSON HTTP helper (stdlib only) with retry on 429/5xx."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "tailpulse/0.1 (+coingecko-long-tail-hackathon)"


class Paced:
    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._last = 0.0
        self.calls = 0

    def request(self, url: str, params: dict | None = None, headers: dict | None = None,
                body: dict | None = None, retries: int = 5):
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        h = {"accept": "application/json", "user-agent": UA, **(headers or {})}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["content-type"] = "application/json"
        delay = 6.0
        for attempt in range(retries):
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=30) as r:
                    self.calls += 1
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                    time.sleep(float(e.headers.get("retry-after") or delay))
                    delay *= 1.6
                    continue
                raise
            except (urllib.error.URLError, TimeoutError):
                if attempt < retries - 1:
                    time.sleep(delay)
                    continue
                raise
