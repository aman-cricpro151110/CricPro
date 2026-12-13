"""One Day International rules."""
from app.rules.base import FormatRules, Phase

ODI = FormatRules(
    key="odi",
    name="One Day International",
    short_name="ODI",
    description="50 overs per side. Maximum 10 overs per bowler.",
    overs_per_innings=50,
    innings_per_side=1,
    max_overs_per_bowler=10,
    phases=(
        Phase("Powerplay", 1, 10, max_fielders_outside=2, is_powerplay=True),
        Phase("Middle overs", 11, 40, max_fielders_outside=4),
        Phase("Death overs", 41, 50, max_fielders_outside=5),
    ),
    free_hit_on_no_ball=True,
    reviews_per_innings=2,
    super_over_on_tie=True,
)