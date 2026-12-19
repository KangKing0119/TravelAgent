from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Slot = Literal["morning", "afternoon"]
Category = Literal["attraction", "food", "hotel", "transport", "free"]


class Requirements(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    destination: Text
    days: int = Field(ge=1, le=14)
    travelers: int = Field(ge=1, le=16)
    budget: int = Field(ge=0, le=1_000_000)
    startDate: date | None = None
    preferences: list[Text] = Field(default_factory=list, max_length=20)


class Item(BaseModel):
    time: str
    title: str
    category: Category
    description: str
    location: str
    durationMinutes: int = Field(ge=0)
    cost: int = Field(ge=0)
    sourceIds: list[str] = Field(default_factory=list)
    placeId: str | None = None
    indoor: bool = False


class Day(BaseModel):
    day: int
    title: str
    area: str
    date: str | None = None
    subtotal: int
    items: list[Item]


class Evidence(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    url: str
    updatedAt: str


class Plan(BaseModel):
    destination: str
    title: str
    summary: str
    totalCost: int
    currency: Literal["CNY"] = "CNY"
    days: list[Day]
    sources: list[Evidence]
    warnings: list[str] = Field(default_factory=list)
    changes: list[str] = Field(default_factory=list)
    locks: list[str] = Field(default_factory=list)


class PlanRequest(BaseModel):
    threadId: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    requirements: Requirements
    previousPlan: Plan | None = None
    message: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class Revision(BaseModel):
    day: int | None = Field(default=None, ge=1, le=14)
    slot: Slot | None = None
    mode: Literal["indoor", "outdoor", "easy", "food", "refresh", "budget"] | None = None
    place: str | None = None
    destination: str | None = None
    days: int | None = Field(default=None, ge=1, le=14)
    budget: int | None = Field(default=None, ge=0, le=1_000_000)
    travelers: int | None = Field(default=None, ge=1, le=16)
    startDate: date | None = None
    keepHotel: bool | None = None


class PlanningError(Exception):
    """错误消息会直接显示给用户。"""
