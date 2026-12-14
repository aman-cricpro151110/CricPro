"""Builds the batting, bowling and fielding tables for a player profile.

Pure Python: no Flask, no database. It takes plain dictionaries of counters (one per format)
and returns tables a template can print. Averages and rates are calculated here, never stored.
"""
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from app.rules import FORMAT_KEYS, FORMAT_LABELS
from app.services import stat_calculations as sc

Counters = Mapping[str, int]
_IGNORED = ("bat_highest_not_out",)
_MAX_KEYS = ("bat_highest", "field_best_innings")
_BEST_FIGURES = (
    ("bowl_best_wkts", "bowl_best_runs"),
    ("bowl_best_match_wkts", "bowl_best_match_runs"),
)


@dataclass(frozen=True)
class Column:
    label: str
    has_data: bool
    is_total: bool = False


@dataclass(frozen=True)
class Row:
    label: str
    cells: tuple[str, ...] = ()
    strong: bool = False
    is_group: bool = False


@dataclass(frozen=True)
class StatsTable:
    key: str
    title: str
    columns: tuple[Column, ...]
    rows: tuple[Row, ...]
    note: str = ""


@dataclass(frozen=True)
class Spec:
    """One row of a table. A spec without a function is a group heading."""

    label: str
    fn: Callable[[Counters], str] | None = None
    strong: bool = False


# ------------------------------------------------------------------ helpers


def _n(counters: Counters, key: str) -> int:
    return int(counters.get(key, 0) or 0)


def _count(key: str) -> Callable[[Counters], str]:
    def read(c: Counters) -> str:
        return str(_n(c, key))

    return read


def _sum_of(*keys: str) -> Callable[[Counters], str]:
    def read(c: Counters) -> str:
        return str(sum(_n(c, key) for key in keys))

    return read


def _has_data(line: Counters) -> bool:
    return any(_n(line, key) for key in line if key not in _IGNORED)


def combine(lines: Iterable[Counters]) -> dict[str, int]:
    """Add formats together. Highest score and best figures take the best, not the sum."""
    lines = list(lines)
    total: dict[str, int] = {}
    for line in lines:
        for key in line:
            if key in _MAX_KEYS or key in _IGNORED or key.startswith("bowl_best"):
                continue
            total[key] = total.get(key, 0) + _n(line, key)

    highest, highest_not_out = 0, False
    for line in lines:
        score, not_out = _n(line, "bat_highest"), bool(line.get("bat_highest_not_out"))
        if score > highest or (score == highest and not_out):
            highest, highest_not_out = score, not_out
    total["bat_highest"] = highest
    total["bat_highest_not_out"] = highest_not_out  # type: ignore[assignment]
    total["field_best_innings"] = max((_n(line, "field_best_innings") for line in lines), default=0)

    for wickets_key, runs_key in _BEST_FIGURES:
        best = (0, 0)
        for line in lines:
            wickets, runs = _n(line, wickets_key), _n(line, runs_key)
            if wickets > best[0] or (wickets == best[0] and wickets > 0 and runs < best[1]):
                best = (wickets, runs)
        total[wickets_key], total[runs_key] = best
    return total


# ------------------------------------------------------------------ batting


def _highest(c: Counters) -> str:
    if _n(c, "bat_innings") == 0:
        return sc.display(None)
    return sc.format_highest(_n(c, "bat_highest"), bool(c.get("bat_highest_not_out")))


def _bat_average(c: Counters) -> str:
    value = sc.batting_average(_n(c, "bat_runs"), _n(c, "bat_innings"), _n(c, "bat_not_outs"))
    return sc.display(value)


def _bat_strike_rate(c: Counters) -> str:
    return sc.display(sc.strike_rate(_n(c, "bat_runs"), _n(c, "bat_balls")))


def _boundary_percent(c: Counters) -> str:
    value = sc.boundary_runs_percent(_n(c, "bat_fours"), _n(c, "bat_sixes"), _n(c, "bat_runs"))
    return sc.display(value)


BATTING = (
    Spec("Matches", _count("matches")),
    Spec("Innings", _count("bat_innings")),
    Spec("Runs", _count("bat_runs"), strong=True),
    Spec("Balls", _count("bat_balls")),
    Spec("Highest", _highest),
    Spec("Average", _bat_average, strong=True),
    Spec("Strike rate", _bat_strike_rate),
    Spec("Not outs", _count("bat_not_outs")),
    Spec("Fours", _count("bat_fours")),
    Spec("Sixes", _count("bat_sixes")),
    Spec("Boundary runs %", _boundary_percent),
    Spec("Ducks", _count("bat_ducks")),
    Spec("Milestones"),
    Spec("30s", _count("bat_30s")),
    Spec("40s", _count("bat_40s")),
    Spec("50s", _sum_of("bat_50s", "bat_60s", "bat_70s", "bat_80s", "bat_90s"), strong=True),
    Spec("100s", _count("bat_100s"), strong=True),
    Spec("200s", _count("bat_200s")),
    Spec("300s", _count("bat_300s")),
    Spec("400s", _count("bat_400s")),
    Spec("Inside the 50s (50 to 99)"),
    Spec("50-59", _count("bat_50s")),
    Spec("60-69", _count("bat_60s")),
    Spec("70-79", _count("bat_70s")),
    Spec("80-89", _count("bat_80s")),
    Spec("90-99", _count("bat_90s")),
)
BATTING_NOTE = (
    "Scores are counted once, in their own bracket. The 50s row adds up 50 to 99; "
    "100s counts 100 to 199."
)

# ------------------------------------------------------------------ bowling


def _best(wickets_key: str, runs_key: str) -> Callable[[Counters], str]:
    def read(c: Counters) -> str:
        wickets, runs = _n(c, wickets_key), _n(c, runs_key)
        if wickets == 0 and runs == 0:
            return sc.display(None)
        return sc.format_figures(wickets, runs)

    return read


def _overs(c: Counters) -> str:
    return sc.overs_text(_n(c, "bowl_balls"))


def _bowl_average(c: Counters) -> str:
    return sc.display(sc.bowling_average(_n(c, "bowl_runs"), _n(c, "bowl_wickets")))


def _economy(c: Counters) -> str:
    return sc.display(sc.economy(_n(c, "bowl_runs"), _n(c, "bowl_balls")))


def _bowl_strike_rate(c: Counters) -> str:
    return sc.display(sc.bowling_strike_rate(_n(c, "bowl_balls"), _n(c, "bowl_wickets")))


def _dot_percent(c: Counters) -> str:
    return sc.display(sc.percentage(_n(c, "bowl_dots"), _n(c, "bowl_balls")))


BOWLING = (
    Spec("Matches", _count("matches")),
    Spec("Innings", _count("bowl_innings")),
    Spec("Overs", _overs),
    Spec("Balls", _count("bowl_balls")),
    Spec("Runs", _count("bowl_runs")),
    Spec("Maidens", _count("bowl_maidens")),
    Spec("Wickets", _count("bowl_wickets"), strong=True),
    Spec("Average", _bowl_average, strong=True),
    Spec("Economy", _economy),
    Spec("Strike rate", _bowl_strike_rate),
    Spec("Best innings (BBI)", _best("bowl_best_wkts", "bowl_best_runs"), strong=True),
    Spec("Best match (BBM)", _best("bowl_best_match_wkts", "bowl_best_match_runs")),
    Spec("Dot ball %", _dot_percent),
    Spec("Wicket hauls"),
    Spec("3w", _count("bowl_3w")),
    Spec("4w", _count("bowl_4w")),
    Spec("5w", _count("bowl_5w"), strong=True),
    Spec("6w", _count("bowl_6w")),
    Spec("7w+", _count("bowl_7w")),
    Spec("10w (match)", _count("bowl_10w")),
    Spec("Discipline and extras"),
    Spec("Dot balls", _count("bowl_dots")),
    Spec("Wides", _count("bowl_wides")),
    Spec("No-balls", _count("bowl_no_balls")),
    Spec("Hat-tricks", _count("bowl_hat_tricks")),
)
BOWLING_NOTE = (
    "Hauls are exact: 4w counts innings of exactly four wickets. 7w+ counts seven or more, "
    "and 10w counts ten or more in a match."
)

# ----------------------------------------------------------------- fielding


def _catches(c: Counters) -> int:
    return _n(c, "field_catches") + _n(c, "field_keeper_catches")


def _dismissals(c: Counters) -> int:
    return _catches(c) + _n(c, "field_stumpings") + _n(c, "field_run_outs")


def _total_catches(c: Counters) -> str:
    return str(_catches(c))


def _total_dismissals(c: Counters) -> str:
    return str(_dismissals(c))


def _catch_success(c: Counters) -> str:
    caught = _catches(c)
    return sc.display(sc.percentage(caught, caught + _n(c, "field_drops")))


def _dismissals_per_match(c: Counters) -> str:
    return sc.display(sc.per_unit(_dismissals(c), _n(c, "matches")))


FIELDING = (
    Spec("Matches", _count("matches")),
    Spec("Innings", _count("field_innings")),
    Spec("Total dismissals", _total_dismissals, strong=True),
    Spec("Dismissals per match", _dismissals_per_match),
    Spec("Best in an innings", _count("field_best_innings")),
    Spec("Catches"),
    Spec("Catches (fielder)", _count("field_catches")),
    Spec("Catches (keeper)", _count("field_keeper_catches")),
    Spec("Total catches", _total_catches, strong=True),
    Spec("Dropped catches", _count("field_drops")),
    Spec("Catch success %", _catch_success),
    Spec("Other dismissals"),
    Spec("Stumpings", _count("field_stumpings")),
    Spec("Run-outs (direct)", _count("field_run_outs")),
    Spec("Run-out assists", _count("field_run_out_assists")),
)
FIELDING_NOTE = "Total dismissals = catches + stumpings + direct run-outs."

# ------------------------------------------------------------------- public


def _build(key, title, specs, note, by_format: Mapping[str, Counters]) -> StatsTable:
    lines = [by_format.get(fmt, {}) for fmt in FORMAT_KEYS]
    total = combine(lines)
    columns = tuple(
        Column(FORMAT_LABELS[fmt], _has_data(line))
        for fmt, line in zip(FORMAT_KEYS, lines, strict=True)
    ) + (Column("All", _has_data(total), is_total=True),)

    rows = []
    for spec in specs:
        if spec.fn is None:
            rows.append(Row(spec.label, is_group=True))
            continue
        cells = tuple(spec.fn(line) for line in [*lines, total])
        rows.append(Row(spec.label, cells, strong=spec.strong))
    return StatsTable(key, title, columns, tuple(rows), note)


def build_player_tables(by_format: Mapping[str, Counters]) -> tuple[StatsTable, ...]:
    """The batting, bowling and fielding tables. `by_format` maps a format key to counters."""
    return (
        _build("batting", "Batting", BATTING, BATTING_NOTE, by_format),
        _build("bowling", "Bowling", BOWLING, BOWLING_NOTE, by_format),
        _build("fielding", "Fielding", FIELDING, FIELDING_NOTE, by_format),
    )


def any_data(by_format: Mapping[str, Counters]) -> bool:
    return any(_has_data(line) for line in by_format.values())


def headline_stats(by_format: Mapping[str, Counters]) -> list[dict[str, str]]:
    """Four summary tiles for the top of the profile (all formats together)."""
    total = combine(by_format.get(fmt, {}) for fmt in FORMAT_KEYS)
    return [
        {
            "label": "Matches",
            "value": str(_n(total, "matches")),
            "sub": f"{_n(total, 'bat_innings')} batting innings",
        },
        {
            "label": "Runs",
            "value": str(_n(total, "bat_runs")),
            "sub": f"Avg {_bat_average(total)} | SR {_bat_strike_rate(total)}",
        },
        {
            "label": "Wickets",
            "value": str(_n(total, "bowl_wickets")),
            "sub": f"Econ {_economy(total)} | Avg {_bowl_average(total)}",
        },
        {
            "label": "Dismissals",
            "value": _total_dismissals(total),
            "sub": f"{_catches(total)} catches | {_n(total, 'field_stumpings')} stumpings",
        },
    ]