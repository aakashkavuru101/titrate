import tempfile
import unittest
from pathlib import Path

from forestcarbon.register_audit import audit_register


class RegisterAuditTest(unittest.TestCase):
    def test_counts_duplicates_without_exposing_identifiers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "森林簿.csv"
            path.write_text(
                "林班,樹種\nforest-1,スギ\nforest-1,\n,ヒノキ\nforest-2\n", encoding="cp932"
            )
            result = audit_register(path, "cp932", ["林班"], ["樹種"])
        self.assertEqual(result["row_count"], 4)
        self.assertEqual(result["repeated_key_groups"], 1)
        self.assertEqual(result["rows_without_complete_key"], 1)
        self.assertEqual(result["malformed_rows"], 1)
        self.assertEqual(result["blank_field_counts"], {"樹種": 1})
        self.assertNotIn("forest-1", str(result))

    def test_audits_xlsx_without_conflating_text_and_numeric_keys(self):
        from openpyxl import Workbook

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "森林簿.xlsx"
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.title = "天竜"
            worksheet.append(["説明のみ"])
            worksheet.append(["林班", "樹種"])
            worksheet.append(["001", "スギ"])
            worksheet.append([1, "ヒノキ"])
            worksheet.append(["001", None])
            worksheet.append(["002", "=1+1"])
            workbook.create_sheet("説明")
            workbook.save(path)
            result = audit_register(path, None, ["林班"], ["樹種"], sheet="天竜", header_row=2)
            with self.assertRaisesRegex(ValueError, "select a worksheet"):
                audit_register(path, None, ["林班"], [])
        self.assertEqual(result["row_count"], 4)
        self.assertEqual(result["distinct_complete_keys"], 2)
        self.assertEqual(result["repeated_key_groups"], 1)
        self.assertEqual(result["formula_or_error_rows"], 1)
        self.assertEqual(result["blank_field_counts"], {"樹種": 1})
        self.assertEqual(result["sheet"], "天竜")
        self.assertNotIn("'001'", str(result))
