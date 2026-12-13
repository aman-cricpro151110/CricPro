"""Custom format: the user picks the number of overs (for example 10-over or tapeball games)."""
from app.rules.base import FormatRules, Phase

MIN_CUSTOM_OVERS = 1
MAX_CUSTOM_OVERS = 100


def custom_rules(overs: int) -> FormatRules:
    """Build rules for a match of `overs` overs per side."""
    if isinstance(overs, bool) or not isinstance(overs, int):
        raise ValueError("Overs must be a whole number.")
    if not MIN_CUSTOM_OVERS <= overs <= MAX_CUSTOM_OVERS:
        raise ValueError(f"Overs must be between {MIN_CUSTOM_OVERS} and {MAX_CUSTOM_OVERS}.")

    # Powerplay is the first 30% of the innings (rounded up), like T20.
    powerplay_end = max(1, (overs * 3 + 9) // 10)
    phases = [Phase("Powerplay", 1, min(powerplay_end, overs), 2, is_powerplay=True)]
    if powerplay_end < overs:
        phases.append(Phase("Remaining overs", powerplay_end + 1, overs, 5))

    return FormatRules(
        key="custom",
        name=f"Custom ({overs} overs)",
        short_name="Custom",
        description=f"{overs} overs per side. A bowler may bowl up to one fifth of the overs.",
        overs_per_innings=overs,
        innings_per_side=1,
        max_overs_per_bowler=(overs + 4) // 5,  # ceil(overs / 5)
        phases=tuple(phases),
        free_hit_on_no_ball=True,
        super_over_on_tie=True,
    )