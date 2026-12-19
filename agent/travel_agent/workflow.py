import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from .catalog import UNSUPPORTED_DESTINATION, City, destination_name
from .models import Day, Plan, PlanningError, PlanRequest, Requirements, Revision
from .retrieval import Retrieval
from .revisions import interpret_revision, load_revision_model
from .schedule import build_days, choose_places, dining_budget, finish_plan
from .tools import PlaceSource, TravelTools


class AgentState(TypedDict, total=False):
    request: dict
    previous: dict | None
    last_plan: dict
    requirements: dict
    revision: dict
    locks: list[str]
    scoped: bool
    hold: bool
    preserve_price: bool
    economy: bool
    ranked: list[str]
    retrieval_fallback: bool
    chosen: dict[int, dict[str, str]]
    daily_budget: dict[str, int]
    schedule: list[dict]
    plan: dict | None


def progress(stage: str, message: str) -> None:
    get_stream_writer()({"type": "progress", "stage": stage, "message": message})


def _models(state: AgentState) -> tuple[Requirements, Revision, Plan | None]:
    previous = Plan.model_validate(state["previous"]) if state["previous"] else None
    return (
        Requirements.model_validate(state["requirements"]),
        Revision.model_validate(state["revision"]),
        previous,
    )


def _fetch_city(places: PlaceSource, destination: str) -> City | None:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(places.fetch_city(destination))
    # 当前线程已有事件循环，不能嵌套调用 asyncio.run。
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, places.fetch_city(destination)).result()


def create_graph(
    checkpointer: Any,
    retrieval: Retrieval,
    tools: TravelTools | None = None,
    places: PlaceSource | None = None,
):
    model = load_revision_model()

    def interpret(state: AgentState) -> dict:
        progress("requirements", "确认目的地、旅行偏好和预算")
        request = PlanRequest.model_validate(state["request"])
        requirements = request.requirements
        normalized = destination_name(requirements.destination)
        requirements = requirements.model_copy(update={"destination": normalized})
        previous = request.previousPlan

        if request.message and previous is None:
            if state.get("last_plan"):
                previous = Plan.model_validate(state["last_plan"])
            else:
                raise PlanningError("请先生成一版行程再提交修改。")
        revision = interpret_revision(request.message, requirements, model) if request.message else Revision()
        requirements_patch = revision.model_dump(
            exclude_none=True,
            include={"destination", "days", "travelers", "budget", "startDate"},
        )
        if "destination" in requirements_patch:
            requirements_patch["destination"] = destination_name(requirements_patch["destination"])
        changed_fields = {
            field for field, value in requirements_patch.items() if value != getattr(requirements, field)
        }
        requirements = requirements.model_copy(update=requirements_patch)

        # 换城市后，原行程的住宿锁失效。
        locks = []
        if previous and previous.destination == requirements.destination:
            locks = list(previous.locks)
            if revision.keepHotel is True and "hotel" not in locks:
                locks.append("hotel")
            if revision.keepHotel is False and "hotel" in locks:
                locks.remove("hotel")

        # 只改住宿锁时，沿用原来的日程和费用。
        hold = bool(
            previous and request.message and not changed_fields and not revision.mode and not revision.place
        )
        return {
            "requirements": requirements.model_dump(mode="json"),
            "revision": revision.model_dump(mode="json"),
            "previous": previous.model_dump(mode="json") if previous else None,
            "scoped": bool(previous and revision.day and not changed_fields),
            "hold": hold,
            "preserve_price": "travelers" not in changed_fields,
            "locks": locks,
            "economy": revision.mode == "budget",
        }

    def retrieve(state: AgentState) -> dict:
        progress("retrieval", "先在攻略向量库中检索同城地点与参考资料")
        requirements, revision, _ = _models(state)
        focus = {
            "indoor": "室内 博物馆",
            "outdoor": "户外 自然",
            "easy": "休闲 少走路",
            "food": "美食 当地菜",
        }.get(revision.mode, "")
        terms = " ".join((requirements.destination, *requirements.preferences, focus))
        destination = requirements.destination
        ranked, fallback = retrieval.search(destination, terms)
        if ranked is None:
            progress("retrieval", f"攻略库暂无{destination}，改用地图服务检索景点")
            city = _fetch_city(places, destination) if places else None
            if city is None:
                raise PlanningError(UNSUPPORTED_DESTINATION)
            retrieval.ingest(city)
            progress("retrieval", f"已把{destination}的 {len(city.places)} 个景点写入攻略库")
            ranked, fallback = retrieval.search(destination, terms)
        if ranked is None:
            raise PlanningError(UNSUPPORTED_DESTINATION)
        return {"ranked": ranked, "retrieval_fallback": fallback}

    def select(state: AgentState) -> dict:
        progress("selection", "筛选景点并核对已知营业条件")
        requirements, revision, previous = _models(state)
        chosen = choose_places(
            requirements, state["ranked"], revision, previous, state["scoped"], state["economy"]
        )
        return {"chosen": chosen}

    def pair_meals(state: AgentState) -> dict:
        progress("dining", "搭配片区餐饮、交通和住宿费用")
        requirements, _, _ = _models(state)
        return {"daily_budget": dining_budget(requirements, state["economy"])}

    def schedule(state: AgentState) -> dict:
        progress("scheduling", "排布每日行程和交通缓冲")
        requirements, revision, previous = _models(state)
        if state["hold"] and previous:
            days = previous.days
        else:
            days = build_days(
                requirements,
                state["chosen"],
                state["daily_budget"],
                revision,
                previous,
                state["scoped"],
                state["locks"],
                state["preserve_price"],
                tools,
            )
        return {"schedule": [day.model_dump(mode="json") for day in days]}

    def validate(state: AgentState) -> str:
        progress("validation", "核对时间、预算与资料来源")
        total = sum(day["subtotal"] for day in state["schedule"])
        # 超预算最多重排一次。局部修改不能连带调整其他天的费用。
        if total > state["requirements"]["budget"] and not (
            state["economy"] or state["scoped"] or state["hold"]
        ):
            return "reduce"
        return "finish"

    def reduce(_state: AgentState) -> dict:
        progress("scheduling", "试算更节省的安排")
        return {"economy": True}

    def finish(state: AgentState) -> dict:
        requirements, revision, previous = _models(state)
        days = [Day.model_validate(day) for day in state["schedule"]]
        plan = finish_plan(
            requirements,
            days,
            revision,
            previous,
            state["locks"],
            state["retrieval_fallback"],
            tools,
        ).model_dump(mode="json")
        return {"plan": plan, "last_plan": plan, "requirements": state["requirements"]}

    builder = StateGraph(AgentState)
    for node in (interpret, retrieve, select, pair_meals, schedule, reduce, finish):
        builder.add_node(node)
    builder.add_edge(START, "interpret")
    builder.add_edge("interpret", "retrieve")
    builder.add_edge("retrieve", "select")
    builder.add_edge("select", "pair_meals")
    builder.add_edge("pair_meals", "schedule")
    builder.add_conditional_edges("schedule", validate, {"reduce": "reduce", "finish": "finish"})
    builder.add_edge("reduce", "select")
    builder.add_edge("finish", END)
    return builder.compile(checkpointer=checkpointer)
