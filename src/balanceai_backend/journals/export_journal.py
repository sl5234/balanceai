"""Export a journal's lines, as they are, to a CSV file in the exports folder.

The rows are written to disk and never returned, so they don't reach the
assistant. Any other shape (chosen columns, totals, grouping) is a report.
"""

import datetime
import sqlite3
from pathlib import Path

from balanceai_backend.db.connection import conn as _default_conn
from balanceai_backend.db.journal_db import find_journal_lines, find_journals
from balanceai_backend.utils.csv_export import write_export_csv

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

    path = write_export_csv(
        _exported_journal_stem(journals[0].name, start_date, end_date),
        EXPORT_COLUMNS,
        ([line.to_dict()[c] for c in EXPORT_COLUMNS] for line in lines),
        exports_dir,
    )
    return {"path": str(path), "row_count": len(lines)}


def _exported_journal_stem(
    journal_name: str, start_date: datetime.date | None, end_date: datetime.date | None
) -> str:
    """e.g. 'Personal_2026-10-01_to_2026-10-31', or 'Personal_all' with no
    dates; the writer adds a random suffix."""
    if start_date is None and end_date is None:
        return f"{journal_name}_all"
    return f"{journal_name}_{start_date or 'start'}_to_{end_date or 'end'}"
