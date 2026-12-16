"""The recent-innings log. Always limited to the signed-in account."""
from datetime import date

from flask import abort
from flask_login import current_user
from sqlalchemy import func

from app.extensions import db
from app.models.player import Player
from app.models.player_innings import PlayerInnings
from app.rules import FORMAT_KEYS
from app.services.auth_service import record_audit

TABLE_ROWS = 20
MAX_PER_PLAYER = 500
ORDER = (PlayerInnings.played_on.desc(), PlayerInnings.id.desc())


def form_defaults() -> dict:
    return {
        "played_on": date.today().isoformat(),
        "format_key": "t20",
        "opponent": "",
        "runs": "",
        "balls": "",
        "fours": "",
        "sixes": "",
        "not_out": False,
    }


def form_from(item: PlayerInnings) -> dict:
    return {
        "played_on": item.played_on.isoformat(),
        "format_key": item.format_key,
        "opponent": item.opponent or "",
        "runs": str(item.runs),
        "balls": str(item.balls),
        "fours": str(item.fours) if item.fours else "",
        "sixes": str(item.sixes) if item.sixes else "",
        "not_out": item.not_out,
    }


def _whole(raw: str, errors: dict, key: str, required: str | None = None) -> int:
    if raw == "":
        if required:
            errors[key] = required
        return 0
    if raw.isascii() and raw.isdigit() and len(raw) <= 3:
        return int(raw)
    errors[key] = "Enter a whole number from 0 to 999."
    return 0


def clean_innings_form(form) -> tuple[dict, dict, dict[str, str]]:
    """Validate the form. Returns (values for the model, echo for the form, errors)."""
    echo = {
        "played_on": form.get("played_on", "").strip(),
        "format_key": form.get("format_key", ""),
        "opponent": " ".join(form.get("opponent", "").split()),
        "runs": form.get("runs", "").strip(),
        "balls": form.get("balls", "").strip(),
        "fours": form.get("fours", "").strip(),
        "sixes": form.get("sixes", "").strip(),
        "not_out": form.get("not_out") == "on",
    }
    errors: dict[str, str] = {}

    played_on = None
    if not echo["played_on"]:
        errors["played_on"] = "Enter the match date."
    else:
        try:
            played_on = date.fromisoformat(echo["played_on"])
        except ValueError:
            errors["played_on"] = "Enter a valid date."
        else:
            if played_on > date.today():
                errors["played_on"] = "That date is in the future."
            elif played_on.year < 1900:
                errors["played_on"] = "Enter a realistic date."

    if echo["format_key"] not in FORMAT_KEYS:
        errors["format_key"] = "Choose a format."
    if len(echo["opponent"]) > 80:
        errors["opponent"] = "Keep the opponent name under 80 characters."

    runs = _whole(echo["runs"], errors, "runs", "Enter the runs scored (0 for a duck).")
    balls = _whole(echo["balls"], errors, "balls", "Enter the balls faced.")
    fours = _whole(echo["fours"], errors, "fours")
    sixes = _whole(echo["sixes"], errors, "sixes")

    if "runs" not in errors and "balls" not in errors and runs > 0 and balls == 0:
        errors["balls"] = "Enter the balls faced."
    if not {"runs", "balls", "fours", "sixes"} & errors.keys():
        if fours * 4 + sixes * 6 > runs:
            errors["fours"] = "Boundary runs are more than the runs scored."
        elif fours + sixes > balls:
            errors["fours"] = "Fours and sixes are more than the balls faced."

    values = {
        "played_on": played_on,
        "format_key": echo["format_key"],
        "opponent": echo["opponent"] or None,
        "runs": runs,
        "balls": balls,
        "fours": fours,
        "sixes": sixes,
        "not_out": echo["not_out"],
    }
    return values, echo, errors


def get_innings(player: Player, innings_id: int) -> PlayerInnings:
    """An innings that belongs to this player and the signed-in account, or 404."""
    item = PlayerInnings.get_owned_or_404(innings_id)
    if item.player_id != player.id:
        abort(404)
    return item


def count(player: Player) -> int:
    return db.session.scalar(
        db.select(func.count(PlayerInnings.id)).where(
            PlayerInnings.owner_id == current_user.id, PlayerInnings.player_id == player.id
        )
    ) or 0


def recent(player: Player, limit: int = TABLE_ROWS) -> list[PlayerInnings]:
    stmt = (
        PlayerInnings.scoped()
        .where(PlayerInnings.player_id == player.id)
        .order_by(*ORDER)
        .limit(limit)
    )
    return list(db.session.scalars(stmt))


def as_rows(items: list[PlayerInnings]) -> list[dict]:
    return [
        {"played_on": i.played_on, "runs": i.runs, "balls": i.balls, "not_out": i.not_out}
        for i in items
    ]


def _audit(action: str, player: Player, item_id: int | None, ip_address) -> None:
    record_audit(
        action,
        user_id=current_user.id,
        entity_type="player",
        entity_id=player.id,
        details={"innings_id": item_id},
        ip_address=ip_address,
        commit=False,
    )


def add_innings(player: Player, values: dict, ip_address: str | None = None) -> PlayerInnings:
    item = PlayerInnings(owner_id=current_user.id, player_id=player.id, **values)
    db.session.add(item)
    db.session.flush()
    _audit("innings_added", player, item.id, ip_address)
    db.session.commit()
    return item


def update_innings(
    player: Player, item: PlayerInnings, values: dict, ip_address: str | None = None
) -> None:
    for key, value in values.items():
        setattr(item, key, value)
    _audit("innings_updated", player, item.id, ip_address)
    db.session.commit()


def delete_innings(player: Player, item: PlayerInnings, ip_address: str | None = None) -> None:
    item_id = item.id
    db.session.delete(item)
    _audit("innings_deleted", player, item_id, ip_address)
    db.session.commit()