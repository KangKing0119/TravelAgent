"""将高德的搜索结果和景点详情转换为排期用的 City 和 Place。"""

import math
import re
import statistics
from collections import Counter
from typing import Any

from .catalog import City, Place, Source

INDOOR_WORDS = (
    "博物馆", "博物", "文博", "展览", "美术馆", "科技馆", "纪念馆", "水族馆", "海洋馆",
    "陈列馆", "艺术馆", "图书馆", "大剧院", "故居",
)
# 「山」「湖」常出现在地名里，单字匹配会把中山路也归为自然景点。
NATURE_WORDS = (
    "公园", "植物园", "动物园", "风景名胜", "湿地", "海滨", "沙滩", "温泉",
    "峡谷", "森林", "草原", "湖泊", "自然保护",
)
HISTORY_WORDS = (
    "古迹", "遗址", "寺", "庙", "祠", "陵", "古城", "古镇", "文化",
    "宗教", "纪念", "世界遗产", "国家级景点", "文物",
)
STREET_WORDS = ("街区", "步行街", "商业街", "美食街", "夜市", "老街")
FAMILY_WORDS = ("动物园", "游乐园", "乐园", "海洋馆", "水族馆", "科技馆", "植物园", "亲子")
PHOTO_WORDS = ("风景名胜", "公园", "古镇", "街区", "湿地", "海滨", "夜景", "观景")

SKIP_WORDS = (
    "停车场", "售票处", "售票厅", "出入口", "游客中心", "服务中心", "卫生间",
    "公交站", "地铁站", "码头", "加油站", "派出所", "管理处",
    "暂停开放", "暂停营业", "闭馆", "闭园", "施工", "装修", "改造中",
)

DEFAULT_HOURS = (9 * 60, 17 * 60)
MINUTES_INDOOR = 100
MINUTES_NATURE = 95
MINUTES_DEFAULT = 85
MAX_CLOSING = 22 * 60
MAX_RADIUS_KM = 45.0


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _haystack(poi: dict) -> str:
    # 地址里的「文化路」「公园道」容易误导分类。
    return " ".join(filter(None, (
        _text(poi.get("type")),
        _text(poi.get("name")),
        _text(poi.get("business_area")),
    )))


def is_attraction(name: str) -> bool:
    return bool(name) and not any(word in name for word in SKIP_WORDS)


def quality(poi: dict) -> tuple[int, float]:
    level = {"AAAAA": 5, "AAAA": 4, "AAA": 3, "AA": 2, "A": 1}.get(_text(poi.get("level")), 0)
    return level, _rating(poi) or 0.0


def tags_for(poi: dict) -> tuple[str, ...]:
    text = _haystack(poi)
    tags: list[str] = []

    def add(*values: str) -> None:
        tags.extend(value for value in values if value not in tags)

    if any(word in text for word in INDOOR_WORDS):
        add("室内", "文化")
    if any(word in text for word in NATURE_WORDS):
        add("自然", "户外")
    if any(word in text for word in HISTORY_WORDS):
        add("历史", "文化")
    if any(word in text for word in STREET_WORDS):
        add("文化", "户外", "美食")
    if any(word in text for word in FAMILY_WORDS):
        add("亲子")
    if any(word in text for word in PHOTO_WORDS):
        add("摄影")
    if "公园" in text:
        add("休闲")

    level = _text(poi.get("level"))
    rating = _rating(poi)
    if level in ("AAAAA", "AAAA") or (rating is not None and rating >= 4.7):
        add("经典")
    if not tags:
        add("户外")
    return tuple(tags)


def _rating(poi: dict) -> float | None:
    try:
        rating = float(_text(poi.get("rating")))
    except ValueError:
        return None
    return rating if 0 <= rating <= 5 else None


def minutes_for(tags: tuple[str, ...]) -> int:
    if "室内" in tags:
        return MINUTES_INDOOR
    if "自然" in tags:
        return MINUTES_NATURE
    return MINUTES_DEFAULT


def ticket_for(poi: dict) -> int:
    """缺少参考价时按免费估算。"""
    match = re.search(r"\d{1,4}", _text(poi.get("cost")))
    return min(int(match[0]), 999) if match else 0


def hours_for(poi: dict) -> tuple[int, int]:
    """排期只接受一个时段，分段营业的场馆取最早开门和最晚闭馆时间。"""
    raw = f"{_text(poi.get('open_time'))} {_text(poi.get('opentime2'))}"
    windows = []
    for segment in raw.split():
        match = re.fullmatch(r"(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})", segment)
        if not match:
            continue
        opens = int(match[1]) * 60 + int(match[2])
        closes = int(match[3]) * 60 + int(match[4])
        if closes <= opens:
            # 跨夜或起止时间相同时，按开门后 8 小时估算。
            closes = opens + 8 * 60
        windows.append((opens, min(closes, MAX_CLOSING)))

    if not windows:
        return DEFAULT_HOURS
    opens = min(window[0] for window in windows)
    closes = max(window[1] for window in windows)
    if closes - opens < 60:
        return DEFAULT_HOURS
    return (min(opens, closes - 60), closes)


def description_for(poi: dict) -> str:
    parts = []
    if level := _text(poi.get("level")):
        parts.append(f"{level} 级景区")
    if (rating := _rating(poi)) is not None:
        parts.append(f"游客评分 {rating}")
    if area := _text(poi.get("business_area")):
        parts.append(f"位于{area}")
    if address := _text(poi.get("address")):
        parts.append(address)
    summary = "，".join(parts) or "地图收录的景点"
    return f"{summary}。开放时间与票价以景区当日公告为准。"


def merge(poi: dict) -> dict:
    """详情里的空值不覆盖搜索结果。"""
    detail = poi.get("detail")
    if not isinstance(detail, dict):
        return poi
    merged = dict(poi)
    merged.pop("detail", None)
    merged.update({key: value for key, value in detail.items() if value not in (None, "")})
    return merged


def build_place(poi: dict, source_id: str) -> Place | None:
    return build_place_from(merge(poi), source_id)


def build_place_from(record: dict, source_id: str) -> Place | None:
    name = _text(record.get("name"))
    identifier = _text(record.get("id"))
    if not name or not identifier:
        return None

    tags = tags_for(record)
    return Place(
        id=f"amap-{identifier}",
        name=name,
        area=_text(record.get("business_area")) or _text(record.get("adname")) or "市区",
        description=description_for(record),
        tags=tags,
        minutes=minutes_for(tags),
        ticket=ticket_for(record),
        sources=(source_id,),
        hours=hours_for(record),
    )


def point_of(record: dict) -> tuple[float, float] | None:
    try:
        longitude, latitude = (float(value) for value in _text(record.get("location")).split(","))
    except ValueError:
        return None
    return (longitude, latitude) if -180 <= longitude <= 180 and -90 <= latitude <= 90 else None


def _kilometres(origin: tuple[float, float], target: tuple[float, float]) -> float:
    longitude, latitude = origin
    return math.hypot(
        (target[0] - longitude) * 111 * math.cos(math.radians(latitude)),
        (target[1] - latitude) * 111,
    )


def _nearby(entries: list[tuple[Place, tuple[float, float] | None]], minimum: int) -> list[tuple]:
    """用经纬度中位数估算中心，避免少数远郊景点把中心拉偏。"""
    points = [point for _, point in entries if point]
    if len(points) < minimum:
        return entries

    center = (
        statistics.median(point[0] for point in points),
        statistics.median(point[1] for point in points),
    )
    kept = [
        entry
        for entry in entries
        if entry[1] is None or _kilometres(center, entry[1]) <= MAX_RADIUS_KM
    ]
    # 市区景点不够排期时，保留远郊候选。
    return kept if len(kept) >= minimum else entries


def build_city(
    city: str,
    pois: list[dict],
    source: Source,
    *,
    minimum: int = 3,
    limit: int = 14,
) -> City | None:
    picked: list[tuple[Place, tuple[float, float] | None]] = []
    seen: set[str] = set()
    for poi in pois:
        record = merge(poi)
        place = build_place_from(record, source.id)
        if place is None or place.name in seen:
            continue
        seen.add(place.name)
        picked.append((place, point_of(record)))
        if len(picked) >= limit:
            break

    if len(picked) < minimum:
        return None

    places = [place for place, _ in _nearby(picked, minimum)]
    counts = Counter(tag for place in places for tag in place.tags)
    areas = Counter(place.area for place in places if place.area != "市区")
    return City(
        name=city,
        summary=f"{city}自由行：按片区串起景点、用餐与住宿。",
        tags=tuple(tag for tag, _ in counts.most_common(3)) or ("人文历史",),
        hotel_area=areas.most_common(1)[0][0] if areas else "市中心",
        lunch=f"{city}本地小吃",
        dinner=f"{city}地方菜",
        places=tuple(places),
        sources=(source,),
    )
