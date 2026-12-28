"""Prepare a small Tenryu review artifact without assigning unverified volume units."""

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path

import shapely
from shapely.geometry import mapping

from .pipeline import write_json
from .register_audit import register_rows
from .tenryu_sources import (
    MAP_COMPONENTS,
    REGISTER_COMPONENTS,
    composite_key,
    planning_map,
    verified_checksums,
)

CRS = "EPSG:6676"
SNAPSHOTS = ("2024-03-31", "2025-03-31")
SPECIES = {"01": "sugi", "02": "hinoki"}


@dataclass(frozen=True)
class RegisterRecord:
    species: str
    age_years: int
    reported_area: float
    reported_volume: float


def supported_record(species, stand_type, representative, age, area, volume):
    species_name = SPECIES.get(str(species).strip().zfill(2))
    if species_name is None or str(stand_type).strip().zfill(2) != "01":
        return None
    if representative is None or str(representative).strip() in {"*", "＊"}:
        return None
    try:
        age, area, volume = float(age), float(area), float(volume)
    except (TypeError, ValueError):
        return None
    if (
        not all(isfinite(value) and value > 0 for value in (age, area, volume))
        or not age.is_integer()
    ):
        return None
    return RegisterRecord(species_name, int(age), area, volume)


def read_register(path, encoding, sheet):
    fields = (
        "KEY1",
        *REGISTER_COMPONENTS,
        "樹種CD",
        "林種CD",
        "地番_代表CD",
        "林齢",
        "面積",
        "材積",
    )
    records = defaultdict(list)
    with register_rows(path, encoding, sheet, 1) as (columns, rows, _):
        selected = [columns.index(field) for field in fields]
        for row, invalid in rows:
            if len(row) != len(columns) or invalid.intersection(selected):
                raise ValueError(f"{path.name}: a row has malformed or unresolved pilot fields")
            key, parent, branch, *values = (row[index] for index in selected)
            identity = composite_key(key, parent, branch)
            if identity is None:
                raise ValueError(f"{path.name}: a row has no usable composite identifier")
            # Keep an invalid component in the count so it cannot hide a duplicate.
            records[identity].append(supported_record(*values))
    return records


def read_map(path):
    frame = planning_map(path)
    if frame.crs is None or frame.crs.to_epsg() != 6676:
        raise ValueError(f"{path.name}: pilot requires {CRS}")
    records = defaultdict(list)
    for key, parent, branch, geometry in frame[["KEY1", *MAP_COMPONENTS, "geometry"]].itertuples(
        index=False, name=None
    ):
        identity = composite_key(key, parent, branch)
        if identity is None:
            raise ValueError(f"{path.name}: a map feature has no usable composite identifier")
        records[identity].append(geometry)
    return records


def usable(geometry):
    return (
        geometry is not None
        and geometry.geom_type in {"Polygon", "MultiPolygon"}
        and geometry.is_valid
        and not geometry.is_empty
        and not geometry.has_z
        and not getattr(geometry, "has_m", False)
        and isfinite(geometry.area)
        and geometry.area > 0
    )


def pilot_pairs(before, after, before_map, after_map):
    exclusions = Counter()
    candidates = defaultdict(list)
    counts = [
        Counter(key[0] for key in source) for source in (before, after, before_map, after_map)
    ]
    common_keys = sorted(before.keys() & after.keys())
    for key in common_keys:
        records = before[key], after[key]
        polygons = before_map.get(key, ()), after_map.get(key, ())
        sizes = tuple(map(len, (*records, *polygons)))
        if 0 in sizes:
            exclusions["missing_polygon"] += 1
        elif any(size != 1 for size in sizes):
            exclusions["duplicate_composite"] += 1
        elif any(counter[key[0]] != 1 for counter in counts):
            exclusions["multi_component_key"] += 1
        else:
            left, right = records[0][0], records[1][0]
            g0, g1 = polygons[0][0], polygons[1][0]
            if left is None or right is None or left.species != right.species:
                exclusions["unsupported_register_attributes"] += 1
            elif not usable(g0) or not usable(g1):
                exclusions["invalid_geometry"] += 1
            elif not g0.equals(g1):
                exclusions["changed_geometry"] += 1
            else:
                candidates[left.species].append((key, left, right, g0))
    return candidates, exclusions, len(common_keys)


def select_pair(candidates):
    hinoki = candidates["hinoki"]
    geometries = [item[3] for item in hinoki]
    tree = shapely.STRtree(geometries)
    for sugi in candidates["sugi"]:
        geometry = sugi[3]
        overlaps = {
            index
            for index in tree.query(geometry, predicate="intersects")
            if geometry.intersection(geometries[index]).area > 0
        }
        if len(overlaps) < len(hinoki):
            distances = shapely.distance(geometry, geometries)
            index = min(
                (index for index in range(len(hinoki)) if index not in overlaps),
                key=lambda index: (distances[index], hinoki[index][0]),
            )
            return sugi, hinoki[index]
    raise ValueError("pilot selection needs a non-overlapping sugi and hinoki pair")


def build_pilot(before, after, before_map, after_map):
    candidates, exclusions, common_count = pilot_pairs(before, after, before_map, after_map)
    selected = select_pair(candidates)
    stands = []
    for key, left, right, geometry in selected:
        stands.append(
            {
                "stand_uid": f"pilot-{left.species}",
                "source_key": key,
                "species": left.species,
                "before": asdict(left),
                "after": asdict(right),
                "common_geometry": mapping(geometry.normalize()),
                "common_area_m2": geometry.area,
            }
        )
    return {
        "schema_version": 1,
        "status": "candidate_only",
        "snapshot_dates": SNAPSHOTS,
        "crs": CRS,
        "volume_basis": None,
        "selection_rule": "first sorted sugi key with a non-overlapping hinoki, then nearest hinoki",
        "stands": stands,
        "summary": {
            "common_register_composite_keys": common_count,
            "eligible_by_species": {name: len(candidates[name]) for name in SPECIES.values()},
            "excluded": dict(exclusions),
            "selected_stands": len(stands),
            "selected_common_area_m2": sum(row["common_area_m2"] for row in stands),
        },
    }


def run(sample_dir, output):
    digests = verified_checksums(sample_dir)
    before = read_register(sample_dir / "register-2024.csv", "cp932", None)
    after = read_register(sample_dir / "register-2025.xlsx", None, "Sheet1")
    before_map, after_map = (read_map(sample_dir / f"plan-{year}.zip") for year in ("2024", "2025"))
    candidate = build_pilot(before, after, before_map, after_map)
    if verified_checksums(sample_dir) != digests:
        raise ValueError("sample changed during pilot selection")
    candidate["source_sha256"] = digests
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, candidate)
    return {
        "schema_version": 1,
        "status": candidate["status"],
        "volume_basis": candidate["volume_basis"],
        "snapshot_dates": candidate["snapshot_dates"],
        "crs": candidate["crs"],
        "selection_rule": candidate["selection_rule"],
        "source_sha256": digests,
        **candidate["summary"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample_dir", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="Local candidate artifact")
    args = parser.parse_args()
    try:
        report = run(args.sample_dir, args.output)
    except (ValueError, OSError) as error:
        parser.exit(2, f"Tenryu pilot: {error}\n")
    print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
