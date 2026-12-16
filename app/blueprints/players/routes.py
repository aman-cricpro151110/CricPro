"""Players: list, add, edit, profile, stats, archive, delete, bulk actions and export."""
from datetime import date

from flask import (
    Blueprint,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required

from app.models.player import (
    BATTING_HANDS,
    BOWLING_ARMS,
    BOWLING_STYLES,
    ROLE_LABELS,
    ROLES,
    Player,
)
from app.rules import FORMAT_KEYS, FORMAT_LABELS, format_choices
from app.services import form_chart, player_charts, stats_export, stats_tables
from app.services import innings_service as innings_svc
from app.services import player_import_service as import_svc
from app.services import player_photo_service as photo_svc
from app.services import player_service as svc
from app.services import player_stats_service as stats_svc
from app.services.auth_service import record_audit
from app.utils.security import is_safe_redirect_url

bp = Blueprint("players", __name__)


def _plural(count: int) -> str:
    return f"{count} player" + ("" if count == 1 else "s")


def _back(default: str) -> str:
    target = request.form.get("next")
    return target if is_safe_redirect_url(target) else default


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


def _render_form(player, form, errors, status=200):
    page = render_template(
        "players/form.html",
        player=player,
        form=form,
        errors=errors,
        roles=ROLES,
        hands=BATTING_HANDS,
        arms=BOWLING_ARMS,
        styles=[style for style in BOWLING_STYLES if style[0] != "none"],
        today=date.today().isoformat(),
    )
    return page, status


# ------------------------------------------------------------------ list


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


# ------------------------------------------------------------- add / edit


@bp.route("/players/new", methods=["GET", "POST"])
@login_required
def new():
    if request.method == "POST":
        values, echo, errors = svc.clean_player_form(request.form)
        if errors:
            return _render_form(None, echo, errors, 400)
        player = svc.create_player(values, ip_address=request.remote_addr)
        flash(f"{player.full_name} was added.", "success")
        if request.form.get("again"):
            return redirect(url_for("players.new"))
        return redirect(url_for("players.profile", player_id=player.id))
    return _render_form(None, svc.form_defaults(), {})


@bp.route("/players/<int:player_id>/edit", methods=["GET", "POST"])
@login_required
def edit(player_id: int):
    player = Player.get_owned_or_404(player_id)
    if request.method == "POST":
        values, echo, errors = svc.clean_player_form(request.form)
        if errors:
            return _render_form(player, echo, errors, 400)
        svc.update_player(player, values, ip_address=request.remote_addr)
        flash("Changes saved.", "success")
        return redirect(url_for("players.profile", player_id=player.id))
    return _render_form(player, svc.form_from_player(player), {})


# --------------------------------------------------------------- profile


@bp.get("/players/<int:player_id>")
@login_required
def profile(player_id: int):
    player = Player.get_owned_or_404(player_id)
    by_format = stats_svc.counters_by_format(player)
    recent = innings_svc.recent(player, innings_svc.TABLE_ROWS)
    return render_template(
        "players/profile.html",
        player=player,
        tables=stats_tables.build_player_tables(by_format),
        headline=stats_tables.headline_stats(by_format),
        has_stats=stats_tables.any_data(by_format),
        charts=player_charts.build_charts(by_format),
        recent=recent,
        innings_total=innings_svc.count(player),
        form_data=form_chart.build_form(innings_svc.as_rows(recent[: form_chart.COUNT])),
    )


# ------------------------------------------------- archive / delete (POST)


@bp.post("/players/<int:player_id>/archive")
@login_required
def archive(player_id: int):
    player = Player.get_owned_or_404(player_id)
    svc.set_archived([player.id], True, ip_address=request.remote_addr)
    flash(f"{player.full_name} was archived.", "info")
    return redirect(url_for("players.profile", player_id=player.id))


@bp.post("/players/<int:player_id>/restore")
@login_required
def restore(player_id: int):
    player = Player.get_owned_or_404(player_id)
    svc.set_archived([player.id], False, ip_address=request.remote_addr)
    flash(f"{player.full_name} was restored.", "success")
    return redirect(url_for("players.profile", player_id=player.id))


@bp.post("/players/<int:player_id>/delete")
@login_required
def delete(player_id: int):
    player = Player.get_owned_or_404(player_id)
    name = player.full_name
    deleted, archived = svc.delete_players([player.id], ip_address=request.remote_addr)
    if archived:
        flash(f"{name} is used in matches, so the player was archived instead.", "info")
    else:
        flash(f"{name} was deleted.", "success")
    return redirect(url_for("players.index"))


@bp.post("/players/bulk")
@login_required
def bulk():
    ids = svc.parse_ids(request.form.getlist("ids"))
    action = request.form.get("action", "")
    destination = _back(url_for("players.index"))

    if not ids:
        flash("Select at least one player first.", "error")
        return redirect(destination)

    ip = request.remote_addr
    if action == "archive":
        count = svc.set_archived(ids, True, ip_address=ip)
        flash(f"Archived {_plural(count)}.", "info")
    elif action == "restore":
        count = svc.set_archived(ids, False, ip_address=ip)
        flash(f"Restored {_plural(count)}.", "success")
    elif action == "delete":
        deleted, archived = svc.delete_players(ids, ip_address=ip)
        message = f"Deleted {_plural(deleted)}."
        if archived:
            verb = "was" if archived == 1 else "were"
            message += f" {_plural(archived)} used in matches {verb} archived."
        flash(message, "success")
    else:
        flash("That action is not available.", "error")
    return redirect(destination)

@bp.post("/players/export")
@login_required
def export():
    """Download the selected players as CSV or JSON."""
    ids = svc.parse_ids(request.form.getlist("ids"))
    players = svc.selected_players(ids)
    if not players:
        flash("Select at least one player first.", "error")
        return redirect(_back(url_for("players.index")))

    fmt = "json" if request.form.get("format") == "json" else "csv"
    if fmt == "json":
        body, mimetype = svc.export_json(players), "application/json"
    else:
        body, mimetype = svc.export_csv(players), "text/csv"

    record_audit(
        "players_exported",
        user_id=current_user.id,
        details={"count": len(players), "format": fmt},
        ip_address=request.remote_addr,
    )
    filename = f"cricpro-players-{date.today().isoformat()}.{fmt}"
    return Response(
        body,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

# ----------------------------------------------------------------- stats


def _format_or_404() -> str:
    key = request.args.get("format", "t20")
    if key not in FORMAT_KEYS:
        abort(404)
    return key


def _render_stats_form(player, fmt, form, errors, status=200):
    page = render_template(
        "players/stats_form.html",
        player=player,
        fmt=fmt,
        fmt_label=FORMAT_LABELS[fmt],
        formats=[(key, FORMAT_LABELS[key]) for key in FORMAT_KEYS],
        sections=stats_svc.EDIT_SECTIONS,
        form=form,
        errors=errors,
    )
    return page, status


@bp.route("/players/<int:player_id>/stats", methods=["GET", "POST"])
@login_required
def edit_stats(player_id: int):
    player = Player.get_owned_or_404(player_id)
    fmt = _format_or_404()
    if request.method == "POST":
        values, echo, errors = stats_svc.clean_stats_form(request.form)
        if errors:
            return _render_stats_form(player, fmt, echo, errors, 400)
        stats_svc.save_stats(player, fmt, values, ip_address=request.remote_addr)
        flash(f"{FORMAT_LABELS[fmt]} stats saved.", "success")
        return redirect(url_for("players.profile", player_id=player.id, _anchor="stats"))
    return _render_stats_form(player, fmt, stats_svc.form_for(player, fmt), {})


@bp.post("/players/<int:player_id>/stats/clear")
@login_required
def clear_stats(player_id: int):
    player = Player.get_owned_or_404(player_id)
    fmt = _format_or_404()
    stats_svc.clear_stats(player, fmt, ip_address=request.remote_addr)
    flash(f"{FORMAT_LABELS[fmt]} stats were cleared.", "info")
    return redirect(url_for("players.profile", player_id=player.id, _anchor="stats"))

@bp.get("/players/<int:player_id>/stats/download")
@login_required
def download_stats(player_id: int):
    """Download one stats table (batting, bowling or fielding) or all three."""
    player = Player.get_owned_or_404(player_id)
    which = request.args.get("table", "all")
    fmt = "json" if request.args.get("format") == "json" else "csv"

    tables = stats_tables.build_player_tables(stats_svc.counters_by_format(player))
    if which != "all":
        tables = tuple(table for table in tables if table.key == which)
        if not tables:
            abort(404)

    if fmt == "json":
        body = stats_export.tables_to_json(player.full_name, tables)
        mimetype = "application/json"
    else:
        body = stats_export.tables_to_csv(tables)
        mimetype = "text/csv"

    record_audit(
        "player_stats_downloaded",
        user_id=current_user.id,
        entity_type="player",
        entity_id=player.id,
        details={"table": which, "format": fmt},
        ip_address=request.remote_addr,
    )
    filename = f"cricpro-{stats_export.safe_slug(player.full_name)}-{which}-stats.{fmt}"
    return Response(
        body,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

# ----------------------------------------------------------- import / export


@bp.route("/players/import", methods=["GET", "POST"])
@login_required
def import_players():
    if request.method == "POST":
        try:
            rows, ignored, filename = import_svc.read_upload(request.files.get("file"))
        except import_svc.ImportFileError as exc:
            flash(str(exc), "error")
            return redirect(url_for("players.import_players"))
        token = import_svc.stage(rows, filename, ignored)
        return redirect(url_for("players.import_preview", token=token))
    return render_template("players/import.html")


@bp.get("/players/import/template")
@login_required
def import_template():
    fmt = "json" if request.args.get("format") == "json" else "csv"
    body, mimetype = import_svc.template_file(fmt)
    return Response(
        body,
        mimetype=mimetype,
        headers={
            "Content-Disposition": f'attachment; filename="cricpro-players-template.{fmt}"'
        },
    )


@bp.get("/players/import/<token>")
@login_required
def import_preview(token: str):
    staged = import_svc.load(token)
    if staged is None:
        abort(404)
    rows = staged["rows"]
    import_svc.annotate(rows)
    return render_template(
        "players/import_preview.html",
        token=token,
        staged=staged,
        rows=rows,
        summary=import_svc.summarise(rows),
        role_labels=ROLE_LABELS,
    )


@bp.post("/players/import/<token>/confirm")
@login_required
def import_confirm(token: str):
    staged = import_svc.load(token)
    if staged is None:
        abort(404)
    mode = "update" if request.form.get("duplicates") == "update" else "skip"
    result = import_svc.apply_import(staged["rows"], mode, ip_address=request.remote_addr)
    import_svc.discard(token)

    parts = []
    if result["created"]:
        parts.append(f"{result['created']} added")
    if result["updated"]:
        parts.append(f"{result['updated']} updated")
    if result["skipped"]:
        parts.append(f"{result['skipped']} already existed and were skipped")
    if result["invalid"]:
        parts.append(f"{result['invalid']} had problems and were skipped")
    flash("Import finished: " + (", ".join(parts) or "nothing to import") + ".", "success")
    return redirect(url_for("players.index"))


@bp.post("/players/import/<token>/cancel")
@login_required
def import_cancel(token: str):
    if import_svc.load(token) is not None:
        import_svc.discard(token)
    flash("Import cancelled. Nothing was saved.", "info")
    return redirect(url_for("players.import_players"))


@bp.get("/players/export/all")
@login_required
def export_all():
    """Every player with all their stats, in the same format the importer reads."""
    fmt = "json" if request.args.get("format") == "json" else "csv"
    body, mimetype = import_svc.export_all(fmt)
    record_audit(
        "players_exported_all",
        user_id=current_user.id,
        details={"format": fmt},
        ip_address=request.remote_addr,
    )
    filename = f"cricpro-all-players-{date.today().isoformat()}.{fmt}"
    return Response(
        body,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

# ----------------------------------------------------------------- photos


@bp.get("/players/<int:player_id>/photo")
@login_required
def photo(player_id: int):
    """The player's picture, only for the account that owns the player."""
    player = Player.get_owned_or_404(player_id)
    path = photo_svc.path_for(player.photo_filename)
    if path is None or not path.is_file():
        abort(404)
    response = send_file(path, mimetype="image/jpeg")
    response.headers["Cache-Control"] = "private, max-age=86400"
    return response


@bp.post("/players/<int:player_id>/photo")
@login_required
def upload_photo(player_id: int):
    player = Player.get_owned_or_404(player_id)
    try:
        photo_svc.save_photo(player, request.files.get("photo"), ip_address=request.remote_addr)
    except photo_svc.PhotoError as exc:
        flash(str(exc), "error")
    else:
        flash("Photo updated.", "success")
    return redirect(url_for("players.profile", player_id=player.id))


@bp.post("/players/<int:player_id>/photo/remove")
@login_required
def remove_photo(player_id: int):
    player = Player.get_owned_or_404(player_id)
    if photo_svc.remove_photo(player, ip_address=request.remote_addr):
        flash("Photo removed.", "info")
    return redirect(url_for("players.profile", player_id=player.id))

# ---------------------------------------------------------------- innings


def _render_innings_form(player, item, form, errors, status=200):
    page = render_template(
        "players/innings_form.html",
        player=player,
        innings=item,
        form=form,
        errors=errors,
        formats=format_choices(),
        today=date.today().isoformat(),
    )
    return page, status


def _innings_home(player):
    return redirect(url_for("players.profile", player_id=player.id, _anchor="innings"))


@bp.route("/players/<int:player_id>/innings/new", methods=["GET", "POST"])
@login_required
def add_innings(player_id: int):
    player = Player.get_owned_or_404(player_id)
    if innings_svc.count(player) >= innings_svc.MAX_PER_PLAYER:
        flash(
            f"A player can have up to {innings_svc.MAX_PER_PLAYER} innings. Delete some first.",
            "error",
        )
        return _innings_home(player)
    if request.method == "POST":
        values, echo, errors = innings_svc.clean_innings_form(request.form)
        if errors:
            return _render_innings_form(player, None, echo, errors, 400)
        innings_svc.add_innings(player, values, ip_address=request.remote_addr)
        flash("Innings added.", "success")
        if request.form.get("again"):
            return redirect(url_for("players.add_innings", player_id=player.id))
        return _innings_home(player)
    return _render_innings_form(player, None, innings_svc.form_defaults(), {})


@bp.route("/players/<int:player_id>/innings/<int:innings_id>/edit", methods=["GET", "POST"])
@login_required
def edit_innings(player_id: int, innings_id: int):
    player = Player.get_owned_or_404(player_id)
    item = innings_svc.get_innings(player, innings_id)
    if request.method == "POST":
        values, echo, errors = innings_svc.clean_innings_form(request.form)
        if errors:
            return _render_innings_form(player, item, echo, errors, 400)
        innings_svc.update_innings(player, item, values, ip_address=request.remote_addr)
        flash("Innings saved.", "success")
        return _innings_home(player)
    return _render_innings_form(player, item, innings_svc.form_from(item), {})


@bp.post("/players/<int:player_id>/innings/<int:innings_id>/delete")
@login_required
def delete_innings(player_id: int, innings_id: int):
    player = Player.get_owned_or_404(player_id)
    item = innings_svc.get_innings(player, innings_id)
    innings_svc.delete_innings(player, item, ip_address=request.remote_addr)
    flash("Innings deleted.", "info")
    return _innings_home(player)