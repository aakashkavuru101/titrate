import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import geopandas as gpd
from openpyxl import Workbook
from shapely.geometry import box

from forestcarbon.pipeline import file_hash

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit-tenryu-sample.py"


class TenryuAuditTest(unittest.TestCase):
    def test_audit_groups_composite_keys_and_reports_only_aggregates(self):
        headers = ("KEY1", "整理番号_親番", "整理番号_枝番", "面積", "材積", "林齢", "樹種CD")
        secret = "synthetic-stand-identifier"
        rows = [(secret, 0, branch, 1, 100, 30, "01") for branch in (1, 2)]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with (root / "register-2024.csv").open("w", encoding="cp932", newline="") as stream:
                csv.writer(stream).writerows((headers, *rows))
            book = Workbook()
            book.active.title = "Sheet1"
            for row in (headers, *rows):
                book.active.append(row)
            book.save(root / "register-2025.xlsx")
            book.close()

            frame = gpd.GeoDataFrame(
                {"KEY1": [secret] * 2, "整理番号_": [0, 0], "整理番号1": [1, 2]},
                geometry=[box(0, 0, 10, 10), box(10, 0, 20, 10)],
                crs="EPSG:6676",
            )
            for year in (2024, 2025):
                (root / f"codebook-{year}.docx").write_bytes(b"synthetic codebook bytes")
                with tempfile.TemporaryDirectory() as maps:
                    frame.to_file(Path(maps) / "plan.shp", encoding="CP932", engine="pyogrio")
                    with ZipFile(root / f"plan-{year}.zip", "w") as archive:
                        for file in Path(maps).iterdir():
                            archive.write(file, f"nested/{file.name}")
            (root / "SHA256SUMS").write_text(
                "".join(f"{file_hash(path)}  ./{path.name}\n" for path in sorted(root.iterdir()))
            )
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(root)],
                capture_output=True,
                check=True,
                text=True,
            )
            report = json.loads(result.stdout)
            self.assertTrue(report["same_codebook_bytes"])
            self.assertNotIn(secret, result.stdout)
            for snapshot in report["years"].values():
                self.assertEqual(
                    snapshot["join"]["matching_text_keys_by_cardinality"], {"many_to_many": 1}
                )
                self.assertEqual(snapshot["composite_join"]["one_to_one"], 2)
                self.assertEqual(snapshot["map"]["crs"], "EPSG:6676")
