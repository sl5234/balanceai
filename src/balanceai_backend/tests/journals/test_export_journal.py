import csv
import datetime
import os
import re
import sqlite3
import stat
from decimal import Decimal

import pytest
from balanceai_backend.db.connection import create_schema
from balanceai_backend.db.journal_db import add_journal_entry, save_journal
from balanceai_backend.journals.export_journal import EXPORT_COLUMNS, write_journal_csv
from balanceai_backend.models.journal import Journal, JournalAccount, JournalLine


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    create_schema(conn)
    yield conn
    conn.close()


@pytest.fixture
def journal(db):
    j = Journal(name="Personal")
    save_journal(j, db)
    return j


def _line(
    line_id,
    day,
    account=JournalAccount.NON_ESSENTIALS_EXPENSE,
    debit="12.50",
    credit="0",
    counterparty="Blue Bottle Coffee",
    description="Coffee",
):
    return JournalLine(
        journal_line_id=line_id,
        journal_entry_id="e-" + line_id,
        date=day,
        account=account,
        description=description,
        debit=Decimal(debit),
        credit=Decimal(credit),
        category="dining",
        tax=Decimal(0),
        counterparty=counterparty,
    )


def _add(db, journal, *lines):
    with db:
        for line in lines:
            add_journal_entry(journal.journal_id, [line], db)


def _read(path):
    with open(path, newline="") as f:
        return list(csv.reader(f))


def _export(db, journal, tmp_path, **kwargs):
    return write_journal_csv(journal.journal_id, exports_dir=tmp_path, conn=db, **kwargs)


class TestWriteJournalCsv:
    def test_writes_every_column_in_order(self, db, journal, tmp_path):
        _add(db, journal, _line("l1", datetime.date(2026, 10, 3)))

        result = _export(db, journal, tmp_path)

        rows = _read(result["path"])
        assert tuple(rows[0]) == EXPORT_COLUMNS
        row = dict(zip(rows[0], rows[1], strict=True))
        assert row["date"] == "2026-10-03"
        assert row["account"] == "non_essential_expense"
        assert Decimal(row["debit"]) == Decimal("12.50")
        assert row["counterparty"] == "Blue Bottle Coffee"
        assert row["journal_entry_id"] == "e-l1"
        assert result["row_count"] == 1

    def test_lines_are_in_date_order(self, db, journal, tmp_path):
        _add(
            db,
            journal,
            _line("late", datetime.date(2026, 10, 9)),
            _line("early", datetime.date(2026, 10, 1)),
        )

        rows = _read(_export(db, journal, tmp_path)["path"])

        assert [r[0] for r in rows[1:]] == ["2026-10-01", "2026-10-09"]

    def test_dates_are_inclusive(self, db, journal, tmp_path):
        _add(db, journal, *(_line(f"l{d}", datetime.date(2026, 10, d)) for d in (1, 2, 3, 4)))

        result = _export(
            db,
            journal,
            tmp_path,
            start_date=datetime.date(2026, 10, 2),
            end_date=datetime.date(2026, 10, 3),
        )

        assert [r[0] for r in _read(result["path"])[1:]] == ["2026-10-02", "2026-10-03"]
        assert result["row_count"] == 2

    def test_start_after_end_raises(self, db, journal, tmp_path):
        with pytest.raises(ValueError, match="after end_date"):
            _export(
                db,
                journal,
                tmp_path,
                start_date=datetime.date(2026, 10, 5),
                end_date=datetime.date(2026, 10, 1),
            )

    def test_an_empty_journal_writes_only_the_header(self, db, journal, tmp_path):
        result = _export(db, journal, tmp_path)

        assert _read(result["path"]) == [list(EXPORT_COLUMNS)]
        assert result["row_count"] == 0

    def test_unknown_journal_raises(self, db, tmp_path):
        with pytest.raises(ValueError, match="No journal"):
            write_journal_csv("nope", exports_dir=tmp_path, conn=db)

    def test_rows_are_not_returned(self, db, journal, tmp_path):
        _add(db, journal, _line("l1", datetime.date(2026, 10, 3)))
        assert set(_export(db, journal, tmp_path)) == {"path", "row_count"}

    def test_only_the_user_can_read_the_file(self, db, journal, tmp_path):
        mode = os.stat(_export(db, journal, tmp_path)["path"]).st_mode
        assert stat.S_IMODE(mode) == 0o600


class TestFileName:
    def test_names_the_journal_and_dates_with_a_random_suffix(self, db, journal, tmp_path):
        path = _export(
            db,
            journal,
            tmp_path,
            start_date=datetime.date(2026, 10, 1),
            end_date=datetime.date(2026, 10, 31),
        )["path"]
        assert re.fullmatch(
            r"Personal_2026-10-01_to_2026-10-31_[0-9a-f]{6}\.csv", os.path.basename(path)
        )

    def test_no_dates_says_all(self, db, journal, tmp_path):
        name = os.path.basename(_export(db, journal, tmp_path)["path"])
        assert re.fullmatch(r"Personal_all_[0-9a-f]{6}\.csv", name)

    def test_an_open_ended_range(self, db, journal, tmp_path):
        name = os.path.basename(
            _export(db, journal, tmp_path, start_date=datetime.date(2026, 10, 1))["path"]
        )
        assert name.startswith("Personal_2026-10-01_to_end_")

    def test_odd_characters_in_the_name_are_replaced(self, db, tmp_path):
        j = Journal(name="Mom & Dad's / Joint")
        save_journal(j, db)
        name = os.path.basename(
            write_journal_csv(j.journal_id, exports_dir=tmp_path, conn=db)["path"]
        )
        assert re.fullmatch(r"Mom_Dad_s_Joint_all_[0-9a-f]{6}\.csv", name)

    def test_two_exports_dont_overwrite_each_other(self, db, journal, tmp_path):
        first = _export(db, journal, tmp_path)["path"]
        second = _export(db, journal, tmp_path)["path"]
        assert first != second


class TestFormulaGuard:
    def test_formula_looking_text_is_prefixed(self, db, journal, tmp_path):
        _add(
            db,
            journal,
            _line(
                "l1", datetime.date(2026, 10, 3), counterparty='=HYPERLINK("http://example.com")'
            ),
        )

        rows = _read(_export(db, journal, tmp_path)["path"])
        row = dict(zip(rows[0], rows[1], strict=True))

        assert row["counterparty"] == '\'=HYPERLINK("http://example.com")'

    def test_plain_text_and_numbers_are_unchanged(self, db, journal, tmp_path):
        _add(db, journal, _line("l1", datetime.date(2026, 10, 3)))

        rows = _read(_export(db, journal, tmp_path)["path"])
        row = dict(zip(rows[0], rows[1], strict=True))

        assert row["counterparty"] == "Blue Bottle Coffee"
        assert Decimal(row["debit"]) == Decimal("12.50")
