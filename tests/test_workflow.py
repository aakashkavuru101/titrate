"""Contracts for the local synthetic workflow."""

import fcntl
import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from forestcarbon.cli import main
from forestcarbon.pipeline import Run
from forestcarbon.workflow import run_workflow

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic"
HAS_ORCHESTRATION = find_spec("langgraph") is not None


class WorkflowBoundaryTests(unittest.TestCase):
    def test_rejects_non_synthetic_run(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            run = Run(FIXTURE / "run.json", root)
            run.config.synthetic = False
            with (
                patch("forestcarbon.workflow.Run", return_value=run),
                self.assertRaisesRegex(ValueError, "synthetic"),
            ):
                run_workflow(FIXTURE / "run.json", root, FIXTURE)
            self.assertFalse(root.exists())

    def test_rejects_missing_import_directory(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            with self.assertRaisesRegex(ValueError, "import directory"):
                run_workflow(FIXTURE / "run.json", root, root / "missing")
            self.assertFalse(root.exists())


@unittest.skipUnless(HAS_ORCHESTRATION, "requires the orchestration extra")
class WorkflowIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "graph"

    def run_graph(self, **kwargs):
        return run_workflow(FIXTURE / "run.json", self.root, FIXTURE, **kwargs)

    def test_cli_runs_workflow_with_external_tracing_disabled(self):
        from langsmith import utils

        original = Run.fetch

        def fetch(run, import_dir):
            self.assertFalse(utils.tracing_is_enabled())
            return original(run, import_dir)

        with (
            patch.dict("os.environ", {"LANGSMITH_TRACING": "true"}),
            patch.object(Run, "fetch", fetch),
        ):
            self.assertEqual(
                main(
                    [
                        "workflow",
                        str(FIXTURE / "run.json"),
                        "--workspace",
                        str(self.root),
                        "--import-dir",
                        str(FIXTURE),
                    ]
                ),
                0,
            )
        self.assertTrue((self.root / "estimate.json").is_file())

    def test_refuses_concurrent_writer(self):
        self.root.mkdir()
        with (self.root / ".workflow.lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(ValueError, "another workflow"):
                self.run_graph()
        self.assertFalse((self.root / "workflow.sqlite3").exists())

    def test_matches_manual_run_and_reopens_without_rerunning(self):
        estimate = self.run_graph()
        manual = Run(FIXTURE / "run.json", self.root.parent / "manual")
        manual.fetch(FIXTURE)
        manual.prepare()
        self.assertEqual(estimate.read_bytes(), manual.estimate().read_bytes())
        events = self.root / "events.jsonl"
        prior = events.read_bytes()
        self.assertEqual(self.run_graph(), estimate)
        self.assertEqual(events.read_bytes(), prior)
        self.assertTrue((self.root / "workflow.sqlite3").is_file())

    def test_resumes_after_interruption(self):
        with (
            patch.object(Run, "estimate", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.run_graph()
        self.assertTrue(self.run_graph().is_file())
        events = (self.root / "events.jsonl").read_text().splitlines()
        stages = [
            event["stage"] for event in map(json.loads, events) if event["status"] == "completed"
        ]
        self.assertEqual(stages, ["fetch", "prepare", "estimate"])

    def test_retries_transient_failures_at_most_once(self):
        with patch.object(Run, "fetch", side_effect=InterruptedError) as fetch:
            with self.assertRaises(InterruptedError):
                self.run_graph()
            self.assertEqual(fetch.call_count, 2)

    def test_does_not_retry_validation_failure(self):
        with patch.object(Run, "fetch", side_effect=ValueError("invalid source")) as fetch:
            with self.assertRaisesRegex(ValueError, "invalid source"):
                self.run_graph()
            self.assertEqual(fetch.call_count, 1)

    def test_rejects_changed_estimate_on_reopen(self):
        estimate = self.run_graph()
        estimate.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "estimate.*changed"):
            self.run_graph()

    def test_rejects_changed_run_identity(self):
        self.run_graph()
        with self.assertRaisesRegex(ValueError, "workflow identity"):
            self.run_graph(code_commit="a" * 40)
