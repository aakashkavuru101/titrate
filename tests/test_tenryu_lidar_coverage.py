import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

try:
    import numpy as np
    import rasterio
except ImportError as error:
    raise unittest.SkipTest("install the optical extra to test the LiDAR coverage") from error

import geopandas as gpd
from rasterio.transform import from_origin
from shapely.geometry import box

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check-tenryu-lidar-coverage.py"
spec = importlib.util.spec_from_file_location("check_tenryu_lidar_coverage", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

CRS = "EPSG:6676"
# Two adjoining 100 m sheets. The second has no heights in its right half.
INDEX = gpd.GeoDataFrame(
    {script.YEAR: ["2009", "2012", "欠測"]},
    geometry=[box(0, 0, 100, 100), box(100, 0, 150, 100), box(150, 0, 200, 100)],
    crs=CRS,
)


def stands(*boxes, **columns):
    size = len(boxes)
    values = {
        "source_key": [f"secret-{i}" for i in range(size)],
        "kind": ["lead"] * size,
        "supported": [True] * size,
        "drop_year": [2019] * size,
        "last_forest_year": [2018] * size,
    }
    return gpd.GeoDataFrame(values | columns, geometry=list(boxes), crs=CRS)


class TenryuLidarCoverageTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.sheets = []
        for number, height in enumerate((20.0, 5.0)):
            values = np.full((20, 20), height, "float32")
            if number:
                values[:, 10:] = -9999
            path = self.folder / f"{number}.tif"
            profile = {"driver": "GTiff", "width": 20, "height": 20, "count": 1}
            transform = from_origin(100 * number, 100, 5, 5)
            profile |= {"dtype": "float32", "nodata": -9999, "transform": transform}
            with rasterio.open(path, "w", **profile) as target:
                target.write(values, 1)
            sheet = rasterio.open(path)
            self.addCleanup(sheet.close)
            self.sheets.append(sheet)

    def test_measures_heights_and_rejects_missing_or_mixed_surveys(self):
        leads = stands(
            box(10, 10, 60, 60),  # One survey, full heights.
            box(155, 10, 195, 60),  # No survey.
            box(80, 10, 120, 60),  # Two survey years.
        )
        measured = script.measure(leads, self.sheets, INDEX)
        self.assertEqual(list(measured.covered), [True, False, False])
        self.assertEqual(measured.survey_year[0], 2009)
        self.assertEqual(measured.median_height_m[0], 20)
        self.assertEqual(list(measured.valid_share), [1, 0, 1])

    def test_counts_only_tall_stands_cleared_before_the_next_survey(self):
        leads = stands(
            box(10, 10, 60, 60),
            box(10, 10, 60, 60),
            box(105, 10, 145, 60),
            drop_year=[2020, 2021, 2020],
        )
        report = script.summarize(script.measure(leads, self.sheets, INDEX))
        self.assertEqual(report["supported_leads"]["covered"], 3)
        self.assertEqual(report["forest_measured_then_cleared_before_fy2021"]["stands"], 1)
        self.assertEqual(report["forest_measured_then_cleared_before_fy2021"]["area_ha"], 0.2)

    def test_refuses_archives_that_do_not_match_the_pinned_files(self):
        archive = self.folder / "sheet.zip"
        with ZipFile(archive, "w") as target:
            target.writestr("height.tif", b"changed")
        with self.assertRaisesRegex(ValueError, "pinned checksums"):
            script.run(self.folder / "leads.gpkg", [archive])

    def test_report_leaves_out_stand_keys_and_locations(self):
        measured = script.measure(stands(box(10, 10, 60, 60)), self.sheets, INDEX)
        report = json.dumps(script.summarize(measured))
        for private in ("secret", "geometry", "source_key", "bounds"):
            self.assertNotIn(private, report)


if __name__ == "__main__":
    unittest.main()
