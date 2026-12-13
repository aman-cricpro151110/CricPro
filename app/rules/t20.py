"""Twenty20 rules."""
from app.rules.base import FormatRules, Phase

T20 = FormatRules(
    key="t20",
    name="Twenty20",
    short_name="T20",
    description="20 overs per side. Maximum 4 overs per bowler.",
    overs_per_innings=20,
    innings_per_side=1,
    max_overs_per_bowler=4,
    phases=(
        Phase("Powerplay", 1, 6, max_fielders_outside=2, is_powerplay=True),
        Phase("Middle overs", 7, 15, max_fielders_outside=5),
        Phase("Death overs", 16, 20, max_fielders_outside=5),
    ),
    free_hit_on_no_ball=True,
    reviews_per_innings=1,
    super_over_on_tie=True,
)