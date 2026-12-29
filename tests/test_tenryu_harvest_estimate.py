import importlib.util
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

try:
    import numpy as np
    import rasterio
except ImportError as error:
    raise unittest.SkipTest("install the optical extra to test the harvest estimate") from error

import geopandas as gpd
import pandas as pd
from rasterio.transform import from_origin
from shapely.geometry import box, shape

from forestcarbon.baseline import calculate
from forestcarbon.contracts import Factors

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/estimate-tenryu-clearcuts.py"
spec = importlib.util.spec_from_file_location("estimate_tenryu_clearcuts", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def register(*rows):
    return pd.DataFrame(rows, columns=["KEY1", "species", "林齢", "面積", "材積"])


class TenryuHarvestEstimateTest(unittest.TestCase):
    def test_turns_register_totals_into_per_hectare_components(self):
        components = script.register_components(
            register(
                ("mixed", "ｽｷﾞ", "60", "1.0", "600"),
                ("mixed", "ﾋﾉｷ", "60", "1.0", "400"),
                ("coded", "02", "50", "0.5", "200"),
                ("larch", "ｶﾗﾏﾂ", "80", "1.0", "300"),
                ("empty", "ｽｷﾞ", "", "0", ""),
            )
        )
        mixed = [(c.species, c.volume, c.basis) for c in components["mixed"]]
        self.assertEqual(mixed, [("sugi", 300, "m3_per_ha"), ("hinoki", 200, "m3_per_ha")])
        self.assertEqual(components["coded"][0].volume, 400)
        self.assertEqual(components["larch"][0].species, "unsupported")
        self.assertEqual(components["empty"], [])

    def test_compares_a_new_stand_with_the_larger_stand_it_was_cut_from(self):
        stands = gpd.GeoDataFrame(geometry=[box(0, 0, 100, 100)], index=["s"], crs=script.GRID_CRS)
        old = script.register_components(register(("old", "ｽｷﾞ", "60", "4", "2400")))
        new = script.register_components(register(("new", "ｽｷﾞ", "2", "1", "6")))
        before = script.snapshot(date(2019, 3, 31), stands, {"old": box(0, 0, 200, 200)}, old)
        after = script.snapshot(
            # Two polygons that overlap slightly, as adjoining map polygons can.
            date(2021, 3, 31),
            stands,
            {"new": box(0, 0, 60, 100), "new2": box(59.9999, 0, 100, 100)},
            new | {"new2": new["new"]},
        )
        factors = Factors.model_validate_json(script.FACTORS.read_bytes())
        (row,) = calculate(before, after, factors, script.GRID_CRS, script.MIN_COVERAGE)
        self.assertAlmostEqual(row.c0_tc, 600 * 0.194463, places=2)
        self.assertAlmostEqual(row.c1_tc, 6 * 0.248217, places=2)
        self.assertAlmostEqual(sum(shape(p.geometry).area for p in after.parts), 1e4, delta=1)

    def test_reads_clear_reflectance_and_merges_one_day(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name, values in (("nir", [[3000, 3000]]), ("swir", [[1000, 0]]), ("scl", [[4, 5]])):
                paths.append(Path(folder, f"{name}.tif"))
                with rasterio.open(
                    paths[-1], "w", driver="GTiff", width=2, height=1, count=1, dtype="uint16",
                    crs=script.GRID_CRS, transform=from_origin(0, 20, 20, 20),
                ) as target:  # fmt: skip
                    target.write(np.array([values], "uint16"))
            grid = from_origin(0, 20, 20, 20), (1, 3)
            tile = script.read_scene(paths, *grid)
            np.testing.assert_allclose(tile[:2, 0, 0], [0.3, 0.1], rtol=1e-6)
            self.assertEqual(tile[2].tolist(), [[1, 0, 0]])  # No data in cells 2 and 3.
            with self.assertRaisesRegex(ValueError, "not aligned"):
                script.read_scene(paths, from_origin(7, 20, 20, 20), (1, 3))

            other = np.ones((3, 1, 3), "float32")
            script.day_image(Path(folder, "day.tif"), [tile, other], *grid)
            with rasterio.open(Path(folder, "day.tif")) as merged:
                self.assertEqual(merged.descriptions, script.BANDS)
                np.testing.assert_allclose(merged.read(1), [[0.3, 1, 1]], rtol=1e-6)

    def test_report_holds_group_totals_without_stand_records(self):
        rows = {
            "lead-secret": ("lead", 1.0, 100.0, 2.0, -90.0, ""),
            "lead-hidden": ("lead", 1.0, np.nan, np.nan, np.nan, "unsupported_factor"),
            "control-secret": ("control", 2.0, 200.0, 4.0, 0.0, ""),
        }
        results = pd.DataFrame.from_dict(
            rows,
            orient="index",
            columns=["kind", "area_ha", "before_tc", "change_tc", "satellite_0.2", "why"],
        )
        results["satellite_0.15"] = results["satellite_0.3"] = results["satellite_0.2"]
        report = script.summarize(results)
        self.assertEqual(report["lead"]["estimated"], 1)
        self.assertEqual(report["lead"]["register_shows_growth"], 1)
        self.assertEqual(report["lead"]["satellite_shows_half_lost"], 1)
        self.assertEqual(report["lead"]["satellite_loss_share"]["0.2"], 0.9)
        self.assertEqual(report["lead"]["not_estimated"], {"unsupported_factor": 1})
        self.assertEqual(report["control"]["satellite_change_tc"]["0.2"], 0)
        self.assertNotRegex(json.dumps(report), "secret|hidden|geometry")

    def test_refuses_a_changed_register_file(self):
        with tempfile.TemporaryDirectory() as folder:
            for item in json.loads(script.HISTORY.read_text())["files"]:
                Path(folder, item["file"]).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "differs from the pinned file"):
                script.check_history(Path(folder), Path(folder))


if __name__ == "__main__":
    unittest.main()
