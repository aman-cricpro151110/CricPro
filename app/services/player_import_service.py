"""Import players (and career stats) from CSV or JSON, and export everything for backup.

Flow: read_upload -> stage (a private temp file) -> preview -> apply_import.
"""
import csv
import io
import json
import re
import secrets
import time
from datetime import date, datetime
from pathlib import Path

from flask import current_app
from flask_login import current_user
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models.player import Player
from app.models.player_stats import ALL_COUNTERS, PlayerStatsBaseline
from app.rules import FORMAT_KEYS
from app.services import player_service as players
from app.services import player_stats_service as stats_svc
from app.services.auth_service import record_audit

MAX_BYTES = 1_000_000
MAX_ROWS = 500
STAGE_SECONDS = 3600
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")

PLAYER_COLUMNS = (
    "full_name", "nickname", "jersey_number", "date_of_birth", "role",
    "batting_hand", "bowling_arm", "bowling_style", "notes",
)  # fmt: skip
STAT_COLUMNS = (*ALL_COUNTERS, "bat_highest_not_out")
TEMPLATE_COLUMNS = (*PLAYER_COLUMNS, "format", *STAT_COLUMNS)
KNOWN_COLUMNS = frozenset(TEMPLATE_COLUMNS)

HEADER_ALIASES = {
    "name": "full_name", "player": "full_name", "player_name": "full_name",
    "dob": "date_of_birth", "birth_date": "date_of_birth", "birthday": "date_of_birth",
    "jersey": "jersey_number", "number": "jersey_number", "shirt_number": "jersey_number",
    "batting": "batting_hand", "bat_hand": "batting_hand",
    "bowling_hand": "bowling_arm", "arm": "bowling_arm",
    "style": "bowling_style", "stats_format": "format",
}  # fmt: skip
ROLE_ALIASES = {
    "allrounder": "all_rounder", "ar": "all_rounder", "wicket_keeper": "wicketkeeper",
    "keeper": "wicketkeeper", "wk": "wicketkeeper", "batsman": "batter", "bat": "batter",
    "bowl": "bowler",
}  # fmt: skip
HAND_ALIASES = {
    "right_hand": "right", "right_handed": "right", "rhb": "right", "r": "right",
    "left_hand": "left", "left_handed": "left", "lhb": "left", "l": "left",
}  # fmt: skip
ARM_ALIASES = {
    "right_arm": "right", "r": "right", "left_arm": "left", "l": "left",
    "does_not_bowl": "none", "no": "none",
}  # fmt: skip
STYLE_ALIASES = {
    "off_spin": "off_break", "offspin": "off_break", "off_spinner": "off_break",
    "leg_spin": "leg_break", "legspin": "leg_break", "leg_spinner": "leg_break",
    "orthodox_spin": "orthodox", "left_arm_orthodox": "orthodox", "slow_left_arm": "orthodox",
    "wrist_spin_left_arm": "chinaman", "fast_medium_pace": "fast_medium",
}  # fmt: skip
FIELD_LABELS = {
    "full_name": "Name", "nickname": "Nickname", "jersey_number": "Jersey number",
    "date_of_birth": "Date of birth", "role": "Role", "batting_hand": "Batting hand",
    "bowling_arm": "Bowling arm", "bowling_style": "Bowling style", "notes": "Notes",
}  # fmt: skip
_TRUE = {"1", "true", "yes", "y", "on", "x"}


class ImportFileError(Exception):
    """The file cannot be read at all. The message is safe to show."""


# ---------------------------------------------------------------- cleaning


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def normalise_header(value: str) -> str:
    key = _key(value)
    return HEADER_ALIASES.get(key, key)


def _text(value) -> str:
    """A trimmed string. Undoes the apostrophe our CSV export adds before = + - @."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    text = str(value).strip()
    if len(text) > 1 and text[0] == "'" and text[1] in "=+-@":
        text = text[1:]
    return text


def _choice(value: str, aliases: dict[str, str], default: str) -> str:
    key = _key(value)
    if not key:
        return default
    return aliases.get(key, key)


def _date_text(text: str) -> str:
    if not text:
        return ""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        pass
    for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            continue
    return text


# ----------------------------------------------------------------- parsing


def _record_from_flat(line: int, row: dict[str, str]) -> dict:
    fields = {name: _text(row.get(name, "")) for name in PLAYER_COLUMNS}
    counters = {name: _text(row.get(name, "")) for name in STAT_COLUMNS}
    fmt = _key(_text(row.get("format", "")))
    stat_rows, problems = [], []
    if fmt:
        stat_rows.append((fmt, counters))
    elif any(value not in ("", "0") for value in counters.values()):
        problems.append("Stats need a format value (t20, odi, test or custom).")
    return {"line": line, "fields": fields, "stat_rows": stat_rows, "problems": problems}


def parse_csv(text: str) -> tuple[list[dict], list[str]]:
    """Returns (records, ignored column names)."""
    first = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = max(",;\t", key=first.count) if first else ","
    header: list[str] | None = None
    ignored: list[str] = []
    records: list[dict] = []
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    for cells in reader:
        if not any(cell.strip() for cell in cells):
            continue
        if header is None:
            header = [normalise_header(cell) for cell in cells]
            ignored = [
                cell.strip()
                for cell, name in zip(cells, header, strict=True)
                if cell.strip() and name not in KNOWN_COLUMNS
            ]
            if "full_name" not in header:
                raise ImportFileError("The file needs a full_name (or name) column.")
            continue
        row = {name: (cells[i] if i < len(cells) else "") for i, name in enumerate(header)}
        records.append(_record_from_flat(reader.line_num, row))
    return records, ignored


def _record_from_json(index: int, item) -> dict:
    if not isinstance(item, dict):
        return {"line": index, "fields": {}, "stat_rows": [],
                "problems": ["Each entry must be an object."]}  # fmt: skip
    flat = {normalise_header(str(key)): value for key, value in item.items()}
    fields = {name: _text(flat.get(name)) for name in PLAYER_COLUMNS}
    stat_rows, problems = [], []
    stats = flat.get("stats")
    if isinstance(stats, dict):
        for fmt, counters in stats.items():
            if isinstance(counters, dict):
                cleaned = {normalise_header(str(k)): _text(v) for k, v in counters.items()}
                stat_rows.append((_key(str(fmt)), cleaned))
            else:
                problems.append(f"Stats for {fmt} must be an object of numbers.")
    elif stats is not None:
        problems.append('Stats must look like {"t20": {"bat_runs": 100}}.')
    return {"line": index, "fields": fields, "stat_rows": stat_rows, "problems": problems}


def parse_json(text: str) -> tuple[list[dict], list[str]]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ImportFileError(f"This is not valid JSON ({exc.msg}).") from None
    items = data.get("players") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ImportFileError('JSON must be a list of players, or {"players": [...]}.')
    ignored: set[str] = set()
    for item in items:
        if isinstance(item, dict):
            for key in item:
                if normalise_header(str(key)) not in KNOWN_COLUMNS | {"stats"}:
                    ignored.add(str(key))
    records = [_record_from_json(index, item) for index, item in enumerate(items, start=1)]
    return records, sorted(ignored)


def merge_records(records: list[dict]) -> list[dict]:
    """Rows for the same player (name and date of birth) become one player with several formats."""
    merged: list[dict] = []
    first_seen: dict[tuple[str, str], dict] = {}
    for record in records:
        name = " ".join(record["fields"].get("full_name", "").split()).lower()
        key = (name, record["fields"].get("date_of_birth", ""))
        first = first_seen.get(key) if name else None
        if first is None:
            if name:
                first_seen[key] = record
            merged.append(record)
            continue
        used = {fmt for fmt, _ in first["stat_rows"]}
        new = [row for row in record["stat_rows"] if row[0] not in used]
        if record["stat_rows"] and len(new) == len(record["stat_rows"]):
            first["stat_rows"].extend(new)
        else:
            record["repeat"] = True
            merged.append(record)
    return merged


# -------------------------------------------------------------- validation


def _validate(record: dict) -> dict:
    fields = record["fields"]
    form = {
        "full_name": fields.get("full_name", ""),
        "nickname": fields.get("nickname", ""),
        "jersey_number": fields.get("jersey_number", ""),
        "date_of_birth": _date_text(fields.get("date_of_birth", "")),
        "role": _choice(fields.get("role", ""), ROLE_ALIASES, "batter"),
        "batting_hand": _choice(fields.get("batting_hand", ""), HAND_ALIASES, "right"),
        "bowling_arm": _choice(fields.get("bowling_arm", ""), ARM_ALIASES, "none"),
        "bowling_style": _choice(fields.get("bowling_style", ""), STYLE_ALIASES, "none"),
        "notes": fields.get("notes", ""),
    }
    values, echo, field_errors = players.clean_player_form(form)
    errors = list(record.get("problems", []))
    if record.get("repeat"):
        errors.append("Repeated in the file (same name and date of birth).")
    errors += [f"{FIELD_LABELS.get(k, k)}: {m}" for k, m in field_errors.items()]

    stats: dict[str, dict] = {}
    for fmt, counters in record["stat_rows"]:
        if fmt not in FORMAT_KEYS:
            errors.append(f"Format: '{fmt}' is not one of t20, odi, test or custom.")
            continue
        if fmt in stats:
            errors.append(f"{fmt.upper()}: listed twice.")
            continue
        stat_form = {name: counters.get(name, "") for name in ALL_COUNTERS}
        not_out = counters.get("bat_highest_not_out", "").lower() in _TRUE
        stat_form["bat_highest_not_out"] = "on" if not_out else ""
        stat_values, _echo, stat_errors = stats_svc.clean_stats_form(stat_form)
        if stat_errors:
            errors += [
                f"{fmt.upper()} {name.replace('_', ' ')}: {message}"
                for name, message in stat_errors.items()
            ]
            continue
        if any(stat_values[name] for name in ALL_COUNTERS):
            stats[fmt] = stat_values

    dob = values["date_of_birth"]
    return {
        "line": record["line"],
        "name": echo["full_name"],
        "role": echo["role"],
        "jersey": echo["jersey_number"],
        "errors": errors,
        "values": {**values, "date_of_birth": dob.isoformat() if dob else None},
        "stats": stats,
    }


def validate_records(records: list[dict]) -> list[dict]:
    return [_validate(record) for record in records]


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1252")  # what Excel on Windows saves as "CSV"
    except UnicodeDecodeError:
        raise ImportFileError("Could not read the file. Save it as UTF-8 and try again.") from None


def read_upload(upload) -> tuple[list[dict], list[str], str]:
    """Read, parse and validate an uploaded file. Returns (rows, ignored columns, filename)."""
    if upload is None or not upload.filename:
        raise ImportFileError("Choose a file first.")
    filename = Path(upload.filename).name[:80]
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in ("csv", "json"):
        raise ImportFileError("Upload a .csv or .json file.")
    data = upload.stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ImportFileError("That file is too large. The limit is 1 MB.")
    text = _decode(data)
    try:
        records, ignored = parse_json(text) if extension == "json" else parse_csv(text)
    except csv.Error as exc:
        raise ImportFileError(f"Could not read the CSV file ({exc}).") from None
    if not records:
        raise ImportFileError("No players were found in the file.")
    if len(records) > MAX_ROWS:
        raise ImportFileError(f"Too many rows. The limit is {MAX_ROWS} players per file.")
    return validate_records(merge_records(records)), ignored, filename


# ----------------------------------------------------------------- staging


def _stage_dir() -> Path:
    path = Path(current_app.config["DATA_DIR"]) / "imports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _cleanup() -> None:
    cutoff = time.time() - STAGE_SECONDS
    for path in _stage_dir().glob("*.json"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
        except OSError:
            continue


def stage(rows: list[dict], filename: str, ignored: list[str]) -> str:
    _cleanup()
    token = secrets.token_urlsafe(18)
    payload = {
        "owner": current_user.id,
        "filename": filename,
        "ignored": ignored,
        "rows": rows,
    }
    (_stage_dir() / f"{token}.json").write_text(json.dumps(payload), encoding="utf-8")
    return token


def load(token: str) -> dict | None:
    """The staged import, but only for the account that created it."""
    if not TOKEN_RE.match(token):
        return None
    path = _stage_dir() / f"{token}.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if payload.get("owner") != current_user.id:
        return None
    return payload


def discard(token: str) -> None:
    if TOKEN_RE.match(token):
        (_stage_dir() / f"{token}.json").unlink(missing_ok=True)


# --------------------------------------------------------------- duplicates


def _name_key(name: str) -> str:
    return " ".join(name.split()).lower()


def _index() -> dict[str, list[Player]]:
    index: dict[str, list[Player]] = {}
    for player in db.session.scalars(Player.scoped()):
        index.setdefault(_name_key(player.full_name), []).append(player)
    return index


def _find(index: dict[str, list[Player]], values: dict) -> Player | None:
    dob = values.get("date_of_birth")
    for player in index.get(_name_key(values["full_name"]), []):
        if dob and player.date_of_birth and player.date_of_birth.isoformat() != dob:
            continue
        return player
    return None


def annotate(rows: list[dict]) -> None:
    """Mark rows that match a player you already have."""
    index = _index()
    for row in rows:
        match = None if row["errors"] else _find(index, row["values"])
        row["duplicate"] = match.full_name if match else None


def summarise(rows: list[dict]) -> dict[str, int]:
    errors = sum(1 for row in rows if row["errors"])
    duplicates = sum(1 for row in rows if not row["errors"] and row.get("duplicate"))
    return {
        "total": len(rows),
        "errors": errors,
        "duplicates": duplicates,
        "new": len(rows) - errors - duplicates,
    }


# -------------------------------------------------------------------- apply


def _set_stats(player: Player, fmt: str, counters: dict) -> None:
    row = db.session.scalar(
        PlayerStatsBaseline.scoped().where(
            PlayerStatsBaseline.player_id == player.id,
            PlayerStatsBaseline.format_key == fmt,
        )
    )
    if row is None:
        row = PlayerStatsBaseline(owner_id=current_user.id, player_id=player.id, format_key=fmt)
        db.session.add(row)
    for name, value in counters.items():
        setattr(row, name, value)


def apply_import(rows: list[dict], duplicates: str, ip_address: str | None = None) -> dict:
    """Save the staged rows. `duplicates` is 'skip' or 'update'."""
    index = _index()
    result = {"created": 0, "updated": 0, "skipped": 0, "invalid": 0}
    for row in rows:
        if row["errors"]:
            result["invalid"] += 1
            continue
        values = dict(row["values"])
        dob = values["date_of_birth"]
        values["date_of_birth"] = date.fromisoformat(dob) if dob else None
        existing = _find(index, row["values"])
        if existing is not None:
            if duplicates != "update":
                result["skipped"] += 1
                continue
            for name, value in values.items():
                setattr(existing, name, value)
            player = existing
            result["updated"] += 1
        else:
            player = Player(owner_id=current_user.id, **values)
            db.session.add(player)
            db.session.flush()
            index.setdefault(_name_key(player.full_name), []).append(player)
            result["created"] += 1
        for fmt, counters in row["stats"].items():
            _set_stats(player, fmt, counters)
    record_audit(
        "players_imported",
        user_id=current_user.id,
        details=result,
        ip_address=ip_address,
        commit=False,
    )
    db.session.commit()
    return result


# ------------------------------------------------------------------- export

_SAMPLE_PLAYERS = (
    {
        "full_name": "Arjun Mehta", "nickname": "AJ", "jersey_number": "18",
        "date_of_birth": "1998-04-12", "role": "batter", "batting_hand": "right",
        "bowling_arm": "none", "bowling_style": "none",
        "notes": "Sample row: delete before importing",
    },
    {
        "full_name": "Kabir Singh", "nickname": "", "jersey_number": "7",
        "date_of_birth": "2000-09-03", "role": "bowler", "batting_hand": "right",
        "bowling_arm": "right", "bowling_style": "fast", "notes": "",
    },
)  # fmt: skip
_SAMPLE_STATS = {
    "matches": 40, "bat_innings": 38, "bat_not_outs": 5, "bat_runs": 1250,
    "bat_balls": 900, "bat_highest": 102, "bat_fours": 110, "bat_sixes": 40, "bat_100s": 1,
}  # fmt: skip


def _safe(value):
    """Stop spreadsheet apps from running a cell that starts like a formula."""
    if isinstance(value, str) and value and value[0] in "=+-@\t\r":
        return "'" + value
    return value


def _csv_text(rows: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=TEMPLATE_COLUMNS, restval="", lineterminator="\r\n"
    )
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _safe(value) for key, value in row.items()})
    return "\ufeff" + buffer.getvalue()  # BOM so Excel reads UTF-8


def template_file(fmt: str) -> tuple[str, str]:
    if fmt == "json":
        first = {
            **_SAMPLE_PLAYERS[0],
            "stats": {"t20": {**_SAMPLE_STATS, "bat_highest_not_out": True}},
        }
        body = json.dumps({"players": [first, dict(_SAMPLE_PLAYERS[1])]}, indent=2)
        return body, "application/json"
    rows = [
        {**_SAMPLE_PLAYERS[0], "format": "t20", **_SAMPLE_STATS, "bat_highest_not_out": 1},
        dict(_SAMPLE_PLAYERS[1]),
    ]
    return _csv_text(rows), "text/csv"


def _player_fields(player: Player) -> dict:
    return {
        "full_name": player.full_name,
        "nickname": player.nickname or "",
        "jersey_number": "" if player.jersey_number is None else player.jersey_number,
        "date_of_birth": player.date_of_birth.isoformat() if player.date_of_birth else "",
        "role": player.role,
        "batting_hand": player.batting_hand,
        "bowling_arm": player.bowling_arm,
        "bowling_style": player.bowling_style,
        "notes": player.notes or "",
    }


def _format_order(row: PlayerStatsBaseline) -> int:
    return FORMAT_KEYS.index(row.format_key) if row.format_key in FORMAT_KEYS else 99


def _stat_values(row: PlayerStatsBaseline) -> dict:
    values = {name: getattr(row, name) for name in ALL_COUNTERS}
    values["bat_highest_not_out"] = bool(row.bat_highest_not_out)
    return values


def export_all(fmt: str) -> tuple[str, str]:
    """Every player you own (archived too) with all their stats, in the import format."""
    stmt = Player.scoped().options(selectinload(Player.stats))
    everyone = sorted(db.session.scalars(stmt), key=lambda p: (p.full_name.lower(), p.id))
    if fmt == "json":
        entries = []
        for player in everyone:
            entry = _player_fields(player)
            if player.stats:
                entry["stats"] = {
                    row.format_key: _stat_values(row)
                    for row in sorted(player.stats, key=_format_order)
                }
            entries.append(entry)
        return json.dumps({"players": entries}, indent=2, ensure_ascii=False), "application/json"

    rows = []
    for player in everyone:
        base = _player_fields(player)
        if not player.stats:
            rows.append(base)
            continue
        for row in sorted(player.stats, key=_format_order):
            values = _stat_values(row)
            values["bat_highest_not_out"] = 1 if values["bat_highest_not_out"] else 0
            rows.append({**base, "format": row.format_key, **values})
    return _csv_text(rows), "text/csv"