import unittest

from forestcarbon.evaluation import error_metrics, paired_improvement


class EvaluationTest(unittest.TestCase):
    def test_signed_errors(self):
        result = error_metrics([-3.0, 1.0])
        self.assertEqual(result["bias"], -1.0)
        self.assertEqual(result["mae"], 2.0)
        self.assertAlmostEqual(result["rmse"], 5.0**0.5)

    def test_resample_groups_and_use_shared_pairs(self):
        result = paired_improvement({"west": [2.0, 2.0], "east": [2.0]}, seed=9)
        self.assertEqual(result["independent_groups"], 2)
        self.assertEqual(result["mean_mae_improvement_tC"], 2.0)
        self.assertEqual(result["experimental_bootstrap_95pct_tC"], [2.0, 2.0])
        single = paired_improvement({"west": [1.0, 3.0]}, seed=9)
        self.assertIsNone(single["experimental_bootstrap_95pct_tC"])


class EvaluationWorkflowTest(unittest.TestCase):
    def test_evaluate_command_checks_reference_and_support(self):
        import hashlib
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from shapely.geometry import box, mapping
        from test_baseline import FIXTURE

        from forestcarbon.cli import main

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "run.json"
            for name in ("run.json", "sources.json"):
                (root / name).write_bytes((FIXTURE / name).read_bytes())
            self.assertEqual(main(["fetch", str(config), "--import-dir", str(FIXTURE)]), 0)
            self.assertEqual(main(["prepare", str(config)]), 0)
            self.assertEqual(main(["estimate", str(config)]), 0)
            reference = root / "reference.json"
            reference_data = {
                "schema_version": 1,
                "crs": "EPSG:6676",
                "synthetic": True,
                "pool": "living_aboveground",
                "pairs": [
                    {
                        "reference_id": "synthetic-a",
                        "stand_uid": "stand-a",
                        "group": "group-a",
                        "split": "test",
                        "basis": "synthetic",
                        "independent": True,
                        "event_class": "unknown",
                        "t0": "2024-03-31",
                        "t1": "2025-03-31",
                        "geometry": mapping(box(0, 0, 200, 100)),
                        "c0_tc": 180,
                        "c1_tc": 25,
                    }
                ],
            }
            source = root / "reference-source.json"
            source_data = {
                "asset_id": "synthetic-reference",
                "filename": reference.name,
                "provider": "test fixture",
                "version": "v1",
                "lineage": "generated",
                "attribution": "Titrate fixture",
                "license_id": "CC0-1.0",
                "rights": "synthetic",
                "allowed_uses": ["benchmark"],
            }

            def write_reference():
                reference.write_text(json.dumps(reference_data))
                source_data["sha256"] = hashlib.sha256(reference.read_bytes()).hexdigest()
                source.write_text(json.dumps(source_data))

            write_reference()
            output = root / "metrics.json"
            arguments = [
                "evaluate",
                "--reference",
                str(reference),
                "--reference-source",
                str(source),
                "--estimate",
                str(root / "work/estimate.json"),
                "--output",
            ]
            self.assertEqual(main(arguments + [str(output)]), 0)
            report = json.loads(output.read_text())
            self.assertTrue(report["synthetic"])
            self.assertAlmostEqual(report["models"]["B0-inventory-v1"]["delta_tC"]["bias"], 5)
            self.assertEqual(
                len(report["model_provenance"]["B0-inventory-v1"]["dataset_manifest_sha256"]), 64
            )
            tracking_output = root / "tracked.json"
            with patch(
                "forestcarbon.cli.log_benchmark", side_effect=OSError("tracker unavailable")
            ):
                self.assertEqual(
                    main(
                        arguments + [str(tracking_output), "--mlflow-dir", str(root / "tracking")]
                    ),
                    0,
                )
            self.assertEqual(output.read_bytes(), tracking_output.read_bytes())
            reference_data["pairs"][0]["geometry"] = mapping(box(0, 0, 180, 100))
            write_reference()
            blocked = root / "blocked.json"
            self.assertEqual(main(arguments + [str(blocked)]), 2)
            self.assertEqual(json.loads(blocked.read_text())["status"], "blocked_no_common_pairs")
