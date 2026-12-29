"""Command-line entry point for Titrate."""

import argparse
import csv
import hashlib
import sys
from datetime import date
from pathlib import Path

import httpx
import yaml
from pyproj.exceptions import ProjError
from shapely.errors import ShapelyError

from . import __version__
from .contracts import BASELINE_MODEL_ID, EstimateBundle
from .evaluation import AnnualComparison, evaluate
from .observability import Trace, code_commit, local_tracer
from .pipeline import Run, canonical, file_hash, source_record, write_json
from .reference_audit import ReferenceAudit, audit_references, load_pinned_reference
from .register_audit import audit_register
from .tracking import benchmark_provenance, log_benchmark


def parser():
    root = argparse.ArgumentParser(
        prog="titrate", description="Experimental stand-level forest carbon change analysis."
    )
    root.add_argument("--version", action="version", version=__version__)
    root.add_argument(
        "--code-commit", type=code_commit, help="Optional full Git commit for provenance"
    )
    commands = root.add_subparsers(dest="command", required=True)
    for name, description in {
        "fetch": "Acquire and verify inputs, or import pinned local files.",
        "prepare": "Validate cached stand snapshots and coefficients.",
        "estimate": "Calculate B0 stocks and signed change on common valid support.",
        "export": "Export a completed estimate to GeoPackage or JSON.",
    }.items():
        command = commands.add_parser(name, help=description, description=description)
        command.add_argument("config", type=Path, help="Path to a version 1 run config")
        command.add_argument("--workspace", type=Path, help="Override the configured run workspace")
        command.add_argument("--trace", action="store_true", help="Write local OpenTelemetry spans")
        if name == "fetch":
            command.add_argument(
                "--import-dir", type=Path, help="Use local files without network access"
            )
        if name == "export":
            command.add_argument("--output", type=Path, required=True)
    workflow = commands.add_parser("workflow", help="Run or resume the local synthetic baseline.")
    workflow.add_argument("config", type=Path)
    workflow.add_argument("--workspace", type=Path, required=True)
    workflow.add_argument("--import-dir", type=Path, required=True)
    audit = commands.add_parser(
        "audit-register", help="Audit local register keys and blank fields."
    )
    audit.add_argument("file", type=Path, help="Local CSV or XLSX register")
    audit.add_argument("--encoding", help="Required source encoding for CSV")
    audit.add_argument("--sheet", help="Worksheet name for multi-sheet XLSX")
    audit.add_argument("--header-row", type=int, default=1, help="1-based header row")
    audit.add_argument("--key", action="append", required=True)
    audit.add_argument("--field", action="append", default=[])
    qualification = commands.add_parser(
        "audit-references", help="Freeze the eligible benchmark pairs from documented review."
    )
    qualification.add_argument("--reference", type=Path, required=True)
    qualification.add_argument("--reference-source", type=Path, required=True)
    qualification.add_argument("--review", type=Path, required=True)
    qualification.add_argument("--output", type=Path, required=True)
    benchmark = commands.add_parser(
        "evaluate", help="Compare estimates on qualified held-out pairs."
    )
    reference_input = benchmark.add_mutually_exclusive_group(required=True)
    reference_input.add_argument("--reference", type=Path)
    reference_input.add_argument(
        "--reference-unavailable",
        action="store_true",
        help="Save a blocked report when independent paired references are unavailable.",
    )
    benchmark.add_argument("--reference-source", type=Path)
    benchmark.add_argument(
        "--reference-audit", type=Path, help="Filter pairs through a frozen review."
    )
    benchmark.add_argument(
        "--annual-comparison",
        type=Path,
        help="Include a local B2 report as year-level model disagreement.",
    )
    benchmark.add_argument(
        "--estimate",
        action="append",
        type=Path,
        required=True,
        help="Estimate bundle. Supply the baseline first for comparison.",
    )
    benchmark.add_argument("--output", type=Path, required=True)
    benchmark.add_argument("--mlflow-dir", type=Path, help="Opt in to local SQLite MLflow tracking")
    composite = commands.add_parser(
        "compose-optical", help="Composite verified local observations."
    )
    composite.add_argument("--manifest", type=Path, required=True)
    composite.add_argument("--input-dir", type=Path, required=True)
    composite.add_argument("--start", type=date.fromisoformat, required=True)
    composite.add_argument("--end", type=date.fromisoformat, required=True)
    composite.add_argument("--min-observations", type=int, required=True)
    composite.add_argument("--output", type=Path, required=True)
    optical = commands.add_parser("screen-optical", help="Screen prepared composites for NBR loss.")
    optical.add_argument("--before", type=Path, required=True)
    optical.add_argument("--after", type=Path, required=True)
    optical.add_argument("--threshold", type=float, required=True)
    optical.add_argument("--output", type=Path, required=True)
    disturbance = commands.add_parser(
        "estimate-disturbance", help="Run the optical disturbance carbon scenario."
    )
    disturbance.add_argument("--inventory", type=Path, required=True)
    disturbance.add_argument("--candidate", type=Path, required=True)
    disturbance.add_argument("--candidate-source", type=Path, required=True)
    disturbance.add_argument("--remaining-fraction", type=float, required=True)
    disturbance.add_argument(
        "--allow-planning-dates",
        action="store_true",
        help="Use register snapshot dates for a scenario. The result cannot be scored.",
    )
    disturbance.add_argument("--output", type=Path, required=True)
    stock = commands.add_parser("compare-stock", help="Compare B0 with two annual biomass maps.")
    stock.add_argument("--inventory", type=Path, required=True)
    stock.add_argument("--manifest", type=Path, required=True)
    stock.add_argument("--input-dir", type=Path, required=True)
    stock.add_argument("--output", type=Path, required=True)
    document = commands.add_parser(
        "document-evidence", help="Extract positioned native PDF text for local review."
    )
    document.add_argument("pdf", type=Path)
    document.add_argument("--source", type=Path, required=True)
    document.add_argument("--page", type=int, action="append", help="Limit to these 1-based pages")
    document.add_argument("--vertical-page", type=int, action="append", default=[])
    document.add_argument("--output", type=Path, required=True)
    return root


def evaluate_command(args):
    reference = None
    reference_sha256 = None
    if (args.reference is None) != (args.reference_source is None):
        raise ValueError("--reference and --reference-source must be supplied together")
    if args.reference is not None:
        reference, reference_sha256 = load_pinned_reference(args.reference, args.reference_source)
    audit = None
    approved_reference_ids = None
    if args.reference_audit is not None:
        if reference is None:
            raise ValueError("--reference-audit requires a supplied reference")
        audit_bytes = args.reference_audit.read_bytes()
        audit = ReferenceAudit.model_validate_json(audit_bytes)
        approved_reference_ids = audit.selection(reference, reference_sha256)
    models = []
    estimate_hashes = {}
    for path in args.estimate:
        payload = path.read_bytes()
        model = EstimateBundle.model_validate_json(payload)
        models.append(model)
        estimate_hashes[model.model_id] = hashlib.sha256(payload).hexdigest()
    if any(source.sha256 == reference_sha256 for model in models for source in model.sources):
        raise ValueError("reference was also listed as an estimate input")
    annual = None
    if args.annual_comparison is not None:
        annual_bytes = args.annual_comparison.read_bytes()
        annual = AnnualComparison.model_validate_json(annual_bytes)
        if (
            models[0].model_id != BASELINE_MODEL_ID
            or annual.inventory_sha256 != estimate_hashes[BASELINE_MODEL_ID]
        ):
            raise ValueError("annual comparison must use the exact B0 bundle supplied first")
    report = evaluate(
        reference, models, annual=annual, approved_reference_ids=approved_reference_ids
    )
    if audit is not None:
        report["reference_audit"] = {
            "sha256": hashlib.sha256(audit_bytes).hexdigest(),
            "status": audit.status,
            "task": audit.task,
            "selected_pair_count": len(approved_reference_ids),
        }
    if annual is not None:
        report["annual_comparison"]["sha256"] = hashlib.sha256(annual_bytes).hexdigest()
    report["reference_sha256"] = reference_sha256
    report["model_provenance"] = benchmark_provenance(models, source_record)
    if args.code_commit is not None:
        report["code_commit"] = args.code_commit
    report["estimate_sha256"] = estimate_hashes
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    print(args.output)
    if args.mlflow_dir is not None:
        try:
            run_id = log_benchmark(args.mlflow_dir, report, args.output, file_hash(args.output))
        except Exception as error:  # noqa: BLE001 - tracking is optional and the report is already durable.
            print(
                f"titrate: local MLflow tracking failed ({type(error).__name__}). "
                "The benchmark report was saved.",
                file=sys.stderr,
            )
        else:
            print(f"MLflow run: {run_id}", file=sys.stderr)
    return 2 if report["status"].startswith("blocked") else 0


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command in {
            "compose-optical",
            "screen-optical",
            "estimate-disturbance",
            "compare-stock",
        }:
            try:
                from rasterio.errors import RasterioError

                from .disturbance import estimate_disturbance
                from .optical import screen
                from .optical_composite import compose
                from .stock_comparator import compare_stock
            except ModuleNotFoundError as error:
                if error.name not in {"numpy", "rasterio"}:
                    raise
                raise ValueError(
                    "install Titrate with the optical extra to process imagery"
                ) from error
            try:
                if args.command == "compare-stock":
                    status = compare_stock(
                        args.inventory,
                        args.manifest,
                        args.input_dir,
                        args.output,
                        code_commit=args.code_commit,
                    )
                    print(args.output)
                    return status
                if args.command == "compose-optical":
                    result = compose(
                        args.manifest,
                        args.input_dir,
                        args.start,
                        args.end,
                        args.min_observations,
                        args.output,
                    )
                elif args.command == "estimate-disturbance":
                    result = estimate_disturbance(
                        args.inventory,
                        args.candidate,
                        args.candidate_source,
                        args.remaining_fraction,
                        args.output,
                        allow_planning_dates=args.allow_planning_dates,
                        code_commit=args.code_commit,
                    )
                else:
                    result = screen(args.before, args.after, args.output, args.threshold)
            except RasterioError as error:
                raise ValueError(str(error)) from error
            print(result)
            return 0
        if args.command == "workflow":
            from .workflow import run_workflow

            print(
                run_workflow(
                    args.config, args.workspace, args.import_dir, code_commit=args.code_commit
                )
            )
            return 0
        if args.command == "document-evidence":
            from .document_evidence import extract_document

            print(
                extract_document(
                    args.pdf,
                    args.source,
                    args.output,
                    pages=args.page,
                    vertical_pages=args.vertical_page,
                )
            )
            return 0
        if args.command == "audit-references":
            status = audit_references(
                args.reference, args.reference_source, args.review, args.output
            )
            print(args.output)
            return status
        if args.command == "evaluate":
            return evaluate_command(args)
        if args.command == "audit-register":
            sys.stdout.write(
                canonical(
                    audit_register(
                        args.file,
                        args.encoding,
                        args.key,
                        args.field,
                        sheet=args.sheet,
                        header_row=args.header_row,
                    )
                ).decode()
            )
            return 0
        run = Run(args.config, args.workspace, code_commit=args.code_commit)
        with local_tracer(run.root / "spans.jsonl" if args.trace else None) as tracer:
            run.trace = Trace(tracer)
            if args.command == "fetch":
                result = run.fetch(args.import_dir)
            elif args.command == "prepare":
                result = run.prepare()
            elif args.command == "estimate":
                result = run.estimate()
            else:
                result = run.export(args.output)
    except (
        ValueError,
        OSError,
        KeyError,
        OverflowError,
        LookupError,
        csv.Error,
        httpx.HTTPError,
        yaml.YAMLError,
        ProjError,
        ShapelyError,
    ) as error:
        print(f"titrate: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("titrate: interrupted", file=sys.stderr)
        return 130
    print(result)
    return 0
