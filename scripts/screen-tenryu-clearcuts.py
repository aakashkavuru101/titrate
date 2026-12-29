"""Screen recently replanted Tenryu stands for clearing in pinned Sentinel-2 scenes.

Prints aggregates. The optional GeoPackage holds stand locations and must stay local.
"""

import argparse
import json
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import geopandas as gpd
import httpx
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds

from forestcarbon.pipeline import file_hash
from forestcarbon.register_audit import register_rows
from forestcarbon.tenryu_pilot import read_map, usable
from forestcarbon.tenryu_sources import REGISTER_COMPONENTS, composite_key, verified_checksums

SCENES = Path(__file__).resolve().parents[1] / "configs/tenryu-clearcut-scenes.json"
FIELDS = ("KEY1", *REGISTER_COMPONENTS, "樹種CD", "林種CD", "林齢")
SNAPSHOT_YEAR = 2025
MIN_HA, MIN_PIXELS, MIN_VALID = 0.5, 8, 0.8
YOUNG, OLD = range(1, 9), 40
CUTOFF, OTHER_CUTOFFS = 0.2, (0.15, 0.3)
CLEAR = (4, 5)  # Scene classification: vegetation and bare ground.
READERS = 8
GDAL = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_HTTP_TIMEOUT": "30",
    "GDAL_HTTP_MAX_RETRY": "2",
}


def plantation_ages(path):
    """Ages of single-layer sugi and hinoki records whose KEY1 has one component."""
    csv = path.suffix == ".csv"
    ages, components = {}, Counter()
    with register_rows(path, "cp932" if csv else None, None if csv else "Sheet1", 1) as source:
        columns, rows, _ = source
        selected = [columns.index(field) for field in FIELDS]
        for row, _ in rows:
            key, parent, branch, species, stand_type, age = (row[i] for i in selected)
            identity = composite_key(key, parent, branch)
            components[identity[0]] += 1
            codes = [str(value).strip().zfill(2) for value in (species, stand_type)]
            if codes[0] in {"01", "02"} and codes[1] == "01" and str(age or "").strip().isdigit():
                ages[identity] = (codes[0], int(age))
    return {key: value for key, value in ages.items() if components[key[0]] == 1}


def select(before, after, before_map, after_map):
    """Pair each young stand with the nearest unused old stand of the same species."""
    young, old = [], []
    for key, (species, age) in sorted(after.items()):
        polygons = after_map.get(key, ())
        if len(polygons) != 1 or not usable(polygons[0]) or polygons[0].area < MIN_HA * 1e4:
            continue
        row = {"source_key": "/".join(key), "species": species, "age": age, "geometry": polygons[0]}
        earlier = before_map.get(key, ())
        if age in YOUNG:
            young.append({**row, "kind": "lead"})
        elif (
            age >= OLD
            and before.get(key) == (species, age - 1)
            and len(earlier) == 1
            and polygons[0].equals(earlier[0])
        ):
            old.append({**row, "kind": "control"})
    pool = gpd.GeoDataFrame(old, geometry="geometry", crs="EPSG:6676")
    controls = []
    for lead in young:
        same = pool[pool.species == lead["species"]]
        if same.empty:
            raise ValueError("not enough control stands")
        chosen = same.distance(lead["geometry"].centroid).idxmin()
        controls.append(pool.loc[chosen].to_dict())
        pool = pool.drop(index=chosen)
    return gpd.GeoDataFrame(young + controls, geometry="geometry", crs="EPSG:6676")


def scene_assets(client, collection, scene):
    """Refuse scenes whose reflectance offset has not been removed by the publisher."""
    response = client.get(f"{collection}/items/{scene}")
    response.raise_for_status()
    item = response.json()
    properties = item["properties"]
    if float(properties["s2:processing_baseline"]) >= 4 and not properties.get(
        "earthsearch:boa_offset_applied"
    ):
        raise ValueError(f"{scene}: reflectance offset is not marked as applied")
    return [item["assets"][name]["href"] for name in ("nir08", "swir22", "scl")]


def stand_nbr(paths, shapes):
    """Median NBR over clear pixels for each stand, in the scene's own CRS."""
    result = {}
    with (
        rasterio.open(paths[0]) as nir,
        rasterio.open(paths[1]) as swir,
        rasterio.open(paths[2]) as classes,
    ):
        if len({(d.crs, d.transform, d.shape) for d in (nir, swir, classes)}) != 1:
            raise ValueError("scene bands are not aligned")
        frame = shapes.to_crs(nir.crs)
        for stand, shape in frame.geometry.items():
            left, bottom, right, top = shape.buffer(nir.res[0]).bounds
            if not (
                nir.bounds.left <= left
                and right <= nir.bounds.right
                and nir.bounds.bottom <= bottom
                and top <= nir.bounds.top
            ):
                continue
            window = from_bounds(left, bottom, right, top, nir.transform)
            window = window.round_offsets().round_lengths()
            a, b, c = (d.read(1, window=window).astype(float) for d in (nir, swir, classes))
            inside = ~geometry_mask([shape], a.shape, nir.window_transform(window))
            clear = inside & np.isin(c, CLEAR) & (a > 0) & (b > 0)
            if inside.sum() >= MIN_PIXELS and clear.sum() >= MIN_VALID * inside.sum():
                a, b = a[clear], b[clear]
                result[stand] = float(np.median((a - b) / (a + b)))
    return result


def score(values, stands):
    """Largest yearly NBR drop per stand after removing each scene's control median."""
    kinds = values.stand.map(stands.kind)
    seasonal = values[kinds == "control"].groupby("scene").nbr.median()
    adjusted = values.assign(nbr=values.nbr - values.scene.map(seasonal)).dropna()
    rows = {}
    for stand, series in adjusted.groupby(["stand", "year"]).nbr.median().groupby("stand"):
        series = series.droplevel("stand")
        if len(series) < 2:
            continue
        drops = -series.diff().dropna()
        year = drops.idxmax()
        at = list(series.index).index(year)
        rows[stand] = {
            "last_forest_year": int(series.index[at - 1]),
            "drop_year": int(year),
            "drop": float(drops[year]),
            # Mean of the drop year and the next one, so a single dark scene cannot pass.
            "sustained_drop": float(series.iloc[at - 1] - series.iloc[at : at + 2].mean()),
        }
    return stands.join(pd.DataFrame.from_dict(rows, orient="index"))


def cleared(scored, cutoff):
    found = (scored["drop"] >= cutoff) & (scored.sustained_drop >= cutoff)
    timed = scored.last_forest_year <= SNAPSHOT_YEAR - scored.age
    return found & (timed | (scored.kind == "control"))


def summarize(scored):
    leads, controls = (scored[scored.kind == kind] for kind in ("lead", "control"))
    supported = leads[cleared(leads, CUTOFF)]
    return {
        "leads": len(leads),
        "leads_measured": int(leads["drop"].notna().sum()),
        "controls": len(controls),
        "controls_measured": int(controls["drop"].notna().sum()),
        "cutoff": CUTOFF,
        "by_cutoff": {
            str(cutoff): {
                "leads_supported": int(cleared(leads, cutoff).sum()),
                "controls_flagged": int(cleared(controls, cutoff).sum()),
            }
            for cutoff in sorted((CUTOFF, *OTHER_CUTOFFS))
        },
        "supported_area_ha": round(float(supported.area.sum() / 1e4), 1),
        "supported_by_drop_year": {
            str(int(year)): int(count)
            for year, count in supported.drop_year.value_counts().sort_index().items()
        },
    }


def run(root, output):
    digests = verified_checksums(root)
    document = json.loads(SCENES.read_text())
    if output is not None and output.exists():
        raise ValueError(f"output already exists: {output}")
    with ProcessPoolExecutor(4) as pool:
        ages = [
            pool.submit(plantation_ages, root / name)
            for name in ("register-2024.csv", "register-2025.xlsx")
        ]
        maps = [pool.submit(read_map, root / f"plan-{year}.zip") for year in (2024, 2025)]
        stands = select(*(job.result() for job in (*ages, *maps)))

    os.environ.update(GDAL)
    with httpx.Client(timeout=40) as client, ThreadPoolExecutor(READERS) as pool:
        assets = list(
            pool.map(
                lambda scene: scene_assets(client, document["collection"], scene["id"]),
                document["scenes"],
            )
        )
        measured = pool.map(lambda paths: stand_nbr(paths, stands), assets)
        values = pd.DataFrame(
            [
                (stand, scene["year"], scene["id"], nbr)
                for scene, result in zip(document["scenes"], measured, strict=True)
                for stand, nbr in result.items()
            ],
            columns=["stand", "year", "scene", "nbr"],
        )
    scored = score(values, stands)
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        scored.assign(supported=cleared(scored, CUTOFF)).to_file(
            output, layer="clearcut_leads", driver="GPKG", engine="pyogrio", index=False
        )
    return {
        "schema_version": 1,
        "status": "leads_only",
        "min_area_ha": MIN_HA,
        "scene_count": len(document["scenes"]),
        "scene_list_sha256": file_hash(SCENES),
        "source_sha256": {k: v for k, v in digests.items() if not k.startswith("codebook")},
        **summarize(scored),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample_dir", type=Path)
    parser.add_argument("--output", type=Path, help="New local GeoPackage of stand locations")
    args = parser.parse_args()
    try:
        report = run(args.sample_dir, args.output)
    except (OSError, ValueError, httpx.HTTPError, rasterio.errors.RasterioError) as error:
        parser.exit(2, f"Tenryu clear-cut screen: {error}\n")
    print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))
