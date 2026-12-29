"""An explicit, no-growth carbon-loss scenario over common inventory support."""

import hashlib
from datetime import date
from math import fsum, isclose

import numpy as np
import rasterio
from rasterio.errors import WindowError
from rasterio.features import geometry_window
from shapely.geometry import shape

from . import __version__
from .baseline import metric_crs
from .contracts import (
    BASELINE_MODEL_ID,
    DISTURBANCE_MODEL_ID,
    DisturbanceParameters,
    Estimate,
    EstimateBundle,
    Source,
)
from .optical import cell_intersection_areas, windows
from .pipeline import canonical, engine_hash, file_hash, load_document, source_record, write_json


def candidate_period(dataset):
    tags = dataset.tags()
    if tags.get("result_kind") != "optical_disturbance_candidate" or dataset.descriptions != (
        "nbr_loss",
        "candidate",
    ):
        raise ValueError("candidate raster must use the screen-optical output format")
    try:
        before_start, before_end, after_start, after_end = (
            date.fromisoformat(tags[key])
            for key in ("before_start", "before_end", "after_start", "after_end")
        )
    except KeyError as error:
        raise ValueError("candidate raster is missing an optical date bound") from error
    if not before_start <= before_end < after_start <= after_end:
        raise ValueError("candidate raster optical windows must be ordered and nonoverlapping")
    return before_start, after_end


def covered_areas(dataset, support):
    try:
        bounds = geometry_window(dataset, [support])
    except WindowError:
        return 0.0, 0.0

    valid_areas = []
    candidate_areas = []
    for window in windows(dataset, region=bounds):
        raster = dataset.read(2, window=window, masked=True)
        valid = ~np.ma.getmaskarray(raster)
        values = raster.data[valid]
        if not np.isin(values, (0, 1)).all():
            raise ValueError("unmasked candidate values must be zero or one")
        areas = cell_intersection_areas(dataset, window, support, valid)
        valid_areas.append(float(areas.sum()))
        candidate_areas.append(float(areas[values == 1].sum()))
    return fsum(valid_areas), fsum(candidate_areas)


def scenario_row(row, dataset, period, dates_usable, remaining_fraction):
    if row.status == "no_estimate":
        return row
    support = shape(row.common_support) if row.common_support is not None else None
    if (
        row.c0_tc is None
        or support is None
        or support.geom_type not in {"Polygon", "MultiPolygon"}
        or not support.is_valid
        or support.area <= 0
        or not isclose(support.area / 10_000, row.same_valid_area_ha, rel_tol=1e-9)
    ):
        raise ValueError(f"inventory estimate has invalid stock or support for {row.stand_uid}")
    if not dates_usable:
        reason = "inventory_dates_not_observations"
    elif not row.t0 <= period[0] <= period[1] <= row.t1:
        reason = "optical_dates_outside_interval"
    else:
        coverage, candidates = covered_areas(dataset, support)
        # Only allow numerical rounding in the accumulation of polygon intersection areas.
        if isclose(coverage, support.area, rel_tol=1e-12):
            loss_fraction = min(1.0, candidates / support.area) * (1 - remaining_fraction)
            delta = -row.c0_tc * loss_fraction if loss_fraction else 0.0
            return Estimate.model_validate(
                row.model_dump()
                | {
                    "c1_tc": row.c0_tc + delta,
                    "delta_tc": delta,
                    "delta_co2_mass_t": delta * (44 / 12),
                }
            )
        reason = "incomplete_optical_support"
    return row.model_copy(
        update={
            "status": "no_estimate",
            "reasons": sorted(set(row.reasons) | {reason}),
            "c0_tc": None,
            "c1_tc": None,
            "delta_tc": None,
            "delta_co2_mass_t": None,
        }
    )


def estimate_disturbance(
    inventory_path,
    candidate_path,
    source_path,
    remaining_fraction,
    output,
    *,
    allow_planning_dates=False,
    code_commit=None,
):
    payload = inventory_path.read_bytes()
    inventory = EstimateBundle.model_validate_json(payload)
    if inventory.model_id != BASELINE_MODEL_ID:
        raise ValueError("disturbance estimation requires a B0 inventory estimate bundle")
    parameters = DisturbanceParameters(
        inventory_sha256=hashlib.sha256(payload).hexdigest(),
        remaining_fraction=remaining_fraction,
        planning_dates_allowed=allow_planning_dates,
        code_commit=code_commit,
    )
    if output.suffix.lower() != ".json":
        raise ValueError("disturbance estimate output must end with .json")
    candidate = Source.model_validate(load_document(source_path))
    rights = "synthetic" if inventory.synthetic else "approved"
    if not inventory.sources or any(
        source.rights != rights or "baseline" not in source.allowed_uses
        for source in [*inventory.sources, candidate]
    ):
        raise ValueError("inventory and candidate must both be authorized for baseline use")
    if candidate.asset_id in {source.asset_id for source in inventory.sources}:
        raise ValueError("candidate asset ID must be distinct from inventory assets")
    candidate_path = candidate_path.resolve(strict=True)
    if candidate.filename != candidate_path.name or file_hash(candidate_path) != candidate.sha256:
        raise ValueError("candidate filename or checksum mismatch")

    with (
        rasterio.Env(GDAL_PAM_ENABLED="NO"),
        rasterio.open(candidate_path, driver="GTiff") as dataset,
    ):
        if dataset.files != [str(candidate_path)]:
            raise ValueError("candidate must be a self-contained GeoTIFF")
        transform = dataset.transform
        if (
            dataset.crs is None
            or metric_crs(dataset.crs) != metric_crs(inventory.analysis_crs)
            or not (transform.a > 0 and transform.e < 0 and transform.b == transform.d == 0)
        ):
            raise ValueError("candidate must use the inventory's north-up projected metric grid")
        period = candidate_period(dataset)
        # Planning dates stay on the bundle, so the evaluator still refuses to score it.
        dates_usable = inventory.date_basis == "observation" or allow_planning_dates
        estimates = [
            scenario_row(row, dataset, period, dates_usable, parameters.remaining_fraction)
            for row in inventory.estimates
        ]

    if file_hash(candidate_path) != candidate.sha256:
        raise ValueError("candidate changed during disturbance estimation")
    software = engine_hash()
    provenance = parameters.model_dump(mode="json")
    artifact = inventory.model_dump(mode="json", by_alias=True, exclude={"estimates", "sources"})
    artifact.update(
        model_id=DISTURBANCE_MODEL_ID,
        run_id=hashlib.sha256(
            canonical([software, provenance, source_record(candidate)])
        ).hexdigest(),
        engine_version=__version__,
        engine_sha256=software,
        b1_parameters=provenance,
        sources=[source_record(source) for source in [*inventory.sources, candidate]],
        estimates=[row.model_dump(mode="json", by_alias=True) for row in estimates],
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, artifact)
    return output
