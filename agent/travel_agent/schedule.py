from datetime import timedelta
from math import ceil

from .catalog import CITIES, PLACES, SOURCES, Place
from .models import Day, Item, Plan, PlanningError, Requirements, Revision, Slot
from .tools import TravelTools

SLOTS: dict[Slot, str] = {"morning": "09:30", "afternoon": "14:30"}
TIMES_TO_SLOTS = {time: slot for slot, time in SLOTS.items()}


def minutes(time: str) -> int:
    hour, minute = map(int, time.split(":"))
    return hour * 60 + minute


def valid_slot(place: Place, requirements: Requirements, day: int, slot: Slot) -> bool:
    date = requirements.startDate
    start = minutes(SLOTS[slot])
    end = start + place.minutes
    opens, closes = place.hours
    return (
        (not date or (date.weekday() + day - 1) % 7 not in place.closed_days)
        and opens <= start
        and end <= closes
        and (slot != "morning" or end <= 12 * 60 + 15)
    )


def _previous_choices(previous: Plan | None) -> dict[int, dict[Slot, str]]:
    if not previous:
        return {}
    return {
        day.day: {
            TIMES_TO_SLOTS[item.time]: item.placeId
            for item in day.items
            if item.placeId in PLACES and item.time in TIMES_TO_SLOTS
        }
        for day in previous.days
    }


def _sibling_place(place_id: str) -> str | None:
    # 菽庄花园的游览路线已经包含钢琴博物馆，两条记录只能选一条。
    if place_id == "xm-piano":
        return "xm-garden-island"
    if place_id == "xm-garden-island":
        return "xm-piano"
    return None


def _best_candidate(
    candidates: list[str],
    ranked: list[str],
    area_usage: dict[str, int],
    *,
    active_area: str | None,
    previous_id: str | None,
    mode: str | None,
    economy: bool,
) -> str:
    def score(place_id: str) -> float:
        place = PLACES[place_id]
        value = -ranked.index(place_id) * 0.32
        value += 1.5 if "经典" in place.tags else 0
        value += 4.0 if place.area == active_area else 0
        value -= area_usage.get(place.area, 0) * (0.55 if not active_area else 0)
        value -= place.ticket * (0.13 if economy or mode == "budget" else 0.002)
        value -= place.minutes * (0.026 if mode == "easy" else 0)
        value -= 0.7 if place_id == previous_id and mode else 0
        # 同一天尽量把岛上的景点排在一起，少坐一次渡轮。
        if active_area and (active_area == "鼓浪屿") != (place.area == "鼓浪屿"):
            value -= 4.5
        return value

    return max(candidates, key=score)


def choose_places(
    requirements: Requirements,
    ranked: list[str],
    revision: Revision,
    previous: Plan | None,
    scoped: bool,
    economy: bool,
) -> dict[int, dict[Slot, str]]:
    old = _previous_choices(previous)
    target_days = [revision.day] if scoped and revision.day else range(1, requirements.days + 1)
    plan = {day: slots.copy() for day, slots in old.items()} if scoped else {}
    if scoped and revision.mode == "food":
        return plan

    target_slots = [revision.slot] if revision.slot else list(SLOTS)
    if scoped:
        # 先腾出要重排的时段，其他时段的景点仍然占用。
        for day in target_days:
            for slot in target_slots:
                plan.setdefault(day, {}).pop(slot, None)

    used = {place_id for day in plan.values() for place_id in day.values()}
    area_usage: dict[str, int] = {}
    for day in target_days:
        day_plan = plan.setdefault(day, {})
        matches_day = not revision.day or revision.day == day
        for slot in SLOTS:
            if scoped and slot not in target_slots:
                continue
            matches_slot = not revision.slot or revision.slot == slot
            targeted = matches_day and matches_slot
            mode = revision.mode if targeted else None
            if slot == "afternoon" and mode == "easy" and revision.slot is None:
                continue
            if not revision.mode and slot == "afternoon" and "少走路" in requirements.preferences:
                continue

            other_slot = day_plan.get("morning" if slot == "afternoon" else "afternoon")
            active_area = PLACES[other_slot].area if other_slot else None
            previous_id = old.get(day, {}).get(slot)
            requested = revision.place if targeted else None
            candidates = [
                place_id
                for place_id in ranked
                if place_id not in used
                and _sibling_place(place_id) not in used
                and valid_slot(PLACES[place_id], requirements, day, slot)
                and (mode != "indoor" or "室内" in PLACES[place_id].tags)
                and (mode != "outdoor" or "户外" in PLACES[place_id].tags)
                and (mode != "refresh" or place_id != previous_id)
            ]
            if requested:
                match = next(
                    (place_id for place_id in ranked if requested in (place_id, PLACES[place_id].name)), None
                )
                if not match:
                    raise PlanningError(
                        "本地攻略还没有找到该景点。请选择已有行程中的景点或改成室内、户外活动。"
                    )
                if match in candidates:
                    candidates = [match]
                elif revision.slot or not valid_slot(PLACES[match], requirements, day, "afternoon"):
                    raise PlanningError(
                        f"{PLACES[match].name} 与已排日程或已知开放时间冲突，请尝试其他日期或时段。"
                    )
                else:
                    continue
            if not candidates:
                continue

            chosen = _best_candidate(
                candidates,
                ranked,
                area_usage,
                active_area=active_area,
                previous_id=previous_id,
                mode=mode,
                economy=economy,
            )
            day_plan[slot] = chosen
            used.add(chosen)
            area = PLACES[chosen].area
            area_usage[area] = area_usage.get(area, 0) + 1
            if requested:
                revision = revision.model_copy(update={"place": None})

    return plan


def dining_budget(requirements: Requirements, economy: bool) -> dict[str, int]:
    travelers = requirements.travelers
    return {
        "lunch": (22 if economy else 36) * travelers,
        "dinner": (32 if economy else 58) * travelers,
        "room": (160 if economy else 255) * ceil(travelers / 2),
        "local": (5 if economy else 9) * travelers,
        "ferry": 45 * travelers,
    }


def _transfer(
    from_area: str, to_area: str, time: str, budget: dict[str, int], tools: TravelTools | None
) -> Item:
    ferry = from_area != to_area and "鼓浪屿" in (from_area, to_area)
    duration = 70 if ferry else (20 if from_area == to_area else 35)
    if tools:
        provided = tools.travel_minutes(from_area, to_area, time)
        if provided is not None and provided >= 0:
            duration = provided
    route = f"{from_area} → {to_area}"
    return Item(
        time=time,
        title="渡轮与步行" if ferry else "市内交通",
        category="transport",
        location=route,
        durationMinutes=duration,
        cost=budget["ferry" if ferry else "local"],
        description="核对游客船线、班次与往返票口径，预留候船。"
        if ferry
        else "优先考虑公共交通，并为步行或候车预留时间。",
    )


def _activity(place: Place | None, area: str, time: str, travelers: int) -> Item:
    if not place:
        return Item(
            time=time,
            title="自由活动与休息",
            category="free",
            location=area,
            description="在当天片区休息，或留作天气与预约变动的缓冲。",
            durationMinutes=75,
            cost=0,
        )
    return Item(
        time=time,
        title=place.name,
        category="attraction",
        location=place.area,
        description=place.description,
        durationMinutes=place.minutes,
        cost=place.ticket * travelers,
        sourceIds=list(place.sources),
        placeId=place.id,
        indoor="室内" in place.tags,
    )


def _meal(area: str, time: str, title: str, amount: int, changed: bool) -> Item:
    description = (
        "在同一片区挑选有当地菜的小馆，入店前确认排队和忌口。"
        if changed
        else "就近选择明码标价的小馆，按人数分配餐费。"
    )
    return Item(
        time=time,
        title=title,
        category="food",
        location=area,
        description=description,
        durationMinutes=60,
        cost=amount,
    )


def build_days(
    requirements: Requirements,
    chosen: dict[int, dict[Slot, str]],
    budget: dict[str, int],
    revision: Revision,
    previous: Plan | None,
    scoped: bool,
    locks: list[str],
    preserve_price: bool,
    tools: TravelTools | None = None,
) -> list[Day]:
    city = CITIES[requirements.destination]
    old = {day.day: day for day in previous.days} if previous and previous.destination == city.name else {}
    result = []
    for day_number in range(1, requirements.days + 1):
        old_day = old.get(day_number)
        if scoped and old_day and revision.day != day_number:
            result.append(old_day)
            continue

        choices = chosen.get(day_number, {})
        am = PLACES.get(choices.get("morning", ""))
        pm = PLACES.get(choices.get("afternoon", ""))
        am_area = am.area if am else (pm.area if pm else city.hotel_area)
        pm_area = pm.area if pm else am_area
        hotel = None
        if old_day:
            hotel = next((entry for entry in old_day.items if entry.category == "hotel"), None)
        keep_hotel = hotel is not None and (scoped or "hotel" in locks)
        lodge = hotel.location if keep_hotel else city.hotel_area

        dinner_area = lodge if pm_area == "鼓浪屿" else pm_area
        food_focus = revision.mode == "food" and (revision.day is None or revision.day == day_number)
        lunch = _meal(
            am_area, "12:15", "当地小吃午餐" if food_focus else city.lunch, budget["lunch"], food_focus
        )
        dinner = _meal(
            dinner_area,
            "18:30",
            "地方菜与夜间小馆" if food_focus else city.dinner,
            budget["dinner"],
            food_focus,
        )

        if scoped and old_day:
            old_meals = {item.time: item for item in old_day.items if item.category == "food"}
            if food_focus:
                if revision.slot == "morning":
                    dinner = old_meals.get(dinner.time, dinner)
                if revision.slot == "afternoon":
                    lunch = old_meals.get(lunch.time, lunch)
            else:
                if lunch.time in old_meals:
                    lunch = old_meals[lunch.time].model_copy(update={"location": am_area})
                if dinner.time in old_meals:
                    dinner = old_meals[dinner.time].model_copy(update={"location": dinner_area})

        items = [
            _transfer(lodge, am_area, "08:15" if am_area == "鼓浪屿" else "08:50", budget, tools),
            _activity(am, am_area, SLOTS["morning"], requirements.travelers),
            lunch,
        ]
        if am_area != pm_area:
            items.append(_transfer(am_area, pm_area, "13:20", budget, tools))
        items.append(_activity(pm, pm_area, SLOTS["afternoon"], requirements.travelers))
        if pm_area != dinner_area:
            items.append(_transfer(pm_area, dinner_area, "17:00", budget, tools))
        items.append(dinner)
        if day_number < requirements.days:
            if lodge != dinner_area:
                items.append(_transfer(dinner_area, lodge, "19:35", budget, tools))
            check_in = Item(
                time="20:15",
                title="市区住宿",
                category="hotel",
                location=lodge,
                description=f"建议按 {ceil(requirements.travelers / 2)} 间房估算，并核对入住须知和取消政策。",
                durationMinutes=30,
                cost=budget["room"],
            )
            # 即使锁定了住宿地点，人数变化后也要重算房费。
            if keep_hotel and preserve_price:
                check_in = hotel
            items.append(check_in)
        else:
            items.append(
                Item(
                    time="20:15",
                    title="返程预留",
                    category="free",
                    location=lodge,
                    description="根据返程车次或航班调整当晚安排，并另行核算城际交通。",
                    durationMinutes=30,
                    cost=0,
                )
            )
        area = am_area if pm_area == am_area else f"{am_area} · {pm_area}"
        title = " / ".join(place.name for place in (am, pm) if place) or "留白与自由探索"
        date = requirements.startDate
        items.sort(key=lambda item: item.time)
        result.append(
            Day(
                day=day_number,
                title=title,
                area=area,
                items=items,
                subtotal=sum(item.cost for item in items),
                date=(date + timedelta(days=day_number - 1)).isoformat() if date else None,
            )
        )
    return result


def finish_plan(
    requirements: Requirements,
    days: list[Day],
    revision: Revision,
    previous: Plan | None,
    locks: list[str],
    db_fallback: bool,
    tools: TravelTools | None = None,
) -> Plan:
    total = sum(day.subtotal for day in days)
    warnings = [
        "费用为全团估算，包含列出的餐饮、住宿、门票及市内交通。城际往返和未列明项目另计。",
        "营业、票价、预约和交通信息会变化，请在出发前查阅官方最新公告。",
    ]
    if not requirements.startDate:
        warnings.append("尚未指定出发日期。选定日期后仍需核对营业日、节假日及预约名额。")
    if total > requirements.budget:
        warnings.append(
            f"预计总额超过预算 ¥{total - requirements.budget:,}。可减少付费项目、调整住宿或提高预算。"
        )
    if tools and requirements.startDate:
        for day in days:
            date = requirements.startDate + timedelta(days=day.day - 1)
            note = tools.weather_note(requirements.destination, date)
            if note:
                warnings.append(f"{day.date}: {note}")
    if db_fallback:
        warnings.append("向量数据库暂不可用，本次已使用同城本地资料检索。")
    if any(not any(item.category == "attraction" for item in day.items) for day in days):
        warnings.append("部分日期的可用景点资料有限，已保留自主活动时段。")
    if revision.mode in ("indoor", "outdoor"):
        affected = [day for day in days if not revision.day or day.day == revision.day]
        candidate_items = [
            item
            for day in affected
            for item in day.items
            if item.time in TIMES_TO_SLOTS
            and (not revision.slot or TIMES_TO_SLOTS[item.time] == revision.slot)
        ]
        if any(item.category != "attraction" for item in candidate_items):
            warnings.append("部分指定时段缺少符合偏好且时间可行的景点资料，已保留休息时间。")

    for day in days:
        if any(
            minutes(a.time) + a.durationMinutes > minutes(b.time) for a, b in zip(day.items, day.items[1:])
        ):
            raise PlanningError(f"第 {day.day} 天的安排有时间冲突。请缩短游览时间或减少跨片区活动。")

    sources = dict.fromkeys(source for day in days for item in day.items for source in item.sourceIds)
    changes = _plan_changes(previous, days, total, revision, locks) if previous else []
    return Plan(
        destination=requirements.destination,
        title=f"{requirements.destination} · {requirements.days} 天自由行",
        summary=f"{requirements.travelers} 人同行，行程覆盖 {len({day.area for day in days})} 个片区组合。",
        days=days,
        totalCost=total,
        sources=[SOURCES[source] for source in sources if source in SOURCES],
        warnings=warnings,
        changes=changes,
        locks=locks,
    )


def _plan_changes(
    previous: Plan, days: list[Day], total: int, revision: Revision, locks: list[str]
) -> list[str]:
    old_days = {day.day: day for day in previous.days}
    label = {
        "indoor": "调整室内活动",
        "outdoor": "调整户外活动",
        "easy": "放缓游览节奏",
        "food": "调整用餐",
        "budget": "调整预算分配",
    }.get(revision.mode, "更新行程安排")

    changes = []
    for day in days:
        old = old_days.get(day.day)
        if old is None:
            changes.append(f"新增第 {day.day} 天：{day.area}。")
        elif old != day:
            changes.append(f"第 {day.day} 天{label}，当日估算 ¥{day.subtotal:,}。")

    if len(days) < len(old_days):
        changes.append(f"行程缩短至 {len(days)} 天。")
    if total != previous.totalCost:
        changes.append(f"总估算由 ¥{previous.totalCost:,} 更新为 ¥{total:,}。")
    if "hotel" in locks:
        changes.append("已锁定现有住宿地点。")
    elif "hotel" in previous.locks and revision.keepHotel is False:
        changes.append("已解锁住宿地点。")
    if not changes:
        changes.append("当前安排已符合可识别的修改要求。")
    return changes
