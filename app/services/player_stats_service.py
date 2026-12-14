"""Career statistics per player and format: load, validate and save."""
from flask_login import current_user

from app.extensions import db
from app.models.player import Player
from app.models.player_stats import ALL_COUNTERS, PlayerStatsBaseline
from app.services.auth_service import record_audit

MAX_DIGITS = 7
BRACKETS = (
    "bat_30s", "bat_40s", "bat_50s", "bat_60s", "bat_70s", "bat_80s", "bat_90s",
    "bat_100s", "bat_200s", "bat_300s", "bat_400s",
)  # fmt: skip
HAULS = ("bowl_3w", "bowl_4w", "bowl_5w", "bowl_6w", "bowl_7w")

# (section title, ((counter, label), ...)). Every counter appears exactly once.
EDIT_SECTIONS = (
    ("General", (("matches", "Matches played"),)),
    (
        "Batting",
        (
            ("bat_innings", "Innings"),
            ("bat_not_outs", "Not outs"),
            ("bat_runs", "Runs"),
            ("bat_balls", "Balls faced"),
            ("bat_highest", "Highest score"),
            ("bat_fours", "Fours"),
            ("bat_sixes", "Sixes"),
            ("bat_ducks", "Ducks"),
        ),
    ),
    (
        "Scores by bracket",
        (
            ("bat_30s", "30-39"),
            ("bat_40s", "40-49"),
            ("bat_50s", "50-59"),
            ("bat_60s", "60-69"),
            ("bat_70s", "70-79"),
            ("bat_80s", "80-89"),
            ("bat_90s", "90-99"),
            ("bat_100s", "100-199"),
            ("bat_200s", "200-299"),
            ("bat_300s", "300-399"),
            ("bat_400s", "400+"),
        ),
    ),
    (
        "Bowling",
        (
            ("bowl_innings", "Innings bowled"),
            ("bowl_balls", "Balls bowled"),
            ("bowl_runs", "Runs conceded"),
            ("bowl_maidens", "Maidens"),
            ("bowl_wickets", "Wickets"),
            ("bowl_best_wkts", "Best innings: wickets"),
            ("bowl_best_runs", "Best innings: runs"),
            ("bowl_best_match_wkts", "Best match: wickets"),
            ("bowl_best_match_runs", "Best match: runs"),
            ("bowl_wides", "Wides"),
            ("bowl_no_balls", "No-balls"),
            ("bowl_dots", "Dot balls"),
            ("bowl_hat_tricks", "Hat-tricks"),
        ),
    ),
    (
        "Wicket hauls (innings)",
        (
            ("bowl_3w", "3 wickets"),
            ("bowl_4w", "4 wickets"),
            ("bowl_5w", "5 wickets"),
            ("bowl_6w", "6 wickets"),
            ("bowl_7w", "7+ wickets"),
            ("bowl_10w", "10+ in a match"),
        ),
    ),
    (
        "Fielding",
        (
            ("field_innings", "Innings fielded"),
            ("field_catches", "Catches (fielder)"),
            ("field_keeper_catches", "Catches (keeper)"),
            ("field_stumpings", "Stumpings"),
            ("field_run_outs", "Run-outs (direct)"),
            ("field_run_out_assists", "Run-out assists"),
            ("field_drops", "Dropped catches"),
            ("field_best_innings", "Most dismissals in an innings"),
        ),
    ),
)


def counters_by_format(player: Player) -> dict[str, dict]:
    """{'t20': {counter: value, ...}, ...} for the formats that have saved stats."""
    result = {}
    for row in player.stats:
        data = {name: getattr(row, name) for name in ALL_COUNTERS}
        data["bat_highest_not_out"] = row.bat_highest_not_out
        result[row.format_key] = data
    return result


def _row(player: Player, format_key: str) -> PlayerStatsBaseline | None:
    return db.session.scalar(
        PlayerStatsBaseline.scoped().where(
            PlayerStatsBaseline.player_id == player.id,
            PlayerStatsBaseline.format_key == format_key,
        )
    )


def form_for(player: Player, format_key: str) -> dict:
    """Values for the edit form. Zeros are left blank so typing is quick."""
    row = _row(player, format_key)
    form: dict = {}
    for name in ALL_COUNTERS:
        value = getattr(row, name) if row else 0
        form[name] = str(value) if value else ""
    form["bat_highest_not_out"] = bool(row and row.bat_highest_not_out)
    return form


def _cross_checks(v: dict[str, int], errors: dict[str, str]) -> None:
    if v["bat_not_outs"] > v["bat_innings"]:
        errors["bat_not_outs"] = "Cannot be more than innings."
    if v["bat_highest"] > v["bat_runs"]:
        errors["bat_highest"] = "Cannot be more than total runs."
    if v["bat_fours"] * 4 + v["bat_sixes"] * 6 > v["bat_runs"]:
        errors["bat_fours"] = "Boundary runs are more than total runs."
    if v["bat_ducks"] + sum(v[key] for key in BRACKETS) > v["bat_innings"]:
        errors["bat_ducks"] = "Ducks and score brackets add up to more than innings."
    if v["bowl_best_wkts"] > v["bowl_wickets"]:
        errors["bowl_best_wkts"] = "Cannot be more than total wickets."
    if v["bowl_best_match_wkts"] > v["bowl_wickets"]:
        errors["bowl_best_match_wkts"] = "Cannot be more than total wickets."
    if v["bowl_maidens"] * 6 > v["bowl_balls"]:
        errors["bowl_maidens"] = "Maidens need at least six balls each."
    if sum(v[key] for key in HAULS) > v["bowl_innings"]:
        errors["bowl_3w"] = "Hauls add up to more than innings bowled."


def clean_stats_form(form) -> tuple[dict, dict, dict[str, str]]:
    """Validate the stats form. Returns (values for the model, echo for the form, errors)."""
    echo: dict = {name: form.get(name, "").strip() for name in ALL_COUNTERS}
    echo["bat_highest_not_out"] = form.get("bat_highest_not_out") == "on"
    errors: dict[str, str] = {}
    values: dict = {}

    for name in ALL_COUNTERS:
        raw = echo[name]
        if raw == "":
            values[name] = 0
        elif raw.isascii() and raw.isdigit() and len(raw) <= MAX_DIGITS:
            values[name] = int(raw)
        else:
            errors[name] = "Enter a whole number, 0 or more."

    if not errors:
        _cross_checks(values, errors)
    values["bat_highest_not_out"] = echo["bat_highest_not_out"]
    return values, echo, errors


def save_stats(player: Player, format_key: str, values: dict, ip_address=None) -> None:
    row = _row(player, format_key)
    if row is None:
        row = PlayerStatsBaseline(
            owner_id=current_user.id, player_id=player.id, format_key=format_key
        )
        db.session.add(row)
    for key, value in values.items():
        setattr(row, key, value)
    record_audit(
        "player_stats_saved",
        user_id=current_user.id,
        entity_type="player",
        entity_id=player.id,
        details={"format": format_key},
        ip_address=ip_address,
        commit=False,
    )
    db.session.commit()


def clear_stats(player: Player, format_key: str, ip_address=None) -> bool:
    row = _row(player, format_key)
    if row is None:
        return False
    db.session.delete(row)
    record_audit(
        "player_stats_cleared",
        user_id=current_user.id,
        entity_type="player",
        entity_id=player.id,
        details={"format": format_key},
        ip_address=ip_address,
        commit=False,
    )
    db.session.commit()
    return True