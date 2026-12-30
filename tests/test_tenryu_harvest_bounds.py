"""Test the separate conditional bounds report for the Tenryu B1 run."""

import importlib.util
import json
import tempfile
import unittest
from contextlib import ExitStack
from importlib.util import find_spec
from pathlib import Path

if not find_spec("rasterio"):
    raise unittest.SkipTest("the optical extra is required")

import numpy as np
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from forestcarbon.pipeline import file_hash

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bound-tenryu-harvest.py"
spec = importlib.util.spec_from_file_location("harvest_bounds", SCRIPT)
bounds = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bounds)


class HarvestBoundsTest(unittest.TestCase):
    def test_propagates_missing_support_and_ordered_cutoffs(self):
        support = box(5, 0, 40, 10)
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            low = self.raster(stack, directory, "low", [1, 1, 0, -9999], 0.15)
            high = self.raster(stack, directory, "high", [1, 0, 0, -9999], 0.30)
            observed, broad, strict = bounds.covered_areas(low, high, support)
        self.assertEqual((observed, broad, strict), (250, 150, 50))
        self.assertEqual(bounds.change_bounds(350, 350, observed, broad, strict, 0), (-250, -50))
        self.assertEqual(bounds.change_bounds(350, 350, observed, broad, strict, 0.2), (-200, -40))

    def test_full_support_and_no_support_have_distinct_bounds(self):
        self.assertEqual(bounds.change_bounds(100, 20, 20, 5, 5, 0), (-25, -25))
        self.assertEqual(bounds.change_bounds(100, 20, 0, 0, 0, 0), (-100, 0))

    def test_rejects_inconsistent_optical_inputs(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            low = self.raster(stack, directory, "low", [1, 0, -9999, 0], 0.15)
            wrong = self.raster(stack, directory, "high", [1, 0, 0, 0], 0.30)
            reversed_masks = self.raster(stack, directory, "high2", [1, 1, -9999, 0], 0.30)
            other_images = self.raster(
                stack, directory, "high3", [1, 0, -9999, 0], 0.30, before="b" * 64
            )
            with self.assertRaisesRegex(ValueError, "same valid pixels"):
                bounds.covered_areas(low, wrong, box(0, 0, 40, 10))
            with self.assertRaisesRegex(ValueError, "nested"):
                bounds.covered_areas(low, reversed_masks, box(0, 0, 40, 10))
            with self.assertRaisesRegex(ValueError, "same optical inputs"):
                bounds.check_raster_pair(low, other_images, 0.15, 0.30)

    def test_aggregate_has_denominators_and_no_stand_records(self):
        report = bounds.summarize(
            [
                {
                    "kind": "lead",
                    "range": (-15, -3),
                    "before_tc": 30,
                    "observed": True,
                    "partial": False,
                    "central": -10,
                },
                {
                    "kind": "lead",
                    "range": (-9, 0),
                    "before_tc": 9,
                    "observed": False,
                    "partial": True,
                    "central": None,
                },
                {"kind": "lead", "range": None},
            ]
        )
        leads = report["lead"]
        self.assertEqual(leads["stand_count"], 3)
        self.assertEqual(leads["with_b0_support"], 2)
        self.assertEqual(leads["without_b0_support"], 1)
        self.assertEqual(leads["without_optical_support"], 1)
        self.assertEqual(leads["partial_optical_support"], 1)
        self.assertEqual(leads["all_with_b0_bounds_tC"], [-24, -3])
        self.assertEqual(leads["point_estimate_subset_bounds_tC"], [-15, -3])
        self.assertEqual(leads["point_estimate_subset_count"], 1)
        self.assertEqual(leads["point_estimate_subset_central_tC"], -10)

    def test_pinned_b1_rejects_changed_candidate_or_inventory(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            folder = Path(directory)
            self.raster(stack, folder, "cleared-0.15", [1, 1, 0, 0], 0.15)
            raster = folder / "cleared-0.15.tif"
            source = {
                "asset_id": "clear",
                "provider": "test fixture",
                "version": "1",
                "filename": raster.name,
                "lineage": "Fixture candidate mask",
                "attribution": "Titrate",
                "license_id": "CC0-1.0",
                "rights": "approved",
                "rights_evidence": "Test fixture",
                "allowed_uses": ["baseline"],
                "sha256": file_hash(raster),
            }
            inventory_hash = "b" * 64
            payload = {
                "schema_version": 1,
                "run_id": "fixture",
                "model_id": "B1-optical-v1",
                "engine_version": "1",
                "engine_sha256": "a" * 64,
                "synthetic": False,
                "analysis_crs": "EPSG:6676",
                "factors_version": "1",
                "date_basis": "planning_snapshot",
                "review_status": "source_assumption",
                "min_coverage": 0.90,
                "sources": [source],
                "estimates": [],
                "b1_parameters": {
                    "inventory_sha256": inventory_hash,
                    "remaining_fraction": 0,
                    "planning_dates_allowed": True,
                },
            }
            (folder / "b1-0.15.json").write_text(json.dumps(payload))
            _, _, identity = bounds.read_b1(folder, 0.15, inventory_hash)
            self.assertEqual(identity["candidate_sha256"], source["sha256"])
            with self.assertRaisesRegex(ValueError, "pinned Tenryu B0"):
                bounds.read_b1(folder, 0.15, "c" * 64)
            with raster.open("ab") as stream:
                stream.write(b"changed")
            with self.assertRaisesRegex(ValueError, "pinned B1 input"):
                bounds.read_b1(folder, 0.15, inventory_hash)

    @staticmethod
    def raster(stack, directory, name, values, threshold, *, before="a" * 64):
        path = Path(directory) / f"{name}.tif"
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            count=2,
            width=4,
            height=1,
            dtype="float32",
            nodata=-9999,
            crs="EPSG:6676",
            transform=from_origin(0, 10, 10, 10),
        ) as dataset:
            dataset.descriptions = ("nbr_loss", "candidate")
            dataset.write(np.asarray([values, values], dtype="float32").reshape(2, 1, 4))
            dataset.update_tags(
                result_kind="optical_disturbance_candidate",
                threshold=threshold,
                before_start="2020-04-15",
                before_end="2020-10-31",
                after_start="2021-04-15",
                after_end="2021-10-31",
                before_sha256=before,
                after_sha256="c" * 64,
            )
        return stack.enter_context(rasterio.open(path))
