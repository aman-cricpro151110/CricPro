"""Chart data for a player profile. Pure Python: no Flask, no database.

Geometry is worked out here so templates only print numbers into SVG attributes.
"""
from collections.abc import Mapping
from dataclasses import dataclass

from app.rules import FORMAT_KEYS, FORMAT_LABELS
from app.services.stats_tables import combine

BAR_MAX = 200
ROW_HEIGHT = 28

Counters = Mapping[str, int]


@dataclass(frozen=True)
class Bar:
    label: str
    value: int
    length: float
    y: int


@dataclass(frozen=True)
class BarChart:
    title: str
    subtitle: str
    bars: tuple[Bar, ...]
    height: int
    empty: bool


@dataclass(frozen=True)
class Slice:
    label: str
    value: int
    share: float  # percent of the whole, 0 to 100
    offset: float  # where the slice starts, 0 to 100
    tone: str


@dataclass(frozen=True)
class DonutChart:
    title: str
    subtitle: str
    slices: tuple[Slice, ...]
    total: int
    empty: bool


@dataclass(frozen=True)
class Charts:
    runs: BarChart
    scoring: DonutChart
    wickets: BarChart
    milestones: BarChart


def _n(counters: Counters, key: str) -> int:
    return int(counters.get(key, 0) or 0)


def _bar_chart(title: str, subtitle: str, items: list[tuple[str, int]]) -> BarChart:
    top = max((value for _, value in items), default=0)
    bars = []
    for index, (label, value) in enumerate(items):
        length = value / top * BAR_MAX if top else 0.0
        if value > 0:
            length = max(length, 4.0)
        bars.append(Bar(label, value, round(length, 1), index * ROW_HEIGHT))
    return BarChart(title, subtitle, tuple(bars), len(items) * ROW_HEIGHT + 4, top == 0)


def _donut(title: str, subtitle: str, items: list[tuple[str, int, str]]) -> DonutChart:
    total = sum(value for _, value, _ in items)
    slices, offset = [], 0.0
    for label, value, tone in items:
        share = value * 100 / total if total else 0.0
        if value > 0:
            slices.append(Slice(label, value, round(share, 2), round(offset, 2), tone))
        offset += share
    return DonutChart(title, subtitle, tuple(slices), total, total == 0)


def build_charts(by_format: Mapping[str, Counters]) -> Charts:
    lines = {fmt: by_format.get(fmt, {}) for fmt in FORMAT_KEYS}
    total = combine(lines.values())

    runs = _bar_chart(
        "Runs by format",
        "Career runs in each format",
        [(FORMAT_LABELS[fmt], _n(line, "bat_runs")) for fmt, line in lines.items()],
    )
    wickets = _bar_chart(
        "Wickets by format",
        "Career wickets in each format",
        [(FORMAT_LABELS[fmt], _n(line, "bowl_wickets")) for fmt, line in lines.items()],
    )

    boundary_fours = _n(total, "bat_fours") * 4
    boundary_sixes = _n(total, "bat_sixes") * 6
    other = max(0, _n(total, "bat_runs") - boundary_fours - boundary_sixes)
    scoring = _donut(
        "Where the runs come from",
        "Fours, sixes and everything else",
        [("Fours", boundary_fours, "fours"), ("Sixes", boundary_sixes, "sixes"),
         ("Running and other", other, "other")],
    )  # fmt: skip

    fifties = sum(_n(total, key) for key in ("bat_50s", "bat_60s", "bat_70s", "bat_80s", "bat_90s"))
    hundreds = sum(_n(total, key) for key in ("bat_100s", "bat_200s", "bat_300s", "bat_400s"))
    milestones = _bar_chart(
        "Batting milestones",
        "Scores reached, all formats",
        [("30s", _n(total, "bat_30s")), ("40s", _n(total, "bat_40s")),
         ("50-99", fifties), ("100+", hundreds)],
    )  # fmt: skip
    return Charts(runs, scoring, wickets, milestones)