"""Compare inventory change with two annual maps of above-ground biomass density."""

import hashlib
from contextlib import ExitStack
from math import fsum, isclose

import numpy as np
import rasterio
from pydantic import Field, model_validator
from pyproj import Transformer
from rasterio.errors import WindowError
from rasterio.features import geometry_window
from shapely import transform
from shapely.geometry import shape

from . import __version__
from .baseline import metric_crs
from .contracts import BASELINE_MODEL_ID, Contract, EstimateBundle, Source, Versioned
from .optical import cell_intersection_areas, grid, windows
from .pipeline import engine_hash, file_hash, source_record, write_json


class AnnualMap(Contract):
    map_year: int = Field(strict=True, ge=1, le=9999)
    source: Source


class ComparatorManifest(Versioned):
    before: AnnualMap
    after: AnnualMap
    carbon_fraction: float = Field(gt=0, le=1)
    carbon_fraction_evidence: str = Field(min_length=1)
    dependence_note: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_maps(self):
        if self.before.map_year >= self.after.map_year:
            raise ValueError("annual comparator years must be strictly ordered")
        left, right = self.before.source, self.after.source
        if left.asset_id == right.asset_id or left.filename == right.filename:
            raise ValueError("annual comparator maps need distinct IDs and filenames")
        return self


def paired_stocks(before, after, support):
    try:
        region = geometry_window(before, [support])
    except WindowError:
        return 0.0, 0.0, 0.0
    totals = []
    for window in windows(before, region=region):
        left = before.read(1, window=window, masked=True).astype("float64")
        right = after.read(1, window=window, masked=True).astype("float64")
        valid = (
            ~np.ma.getmaskarray(left)
            & ~np.ma.getmaskarray(right)
            & np.isfinite(left.data)
            & np.isfinite(right.data)
            & (left.data >= 0)
            & (right.data >= 0)
        )
        areas_ha = cell_intersection_areas(before, window, support, valid) / 10_000
        totals.append(
            (
                areas_ha.sum(),
                np.dot(areas_ha, left.data[valid]),
                np.dot(areas_ha, right.data[valid]),
            )
        )
    return tuple(fsum(values) for values in zip(*totals, strict=True))


def compare_stand(row, inventory, manifest, maps, projector):
    result = {
        "stand_uid": row.stand_uid,
        "inventory_t0": row.t0.isoformat(),
        "inventory_t1": row.t1.isoformat(),
        "b0_delta_tC": row.delta_tc,
        "support_ha": None,
        "paired_valid_ha": None,
        "b2_C0_tC": None,
        "b2_C1_tC": None,
        "b2_delta_tC": None,
        "b2_minus_b0_delta_tC": None,
        "status": "no_estimate",
    }
    if row.status != "experimental" or row.common_support is None or row.delta_tc is None:
        return result | {"reason": "missing_inventory_estimate"}
    if inventory.date_basis != "observation":
        return result | {"reason": "inventory_dates_not_observations"}
    if (row.t0.year, row.t1.year) != (manifest.before.map_year, manifest.after.map_year):
        return result | {"reason": "map_years_do_not_match"}

    support = shape(row.common_support)
    if (
        support.geom_type not in {"Polygon", "MultiPolygon"}
        or not support.is_valid
        or not isclose(support.area / 10_000, row.same_valid_area_ha, rel_tol=1e-9)
        or support.area <= 0
    ):
        raise ValueError(f"invalid inventory support for {row.stand_uid}")
    if projector is not None:
        support = transform(support, projector.transform, interleaved=False)
        if not support.is_valid or support.area <= 0:
            raise ValueError(f"could not project inventory support for {row.stand_uid}")

    observed_area, mass0, mass1 = paired_stocks(*maps, support)
    support_ha = support.area / 10_000
    result |= {"support_ha": support_ha, "paired_valid_ha": observed_area}
    if not isclose(observed_area, support_ha, rel_tol=1e-9):
        return result | {"reason": "incomplete_paired_raster_support"}

    c0, c1 = mass0 * manifest.carbon_fraction, mass1 * manifest.carbon_fraction
    delta = c1 - c0
    return result | {
        "b2_C0_tC": c0,
        "b2_C1_tC": c1,
        "b2_delta_tC": delta,
        "b2_minus_b0_delta_tC": delta - row.delta_tc,
        "status": "experimental",
        "reason": None,
    }


def compare_stock(inventory_path, manifest_path, input_dir, output, *, code_commit=None):
    if output.suffix.lower() != ".json":
        raise ValueError("stock comparison output must end with .json")
    inventory_bytes, manifest_bytes = inventory_path.read_bytes(), manifest_path.read_bytes()
    inventory = EstimateBundle.model_validate_json(inventory_bytes)
    manifest = ComparatorManifest.model_validate_json(manifest_bytes)
    if inventory.model_id != BASELINE_MODEL_ID or not inventory.sources:
        raise ValueError("stock comparison requires a B0 inventory estimate bundle with provenance")
    assets = [manifest.before.source, manifest.after.source]
    rights = "synthetic" if inventory.synthetic else "approved"
    if any(
        source.rights != rights or "baseline" not in source.allowed_uses
        for source in [*inventory.sources, *assets]
    ):
        raise ValueError("inventory and maps must be authorized for baseline use")

    input_dir = input_dir.resolve(strict=True)
    paths = [(input_dir / source.filename).resolve(strict=True) for source in assets]
    for path, source in zip(paths, assets, strict=True):
        if (
            path.parent != input_dir
            or path.name != source.filename
            or file_hash(path) != source.sha256
        ):
            raise ValueError(f"local map filename or checksum mismatch for {source.asset_id}")

    with rasterio.Env(GDAL_PAM_ENABLED="NO"), ExitStack() as stack:
        maps = [stack.enter_context(rasterio.open(path, driver="GTiff")) for path in paths]
        for dataset, path in zip(maps, paths, strict=True):
            if dataset.files != [str(path)]:
                raise ValueError("annual maps must be self-contained GeoTIFFs")
            if (
                dataset.descriptions != ("agb_density",)
                or dataset.units != ("Mg/ha",)
                or dataset.scales != (1.0,)
                or dataset.offsets != (0.0,)
            ):
                raise ValueError("annual maps must store decoded agb_density in Mg/ha")
        affine = maps[0].transform
        if (
            maps[0].crs is None
            or grid(maps[0]) != grid(maps[1])
            or not (affine.a > 0 and affine.e < 0 and affine.b == affine.d == 0)
        ):
            raise ValueError("annual maps must share a north-up projected metric grid")
        inventory_crs, map_crs = metric_crs(inventory.analysis_crs), metric_crs(maps[0].crs)
        projector = (
            None
            if inventory_crs == map_crs
            else Transformer.from_crs(inventory_crs, map_crs, always_xy=True)
        )
        rows = [
            compare_stand(row, inventory, manifest, maps, projector) for row in inventory.estimates
        ]
        pixel_size = [affine.a, -affine.e]
    for path, source in zip(paths, assets, strict=True):
        if file_hash(path) != source.sha256:
            raise ValueError(f"annual map changed during comparison for {source.asset_id}")

    count = sum(row["status"] == "experimental" for row in rows)
    report = {
        "schema_version": 1,
        "model_id": "B2-annual-stock-v1",
        "status": "experimental" if count else "blocked_no_comparable_stands",
        "temporal_resolution": "annual",
        "synthetic": inventory.synthetic,
        "map_years": [manifest.before.map_year, manifest.after.map_year],
        "map_crs": map_crs.to_string(),
        "pixel_size_m": pixel_size,
        "carbon_fraction": manifest.carbon_fraction,
        "carbon_fraction_evidence": manifest.carbon_fraction_evidence,
        "dependence_note": manifest.dependence_note,
        "inventory_sha256": hashlib.sha256(inventory_bytes).hexdigest(),
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "sources": [source_record(source) for source in assets],
        "engine_sha256": engine_hash(),
        "engine_version": __version__,
        "code_commit": code_commit,
        "comparable_stand_count": count,
        "stands": rows,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, report)
    return 0 if count else 2
