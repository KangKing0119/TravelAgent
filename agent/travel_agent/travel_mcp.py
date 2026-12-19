import json
import logging
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from time import monotonic
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

import httpx
from anyio import CapacityLimiter, create_task_group, fail_after
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import BaseModel, Field, StringConstraints

from .catalog import CITIES, SOURCES, City, Source, destination_name
from .models import PlanningError, Text
from .pois import build_city, is_attraction, quality

LOGGER = logging.getLogger(__name__)
AMAP_MCP_URL = httpx.URL("https://mcp.amap.com/mcp")
CHINA_TIME = timezone(timedelta(hours=8))
FORECAST_DAYS = 4
POI_QUERIES = ("旅游景点", "博物馆 展览", "公园")
POI_LOOKUP_TIMEOUT = 25
CITY_CACHE_SECONDS = 6 * 3600
CITY_RETRY_SECONDS = 60

TripDays = Annotated[int, Field(ge=1, le=14)]
Keyword = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
AttractionLimit = Annotated[int, Field(ge=1, le=20)]


def map_search_url(destination: str, keyword: str = "") -> str:
    params = {
        "city": destination,
        "keyword": keyword or "旅游景点",
        "view": "map",
        "src": "TravelAgent",
    }
    return f"https://uri.amap.com/search?{urlencode(params)}"


def amap_source(city: str) -> Source:
    return Source(
        id=f"amap-{city}",
        title=f"高德地图 · {city}景点检索",
        url=map_search_url(city),
        updatedAt=date.today().isoformat(),
    )


class MapPoint(BaseModel):
    name: Text
    longitude: float = Field(ge=-180, le=180, description="高德 GCJ-02 经度")
    latitude: float = Field(ge=-90, le=90, description="高德 GCJ-02 纬度")

    def as_uri_value(self) -> str:
        return f"{self.longitude:.6f},{self.latitude:.6f},{self.name.replace(',', '，')}"


def _dict_entries(value: Any) -> list[dict]:
    return [entry for entry in value if isinstance(entry, dict)] if isinstance(value, list) else []


def _amap_result(result: CallToolResult) -> dict | None:
    if result.isError:
        return None
    if result.structuredContent:
        return result.structuredContent

    # 部分工具把 JSON 放在文本块里。
    for part in result.content:
        if isinstance(part, TextContent):
            try:
                value = json.loads(part.text)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
    return None


def _redact_amap_http_log(record: logging.LogRecord) -> bool:
    if isinstance(record.args, tuple):
        record.args = tuple(
            arg.copy_remove_param("key")
            if isinstance(arg, httpx.URL) and arg.host == AMAP_MCP_URL.host
            else arg
            for arg in record.args
        )
    return True


logging.getLogger("httpx").addFilter(_redact_amap_http_log)


async def _redact_amap_error_url(response: httpx.Response) -> None:
    response.request.url = response.request.url.copy_remove_param("key")


def _coordinates(value: Any) -> dict[str, float]:
    if isinstance(value, str):
        try:
            longitude, latitude = map(float, value.split(","))
            if -180 <= longitude <= 180 and -90 <= latitude <= 90:
                return {"longitude": longitude, "latitude": latitude}
        except ValueError:
            pass
    return {}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _temperature(value: Any) -> int | float | None:
    try:
        temperature = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return temperature if -90 <= temperature <= 65 else None


class TravelTools:
    def __init__(self, amap_key: str = "") -> None:
        self._amap_key = (amap_key or "").strip()
        self._requests = CapacityLimiter(8)
        self._cache: OrderedDict[tuple, tuple[float, dict | None]] = OrderedDict()
        self._cities: OrderedDict[str, tuple[float, City | None]] = OrderedDict()

    async def _amap(self, tool_name: str, params: dict, cache_seconds: int) -> dict | None:
        if not self._amap_key:
            return None

        cache_key = (tool_name, *params.items())
        cached = self._cache.get(cache_key)
        if cached and cached[0] > monotonic():
            return cached[1]

        try:
            with fail_after(5):
                async with (
                    self._requests,
                    httpx.AsyncClient(
                        params={"key": self._amap_key},
                        event_hooks={"response": [_redact_amap_error_url]},
                    ) as client,
                    streamable_http_client(str(AMAP_MCP_URL), http_client=client) as (read, write, _),
                    ClientSession(read, write) as session,
                ):
                    await session.initialize()
                    data = _amap_result(await session.call_tool(tool_name, params))
        except Exception as error:
            # 异常消息可能包含带密钥的 URL，只记录异常类型。
            LOGGER.warning("Amap MCP %s failed (%s)", tool_name, type(error).__name__)
            data = None

        if data and (data.get("error") or str(data.get("status")) == "0"):
            data = None
        self._cache[cache_key] = (monotonic() + (cache_seconds if data else 20), data)
        self._cache.move_to_end(cache_key)
        if len(self._cache) > 128:
            self._cache.popitem(last=False)
        return data

    async def fetch_city(self, destination: str, limit: int = 16) -> City | None:
        city = destination_name(destination)
        if (guide := CITIES.get(city)) is not None:
            return guide

        cached = self._cities.get(city)
        if cached and cached[0] > monotonic():
            return cached[1]

        pois = await self._amap_pois(city, limit)
        guide = build_city(city, pois, amap_source(city), limit=limit) if pois else None
        self._cities[city] = (
            monotonic() + (CITY_CACHE_SECONDS if guide else CITY_RETRY_SECONDS),
            guide,
        )
        self._cities.move_to_end(city)
        while len(self._cities) > 64:
            self._cities.popitem(last=False)
        return guide

    async def _amap_pois(self, city: str, limit: int) -> list[dict]:
        if not self._amap_key:
            return []

        picked: list[dict] = []
        try:
            with fail_after(POI_LOOKUP_TIMEOUT):
                async with (
                    self._requests,
                    httpx.AsyncClient(
                        params={"key": self._amap_key},
                        event_hooks={"response": [_redact_amap_error_url]},
                    ) as client,
                    streamable_http_client(str(AMAP_MCP_URL), http_client=client) as (read, write, _),
                    ClientSession(read, write) as session,
                ):
                    await session.initialize()
                    groups = [
                        await self._amap_group(session, city, keywords, limit)
                        for keywords in POI_QUERIES
                    ]

                    # 每组轮流取一个，给博物馆和公园留出名额。
                    seen: set[str] = set()
                    while len(picked) < limit and any(groups):
                        for group in groups:
                            while group and len(picked) < limit:
                                poi = group.pop(0)
                                if poi["name"] not in seen:
                                    seen.add(poi["name"])
                                    picked.append(poi)
                                    break

                    for poi in picked:
                        detail = _amap_result(
                            await session.call_tool("maps_search_detail", {"id": poi["id"]})
                        )
                        if detail:
                            poi["detail"] = detail
        except Exception as error:
            LOGGER.warning("Amap MCP attraction lookup failed (%s)", type(error).__name__)
            # 连接失败时直接抛错，避免 fetch_city 缓存空结果。
            raise PlanningError("高德地图服务暂时不可用，无法查询景点，请稍后重试。") from None

        picked.sort(key=quality, reverse=True)
        return picked

    async def _amap_group(
        self, session: ClientSession, city: str, keywords: str, limit: int
    ) -> list[dict]:
        data = _amap_result(
            await session.call_tool(
                "maps_text_search",
                {"keywords": keywords, "city": city, "citylimit": True},
            )
        )
        group: list[dict] = []
        names: set[str] = set()
        for poi in _dict_entries((data or {}).get("pois")):
            name = _text(poi.get("name"))
            if not is_attraction(name) or name in names or not _text(poi.get("id")):
                continue
            names.add(name)
            group.append(poi)
            if len(group) >= limit:
                break
        return group

    async def attractions(self, destination: str, keyword: str = "", limit: int = 8) -> list[dict]:
        city = destination_name(destination)
        guide = CITIES.get(city)
        local = {}
        for place in guide.places if guide else ():
            if keyword and not all(
                term in place.keywords.casefold() for term in keyword.casefold().split()
            ):
                continue
            local[place.name] = {
                "id": place.id,
                "name": place.name,
                "area": place.area,
                "description": place.description,
                "tags": list(place.tags),
                "indoor": "室内" in place.tags,
                "source": "catalog",
                "sourceUrl": SOURCES[place.sources[0]].url if place.sources else None,
                "mapUrl": map_search_url(city, place.name),
                "durationMinutes": place.minutes,
                "ticket": place.ticket,
            }

        result = await self._amap(
            "maps_text_search",
            {"keywords": keyword or "旅游景点", "city": city, "citylimit": True},
            cache_seconds=600,
        )
        live = {}
        for poi in _dict_entries((result or {}).get("pois")):
            name = _text(poi.get("name"))
            identifier = _text(poi.get("id"))
            poi_city = _text(poi.get("cityname")) or _text(poi.get("city"))
            if (
                not is_attraction(name)
                or not identifier
                or (poi_city and destination_name(poi_city) != city)
            ):
                continue

            address = _text(poi.get("address"))
            extra = {"address": address, **_coordinates(poi.get("location"))}
            if name in local:
                local[name].update(extra)
            elif name not in live:
                area = _text(poi.get("adname"))
                live[name] = {
                    "id": f"amap-{identifier}",
                    "name": name,
                    "area": area,
                    "description": "",
                    "tags": [],
                    "source": "amap",
                    "mapUrl": map_search_url(city, name),
                    **extra,
                }

        local_matches = list(local.values())
        if not live:
            return local_matches[:limit]

        # 攻略景点优先展示，预留约一半的位置给地图结果。
        live_matches = list(live.values())
        featured = min(3, (limit + 1) // 2)
        live_count = max(1, limit // 2)
        matches = local_matches[:featured] + live_matches[:live_count] + local_matches[featured:]
        matches.extend(live_matches[live_count:])
        return matches[:limit]

    async def weather(self, destination: str, start_date: date | None = None, days: int = 3) -> dict:
        city = destination_name(destination)
        today = datetime.now(CHINA_TIME).date().toordinal()
        start = (start_date or date.fromordinal(today)).toordinal()
        end = start + days
        unavailable: dict = {"status": "unavailable", "source": None, "days": []}
        if start >= today + FORECAST_DAYS or end <= today:
            return {
                **unavailable,
                "status": "out_of_range",
                "message": "出行日期超出近期预报范围，可临近出发再查看。",
            }
        if not self._amap_key:
            return {**unavailable, "message": "实时天气暂未接入。"}

        result = await self._amap("maps_weather", {"city": city}, cache_seconds=300)
        report_time = _text((result or {}).get("reporttime"))
        forecast = {}
        for entry in _dict_entries((result or {}).get("forecasts")):
            casts = _dict_entries(entry.get("casts"))
            if casts:
                report_time = report_time or _text(entry.get("reporttime"))

            # 有的响应按城市分组，有的直接返回每日预报。
            for day in casts or [entry]:
                try:
                    forecast_date = date.fromisoformat(day.get("date"))
                except (TypeError, ValueError):
                    continue
                if not max(today, start) <= forecast_date.toordinal() < min(end, today + FORECAST_DAYS):
                    continue

                day_condition = _text(day.get("dayweather"))
                night_condition = _text(day.get("nightweather"))
                high = _temperature(day.get("daytemp_float", day.get("daytemp")))
                low = _temperature(day.get("nighttemp_float", day.get("nighttemp")))
                if day_condition or night_condition or high is not None or low is not None:
                    forecast[forecast_date] = {
                        "date": forecast_date.isoformat(),
                        "dayCondition": day_condition,
                        "nightCondition": night_condition,
                        "high": high,
                        "low": low,
                    }

        if not forecast:
            return {**unavailable, "message": "暂时未获取到所选日期的天气预报。"}
        partial = len(forecast) < days
        return {
            "status": "partial" if partial else "available",
            "source": "amap",
            "days": [forecast[key] for key in sorted(forecast)],
            "reportTime": report_time or None,
            "message": "仅显示已有预报的日期。" if partial else None,
        }

    async def destination_context(
        self, destination: str, start_date: date | None = None, days: int = 3
    ) -> dict:
        city = destination_name(destination)
        context = {"destination": city, "mapUrl": map_search_url(city)}

        async def load_attractions() -> None:
            context["attractions"] = await self.attractions(city)

        async def load_weather() -> None:
            context["weather"] = await self.weather(city, start_date, days)

        async with create_task_group() as tasks:
            tasks.start_soon(load_attractions)
            tasks.start_soon(load_weather)
        return context


def create_mcp(tools: TravelTools) -> FastMCP:
    hosts = ("localhost", "127.0.0.1", "[::1]")
    server = FastMCP(
        "TravelAgent",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[
                "agent:8000",
                *(value for host in hosts for value in (host, f"{host}:*")),
            ],
            allowed_origins=[
                value for host in hosts for value in (f"http://{host}", f"http://{host}:*")
            ],
        ),
    )
    query = ToolAnnotations(readOnlyHint=True, openWorldHint=True)

    @server.tool(annotations=query)
    async def travel_attractions(
        destination: Text,
        keyword: Keyword = "",
        limit: AttractionLimit = 8,
    ) -> dict[str, Any]:
        """查询城市景点、游览资料和地图入口，可指定关键词。"""
        return {
            "destination": destination_name(destination),
            "attractions": await tools.attractions(destination, keyword, limit),
        }

    @server.tool(annotations=query)
    async def travel_weather(
        destination: Text,
        start_date: date | None = None,
        days: TripDays = 3,
    ) -> dict[str, Any]:
        """查询行程日期的近期天气。未覆盖的日期不返回预报。"""
        return await tools.weather(destination, start_date, days)

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    def travel_map(
        destination: Text,
        keyword: Keyword = "",
        origin: MapPoint | None = None,
        end: MapPoint | None = None,
        mode: Literal["car", "bus", "walk", "ride"] = "bus",
    ) -> dict[str, str]:
        """生成高德地图搜索入口。同时提供两个 GCJ-02 坐标时，生成起终点路线链接。"""
        city = destination_name(destination)
        if origin and end:
            params = {
                "from": origin.as_uri_value(),
                "to": end.as_uri_value(),
                "mode": mode,
                "src": "TravelAgent",
            }
            return {
                "destination": city,
                "kind": "route",
                "mapUrl": f"https://uri.amap.com/navigation?{urlencode(params)}",
            }
        return {"destination": city, "kind": "search", "mapUrl": map_search_url(city, keyword)}

    return server
