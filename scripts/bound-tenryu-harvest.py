"""Bound the existing Tenryu B1 scenario using its cached optical and B0 artifacts."""

import argparse
import hashlib
from collections import defaultdict
from math import fsum, isclose
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.errors import WindowError
from rasterio.features import geometry_window
from shapely.geometry import shape

from forestcarbon.baseline import metric_crs
from forestcarbon.contracts import BASELINE_MODEL_ID, DISTURBANCE_MODEL_ID, EstimateBundle
from forestcarbon.disturbance import candidate_period
from forestcarbon.optical import cell_intersection_areas, grid, windows
from forestcarbon.pipeline import file_hash, write_json

LOW, CENTRAL, HIGH = 0.15, 0.20, 0.30
REMAINING = 0.0


def check_raster_pair(low, high, low_cutoff, high_cutoff):
    low_period, high_period = candidate_period(low), candidate_period(high)
    tags, high_tags = low.tags(), high.tags()
    transform = low.transform
    if (
        grid(low) != grid(high)
        or low.crs is None
        or not (transform.a > 0 and transform.e < 0 and transform.b == transform.d == 0)
    ):
        raise ValueError("candidate rasters need the same north-up metric grid")
    if (
        low_period != high_period
        or any(
            not tags.get(key) or tags[key] != high_tags.get(key)
            for key in ("before_sha256", "after_sha256", "before_end", "after_start")
        )
        or float(tags["threshold"]) != low_cutoff
        or float(high_tags["threshold"]) != high_cutoff
    ):
        raise ValueError("cutoff rasters must use the same optical inputs and expected cutoffs")
    return low_period


def covered_areas(low, high, support):
    """Return shared visible, broad candidate, and strict candidate area in m²."""
    try:
        region = geometry_window(low, [support])
    except WindowError:
        return 0.0, 0.0, 0.0
    totals = []
    for window in windows(low, region=region):
        broad = low.read(2, window=window, masked=True)
        strict = high.read(2, window=window, masked=True)
        mask = np.ma.getmaskarray(broad)
        if not np.array_equal(mask, np.ma.getmaskarray(strict)):
            raise ValueError("cutoff rasters must have the same valid pixels")
        broad, strict = broad.data[~mask], strict.data[~mask]
        if not (np.isin(broad, (0, 1)).all() and np.isin(strict, (0, 1)).all()):
            raise ValueError("candidate masks must contain only zero or one")
        if np.any(strict > broad):
            raise ValueError("cutoff rasters must have nested candidate masks")
        areas = cell_intersection_areas(low, window, support, ~mask)
        totals.append((areas.sum(), areas[broad == 1].sum(), areas[strict == 1].sum()))
    return tuple(fsum(values) for values in zip(*totals, strict=True))


def change_bounds(before, total, observed, broad, strict, remaining):
    """Return the largest and smallest signed loss under the fixed B1 assumptions."""
    missing = 0.0 if isclose(observed, total, rel_tol=1e-12) else max(0.0, total - observed)
    potential_loss = before * (1 - remaining)
    return -potential_loss * min(total, broad + missing) / total, -potential_loss * min(
        total, strict
    ) / total


def summarize(rows):
    def interval(records):
        if not records:
            return None
        return [round(fsum(row["range"][i] for row in records), 3) for i in (0, 1)]

    grouped = defaultdict(list)
    for row in rows:
        grouped[row["kind"]].append(row)
    report = {}
    for kind, group in sorted(grouped.items()):
        usable = [row for row in group if row["range"] is not None]
        estimated = [row for row in usable if row["central"] is not None]
        report[kind] = {
            "stand_count": len(group),
            "with_b0_support": len(usable),
            "without_b0_support": len(group) - len(usable),
            "without_optical_support": sum(not row["observed"] for row in usable),
            "partial_optical_support": sum(row["partial"] for row in usable),
            "all_with_b0_before_tC": round(fsum(row["before_tc"] for row in usable), 3),
            "all_with_b0_bounds_tC": interval(usable),
            "point_estimate_subset_count": len(estimated),
            "point_estimate_subset_bounds_tC": interval(estimated),
            "point_estimate_subset_central_tC": (
                round(fsum(row["central"] for row in estimated), 3) if estimated else None
            ),
        }
    return report


def read_b1(folder, cutoff, inventory_hash):
    report_path = folder / f"b1-{cutoff}.json"
    data = report_path.read_bytes()
    model = EstimateBundle.model_validate_json(data)
    params = model.b1_parameters
    if (
        model.model_id != DISTURBANCE_MODEL_ID
        or model.synthetic
        or model.date_basis != "planning_snapshot"
        or model.review_status != "source_assumption"
        or params is None
        or params.inventory_sha256 != inventory_hash
        or not params.planning_dates_allowed
        or params.remaining_fraction != REMAINING
    ):
        raise ValueError("B1 must belong to the pinned Tenryu B0 scenario")
    candidate = folder / f"cleared-{cutoff}.tif"
    sources = [source for source in model.sources if source.filename == candidate.name]
    if (
        len(sources) != 1
        or sources[0].rights != "approved"
        or "baseline" not in sources[0].allowed_uses
        or file_hash(candidate) != sources[0].sha256
    ):
        raise ValueError("candidate raster differs from the pinned B1 input")
    return (
        model,
        candidate,
        {
            "report_sha256": hashlib.sha256(data).hexdigest(),
            "candidate_sha256": sources[0].sha256,
        },
    )


def year_bounds(year_folder, memberships):
    data = (year_folder / "work" / "estimate.json").read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    b0 = EstimateBundle.model_validate_json(data)
    if (
        b0.model_id != BASELINE_MODEL_ID
        or b0.synthetic
        or b0.date_basis != "planning_snapshot"
        or b0.review_status != "source_assumption"
    ):
        raise ValueError("expected the real Tenryu planning-snapshot B0 scenario")
    _, low_path, low_identity = read_b1(year_folder, LOW, digest)
    _, high_path, high_identity = read_b1(year_folder, HIGH, digest)
    central, _, central_identity = read_b1(year_folder, CENTRAL, digest)

    inventory = {row.stand_uid: row for row in b0.estimates}
    point = {row.stand_uid: row.delta_tc for row in central.estimates}
    if (
        len(inventory) != len(b0.estimates)
        or len(point) != len(central.estimates)
        or set(inventory) != set(point)
        or set(inventory) - set(memberships)
    ):
        raise ValueError("inventory and B1 stands do not match the run membership")
    results = []

    with (
        rasterio.Env(GDAL_PAM_ENABLED="NO"),
        rasterio.open(low_path, driver="GTiff") as low,
        rasterio.open(high_path, driver="GTiff") as high,
    ):
        if low.files != [str(low_path)] or high.files != [str(high_path)]:
            raise ValueError("candidate rasters must be self-contained")
        period = check_raster_pair(low, high, LOW, HIGH)
        if metric_crs(low.crs) != metric_crs(b0.analysis_crs):
            raise ValueError("candidate and B0 CRS differ")
        for uid, kind in memberships.items():
            row = inventory.get(uid)
            if row is None or row.status != "experimental":
                results.append({"kind": kind, "range": None})
                continue
            if (
                row.c0_tc is None
                or row.common_support is None
                or not row.t0 <= period[0] <= period[1] <= row.t1
            ):
                raise ValueError("B0 stock or observation window is incompatible")
            support = shape(row.common_support)
            if (
                support.geom_type not in {"Polygon", "MultiPolygon"}
                or not support.is_valid
                or support.area <= 0
                or not isclose(support.area / 10_000, row.same_valid_area_ha, rel_tol=1e-9)
            ):
                raise ValueError("B0 common support must be a valid polygon matching its area")
            observed, broad, strict = covered_areas(low, high, support)
            lower, upper = change_bounds(
                row.c0_tc, support.area, observed, broad, strict, REMAINING
            )
            center = point[uid]
            if center is not None and not lower - 1e-8 <= center <= upper + 1e-8:
                raise ValueError("central B1 estimate falls outside the scenario bounds")
            results.append(
                {
                    "kind": kind,
                    "range": (lower, upper),
                    "before_tc": row.c0_tc,
                    "observed": observed > 0,
                    "partial": not isclose(observed, support.area, rel_tol=1e-12),
                    "central": center,
                }
            )

    for path, identity in ((low_path, low_identity), (high_path, high_identity)):
        if file_hash(path) != identity["candidate_sha256"]:
            raise ValueError("candidate raster changed during calculation")
    return results, {
        "inventory_sha256": digest,
        "cutoffs": {
            str(LOW): low_identity,
            str(CENTRAL): central_identity,
            str(HIGH): high_identity,
        },
    }


def report(run):
    run = run.resolve(strict=True)
    membership_path = run / "results.gpkg"
    digest = file_hash(membership_path)
    memberships = gpd.read_file(
        membership_path, columns=["index", "kind", "drop_year"], ignore_geometry=True
    ).set_index("index")
    if (
        memberships.empty
        or not memberships.index.is_unique
        or not set(memberships.kind) <= {"lead", "control"}
        or memberships.drop_year.isna().any()
    ):
        raise ValueError("expected unique lead and control members with assigned drop years")
    rows, identities = [], {}
    for year, entries in memberships.groupby("drop_year"):
        if int(year) != year or not 2018 <= year <= 2024:
            raise ValueError("unexpected clearing year in the cached pilot")
        results, fingerprints = year_bounds(run / str(int(year)), entries.kind.to_dict())
        rows.extend(results)
        identities[str(int(year))] = fingerprints
    if file_hash(membership_path) != digest:
        raise ValueError("pilot membership changed during calculation")
    return {
        "schema_version": 1,
        "status": "conditional_scenario_bounds",
        "date_basis": "planning_snapshot",
        "review_status": "source_assumption",
        "statistical_coverage": None,
        "remaining_fraction": REMAINING,
        "nbr_cutoffs": [LOW, CENTRAL, HIGH],
        "membership_sha256": digest,
        "input_fingerprints_by_year": identities,
        "groups": summarize(rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="Existing local harvest-estimate work directory")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        artifact = report(args.run)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        write_json(args.output, artifact)
    except (OSError, ValueError, KeyError, rasterio.errors.RasterioError) as error:
        parser.exit(2, f"Tenryu harvest bounds: {error}\n")
    print(args.output)
