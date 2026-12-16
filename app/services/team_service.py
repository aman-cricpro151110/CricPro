"""Team rules: colours, short names and form validation."""
import re

from sqlalchemy import func

from app.extensions import db
from app.models.team import Team

PALETTE = (
    ("green", "Green"),
    ("blue", "Blue"),
    ("red", "Red"),
    ("amber", "Amber"),
    ("purple", "Purple"),
    ("teal", "Teal"),
    ("pink", "Pink"),
    ("orange", "Orange"),
    ("navy", "Navy"),
    ("maroon", "Maroon"),
    ("lime", "Lime"),
    ("grey", "Grey"),
)
COLOR_KEYS = tuple(key for key, _ in PALETTE)
DEFAULT_COLOR = "green"
SHORT_RE = re.compile(r"^[A-Z0-9]{2,4}$")


def suggest_short_name(name: str) -> str:
    """'Mumbai Indians' -> 'MI', 'Falcons' -> 'FAL', "St. Xavier's" -> 'SX'. Pure function."""
    cleaned = re.sub(r"['\u2019]", "", name)  # "Xavier's" stays one word
    words = re.findall(r"[A-Za-z0-9]+", cleaned)
    if len(words) >= 2:
        return "".join(word[0] for word in words)[:4].upper()
    if words:
        return words[0][:3].upper()
    return ""


def name_taken(name: str, exclude_id: int | None = None) -> bool:
    """True if the signed-in account already has a team with this name (ignoring case)."""
    stmt = Team.scoped().where(func.lower(Team.name) == name.lower())
    if exclude_id is not None:
        stmt = stmt.where(Team.id != exclude_id)
    return db.session.scalar(stmt.limit(1)) is not None


def form_defaults() -> dict[str, str]:
    return {
        "name": "",
        "short_name": "",
        "color": DEFAULT_COLOR,
        "home_ground": "",
        "city": "",
        "notes": "",
    }


def form_from_team(team: Team) -> dict[str, str]:
    return {
        "name": team.name,
        "short_name": team.short_name or "",
        "color": team.color,
        "home_ground": team.home_ground or "",
        "city": team.city or "",
        "notes": team.notes or "",
    }


def clean_team_form(form, exclude_id: int | None = None) -> tuple[dict, dict, dict[str, str]]:
    """Validate a submitted team form. Returns (values for the model, echo, errors)."""
    echo = {
        "name": " ".join(form.get("name", "").split()),
        "short_name": form.get("short_name", "").strip().upper(),
        "color": form.get("color", "") or DEFAULT_COLOR,
        "home_ground": " ".join(form.get("home_ground", "").split()),
        "city": " ".join(form.get("city", "").split()),
        "notes": form.get("notes", "").strip(),
    }
    errors: dict[str, str] = {}

    if not 2 <= len(echo["name"]) <= 60:
        errors["name"] = "Enter the team name (2 to 60 characters)."
    elif name_taken(echo["name"], exclude_id):
        errors["name"] = "You already have a team with this name."

    short = echo["short_name"]
    if short:
        if not SHORT_RE.match(short):
            errors["short_name"] = "Use 2 to 4 letters or numbers."
    elif "name" not in errors:
        suggestion = suggest_short_name(echo["name"])
        short = suggestion if len(suggestion) >= 2 else ""

    if echo["color"] not in COLOR_KEYS:
        errors["color"] = "Choose one of the colours."
    if len(echo["home_ground"]) > 80:
        errors["home_ground"] = "Keep the ground name under 80 characters."
    if len(echo["city"]) > 60:
        errors["city"] = "Keep the city under 60 characters."
    if len(echo["notes"]) > 1000:
        errors["notes"] = "Keep notes under 1000 characters."

    values = {
        "name": echo["name"],
        "short_name": short or None,
        "color": echo["color"],
        "home_ground": echo["home_ground"] or None,
        "city": echo["city"] or None,
        "notes": echo["notes"] or None,
    }
    return values, echo, errors