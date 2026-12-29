"""Check which clear-cut leads have LiDAR canopy heights from before the clearing.

Prints aggregates. The optional GeoPackage holds stand locations and must stay local.
"""

import argparse
import json
import tempfile
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds

from forestcarbon.pipeline import file_hash

SOURCES = Path(__file__).resolve().parents[1] / "configs/tenryu-height-maps.json"
YEAR = "計測年度"  # Survey fiscal year; "欠測" marks no survey.
MIN_VALID = 0.8
FOREST_M = 10  # Median canopy height that indicates standing forest.
NEXT_SURVEY = 2021  # Shizuoka labels its later Hamamatsu survey FY2021 (R3).
PARTS = {".tif": "height.tif", ".tfw": "height.tfw"}
PARTS |= {suffix: f"index{suffix}" for suffix in (".shp", ".shx", ".dbf", ".prj")}


def unpack(archive, folder):
    """Copy the raster and index to plain names. The archive uses Shift JIS names."""
    with ZipFile(archive, metadata_encoding="cp932") as source:
        for item in source.infolist():
            name = PARTS.get(Path(item.filename).suffix)
            if name:
                (folder / name).write_bytes(source.read(item))
    return folder / "height.tif", folder / "index.shp"


def heights(raster, geometry):
    """Valid heights at pixel centres inside a stand, and the number of centres."""
    left, bottom, right, top = geometry.bounds
    window = from_bounds(left, bottom, right, top, raster.transform)
    window = window.round_offsets().round_lengths()
    window = rasterio.windows.Window(
        window.col_off - 1, window.row_off - 1, window.width + 2, window.height + 2
    )
    values = raster.read(1, window=window, boundless=True, masked=True)
    inside = geometry_mask([geometry], values.shape, raster.window_transform(window), invert=True)
    kept = values[inside]
    return kept.compressed(), int(inside.sum())


def survey_year(index, geometry):
    """The single survey year under a stand, or None if it is missing or mixed."""
    touched = index.geometry.intersection(geometry).area > 0.01 * geometry.area
    years = set(index.loc[touched, YEAR])
    return int(years.pop()) if len(years) == 1 and next(iter(years)).isdigit() else None


def measure(leads, sheets, index):
    """Add survey year, valid share and median canopy height to each stand."""
    measured = leads.copy()
    years, shares, medians = [], [], []
    for geometry in leads.geometry:
        parts = [heights(raster, geometry) for raster in sheets]
        values, total = np.concatenate([part[0] for part in parts]), parts[0][1]
        years.append(survey_year(index, geometry))
        shares.append(len(values) / total if total else 0.0)
        medians.append(float(np.median(values)) if len(values) else None)
    measured["survey_year"], measured["valid_share"] = years, shares
    measured["median_height_m"] = medians
    measured["covered"] = measured["survey_year"].notna() & (measured["valid_share"] >= MIN_VALID)
    return measured


def summarize(measured):
    def group(rows):
        covered = rows[rows["covered"]]
        height = covered["median_height_m"]
        return {
            "stands": len(rows),
            "covered": len(covered),
            "covered_by_survey_year": dict(
                sorted(Counter(str(int(year)) for year in covered["survey_year"]).items())
            ),
            "median_height_m": round(float(height.median()), 1) if len(covered) else None,
            "stands_at_least_10_m": int((height >= FOREST_M).sum()),
        }

    lead = measured["kind"] == "lead"
    supported = measured[lead & measured["supported"]]
    covered = supported[supported["covered"]]
    forest = covered[covered["median_height_m"] >= FOREST_M]
    cleared_first = forest[forest["drop_year"] < NEXT_SURVEY]
    return {
        "supported_leads": group(supported),
        "other_leads": group(measured[lead & ~measured["supported"]]),
        "comparison_stands": group(measured[~lead]),
        "supported_covered_area_ha": round(float(covered.area.sum()) / 10_000, 1),
        "supported_covered_by_drop_year": dict(
            sorted(Counter(str(year) for year in covered["drop_year"]).items())
        ),
        "forest_measured_then_cleared_before_fy2021": {
            "stands": len(cleared_first),
            "area_ha": round(float(cleared_first.area.sum()) / 10_000, 1),
        },
        "surveyed_before_last_forest_year": int(
            (covered["survey_year"] < covered["last_forest_year"]).sum()
        ),
    }


def run(leads_path, archives, output=None):
    pinned = {
        sheet["sha256"]: sheet["sheet"] for sheet in json.loads(SOURCES.read_text())["sheets"]
    }
    found = {file_hash(path): path for path in archives}
    if set(found) != set(pinned):
        raise ValueError("Height-map archives do not match the pinned checksums.")
    leads = gpd.read_file(leads_path)
    with tempfile.TemporaryDirectory() as folder:
        sheets, index = [], None
        for digest, path in found.items():
            target = Path(folder, digest)
            target.mkdir()
            raster, shapes = unpack(path, target)
            sheets.append(rasterio.open(raster))
            if index is None:
                index = gpd.read_file(shapes, encoding="cp932").to_crs(leads.crs)
                index = index[index.geometry.notna()]
                index["geometry"] = index.geometry.make_valid()
        measured = measure(leads, sheets, index)
        for sheet in sheets:
            sheet.close()
    if output:
        measured.to_file(output, driver="GPKG")
    return {
        "schema_version": 1,
        "status": "coverage_only",
        "min_valid_share": MIN_VALID,
        "leads_sha256": file_hash(leads_path),
        "source_sha256": {
            name: digest for digest, name in sorted(pinned.items(), key=lambda x: x[1])
        },
        **summarize(measured),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("leads", type=Path)
    parser.add_argument("archives", type=Path, nargs=3)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            run(args.leads, args.archives, args.output),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )
