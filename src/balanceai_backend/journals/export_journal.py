"""Export a journal's lines, as they are, to a CSV file in the exports folder.

The rows are written to disk and never returned, so they don't reach the
assistant. Any other shape (chosen columns, totals, grouping) is a report.
"""

import csv
import datetime
import os
import re
import secrets
import sqlite3
from pathlib import Path

from balanceai_backend.db.connection import conn as _default_conn
from balanceai_backend.db.journal_db import find_journal_lines, find_journals
from balanceai_backend.paths import EXPORTS_DIR

EXPORT_COLUMNS = (
    "date",
    "journal_entry_id",
    "account",
    "debit",
    "credit",
    "tax",
    "description",
    "counterparty",
    "category",
    "bank_account_id",
)
# Text a spreadsheet would run as a formula, e.g. a merchant named
# "=HYPERLINK(...)" from a bank feed or a receipt.
_TEXT_COLUMNS = {"description", "counterparty", "category"}
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def write_journal_csv(
    journal_id: str,
    start_date: datetime.date | None = None,
    end_date: datetime.date | None = None,
    exports_dir: Path | None = None,
    conn: sqlite3.Connection = _default_conn,
) -> dict:
    """Write a journal's lines, in date order, to a new CSV in the exports
    folder. start_date and end_date are inclusive; without them, every line.

    Returns:
        {"path", "row_count"}; never the rows.

    Raises:
        ValueError: if the journal doesn't exist or start_date is after end_date.
    """
    if start_date and end_date and start_date > end_date:
        raise ValueError("start_date is after end_date.")
    journals = find_journals(journal_id=journal_id, conn=conn)
    if not journals:
        raise ValueError(f"No journal with id {journal_id}. See list_journals.")
    lines = [
        line
        for line in find_journal_lines(journal_id, conn=conn)
        if (start_date is None or line.date >= start_date)
        and (end_date is None or line.date <= end_date)
    ]

    path = _export_path(journals[0].name, start_date, end_date, exports_dir or EXPORTS_DIR)
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(EXPORT_COLUMNS)
        for line in lines:
            row = line.to_dict()
            writer.writerow([_safe(c, row[c]) for c in EXPORT_COLUMNS])
    os.chmod(path, 0o600)  # only the user can read it, like the database
    return {"path": str(path), "row_count": len(lines)}


def _export_path(
    journal_name: str,
    start_date: datetime.date | None,
    end_date: datetime.date | None,
    folder: Path,
) -> Path:
    """A new file's path in the exports folder, creating the folder if needed."""
    folder.mkdir(parents=True, exist_ok=True)
    return folder / _exported_journal_file_name(journal_name, start_date, end_date)


def _exported_journal_file_name(
    journal_name: str, start_date: datetime.date | None, end_date: datetime.date | None
) -> str:
    """e.g. 'Personal_2026-10-01_to_2026-10-31_a3f9c2.csv', or
    'Personal_all_a3f9c2.csv' with no dates. The random suffix keeps one
    export from overwriting another."""
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", journal_name).strip("_") or "journal"
    if start_date is None and end_date is None:
        scope = "all"
    else:
        scope = f"{start_date or 'start'}_to_{end_date or 'end'}"
    return f"{name}_{scope}_{secrets.token_hex(3)}.csv"


def _safe(column: str, value: object) -> object:
    """Prefix text a spreadsheet would treat as a formula with an apostrophe."""
    if column in _TEXT_COLUMNS and isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value
