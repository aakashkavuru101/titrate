# Scientific observability phase

[日本語](scientific-observability.ja.md)

## Batches and tasks

| Batch | Tasks |
| --- | --- |
| 1. Run identity | 1. Fingerprint the selected source manifest independently of invocation location. 2. Correlate run, source, engine, model and optional commit identities. |
| 2. Local OTel | 3. Instrument pipeline, geospatial and computation stages. 4. Add opt-in local span export with a redacted failure boundary. 5. Test deterministic outputs and offline fallback. |
| 3. Scientific tracking | 6. Write benchmark provenance and a reproducible synthetic reference fixture. 7. Log aggregate metrics and artifacts to local MLflow. 8. Verify both SDK integrations and add CI coverage. |

## Acceptance criteria

- AC1: Traces correlate through a run and preserve byte-identical estimate output.
- AC2: A tracing or tracking failure leaves the original scientific result or error available.
- AC3: Track benchmark metrics and evidence in the workspace and reject remote artifact destinations.
- AC4: Verify both SDK integrations with actual dependencies and report any unavailable checks.

## Test evidence

- AC1: `test_observability.ObservabilityTest.test_trace_correlates_stages_without_changing_estimate`
- AC1: `test_observability.ObservabilityTest.test_manifest_fingerprint_ignores_manifest_order`
- AC2: `test_observability.ObservabilityTest.test_tracing_failure_preserves_scientific_failure_and_redacts_message`
- AC2: `test_evaluation.EvaluationWorkflowTest.test_evaluate_command_checks_reference_and_support`
- AC3: `test_tracking.TrackingTest.test_sends_only_local_reference_tags_and_aggregate_report`
- AC3: `test_tracking.TrackingTest.test_rejects_existing_remote_artifact_destination`
- AC4: `test_observability.ObservabilityTest.test_cli_exports_local_spans_with_parent_correlation`
- AC4: `test_tracking.TrackingTest.test_mlflow_round_trip_in_sqlite`

## Verification boundary

The default installation and offline fallback require neither dependency. The opt-in
CI job installs both SDKs and checks the real-export paths that are skipped when the
packages are unavailable. The benchmark fixture exercises instrumentation and tracking.
It supplies no evidence of Tenryu harvest-change accuracy.
