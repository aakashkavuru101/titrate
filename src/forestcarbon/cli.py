"""Command-line entry point for Titrate."""

import argparse
import csv
import sys
from pathlib import Path

import httpx
import yaml
from pyproj.exceptions import ProjError
from shapely.errors import ShapelyError

from . import __version__
from .contracts import EstimateBundle, Source
from .evaluation import ReferenceSet, evaluate
from .pipeline import Run, canonical, file_hash, load_document, write_json
from .register_audit import audit_register


def parser():
    root = argparse.ArgumentParser(
        prog="titrate", description="Experimental stand-level forest carbon change analysis."
    )
    root.add_argument("--version", action="version", version=__version__)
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
        if name == "fetch":
            command.add_argument(
                "--import-dir", type=Path, help="Use local files without network access"
            )
        if name == "export":
            command.add_argument("--output", type=Path, required=True)
    audit = commands.add_parser(
        "audit-register", help="Audit local register keys and blank fields."
    )
    audit.add_argument("file", type=Path, help="Local CSV or XLSX register")
    audit.add_argument("--encoding", help="Required source encoding for CSV")
    audit.add_argument("--sheet", help="Worksheet name for multi-sheet XLSX")
    audit.add_argument("--header-row", type=int, default=1, help="1-based header row")
    audit.add_argument("--key", action="append", required=True)
    audit.add_argument("--field", action="append", default=[])
    benchmark = commands.add_parser(
        "evaluate", help="Compare estimates on qualified held-out pairs."
    )
    benchmark.add_argument("--reference", type=Path, required=True)
    benchmark.add_argument("--reference-source", type=Path, required=True)
    benchmark.add_argument(
        "--estimate",
        action="append",
        type=Path,
        required=True,
        help="Estimate bundle. Supply the baseline first for comparison.",
    )
    benchmark.add_argument("--output", type=Path, required=True)
    optical = commands.add_parser("screen-optical", help="Screen prepared composites for NBR loss.")
    optical.add_argument("--before", type=Path, required=True)
    optical.add_argument("--after", type=Path, required=True)
    optical.add_argument("--threshold", type=float, required=True)
    optical.add_argument("--output", type=Path, required=True)
    return root


def evaluate_command(args):
    asset = Source.model_validate(load_document(args.reference_source))
    if asset.rights not in {"approved", "synthetic"} or "benchmark" not in asset.allowed_uses:
        raise ValueError("reference is not approved for benchmark use")
    if file_hash(args.reference) != asset.sha256:
        raise ValueError("reference checksum mismatch")
    reference = ReferenceSet.model_validate_json(args.reference.read_bytes())
    if reference.synthetic != (asset.rights == "synthetic"):
        raise ValueError("reference manifest and data classification do not agree")
    models = [EstimateBundle.model_validate_json(path.read_bytes()) for path in args.estimate]
    if any(source.sha256 == asset.sha256 for model in models for source in model.sources):
        raise ValueError("reference was also listed as an estimate input")
    report = evaluate(reference, models)
    report["reference_sha256"] = asset.sha256
    report["estimate_sha256"] = {
        model.model_id: file_hash(path) for model, path in zip(models, args.estimate, strict=True)
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    print(args.output)
    return 2 if report["status"].startswith("blocked") else 0


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "screen-optical":
            try:
                from .optical import screen
            except ModuleNotFoundError as error:
                if error.name not in {"numpy", "rasterio"}:
                    raise
                raise ValueError(
                    "install Titrate with the optical extra to screen imagery"
                ) from error
            print(screen(args.before, args.after, args.output, args.threshold))
            return 0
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
        run = Run(args.config, args.workspace)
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
