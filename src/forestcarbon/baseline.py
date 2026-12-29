"""Volume-based B0 baseline on common valid vector support."""

from collections import defaultdict
from contextlib import nullcontext
from dataclasses import dataclass
from math import fsum, isclose, isfinite

from pyproj import CRS, Transformer
from shapely import STRtree, get_coordinates, transform, union_all
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry

from .contracts import Estimate, Factors, StandPart


@dataclass(frozen=True)
class PreparedPart:
    part: StandPart
    geometry: BaseGeometry
    density_tc_ha: float | None
    reasons: tuple[str, ...]


def metric_crs(value):
    crs = CRS.from_user_input(value)
    if (
        not crs.is_projected
        or len(crs.axis_info) != 2
        or any(not isclose(axis.unit_conversion_factor, 1.0) for axis in crs.axis_info)
    ):
        raise ValueError("analysis CRS must be a two-dimensional projected metre CRS")
    return crs


def project_geometry(part, transformer):
    geometry = shape(part.geometry)
    if (
        geometry.geom_type not in {"Polygon", "MultiPolygon"}
        or geometry.is_empty
        or geometry.has_z
        or getattr(geometry, "has_m", False)
        or not all(isfinite(value) for xy in get_coordinates(geometry) for value in xy)
        or not geometry.is_valid
    ):
        raise ValueError(f"invalid 2D polygon for row {part.source_row_id}")
    projected = transform(geometry, transformer.transform, interleaved=False)
    if not projected.is_valid or not isfinite(projected.area) or projected.area <= 0:
        raise ValueError(f"invalid projected polygon for row {part.source_row_id}")
    return projected


def polygonal(geometry):
    """Drop the points and lines left where polygons only touch."""
    parts = getattr(geometry, "geoms", [geometry])
    return union_all([part for part in parts if part.geom_type in {"Polygon", "MultiPolygon"}])


def density(part, area_ha, factors):
    terms = []
    reasons = set()
    if not part.components:
        return None, ("missing_components",)
    for component in part.components:
        if component.volume is None:
            reasons.add("missing_volume")
            continue
        if component.age_years is None:
            reasons.add("missing_age")
            continue
        factor = next(
            (
                row
                for row in factors.factors
                if row.species == component.species
                and row.min_age_years <= component.age_years
                and (row.max_age_years is None or component.age_years <= row.max_age_years)
            ),
            None,
        )
        if factor is None:
            reasons.add("unsupported_factor")
            continue
        volume = component.volume
        if component.basis == "m3_total":
            volume /= area_ha
        terms.append(
            volume * factor.wood_density_mg_m3 * factor.biomass_expansion * factor.carbon_fraction
        )
    if reasons:
        return None, tuple(sorted(reasons))
    result = fsum(terms)
    if not isfinite(result):
        raise ValueError(f"nonfinite carbon density for row {part.source_row_id}")
    return result, ()


def prepare_snapshot(snapshot, analysis_crs, factors):
    transformer = Transformer.from_crs(snapshot.crs, analysis_crs, always_xy=True)
    grouped = defaultdict(list)
    rows = []
    for part in sorted(snapshot.parts, key=lambda row: row.source_row_id):
        geometry = project_geometry(part, transformer)
        value, reasons = density(part, geometry.area / 10_000, factors)
        row = PreparedPart(part, geometry, value, reasons)
        grouped[part.stand_uid].append(row)
        rows.append(row)

    geometries = [row.geometry for row in rows]
    candidates = STRtree(geometries).query(geometries, predicate="intersects")
    for left, right in zip(*candidates, strict=True):
        if left < right and geometries[left].intersection(geometries[right]).area > 0:
            raise ValueError(
                f"snapshot polygons overlap: {rows[left].part.source_row_id}, "
                f"{rows[right].part.source_row_id}"
            )
    return grouped


def estimate(stand_uid, dates, before, after, min_coverage):
    footprint = union_all([row.geometry for row in (*before, *after)])
    support = []
    before_terms = []
    after_terms = []
    reasons = {reason for row in (*before, *after) for reason in row.reasons}
    index = STRtree([row.geometry for row in after])
    for left in before:
        for right_index in sorted(index.query(left.geometry, predicate="intersects")):
            right = after[right_index]
            if left.density_tc_ha is None or right.density_tc_ha is None:
                continue
            shared = polygonal(left.geometry.intersection(right.geometry))
            area_ha = shared.area / 10_000
            if area_ha > 0:
                support.append(shared)
                before_terms.append(area_ha * left.density_tc_ha)
                after_terms.append(area_ha * right.density_tc_ha)

    common = polygonal(union_all(support))
    coverage = common.area / footprint.area
    if coverage > 1 and isclose(coverage, 1, abs_tol=1e-12):
        coverage = 1.0
    c0 = c1 = change = None
    if common.is_empty:
        reasons.add("no_common_valid_area")
    elif coverage < min_coverage:
        reasons.add("insufficient_coverage")
    else:
        c0, c1 = fsum(before_terms), fsum(after_terms)
        change = c1 - c0
    if coverage < 1 and not isclose(coverage, 1, abs_tol=1e-12):
        reasons.add("partial_coverage")

    return Estimate(
        stand_uid=stand_uid,
        t0=dates[0],
        t1=dates[1],
        geometry=mapping(footprint),
        common_support=None if common.is_empty else mapping(common),
        before_rows=[row.part.source_row_id for row in before],
        after_rows=[row.part.source_row_id for row in after],
        same_valid_area_ha=common.area / 10_000,
        coverage=coverage,
        c0_tc=c0,
        c1_tc=c1,
        delta_tc=change,
        delta_co2_mass_t=None if change is None else change * (44 / 12),
        status="no_estimate" if change is None else "experimental",
        reasons=sorted(reasons),
    )


def validate_period(before, after):
    if before.observed_at >= after.observed_at:
        raise ValueError("before date must predate the after date")
    if before.date_basis != after.date_basis:
        raise ValueError("observation and planning snapshot dates cannot be combined")


def calculate(before, after, factors: Factors, analysis_crs, min_coverage, *, trace_stage=None):
    validate_period(before, after)
    scope = trace_stage or nullcontext
    with scope("geospatial"):
        crs = metric_crs(analysis_crs)
        left = prepare_snapshot(before, crs, factors)
        right = prepare_snapshot(after, crs, factors)
    dates = (before.observed_at, after.observed_at)
    with scope("computation"):
        return [
            estimate(
                stand_uid, dates, left.get(stand_uid, []), right.get(stand_uid, []), min_coverage
            )
            for stand_uid in sorted(left.keys() | right.keys())
        ]
