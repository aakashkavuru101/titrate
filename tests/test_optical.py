import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
    import rasterio
except ModuleNotFoundError as error:
    if error.name not in {"numpy", "rasterio"}:
        raise
    raise unittest.SkipTest("install the optical extra to run raster tests") from error

from forestcarbon.optical import screen


class OpticalTest(unittest.TestCase):
    def test_difference_and_mask_survive_cog_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before, after = root / "before.tif", root / "after.tif"
            meta = {
                "driver": "GTiff",
                "width": 3,
                "height": 1,
                "count": 3,
                "dtype": "float32",
                "crs": "EPSG:6676",
                "transform": rasterio.Affine(20, 0, 0, 0, -20, 20),
            }
            for path, year, data in (
                (before, 2024, [[0.6, 0.6, 0.6], [0.2, 0.2, 0.2], [1, 1, 1]]),
                (after, 2025, [[0.2, 0.6, 0.2], [0.6, 0.2, 0.6], [1, 1, 0]]),
            ):
                with rasterio.open(path, "w", **meta) as dataset:
                    dataset.write(np.array(data, dtype="float32").reshape(3, 1, 3))
                    dataset.update_tags(
                        observation_start=f"{year}-07-01", observation_end=f"{year}-07-31"
                    )
                    for index, label in enumerate(("nir", "swir2", "valid"), 1):
                        dataset.set_band_description(index, label)
            output = root / "candidates.tif"
            screen(before, after, output, 0.3)
            with rasterio.open(output) as dataset:
                loss, candidates = dataset.read(masked=True)
                np.testing.assert_allclose(loss.compressed(), [1.0, 0.0])
                np.testing.assert_array_equal(candidates.compressed(), [1.0, 0.0])
                self.assertTrue(loss.mask[0, 2])
                self.assertEqual(dataset.tags(ns="IMAGE_STRUCTURE")["LAYOUT"], "COG")
                self.assertEqual(dataset.tags()["result_kind"], "optical_disturbance_candidate")
            with self.assertRaisesRegex(ValueError, "nonoverlapping"):
                screen(after, before, root / "wrong.tif", 0.3)
