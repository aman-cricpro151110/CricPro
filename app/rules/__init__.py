"""Cricket rules, one file per format. Use get_rules() to look one up."""
from app.rules.base import FormatRules, Phase
from app.rules.custom import MAX_CUSTOM_OVERS, MIN_CUSTOM_OVERS, custom_rules
from app.rules.odi import ODI
from app.rules.t20 import T20
from app.rules.test import TEST

FORMAT_KEYS = ("t20", "odi", "test", "custom")
FORMAT_LABELS = {"t20": "T20", "odi": "ODI", "test": "Test", "custom": "Custom"}

_FIXED = {"t20": T20, "odi": ODI, "test": TEST}


def get_rules(format_key: str, overs: int | None = None) -> FormatRules:
    """Return the rules for a format. `overs` is required for the custom format."""
    if format_key == "custom":
        if overs is None:
            raise ValueError("The custom format needs the number of overs.")
        return custom_rules(overs)
    try:
        return _FIXED[format_key]
    except KeyError:
        raise ValueError(f"Unknown format: {format_key!r}") from None


def format_choices() -> tuple[tuple[str, str], ...]:
    """(key, label) pairs for dropdowns and tabs."""
    return tuple((key, FORMAT_LABELS[key]) for key in FORMAT_KEYS)


__all__ = [
    "FORMAT_KEYS",
    "FORMAT_LABELS",
    "MAX_CUSTOM_OVERS",
    "MIN_CUSTOM_OVERS",
    "FormatRules",
    "Phase",
    "custom_rules",
    "format_choices",
    "get_rules",
]