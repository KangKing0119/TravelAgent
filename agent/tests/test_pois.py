from travel_agent.catalog import Source
from travel_agent.pois import build_city, hours_for, tags_for, ticket_for

SOURCE = Source(
    "amap-测试城", "高德地图 · 测试城景点检索", "https://uri.amap.com/search?city=测试城", "2026-12-12"
)


def poi(name: str, type_: str, **extra) -> dict:
    return {"id": f"p-{name}", "name": name, "type": type_, **extra}


def test_tags_follow_poi_type_and_name():
    assert {"室内", "文化"} <= set(tags_for(poi("洛阳博物馆", "科教文化服务;博物馆;博物馆")))
    assert {"自然", "户外"} <= set(tags_for(poi("王城公园", "风景名胜;公园广场;公园")))
    assert {"历史", "文化"} <= set(tags_for(poi("龙门石窟", "风景名胜;风景名胜;世界遗产")))
    assert "经典" in tags_for(poi("龙门石窟", "风景名胜;风景名胜;世界遗产", level="AAAAA"))


def test_address_words_do_not_leak_into_tags():
    place = poi("某某广场", "风景名胜;公园广场;城市广场", address="文化路 1 号")
    assert "文化" not in tags_for(place)


def test_hours_keep_every_opening_window():
    # 分段营业时用最早开门和最晚闭馆时间。
    assert hours_for({"open_time": "10:00-13:00 15:00-18:00"}) == (600, 1080)
    assert hours_for({"open_time": "24小时营业", "opentime2": "周一至周日 00:00-24:00"}) == (0, 22 * 60)
    assert hours_for({}) == (9 * 60, 17 * 60)


def test_ticket_reads_cost_and_defaults_to_free():
    assert ticket_for({"cost": "80"}) == 80
    assert ticket_for({"cost": ""}) == 0


def test_build_city_needs_enough_places_and_keeps_its_source():
    pois = [poi(f"景点{index}", "风景名胜;风景名胜;风景名胜") for index in range(3)]
    city = build_city("测试城", pois, SOURCE)
    assert city is not None
    assert (city.name, len(city.places), city.sources) == ("测试城", 3, (SOURCE,))
    assert build_city("测试城", pois[:2], SOURCE) is None


def test_build_city_drops_sights_far_from_the_city_center():
    downtown = [
        poi(f"市区景点{index}", "风景名胜;风景名胜;风景名胜", location="100.000000,30.000000")
        for index in range(3)
    ]
    # 北纬 30° 时，经度相差 1° 约为 96 公里。
    county = poi("远郊景点", "风景名胜;风景名胜;风景名胜", location="101.000000,30.000000")
    city = build_city("测试城", [*downtown, county], SOURCE)
    assert city is not None
    assert {place.name for place in city.places} == {"市区景点0", "市区景点1", "市区景点2"}
