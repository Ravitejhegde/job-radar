import asyncio
import json

import httpx

from radar.config import Config
from radar.fetch import fetch_all
from radar.sources.base import NotFound, get_json


def _transport(load_fixture):
    gh = load_fixture("greenhouse.json")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "boards-api.greenhouse.io":
            if "/acme/" in request.url.path:
                return httpx.Response(200, json=gh)
            return httpx.Response(404)
        if request.url.host == "api.lever.co":
            return httpx.Response(500, text="boom")
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_one_failing_source_does_not_stop_run(load_fixture):
    cfg = Config.model_validate(
        {
            "companies": {"greenhouse": ["acme", "missing"], "lever": ["broken"]},
            "adzuna": {"enabled": False},
            "limits": {"retries": 0},
        }
    )

    async def run():
        async with httpx.AsyncClient(transport=_transport(load_fixture)) as client:
            return await fetch_all(cfg, client)

    results = asyncio.run(run())
    by_target = {(r.source, r.target): r for r in results}
    assert len(by_target[("greenhouse", "acme")].jobs) == 2
    assert by_target[("greenhouse", "missing")].error.startswith("404")
    assert by_target[("lever", "broken")].error == "HTTP 500"


def test_get_json_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503)
        return httpx.Response(200, content=json.dumps({"ok": True}))

    async def no_sleep(_):
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await get_json(client, "https://x.test/a", retries=2)

    assert asyncio.run(run()) == {"ok": True}
    assert calls["n"] == 3


def test_get_json_404_raises_notfound():
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(404))
        ) as client:
            await get_json(client, "https://x.test/a")

    try:
        asyncio.run(run())
    except NotFound:
        pass
    else:
        raise AssertionError("expected NotFound")


def test_adzuna_without_keys_reports_error(monkeypatch):
    monkeypatch.delenv("RAPIDAPI_KEY", raising=False)
    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    monkeypatch.delenv("ADZUNA_APP_KEY", raising=False)
    cfg = Config()

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(404))
        ) as client:
            return await fetch_all(cfg, client)

    results = asyncio.run(run())
    by_source = {r.source: r for r in results if r.source in {"adzuna", "jsearch"}}
    assert "not set" in by_source["adzuna"].error
    assert "RAPIDAPI_KEY not set" in by_source["jsearch"].error
