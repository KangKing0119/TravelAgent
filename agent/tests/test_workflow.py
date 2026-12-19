import asyncio
import json
import os
from functools import partial

import anyio
import httpx
import pytest
from fastapi.testclient import TestClient

from travel_agent import retrieval, revisions, travel_mcp
from travel_agent.catalog import (
    CITIES,
    PLACES,
    SOURCES,
    UNSUPPORTED_DESTINATION,
    City,
    Place,
    Source,
    destination_name,
)
from travel_agent.main import PlanStreamResponse, app


@pytest.fixture(autouse=True)
def local_config(tmp_path, monkeypatch):
    for name in ("CHECKPOINT_POSTGRES_DSN", "BAILIAN_BASE_URL", "BAILIAN_API_KEY", "BAILIAN_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TRAVEL_MILVUS_URI", str(tmp_path / "guides.db"))
    monkeypatch.setenv("AMAP_MCP_KEY", "")
    monkeypatch.setattr(revisions, "MODEL_ENV_FILE", tmp_path / ".env")
    monkeypatch.setenv("CHECKPOINT_SQLITE_PATH", str(tmp_path / "checkpoints.sqlite3"))


def event_stream(client, request):
    response = client.post("/plan/stream", json=request)
    assert response.status_code == 200, response.text
    return [json.loads(line) for line in response.text.splitlines()]


def trip(destination="杭州", **requirements):
    return {
        "threadId": "test-trip",
        "requirements": {
            "destination": destination,
            "days": 3,
            "travelers": 2,
            "budget": 3000,
            "preferences": ["自然风光", "美食体验"],
        }
        | requirements,
    }


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" 杭州市 ", "杭州"),
        ("克拉玛依市", "克拉玛依"),
        ("芒市", "芒市"),
        ("津市市", "津市"),
    ],
)
def test_destination_name_preserves_short_city_names(raw, expected):
    assert destination_name(raw) == expected
    assert destination_name(expected) == expected


def test_destination_context_and_mcp_share_catalog():
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        response = client.get("/destinations/杭州市/context", params={"days": 2, "startDate": "2099-01-01"})
        assert response.status_code == 200
        context = response.json()
        assert context["destination"] == "杭州"
        assert context["weather"]["status"] == "out_of_range"
        assert client.get("/destinations/未知城市/context").status_code == 404
        assert client.get("/destinations/杭州/context", params={"days": 15}).status_code == 422

        headers = {"Accept": "application/json, text/event-stream"}
        response = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
        )
        assert response.status_code == 200
        assert response.json()["result"]["serverInfo"]["name"] == "TravelAgent"
        response = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "travel_attractions",
                    "arguments": {"destination": "杭州"},
                },
            },
        )
        assert response.status_code == 200
        result = response.json()["result"]
        assert not result.get("isError")
        payload = json.loads(result["content"][0]["text"])
        assert payload["attractions"] == context["attractions"]


def test_catalog_covers_the_2025_first_through_second_tier_cities():
    required = {
        "上海", "北京", "深圳", "广州",
        "成都", "杭州", "重庆", "武汉", "苏州", "西安", "南京", "长沙",
        "郑州", "天津", "合肥", "青岛", "东莞", "宁波", "佛山",
        "济南", "无锡", "沈阳", "昆明", "福州", "厦门", "温州", "石家庄",
        "大连", "哈尔滨", "金华", "泉州", "南宁", "长春", "常州",
        "南昌", "南通", "贵阳", "嘉兴", "徐州", "惠州", "太原", "烟台",
        "临沂", "保定", "台州", "绍兴", "珠海", "洛阳", "潍坊",
    }
    assert len(required) == 49 and required <= CITIES.keys()
    assert len(PLACES) == sum(len(city.places) for city in CITIES.values())
    for name in required:
        places = CITIES[name].places
        assert len(places) >= 4, name
        assert {"室内", "户外"} <= {tag for place in places for tag in place.tags}, name
        assert all(place.sources and all(ref in SOURCES for ref in place.sources) for place in places), name


def test_all_city_plans_have_valid_timing_and_grounded_costs():
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert {item["name"] for item in client.get("/destinations").json()["destinations"]} == CITIES.keys()
        for destination in CITIES:
            payload = trip(destination, startDate="2026-12-07") | {"threadId": destination}
            events = event_stream(client, payload)
            assert events[-1]["type"] == "result", (destination, events[-1])
            assert [event["stage"] for event in events[:-1]] == [
                "requirements",
                "retrieval",
                "selection",
                "dining",
                "scheduling",
                "validation",
            ]
            plan = events[-1]["plan"]
            assert plan["destination"] == destination
            assert [day["date"] for day in plan["days"]] == ["2026-12-07", "2026-12-08", "2026-12-09"]
            assert plan["sources"], destination
            assert not any("向量数据库暂不可用" in warning for warning in plan["warnings"]), destination
            assert sum(day["subtotal"] for day in plan["days"]) == plan["totalCost"]
            sources = {ref["id"] for ref in plan["sources"]}
            for day in plan["days"]:
                assert day["subtotal"] == sum(item["cost"] for item in day["items"])
                assert all(ref in sources for item in day["items"] for ref in item["sourceIds"])


def test_local_revision_preserves_other_days_and_hotel_across_restart():
    def hotel(day):
        return next(item for item in day["items"] if item["category"] == "hotel")

    request = trip()
    with TestClient(app) as client:
        original = event_stream(client, request)[-1]["plan"]

    request["message"] = "第 2 天下午换成室内活动，酒店保留"
    with TestClient(app) as client:
        revision = event_stream(client, request)[-1]["plan"]

    assert revision["days"][0] == original["days"][0]
    assert revision["days"][2] == original["days"][2]
    assert any(item["indoor"] and item["time"] == "14:30" for item in revision["days"][1]["items"])
    assert hotel(revision["days"][1]) == hotel(original["days"][1])
    assert "hotel" in revision["locks"]


@pytest.mark.parametrize(
    ("base_url", "place", "environment"),
    [
        ("https://bailian.example.test/compatible-mode/v1", "no", False),
        ("https://test-workspace.cn-beijing.maas.aliyuncs.com/", "展厅", False),
        ("https://bailian.example.test/compatible-mode/v1", "no", True),
    ],
)
def test_bailian_config_drives_revision_via_chat_completions(monkeypatch, base_url, place, environment):
    settings = {
        "BAILIAN_BASE_URL": base_url,
        "BAILIAN_API_KEY": "local-test-key",
        "BAILIAN_MODEL": "deepseek-v4.1-flash-1017",
    }
    if environment:
        revisions.MODEL_ENV_FILE.write_text("BAILIAN_API_KEY=legacy-test-key\n", encoding="utf-8-sig")
        for name, value in settings.items():
            monkeypatch.setenv(name, value)
    else:
        revisions.MODEL_ENV_FILE.write_text(
            "".join(f"{name}={value}\n" for name, value in settings.items()),
            encoding="utf-8-sig",
        )
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "created": 1,
                "model": "deepseek-v4.1-flash-1017",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "day": 2,
                                    "slot": "afternoon",
                                    "mode": "indoor",
                                    "keepHotel": True,
                                    "place": place,
                                    "destination": "no",
                                }
                            ),
                            "reasoning_content": "",
                        },
                    }
                ],
            },
        )

    request = trip()
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport_client:
        monkeypatch.setattr(
            revisions, "ChatOpenAI", partial(revisions.ChatOpenAI, http_client=transport_client)
        )
        with TestClient(app) as client:
            original = event_stream(client, request)[-1]["plan"]
            result = event_stream(
                client,
                request
                | {
                    "previousPlan": original,
                    "message": "把第二天后半段留给展厅",
                },
            )[-1]

    assert len(requests) == 1
    sent = requests[0]
    assert sent.url.path == "/compatible-mode/v1/chat/completions"
    assert sent.headers["Authorization"] == "Bearer local-test-key"
    payload = json.loads(sent.content)
    assert payload["model"] == "deepseek-v4.1-flash-1017"
    assert payload["response_format"]["type"] == "json_schema"
    assert payload["response_format"]["json_schema"]["name"] == "Revision"
    assert "hotel" in result["plan"]["locks"]
    assert any(item["time"] == "14:30" and item["indoor"] for item in result["plan"]["days"][1]["items"])


def test_budget_revision_recalculates_estimate_and_reports_infeasible_limit():
    request = trip()
    with TestClient(app) as client:
        first = event_stream(client, request)[-1]["plan"]
        events = event_stream(client, request | {"previousPlan": first, "message": "预算改为 500 元"})

    result = events[-1]
    assert result["requirements"]["budget"] == 500
    assert result["plan"]["totalCost"] < first["totalCost"]
    assert any("超过预算" in warning for warning in result["plan"]["warnings"])
    assert any("更节省" in event.get("message", "") for event in events)


def test_unsupported_messages_return_an_actionable_error():
    with TestClient(app) as client:
        result = event_stream(client, trip("巴黎"))[-1]
        original = event_stream(client, trip())[-1]["plan"]
        revision = event_stream(client, trip() | {"previousPlan": original, "message": "改去巴黎"})[-1]

    assert result["type"] == revision["type"] == "error"
    assert result["message"] == revision["message"] == UNSUPPORTED_DESTINATION


def test_amap_timeout_is_retryable_and_does_not_disclose_credentials(monkeypatch, caplog):
    secret = "local-fixture-secret"
    monkeypatch.setenv("AMAP_MCP_KEY", secret)
    attempts = []

    def disconnected(url, *, http_client):
        attempts.append(url)
        raise httpx.ConnectTimeout(f"{url}?key={secret}")

    monkeypatch.setattr(travel_mcp, "streamable_http_client", disconnected)
    with TestClient(app) as client:
        response = client.get("/destinations/大同市/context")
        assert response.status_code == 503
        detail = response.json()["detail"]
        assert "高德地图" in detail and "稍后重试" in detail
        result = event_stream(client, trip("大同"))[-1]
        assert result == {"type": "error", "message": detail}
        assert len(attempts) == 2
        assert secret not in detail and secret not in caplog.text

        async def no_pois(city, limit):
            return []

        monkeypatch.setattr(app.state.travel_tools, "_amap_pois", no_pois)
        empty = client.get("/destinations/大同/context")
        assert empty.status_code == 404
        assert empty.json()["detail"] == UNSUPPORTED_DESTINATION


def test_unlisted_city_is_filled_from_map_and_served_from_milvus_afterwards(monkeypatch):
    source = Source(
        "amap-克拉玛依", "高德地图 · 克拉玛依景点检索", "https://uri.amap.com/search?city=克拉玛依"
    )
    filled = City(
        name="克拉玛依",
        summary="油田边的戈壁小城。",
        tags=("自然",),
        hotel_area="市区",
        lunch="本地小吃",
        dinner="地方菜",
        places=(
            Place("amap-a", "黑油山", "市区", "天然沥青丘。", ("自然", "户外"), 90, 0, (source.id,)),
            Place(
                "amap-b", "克拉玛依博物馆", "市区", "油田开发史陈列。", ("室内", "文化"), 90, 0, (source.id,)
            ),
            Place(
                "amap-c",
                "世纪公园",
                "市区",
                "城区中心的带状公园。",
                ("自然", "户外", "休闲"),
                90,
                0,
                (source.id,),
            ),
            Place(
                "amap-d",
                "文化街",
                "市区",
                "本地餐饮集中的街区。",
                ("文化", "户外", "美食"),
                90,
                0,
                (source.id,),
            ),
        ),
        sources=(source,),
    )
    calls = []

    async def fetch_city(self, destination, limit=16):
        calls.append(destination)
        return filled

    monkeypatch.setattr(travel_mcp.TravelTools, "fetch_city", fetch_city)

    with TestClient(app) as client:
        first = event_stream(client, trip("克拉玛依", startDate="2026-12-07") | {"threadId": "klmy-1"})
        assert first[-1]["type"] == "result", first[-1]
        plan = first[-1]["plan"]
        assert plan["destination"] == "克拉玛依"
        assert [source["id"] for source in plan["sources"]] == [source.id]
        assert {item["placeId"] for day in plan["days"] for item in day["items"] if item["placeId"]} <= {
            place.id for place in filled.places
        }
        assert any(
            event.get("stage") == "retrieval" and "地图服务" in event.get("message", "") for event in first
        )

        second = event_stream(client, trip("克拉玛依", startDate="2026-12-07") | {"threadId": "klmy-2"})
        assert second[-1]["type"] == "result"

    assert calls == ["克拉玛依"]

    # 清掉内存里的城市，确认重开索引后还能读出景点和来源。
    monkeypatch.delitem(CITIES, "克拉玛依", raising=False)
    fresh = retrieval.Retrieval(os.environ["TRAVEL_MILVUS_URI"])
    try:
        ids, fallback = fresh.search("克拉玛依", "克拉玛依 室内 博物馆")
        assert ids and not fallback
        assert CITIES["克拉玛依"].sources[0].id == source.id
    finally:
        fresh.close()


def test_disconnected_client_closes_the_plan_stream():
    closed = False

    def chunks():
        nonlocal closed
        try:
            yield "progress\n"
        finally:
            closed = True

    async def disconnect_during_send():
        sending = anyio.Event()

        async def send(message):
            if message["type"] == "http.response.body":
                sending.set()
                await anyio.sleep_forever()

        async def receive():
            await sending.wait()
            return {"type": "http.disconnect"}

        with anyio.fail_after(2):
            await PlanStreamResponse(chunks())(
                {"type": "http", "asgi": {"spec_version": "2.3"}}, receive, send
            )

    asyncio.run(disconnect_during_send())
    assert closed
