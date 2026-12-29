# M2 P4 · Benchmark readiness

[日本語](benchmark-readiness.ja.md)

This phase completes the comparison workflow in product specification P1-02. It records which exact-date paired observations support B0/B1 scoring and which of the same stand intervals also have B2 annual context.

| Batch | Tasks |
| --- | --- |
| 1. Benchmark gates | 1. Define a blocked result for unavailable independent references. 2. Count held-out reference exclusions and prevent planning snapshots from matching observation intervals. |
| 2. Common scope and lineage | 3. Validate that an optional B2 report uses the exact B0 bundle supplied first. 4. Attach aggregate B2 disagreement only on the exact-date models' shared, held-out stand intervals. 5. Preserve artifact checksums and record blocked reports in local MLflow when requested. |
| 3. Verification and operation | 6. Test unavailable, ineligible, incompatible and common-scope inputs. 7. Document the CLI, reporting rules and model-training gate in both languages. |

## Acceptance criteria

- AC1: Return exit code 2 and save a blocked benchmark when references are unavailable, unqualified, or unmatched. Never score planning snapshot dates as observed endpoints. Leave metrics undefined where reference data are missing.
- AC2: Attach B2 only when its pinned inventory and data class match the benchmark. Use the shared eligible set from the exact-date models and publish aggregate B2–B0 disagreement at annual precision. B2 attachment must leave the exact-date scores identical.
- AC3: Keep reference, estimate and B2 SHA-256 fingerprints in the local benchmark report. Keep blocked reports trackable without a fake reference hash or numeric coverage value.

## Test evidence

- AC1: `test_benchmark_readiness.BenchmarkReadinessTest.test_no_reference_writes_blocked_artifact`
- AC1: `test_benchmark_readiness.BenchmarkReadinessTest.test_unqualified_reference_reports_exclusions`
- AC1: `test_benchmark_readiness.BenchmarkReadinessTest.test_planning_dates_cannot_match_observed_dates`
- AC1: `test_evaluation.EvaluationWorkflowTest.test_evaluate_command_checks_reference_and_support`
- AC2: `test_benchmark_readiness.BenchmarkReadinessTest.test_b2_context_uses_common_scope_without_changing_accuracy`
- AC2: `test_benchmark_readiness.BenchmarkReadinessTest.test_wrong_inventory_cannot_supply_annual_context`
- AC2: `test_benchmark_readiness.BenchmarkReadinessTest.test_inconsistent_annual_b0_change_is_rejected`
- AC3: `test_benchmark_readiness.BenchmarkReadinessTest.test_no_reference_writes_blocked_artifact`
- AC3: `test_benchmark_readiness.BenchmarkReadinessTest.test_b2_context_uses_common_scope_without_changing_accuracy`
- AC3: `test_tracking.TrackingTest.test_tracks_blocked_benchmark_without_inventing_reference_or_coverage`

## Run the benchmark

Use review-backed reference sources, pin the reference file by SHA-256 and freeze site or event groups before training. Avoid splitting the same group or stand across training, validation and test. The evaluator uses eligible independent test pairs for exact-date stock and signed change error. It matches identical support geometry across the scored models. The shared scope and per-model coverage are reported separately. [Roberts et al. on spatial and temporal cross-validation](https://doi.org/10.1111/ecog.02881)

```sh
uv run --no-sync titrate evaluate --reference qualified-pairs.json \
  --reference-source pairs-source.json --estimate b0.json --estimate b1.json \
  --annual-comparison b2-comparison.json --output benchmark.json
```

The optional annual report belongs to the exact B0 bundle supplied first. The benchmark records the report's SHA-256 checksum. For each eligible stand interval shared by the scored models, it counts the available annual summaries and aggregates B2 minus B0 change. A B2 match retains the annual map years and does not supply day-level accuracy scores. Keep the underlying annual report locally for its model-dependence and carbon-conversion records. [FFPRI annual product](https://zenodo.org/records/18608780) · [B2 procedure](annual-stock-comparator.md)

When there is no qualified independent measured reference on hand, record the blocked run explicitly.

```sh
uv run --no-sync titrate evaluate --reference-unavailable \
  --estimate b0.json --estimate b1.json --output blocked-benchmark.json
```

Exit code 2 covers `blocked_reference_unavailable`, `blocked_no_eligible_pairs`, and `blocked_no_common_pairs`. The first state records the absence of a supplied reference and keeps its hash null. The second records why supplied pairs were excluded. The third records why eligible reference pairs could not be matched by every exact-date model. A missing coverage denominator is represented as null. An optional `--mlflow-dir` records the aggregate report in local SQLite with no fabricated reference identity.

The Python implementation uses Pydantic for record validation and Shapely for geometry equality. Local tracking uses the existing optional MLflow extra. Synthetic runs exercise the benchmark contract. A real benchmark and supervised M1 training remain gated on independently qualified paired observations, reviewed lineage, and a frozen protocol. The provisional Tenryu planning snapshots cannot serve as observed endpoints.
