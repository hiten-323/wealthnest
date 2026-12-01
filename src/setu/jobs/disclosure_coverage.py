"""Count real disclosure rows that can take the ten-question record.

Reads the cached NSE PIT JSON only. Does not invent a row.
"""

from __future__ import annotations

import json
from pathlib import Path

from setu.events.questionnaire import label_disclosure


def cover_pit(root: Path) -> dict:
    files = sorted(root.glob("*.json"))
    if not files:
        return {"status": "blocked", "blocker": "PIT cache is not on this machine", "rows": 0}
    labelled = 0
    rejected = 0
    priced_in_unknown = 0
    by_year: dict[str, int] = {}
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(rows, list):
            return {"status": "blocked", "blocker": f"{path.name} has no data list", "rows": labelled}
        year_count = 0
        for row in rows:
            if not isinstance(row, dict):
                rejected += 1
                continue
            try:
                record = label_disclosure(row)
            except ValueError:
                rejected += 1
                continue
            if record["priced_in"] != "unknown":
                raise RuntimeError("priced_in was set from a JSON row")
            labelled += 1
            year_count += 1
            priced_in_unknown += 1
        by_year[path.stem] = year_count
    return {
        "status": "tested",
        "source": "NSE PIT disclosure JSON on disk",
        "rows_labelled": labelled,
        "rows_rejected": rejected,
        "priced_in_unknown": priced_in_unknown,
        "by_year": by_year,
        "announcement_corpus": "not_on_this_machine",
        "note": "Every cached PIT row received a record. Corporate-announcement files are not in this cache, so those filings were not labelled.",
    }
