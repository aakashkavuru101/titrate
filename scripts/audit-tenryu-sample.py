"""Emit aggregate evidence from the original Tenryu sample without exporting register rows."""

import argparse
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pyogrio
import shapely

from forestcarbon.register_audit import register_rows

FILES = (
    "register-2024.csv",
    "register-2025.xlsx",
    "codebook-2024.docx",
    "codebook-2025.docx",
    "plan-2024.zip",
    "plan-2025.zip",
)
AUDIT_FIELDS = ("KEY1", "面積", "材積", "林齢", "樹種CD")
REGISTER_COMPONENTS = ("整理番号_親番", "整理番号_枝番")
MAP_COMPONENTS = ("整理番号_", "整理番号1")


def composite_key(key, parent, branch):
    if any(value is None for value in (key, parent, branch)):
        return None
    parts = tuple(str(value).strip() for value in (key, parent, branch))
    return parts if all(parts) else None


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified_checksums(root):
    lines = (root / "SHA256SUMS").read_text().splitlines()
    declared = {
        name.removeprefix("./"): digest
        for digest, name in (line.split(maxsplit=1) for line in lines)
    }
    actual = {name: checksum(root / name) for name in FILES}
    if actual != declared:
        raise ValueError("sample files do not match the staged checksums")
    return actual


def register_counts(path, encoding, sheet):
    keys, key_types, occurrences, malformed, invalid_formulas = Counter(), Counter(), 0, 0, 0
    composite = Counter()
    blank_counts = Counter(dict.fromkeys(AUDIT_FIELDS, 0))
    with register_rows(path, encoding, sheet, 1) as (columns, rows, metadata):
        indices = {field: columns.index(field) for field in AUDIT_FIELDS}
        parent, branch = (columns.index(field) for field in REGISTER_COMPONENTS)
        for values, invalid in rows:
            occurrences += 1
            if len(values) != len(columns):
                malformed += 1
                continue
            if invalid.intersection((*indices.values(), parent, branch)):
                invalid_formulas += 1
                continue
            for field, idx in indices.items():
                if values[idx] is None or str(values[idx]).strip() == "":
                    blank_counts[field] += 1
            key = values[indices["KEY1"]]
            key_types[type(key).__name__] += 1
            if isinstance(key, str) and key.strip():
                keys[key.strip()] += 1
                joined = composite_key(key, values[parent], values[branch])
                if joined is not None:
                    composite[joined] += 1
    return (
        keys,
        composite,
        {
            **metadata,
            "columns": len(columns),
            "rows": occurrences,
            "malformed_rows": malformed,
            "formula_or_error_rows": invalid_formulas,
            "key_value_types": dict(key_types),
            "blank_fields": dict(blank_counts),
            "distinct_text_keys": len(keys),
            "duplicate_text_key_groups": sum(count > 1 for count in keys.values()),
            "largest_text_key_group": max(keys.values(), default=0),
        },
    )


def planning_map(path):
    with ZipFile(path) as archive, TemporaryDirectory(prefix="titrate-plan-") as directory:
        # Extract only required shapefile components to fixed local names. Older archives
        # do not declare the filename encoding and the newer release nests the components.
        parts = {}
        for member in archive.namelist():
            extension = Path(member).suffix.lower()
            if extension in {".shp", ".shx", ".dbf", ".prj"}:
                if extension in parts:
                    raise ValueError(f"ambiguous shapefile component {extension} in {path.name}")
                parts[extension] = member
        if parts.keys() != {".shp", ".shx", ".dbf", ".prj"}:
            raise ValueError(f"missing shapefile components in {path.name}")
        if len({Path(name).with_suffix("") for name in parts.values()}) != 1:
            raise ValueError(f"shapefile component names disagree in {path.name}")
        for extension, member in parts.items():
            with (
                archive.open(member) as source,
                (Path(directory) / f"plan{extension}").open("wb") as target,
            ):
                shutil.copyfileobj(source, target)
        return pyogrio.read_dataframe(
            Path(directory) / "plan.shp", columns=["KEY1", *MAP_COMPONENTS], encoding="CP932"
        )


def map_audit(frame):
    keys = frame["KEY1"].map(lambda item: item.strip() if isinstance(item, str) else "")
    counts = Counter(item for item in keys if item)
    composite = Counter(
        item
        for key, parent, branch in zip(
            keys, frame[MAP_COMPONENTS[0]], frame[MAP_COMPONENTS[1]], strict=True
        )
        if (item := composite_key(key, parent, branch)) is not None
    )
    geometries = frame.geometry
    valid = geometries.notna() & geometries.is_valid & ~geometries.is_empty
    unique_valid = {
        key: geo
        for key, geo, usable in zip(keys, geometries, valid, strict=True)
        if usable and counts[key] == 1
    }
    return (
        counts,
        composite,
        unique_valid,
        {
            "crs": frame.crs.to_string(),
            "features": len(frame),
            "unusable_geometries": int((~valid).sum()),
            "missing_text_key_features": int((keys == "").sum()),
            "distinct_text_keys": len(counts),
            "duplicate_text_key_groups": sum(count > 1 for count in counts.values()),
            "largest_text_key_group": max(counts.values(), default=0),
        },
    )


def audit(root):
    digests = verified_checksums(root)
    summaries, eligible = {}, {}
    for year, filename, encoding, sheet in (
        ("2024", "register-2024.csv", "cp932", None),
        ("2025", "register-2025.xlsx", None, "Sheet1"),
    ):
        register, register_composite, reg_report = register_counts(root / filename, encoding, sheet)
        frame = planning_map(root / f"plan-{year}.zip")
        polygon, polygon_composite, valid, map_report = map_audit(frame)
        if frame.crs.to_epsg() != 6676:
            raise ValueError(f"unexpected planning CRS for {year}: {frame.crs}")
        common = register.keys() & polygon.keys()
        joins = Counter(
            ("one" if register[key] == 1 else "many")
            + "_to_"
            + ("one" if polygon[key] == 1 else "many")
            for key in common
        )
        eligible[year] = {key: geometry for key, geometry in valid.items() if register[key] == 1}
        composite_common = register_composite.keys() & polygon_composite.keys()
        summaries[year] = {
            "register": reg_report,
            "map": map_report,
            "composite_join": {
                "register_distinct": len(register_composite),
                "map_distinct": len(polygon_composite),
                "matching": len(composite_common),
                "one_to_one": sum(
                    register_composite[key] == polygon_composite[key] == 1
                    for key in composite_common
                ),
                "register_duplicate_groups": sum(n > 1 for n in register_composite.values()),
                "map_duplicate_groups": sum(n > 1 for n in polygon_composite.values()),
            },
            "join": {
                "register_only_text_keys": len(register.keys() - polygon.keys()),
                "map_only_text_keys": len(polygon.keys() - register.keys()),
                "matching_text_keys": len(common),
                "matching_text_keys_by_cardinality": dict(joins),
                "one_to_one_with_valid_geometry": len(eligible[year]),
            },
        }
    left, right = eligible["2024"], eligible["2025"]
    stable_keys = sorted(left.keys() & right.keys())
    same_geometry = (
        int(
            shapely.equals(
                [left[key] for key in stable_keys], [right[key] for key in stable_keys]
            ).sum()
        )
        if stable_keys
        else 0
    )
    if verified_checksums(root) != digests:
        raise ValueError("sample changed during audit")
    return {
        "schema_version": 1,
        "sha256": digests,
        "same_codebook_bytes": digests["codebook-2024.docx"] == digests["codebook-2025.docx"],
        "years": summaries,
        "cross_year": {
            "same_text_key_one_to_one_valid_both_years": len(stable_keys),
            "topologically_equal_geometries": same_geometry,
            "different_geometries": len(stable_keys) - same_geometry,
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.sample_dir), indent=2, ensure_ascii=False, sort_keys=True))
