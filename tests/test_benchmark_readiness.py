"""Check benchmark gates and attach the real annual report on shared supports."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from forestcarbon.cli import main
from forestcarbon.pipeline import Run, file_hash

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic"


class BenchmarkReadinessTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        run = Run(FIXTURE / "run.json", self.root / "b0")
        run.fetch(FIXTURE)
        run.prepare()
        self.inventory = run.estimate()

    def benchmark(self, reference_options, *additional, name="benchmark.json"):
        output = self.root / name
        status = main(
            [
                "evaluate",
                "--estimate",
                str(self.inventory),
                "--output",
                str(output),
                *reference_options,
                *additional,
            ]
        )
        return status, json.loads(output.read_bytes()) if output.is_file() else None

    def reference(self, **updates):
        raw = json.loads((FIXTURE / "reference.json").read_bytes())
        raw["pairs"][0].update(updates)
        path = self.root / "reference.json"
        path.write_text(json.dumps(raw))
        source = json.loads((FIXTURE / "reference-source.json").read_bytes())
        source["sha256"] = file_hash(path)
        record = self.root / "reference-source.json"
        record.write_text(json.dumps(source))
        return ["--reference", str(path), "--reference-source", str(record)]

    def test_no_reference_writes_blocked_artifact(self):
        status, report = self.benchmark(["--reference-unavailable"])
        self.assertEqual(status, 2)
        self.assertEqual(report["status"], "blocked_reference_unavailable")
        self.assertIsNone(report["reference_sha256"])
        self.assertEqual(report["estimate_sha256"]["B0-inventory-v1"], file_hash(self.inventory))
        self.assertIsNone(report["models"]["B0-inventory-v1"]["delta_tC"])
        self.assertIsNone(report["models"]["B0-inventory-v1"]["coverage"])

    def test_unqualified_reference_reports_exclusions(self):
        status, report = self.benchmark(self.reference(independent=False))
        self.assertEqual(status, 2)
        self.assertEqual(report["status"], "blocked_no_eligible_pairs")
        self.assertEqual(report["reference_exclusions"], {"not_independent": 1})
        self.assertEqual(report["common_pair_count"], 0)

    def test_planning_dates_cannot_match_observed_dates(self):
        inventory = json.loads(self.inventory.read_bytes())
        inventory["date_basis"] = "planning_snapshot"
        self.inventory.write_text(json.dumps(inventory))
        status, report = self.benchmark(self.reference())
        self.assertEqual(status, 2)
        self.assertEqual(report["status"], "blocked_no_common_pairs")
        self.assertEqual(
            report["models"]["B0-inventory-v1"]["omissions"], {"non_observation_date_basis": 1}
        )

    def annual_and_disturbance(self):
        import test_disturbance
        import test_stock_comparator

        optical = test_disturbance.DisturbanceTest()
        optical.setUp()
        self.addCleanup(optical.doCleanups)
        optical.raster()
        self.assertEqual(optical.scenario(), 0)
        b1 = optical.root / "b1.json"
        comparator = test_stock_comparator.StockComparatorTest()
        comparator.setUp()
        self.addCleanup(comparator.doCleanups)
        self.assertEqual(comparator.compare(), 0)
        return b1, comparator.root / "b2.json"

    def test_b2_context_uses_common_scope_without_changing_accuracy(self):
        b1, annual = self.annual_and_disturbance()
        options = self.reference()
        status, primary = self.benchmark(options, "--estimate", str(b1))
        self.assertEqual(status, 0)
        status, combined = self.benchmark(
            options, "--estimate", str(b1), "--annual-comparison", str(annual), name="combined.json"
        )
        self.assertEqual(status, 0)
        context = combined.pop("annual_comparison")
        self.assertEqual(combined, primary)
        self.assertEqual(context["sha256"], file_hash(annual))
        self.assertEqual(context["common_pair_count"], 1)
        self.assertEqual(context["disagreement_with_b0_tC"]["bias"], 138.5)
        self.assertNotIn("stands", context)

        b1_data = json.loads(b1.read_bytes())
        b1_data["estimates"][0]["status"] = "no_estimate"
        b1.write_text(json.dumps(b1_data))
        status, blocked = self.benchmark(
            options, "--estimate", str(b1), "--annual-comparison", str(annual), name="blocked.json"
        )
        self.assertEqual(status, 2)
        self.assertEqual(blocked["annual_comparison"]["common_pair_count"], 0)
        self.assertIsNone(blocked["annual_comparison"]["disagreement_with_b0_tC"])

    def test_wrong_inventory_cannot_supply_annual_context(self):
        _, annual = self.annual_and_disturbance()
        self.inventory.write_bytes(self.inventory.read_bytes() + b"\n")
        status, report = self.benchmark(self.reference(), "--annual-comparison", str(annual))
        self.assertEqual(status, 2)
        self.assertIsNone(report)

    def test_inconsistent_annual_b0_change_is_rejected(self):
        _, annual = self.annual_and_disturbance()
        report = json.loads(annual.read_bytes())
        report["stands"][0]["b0_delta_tC"] = 90
        annual.write_text(json.dumps(report))
        status, output = self.benchmark(self.reference(), "--annual-comparison", str(annual))
        self.assertEqual(status, 2)
        self.assertIsNone(output)
