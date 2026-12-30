"""Known-answer tests for the disturbance scenario and its benchmark handoff."""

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
    raise unittest.SkipTest("install the optical extra to run disturbance tests") from error

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic"


class DisturbanceTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        run = Run(FIXTURE / "run.json", self.root / "b0")
        run.fetch(FIXTURE)
        run.prepare()
        self.inventory = run.estimate()
        self.candidate = self.root / "candidate.tif"
        self.source = self.root / "candidate-source.json"

    def raster(self, values=(1, 0), *, after_end="2025-03-01", crs="EPSG:6676", origin=-30):
        with rasterio.open(
            self.candidate,
            "w",
            driver="GTiff",
            count=2,
            width=2,
            height=1,
            dtype="float32",
            crs=crs,
            transform=rasterio.Affine(120, 0, origin, 0, -100, 100),
            nodata=-9999,
        ) as raster:
            raster.descriptions = ("nbr_loss", "candidate")
            raster.write(np.array([[1, 0], values], dtype="float32").reshape(2, 1, 2))
            raster.update_tags(
                result_kind="optical_disturbance_candidate",
                before_start="2024-07-01",
                before_end="2024-07-31",
                after_start="2025-02-01",
                after_end=after_end,
                threshold=0.3,
            )
        self.write_source()

    def write_source(self, rights="synthetic"):
        self.source.write_text(
            json.dumps(
                {
                    "asset_id": "synthetic-disturbance",
                    "filename": self.candidate.name,
                    "provider": "Titrate",
                    "version": "1",
                    "lineage": "Synthetic NBR output with 120 m columns",
                    "attribution": "Titrate test",
                    "license_id": "CC0-1.0",
                    "rights": rights,
                    "allowed_uses": ["baseline"],
                    "sha256": file_hash(self.candidate),
                }
            )
        )

    def scenario(self, output="b1.json", *options, fraction="0.25"):
        return main(
            [
                "estimate-disturbance",
                "--inventory",
                str(self.inventory),
                "--candidate",
                str(self.candidate),
                "--candidate-source",
                str(self.source),
                "--remaining-fraction",
                fraction,
                "--output",
                str(self.root / output),
                *options,
            ]
        )

    def test_partial_cells_and_benchmark_handoff(self):
        self.raster()
        self.assertEqual(self.scenario(), 0)
        output = self.root / "b1.json"
        report = json.loads(output.read_bytes())
        row = report["estimates"][0]
        self.assertEqual(row["same_valid_area_ha"], 2)
        self.assertAlmostEqual(row["C0_tC"], 180)
        # The candidate cell overlaps 90 m of the 200 m support width.
        self.assertAlmostEqual(row["delta_tC"], -60.75)
        self.assertAlmostEqual(row["C1_tC"], 119.25)
        self.assertEqual(row["event_class"], "unknown")
        self.assertEqual(report["b1_parameters"]["remaining_fraction"], 0.25)
        self.assertEqual(report["b1_parameters"]["inventory_sha256"], file_hash(self.inventory))
        self.assertEqual(self.scenario("replay.json"), 0)
        self.assertEqual(output.read_bytes(), (self.root / "replay.json").read_bytes())
        self.assertEqual(
            main(
                [
                    "evaluate",
                    "--reference",
                    str(FIXTURE / "reference.json"),
                    "--reference-source",
                    str(FIXTURE / "reference-source.json"),
                    "--estimate",
                    str(self.inventory),
                    "--estimate",
                    str(output),
                    "--output",
                    str(self.root / "benchmark.json"),
                ]
            ),
            0,
        )
        comparison = json.loads((self.root / "benchmark.json").read_bytes())
        self.assertEqual(comparison["common_pair_count"], 1)
        self.assertAlmostEqual(comparison["models"]["B1-optical-v1"]["delta_tC"]["bias"], 94.25)

    def test_abstains_with_incomplete_coverage_or_dates(self):
        for index, (values, end, reason) in enumerate(
            (
                ((1, -9999), "2025-03-01", "incomplete_optical_support"),
                ((1, 0), "2025-04-01", "optical_dates_outside_interval"),
            )
        ):
            self.raster(values, after_end=end)
            name = f"blocked-{index}.json"
            self.assertEqual(self.scenario(name), 0)
            row = json.loads((self.root / name).read_bytes())["estimates"][0]
            self.assertEqual(row["status"], "no_estimate")
            self.assertIn(reason, row["reasons"])
            self.assertIsNone(row["delta_tC"])

    def test_abstains_outside_raster_extent_and_on_planning_dates(self):
        self.raster(origin=10)
        self.assertEqual(self.scenario("extent.json"), 0)
        row = json.loads((self.root / "extent.json").read_bytes())["estimates"][0]
        self.assertIn("incomplete_optical_support", row["reasons"])

        self.raster()
        inventory = json.loads(self.inventory.read_bytes())
        inventory["date_basis"] = "planning_snapshot"
        self.inventory.write_text(json.dumps(inventory))
        self.assertEqual(self.scenario("planning.json"), 0)
        row = json.loads((self.root / "planning.json").read_bytes())["estimates"][0]
        self.assertEqual(row["status"], "no_estimate")
        self.assertIn("inventory_dates_not_observations", row["reasons"])

    def test_planning_scenario_needs_an_explicit_choice_and_stays_labelled(self):
        self.raster()
        inventory = json.loads(self.inventory.read_bytes())
        inventory["date_basis"] = "planning_snapshot"
        self.inventory.write_text(json.dumps(inventory))
        self.assertEqual(self.scenario("planning.json", "--allow-planning-dates"), 0)
        bundle = json.loads((self.root / "planning.json").read_bytes())
        self.assertAlmostEqual(bundle["estimates"][0]["delta_tC"], -60.75)
        self.assertEqual(bundle["date_basis"], "planning_snapshot")
        self.assertTrue(bundle["b1_parameters"]["planning_dates_allowed"])

    def test_no_candidate_gives_no_loss_scenario(self):
        self.raster((0, 0))
        self.assertEqual(self.scenario(), 0)
        row = json.loads((self.root / "b1.json").read_bytes())["estimates"][0]
        self.assertEqual(row["delta_tC"], 0)
        self.assertEqual(row["C1_tC"], row["C0_tC"])

    def test_rejects_invalid_provenance_grid_or_assumption(self):
        self.raster()
        self.assertEqual(self.scenario(fraction="nan"), 2)
        self.write_source("unverified")
        self.assertEqual(self.scenario(), 2)
        self.write_source()
        with self.candidate.open("ab") as stream:
            stream.write(b"corrupt")
        self.assertEqual(self.scenario(), 2)
        self.raster(crs="EPSG:6677")
        self.assertEqual(self.scenario(), 2)
        self.assertFalse((self.root / "b1.json").exists())
