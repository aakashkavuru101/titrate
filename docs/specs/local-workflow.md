# M1 P5 · Local baseline workflow

[日本語](local-workflow.ja.md)

| Batch | Tasks |
| --- | --- |
| 1. Workflow scope | 1. Specify the synthetic-only run and parity with the standalone baseline. 2. Add an opt-in CLI command with required workspace and local inputs. |
| 2. Execution and recovery | 3. Connect the existing fetch, prepare, and estimate stages in LangGraph. 4. Bind synchronous SQLite checkpoints to the inputs and engine, with a workspace lock. 5. Limit transient I/O retries and verify the completed estimate on reopen. |
| 3. Verification | 6. Exercise parity, interruption, retry, and rejection paths with the actual SDK in CI. 7. Document local operation and verification in English and Japanese. |

## Acceptance criteria

- AC1: Require a synthetic configuration and an existing local import directory before creating a workspace. Produce the same estimate bytes as the standalone commands, with external tracing disabled.
- AC2: Resume at the pending stage after an interruption. Return the verified estimate without running completed stages again. Reject changed workflow identity, a missing or modified completed estimate, and concurrent workflow use of the same workspace.
- AC3: Execute at most two attempts per node per invocation for transient I/O exceptions. Propagate validation failures immediately.

## Test evidence

- AC1: `test_workflow.WorkflowBoundaryTests.test_rejects_non_synthetic_run`
- AC1: `test_workflow.WorkflowBoundaryTests.test_rejects_missing_import_directory`
- AC1: `test_workflow.WorkflowIntegrationTests.test_cli_runs_workflow_with_external_tracing_disabled`
- AC1: `test_workflow.WorkflowIntegrationTests.test_matches_manual_run_and_reopens_without_rerunning`
- AC2: `test_workflow.WorkflowIntegrationTests.test_resumes_after_interruption`
- AC2: `test_workflow.WorkflowIntegrationTests.test_matches_manual_run_and_reopens_without_rerunning`
- AC2: `test_workflow.WorkflowIntegrationTests.test_rejects_changed_run_identity`
- AC2: `test_workflow.WorkflowIntegrationTests.test_rejects_changed_estimate_on_reopen`
- AC2: `test_workflow.WorkflowIntegrationTests.test_refuses_concurrent_writer`
- AC3: `test_workflow.WorkflowIntegrationTests.test_retries_transient_failures_at_most_once`
- AC3: `test_workflow.WorkflowIntegrationTests.test_does_not_retry_validation_failure`

## Run and resume

```sh
uv sync --extra orchestration
uv run --no-sync titrate workflow fixtures/synthetic/run.json \
  --workspace runs/workflow-synthetic --import-dir fixtures/synthetic
uv run --no-sync python -m pytest -q tests/test_workflow.py
```

Run the same command after interruption. Keep the workspace artifacts, checkpoint database, and import directory together in their existing locations. Start a new workspace after changing the run configuration, pinned sources, code provenance, or engine. Keep checkpoint files local. The workspace lock coordinates workflow commands within that workspace. Use a separate workspace for standalone commands.

The workflow runs the Python geospatial engine in a fixed order with LangGraph and synchronous SQLite checkpoints. Titrate stores hashes and the last completed stage in the graph state. The engine writes stage events to `events.jsonl` and returns `estimate.json`. A node may execute again if interrupted before its checkpoint commits. The engine checks input hashes and writes deterministic artifacts atomically. Standalone operation uses `fetch --import-dir`, `prepare`, and `estimate`.

[LangGraph checkpointing](https://reference.langchain.com/python/langgraph/checkpoints) · [Retry behavior and idempotency](https://docs.langchain.com/oss/python/langgraph/fault-tolerance) · [Tracing controls](https://docs.langchain.com/langsmith/conditional-tracing)

The workflow uses Python 3.12, LangGraph, SQLite, and LangSmith's local tracing control. The existing engine uses GeoPandas, Shapely, pyproj, and Pydantic. It calculates the deterministic B0 estimate using the supplied areas and coefficients. A deep-learning framework can be evaluated when a model specification calls for one. Real Tenryu scientific review follows the [B0 review procedure](../tenryu-b0.md).
