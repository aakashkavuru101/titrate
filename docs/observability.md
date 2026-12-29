# Carbon engine observability and scientific MLOps

[日本語](observability.ja.md)

This companion plan records the 2026-12-29 technical addendum and its architecture diagram.
The supplied PDF and SVG are local references. The diagram shows component relationships.
The PDF's integration contract defines execution order and ownership.

## Engine boundary

The local CLI owns input validation, carbon calculations, and publication of deterministic
artifacts. Tracking and workflow tools consume the results and may schedule approved runs.
The CLI must remain usable offline with no agent, collector, tracking server, or exporter.
The release and training gates still depend on independent paired references and reviewed data
and coefficients.

Titrate already writes local `events.jsonl` stage events, content-identified source manifests,
experimental estimates and evaluation reports. The engine records software identity as a hash.
An integration can attach a Git commit ID when available. Optional CLI traces and local MLflow benchmark tracking are implemented. An external exporter or agent service is outside this phase.

## Adoption order

| When | Integration | Acceptance evidence |
| --- | --- | --- |
| Baseline instrumentation | **OpenTelemetry** at acquisition, preparation, geospatial work and estimation boundaries. Keep local run events available in standalone and offline use. | Correlated stage outcomes and errors. Telemetry on or off produces the same deterministic outputs. A disabled or failing exporter leaves the CLI runnable. [Python instrumentation](https://opentelemetry.io/docs/languages/python/instrumentation/) |
| First scientific benchmark | **MLflow** for metrics, parameters, artifact lineage and later model registration. Start with local SQLite and workspace artifacts. | Reproduce a benchmark from the pinned manifest and method. Link the report and model artifacts by checksum and record the holdout design and metrics. [MLflow backend stores](https://mlflow.org/docs/latest/self-hosting/architecture/backend-store/) |
| After the deterministic baseline | **LangGraph** for approved local workflow scheduling, checkpoints and bounded retries. Consider **LangChain** adapters where a document workflow needs them. | An interruption resumes the same approved workflow or produces an explicit failure. The agent cannot approve data or models, alter coefficients, invent measurements or silently substitute inputs. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) |
| Agent evaluation | **Langfuse** when an agent workflow exists. Test with a self-hosted configuration and permitted evaluation inputs. | Prompt versions, tool outcomes, abstention and recovery can be reviewed. Filter data at capture and avoid exporting duplicate spans. Review the selected release's licensing and dependencies. [Langfuse self-hosting](https://langfuse.com/self-hosting) |
| Operations | Evaluate **Prometheus** for metrics, **Grafana** for dashboards, and **Jaeger** for traces when an operational use case requires them. | Verify retention, offline operation, exporter failure, and data access controls with the pinned distribution. |

## Correlation and evidence

- Correlate records using the Titrate run ID, source manifest hash, model version, and code
  identity. Add a trace ID when tracing is active. Keep tracking IDs as references to the same
  run and preserve the local evidence needed to replay it.
- Record scientific metrics in the scientific run and agent-specific metrics in the agent
  evaluation. Track operational durations, failures, retries and resource use through local
  events or observability instrumentation.
- Store large artifacts separately and use references with checksums. Keep stand identifiers,
  coordinates, raw register rows, credentials and restricted documents out of exported
  telemetry. Export is opt-in and scoped to explicitly configured destinations.
- Specify each integration in its own phase plan, with the batch and task counts, verification
  results, and a phase PR. Review the exact software licenses and transitive dependencies
  before including a component in a release.

## Local source versions

| File | SHA-256 |
| --- | --- |
| `carbon_engine_observability.pdf` | `170a01227bd5e26407292609bd6590a2c176403d7586332b38c46c66e03e4502` |
| `carbon_engine_architecture.svg` | `150284650549f2c3168256d4814efbdd1c1de1c8fd7b025568d503e84b906512` |

## Run a synthetic benchmark

From a checkout with the optional dependencies available, run:

```sh
uv sync --extra telemetry --extra tracking
uv run --no-sync titrate fetch fixtures/synthetic/run.json --workspace runs/observability-demo \
  --import-dir fixtures/synthetic --trace
uv run --no-sync titrate prepare fixtures/synthetic/run.json --workspace runs/observability-demo --trace
uv run --no-sync titrate estimate fixtures/synthetic/run.json --workspace runs/observability-demo --trace
uv run --no-sync titrate evaluate --reference fixtures/synthetic/reference.json \
  --reference-source fixtures/synthetic/reference-source.json \
  --estimate runs/observability-demo/estimate.json --output runs/observability-demo/benchmark.json \
  --mlflow-dir runs/observability-demo/mlflow
```

`spans.jsonl` contains local traces and `events.jsonl` correlates them with run and stage
identities. Each CLI invocation starts its own trace. Use the run ID to relate separate
commands. To record a known code revision, pass `--code-commit FULL_SHA` before the CLI
subcommand. Without the option, the software hash remains available in the local evidence.

The benchmark writes `benchmark.json` before attempting MLflow. Reports include the input
manifest fingerprints and model run identities. MLflow writes to the chosen local SQLite
database and artifact directory, with MLflow usage telemetry and OTLP export disabled.
The synthetic example has a change bias of +5 tC on one shared pair by construction.
It tests the evaluation and tracking interfaces.

The GitHub job `local-observability` checks the actual SDK paths. To run them locally
after installation, use:

```sh
uv run --no-sync python -m pytest -q tests/test_observability.py tests/test_tracking.py
```

The [local baseline workflow specification](specs/local-workflow.md) defines the first LangGraph integration and its synthetic-only verification.
