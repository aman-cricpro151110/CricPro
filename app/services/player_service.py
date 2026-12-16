"""Player queries and changes. Always limited to the signed-in account."""
import csv
import io
import json
from dataclasses import dataclass
from datetime import date

from flask_login import current_user
from sqlalchemy import func, or_

from app.extensions import db
from app.models.player import (
    BATTING_HANDS,
    BOWLING_ARMS,
    BOWLING_STYLES,
    ROLES,
    Player,
)
from app.services import player_photo_service as photos
from app.services.auth_service import record_audit

PER_PAGE = 20
MAX_BULK = 500
ROLE_KEYS = tuple(key for key, _ in ROLES)
HAND_KEYS = tuple(key for key, _ in BATTING_HANDS)
ARM_KEYS = tuple(key for key, _ in BOWLING_ARMS)
STYLE_KEYS = tuple(key for key, _ in BOWLING_STYLES)
BOWLING_ROLES = ("bowler", "all_rounder")
STATUSES = (("active", "Active"), ("archived", "Archived"), ("all", "All"))
STATUS_KEYS = tuple(key for key, _ in STATUSES)

SORTS = {
    "name": ("Name (A to Z)", (func.lower(Player.full_name), Player.id)),
    "name_desc": ("Name (Z to A)", (func.lower(Player.full_name).desc(), Player.id)),
    "newest": ("Newest first", (Player.created_at.desc(), Player.id.desc())),
    "oldest": ("Oldest first", (Player.created_at.asc(), Player.id.asc())),
    "role": ("Role", (Player.role, func.lower(Player.full_name), Player.id)),
    "jersey": (
        "Jersey number",
        (
            Player.jersey_number.is_(None),
            Player.jersey_number,
            func.lower(Player.full_name),
            Player.id,
        ),
    ),
}


# ------------------------------------------------------------------ list


@dataclass(frozen=True)
class PlayerFilters:
    q: str = ""
    role: str = ""
    status: str = "active"
    sort: str = "name"
    page: int = 1

    @property
    def query_args(self) -> dict[str, str]:
        """Only the non-default values, for building clean URLs."""
        args: dict[str, str] = {}
        if self.q:
            args["q"] = self.q
        if self.role:
            args["role"] = self.role
        if self.status != "active":
            args["status"] = self.status
        if self.sort != "name":
            args["sort"] = self.sort
        return args

    @property
    def is_filtered(self) -> bool:
        return bool(self.q or self.role or self.status != "active")


def parse_filters(args) -> PlayerFilters:
    """Read filters from the query string. Anything invalid falls back to a safe default."""
    role = args.get("role", "")
    status = args.get("status", "active")
    sort = args.get("sort", "name")
    try:
        page = max(1, int(args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    return PlayerFilters(
        q=" ".join(args.get("q", "").split())[:100],
        role=role if role in ROLE_KEYS else "",
        status=status if status in STATUS_KEYS else "active",
        sort=sort if sort in SORTS else "name",
        page=page,
    )


def sort_options() -> list[tuple[str, str]]:
    return [(key, label) for key, (label, _) in SORTS.items()]


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _base(filters: PlayerFilters):
    """Status and search filters (not role), limited to the signed-in account."""
    stmt = Player.scoped()
    if filters.status == "active":
        stmt = stmt.where(Player.is_archived.is_(False))
    elif filters.status == "archived":
        stmt = stmt.where(Player.is_archived.is_(True))
    if filters.q:
        pattern = f"%{_escape_like(filters.q)}%"
        clauses = [
            Player.full_name.ilike(pattern, escape="\\"),
            Player.nickname.ilike(pattern, escape="\\"),
        ]
        if filters.q.isascii() and filters.q.isdigit() and len(filters.q) <= 3:
            clauses.append(Player.jersey_number == int(filters.q))
        stmt = stmt.where(or_(*clauses))
    return stmt

def list_players(filters: PlayerFilters):
    stmt = _base(filters)
    if filters.role:
        stmt = stmt.where(Player.role == filters.role)
    stmt = stmt.order_by(*SORTS[filters.sort][1])
    page = db.paginate(stmt, page=filters.page, per_page=PER_PAGE, error_out=False)
    if page.pages and filters.page > page.pages:  # page number too high: show the last page
        page = db.paginate(stmt, page=page.pages, per_page=PER_PAGE, error_out=False)
    return page


def role_counts(filters: PlayerFilters) -> dict[str, int]:
    """Players per role under the current search and status filters."""
    subquery = _base(filters).subquery()
    rows = db.session.execute(
        db.select(subquery.c.role, func.count()).group_by(subquery.c.role)
    ).all()
    counts = dict.fromkeys(ROLE_KEYS, 0)
    counts.update({role: count for role, count in rows})
    return counts


# ------------------------------------------------------------------ form


def form_defaults() -> dict[str, str]:
    return {
        "full_name": "",
        "nickname": "",
        "jersey_number": "",
        "date_of_birth": "",
        "role": "batter",
        "batting_hand": "right",
        "bowling_arm": "none",
        "bowling_style": "none",
        "notes": "",
    }


def form_from_player(player: Player) -> dict[str, str]:
    return {
        "full_name": player.full_name,
        "nickname": player.nickname or "",
        "date_of_birth": player.date_of_birth.isoformat() if player.date_of_birth else "",
        "role": player.role,
        "batting_hand": player.batting_hand,
        "bowling_arm": player.bowling_arm,
        "bowling_style": player.bowling_style,
        "notes": player.notes or "",
    }


def clean_player_form(form) -> tuple[dict, dict[str, str], dict[str, str]]:
    """Validate a submitted form. Returns (values for the model, echo for the form, errors)."""
    echo = {
        "full_name": " ".join(form.get("full_name", "").split()),
        "nickname": " ".join(form.get("nickname", "").split()),
        "jersey_number": form.get("jersey_number", "").strip(),
        "date_of_birth": form.get("date_of_birth", "").strip(),
        "role": form.get("role", ""),
        "batting_hand": form.get("batting_hand", "right"),
        "bowling_arm": form.get("bowling_arm") or "none",
        "bowling_style": form.get("bowling_style") or "none",
        "notes": form.get("notes", "").strip(),
    }
    errors: dict[str, str] = {}

    if not 2 <= len(echo["full_name"]) <= 100:
        errors["full_name"] = "Enter the player's name (2 to 100 characters)."
    if len(echo["nickname"]) > 50:
        errors["nickname"] = "Keep the nickname under 50 characters."
    if len(echo["notes"]) > 1000:
        errors["notes"] = "Keep notes under 1000 characters."

    jersey = None
    if echo["jersey_number"]:
        raw = echo["jersey_number"]
        if raw.isascii() and raw.isdigit() and len(raw) <= 3:
            jersey = int(raw)
        else:
            errors["jersey_number"] = "Enter a number from 0 to 999."

    dob = None
    if echo["date_of_birth"]:
        try:
            dob = date.fromisoformat(echo["date_of_birth"])
        except ValueError:
            errors["date_of_birth"] = "Enter a valid date."
        else:
            if dob > date.today() or dob.year < 1900:
                errors["date_of_birth"] = "Enter a realistic date of birth."

    if echo["role"] not in ROLE_KEYS:
        errors["role"] = "Choose a role."
    if echo["batting_hand"] not in HAND_KEYS:
        errors["batting_hand"] = "Choose a batting hand."
    if echo["bowling_arm"] not in ARM_KEYS:
        errors["bowling_arm"] = "Choose a bowling arm."
    if echo["bowling_style"] not in STYLE_KEYS:
        errors["bowling_style"] = "Choose a bowling style."

    if "bowling_arm" not in errors and "bowling_style" not in errors:
        if echo["bowling_arm"] == "none":
            echo["bowling_style"] = "none"  # no arm means no style
            if echo["role"] in BOWLING_ROLES:
                errors["bowling_arm"] = "Bowlers and all-rounders need a bowling arm and style."
        elif echo["bowling_style"] == "none":
            errors["bowling_style"] = "Choose a bowling style."

    values = {
        "full_name": echo["full_name"],
        "nickname": echo["nickname"] or None,
        "jersey_number": jersey,
        "date_of_birth": dob,
        "role": echo["role"],
        "batting_hand": echo["batting_hand"],
        "bowling_arm": echo["bowling_arm"],
        "bowling_style": echo["bowling_style"],
        "notes": echo["notes"] or None,
    }
    return values, echo, errors


# --------------------------------------------------------------- changes


def is_player_used(player: Player) -> bool:
    """True once the player appears in a match. Phase 3 fills this in."""
    return False


def create_player(values: dict, ip_address: str | None = None) -> Player:
    player = Player(owner_id=current_user.id, **values)
    db.session.add(player)
    db.session.flush()
    record_audit(
        "player_created",
        user_id=current_user.id,
        entity_type="player",
        entity_id=player.id,
        ip_address=ip_address,
        commit=False,
    )
    db.session.commit()
    return player


def update_player(player: Player, values: dict, ip_address: str | None = None) -> Player:
    for key, value in values.items():
        setattr(player, key, value)
    record_audit(
        "player_updated",
        user_id=current_user.id,
        entity_type="player",
        entity_id=player.id,
        ip_address=ip_address,
        commit=False,
    )
    db.session.commit()
    return player


def _owned(ids: list[int]) -> list[Player]:
    """Only the players in `ids` that belong to the signed-in account."""
    if not ids:
        return []
    return list(db.session.scalars(Player.scoped().where(Player.id.in_(ids[:MAX_BULK]))))


def set_archived(ids: list[int], archived: bool, ip_address: str | None = None) -> int:
    players = [p for p in _owned(ids) if p.is_archived != archived]
    for player in players:
        player.is_archived = archived
        record_audit(
            "player_archived" if archived else "player_restored",
            user_id=current_user.id,
            entity_type="player",
            entity_id=player.id,
            ip_address=ip_address,
            commit=False,
        )
    db.session.commit()
    return len(players)


def delete_players(ids: list[int], ip_address: str | None = None) -> tuple[int, int]:
    """Delete unused players. Players used in matches are archived instead.

    Returns (deleted, archived_instead).
    """
    deleted = archived = 0
    photo_files: list[str] = []
    for player in _owned(ids):
        if is_player_used(player):
            if not player.is_archived:
                player.is_archived = True
            archived += 1
            action = "player_archived"
        else:
            if player.photo_filename:
                photo_files.append(player.photo_filename)
            db.session.delete(player)
            deleted += 1
            action = "player_deleted"
        record_audit(
            action,
            user_id=current_user.id,
            entity_type="player",
            entity_id=player.id,
            details={"name": player.full_name},
            ip_address=ip_address,
            commit=False,
        )
    db.session.commit()
    for filename in photo_files:
        photos.delete_file(filename)
    return deleted, archived


def parse_ids(raw_values) -> list[int]:
    """Turn submitted checkbox values into a clean list of ints."""
    ids: list[int] = []
    for raw in list(raw_values)[:MAX_BULK]:
        raw = str(raw).strip()
        if raw.isdigit() and len(raw) <= 9:
            ids.append(int(raw))
    return ids

# ---------------------------------------------------------------- export

EXPORT_FIELDS = (
    "full_name",
    "nickname",
    "jersey_number",
    "date_of_birth",
    "role",
    "batting_hand",
    "bowling_arm",
    "bowling_style",
    "notes",
)


def selected_players(ids: list[int]) -> list[Player]:
    """The signed-in account's players among `ids`, sorted by name."""
    players = _owned(ids)
    players.sort(key=lambda p: (p.full_name.lower(), p.id))
    return players


def _export_row(player: Player) -> dict[str, str]:
    return {
        "full_name": player.full_name,
        "nickname": player.nickname or "",
        "jersey_number": "" if player.jersey_number is None else str(player.jersey_number),
        "date_of_birth": player.date_of_birth.isoformat() if player.date_of_birth else "",
        "role": player.role,
        "batting_hand": player.batting_hand,
        "bowling_arm": player.bowling_arm,
        "bowling_style": player.bowling_style,
        "notes": player.notes or "",
    }


def _csv_safe(value: str) -> str:
    """Stop spreadsheet apps from running a cell that starts like a formula."""
    if value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def export_csv(players: list[Player]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=EXPORT_FIELDS, lineterminator="\r\n")
    writer.writeheader()
    for player in players:
        row = _export_row(player)
        writer.writerow({key: _csv_safe(value) for key, value in row.items()})
    return "\ufeff" + buffer.getvalue()  # BOM so Excel reads UTF-8 names correctly


def export_json(players: list[Player]) -> str:
    return json.dumps(
        {"players": [_export_row(player) for player in players]},
        indent=2,
        ensure_ascii=False,
    )