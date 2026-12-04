"""Write CSVs into the exports folder, never to a path a caller picks.

The folder is inside the secrets folder (denied to Claude Code), so exported
rows never reach the assistant. Each file gets a random suffix so one export
never overwrites another, and is readable only by the user.
"""

import csv
import os
import re
import secrets
from collections.abc import Iterable, Sequence
from pathlib import Path

from balanceai_backend.paths import EXPORTS_DIR

# Text a spreadsheet would run as a formula, e.g. a merchant named
# "=HYPERLINK(...)" from a bank feed or a receipt.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def write_export_csv(
    stem: str,
    header: Sequence[str],
    rows: Iterable[Sequence[object]],
    exports_dir: Path | None = None,
) -> Path:
    """Write header and rows to a new CSV in the exports folder, e.g. stem
    'Personal_all' -> 'Personal_all_a3f9c2.csv'. Returns its path."""
    folder = exports_dir or EXPORTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_") or "export"
    path = folder / f"{name}_{secrets.token_hex(3)}.csv"
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        for row in rows:
            writer.writerow([safe_cell(value) for value in row])
    os.chmod(path, 0o600)  # only the user can read it, like the database
    return path


def safe_cell(value: object) -> object:
    """Prefix text a spreadsheet would treat as a formula with an apostrophe.
    Numbers are left alone (a negative amount is a number, not text)."""
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value
