import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock, patch

from forestcarbon.pipeline import file_hash
from forestcarbon.tracking import local_client, log_benchmark


def report_fixture(path):
    report = {
        "reference_sha256": "1" * 64,
        "synthetic": True,
        "status": "experimental",
        "code_commit": "2" * 40,
        "reference_pair_count": 1,
        "eligible_test_pair_count": 1,
        "common_pair_count": 1,
        "common_group_count": 1,
        "model_provenance": {
            "baseline": {"run_id": "3" * 64, "dataset_manifest_sha256": "4" * 64},
        },
        "models": {
            "baseline": {
                "coverage": 1.0,
                "C0_tC": None,
                "C1_tC": None,
                "delta_tC": {"bias": -2.0, "mae": 2.0, "count": 1},
                "delta_tC_ha": None,
            },
        },
    }
    path.write_text(json.dumps(report))
    return report


class TrackingTest(unittest.TestCase):
    def test_sends_only_local_reference_tags_and_aggregate_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            report_path = root / "report.json"
            report = report_fixture(report_path)
            client = Mock()
            client.get_experiment_by_name.return_value = None
            client.create_experiment.return_value = "1"
            client.create_run.return_value.info.run_id = "run-one"
            client.create_run.return_value.info.artifact_uri = (
                root / "artifacts/run-one/artifacts"
            ).as_uri()
            with patch("forestcarbon.tracking.local_client", return_value=client):
                self.assertEqual(
                    log_benchmark(root, report, report_path, file_hash(report_path)), "run-one"
                )
            tags = client.create_run.call_args.kwargs["tags"]
            self.assertEqual(tags["titrate.report_sha256"], file_hash(report_path))
            self.assertEqual(tags["titrate.code_commit"], "2" * 40)
            self.assertEqual(tags["titrate.model.0.dataset_manifest_sha256"], "4" * 64)
            client.log_metric.assert_any_call(
                "run-one", "model.0.delta_tC.bias", -2.0, synchronous=True
            )
            client.log_artifact.assert_called_once_with("run-one", str(report_path))
            client.set_terminated.assert_called_once_with("run-one", status="FINISHED")

    def test_tracks_blocked_benchmark_without_inventing_reference_or_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            report_path = root / "blocked.json"
            report = report_fixture(report_path)
            report.update(
                reference_sha256=None,
                status="blocked_reference_unavailable",
                reference_pair_count=0,
                eligible_test_pair_count=0,
                common_pair_count=0,
                common_group_count=0,
            )
            report["models"]["baseline"].update(coverage=None, delta_tC=None)
            report_path.write_text(json.dumps(report))
            client = Mock()
            client.get_experiment_by_name.return_value = None
            client.create_experiment.return_value = "1"
            client.create_run.return_value.info.run_id = "run-blocked"
            client.create_run.return_value.info.artifact_uri = (
                root / "artifacts/run-blocked/artifacts"
            ).as_uri()
            with patch("forestcarbon.tracking.local_client", return_value=client):
                self.assertEqual(
                    log_benchmark(root, report, report_path, file_hash(report_path)), "run-blocked"
                )
            tags = client.create_run.call_args.kwargs["tags"]
            self.assertNotIn("titrate.reference_sha256", tags)
            self.assertEqual(tags["titrate.scientific_status"], "blocked_reference_unavailable")
            self.assertEqual(client.log_metric.call_count, 4)
            client.log_artifact.assert_called_once_with("run-blocked", str(report_path))

    def test_rejects_existing_remote_artifact_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = root / "report.json"
            report = report_fixture(report_path)
            client = Mock()
            client.get_experiment_by_name.return_value.artifact_location = (
                "https://example.invalid/"
            )
            with (
                patch("forestcarbon.tracking.local_client", return_value=client),
                self.assertRaisesRegex(ValueError, "local artifact directory"),
            ):
                log_benchmark(root, report, report_path, file_hash(report_path))
            client.create_run.assert_not_called()

    @unittest.skipUnless(find_spec("mlflow"), "MLflow tracking extra is absent")
    def test_mlflow_round_trip_in_sqlite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            report_path = root / "report.json"
            report = report_fixture(report_path)
            digest = file_hash(report_path)
            run_id = log_benchmark(root, report, report_path, digest)
            client = local_client(root)
            tracked = client.get_run(run_id)
            self.assertEqual(tracked.info.status, "FINISHED")
            self.assertEqual(tracked.data.tags["titrate.report_sha256"], digest)
            self.assertEqual(tracked.data.metrics["model.0.delta_tC.bias"], -2.0)
            self.assertEqual(
                file_hash(root / "artifacts" / run_id / "artifacts" / "report.json"), digest
            )
