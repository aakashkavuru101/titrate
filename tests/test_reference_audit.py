"""Exercise reviewed reference locking and the benchmark handoff."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from shapely.geometry import box, mapping

from forestcarbon.cli import main
from forestcarbon.pipeline import Run, file_hash

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic"


class ReferenceAuditTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.reference = self.root / "reference.json"
        self.source = self.root / "source.json"
        self.review = self.root / "review.json"
        self.audit = self.root / "audit.json"
        self.references = json.loads((FIXTURE / "reference.json").read_bytes())
        self.evidence = {
            "spatial_support": "Synthetic same-polygon comparison",
            "measurement_dates": "Synthetic observation dates",
            "biomass_conversion": "Synthetic stock values in tC",
            "independence": "Synthetic fixture is separate from supplied inventory inputs",
            "reuse_rights": "Synthetic CC0 fixture",
        }
        self.entries = [
            {"reference_id": "synthetic-test-a", "decision": "accepted", "evidence": self.evidence}
        ]

    def write_inputs(self, task="stock_change", *, reviewed_hash=None):
        self.reference.write_text(json.dumps(self.references))
        source = json.loads((FIXTURE / "reference-source.json").read_bytes())
        source["sha256"] = file_hash(self.reference)
        self.source.write_text(json.dumps(source))
        self.review.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "task": task,
                    "reference_sha256": reviewed_hash or source["sha256"],
                    "reviewer": "Synthetic reviewer",
                    "decisions": self.entries,
                }
            )
        )

    def audit_command(self):
        return main(
            [
                "audit-references",
                "--reference",
                str(self.reference),
                "--reference-source",
                str(self.source),
                "--review",
                str(self.review),
                "--output",
                str(self.audit),
            ]
        )

    def evaluate(self):
        run = Run(FIXTURE / "run.json", self.root / "workspace")
        run.fetch(FIXTURE)
        run.prepare()
        path = self.root / "benchmark.json"
        status = main(
            [
                "evaluate",
                "--reference",
                str(self.reference),
                "--reference-source",
                str(self.source),
                "--reference-audit",
                str(self.audit),
                "--estimate",
                str(run.estimate()),
                "--output",
                str(path),
            ]
        )
        return status, json.loads(path.read_bytes()) if path.is_file() else None

    def test_freezes_reviewed_pair_and_tracks_audit_fingerprint(self):
        self.write_inputs()
        self.assertEqual(self.audit_command(), 0)
        report = json.loads(self.audit.read_bytes())
        self.assertEqual(report["accepted_reference_ids"], ["synthetic-test-a"])
        self.assertEqual(report["reference_sha256"], file_hash(self.reference))
        self.assertEqual(report["review_sha256"], file_hash(self.review))
        self.assertEqual(self.audit_command(), 0)
        status, benchmark = self.evaluate()
        self.assertEqual(status, 0)
        self.assertEqual(benchmark["common_pair_count"], 1)
        self.assertEqual(benchmark["reference_audit"]["sha256"], file_hash(self.audit))
        self.assertNotIn("accepted_reference_ids", benchmark["reference_audit"])

    def test_pending_or_unreviewed_pairs_do_not_enter_benchmark(self):
        self.entries[0]["decision"] = "pending"
        self.write_inputs()
        self.assertEqual(self.audit_command(), 2)
        report = json.loads(self.audit.read_bytes())
        self.assertEqual(report["status"], "blocked_no_accepted_pairs")
        self.assertEqual(report["accepted_reference_ids"], [])
        status, benchmark = self.evaluate()
        self.assertEqual(status, 2)
        self.assertEqual(benchmark["reference_exclusions"], {"outside_reference_audit": 1})

    def test_harvest_task_requires_a_verified_harvest(self):
        self.references["pairs"][0]["event_class"] = "no_change"
        self.evidence["event"] = "Synthetic no-change field record"
        self.write_inputs(task="harvest_loss")
        self.assertEqual(self.audit_command(), 2)
        self.assertEqual(json.loads(self.audit.read_bytes())["status"], "blocked_no_harvest_pairs")
        status, benchmark = self.evaluate()
        self.assertEqual(status, 2)
        self.assertEqual(benchmark["common_pair_count"], 0)

    def test_bounded_harvest_pair_can_be_frozen(self):
        self.references["pairs"][0].update(
            event_class="thinning",
            event_start="2024-07-08",
            event_end="2024-07-11",
            event_evidence="Synthetic verified execution interval",
        )
        self.evidence["event"] = "Synthetic reviewed thinning evidence"
        self.write_inputs(task="harvest_loss")
        self.assertEqual(self.audit_command(), 0)
        audit = json.loads(self.audit.read_bytes())
        self.assertEqual(audit["event_counts"], {"thinning": 1})
        self.assertEqual(audit["accepted_groups"], 1)
        status, output = self.evaluate()
        self.assertEqual(status, 0)
        self.assertEqual(
            output["models"]["B0-inventory-v1"]["delta_tC_by_event"]["thinning"]["count"], 1
        )

    def test_review_and_audit_are_bound_to_exact_reference_bytes(self):
        self.write_inputs(reviewed_hash="0" * 64)
        self.assertEqual(self.audit_command(), 2)
        self.assertFalse(self.audit.exists())
        self.write_inputs()
        self.assertEqual(self.audit_command(), 0)
        self.references["pairs"][0]["c1_tc"] = 24
        self.write_inputs()
        status, benchmark = self.evaluate()
        self.assertEqual(status, 2)
        self.assertIsNone(benchmark)

    def test_spatial_overlap_crossing_splits_is_rejected(self):
        pair = self.references["pairs"][0].copy()
        pair.update(
            reference_id="train-plot",
            stand_uid="train-stand",
            group="train-group",
            split="train",
            geometry=mapping(box(190, 0, 210, 100)),
        )
        self.references["pairs"].append(pair)
        self.write_inputs()
        self.assertEqual(self.audit_command(), 2)
        self.assertFalse(self.audit.exists())

    def test_accepted_review_requires_complete_evidence(self):
        self.evidence.pop("biomass_conversion")
        self.write_inputs()
        self.assertEqual(self.audit_command(), 2)
        self.assertFalse(self.audit.exists())
