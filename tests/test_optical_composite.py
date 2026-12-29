"""Known-answer and input-boundary tests for local optical compositing."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

try:
    import numpy as np
    import rasterio
except ModuleNotFoundError as error:
    if error.name not in {"numpy", "rasterio"}:
        raise
    raise unittest.SkipTest("install the optical extra to run raster tests") from error

from forestcarbon.cli import main
from forestcarbon.pipeline import file_hash


class OpticalCompositeTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest = self.root / "scenes.json"
        self.assets = []

    def scene(self, day, bands, *, origin=0):
        filename = f"{day}.tif"
        path = self.root / filename
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=4,
            height=1,
            count=3,
            dtype="float32",
            crs="EPSG:6676",
            transform=rasterio.Affine(20, 0, origin, 0, -20, 20),
        ) as dataset:
            dataset.write(np.asarray(bands, dtype="float32").reshape(3, 1, 4))
            dataset.descriptions = ("nir", "swir2", "valid")
        self.assets.append(
            {
                "asset_id": day,
                "filename": filename,
                "provider": "Titrate",
                "version": "1",
                "acquisition_start": day,
                "acquisition_end": day,
                "lineage": "Synthetic four-pixel observation",
                "attribution": "Titrate synthetic test",
                "license_id": "CC0-1.0",
                "rights": "synthetic",
                "allowed_uses": ["baseline"],
                "sha256": file_hash(path),
            }
        )

    def compose(self, year, name="composite.tif"):
        self.manifest.write_text(json.dumps({"schema_version": 1, "assets": self.assets}))
        return main(
            [
                "compose-optical",
                "--manifest",
                str(self.manifest),
                "--input-dir",
                str(self.root),
                "--start",
                f"{year}-07-01",
                "--end",
                f"{year}-07-31",
                "--min-observations",
                "2",
                "--output",
                str(self.root / name),
            ]
        )

    def before(self):
        self.scene("2024-07-03", [[0.7, 0.6, 0.6, 0.3], [0.1, 0.2, 0.2, 0.1], [1, 1, 0, 1]])
        self.scene("2024-07-19", [[0.5, 0.6, 0.6, 0.9], [0.3, 0.2, 0.2, 0.9], [1, 1, 0, 0]])

    def test_composite_replays_and_interoperates_with_screen(self):
        self.before()
        self.assertEqual(self.compose(2024, "before.tif"), 0)
        before = self.root / "before.tif"
        with rasterio.open(before) as dataset:
            np.testing.assert_allclose(dataset.read()[:2, 0, :2], [[0.6, 0.6], [0.2, 0.2]])
            np.testing.assert_array_equal(dataset.read(3), [[1, 1, 0, 0]])
            self.assertTrue(dataset.read(1, masked=True).mask[0, 2:].all())
            self.assertEqual(dataset.tags()["manifest_sha256"], file_hash(self.manifest))
            self.assertEqual(dataset.tags()["valid_pixels"], "2")
            self.assertEqual(dataset.tags(ns="IMAGE_STRUCTURE")["LAYOUT"], "COG")
        self.assertEqual(self.compose(2024, "replay.tif"), 0)
        self.assertEqual(file_hash(before), file_hash(self.root / "replay.tif"))

        self.assets.clear()
        self.scene("2025-07-04", [[0.2, 0.6, 0.6, 0.3], [0.6, 0.2, 0.2, 0.1], [1, 1, 0, 1]])
        self.scene("2025-07-24", [[0.2, 0.6, 0.61, 0.4], [0.6, 0.2, 0.2, 0.1], [1, 1, 0, 0]])
        self.assertEqual(self.compose(2025, "after.tif"), 0)
        output = self.root / "candidate.tif"
        self.assertEqual(
            main(
                [
                    "screen-optical",
                    "--before",
                    str(before),
                    "--after",
                    str(self.root / "after.tif"),
                    "--output",
                    str(output),
                    "--threshold",
                    "0.3",
                ]
            ),
            0,
        )
        with rasterio.open(output) as dataset:
            loss, candidate = dataset.read(masked=True)
            np.testing.assert_allclose(loss.compressed(), [1.0, 0.0], atol=1e-7)
            np.testing.assert_array_equal(candidate.compressed(), [1, 0])

    def test_rejects_changed_input_and_unapproved_source(self):
        self.before()
        self.assets[0]["rights"] = "unverified"
        self.assertEqual(self.compose(2024), 2)
        self.assets[0]["rights"] = "synthetic"
        with (self.root / self.assets[0]["filename"]).open("ab") as raster:
            raster.write(b"unexpected change")
        self.assertEqual(self.compose(2024), 2)
        self.assertFalse((self.root / "composite.tif").exists())

    def test_rejects_out_of_window_observation_and_misaligned_grid(self):
        self.before()
        self.assertEqual(self.compose(2025), 2)
        self.assets.pop()
        self.scene("2024-07-25", [[0.4] * 4, [0.3] * 4, [1] * 4], origin=20)
        self.assertEqual(self.compose(2024), 2)
        self.assertFalse((self.root / "composite.tif").exists())

    def test_rejects_duplicate_acquisition_day(self):
        self.before()
        for key in ("acquisition_start", "acquisition_end"):
            self.assets[1][key] = self.assets[0][key]
        self.assertEqual(self.compose(2024), 2)
        self.assertFalse((self.root / "composite.tif").exists())

    def test_rejects_undecoded_reflectance_and_unpinned_mask(self):
        self.before()
        path = self.root / self.assets[0]["filename"]
        with rasterio.open(path, "r+") as dataset:
            dataset.scales = (0.0001, 0.0001, 1)
        self.assets[0]["sha256"] = file_hash(path)
        self.assertEqual(self.compose(2024), 2)
        with rasterio.Env(GDAL_TIFF_INTERNAL_MASK="NO"), rasterio.open(path, "r+") as dataset:
            dataset.scales = (1, 1, 1)
            dataset.write_mask(np.full((1, 4), 255, dtype="uint8"))
        self.assertTrue(path.with_suffix(".tif.msk").is_file())
        self.assets[0]["sha256"] = file_hash(path)
        self.assertEqual(self.compose(2024), 2)
        self.assertFalse((self.root / "composite.tif").exists())

    def test_cloud_only_composite_keeps_zero_valid_support(self):
        self.scene("2024-07-03", [[0.6] * 4, [0.2] * 4, [0] * 4])
        self.scene("2024-07-19", [[0.5] * 4, [0.2] * 4, [0] * 4])
        self.assertEqual(self.compose(2024), 0)
        with rasterio.open(self.root / "composite.tif") as dataset:
            np.testing.assert_array_equal(dataset.read(3), [[0, 0, 0, 0]])
            self.assertTrue(dataset.read(1, masked=True).mask.all())
            self.assertEqual(dataset.tags()["valid_pixels"], "0")
