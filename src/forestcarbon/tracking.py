"""Local MLflow tracking for aggregate paired-reference benchmark results."""

import os
from contextlib import suppress

from .observability import manifest_hash

EXPERIMENT = "Titrate paired benchmarks"
METRIC_GROUPS = ("C0_tC", "C1_tC", "delta_tC", "delta_tC_ha")
PAIR_COUNTS = (
    "reference_pair_count",
    "eligible_test_pair_count",
    "common_pair_count",
    "common_group_count",
)


def benchmark_provenance(models, source_record):
    return {
        model.model_id: {
            "run_id": model.run_id,
            "engine_version": model.engine_version,
            "engine_sha256": model.engine_sha256,
            "dataset_manifest_sha256": manifest_hash(
                [source_record(asset) for asset in model.sources]
            ),
            "factors_version": model.factors_version,
            "date_basis": model.date_basis,
        }
        for model in models
    }


def local_client(directory):
    os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
    os.environ["MLFLOW_ENABLE_OTLP_EXPORTER"] = "false"
    from mlflow import MlflowClient

    database = directory / "tracking.db"
    if "?" in str(database) or "#" in str(database):
        raise ValueError("local MLflow directory cannot contain ? or #")
    if database.is_symlink():
        raise ValueError("local MLflow tracking database cannot be a symlink")
    return MlflowClient(tracking_uri=f"sqlite:///{database}")


def log_benchmark(directory, report, report_path, report_sha256):
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    artifacts = directory / "artifacts"
    if artifacts.resolve() != artifacts:
        raise ValueError("local MLflow artifact directory cannot be a symlink")
    client = local_client(directory)
    experiment = client.get_experiment_by_name(EXPERIMENT)
    if experiment is None:
        experiment_id = client.create_experiment(EXPERIMENT, artifact_location=artifacts.as_uri())
    else:
        if experiment.artifact_location != artifacts.as_uri():
            raise ValueError("MLflow experiment does not use this local artifact directory")
        experiment_id = experiment.experiment_id

    tags = {
        "titrate.report_sha256": report_sha256,
        "titrate.synthetic": str(report["synthetic"]).lower(),
        "titrate.scientific_status": report["status"],
    }
    if report.get("reference_sha256"):
        tags["titrate.reference_sha256"] = report["reference_sha256"]
    if "annual_comparison" in report:
        tags["titrate.annual_comparison_sha256"] = report["annual_comparison"]["sha256"]
    if report.get("code_commit"):
        tags["titrate.code_commit"] = report["code_commit"]
    for index, (model_id, identity) in enumerate(report["model_provenance"].items()):
        tags[f"titrate.model.{index}.id"] = model_id
        for field, value in identity.items():
            tags[f"titrate.model.{index}.{field}"] = value
    run = client.create_run(experiment_id, tags=tags)
    run_id = run.info.run_id
    try:
        expected = artifacts / run_id / "artifacts"
        if expected.resolve() != expected or run.info.artifact_uri != expected.as_uri():
            raise ValueError("MLflow run does not use this local artifact directory")
        for metric in PAIR_COUNTS:
            client.log_metric(run_id, metric, report[metric], synchronous=True)
        for index, model_id in enumerate(report["model_provenance"]):
            row = report["models"][model_id]
            prefix = f"model.{index}"
            if row["coverage"] is not None:
                client.log_metric(run_id, f"{prefix}.coverage", row["coverage"], synchronous=True)
            for group in METRIC_GROUPS:
                for metric, value in (row[group] or {}).items():
                    client.log_metric(run_id, f"{prefix}.{group}.{metric}", value, synchronous=True)
        client.log_artifact(run_id, str(report_path))
        client.set_terminated(run_id, status="FINISHED")
    except Exception:
        with suppress(Exception):
            client.set_terminated(run_id, status="FAILED")
        raise
    return run_id
