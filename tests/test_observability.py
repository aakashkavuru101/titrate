import contextlib
import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock

from test_baseline import FIXTURE

from forestcarbon.cli import main
from forestcarbon.observability import Trace, manifest_hash
from forestcarbon.pipeline import Run


class ObservabilityTest(unittest.TestCase):
    def test_trace_correlates_stages_without_changing_estimate(self):
        tracer = Mock()
        span = Mock()
        span.get_span_context.return_value.is_valid = True
        span.get_span_context.return_value.trace_id = 0x42
        tracer.start_as_current_span.side_effect = lambda *args, **kwargs: contextlib.nullcontext(
            span
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plain = Run(FIXTURE / "run.json", root / "plain")
            traced = Run(FIXTURE / "run.json", root / "traced", tracer=tracer, code_commit="1" * 40)
            for run in (plain, traced):
                run.fetch(FIXTURE)
                run.prepare()
                run.estimate()
            self.assertEqual(plain.run_id, traced.run_id)
            self.assertEqual(
                (plain.root / "estimate.json").read_bytes(),
                (traced.root / "estimate.json").read_bytes(),
            )
            events = [
                json.loads(line) for line in (traced.root / "events.jsonl").read_text().splitlines()
            ]
            self.assertEqual(events[-1]["dataset_manifest_sha256"], traced.dataset_manifest_sha256)
            self.assertEqual(events[-1]["trace_id"], f"{0x42:032x}")
            self.assertGreaterEqual(events[-1]["duration_seconds"], 0)
            self.assertEqual(events[-1]["code_commit"], "1" * 40)
        calls = tracer.start_as_current_span.call_args_list
        self.assertIn("titrate.geospatial", [call.args[0] for call in calls])
        self.assertTrue(all(call.kwargs["record_exception"] is False for call in calls))
        self.assertNotIn(str(FIXTURE), str(calls))

    def test_tracing_failure_preserves_scientific_failure_and_redacts_message(self):
        tracer = Mock()

        @contextlib.contextmanager
        def broken_span(*args, **kwargs):
            yield None
            raise OSError("unavailable exporter")

        tracer.start_as_current_span.side_effect = broken_span
        with (
            self.assertRaisesRegex(ValueError, "sensitive path"),
            Trace(tracer).span("estimate", {"titrate.run_id": "fixture"}),
        ):
            raise ValueError("sensitive path")

    def test_manifest_fingerprint_ignores_manifest_order(self):
        assets = json.loads((FIXTURE / "sources.json").read_text())["assets"]
        self.assertEqual(manifest_hash(assets), manifest_hash(list(reversed(assets))))

    @unittest.skipUnless(
        find_spec("opentelemetry") and find_spec("opentelemetry.sdk"),
        "OpenTelemetry SDK extra is absent",
    )
    def test_cli_exports_local_spans_with_parent_correlation(self):
        with tempfile.TemporaryDirectory() as directory:
            args = [str(FIXTURE / "run.json"), "--workspace", directory, "--trace"]
            self.assertEqual(main(["fetch", *args, "--import-dir", str(FIXTURE)]), 0)
            self.assertEqual(main(["prepare", *args]), 0)
            self.assertEqual(main(["estimate", *args]), 0)
            workspace = Path(directory)
            spans = [
                json.loads(row) for row in (workspace / "spans.jsonl").read_text().splitlines()
            ]
            by_name = {span["name"]: span for span in spans}
            parent = by_name["titrate.estimate"]
            self.assertEqual(
                by_name["titrate.geospatial"]["parent_id"], parent["context"]["span_id"]
            )
            final = json.loads((workspace / "events.jsonl").read_text().splitlines()[-1])
            self.assertEqual(parent["context"]["trace_id"].removeprefix("0x"), final["trace_id"])
