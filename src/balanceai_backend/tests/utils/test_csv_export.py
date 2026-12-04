import csv
import os
import re
import stat

from balanceai_backend.utils.csv_export import safe_cell, write_export_csv


class TestWriteExportCsv:
    def test_writes_header_and_rows_to_a_new_file(self, tmp_path):
        path = write_export_csv("Fun money", ["date", "amount"], [["2026-11-02", 12.5]], tmp_path)
        assert path.parent == tmp_path
        assert re.fullmatch(r"Fun_money_[0-9a-f]{6}\.csv", path.name)
        with open(path, newline="") as f:
            assert list(csv.reader(f)) == [["date", "amount"], ["2026-11-02", "12.5"]]

    def test_two_exports_dont_overwrite_each_other(self, tmp_path):
        first = write_export_csv("r", ["a"], [], tmp_path)
        second = write_export_csv("r", ["a"], [], tmp_path)
        assert first != second

    def test_a_name_without_usable_characters_falls_back(self, tmp_path):
        assert write_export_csv("../..", ["a"], [], tmp_path).name.startswith("export_")

    def test_only_the_user_can_read_it(self, tmp_path):
        path = write_export_csv("r", ["a"], [], tmp_path)
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


class TestSafeCell:
    def test_formula_text_gets_an_apostrophe(self):
        assert safe_cell("=SUM(A1)") == "'=SUM(A1)"
        assert safe_cell("-ACH TRANSFER") == "'-ACH TRANSFER"

    def test_numbers_and_plain_text_are_unchanged(self):
        assert safe_cell(-5) == -5
        assert safe_cell(12.5) == 12.5
        assert safe_cell("Blue Bottle Coffee") == "Blue Bottle Coffee"
