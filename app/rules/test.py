"""Test match rules."""
from app.rules.base import FormatRules

TEST = FormatRules(
    key="test",
    name="Test",
    short_name="Test",
    description="Two innings per side over up to 5 days. No over limit.",
    overs_per_innings=None,
    innings_per_side=2,
    days=5,
    free_hit_on_no_ball=False,
    reviews_per_innings=3,
    follow_on_lead=200,
    declaration_allowed=True,
    min_overs_per_day=90,
)