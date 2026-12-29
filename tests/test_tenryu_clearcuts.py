import importlib.util
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
    import rasterio
except ImportError as error:
    raise unittest.SkipTest("install the optical extra to test the clear-cut screen") from error

import geopandas as gpd
import httpx
import pandas as pd
from rasterio.transform import from_origin
from shapely.geometry import box

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/screen-tenryu-clearcuts.py"
spec = importlib.util.spec_from_file_location("screen_tenryu_clearcuts", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

CRS = "EPSG:6676"


def square(x, side=100):
    return [box(x, 0, x + side, side)]


class TenryuClearcutTest(unittest.TestCase):
    def test_pairs_young_stands_with_nearest_unchanged_old_stands(self):
        keys = {name: (name, "0", "1") for name in ("young", "far", "near", "moved", "small")}
        after = {
            keys["young"]: ("01", 3),
            keys["far"]: ("01", 60),
            keys["near"]: ("01", 60),
            keys["moved"]: ("01", 60),
            keys["small"]: ("01", 3),
        }
        before = {key: (species, age - 1) for key, (species, age) in after.items()}
        after_map = {
            keys["young"]: square(0),
            keys["far"]: square(900),
            keys["near"]: square(300),
            keys["moved"]: square(150),
            keys["small"]: square(2000, side=20),
        }
        before_map = after_map | {keys["moved"]: square(160)}
        stands = script.select(before, after, before_map, after_map)
        self.assertEqual(list(stands.kind), ["lead", "control"])
        self.assertEqual(list(stands.source_key), ["young/0/1", "near/0/1"])

    def test_scores_only_timed_and_sustained_drops(self):
        series = {
            "cleared": ("lead", 3, [0.7, 0.7, 0.2, 0.3]),
            "too_late": ("lead", 5, [0.7, 0.7, 0.2, 0.3]),
            "one_dark_year": ("lead", 3, [0.7, 0.7, 0.4, 0.7]),
            "control_a": ("control", 60, [0.7, 0.7, 0.7, 0.7]),
            "control_b": ("control", 60, [0.7, 0.7, 0.7, 0.7]),
            "control_c": ("control", 60, [0.7, 0.7, 0.7, 0.7]),
        }
        stands = gpd.GeoDataFrame(
            {"kind": [v[0] for v in series.values()], "age": [v[1] for v in series.values()]},
            geometry=[box(0, 0, 100, 100)] * len(series),
            index=list(series),
            crs=CRS,
        )
        season = [0, -0.3, 0, 0]  # A shift shared by every stand must not count as a loss.
        values = pd.DataFrame(
            [
                (name, 2020 + i, f"scene-{i}", nbr + season[i])
                for name, (_, _, nbrs) in series.items()
                for i, nbr in enumerate(nbrs)
            ],
            columns=["stand", "year", "scene", "nbr"],
        )
        scored = script.score(values, stands)
        self.assertEqual(list(scored.index[script.cleared(scored, 0.2)]), ["cleared"])
        self.assertAlmostEqual(scored.loc["cleared", "drop"], 0.5)
        report = script.summarize(scored)
        self.assertEqual(report["supported_by_drop_year"], {"2022": 1})
        self.assertEqual(report["by_cutoff"]["0.2"]["controls_flagged"], 0)

    def test_measures_clear_pixels_and_skips_cloudy_stands(self):
        with tempfile.TemporaryDirectory() as directory:
            bands = [np.full((20, 20), value, "uint16") for value in (3000, 1000, 4)]
            bands[2][:, 10:] = 9  # High-probability cloud.
            paths = []
            for index, band in enumerate(bands):
                paths.append(Path(directory) / f"{index}.tif")
                with rasterio.open(
                    paths[-1],
                    "w",
                    driver="GTiff",
                    width=20,
                    height=20,
                    count=1,
                    dtype="uint16",
                    crs=CRS,
                    transform=from_origin(0, 400, 20, 20),
                ) as target:
                    target.write(band, 1)
            shapes = gpd.GeoDataFrame(
                geometry=[box(20, 20, 120, 120), box(240, 20, 340, 120), box(390, 0, 500, 100)],
                index=["clear", "cloudy", "outside"],
                crs=CRS,
            )
            self.assertEqual(script.stand_nbr(paths, shapes), {"clear": 0.5})

    def test_refuses_scene_without_applied_offset(self):
        def respond(request):
            properties = {
                "s2:processing_baseline": "04.00",
                "earthsearch:boa_offset_applied": False,
            }
            return httpx.Response(200, json={"properties": properties, "assets": {}})

        with (
            httpx.Client(transport=httpx.MockTransport(respond)) as client,
            self.assertRaisesRegex(ValueError, "offset is not marked as applied"),
        ):
            script.scene_assets(client, "https://example.test/c", "scene")
