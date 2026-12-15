"""Unit and integration tests for HTTP resilience, Steam/SteamSpy collectors, and CollectionPipeline."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from steampulse.collectors.http_utils import (
    AsyncRateLimiter,
    parse_retry_after,
    request_with_retry,
)
from steampulse.collectors.pipeline import CollectionPipeline
from steampulse.collectors.steam_api import (
    SteamAPIClient,
    _is_predominantly_cyrillic,
    parse_top_sellers_html,
)
from steampulse.collectors.steamspy_api import SteamSpyClient, _parse_owners_midpoint
from steampulse.storage.db import SteamPulseDB

SAMPLE_TOP_SELLERS_HTML = """
<a href="https://store.steampowered.com/app/1245620/ELDEN_RING/?snr=1"
   class="search_result_row ds_collapse_flag"
   data-ds-appid="1245620"
   data-ds-tagids="[29482, 122, 1695]">
  <div class="responsive_search_name_combined">
    <span class="title">ELDEN RING &amp; Co.</span>
    <span class="platform_img win"></span>
    <span class="platform_img linux"></span>
    <div class="col search_released responsive_secondrow">Feb 24, 2022</div>
    <span class="search_review_summary positive"
          data-tooltip-html="Very Positive&lt;br&gt;92% of the 750,000 user reviews for this game are positive."></span>
    <div class="discount_block search_discount_block" data-price-final="5999" data-discount="0"></div>
  </div>
</a>
<a href="https://store.steampowered.com/app/730/CounterStrike_2/?snr=1"
   class="search_result_row ds_collapse_flag"
   data-ds-appid="730"
   data-ds-tagids="[113, 1663]">
  <div class="responsive_search_name_combined">
    <span class="title">Counter-Strike 2</span>
    <span class="platform_img win"></span>
    <span class="platform_img mac"></span>
    <div class="col search_released responsive_secondrow">Aug 21, 2012</div>
    <span class="search_review_summary positive"
          data-tooltip-html="Very Positive&lt;br&gt;87% of the 8,500,000 user reviews for this game are positive."></span>
    <div class="discount_block search_discount_block" data-price-final="1499" data-discount="25"></div>
  </div>
</a>
<a href="https://store.steampowered.com/app/1245620/ELDEN_RING_DUP/?snr=1"
   class="search_result_row ds_collapse_flag"
   data-ds-appid="1245620"
   data-ds-tagids="[29482]">
  <span class="title">ELDEN RING DUPLICATE</span>
</a>
"""


def test_parse_retry_after_and_cyrillic_ratio() -> None:
    assert parse_retry_after("2.5") == 2.5
    assert parse_retry_after("999") == 60.0
    assert parse_retry_after("invalid-header") is None
    assert parse_retry_after(None) is None

    # Pure Russian title is predominantly Cyrillic
    assert _is_predominantly_cyrillic("Обновление 1.5 — Новые боссы и баланс") is True
    # English patch notes with a tiny localized Russian link are preserved
    mixed = (
        "Patch 1.4 celebrates 5 million copies sold across PC and console! "
        "Full changelog available in English and Russian (Новости)."
    )
    assert _is_predominantly_cyrillic(mixed) is False
    assert _is_predominantly_cyrillic("12345 !!!") is False


def test_parse_top_sellers_html_structure() -> None:
    rows = parse_top_sellers_html(SAMPLE_TOP_SELLERS_HTML)
    assert len(rows) == 3
    assert rows[0]["app_id"] == 1245620
    assert "".join(rows[0]["title_parts"]).strip() == "ELDEN RING & Co."
    assert rows[0]["platforms"] == ["Windows", "Linux"]
    assert rows[0]["price_final"] == 5999
    assert "92% of the 750,000 user reviews" in rows[0]["review_tooltip"]


@pytest.mark.asyncio
async def test_request_with_retry_handles_429_and_503() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, text="Too Many Requests")
        if calls == 2:
            return httpx.Response(503, text="Service Unavailable")
        return httpx.Response(200, json={"ok": True})

    counter = {"retries": 0}
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        resp = await request_with_retry(
            client,
            "GET",
            "https://example.test/api",
            max_retries=3,
            base_backoff=0.0,
            retry_counter=counter,
        )

    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    assert calls == 3
    assert counter["retries"] == 2


@pytest.mark.asyncio
async def test_request_with_retry_recovers_from_timeout() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200, json={"recovered": True})

    counter = {"retries": 0}
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resp = await request_with_retry(
            client,
            "GET",
            "https://example.test/timeout",
            max_retries=2,
            base_backoff=0.0,
            retry_counter=counter,
        )
    assert resp.status_code == 200
    assert counter["retries"] == 1


@pytest.mark.asyncio
async def test_async_rate_limiter_enforces_spacing() -> None:
    limiter = AsyncRateLimiter(min_interval=0.03)
    start = time.monotonic()
    await asyncio.gather(limiter.acquire(), limiter.acquire(), limiter.acquire())
    elapsed = time.monotonic() - start
    assert elapsed >= 0.05


@pytest.mark.asyncio
async def test_steam_api_client_top_sellers_and_announcements() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "populartags" in url:
            return httpx.Response(
                200,
                json=[
                    {"tagid": 29482, "name": "Souls-like"},
                    {"tagid": 122, "name": "RPG"},
                    {"tagid": 1695, "name": "Open World"},
                    {"tagid": 113, "name": "Free to Play"},
                    {"tagid": 1663, "name": "FPS"},
                ],
            )
        if "search/results" in url:
            start = request.url.params.get("start", "0")
            if start == "0":
                return httpx.Response(200, json={"results_html": SAMPLE_TOP_SELLERS_HTML})
            return httpx.Response(200, json={"results_html": ""})
        if "GetNewsForApp" in url:
            return httpx.Response(
                200,
                json={
                    "appnews": {
                        "newsitems": [
                            {
                                "gid": "1",
                                "title": "We just passed 5 million copies sold!",
                                "contents": (
                                    "Thank you all for 5 million copies sold worldwide! "
                                    "Russian community note: Спасибо."
                                ),
                                "date": 1730000000,
                                "feedlabel": "Community Announcements",
                            },
                            {
                                "gid": "2",
                                "title": "Обновление игры и исправление ошибок",
                                "contents": "Мы исправили множество ошибок в сегодняшнем патче.",
                                "date": 1730000100,
                                "feedlabel": "Новости сообщества",
                            },
                            {
                                "gid": "3",
                                "title": "Hotfix 1.02 Notes",
                                "contents": "Fixed crash on startup and improved frame pacing.",
                                "date": 1730000200,
                                "feedlabel": "Community Announcements",
                            },
                        ]
                    }
                },
            )
        return httpx.Response(404)

    api = SteamAPIClient(max_retries=1, base_backoff=0.0)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        games = await api.fetch_top_sellers(client, limit=10)
        anns = await api.fetch_dev_announcements(client, 1245620)

    # Deduplicated: 2 distinct apps (duplicate 1245620 ignored)
    assert len(games) == 2
    assert games[0]["app_id"] == 1245620
    assert games[0]["name"] == "ELDEN RING & Co."
    assert games[0]["price_usd"] == 59.99
    assert games[0]["is_free"] is False
    assert games[0]["platforms"] == "Windows, Linux"
    assert games[0]["initial_tags"] == ["Souls-like", "RPG", "Open World"]

    # Free to Play tag overrides non-zero Prime package price
    assert games[1]["app_id"] == 730
    assert games[1]["is_free"] is True
    assert games[1]["price_usd"] == 0.0
    assert games[1]["discount_pct"] == 25

    # Pure Russian post filtered out; English milestone post with small Cyrillic note preserved
    gids = {a["gid"] for a in anns}
    assert gids == {"1", "3"}
    milestone = next(a for a in anns if a["gid"] == "1")
    assert milestone["extracted_sales_milestone"] == 5_000_000


@pytest.mark.asyncio
async def test_steamspy_client_and_midpoint_parser() -> None:
    assert _parse_owners_midpoint("20,000,000 .. 50,000,000") == 35_000_000
    assert _parse_owners_midpoint("0 .. 20,000") is None
    assert _parse_owners_midpoint("") is None

    def handler(request: httpx.Request) -> httpx.Response:
        appid = request.url.params.get("appid")
        if appid == "1245620":
            return httpx.Response(
                200,
                json={
                    "name": "ELDEN RING",
                    "developer": "FromSoftware Inc.",
                    "publisher": "Bandai Namco",
                    "average_forever": 6200,
                    "median_forever": 4100,
                    "ccu": 50000,
                    "positive": 700000,
                    "negative": 50000,
                    "owners": "20,000,000 .. 50,000,000",
                    "tags": {"Souls-like": 15000, "Action RPG": 12000, "ZeroTag": 0},
                },
            )
        return httpx.Response(500, text="upstream failure")

    spy = SteamSpyClient(
        rate_limiter=AsyncRateLimiter(min_interval=0.0),
        max_retries=1,
        base_backoff=0.0,
    )
    counter = {"retries": 0}
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        ok = await spy.fetch_app_details(client, 1245620, retry_counter=counter)
        miss = await spy.fetch_app_details(client, 999999, retry_counter=counter)

    assert ok["developer"] == "FromSoftware Inc."
    assert ok["owners_midpoint"] == 35_000_000
    assert ok["tags"] == {"Souls-like": 15000, "Action RPG": 12000}
    assert miss == {}
    assert counter["retries"] == 1


@pytest.mark.asyncio
async def test_collection_pipeline_end_to_end_with_mocked_transport(tmp_path: Path) -> None:
    spy_attempts: dict[str, int] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "populartags" in url:
            return httpx.Response(
                200,
                json=[
                    {"tagid": 29482, "name": "Souls-like"},
                    {"tagid": 122, "name": "RPG"},
                    {"tagid": 113, "name": "Free to Play"},
                ],
            )
        if "search/results" in url:
            start = request.url.params.get("start", "0")
            if start == "0":
                return httpx.Response(200, json={"results_html": SAMPLE_TOP_SELLERS_HTML})
            return httpx.Response(200, json={"results_html": ""})
        if "appreviewhistogram" in url:
            return httpx.Response(
                200,
                json={
                    "results": {
                        "rollups": [
                            {"recommendations_up": 400_000, "recommendations_down": 30_000},
                            {"recommendations_up": 310_000, "recommendations_down": 25_000},
                        ]
                    }
                },
            )
        if "GetNumberOfCurrentPlayers" in url:
            appid = request.url.params.get("appid")
            if appid == "1245620":
                return httpx.Response(200, json={"response": {"player_count": 48_000}})
            return httpx.Response(200, json={"response": {"player_count": 0}})
        if "GetNewsForApp" in url:
            appid = request.url.params.get("appid")
            if appid == "1245620":
                return httpx.Response(
                    200,
                    json={
                        "appnews": {
                            "newsitems": [
                                {
                                    "gid": "m1",
                                    "title": "ELDEN RING surpasses 25 million copies sold!",
                                    "contents": "We have sold over 25 million copies worldwide.",
                                    "date": 1720000000,
                                    "feedlabel": "Community Announcements",
                                }
                            ]
                        }
                    },
                )
            return httpx.Response(200, json={"appnews": {"newsitems": []}})
        if "steamspy.com" in url:
            appid = request.url.params.get("appid", "")
            spy_attempts[appid] = spy_attempts.get(appid, 0) + 1
            if appid == "1245620" and spy_attempts[appid] == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
            if appid == "1245620":
                return httpx.Response(
                    200,
                    json={
                        "name": "ELDEN RING",
                        "developer": "FromSoftware Inc.",
                        "publisher": "Bandai Namco",
                        "average_forever": 6400,
                        "median_forever": 4200,
                        "ccu": 52000,
                        "positive": 700000,
                        "negative": 50000,
                        "owners": "20,000,000 .. 50,000,000",
                        "tags": {"Souls-like": 12000, "Action RPG": 10000},
                    },
                )
            # Simulate SteamSpy miss for AppID 730
            return httpx.Response(200, json={})
        if "api/appdetails" in url:
            appid = request.url.params.get("appids")
            return httpx.Response(
                200,
                json={
                    str(appid): {
                        "success": True,
                        "data": {
                            "name": "Shadow of the Erdtree",
                            "type": "dlc",
                            "developers": ["FromSoftware Inc."],
                            "publishers": ["Bandai Namco"],
                            "genres": [{"description": "Action"}, {"description": "RPG"}],
                            "price_overview": {"final": 3999, "discount_percent": 0},
                            "is_free": False,
                            "release_date": {"date": "Jun 20, 2024"},
                        },
                    }
                },
            )
        return httpx.Response(404)

    db = SteamPulseDB(db_path=tmp_path / "pipeline.duckdb")
    pipeline = CollectionPipeline(
        db=db,
        steam_client=SteamAPIClient(max_retries=2, base_backoff=0.0),
        steamspy_client=SteamSpyClient(
            rate_limiter=AsyncRateLimiter(min_interval=0.0),
            max_retries=2,
            base_backoff=0.0,
        ),
        http_transport=httpx.MockTransport(handler),
    )

    progress_events: list[tuple[int, int, str]] = []
    summary: dict[str, Any] = await pipeline.collect_top_sellers(
        limit=2,
        include_benchmarks=False,
        progress_callback=lambda done, total, name: progress_events.append((done, total, name)),
    )

    assert summary["games_collected"] == 2
    assert summary["sales_estimates_computed"] == 2
    assert summary["retries"] >= 1
    assert summary["steamspy_misses"] == 1
    assert summary["ccu_misses"] == 1
    assert len(progress_events) == 2

    # Also test collect_single_app for a DLC AppID
    dlc = await pipeline.collect_single_app(2778580)
    assert dlc is not None
    assert dlc["is_dlc"] is True
    assert dlc["name"] == "Shadow of the Erdtree"

    enriched = db.fetch_enriched_games_df()
    by_id = {int(r["app_id"]): r for r in enriched.to_dicts()}
    assert set(by_id.keys()) == {1245620, 730, 2778580}
    assert by_id[1245620]["confirmed_milestone_owners"] == 25_000_000
    assert by_id[2778580]["is_dlc"] is True


SAMPLE_BROAD_HTML = """
<a href="https://store.steampowered.com/app/300001/Indie_One/?snr=1"
   class="search_result_row ds_collapse_flag"
   data-ds-appid="300001"
   data-ds-tagids="[29482]">
  <span class="title">Indie Long Tail One</span>
  <div class="col search_released responsive_secondrow">Nov 12, 2025</div>
  <span class="search_review_summary positive"
        data-tooltip-html="Positive&lt;br&gt;82% of the 320 user reviews for this game are positive."></span>
  <div class="discount_block search_discount_block" data-price-final="999" data-discount="0"></div>
</a>
"""

SAMPLE_DEEP_HTML = """
<a href="https://store.steampowered.com/app/300002/Indie_Two/?snr=1"
   class="search_result_row ds_collapse_flag"
   data-ds-appid="300002"
   data-ds-tagids="[122]">
  <span class="title">Indie Long Tail Two</span>
  <div class="col search_released responsive_secondrow">Oct 02, 2025</div>
  <span class="search_review_summary mixed"
        data-tooltip-html="Mixed&lt;br&gt;64% of the 150 user reviews for this game are positive."></span>
  <div class="discount_block search_discount_block" data-price-final="1499" data-discount="0"></div>
</a>
"""


@pytest.mark.asyncio
async def test_fetch_broad_sample_and_pipeline_sample_broad(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "populartags" in url:
            return httpx.Response(
                200,
                json=[
                    {"tagid": 29482, "name": "Souls-like"},
                    {"tagid": 122, "name": "RPG"},
                    {"tagid": 113, "name": "Free to Play"},
                ],
            )
        if "search/results" in url:
            filt = request.url.params.get("filter", "")
            start = request.url.params.get("start", "0")
            if filt == "topsellers" and start == "0":
                return httpx.Response(200, json={"results_html": SAMPLE_TOP_SELLERS_HTML})
            if filt == "popularnew" and start == "0":
                return httpx.Response(200, json={"results_html": SAMPLE_BROAD_HTML})
            if filt == "" and start == "100":
                return httpx.Response(200, json={"results_html": SAMPLE_DEEP_HTML})
            return httpx.Response(200, json={"results_html": ""})
        if "appreviewhistogram" in url:
            return httpx.Response(200, json={"results": {"rollups": []}})
        if "GetNumberOfCurrentPlayers" in url:
            return httpx.Response(200, json={"response": {"player_count": 25}})
        if "GetNewsForApp" in url:
            return httpx.Response(200, json={"appnews": {"newsitems": []}})
        if "steamspy.com" in url:
            return httpx.Response(200, json={})
        return httpx.Response(404)

    db = SteamPulseDB(db_path=tmp_path / "broad_pipeline.duckdb")
    pipeline = CollectionPipeline(
        db=db,
        steam_client=SteamAPIClient(max_retries=1, base_backoff=0.0),
        steamspy_client=SteamSpyClient(
            rate_limiter=AsyncRateLimiter(min_interval=0.0),
            max_retries=1,
            base_backoff=0.0,
        ),
        http_transport=httpx.MockTransport(handler),
    )

    summary = await pipeline.collect_top_sellers(
        limit=2,
        include_benchmarks=False,
        sample_broad=2,
    )
    assert summary["games_collected"] == 4
    assert summary["broad_samples_collected"] == 2

    enriched = db.fetch_enriched_games_df()
    by_id = {int(r["app_id"]): r for r in enriched.to_dicts()}
    assert by_id[300001]["data_source"] == "broad_sample"
    assert by_id[300001]["top_seller_rank"] is None
    assert by_id[300002]["data_source"] == "broad_sample"
    assert db.fetch_collection_runs_df()["scope"][0] == "top_sellers:2+broad:2"
