"""Screen aligned, externally quality-masked reflectance composites for disturbance."""

from datetime import date
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.shutil import copy as copy_raster
from rasterio.windows import Window
from shapely import area, box, intersection

from .baseline import metric_crs
from .pipeline import file_hash, publish_file

NODATA = -9999.0
BANDS = ("nir", "swir2", "valid")


def observation_period(dataset):
    if dataset.descriptions != BANDS:
        raise ValueError("composites must provide exactly three bands named nir, swir2 and valid")
    tags = dataset.tags()
    start = date.fromisoformat(tags["observation_start"])
    end = date.fromisoformat(tags["observation_end"])
    if start > end:
        raise ValueError("composite observation dates are out of order")
    return start, end


def grid(dataset):
    return dataset.crs, dataset.transform, dataset.shape


def windows(dataset, *, size=512, region=None):
    if region is None:
        region = Window(0, 0, dataset.width, dataset.height)
    first_row, first_column = int(region.row_off), int(region.col_off)
    row_end, column_end = first_row + int(region.height), first_column + int(region.width)
    for row in range(first_row, row_end, size):
        for column in range(first_column, column_end, size):
            yield Window(column, row, min(size, column_end - column), min(size, row_end - row))


def cell_intersection_areas(dataset, window, support, valid):
    """Measure valid north-up grid cells against support in the raster CRS."""
    rows, cols = np.nonzero(valid)
    transform = dataset.window_transform(window)
    left = transform.c + cols * transform.a
    top = transform.f + rows * transform.e
    cells = box(left, top + transform.e, left + transform.a, top)
    return area(intersection(cells, support))


def reflectance(dataset, window):
    values = dataset.read(window=window, masked=True).astype("float64")
    nir, swir, quality = values.data
    valid = (
        (quality == 1)
        & ~np.ma.getmaskarray(values).any(axis=0)
        & np.isfinite(values.data).all(axis=0)
        & (nir >= 0)
        & (swir >= 0)
        & ((nir + swir) > 0)
    )
    return values.data[:2], valid


def nbr(dataset, window):
    (nir, swir), valid = reflectance(dataset, window)
    result = np.full(nir.shape, np.nan)
    np.divide(nir - swir, nir + swir, where=valid, out=result)
    return result


def screen(before_path, after_path, output, threshold):
    if not isfinite(threshold) or not 0 < threshold <= 2:
        raise ValueError("NBR loss threshold must be greater than zero and at most two")
    if output.suffix.lower() not in {".tif", ".tiff"}:
        raise ValueError("optical output must end with .tif or .tiff")
    output.parent.mkdir(parents=True, exist_ok=True)
    before_hash, after_hash = file_hash(before_path), file_hash(after_path)
    with (
        rasterio.open(before_path) as before,
        rasterio.open(after_path) as after,
        TemporaryDirectory(prefix=".titrate-", dir=output.parent) as staging,
    ):
        if before.crs is None or grid(before) != grid(after):
            raise ValueError("optical composites must have the same CRS, grid and extent")
        metric_crs(before.crs)
        before_period, after_period = observation_period(before), observation_period(after)
        if before_period[1] >= after_period[0]:
            raise ValueError("optical observations must be ordered and nonoverlapping")
        raw = Path(staging) / "candidate-grid.tif"
        cog = Path(staging) / "candidate-cog.tif"
        with rasterio.open(
            raw,
            "w",
            driver="GTiff",
            width=before.width,
            height=before.height,
            count=2,
            dtype="float32",
            crs=before.crs,
            transform=before.transform,
            nodata=NODATA,
        ) as destination:
            for window in windows(before):
                loss = nbr(before, window) - nbr(after, window)
                valid = np.isfinite(loss)
                destination.write(np.where(valid, loss, NODATA).astype("float32"), 1, window=window)
                destination.write(
                    np.where(valid, loss >= threshold, NODATA).astype("float32"),
                    2,
                    window=window,
                )
            destination.set_band_description(1, "nbr_loss")
            destination.set_band_description(2, "candidate")
            destination.update_tags(
                schema_version=1,
                result_kind="optical_disturbance_candidate",
                before_sha256=before_hash,
                after_sha256=after_hash,
                before_start=before_period[0].isoformat(),
                before_end=before_period[1].isoformat(),
                after_start=after_period[0].isoformat(),
                after_end=after_period[1].isoformat(),
                threshold=threshold,
            )
        if before_hash != file_hash(before_path) or after_hash != file_hash(after_path):
            raise ValueError("an input composite changed during screening")
        copy_raster(raw, cog, driver="COG", compress="DEFLATE", resampling="nearest")
        publish_file(cog, output)
    return output
