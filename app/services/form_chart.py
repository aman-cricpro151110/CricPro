"""Recent-form chart data. Pure Python: no Flask, no database.

Rows are dictionaries with played_on, runs, balls and not_out, newest first.
"""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

COUNT = 10
SLOT = 30
BAR_W = 20
LEFT = 10
BASE_Y = 120.0
CHART_H = 100.0
MIN_TOP = 50.0

Row = Mapping


@dataclass(frozen=True)
class FormBar:
    label: str
    date_text: str
    tone: str
    x: float
    y: float
    width: float
    height: float
    cx: float
    text_y: float


@dataclass(frozen=True)
class FormChart:
    bars: tuple[FormBar, ...]
    avg_y: float | None
    avg_text: str
    summary: tuple[tuple[str, str], ...]
    trend: str
    empty: bool


def _average(rows: Sequence[Row]) -> float | None:
    outs = sum(1 for r in rows if not r["not_out"])
    if outs == 0:
        return None
    return round(sum(r["runs"] for r in rows) / outs, 2)


def _strike_rate(rows: Sequence[Row]) -> float | None:
    balls = sum(r["balls"] for r in rows)
    if balls <= 0:
        return None
    return round(sum(r["runs"] for r in rows) * 100 / balls, 2)


def _text(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def _tone(runs: int, not_out: bool) -> str:
    if runs >= 100:
        return "hundred"
    if runs >= 50:
        return "fifty"
    if runs == 0 and not not_out:
        return "duck"
    return "normal"


def _trend(rows: Sequence[Row]) -> str:
    if len(rows) < 7:
        return ""
    now, before = _average(rows[:5]), _average(rows[5:COUNT])
    if now is None or before is None:
        return ""
    if now - before >= 5:
        return "Rising"
    if before - now >= 5:
        return "Falling"
    return "Steady"


def build_form(rows: Sequence[Row], count: int = COUNT) -> FormChart:
    shown = list(rows[:count])  # newest first
    if not shown:
        return FormChart((), None, "-", (), "", True)

    average = _average(shown)
    top = max([MIN_TOP, *(float(r["runs"]) for r in shown)] + ([average] if average else []))

    ordered = shown[::-1]  # oldest to newest, drawn left to right
    start = LEFT + (count - len(ordered)) * SLOT  # newest bar always sits at the right
    bars = []
    for index, row in enumerate(ordered):
        runs = row["runs"]
        height = 2.0 if runs == 0 else max(runs / top * CHART_H, 3.0)
        x = start + index * SLOT + (SLOT - BAR_W) / 2
        y = BASE_Y - height
        played = row["played_on"]
        bars.append(
            FormBar(
                label=f"{runs}*" if row["not_out"] else str(runs),
                date_text=f"{played.day}/{played.month}",
                tone=_tone(runs, row["not_out"]),
                x=round(x, 1),
                y=round(y, 1),
                width=float(BAR_W),
                height=round(height, 1),
                cx=round(x + BAR_W / 2, 1),
                text_y=round(y - 4, 1),
            )
        )

    best = max(shown, key=lambda r: (r["runs"], r["not_out"]))
    summary = (
        ("Last 5 average", _text(_average(shown[:5]))),
        (f"Last {len(shown)} average", _text(average)),
        ("Strike rate", _text(_strike_rate(shown))),
        ("50+ scores", str(sum(1 for r in shown if r["runs"] >= 50))),
        ("Highest", f"{best['runs']}*" if best["not_out"] else str(best["runs"])),
    )
    avg_y = None if average is None else round(BASE_Y - average / top * CHART_H, 1)
    return FormChart(tuple(bars), avg_y, _text(average), summary, _trend(shown), False)