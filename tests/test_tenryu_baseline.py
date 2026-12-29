import json
import tempfile
import unittest
from pathlib import Path

import geopandas as gpd
from shapely.geometry import box, mapping

from forestcarbon.pipeline import Run, file_hash
from forestcarbon.tenryu_baseline import (
    PILOT_ASSETS,
    Review,
    prepare_handoff,
    review_template,
    run_scenario,
)

FACTORS = Path(__file__).resolve().parents[1] / "configs/factors/moe-table3-candidate.json"
ASSUMPTION = FACTORS.parents[1] / "assumptions/tenryu-b0-source-assumption.json"


def pilot_fixture(path):
    records = []
    for index, species in enumerate(("sugi", "hinoki")):
        start = index * 100
        data = {"species": species, "age_years": 30, "reported_area": 1, "reported_volume": 100}
        records.append(
            {
                "stand_uid": f"pilot-{species}",
                "source_key": [species, "0", "1"],
                "species": species,
                "before": data,
                "after": {**data, "reported_volume": 95},
                "common_geometry": mapping(box(start, 0, start + 100, 100)),
                "common_area_m2": 10_000,
            }
        )
    document = {
        "schema_version": 1,
        "status": "candidate_only",
        "crs": "EPSG:6676",
        "snapshot_dates": ["2024-03-31", "2025-03-31"],
        "volume_basis": None,
        "selection_rule": "synthetic fixture",
        "stands": records,
        "summary": {},
        "source_sha256": {name: "1" * 64 for name in PILOT_ASSETS},
    }
    path.write_text(json.dumps(document))


class TenryuBaselineTest(unittest.TestCase):
    def test_pending_review_blocks_handoff_without_creating_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate, review, output = root / "pilot.json", root / "review.json", root / "handoff"
            pilot_fixture(candidate)
            review.write_text(json.dumps(review_template(candidate, FACTORS)))
            with self.assertRaisesRegex(ValueError, "pending review"):
                prepare_handoff(candidate, FACTORS, review, output)
            self.assertFalse(output.exists())

    def test_reviewed_handoff_runs_with_planning_snapshot_dates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate, review, output = root / "pilot.json", root / "review.json", root / "handoff"
            pilot_fixture(candidate)
            decisions = review_template(candidate, FACTORS) | {
                "status": "approved",
                "volume_basis": "m3_total",
                "reviewer": "Synthetic test reviewer",
                "reviewed_at": "2026-12-29",
                "volume_evidence": "Synthetic total volume fixture",
                "coefficient_evidence": "Known-answer fixture with candidate coefficients",
                "coefficient_license_id": "CC0-1.0",
                "rights_evidence": "Synthetic test evidence only",
            }
            review.write_text(json.dumps(decisions))
            config = prepare_handoff(candidate, FACTORS, review, output)
            run = Run(config)
            run.fetch(output)
            run.prepare()
            bundle = json.loads(run.estimate().read_text())
            self.assertEqual(bundle["date_basis"], "planning_snapshot")
            self.assertAlmostEqual(bundle["estimates"][0]["delta_tC"], -1.29642)
            sources = json.loads((output / "sources.json").read_text())["assets"]
            before = next(source for source in sources if source["asset_id"] == "tenryu-before")
            self.assertEqual(before["snapshot_date"], "2024-03-31")
            self.assertIsNone(before["acquisition_start"])
            self.assertIn(file_hash(review), before["lineage"])
            self.assertNotIn("Synthetic test reviewer", json.dumps(bundle))
            self.assertEqual(bundle["estimates"][0]["event_class"], "unknown")
            target = output / "estimates.gpkg"
            run.export(target)
            exported = gpd.read_file(target, layer="estimates")
            self.assertEqual(set(exported["date_basis"]), {"planning_snapshot"})
            self.assertEqual(set(exported["event_class"]), {"unknown"})

    def test_source_assumption_runs_and_stays_labelled(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate, review, output = root / "pilot.json", root / "review.json", root / "handoff"
            pilot_fixture(candidate)
            decisions = json.loads(ASSUMPTION.read_text()) | {
                "candidate_sha256": file_hash(candidate)
            }
            review.write_text(json.dumps(decisions))
            run = Run(prepare_handoff(candidate, FACTORS, review, output))
            run.fetch(output)
            run.prepare()
            bundle = json.loads(run.estimate().read_text())
            self.assertEqual(bundle["review_status"], "source_assumption")
            self.assertAlmostEqual(bundle["estimates"][0]["delta_tC"], -1.29642)
            for source in bundle["sources"]:
                self.assertIn("forestry review open", source["rights_evidence"])
            target = output / "estimates.gpkg"
            run.export(target)
            exported = gpd.read_file(target, layer="estimates")
            self.assertEqual(set(exported["review_status"]), {"source_assumption"})

    def test_source_assumption_cannot_pass_as_a_review(self):
        record = json.loads(ASSUMPTION.read_text())
        Review.model_validate(record)
        for change in (
            {"reviewer": "Someone"},
            {"reviewed_at": "2026-12-29"},
            {"open_questions": []},
            {"volume_evidence": None},
            {"status": "approved"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Review.model_validate(record | change)

    def test_review_cannot_authorize_changed_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate, review, output = root / "pilot.json", root / "review.json", root / "handoff"
            pilot_fixture(candidate)
            decisions = review_template(candidate, FACTORS) | {
                "status": "approved",
                "volume_basis": "m3_total",
                "reviewer": "Synthetic test reviewer",
                "reviewed_at": "2026-12-29",
                "volume_evidence": "Synthetic evidence",
                "coefficient_evidence": "Synthetic evidence",
                "coefficient_license_id": "CC0-1.0",
                "rights_evidence": "Synthetic evidence",
            }
            review.write_text(json.dumps(decisions))
            candidate.write_text(candidate.read_text() + "\n")
            with self.assertRaisesRegex(ValueError, "does not match the reviewed"):
                prepare_handoff(candidate, FACTORS, review, output)
            self.assertFalse(output.exists())

    def test_scenario_is_reproducible_and_keeps_a_pending_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate, review = root / "pilot.json", root / "review.json"
            pilot_fixture(candidate)
            review.write_text(json.dumps(review_template(candidate, FACTORS)))
            digest = file_hash(review)
            first, second = root / "one", root / "two"
            for output in (first, second):
                run_scenario(candidate, FACTORS, review, output, assume_volume_basis="m3_total")
            self.assertEqual(
                (first / "scenario.json").read_bytes(), (second / "scenario.json").read_bytes()
            )
            self.assertEqual(file_hash(review), digest)
            report = json.loads((first / "scenario.json").read_text())
            self.assertEqual(report["review_status"], "pending")
            self.assertEqual(report["status"], "provisional_assumption")
            self.assertEqual(report["assumed_volume_basis"], "m3_total")
            self.assertAlmostEqual(report["totals"]["delta_tC"], -2.268735)
            self.assertFalse((first / "run.json").exists())
            exported = gpd.read_file(first / "scenario.gpkg", layer="scenario_estimates")
            self.assertEqual(set(exported["status"]), {"provisional_assumption"})
            self.assertEqual(set(exported["date_basis"]), {"planning_snapshot"})
            self.assertEqual(set(exported["event_class"]), {"unknown"})
            self.assertNotIn("source_key", exported.columns)
            with self.assertRaises(FileExistsError):
                run_scenario(candidate, FACTORS, review, first, assume_volume_basis="m3_total")
            with self.assertRaisesRegex(ValueError, "pending review"):
                prepare_handoff(candidate, FACTORS, review, root / "approved")

    def test_scenario_rejects_changed_inputs_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate, review, output = root / "pilot.json", root / "review.json", root / "scenario"
            pilot_fixture(candidate)
            review.write_text(json.dumps(review_template(candidate, FACTORS)))
            candidate.write_text(candidate.read_text() + "\n")
            with self.assertRaisesRegex(ValueError, "does not match the reviewed checksum"):
                run_scenario(candidate, FACTORS, review, output, assume_volume_basis="m3_total")
            self.assertFalse(output.exists())
