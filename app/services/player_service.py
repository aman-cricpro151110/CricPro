"""Player queries: search, filter, sort and paginate. Always limited to the signed-in account."""
from dataclasses import dataclass

from sqlalchemy import func, or_

from app.extensions import db
from app.models.player import ROLES, Player

PER_PAGE = 20
ROLE_KEYS = tuple(key for key, _ in ROLES)
STATUSES = (("active", "Active"), ("archived", "Archived"), ("all", "All"))
STATUS_KEYS = tuple(key for key, _ in STATUSES)

SORTS = {
    "name": ("Name (A to Z)", (func.lower(Player.full_name), Player.id)),
    "name_desc": ("Name (Z to A)", (func.lower(Player.full_name).desc(), Player.id)),
    "newest": ("Newest first", (Player.created_at.desc(), Player.id.desc())),
    "oldest": ("Oldest first", (Player.created_at.asc(), Player.id.asc())),
    "role": ("Role", (Player.role, func.lower(Player.full_name), Player.id)),
}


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
        stmt = stmt.where(
            or_(
                Player.full_name.ilike(pattern, escape="\\"),
                Player.nickname.ilike(pattern, escape="\\"),
            )
        )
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