import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import geopandas as gpd
from shapely.geometry import box, mapping

from forestcarbon.baseline import calculate
from forestcarbon.cli import main
from forestcarbon.contracts import Factors, Snapshot

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic"


def snapshot(date, *parts):
    return Snapshot.model_validate(
        {"schema_version": 1, "observed_at": date, "crs": "EPSG:6676", "parts": parts}
    )


def part(source_id, clip, volume, basis="m3_total"):
    return {
        "source_row_id": source_id,
        "stand_uid": "stand-a",
        "geometry": mapping(clip),
        "components": [{"species": "sugi", "age_years": 40, "volume": volume, "basis": basis}],
    }


class BaselineTest(unittest.TestCase):
    def setUp(self):
        self.factors = Factors.model_validate_json((FIXTURE / "factors.json").read_text())
        self.area = box(0, 0, 200, 100)

    def result(self, before, after):
        return calculate(before, after, self.factors, "EPSG:6676", 0.0)[0]

    def test_signed_change_and_units(self):
        before = snapshot("2024-03-31", part("before", self.area, 600))
        after = snapshot("2025-03-31", part("after", self.area, 50, "m3_per_ha"))
        result = self.result(before, after)
        self.assertAlmostEqual(result.c0_tc, 180)
        self.assertAlmostEqual(result.c1_tc, 30)
        self.assertAlmostEqual(result.delta_tc, -150)
        self.assertAlmostEqual(result.delta_co2_mass_t, -550)

    def test_zero_and_missing(self):
        before = snapshot("2024-03-31", part("before", self.area, 600))
        zero = self.result(before, snapshot("2025-03-31", part("zero", self.area, 0)))
        missing = self.result(before, snapshot("2025-03-31", part("null", self.area, None)))
        self.assertEqual(zero.c1_tc, 0)
        self.assertIsNone(missing.delta_tc)
        self.assertIn("missing_volume", missing.reasons)

    def test_touching_polygons_leave_only_areas_in_the_common_support(self):
        left, right = box(0, 0, 100, 100), box(100, 0, 200, 100)
        step = box(0, 0, 100, 100).union(box(100, 0, 150, 50))
        before = snapshot("2024-03-31", part("a", left, 300), part("b", right, 300))
        after = snapshot(
            "2025-03-31", part("c", step, 300), part("d", self.area.difference(step), 300)
        )
        result = self.result(before, after)
        self.assertIn(result.common_support["type"], {"Polygon", "MultiPolygon"})
        self.assertAlmostEqual(result.same_valid_area_ha, 2)
        self.assertAlmostEqual(result.c0_tc, 180)

    def test_split_merge_common_support(self):
        before = snapshot("2024-03-31", part("before", self.area, 600))
        after = snapshot(
            "2025-03-31",
            part("left", box(0, 0, 50, 100), 50, "m3_per_ha"),
            part("right", box(50, 0, 100, 100), 100, "m3_per_ha"),
        )
        result = self.result(before, after)
        self.assertAlmostEqual(result.same_valid_area_ha, 1)
        self.assertAlmostEqual(result.coverage, 0.5)
        self.assertAlmostEqual(result.c0_tc, 90)
        self.assertAlmostEqual(result.c1_tc, 22.5)

    def test_species_age_classes(self):
        source = self.factors.factors[0]
        factors = Factors(
            schema_version=1,
            version="test-age-classes",
            synthetic=True,
            factors=[
                source.model_copy(update={"max_age_years": 39, "carbon_fraction": 0.25}),
                source.model_copy(update={"min_age_years": 40}),
                source.model_copy(update={"species": "hinoki", "wood_density_mg_m3": 0.5}),
            ],
        )
        base = part("before", self.area, 100, "m3_per_ha")
        base["components"].append(
            {"species": "hinoki", "age_years": 40, "volume": 100, "basis": "m3_total"}
        )
        base["components"][0]["age_years"] = 39
        before = snapshot("2024-03-31", base)
        after = snapshot("2025-03-31", part("after", self.area, 100, "m3_per_ha"))
        result = calculate(before, after, factors, "EPSG:6676", 0)[0]
        self.assertAlmostEqual(result.c0_tc, 67.5)
        self.assertAlmostEqual(result.c1_tc, 60.0)

    def test_coverage_threshold_abstains(self):
        before = snapshot("2024-03-31", part("before", self.area, 600))
        after = snapshot("2025-03-31", part("after", box(0, 0, 100, 100), 50, "m3_per_ha"))
        result = calculate(before, after, self.factors, "EPSG:6676", 0.8)[0]
        self.assertEqual(result.status, "no_estimate")
        self.assertIsNone(result.c0_tc)
        self.assertIsNone(result.c1_tc)
        self.assertEqual(result.coverage, 0.5)
        self.assertIn("insufficient_coverage", result.reasons)

    def test_mixed_date_basis_is_rejected(self):
        before = snapshot("2024-03-31", part("before", self.area, 600))
        after = snapshot("2025-03-31", part("after", self.area, 600)).model_copy(
            update={"date_basis": "planning_snapshot"}
        )
        with self.assertRaisesRegex(ValueError, "dates cannot be combined"):
            self.result(before, after)

    def test_overlapping_inputs_are_rejected(self):
        before = snapshot(
            "2024-03-31",
            part("one", self.area, 600),
            part("two", box(50, 50, 150, 150), 200),
        )
        after = snapshot("2025-03-31", part("after", self.area, 100))
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.result(before, after)


class PipelineTest(unittest.TestCase):
    def test_hash_and_rights_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = json.loads((FIXTURE / "run.json").read_text())
            manifest = json.loads((FIXTURE / "sources.json").read_text())
            manifest["assets"][0]["rights"] = "unverified"
            (root / "sources.json").write_text(json.dumps(manifest))
            (root / "run.json").write_text(json.dumps(config))
            self.assertEqual(
                main(["fetch", str(root / "run.json"), "--import-dir", str(FIXTURE)]), 2
            )
            tampered = root / "tampered"
            tampered.mkdir()
            for asset in manifest["assets"]:
                (tampered / asset["filename"]).write_bytes(
                    (FIXTURE / asset["filename"]).read_bytes()
                )
            (tampered / manifest["assets"][0]["filename"]).write_text("{}")
            manifest["assets"][0]["rights"] = "synthetic"
            (root / "sources.json").write_text(json.dumps(manifest))
            self.assertEqual(
                main(["fetch", str(root / "run.json"), "--import-dir", str(tampered)]), 2
            )

    def test_recovers_corrupt_cache_and_rejects_stale_preparation(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = FIXTURE / "run.json"
            root = Path(tmp)
            args = [str(config), "--workspace", tmp]
            self.assertEqual(main(["fetch", *args, "--import-dir", str(FIXTURE)]), 0)
            cached = next((root / "cache").glob("*/before.json"))
            cached.write_text("{}")
            self.assertEqual(main(["prepare", *args]), 2)
            self.assertFalse((root / "prepared.json").exists())
            self.assertEqual(main(["fetch", *args, "--import-dir", str(FIXTURE)]), 0)
            self.assertEqual(main(["prepare", *args]), 0)
            prepared = root / "prepared.json"
            payload = json.loads(prepared.read_text())
            payload["before"]["parts"][0]["components"][0]["volume"] = 7
            prepared.write_text(json.dumps(payload))
            self.assertEqual(main(["estimate", *args]), 2)
            self.assertFalse((root / "estimate.json").exists())
            events = [json.loads(line) for line in (root / "events.jsonl").read_text().splitlines()]
            self.assertEqual(events[-1]["status"], "failed")

    def test_offline_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "run.json"
            for name in ("run.json", "sources.json"):
                (root / name).write_bytes((FIXTURE / name).read_bytes())
            gpkg = root / "estimates.gpkg"
            self.assertEqual(main(["fetch", str(config), "--import-dir", str(FIXTURE)]), 0)
            self.assertEqual(main(["prepare", str(config)]), 0)
            self.assertEqual(main(["estimate", str(config)]), 0)
            bundle = root / "work/estimate.json"
            checksum = hashlib.sha256(bundle.read_bytes()).hexdigest()
            self.assertEqual(main(["estimate", str(config)]), 0)
            self.assertEqual(hashlib.sha256(bundle.read_bytes()).hexdigest(), checksum)
            self.assertEqual(main(["export", str(config), "--output", str(gpkg)]), 0)
            estimates = gpd.read_file(gpkg, layer="estimates")
            self.assertEqual(estimates.loc[0, "status"], "experimental")
            self.assertAlmostEqual(estimates.loc[0, "delta_tC"], -150)
            self.assertEqual(estimates.crs.to_epsg(), 6676)
            result = json.loads(bundle.read_text())
            self.assertTrue(result["synthetic"])
            self.assertEqual(len(result["sources"]), 3)
