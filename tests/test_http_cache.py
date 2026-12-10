import json

import pytest

from enzyme_discovery.config import HttpSettings
from enzyme_discovery.ingestion.http import CachedClient, cache_key
from tests.conftest import FakeResponse


def make_client(tmp_path, session, **kw):
    return CachedClient(
        tmp_path, HttpSettings(min_interval_s=0), session=session, sleep=lambda s: None, **kw
    )


def test_second_request_is_served_from_cache(tmp_path, fake_session):
    client = make_client(tmp_path, fake_session)
    first = client.request("sabio_rk", "POST", "https://sabiork.h-its.org/x", params={"q": "a"})
    second = client.request("sabio_rk", "POST", "https://sabiork.h-its.org/x", params={"q": "a"})
    assert not first.from_cache and second.from_cache
    assert first.text == second.text
    assert len(fake_session.calls) == 1


def test_provenance_sidecar_is_written(tmp_path, fake_session):
    client = make_client(tmp_path, fake_session)
    r = client.request("sabio_rk", "POST", "https://sabiork.h-its.org/x", params={"q": "a"})
    meta = json.loads((tmp_path / "sabio_rk" / f"{r.provenance.cache_key}.meta.json").read_text())
    assert meta["url"] == "https://sabiork.h-its.org/x"
    assert meta["params"] == {"q": "a"}
    assert len(meta["sha256"]) == 64
    assert meta["retrieved_at"].endswith("+00:00")


def test_cache_key_is_order_independent():
    a = cache_key("GET", "u", {"a": 1, "b": 2}, None)
    b = cache_key("get", "u", {"b": 2, "a": 1}, None)
    assert a == b
    assert a != cache_key("GET", "u", {"a": 1, "b": 3}, None)


def test_offline_mode_never_downloads(tmp_path, fake_session):
    client = make_client(tmp_path, fake_session, offline=True)
    with pytest.raises(LookupError):
        client.request("sabio_rk", "GET", "https://sabiork.h-its.org/x")
    assert fake_session.calls == []


def test_retries_on_server_error(tmp_path):
    class Flaky:
        def __init__(self):
            self.n = 0

        def request(self, *a, **k):
            self.n += 1
            return FakeResponse("ok") if self.n == 3 else FakeResponse("", status_code=503)

    session = Flaky()
    r = make_client(tmp_path, session).request("s", "GET", "https://example.org")
    assert r.text == "ok" and session.n == 3


def test_gives_up_after_max_retries(tmp_path):
    class Down:
        def request(self, *a, **k):
            return FakeResponse("", status_code=503)

    with pytest.raises(RuntimeError, match="Giving up"):
        make_client(tmp_path, Down()).request("s", "GET", "https://example.org")
