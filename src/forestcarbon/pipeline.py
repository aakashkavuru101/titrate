"""Verified acquisition and local batch artifacts."""

import hashlib
import json
import os
import shutil
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

import geopandas as gpd
import httpx
import yaml
from shapely.geometry import shape

from . import __version__
from .baseline import calculate, metric_crs, validate_period
from .contracts import (
    BASELINE_MODEL_ID,
    EstimateBundle,
    Factors,
    Manifest,
    PreparedRun,
    RunConfig,
    Snapshot,
)
from .observability import Trace, manifest_hash

BLOCK = 1024 * 1024


def canonical(data):
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True) + "\n").encode()


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_document(path):
    with path.open(encoding="utf-8") as stream:
        return (
            yaml.safe_load(stream)
            if path.suffix.lower() in {".yaml", ".yml"}
            else json.load(stream)
        )


def source_record(asset):
    exclude = {"allowed_uses"}
    if asset.snapshot_date is None:
        exclude.add("snapshot_date")
    return asset.model_dump(mode="json", exclude=exclude) | {
        "allowed_uses": sorted(asset.allowed_uses)
    }


def engine_hash():
    modules = {path.name: file_hash(path) for path in Path(__file__).parent.glob("*.py")}
    return hashlib.sha256(canonical(modules)).hexdigest()


def publish_file(staged, target, *, identical_ok=False):
    """Atomically publish a complete file without overwriting an existing one."""
    try:
        os.link(staged, target)
    except FileExistsError:
        if not identical_ok or file_hash(staged) != file_hash(target):
            raise ValueError(
                f"output already exists with different or unverified content: {target}"
            )


def write_json(path, data):
    with TemporaryDirectory(prefix=".titrate-", dir=path.parent) as staging:
        staged = Path(staging) / path.name
        with staged.open("wb") as stream:
            stream.write(canonical(data))
            stream.flush()
            os.fsync(stream.fileno())
        publish_file(staged, path, identical_ok=True)


class Run:
    def __init__(self, config_path, workspace=None, *, tracer=None, code_commit=None):
        self.config = RunConfig.model_validate(load_document(config_path))
        base = config_path.resolve().parent
        self.root = Path(workspace).resolve() if workspace else base / self.config.workspace
        manifest = Manifest.model_validate(load_document(base / self.config.source_manifest))
        assets = {asset.asset_id: asset for asset in manifest.assets}
        self.sources = {}
        for asset_id in (
            self.config.before_asset,
            self.config.after_asset,
            self.config.factors_asset,
        ):
            if asset_id not in assets:
                raise ValueError(f"source manifest does not contain {asset_id}")
            asset = assets[asset_id]
            permitted = (
                self.config.synthetic
                and asset.rights == "synthetic"
                or (not self.config.synthetic and asset.rights == "approved")
            )
            if not permitted or "baseline" not in asset.allowed_uses:
                raise ValueError(f"baseline use has not been authorized for {asset_id}")
            self.sources[asset_id] = asset

        unidentified = {"workspace", "source_manifest"}
        if self.config.review_status is None:
            unidentified.add("review_status")
        self.identity = [
            self.config.model_dump(mode="json", exclude=unidentified),
            [source_record(asset) for asset in self.sources.values()],
        ]
        self.run_id = hashlib.sha256(canonical(self.identity)).hexdigest()
        self.dataset_manifest_sha256 = manifest_hash(self.identity[1])
        self.code_commit = code_commit
        self.engine_sha256 = engine_hash()
        self.trace = Trace(tracer)

    def cache_path(self, asset):
        return self.root / "cache" / asset.sha256 / asset.filename

    def source_path(self, asset_id):
        asset = self.sources[asset_id]
        path = self.cache_path(asset)
        if not path.is_file() or file_hash(path) != asset.sha256:
            raise ValueError(f"missing or corrupt cached source {asset_id}. Run fetch to recover.")
        return path

    def _event(self, stage, status, attempt, **extra):
        event = {
            "run_id": self.run_id,
            "stage": stage,
            "status": status,
            "attempt": attempt,
            "dataset_manifest_sha256": self.dataset_manifest_sha256,
            "model_id": BASELINE_MODEL_ID,
            "code_commit": self.code_commit,
            "engine_sha256": self.engine_sha256,
            "at": datetime.now(UTC).isoformat(),
            **extra,
        }
        fd = os.open(self.root / "events.jsonl", os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o644)
        try:
            os.write(fd, canonical(event))
        finally:
            os.close(fd)

    def span(self, name):
        attributes = {
            "titrate.run_id": self.run_id,
            "titrate.dataset_manifest_sha256": self.dataset_manifest_sha256,
            "titrate.model_id": BASELINE_MODEL_ID,
            "titrate.engine_sha256": self.engine_sha256,
        }
        if self.code_commit is not None:
            attributes["titrate.code_commit"] = self.code_commit
        return self.trace.span(name, attributes)

    @contextmanager
    def stage(self, name, artifact):
        self.root.mkdir(parents=True, exist_ok=True)
        attempt = uuid4().hex
        started = monotonic()
        with self.span(name) as trace_id:
            context = {"trace_id": trace_id} if trace_id else {}
            self._event(name, "started", attempt, **context)
            try:
                yield
            except (Exception, KeyboardInterrupt) as error:
                self._event(
                    name,
                    "failed",
                    attempt,
                    error_type=type(error).__name__,
                    duration_seconds=monotonic() - started,
                    **context,
                )
                raise
            else:
                self._event(
                    name,
                    "completed",
                    attempt,
                    artifact=str(artifact),
                    duration_seconds=monotonic() - started,
                    **context,
                )

    def fetch(self, import_dir=None):
        with self.stage("fetch", self.root / "cache"):
            for asset in self.sources.values():
                target = self.cache_path(asset)
                if target.is_file() and file_hash(target) == asset.sha256:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(prefix=".titrate-", dir=target.parent) as staging:
                    staged = Path(staging) / asset.filename
                    with staged.open("wb") as output:
                        if import_dir is not None:
                            with (import_dir / asset.filename).open("rb") as source:
                                shutil.copyfileobj(source, output, BLOCK)
                        elif asset.url:
                            with httpx.stream(
                                "GET",
                                asset.url,
                                timeout=30,
                                follow_redirects=False,
                                headers={"Accept-Encoding": "identity"},
                            ) as response:
                                response.raise_for_status()
                                for block in response.iter_bytes(BLOCK):
                                    output.write(block)
                        else:
                            raise ValueError(f"{asset.asset_id} requires --import-dir")
                        output.flush()
                        os.fsync(output.fileno())
                    if file_hash(staged) != asset.sha256:
                        raise ValueError(f"checksum mismatch for {asset.asset_id}")
                    # All concurrent writers for a cache path must verify the same bytes first.
                    os.replace(staged, target)
        return self.root / "cache"

    def _snapshot(self, asset_id):
        asset = self.sources[asset_id]
        snapshot = Snapshot.model_validate_json(self.source_path(asset_id).read_bytes())
        if not self.config.synthetic:
            if snapshot.date_basis == "planning_snapshot":
                if asset.snapshot_date != snapshot.observed_at:
                    raise ValueError(
                        f"planning snapshot date for {asset_id} does not match its manifest"
                    )
            elif (
                asset.acquisition_start is None
                or not asset.acquisition_start <= snapshot.observed_at <= asset.acquisition_end
            ):
                raise ValueError(
                    f"observation date for {asset_id} is outside its acquisition record"
                )
        return snapshot

    def _inputs(self):
        before = self._snapshot(self.config.before_asset)
        after = self._snapshot(self.config.after_asset)
        factors = Factors.model_validate_json(
            self.source_path(self.config.factors_asset).read_bytes()
        )
        if factors.synthetic != self.config.synthetic:
            raise ValueError("coefficient table and run disagree about synthetic data")
        if factors.version != self.sources[self.config.factors_asset].version:
            raise ValueError("coefficient table and manifest versions differ")
        validate_period(before, after)
        metric_crs(self.config.analysis_crs)
        return PreparedRun(
            schema_version=1, run_id=self.run_id, before=before, after=after, factors=factors
        )

    def prepare(self):
        target = self.root / "prepared.json"
        with self.stage("prepare", target):
            prepared = self._inputs()
            exclude = (
                {"before": {"date_basis"}, "after": {"date_basis"}}
                if prepared.before.date_basis == "observation"
                else None
            )
            write_json(target, prepared.model_dump(mode="json", exclude=exclude))
        return target

    def estimate(self):
        target = self.root / "estimate.json"
        with self.stage("estimate", target):
            prepared_path = self.root / "prepared.json"
            prepared = PreparedRun.model_validate_json(prepared_path.read_bytes())
            if prepared != self._inputs():
                raise ValueError(
                    "prepared artifact does not match verified inputs. Run prepare in a new workspace."
                )
            results = calculate(
                prepared.before,
                prepared.after,
                prepared.factors,
                self.config.analysis_crs,
                self.config.min_coverage,
                trace_stage=self.span,
            )
            bundle = EstimateBundle(
                schema_version=1,
                run_id=self.run_id,
                engine_version=__version__,
                engine_sha256=self.engine_sha256,
                synthetic=self.config.synthetic,
                analysis_crs=self.config.analysis_crs,
                factors_version=prepared.factors.version,
                date_basis=prepared.before.date_basis,
                review_status=self.config.review_status,
                min_coverage=self.config.min_coverage,
                sources=list(self.sources.values()),
                estimates=results,
            )
            artifact = bundle.model_dump(
                mode="json", exclude={"sources", "b1_parameters"}, by_alias=True
            )
            artifact["sources"] = [source_record(asset) for asset in bundle.sources]
            write_json(target, artifact)
        return target

    def export(self, output):
        source = self.root / "estimate.json"
        with self.stage("export", output):
            bundle = EstimateBundle.model_validate_json(source.read_bytes())
            artifact = bundle.model_dump(
                mode="json", exclude={"sources", "b1_parameters"}, by_alias=True
            )
            if bundle.run_id != self.run_id or bundle.sources != list(self.sources.values()):
                raise ValueError("estimate artifact does not match the current run")
            if artifact["engine_sha256"] != self.engine_sha256:
                raise ValueError("estimate artifact was produced by a different engine revision")
            if not artifact["estimates"]:
                raise ValueError("no mapped stands are available to export")
            output = output.resolve()
            if output.suffix.lower() not in {".gpkg", ".json"}:
                raise ValueError("export output must end with .gpkg or .json")
            output.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(prefix=".titrate-", dir=output.parent) as staging:
                staged = Path(staging) / output.name
                if output.suffix.lower() == ".json":
                    shutil.copyfile(source, staged)
                else:
                    self._export_gpkg(artifact, staged, os.path.relpath(source, output.parent))
                publish_file(staged, output, identical_ok=output.suffix.lower() == ".json")
        return output

    def _export_gpkg(self, artifact, output, manifest_path):
        rows = []
        supports = []
        for estimate in artifact["estimates"]:
            row = dict(estimate)
            support = row.pop("common_support")
            if support is not None:
                supports.append({"stand_uid": row["stand_uid"], "geometry": shape(support)})
            row["geometry"] = shape(row["geometry"])
            for key in ("before_rows", "after_rows", "reasons"):
                row[key] = json.dumps(row[key], ensure_ascii=False)
            row.update(
                run_id=self.run_id,
                model_id=artifact["model_id"],
                manifest=manifest_path,
                synthetic=self.config.synthetic,
                date_basis=artifact["date_basis"],
                review_status=artifact["review_status"],
            )
            rows.append(row)

        def write_layer(data, layer):
            frame = gpd.GeoDataFrame(data, geometry="geometry", crs=artifact["analysis_crs"])
            # Keep numeric GIS types even when every feature abstains.
            if layer == "estimates":
                for key in ("C0_tC", "C1_tC", "delta_tC", "delta_co2_mass_t", "event_confidence"):
                    frame[key] = frame[key].astype("float64")
            frame.to_file(output, layer=layer, driver="GPKG", engine="pyogrio", index=False)

        write_layer(rows, "estimates")
        if supports:
            write_layer(supports, "common_support")
