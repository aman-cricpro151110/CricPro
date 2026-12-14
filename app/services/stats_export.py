"""Turn the profile stats tables into downloadable CSV or JSON. Pure Python: no Flask."""
import csv
import io
import json
import re
from collections.abc import Sequence

from app.services.stats_tables import StatsTable


def safe_slug(text: str) -> str:
    """A filename-safe version of a player's name."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:40] or "player"


def tables_to_csv(tables: Sequence[StatsTable]) -> str:
    """One table gives Stat plus a column per format. Several tables add a Table column."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    several = len(tables) > 1
    columns = [column.label for column in tables[0].columns]
    writer.writerow((["Table"] if several else []) + ["Stat", *columns])
    for table in tables:
        for row in table.rows:
            if row.is_group:  # section headings are not data
                continue
            writer.writerow(([table.title] if several else []) + [row.label, *row.cells])
    return "\ufeff" + buffer.getvalue()  # BOM so Excel reads the file as UTF-8


def tables_to_json(player_name: str, tables: Sequence[StatsTable]) -> str:
    payload = {
        "player": player_name,
        "tables": [
            {
                "table": table.key,
                "columns": [column.label for column in table.columns],
                "rows": [
                    {
                        "stat": row.label,
                        "values": dict(
                            zip((c.label for c in table.columns), row.cells, strict=True)
                        ),
                    }
                    for row in table.rows
                    if not row.is_group
                ],
            }
            for table in tables
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)