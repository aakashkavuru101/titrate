"""Exercise the B2 CLI on synthetic annual biomass maps."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from forestcarbon.cli import main
from forestcarbon.pipeline import Run, file_hash

try:
    import numpy as np
    import rasterio
except ModuleNotFoundError as error:
    if error.name not in {"numpy", "rasterio"}:
        raise
    raise unittest.SkipTest("install the optical extra to run stock comparator tests") from error

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic"


class StockComparatorTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        run = Run(FIXTURE / "run.json", self.root / "b0")
        run.fetch(FIXTURE)
        run.prepare()
        self.inventory = run.estimate()
        self.manifest = self.root / "maps.json"
        self.maps = {
            "schema_version": 1,
            "carbon_fraction": 0.5,
            "carbon_fraction_evidence": "Synthetic known-answer assumption",
            "dependence_note": "Synthetic benchmark exercises reported model dependence.",
        }
        self.write_map("before", 2024, [100, 200])
        self.write_map("after", 2025, [50, 220])

    def write_map(self, endpoint, year, density, *, origin=-30, unit="Mg/ha", crs="EPSG:6676"):
        path = self.root / f"{endpoint}.tif"
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            count=1,
            width=2,
            height=1,
            dtype="float32",
            crs=crs,
            transform=rasterio.Affine(120, 0, origin, 0, -100, 100),
            nodata=-9999,
        ) as raster:
            raster.descriptions = ("agb_density",)
            raster.units = (unit,)
            raster.write(np.asarray(density, dtype="float32").reshape(1, 2), 1)
        self.maps[endpoint] = {
            "map_year": year,
            "source": {
                "asset_id": endpoint,
                "filename": path.name,
                "provider": "Titrate",
                "version": "1",
                "attribution": "Titrate synthetic fixture",
                "lineage": "Synthetic annual AGB density",
                "license_id": "CC0-1.0",
                "rights": "synthetic",
                "allowed_uses": ["baseline"],
                "sha256": file_hash(path),
            },
        }

    def compare(self, name="b2.json"):
        self.manifest.write_text(json.dumps(self.maps))
        return main(
            [
                "compare-stock",
                "--inventory",
                str(self.inventory),
                "--manifest",
                str(self.manifest),
                "--input-dir",
                str(self.root),
                "--output",
                str(self.root / name),
            ]
        )

    def test_partial_cells_and_replay(self):
        self.assertEqual(self.compare(), 0)
        output = self.root / "b2.json"
        report = json.loads(output.read_bytes())
        row = report["stands"][0]
        self.assertEqual(report["temporal_resolution"], "annual")
        self.assertEqual(report["inventory_sha256"], file_hash(self.inventory))
        self.assertEqual(report["manifest_sha256"], file_hash(self.manifest))
        self.assertEqual(row["status"], "experimental")
        self.assertAlmostEqual(row["support_ha"], 2.0)
        self.assertAlmostEqual(row["paired_valid_ha"], 2.0)
        # The two pixels contribute 0.9 and 1.1 ha.
        self.assertAlmostEqual(row["b2_C0_tC"], 155.0)
        self.assertAlmostEqual(row["b2_C1_tC"], 143.5)
        self.assertAlmostEqual(row["b2_delta_tC"], -11.5)
        self.assertAlmostEqual(row["b0_delta_tC"], -150.0)
        self.assertEqual(self.compare("replay.json"), 0)
        self.assertEqual(output.read_bytes(), (self.root / "replay.json").read_bytes())

    def test_requires_shared_pixel_support(self):
        self.write_map("before", 2024, [-9999, 200])
        self.write_map("after", 2025, [50, -9999])
        self.assertEqual(self.compare(), 2)
        report = json.loads((self.root / "b2.json").read_bytes())
        row = report["stands"][0]
        self.assertEqual(report["status"], "blocked_no_comparable_stands")
        self.assertEqual(row["paired_valid_ha"], 0)
        self.assertEqual(row["reason"], "incomplete_paired_raster_support")
        self.assertIsNone(row["b2_delta_tC"])

    def test_valid_zero_density_is_not_missing(self):
        self.write_map("after", 2025, [0, 0])
        self.assertEqual(self.compare(), 0)
        row = json.loads((self.root / "b2.json").read_bytes())["stands"][0]
        self.assertEqual(row["status"], "experimental")
        self.assertEqual(row["b2_C1_tC"], 0)
        self.assertAlmostEqual(row["b2_delta_tC"], -155)

    def test_refuses_year_mismatch_and_planning_dates(self):
        self.maps["before"]["map_year"] = 2023
        self.assertEqual(self.compare("years.json"), 2)
        report = json.loads((self.root / "years.json").read_bytes())
        self.assertEqual(report["stands"][0]["reason"], "map_years_do_not_match")
        self.maps["before"]["map_year"] = 2024
        inventory = json.loads(self.inventory.read_bytes())
        inventory["date_basis"] = "planning_snapshot"
        self.inventory.write_text(json.dumps(inventory))
        self.assertEqual(self.compare("planning.json"), 2)
        report = json.loads((self.root / "planning.json").read_bytes())
        self.assertEqual(report["stands"][0]["reason"], "inventory_dates_not_observations")

    def test_reprojects_inventory_support_to_the_native_map_grid(self):
        metadata = json.loads(self.inventory.read_bytes())
        metadata["analysis_crs"] = "EPSG:3857"
        self.inventory.write_text(json.dumps(metadata))
        self.write_map("before", 2024, [100, 200], origin=0, crs="EPSG:3395")
        self.write_map("after", 2025, [50, 220], origin=0, crs="EPSG:3395")
        self.assertEqual(self.compare(), 0)
        row = json.loads((self.root / "b2.json").read_bytes())["stands"][0]
        self.assertGreater(row["support_ha"], 1.98)
        self.assertLess(row["support_ha"], 2.0)
        self.assertAlmostEqual(row["paired_valid_ha"], row["support_ha"])

    def test_rejects_unpinned_unapproved_and_incompatible_maps(self):
        self.maps["before"]["source"]["rights"] = "unverified"
        self.assertEqual(self.compare(), 2)
        self.maps["before"]["source"]["rights"] = "synthetic"
        with (self.root / "after.tif").open("ab") as stream:
            stream.write(b"changed")
        self.assertEqual(self.compare(), 2)
        self.write_map("after", 2025, [50, 220], origin=-20)
        self.assertEqual(self.compare(), 2)
        self.write_map("after", 2025, [50, 220], unit="tC/ha")
        self.assertEqual(self.compare(), 2)
        self.assertFalse((self.root / "b2.json").exists())
