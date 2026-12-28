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
