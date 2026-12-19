import logging
import os
import re
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values
from langchain_openai import ChatOpenAI
from pydantic import ValidationError

from .catalog import CITIES, PLACES
from .models import PlanningError, Requirements, Revision

LOGGER = logging.getLogger(__name__)
MODEL_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
MODEL_EMPTY_TEXT = {"", "no", "none", "null", "n/a", "无", "未提及"}
PLACE_CATEGORIES = {
    "景点",
    "展厅",
    "展馆",
    "室内展厅",
    "室内展馆",
    "博物馆",
    "美术馆",
    "室内活动",
    "户外活动",
}
CHINESE_NUMBERS = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
NUMBERS = r"([0-9]{1,2}|十[一二三四五六七八九]?|[一二两三四五六七八九])"

REVISION_PROMPT = (
    "以 JSON 提取行程修改意图。用户未提及的字段必须用 null 表示。day是第几天，days是总天数；"
    "budget是人民币整数总额；place 只接受用户明确给出的景点专名。"
    "展厅、博物馆等类别填在 mode 对应的活动类型中，place 填 null。"
    "destination 是明确要求改去的城市。"
    "不要发明用户没提出的修改。keepHotel仅表示明确保留或解锁住宿。"
)


def _number(value: str) -> int:
    if value.isdecimal():
        return int(value)
    if value.startswith("十"):
        return 10 + CHINESE_NUMBERS.get(value[1:], 0)
    return CHINESE_NUMBERS[value]


def load_revision_model():
    settings = {**dotenv_values(MODEL_ENV_FILE, encoding="utf-8-sig", interpolate=False), **os.environ}
    base_url = (settings.get("BAILIAN_BASE_URL") or "").strip()
    api_key = (settings.get("BAILIAN_API_KEY") or "").strip()
    model = (settings.get("BAILIAN_MODEL") or "").strip()
    if not api_key:
        return None
    if not base_url or not model:
        LOGGER.warning("Set BAILIAN_BASE_URL and BAILIAN_MODEL to enable Bailian.")
        return None
    endpoint = urlsplit(base_url)
    if (
        endpoint.scheme == "https"
        and endpoint.hostname
        and endpoint.hostname.endswith(".maas.aliyuncs.com")
        and endpoint.path in ("", "/")
        and not endpoint.query
        and not endpoint.fragment
    ):
        base_url = base_url.rstrip("/") + "/compatible-mode/v1"
    client = ChatOpenAI(
        model=model,
        base_url=base_url,
        api_key=api_key,
        timeout=30,
        max_retries=0,
        use_responses_api=False,
    )
    return client.with_structured_output(Revision, method="json_schema")


def _offline_fields(message: str) -> dict:
    fields = {}
    if match := re.search(r"第\s*" + NUMBERS + r"\s*[天日]", message):
        fields["day"] = _number(match[1])

    if match := re.search(
        r"(?:天数(?:调整|改|设)?[为成到]?|(?:行程)?(?:改成|改为|延长到|缩短到|延长至|缩短至))\s*"
        + NUMBERS
        + r"\s*天",
        message,
    ):
        fields["days"] = _number(match[1])

    if match := re.search(
        r"(?:预算|总额)(?:上限)?(?:\s|[降提增减控制调整改为成到在至不超过设定:：￥¥])*"
        r"([0-9][0-9,\uFF0C]*(?:\.[0-9]+)?)(\s*万)?",
        message,
    ):
        value = Decimal(match[1].replace(",", "").replace("，", ""))
        fields["budget"] = int(value * (10_000 if match[2] else 1))

    if match := re.search(
        r"(?:同行(?:人数)?|人数|改成|改为)(?:\s|[调整改为成到至:：])*" + NUMBERS + r"\s*(?:个?人|位)",
        message,
    ):
        fields["travelers"] = _number(match[1])
    if match := re.search(r"\b(20\d\d-\d\d-\d\d)\b", message):
        fields["startDate"] = match[1]
    if match := re.search(
        r"(?:(?:目的地|城市)\s*(?:换|改)?(?:成|为|到|去|:|：)\s*|(?:改去|换去))"
        r"([\u4e00-\u9fff]{2,6}|[a-zA-Z]+)",
        message,
    ):
        fields["destination"] = next((city for city in CITIES if match[1].startswith(city)), match[1])

    if any(word in message for word in ("下午", "午后")):
        fields["slot"] = "afternoon"
    elif any(word in message for word in ("上午", "早上")):
        fields["slot"] = "morning"

    if any(word in message for word in ("室内", "避雨", "雨天", "美术馆")):
        fields["mode"] = "indoor"
    elif any(word in message for word in ("户外", "室外")):
        fields["mode"] = "outdoor"
    elif any(word in message for word in ("少走", "步行", "轻松", "慢一点", "慢节奏", "慢一些", "减少景点")):
        fields["mode"] = "easy"
    elif any(word in message for word in ("吃", "美食", "午餐", "晚餐", "用餐")):
        fields["mode"] = "food"
    elif any(word in message for word in ("省钱", "便宜", "省一点", "低预算")):
        fields["mode"] = "budget"
    elif fields.keys() & {"day", "slot"} and any(word in message for word in ("换", "重排", "重新")):
        fields["mode"] = "refresh"

    if re.search(
        r"不换(?:酒店|住宿)|(?:酒店|住宿)[^，。；,;]{0,5}(?:保留|不变|不换|保持)"
        r"|(?:保留|锁定|保持)(?:原|原有|同一)?(?:酒店|住宿)",
        message,
    ):
        fields["keepHotel"] = True
    if re.search(r"解锁(?:酒店|住宿)|(?:酒店|住宿)(?:可以换|可换|解锁)", message):
        fields["keepHotel"] = False

    for place in sorted(PLACES.values(), key=lambda place: len(place.name), reverse=True):
        alternatives = (place.name, place.name.split("（")[0])
        if any(re.search(r"(?:成|为|安排|去|参观)\s*" + re.escape(name), message) for name in alternatives):
            fields["place"] = place.id
            break
    return fields


def interpret_revision(message: str, requirements: Requirements, model) -> Revision:
    fields = _offline_fields(message)
    if model is not None:
        try:
            response = model.invoke([("system", REVISION_PROMPT), ("human", message)])
            if isinstance(response, Revision):
                model_fields = response.model_dump(exclude_none=True)
                for name in ("place", "destination"):
                    value = model_fields.get(name, "").strip().casefold()
                    if value in MODEL_EMPTY_TEXT or (name == "place" and value in PLACE_CATEGORIES):
                        model_fields.pop(name, None)
                # 两边都识别到的字段以本地规则为准。
                fields = model_fields | fields
        except Exception as error:
            LOGGER.warning("Bailian revision request failed (%s); using local rules.", type(error).__name__)
    try:
        revision = Revision.model_validate(fields)
    except ValidationError as exc:
        raise PlanningError(
            "改程参数无效。天数支持 1–14 天，人数支持 1–16 人，预算支持 0–1,000,000 元。"
        ) from exc

    if not set(fields) - {"day", "slot"}:
        raise PlanningError("请描述想改的内容，例如「第 2 天改成室内活动，酒店保留」或「预算改为 2000 元」。")
    if revision.day and revision.day > (revision.days or requirements.days):
        raise PlanningError(f"行程中没有第 {revision.day} 天，请核对要修改的日期。")
    return revision
