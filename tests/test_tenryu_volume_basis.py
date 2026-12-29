import importlib.util
import tempfile
import unittest
from pathlib import Path

try:
    import pdfplumber  # noqa: F401
except ImportError as error:
    raise unittest.SkipTest("install the documents extra to test the volume check") from error

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check-tenryu-volume-basis.py"
spec = importlib.util.spec_from_file_location("check_tenryu_volume_basis", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

LINES = [
    "収穫マスタ （スギ）",
    "1 5 4 3 2 1",
    "30 300 9 250 8 200 7 150 6 100 5",
    "収穫マスタ (マツ)",
    "30 9 9 9 9 9",
]


class TenryuVolumeBasisTest(unittest.TestCase):
    def test_reads_volumes_for_pilot_species_only(self):
        self.assertEqual(
            script.yield_table(LINES),
            {("01", 1): [5, 4, 3, 2, 1], ("01", 30): [300, 250, 200, 150, 100]},
        )

    def test_separates_total_from_per_hectare_volume(self):
        rows = [
            ("1", "1", "0.5", "30", "2", "125"),  # Total for the record.
            ("01", "01", 2, 30, 4, 150),  # Per hectare.
            ("01", "01", 1, 30, 1, 300),  # One hectare fits both.
            ("01", "01", 1, 30, 9, 300),  # Site class outside the table.
            ("01", "01", 1, None, 1, 300),
            ("02", "02", 1, 30, 1, 300),  # Not a single-layer plantation.
            ("03", "01", 1, 30, 1, 300),
        ]
        result = script.compare(rows, script.yield_table(LINES))
        self.assertEqual(
            result,
            {
                "plantation_records": 5,
                "not_testable": 2,
                "tested": 3,
                "match_total": 2,
                "match_per_hectare": 2,
                "distinguishing": 2,
                "distinguishing_match_total": 1,
                "distinguishing_match_per_hectare": 1,
            },
        )

    def test_rejects_a_different_yield_table(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "table.pdf"
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "pinned Shizuoka publication"):
                script.read_yield_table(path)
