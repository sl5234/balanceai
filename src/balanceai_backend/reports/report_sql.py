"""Checks on a report's SQL: reports only read the journals (SBL-2)."""

import logging
import sqlite3

from balanceai_backend.utils.log_util import error_text

logger = logging.getLogger(__name__)

REPORT_SQL_REFUSED = (
    "Reports can only read your journals (the journals and journal_lines tables), "
    "one SELECT query at a time. This query can't be saved."
)
REPORT_FAILED = (
    "This report couldn't run. Check its parameters (list_report_definitions shows "
    "what it needs); reports can only read your journals."
)


def check_report_sql(sql: str, parameters: list[dict], conn: sqlite3.Connection) -> None:
    """Refuse a report's SQL unless conn, the read-only journal connection,
    accepts it: one statement, reading only journals and journal_lines. SQLite
    checks this when it prepares the statement, so EXPLAIN runs nothing.

    Raises:
        ValueError: if it's refused.
    """
    bindings = {p["name"]: None for p in parameters if isinstance(p, dict) and "name" in p}
    try:
        conn.execute(f"EXPLAIN {sql}", bindings)
    except sqlite3.Error as e:
        logger.warning("Report SQL refused (%s)", error_text(e))
        raise ValueError(REPORT_SQL_REFUSED) from None
