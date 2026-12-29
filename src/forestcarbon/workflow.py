"""Local checkpointed orchestration for the synthetic baseline."""

import fcntl
import hashlib
import sqlite3
from pathlib import Path
from typing import Literal, TypedDict

from .pipeline import Run, canonical, file_hash


class WorkflowState(TypedDict, total=False):
    identity: str
    stage: Literal["fetch", "prepare", "estimate"]
    estimate_sha256: str


def run_workflow(
    config: Path, workspace: Path, import_dir: Path, *, code_commit: str | None = None
) -> Path:
    run = Run(config, workspace, code_commit=code_commit)
    if not run.config.synthetic:
        raise ValueError("the workflow currently requires a synthetic run")
    import_dir = import_dir.resolve()
    if not import_dir.is_dir():
        raise ValueError("the workflow requires an existing local import directory")

    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
        from langgraph.graph import END, START, StateGraph
        from langgraph.types import RetryPolicy
        from langsmith import tracing_context
    except ModuleNotFoundError as error:
        if error.name not in {"langgraph", "langgraph.checkpoint.sqlite", "langsmith"}:
            raise
        raise ValueError(
            "install Titrate with the orchestration extra to run the workflow"
        ) from error

    identity = hashlib.sha256(
        canonical([run.run_id, run.engine_sha256, run.code_commit, str(import_dir)])
    ).hexdigest()
    graph_config = {"configurable": {"thread_id": "synthetic-baseline-v1"}}
    estimate_path = run.root / "estimate.json"

    def fetch(_state: WorkflowState) -> WorkflowState:
        run.fetch(import_dir)
        return {"stage": "fetch"}

    def prepare(_state: WorkflowState) -> WorkflowState:
        run.prepare()
        return {"stage": "prepare"}

    def estimate(_state: WorkflowState) -> WorkflowState:
        return {"stage": "estimate", "estimate_sha256": file_hash(run.estimate())}

    retry = RetryPolicy(
        max_attempts=2,
        initial_interval=0.1,
        jitter=False,
        retry_on=(InterruptedError, BlockingIOError, TimeoutError),
    )
    builder = StateGraph(WorkflowState)
    builder.add_node("fetch", fetch, retry_policy=retry)
    builder.add_node("prepare", prepare, retry_policy=retry)
    builder.add_node("estimate", estimate, retry_policy=retry)
    builder.add_edge(START, "fetch")
    builder.add_edge("fetch", "prepare")
    builder.add_edge("prepare", "estimate")
    builder.add_edge("estimate", END)

    run.root.mkdir(parents=True, exist_ok=True)
    with (run.root / ".workflow.lock").open("ab") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("another workflow is using this workspace") from error

        try:
            with (
                tracing_context(enabled=False),
                SqliteSaver.from_conn_string(str(run.root / "workflow.sqlite3")) as saver,
            ):
                graph = builder.compile(checkpointer=saver)
                checkpoint = graph.get_state(graph_config)
                state = checkpoint.values
                if state and state.get("identity") != identity:
                    raise ValueError("workflow identity changed. Use a new workspace.")
                if not state or checkpoint.next:
                    data = None if state else {"identity": identity}
                    state = graph.invoke(data, graph_config, durability="sync")
        except sqlite3.Error as error:
            raise ValueError(f"local workflow checkpoint failed: {error}") from error

        if not estimate_path.is_file() or state.get("estimate_sha256") != file_hash(estimate_path):
            raise ValueError(
                "completed workflow estimate is missing or changed. Use a new workspace."
            )
        return estimate_path
