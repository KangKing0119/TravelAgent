from datetime import date
from typing import Protocol

from .catalog import City


class TravelTools(Protocol):
    """排期用的交通和天气服务。查不到时返回 None。"""

    def travel_minutes(self, origin: str, destination: str, departure: str) -> int | None:
        """预计耗时（分钟），含换乘时间。"""

    def weather_note(self, destination: str, day: date) -> str | None:
        """天气提示，注明来源和观测时间。"""


class PlaceSource(Protocol):
    """查询内置攻略未收录的城市。"""

    async def fetch_city(self, destination: str, limit: int = 12) -> City | None:
        """景点不足以安排行程时返回 None。"""
