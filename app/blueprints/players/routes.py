"""Players: list with search, filters, sorting and pagination."""
from flask import Blueprint, render_template, request, url_for
from flask_login import login_required

from app.models.player import ROLES
from app.services import player_service as svc

bp = Blueprint("players", __name__)


def _chips(filters: svc.PlayerFilters, counts: dict[str, int]) -> list[dict]:
    """The role filter chips (All plus one per role), each with a ready-made URL."""

    def url(role: str) -> str:
        args = {k: v for k, v in filters.query_args.items() if k != "role"}
        if role:
            args["role"] = role
        return url_for("players.index", **args)

    chips = [
        {
            "label": "All",
            "count": sum(counts.values()),
            "url": url(""),
            "active": not filters.role,
        }
    ]
    for key, label in ROLES:
        chips.append(
            {
                "label": label,
                "count": counts[key],
                "url": url(key),
                "active": filters.role == key,
            }
        )
    return chips


@bp.get("/players")
@login_required
def index():
    filters = svc.parse_filters(request.args)
    page = svc.list_players(filters)
    counts = svc.role_counts(filters)
    return render_template(
        "players/list.html",
        filters=filters,
        page=page,
        chips=_chips(filters, counts),
        sorts=svc.sort_options(),
        statuses=svc.STATUSES,
    )