"""Run a provisional Tenryu B0 scenario or prepare a reviewed or source-backed handoff."""

import argparse
import hashlib
import json
from datetime import date
from math import isclose
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

import geopandas as gpd
from pydantic import Field, StringConstraints, model_validator
from shapely.geometry import shape

from .baseline import calculate, metric_crs, prepare_snapshot
from .contracts import (
    BASELINE_MODEL_ID,
    Component,
    Contract,
    Factors,
    Identifier,
    Manifest,
    RunConfig,
    Snapshot,
    Source,
    StandPart,
    Versioned,
    VolumeBasis,
)
from .pipeline import engine_hash, file_hash, source_record, write_json

Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

PORTALS = {
    "2024-03-31": ("11738", "11739"),
    "2025-03-31": ("12530", "12528"),
}
PILOT_ASSETS = frozenset(
    {
        "register-2024.csv",
        "register-2025.xlsx",
        "codebook-2024.docx",
        "codebook-2025.docx",
        "plan-2024.zip",
        "plan-2025.zip",
    }
)
COEFFICIENT_SOURCE = (
    "https://policies.env.go.jp/earth/ghg-santeikohyo/files/manual/"
    "99_appendix_forest_carbon_changes.pdf#page=16"
)


class Review(Versioned):
    status: Literal["pending", "source_assumption", "approved"]
    candidate_sha256: Digest
    factors_sha256: Digest
    volume_basis: VolumeBasis | None = None
    reviewer: Note | None = None
    reviewed_at: date | None = None
    volume_evidence: Note | None = None
    coefficient_evidence: Note | None = None
    coefficient_source_page: Note | None = COEFFICIENT_SOURCE
    coefficient_attribution: Note | None = (
        "Japan Ministry of the Environment, Table 3, sugi and hinoki."
    )
    coefficient_license_id: Note | None = None
    rights_evidence: Note | None = None
    open_questions: list[Note] = Field(default_factory=list)

    @model_validator(mode="after")
    def decision_requires_evidence(self):
        if self.status != "pending":
            names = [
                "volume_basis",
                "volume_evidence",
                "coefficient_evidence",
                "coefficient_source_page",
                "coefficient_attribution",
                "coefficient_license_id",
                "rights_evidence",
            ]
            if self.status == "approved":
                names += ["reviewer", "reviewed_at"]
            elif self.reviewer or self.reviewed_at or not self.open_questions:
                raise ValueError(
                    "a source assumption lists its open questions and names no reviewer"
                )
            missing = [name for name in names if getattr(self, name) is None]
            if missing:
                raise ValueError(f"{self.status} record is missing {', '.join(missing)}")
            url = urlsplit(self.coefficient_source_page)
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError("coefficient source must be an HTTPS URL without credentials")
        return self


class PilotRow(Contract):
    species: Literal["sugi", "hinoki"]
    age_years: int = Field(gt=0)
    reported_area: float = Field(gt=0)
    reported_volume: float = Field(gt=0)


class PilotStand(Contract):
    stand_uid: Identifier
    source_key: tuple[Note, Note, Note]
    species: Literal["sugi", "hinoki"]
    before: PilotRow
    after: PilotRow
    common_geometry: dict[str, Any]
    common_area_m2: float = Field(gt=0)

    @model_validator(mode="after")
    def matching_species(self):
        if self.species != self.before.species or self.species != self.after.species:
            raise ValueError("pilot species disagree across snapshots")
        return self


class Candidate(Versioned):
    status: Literal["candidate_only"]
    crs: Literal["EPSG:6676"]
    snapshot_dates: tuple[Literal["2024-03-31"], Literal["2025-03-31"]]
    volume_basis: None
    selection_rule: Note
    stands: list[PilotStand] = Field(min_length=2, max_length=2)
    summary: dict[str, Any]
    source_sha256: dict[str, Digest] = Field(min_length=6, max_length=6)

    @model_validator(mode="after")
    def restricted_pilot(self):
        if {stand.species for stand in self.stands} != {"sugi", "hinoki"}:
            raise ValueError("pilot needs one sugi and one hinoki")
        if len({stand.stand_uid for stand in self.stands}) != 2:
            raise ValueError("pilot stand IDs must be distinct")
        if len({stand.source_key for stand in self.stands}) != 2:
            raise ValueError("pilot source keys must be distinct")
        if set(self.source_sha256) != PILOT_ASSETS:
            raise ValueError("expected original Tenryu register, map, and codebook checksums")
        return self


def review_template(candidate, factors):
    return Review(
        schema_version=1,
        status="pending",
        candidate_sha256=file_hash(candidate),
        factors_sha256=file_hash(factors),
    ).model_dump(mode="json", exclude={"open_questions"})


def make_snapshot(candidate, factors, position, basis):
    snapshot = Snapshot(
        schema_version=1,
        observed_at=date.fromisoformat(candidate.snapshot_dates[position]),
        date_basis="planning_snapshot",
        crs=candidate.crs,
        parts=[
            StandPart(
                stand_uid=stand.stand_uid,
                source_row_id=f"{stand.stand_uid}-{position}",
                geometry=stand.common_geometry,
                components=[
                    Component(
                        species=row.species,
                        age_years=row.age_years,
                        volume=row.reported_volume,
                        basis=basis,
                    )
                ],
            )
            for stand in sorted(candidate.stands, key=lambda stand: stand.stand_uid)
            for row in [stand.before if position == 0 else stand.after]
        ],
    )
    for stand in candidate.stands:
        if not isclose(shape(stand.common_geometry).area, stand.common_area_m2, abs_tol=1e-6):
            raise ValueError("pilot area does not agree with its geometry")
    groups = prepare_snapshot(snapshot, metric_crs(snapshot.crs), factors)
    if any(part.density_tc_ha is None for rows in groups.values() for part in rows):
        raise ValueError("coefficients do not cover the selected species and ages")
    return snapshot


def read_pinned_inputs(candidate_path, factors_path, review):
    candidate_bytes, factor_bytes = candidate_path.read_bytes(), factors_path.read_bytes()
    for label, payload, expected in (
        ("candidate", candidate_bytes, review.candidate_sha256),
        ("coefficient file", factor_bytes, review.factors_sha256),
    ):
        if hashlib.sha256(payload).hexdigest() != expected:
            raise ValueError(f"{label} does not match the reviewed checksum")
    candidate = Candidate.model_validate_json(candidate_bytes)
    factors = Factors.model_validate_json(factor_bytes)
    if factors.synthetic:
        raise ValueError("synthetic factors cannot be used with the real pilot")
    return candidate, factors, factor_bytes


def prepare_handoff(candidate_path, factors_path, review_path, output):
    review_bytes = review_path.read_bytes()
    review = Review.model_validate_json(review_bytes)
    if review.status == "pending":
        raise ValueError("pending review blocks reviewed Tenryu B0 inputs")
    candidate, factors, factor_bytes = read_pinned_inputs(candidate_path, factors_path, review)
    snapshots = [
        make_snapshot(candidate, factors, index, review.volume_basis) for index in range(2)
    ]
    review_hash = hashlib.sha256(review_bytes).hexdigest()
    label = (
        "Local Tenryu review"
        if review.status == "approved"
        else "Tenryu source-backed assumption, forestry review open,"
    )
    review_reference = f"{label} SHA-256 {review_hash}"
    source_digests = ", ".join(
        f"{key}={value}" for key, value in sorted(candidate.source_sha256.items())
    )
    source_lineage = (
        f"{review_reference}; candidate={review.candidate_sha256}; originals: {source_digests}"
    )

    output.mkdir(parents=True, exist_ok=False)
    assets = []
    for snapshot, name in zip(snapshots, ("before", "after"), strict=True):
        path = output / f"{name}.json"
        write_json(path, snapshot.model_dump(mode="json"))
        snapshot_date = snapshot.observed_at.isoformat()
        register, planning = PORTALS[snapshot_date]
        assets.append(
            Source(
                asset_id=f"tenryu-{name}",
                provider="Shizuoka Prefecture",
                version=snapshot_date,
                filename=path.name,
                snapshot_date=snapshot.observed_at,
                source_page=f"https://opendata.pref.shizuoka.jp/dataset/{register}.html",
                native_crs=candidate.crs,
                attribution=(
                    f"Adapted from the {snapshot_date} Tenryu forest register and planning maps, "
                    f"Shizuoka Prefecture, CC BY 4.0, planning-map catalogue {planning}."
                ),
                lineage=source_lineage,
                license_id="CC-BY-4.0",
                rights="approved",
                rights_evidence=review_reference,
                allowed_uses={"baseline"},
                sha256=file_hash(path),
            )
        )

    factor_copy = output / "factors.json"
    factor_copy.write_bytes(factor_bytes)
    assets.append(
        Source(
            asset_id="tenryu-factors",
            provider="Japan Ministry of the Environment",
            version=factors.version,
            filename=factor_copy.name,
            source_page=review.coefficient_source_page,
            attribution=review.coefficient_attribution,
            lineage=f"{review_reference}; coefficient source: {review.coefficient_source_page}",
            license_id=review.coefficient_license_id,
            rights="approved",
            rights_evidence=review_reference,
            allowed_uses={"baseline"},
            sha256=review.factors_sha256,
        )
    )
    (output / "review.json").write_bytes(review_bytes)
    write_json(
        output / "sources.json",
        {
            "schema_version": Manifest(schema_version=1, assets=assets).schema_version,
            "assets": [source_record(asset) for asset in assets],
        },
    )
    config = RunConfig(
        schema_version=1,
        source_manifest="sources.json",
        before_asset="tenryu-before",
        after_asset="tenryu-after",
        factors_asset="tenryu-factors",
        analysis_crs=candidate.crs,
        synthetic=False,
        min_coverage=1,
        workspace="work",
        review_status=review.status,
    )
    config_path = output / "run.json"
    write_json(config_path, config.model_dump(mode="json"))
    return config_path


def run_scenario(candidate_path, factors_path, review_path, output, *, assume_volume_basis):
    review_bytes = review_path.read_bytes()
    review = Review.model_validate_json(review_bytes)
    candidate, factors, _ = read_pinned_inputs(candidate_path, factors_path, review)
    before, after = (
        make_snapshot(candidate, factors, index, assume_volume_basis) for index in range(2)
    )
    estimates = calculate(before, after, factors, candidate.crs, min_coverage=1)
    if len(estimates) != 2 or any(estimate.delta_tc is None for estimate in estimates):
        raise ValueError("the scenario requires both estimates on full common support")

    species = {stand.stand_uid: stand.species for stand in candidate.stands}
    rows, features = [], []
    for estimate in estimates:
        row = estimate.model_dump(
            mode="json",
            by_alias=True,
            exclude={"geometry", "common_support", "before_rows", "after_rows"},
        )
        row.update(
            species=species[estimate.stand_uid],
            status="provisional_assumption",
            date_basis=before.date_basis,
            assumed_volume_basis=assume_volume_basis,
        )
        rows.append(row)
        features.append(
            {
                **row,
                "geometry": shape(estimate.common_support),
                "reasons": json.dumps(row["reasons"], ensure_ascii=False),
            }
        )

    total_fields = ("same_valid_area_ha", "C0_tC", "C1_tC", "delta_tC", "delta_co2_mass_t")
    report = {
        "schema_version": 1,
        "status": "provisional_assumption",
        "scope": "living above-ground carbon on the same mapped support",
        "date_basis": before.date_basis,
        "assumed_volume_basis": assume_volume_basis,
        "assumed_coefficient_compatibility": True,
        "review_status": review.status,
        "review_sha256": hashlib.sha256(review_bytes).hexdigest(),
        "candidate_sha256": review.candidate_sha256,
        "factors_sha256": review.factors_sha256,
        "factors_version": factors.version,
        "baseline_model_id": BASELINE_MODEL_ID,
        "engine_sha256": engine_hash(),
        "source_sha256": candidate.source_sha256,
        "estimates": rows,
        "totals": {field: sum(row[field] for row in rows) for field in total_fields},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".titrate-scenario-", dir=output.parent) as directory:
        staged = Path(directory) / "scenario"
        staged.mkdir()
        frame = gpd.GeoDataFrame(features, geometry="geometry", crs=candidate.crs)
        frame.to_file(
            staged / "scenario.gpkg",
            layer="scenario_estimates",
            driver="GPKG",
            engine="pyogrio",
            index=False,
        )
        write_json(staged / "scenario.json", report)
        # Reserve the name without replacing a previous scenario or a symlink.
        output.mkdir(exist_ok=False)
        staged.rename(output)
    return output / "scenario.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("review-template", "prepare", "scenario"):
        command = commands.add_parser(name)
        command.add_argument("--candidate", type=Path, required=True)
        command.add_argument("--factors", type=Path, required=True)
        if name != "review-template":
            command.add_argument("--review", type=Path, required=True)
            command.add_argument("--output", type=Path, required=True)
        if name == "scenario":
            command.add_argument(
                "--assume-volume-basis", choices=("m3_total", "m3_per_ha"), required=True
            )
    args = parser.parse_args()
    try:
        if args.command == "review-template":
            print(json.dumps(review_template(args.candidate, args.factors), indent=2))
        elif args.command == "prepare":
            print(prepare_handoff(args.candidate, args.factors, args.review, args.output))
        else:
            print(
                run_scenario(
                    args.candidate,
                    args.factors,
                    args.review,
                    args.output,
                    assume_volume_basis=args.assume_volume_basis,
                )
            )
    except (OSError, ValueError) as error:
        parser.exit(2, f"Tenryu B0: {error}\n")


if __name__ == "__main__":
    main()
