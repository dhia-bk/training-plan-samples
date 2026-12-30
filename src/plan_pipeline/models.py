"""Pydantic schemas shared by every step of the pipeline."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

DayType = Literal["rest", "easy", "long", "tempo", "intervals", "race"]
Intensity = Literal["rest", "easy", "moderate", "hard"]


class Profile(BaseModel):
    id: str
    name: str
    goal: str
    race_distance_km: float
    days_per_week: int = Field(ge=1, le=6)
    current_weekly_km: float = Field(ge=0)
    age: int
    target_time_min: Optional[float] = None
    notes: str = ""


class Day(BaseModel):
    day: int = Field(ge=1, le=7, description="1 = Monday ... 7 = Sunday")
    type: DayType
    distance_km: float = Field(ge=0)
    duration_min: int = Field(ge=0)
    intensity: Intensity
    description: str = Field(description="One short line.")


class Week(BaseModel):
    week: int = Field(ge=1, le=8)
    lighter_week: bool = Field(default=False, description="True only for a planned recovery (cut-back) week.")
    days: list[Day] = Field(min_length=7, max_length=7)

    @field_validator("days")
    @classmethod
    def _days_in_order(cls, days: list[Day]) -> list[Day]:
        if [d.day for d in days] != list(range(1, 8)):
            raise ValueError("days must be numbered 1..7 in order")
        return days


class Plan(BaseModel):
    weeks: list[Week] = Field(min_length=8, max_length=8)

    @field_validator("weeks")
    @classmethod
    def _weeks_in_order(cls, weeks: list[Week]) -> list[Week]:
        if [w.week for w in weeks] != list(range(1, 9)):
            raise ValueError("weeks must be numbered 1..8 in order")
        return weeks


class Violation(BaseModel):
    rule: str
    week: int
    day: Optional[int] = None
    actual: str
    allowed: str

    def as_line(self) -> str:
        where = f"week {self.week}" + (f" day {self.day}" if self.day else "")
        return f"[{self.rule}] {where}: actual {self.actual}, allowed {self.allowed}"
