"""Estimate register and satellite carbon change for the Tenryu clear-cut leads.

Prints aggregates. The work folder holds stand locations and must stay local.
"""

import argparse
import importlib.util
import json
import os
import unicodedata
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import geopandas as gpd
import httpx
import numpy as np
import pandas as pd
import pyogrio
import rasterio
from rasterio.windows import Window, from_bounds
from shapely import make_valid, union_all
from shapely.geometry import mapping

from forestcarbon.baseline import polygonal
from forestcarbon.contracts import Component, EstimateBundle, Snapshot, StandPart
from forestcarbon.disturbance import estimate_disturbance
from forestcarbon.optical import BANDS, screen
from forestcarbon.optical_composite import compose
from forestcarbon.pipeline import Run, file_hash, write_json

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "configs/tenryu-register-history.json"
FACTORS = ROOT / "configs/factors/moe-table3-candidate.json"
SCREEN = ROOT / "scripts/screen-tenryu-clearcuts.py"
GRID_CRS, CELL = "EPSG:32653", 20
CUTOFF, OTHER_CUTOFFS = 0.2, (0.15, 0.3)
REMAINING = 0.0  # A clear-cut leaves no living above-ground stock in this scenario.
MIN_COVERAGE = 0.9
SEASON = ((4, 15), (10, 31))
SPECIES = {"スギ": "sugi", "ヒノキ": "hinoki", "01": "sugi", "02": "hinoki"}
KEY_PARTS = ("市町村CD", "林班", "準林班CD", "小班_親番", "小班_枝番")
DISTRICT = "004"
LEGAL = "https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice"


def load_script(path):
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def register_components(frame):
    """Per-hectare species components for each KEY1, from the register's total volumes.

    The planning maps also carry a volume, but it is a sum of per-hectare values.
    """
    frame = frame.assign(
        area=pd.to_numeric(frame["面積"], errors="coerce"),
        volume=pd.to_numeric(frame["材積"], errors="coerce"),
        age=pd.to_numeric(frame["林齢"], errors="coerce"),
    )
    result = {}
    for key, rows in frame.groupby("KEY1"):
        area = rows["area"].sum()
        if not area > 0:
            result[key] = []
            continue
        result[key] = [
            Component(
                species=SPECIES.get(
                    unicodedata.normalize("NFKC", str(name)).strip().zfill(2), "unsupported"
                ),
                age_years=None if pd.isna(age) else int(age),
                volume=None if pd.isna(volume) else volume / area,
                basis="m3_per_ha",
            )
            for name, age, volume in zip(rows["species"], rows["age"], rows["volume"], strict=True)
        ]
    return result


def read_register(path, keys):
    """Read only the rows of the wanted sub-compartments."""
    if path.suffix == ".xlsx":
        frame = pd.read_excel(path, dtype=str, sheet_name="Sheet1")
    elif path.suffix == ".zip":
        with ZipFile(path, metadata_encoding="cp932") as archive:
            (name,) = [n for n in archive.namelist() if "天竜" in n and n.lower().endswith(".csv")]
            with archive.open(name) as stream:
                frame = pd.read_csv(stream, dtype=str, encoding="cp932")
    else:
        frame = pd.read_csv(path, dtype=str, encoding="cp932")
    if "KEY1" not in frame:
        parts = [frame[name].str.strip().str.zfill(3) for name in KEY_PARTS]
        frame["KEY1"] = DISTRICT + pd.concat(parts, axis=1).agg("".join, axis=1)
    frame["KEY1"] = frame["KEY1"].str.strip()
    frame["species"] = frame["樹種CD"].str.zfill(2) if "樹種CD" in frame else frame["樹種"]
    return register_components(frame[frame["KEY1"].isin(keys)])


def read_plan(path, stands):
    """Planning polygons that touch a stand, with one geometry per KEY1."""
    with ZipFile(path, metadata_encoding="cp932") as archive, TemporaryDirectory() as folder:
        shapes = [i for i in archive.infolist() if i.filename.lower().endswith(".shp")]
        stem = max(shapes, key=lambda item: item.file_size).filename[:-4]
        for item in archive.infolist():
            if item.filename[:-4] == stem:
                target = Path(folder, "plan" + item.filename[-4:].lower())
                target.write_bytes(archive.read(item))
        frame = pyogrio.read_dataframe(
            Path(folder, "plan.shp"), columns=["KEY1"], encoding="CP932"
        ).to_crs(GRID_CRS)
    touching = sorted(set(frame.sindex.query(stands.geometry, predicate="intersects")[1]))
    frame = frame.iloc[touching]
    return {
        key: union_all([make_valid(g) for g in rows.geometry])
        for key, rows in frame.groupby("KEY1")
    }


def snapshot(day, stands, plan, components):
    """Give each stand the register state of the polygons it lies on."""
    parts = []
    for uid, geometry in stands.geometry.items():
        taken = None
        for number, (key, polygon) in enumerate(sorted(plan.items())):
            piece = geometry.intersection(polygon)
            if taken is not None:
                piece = piece.difference(taken.buffer(0.001))  # Avoid rounding slivers.
            piece = polygonal(piece)
            if piece.area < 1:
                continue
            taken = piece if taken is None else taken.union(piece)
            parts.append(
                StandPart(
                    source_row_id=f"{uid}.{number}",
                    stand_uid=uid,
                    geometry=mapping(piece),
                    components=components.get(key, []),
                )
            )
    return Snapshot(
        schema_version=1,
        observed_at=day,
        date_basis="planning_snapshot",
        crs=GRID_CRS,
        parts=parts,
    )


def register_state(year, root, stands):
    path = next(root.glob(f"plan-{year}.zip"))
    plan = read_plan(path, stands)
    register = next(p for p in root.glob(f"register-{year}.*"))
    return snapshot(date(year, 3, 31), stands, plan, read_register(register, set(plan)))


def asset(asset_id, path, evidence, **fields):
    return {
        "asset_id": asset_id,
        "version": "1",
        "filename": path.name,
        "rights": "approved",
        "rights_evidence": evidence,
        "allowed_uses": ["baseline"],
        "sha256": file_hash(path),
        **fields,
    }


def register_estimate(folder, before, after):
    """Run B0 through the normal pipeline."""
    folder.mkdir(parents=True)
    assets = []
    for name, state in (("before", before), ("after", after)):
        path = folder / f"{name}.json"
        write_json(path, state.model_dump(mode="json"))
        assets.append(
            asset(
                f"register-{name}",
                path,
                "CC BY 4.0, https://opendata.pref.shizuoka.jp/privacy.html",
                provider="Shizuoka Prefecture",
                snapshot_date=state.observed_at.isoformat(),
                native_crs=GRID_CRS,
                lineage="Register volumes on the lead polygons, configs/tenryu-register-history.json",
                attribution="Adapted from the Tenryu forest register and planning map, Shizuoka Prefecture, CC BY 4.0.",
                license_id="CC-BY-4.0",
            )
        )
    factors = folder / "factors.json"
    factors.write_bytes(FACTORS.read_bytes())
    assets.append(
        asset(
            "factors",
            factors,
            "Public Data License 1.0, https://www.env.go.jp/mail.html",
            provider="Japan Ministry of the Environment",
            lineage="configs/factors/moe-table3-candidate.json",
            attribution="Japan Ministry of the Environment, Table 3, sugi and hinoki.",
            license_id="PDL-1.0",
        )
        | {"version": json.loads(FACTORS.read_text())["version"]}
    )
    write_json(folder / "sources.json", {"schema_version": 1, "assets": assets})
    write_json(
        folder / "run.json",
        {
            "schema_version": 1,
            "source_manifest": "sources.json",
            "before_asset": "register-before",
            "after_asset": "register-after",
            "factors_asset": "factors",
            "analysis_crs": GRID_CRS,
            "synthetic": False,
            "min_coverage": MIN_COVERAGE,
            "workspace": "work",
            "review_status": "source_assumption",
        },
    )
    run = Run(folder / "run.json")
    run.fetch(folder)
    run.prepare()
    return run.estimate()


def area_grid(stands):
    left, bottom, right, top = stands.total_bounds
    left, bottom = (np.floor(v / CELL - 2) * CELL for v in (left, bottom))
    right, top = (np.ceil(v / CELL + 2) * CELL for v in (right, top))
    transform = rasterio.transform.from_origin(left, top, CELL, CELL)
    return transform, (int((top - bottom) / CELL), int((right - left) / CELL))


def read_scene(paths, transform, shape):
    """Decoded reflectance and a clear-pixel flag on the common 20 m grid."""
    height, width = shape
    bounds = rasterio.transform.array_bounds(height, width, transform)
    layers = []
    for path in paths:
        with rasterio.open(path) as source:
            if source.crs != rasterio.crs.CRS.from_string(GRID_CRS) or source.res != (CELL, CELL):
                raise ValueError("scene is not on the expected 20 m grid")
            window = from_bounds(*bounds, source.transform)
            offsets = np.array([window.col_off, window.row_off])
            if not np.allclose(offsets, offsets.round(), atol=1e-6):
                raise ValueError("scene grid is not aligned")
            window = Window(*map(int, offsets.round()), width, height)
            layers.append(source.read(1, window=window, boundless=True, fill_value=0))
    nir, swir, classes = layers
    clear = np.isin(classes, (4, 5)) & (nir > 0) & (swir > 0)
    return np.stack([nir / 1e4, swir / 1e4, clear]).astype("float32")


def day_image(path, tiles, transform, shape):
    """Merge one day's tiles, taking each pixel from the first clear tile."""
    image = tiles[0]
    for tile in tiles[1:]:
        image = np.where((image[2] == 0) & (tile[2] == 1), tile, image)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=shape[1],
        height=shape[0],
        count=3,
        dtype="float32",
        crs=GRID_CRS,
        transform=transform,
        compress="DEFLATE",
    ) as target:
        target.write(image)
        target.descriptions = BANDS


def yearly_composites(folder, stands):
    """Build one seasonal composite per year from the pinned scenes."""
    screening = load_script(SCREEN)
    document = json.loads(screening.SCENES.read_text())
    transform, shape = area_grid(stands)
    folder.mkdir(parents=True)
    os.environ.update(screening.GDAL)
    with httpx.Client(timeout=40) as client, ThreadPoolExecutor(screening.READERS) as pool:
        scenes = document["scenes"]
        assets = list(
            pool.map(
                lambda s: screening.scene_assets(client, document["collection"], s["id"]), scenes
            )
        )
        images = pool.map(lambda paths: read_scene(paths, transform, shape), assets)
        days = defaultdict(list)
        for scene, image in zip(scenes, images, strict=True):
            stamp = scene["id"].split("_")[2]
            days[date(int(stamp[:4]), int(stamp[4:6]), int(stamp[6:]))].append((scene["id"], image))

    def year_composite(year):
        observations = []
        for day in sorted(d for d in days if d.year == year):
            path = folder / f"{day}.tif"
            day_image(path, [image for _, image in days[day]], transform, shape)
            observations.append(
                asset(
                    f"s2-{day}",
                    path,
                    LEGAL,
                    provider="Copernicus Sentinel-2 via Earth Search",
                    acquisition_start=day.isoformat(),
                    acquisition_end=day.isoformat(),
                    lineage="B8A, B12 and SCL classes 4 and 5 from "
                    + ", ".join(i for i, _ in days[day]),
                    attribution=f"Contains modified Copernicus Sentinel data {year}",
                    license_id="Copernicus-Sentinel",
                )
            )
        manifest = folder / f"{year}.json"
        write_json(manifest, {"schema_version": 1, "assets": observations})
        window = (date(year, *SEASON[0]), date(year, *SEASON[1]))
        return year, compose(manifest, folder, *window, 1, folder / f"composite-{year}.tif")

    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(year_composite, sorted({day.year for day in days})))


def satellite_estimate(folder, inventory, before, after, cutoff):
    """Run the optical screen and the B1 loss scenario."""
    candidate = folder / f"cleared-{cutoff}.tif"
    screen(before, after, candidate, cutoff)
    source = folder / f"cleared-{cutoff}.source.json"
    write_json(
        source,
        asset(
            f"cleared-{cutoff}",
            candidate,
            LEGAL,
            provider="Titrate",
            lineage=f"NBR loss of at least {cutoff} between yearly composites",
            attribution="Contains modified Copernicus Sentinel data",
            license_id="Copernicus-Sentinel",
        ),
    )
    return estimate_disturbance(
        inventory,
        candidate,
        source,
        REMAINING,
        folder / f"b1-{cutoff}.json",
        allow_planning_dates=True,
    )


def table(path):
    bundle = EstimateBundle.model_validate_json(path.read_bytes())
    return pd.DataFrame(
        [
            (r.stand_uid, r.same_valid_area_ha, r.c0_tc, r.delta_tc, ", ".join(r.reasons))
            for r in bundle.estimates
        ],
        columns=["uid", "area_ha", "before_tc", "change_tc", "reasons"],
    ).set_index("uid")


def estimate_year(folder, inventories, composites):
    """Register and satellite change for the stands cleared in one year."""
    inventory = register_estimate(folder, *inventories)
    result = table(inventory)
    result["why"] = result.reasons
    for cutoff in (CUTOFF, *OTHER_CUTOFFS):
        satellite = table(satellite_estimate(folder, inventory, *composites, cutoff))
        result[f"satellite_{cutoff}"] = satellite.change_tc
        result["why"] = result["why"].where(result.change_tc.isna(), satellite.reasons)
    return result


def summarize(results):
    def group(rows):
        both = rows[rows.change_tc.notna() & rows[f"satellite_{CUTOFF}"].notna()]
        before = both.before_tc.sum()
        report = {
            "stands": len(rows),
            "estimated": len(both),
            "area_ha": round(float(both.area_ha.sum()), 1),
            "before_tc": round(float(before), 0),
            "register_change_tc": round(float(both.change_tc.sum()), 0),
            "register_shows_growth": int((both.change_tc > 0).sum()),
            "satellite_shows_half_lost": int(
                (both[f"satellite_{CUTOFF}"] <= -both.before_tc / 2).sum()
            ),
            "satellite_change_tc": {},
            "satellite_loss_share": {},
            "not_estimated": dict(
                sorted(rows.loc[~rows.index.isin(both.index), "why"].value_counts().items())
            ),
        }
        for cutoff in sorted((CUTOFF, *OTHER_CUTOFFS)):
            change = both[f"satellite_{cutoff}"].sum()
            report["satellite_change_tc"][str(cutoff)] = round(float(change), 0)
            report["satellite_loss_share"][str(cutoff)] = round(float(-change / before), 3)
        return report

    return {kind: group(rows) for kind, rows in results.groupby("kind")}


def check_history(root, sample):
    """Verify the pinned files and link them beside the already audited 2024 and 2025 files."""
    files = json.loads(HISTORY.read_text())["files"]
    for item in files:
        if file_hash(root / item["file"]) != item["sha256"]:
            raise ValueError(f"{item['file']} differs from the pinned file")
    load_script(SCREEN).verified_checksums(sample)
    return {int(item["year"]): root for item in files} | {2024: sample, 2025: sample}


def run(leads_path, history, sample, work):
    if work.exists():
        raise ValueError(f"work folder already exists: {work}")
    folders = check_history(history, sample)
    stands = gpd.read_file(leads_path).to_crs(GRID_CRS)
    leads = stands[stands.kind == "lead"].reset_index(drop=True)
    controls = stands[stands.kind == "control"].reset_index(drop=True)
    # The screen stores controls in lead order. Each one takes its lead's drop year.
    controls["drop_year"] = leads["drop_year"]
    keep = leads["supported"]
    stands = pd.concat([leads[keep], controls[keep]], ignore_index=True)
    stands.index = [f"{kind}-{i:03}" for i, kind in enumerate(stands.kind)]
    years = sorted(stands["drop_year"].unique())
    states = sorted({y + step for y in years for step in (-1, 1)})

    with ProcessPoolExecutor(4) as pool, ThreadPoolExecutor(1) as network:
        optical = network.submit(yearly_composites, work / "optical", stands)
        jobs = {y: pool.submit(register_state, y, folders[y], stands) for y in states}
        registers = {year: job.result() for year, job in jobs.items()}
        composites = optical.result()
        jobs = []
        for year in years:
            chosen = set(stands.index[stands["drop_year"] == year])
            pair = [
                registers[y].model_copy(
                    update={"parts": [p for p in registers[y].parts if p.stand_uid in chosen]}
                )
                for y in (year - 1, year + 1)
            ]
            images = composites[year - 1], composites[year]
            jobs.append(pool.submit(estimate_year, work / str(year), pair, images))
        results = pd.concat(job.result() for job in jobs)
    results = stands[["kind", "drop_year", "geometry"]].join(results)
    results["why"] = results["why"].fillna("no_register_polygon")
    gpd.GeoDataFrame(results, geometry="geometry", crs=GRID_CRS).to_file(
        work / "results.gpkg", driver="GPKG", engine="pyogrio"
    )
    return {
        "schema_version": 1,
        "status": "scenario_only",
        "date_basis": "planning_snapshot",
        "review_status": "source_assumption",
        "cutoff": CUTOFF,
        "remaining_fraction": REMAINING,
        "min_coverage": MIN_COVERAGE,
        "leads_sha256": file_hash(leads_path),
        "register_history_sha256": file_hash(HISTORY),
        "scene_list_sha256": file_hash(load_script(SCREEN).SCENES),
        **summarize(results),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("leads", type=Path)
    parser.add_argument("history", type=Path, help="Folder of the pinned 2017 to 2023 files")
    parser.add_argument("sample", type=Path, help="Audited folder of the 2024 and 2025 files")
    parser.add_argument("--work", type=Path, required=True, help="New local folder")
    args = parser.parse_args()
    try:
        report = run(args.leads, args.history, args.sample, args.work)
    except (OSError, ValueError, httpx.HTTPError, rasterio.errors.RasterioError) as error:
        parser.exit(2, f"Tenryu clear-cut estimate: {error}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
