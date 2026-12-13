"""Building blocks for format rules. Pure Python: no Flask, no database.

Over numbers in this module are 1-based: the first over of an innings is over 1.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Phase:
    """A stretch of overs with its own fielding restrictions (powerplay, middle, death)."""

    label: str
    start_over: int
    end_over: int
    max_fielders_outside: int
    is_powerplay: bool = False

    def contains(self, over_number: int) -> bool:
        return self.start_over <= over_number <= self.end_over


@dataclass(frozen=True)
class FormatRules:
    key: str
    name: str
    short_name: str
    description: str
    overs_per_innings: int | None  # None means unlimited (Test)
    innings_per_side: int
    balls_per_over: int = 6
    max_overs_per_bowler: int | None = None
    days: int = 1
    phases: tuple[Phase, ...] = ()
    free_hit_on_no_ball: bool = False
    reviews_per_innings: int = 0
    follow_on_lead: int | None = None
    declaration_allowed: bool = False
    super_over_on_tie: bool = False
    min_overs_per_day: int | None = None
    players_per_side: int = 11

    @property
    def is_limited_overs(self) -> bool:
        return self.overs_per_innings is not None

    @property
    def balls_per_innings(self) -> int | None:
        if self.overs_per_innings is None:
            return None
        return self.overs_per_innings * self.balls_per_over

    @property
    def max_balls_per_bowler(self) -> int | None:
        if self.max_overs_per_bowler is None:
            return None
        return self.max_overs_per_bowler * self.balls_per_over

    def phase_for(self, over_number: int) -> Phase | None:
        """The phase a given over belongs to, or None if the format has no phases."""
        for phase in self.phases:
            if phase.contains(over_number):
                return phase
        return None