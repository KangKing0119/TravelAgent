import logging
from datetime import date, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
from anyio import run
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.fastmcp import FastMCP

from travel_agent import travel_mcp


def test_travel_mcp_uses_amap_and_preserves_partial_forecast(monkeypatch, caplog):
    today = datetime.now(travel_mcp.CHINA_TIME).date()
    mock_amap = FastMCP("Amap fixture", stateless_http=True, json_response=True)
    weather_calls = []

    @mock_amap.tool(structured_output=False)
    def maps_weather(city: str) -> dict:
        weather_calls.append(city)
        return {
            "forecasts": [
                {
                    "date": today.isoformat(),
                    "dayweather": "小雨",
                    "nightweather": "阴",
                    "daytemp": "12",
                    "nighttemp": "6",
                },
                {"date": (today + timedelta(days=7)).isoformat(), "dayweather": "晴", "daytemp": "15"},
            ]
        }

    @mock_amap.tool(structured_output=False)
    def maps_text_search(keywords: str, city: str) -> dict:
        assert keywords == "旅游景点"
        assert city == "杭州"
        return {
            "pois": [
                {
                    "id": "123",
                    "cityname": "杭州市",
                    "name": "宝石山",
                    "location": "120.14,30.25",
                    "address": "西湖区",
                },
                {"id": "456", "cityname": "南京市", "name": "其他城市同名景点", "location": "118.8,32.0"},
            ]
        }

    mock_app = mock_amap.streamable_http_app()
    async_client = httpx.AsyncClient

    async def authenticated_mock(scope, receive, send):
        assert parse_qs(scope["query_string"].decode()) == {"key": ["local-fixture-secret"]}
        await mock_app(scope, receive, send)

    def mock_network(**kwargs):
        return async_client(transport=httpx.ASGITransport(app=authenticated_mock), **kwargs)

    async def check():
        async with mock_amap.session_manager.run():
            tools = travel_mcp.TravelTools("local-fixture-secret")
            context = await tools.destination_context("杭州市", today, 3)
            assert context["destination"] == "杭州"
            assert context["attractions"][0]["source"] == "catalog"
            live = [item for item in context["attractions"] if item["source"] == "amap"]
            assert [(item["name"], item["longitude"]) for item in live] == [("宝石山", 120.14)]
            assert context["weather"]["status"] == "partial"
            assert context["weather"]["days"] == [
                {
                    "date": today.isoformat(),
                    "dayCondition": "小雨",
                    "nightCondition": "阴",
                    "high": 12,
                    "low": 6,
                },
            ]
            assert (await tools.weather("杭州", today, 1))["status"] == "available"
            assert (await tools.weather("杭州", date.max, 14))["status"] == "out_of_range"
            assert weather_calls == ["杭州"]

    caplog.set_level(logging.INFO, logger="httpx")
    monkeypatch.setattr(travel_mcp, "AMAP_MCP_URL", httpx.URL("http://localhost:8000/mcp"))
    monkeypatch.setattr(travel_mcp.httpx, "AsyncClient", mock_network)
    run(check)
    assert "local-fixture-secret" not in caplog.text


def test_keyless_travel_tools_are_callable_over_streamable_http():
    async def check():
        mcp = travel_mcp.create_mcp(travel_mcp.TravelTools())
        transport = httpx.ASGITransport(app=mcp.streamable_http_app())
        async with (
            mcp.session_manager.run(),
            httpx.AsyncClient(transport=transport) as client,
            streamable_http_client("http://localhost/mcp", http_client=client) as (read, write, _),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            tool_names = {tool.name for tool in (await session.list_tools()).tools}
            assert tool_names == {"travel_attractions", "travel_weather", "travel_map"}

            result = await session.call_tool("travel_attractions", {"destination": "杭州", "keyword": "白堤"})
            assert result.structuredContent["attractions"][0]["name"] == "西湖白堤与断桥"

            result = await session.call_tool("travel_weather", {"destination": "杭州"})
            assert result.structuredContent["status"] == "unavailable"
            assert result.structuredContent["days"] == []

            result = await session.call_tool(
                "travel_map",
                {
                    "destination": "杭州",
                    "origin": {"name": "断桥", "longitude": 120.15, "latitude": 30.26},
                    "end": {"name": "岳王庙", "longitude": 120.13, "latitude": 30.25},
                    "mode": "walk",
                },
            )
            url = urlsplit(result.structuredContent["mapUrl"])
            assert url.netloc == "uri.amap.com"
            assert url.path == "/navigation"
            assert parse_qs(url.query)["from"] == ["120.150000,30.260000,断桥"]

    run(check)
