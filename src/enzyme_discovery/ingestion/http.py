"""A small cached, rate-limited HTTP client with provenance records.

Design notes
------------
* **Cache first.** Every response body is written to ``data/raw`` under a key
  derived from the request (method + URL + params + body). Re-running the
  pipeline re-uses the snapshot instead of hitting the API again, which makes
  runs reproducible and polite to the services.
* **Provenance sidecar.** Next to each body we write a JSON file with the URL,
  parameters, retrieval time (UTC), HTTP status and SHA-256 of the body. The
  curated tables later carry the cache key, so any measurement can be traced
  back to the exact bytes it came from.
* **Injectable session.** The client takes any object with a ``request``
  method. Tests pass a fake, so CI never touches the network.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import requests

from enzyme_discovery.config import HttpSettings

Params = Mapping[str, str | int | Sequence[str]]


class SessionLike(Protocol):
    def request(self, method: str, url: str, **kwargs: Any) -> Any: ...


@dataclass(frozen=True)
class Provenance:
    cache_key: str
    source: str
    method: str
    url: str
    params: dict[str, Any]
    data: dict[str, Any]
    retrieved_at: str
    status_code: int
    sha256: str
    headers: dict[str, str]


@dataclass(frozen=True)
class CachedResponse:
    text: str
    provenance: Provenance
    from_cache: bool


def _normalise(mapping: Params | None) -> dict[str, Any]:
    if not mapping:
        return {}
    return {k: list(v) if isinstance(v, list | tuple) else v for k, v in sorted(mapping.items())}


def cache_key(method: str, url: str, params: Params | None, data: Params | None) -> str:
    payload = json.dumps(
        [method.upper(), url, _normalise(params), _normalise(data)], sort_keys=True
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:24]


class CachedClient:
    """HTTP client that caches bodies + provenance under ``cache_dir/<source>/``."""

    def __init__(
        self,
        cache_dir: Path,
        settings: HttpSettings | None = None,
        session: SessionLike | None = None,
        offline: bool = False,
        sleep=time.sleep,
        clock=time.monotonic,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.settings = settings or HttpSettings()
        self.session = session or requests.Session()
        self.offline = offline
        self._sleep = sleep
        self._clock = clock
        self._last_request: dict[str, float] = {}

    # -- public -----------------------------------------------------------
    def request(
        self,
        source: str,
        method: str,
        url: str,
        params: Params | None = None,
        data: Params | None = None,
    ) -> CachedResponse:
        key = cache_key(method, url, params, data)
        body_path, meta_path = self._paths(source, key)
        if body_path.exists() and meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            return CachedResponse(
                text=body_path.read_text(encoding="utf-8"),
                provenance=Provenance(**meta),
                from_cache=True,
            )
        if self.offline:
            raise LookupError(f"Offline mode and no cached response for {method} {url} ({key})")

        resp = self._fetch_with_retries(source, method, url, params, data)
        text = resp.text
        prov = Provenance(
            cache_key=key,
            source=source,
            method=method.upper(),
            url=url,
            params=_normalise(params),
            data=_normalise(data),
            retrieved_at=datetime.now(UTC).isoformat(timespec="seconds"),
            status_code=resp.status_code,
            sha256=hashlib.sha256(text.encode()).hexdigest(),
            headers={k.lower(): v for k, v in resp.headers.items() if k.lower() in _KEEP_HEADERS},
        )
        body_path.parent.mkdir(parents=True, exist_ok=True)
        body_path.write_text(text, encoding="utf-8")
        meta_path.write_text(json.dumps(asdict(prov), indent=2), encoding="utf-8")
        return CachedResponse(text=text, provenance=prov, from_cache=False)

    # -- internals ----------------------------------------------------------
    def _paths(self, source: str, key: str) -> tuple[Path, Path]:
        d = self.cache_dir / source
        return d / f"{key}.body", d / f"{key}.meta.json"

    def _throttle(self, source: str) -> None:
        last = self._last_request.get(source)
        if last is not None:
            wait = self.settings.min_interval_s - (self._clock() - last)
            if wait > 0:
                self._sleep(wait)
        self._last_request[source] = self._clock()

    def _fetch_with_retries(self, source, method, url, params, data):
        last_exc: Exception | None = None
        for attempt in range(self.settings.max_retries + 1):
            self._throttle(source)
            try:
                resp = self.session.request(
                    method,
                    url,
                    params=params,
                    data=data,
                    timeout=self.settings.timeout_s,
                    headers={"User-Agent": self.settings.user_agent},
                )
            except requests.RequestException as exc:  # network hiccup: retry
                last_exc = exc
            else:
                if resp.status_code in _RETRY_STATUS:
                    last_exc = requests.HTTPError(f"HTTP {resp.status_code} for {url}")
                else:
                    resp.raise_for_status()
                    return resp
            self._sleep(2**attempt)  # exponential back-off: 1, 2, 4 ... s
        raise RuntimeError(f"Giving up on {url} after retries") from last_exc


_RETRY_STATUS = {429, 500, 502, 503, 504}
_KEEP_HEADERS = {"x-uniprot-release", "x-uniprot-release-date", "x-total-results", "content-type"}
