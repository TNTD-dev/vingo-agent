"""Khớp quy tắc giá với dữ liệu khu của sơ đồ."""

import re
from math import hypot
from typing import Literal

from vingo_agent.schemas.chat import Strict, VenueName

LEVEL_SEGMENT = re.compile(r"T([0-9]+)", re.IGNORECASE)


def stand_of(zone: dict) -> str:
    """Khán đài của khu; API chưa trả stand_code thì lấy đoạn đầu của mã (A-T2-Z01 → A)."""
    return (zone.get("stand_code") or zone.get("code", "").split("-", 1)[0]).casefold()


def level_of(zone: dict) -> int | None:
    """Tầng của khu; API chưa trả level thì lấy đoạn Tn trong mã (A-T2-Z01 → 2)."""
    if zone.get("level") is not None:
        return zone["level"]
    for segment in zone.get("code", "").split("-")[1:]:
        if match := LEVEL_SEGMENT.fullmatch(segment):
            return int(match.group(1))
    return None


class ZoneRule(Strict):
    tier_name: VenueName
    stands: list[VenueName] | None = None
    levels: list[int] | None = None
    code_contains: VenueName | None = None
    near_field: bool | None = None
    kind: Literal["SEATED", "STANDING"] | None = None

    def describe(self) -> str:
        criteria = []
        if self.stands is not None:
            criteria.append("khán đài " + (", ".join(self.stands) or "[]"))
        if self.levels is not None:
            criteria.append("tầng " + (", ".join(map(str, self.levels)) or "[]"))
        if self.code_contains is not None:
            criteria.append(f"mã chứa {self.code_contains}")
        if self.near_field is not None:
            criteria.append("gần sân" if self.near_field else "xa sân")
        if self.kind is not None:
            criteria.append("khu ngồi" if self.kind == "SEATED" else "khu đứng")
        return ", ".join(criteria)

    def matches(self, zone: dict, near_field: bool | None) -> bool:
        return (
            (self.stands is None or stand_of(zone) in {s.casefold() for s in self.stands})
            and (self.levels is None or level_of(zone) in self.levels)
            and (self.code_contains is None or self.code_contains.casefold() in zone["code"].casefold())
            and (self.near_field is None or self.near_field is near_field)
            and (self.kind is None or self.kind == zone.get("kind"))
        )


def classify_near_field(zones: dict[str, dict]) -> dict[str, bool]:
    """Xác định khu gần sân từ tầng hoặc bounds, bỏ qua khu thiếu dữ liệu để phân loại."""
    lowest_levels: dict[str, int] = {}
    for zone in zones.values():
        level = level_of(zone)
        if level is not None:
            stand = stand_of(zone)
            lowest_levels[stand] = min(level, lowest_levels.get(stand, level))
    if lowest_levels:
        return {
            code: level_of(zone) == lowest_levels[stand_of(zone)]
            for code, zone in zones.items()
            if level_of(zone) is not None
        }

    bounds = {code: zone["bounds"] for code, zone in zones.items() if zone.get("bounds") is not None}
    if not bounds:
        return {}
    center_x = (min(b["x"] for b in bounds.values()) + max(b["x"] + b["width"] for b in bounds.values())) / 2
    center_y = (min(b["y"] for b in bounds.values()) + max(b["y"] + b["height"] for b in bounds.values())) / 2
    ranked = sorted(
        bounds,
        key=lambda code: (
            hypot(
                bounds[code]["x"] + bounds[code]["width"] / 2 - center_x,
                bounds[code]["y"] + bounds[code]["height"] / 2 - center_y,
            ),
            code,
        ),
    )
    return {code: index < (len(ranked) + 2) // 3 for index, code in enumerate(ranked)}
