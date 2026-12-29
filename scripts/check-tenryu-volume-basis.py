"""Compare register volumes with Shizuoka's yield tables and report aggregates only."""

import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pdfplumber

from forestcarbon.pipeline import file_hash
from forestcarbon.register_audit import register_rows
from forestcarbon.tenryu_sources import verified_checksums

YIELD_TABLE_URL = (
    "https://www.pref.shizuoka.jp/_res/projects/default_project/_page_/001/058/941/"
    "shizuokamaster.pdf"
)
YIELD_TABLE_SHA256 = "a0e473fd36f2726a70974dc257c2eecb914c7fc69b2b596f26650ee9c8f739a8"
SPECIES = {"スギ": "01", "ヒノキ": "02"}
FIELDS = ("樹種CD", "林種CD", "面積", "林齢", "地位CD", "材積")
TOLERANCE = 1  # Register volumes carry rounding.


def yield_table(lines):
    """Map species code and age to the five site-class volumes in m3/ha."""
    table, species = {}, None
    for line in lines:
        line = unicodedata.normalize("NFKC", line).strip()
        if heading := re.search(r"収穫マスタ\s*\((.+?)\)", line):
            species = SPECIES.get(heading[1].strip())
        elif species and re.fullmatch(r"[\d ]+", line):
            age, *values = map(int, line.split())
            if len(values) == 10:  # Volume and annual growth for each site class.
                values = values[::2]
            if len(values) == 5:
                table[species, age] = values
    return table


def read_yield_table(path):
    if file_hash(path) != YIELD_TABLE_SHA256:
        raise ValueError("yield table differs from the pinned Shizuoka publication")
    with pdfplumber.open(path) as document:
        return yield_table(
            line for page in document.pages for line in (page.extract_text() or "").splitlines()
        )


def compare(rows, table):
    counts = Counter(
        dict.fromkeys(
            (
                "plantation_records",
                "not_testable",
                "tested",
                "match_total",
                "match_per_hectare",
                "distinguishing",
                "distinguishing_match_total",
                "distinguishing_match_per_hectare",
            ),
            0,
        )
    )
    for species, stand_type, area, age, site, volume in rows:
        codes = [str(value).strip().zfill(2) for value in (species, stand_type)]
        if codes[0] not in SPECIES.values() or codes[1] != "01":
            continue
        counts["plantation_records"] += 1
        try:
            area, volume, age, site = float(area), float(volume), int(age), int(site)
            density = dict(enumerate(table[codes[0], age], 1))[site]
        except (KeyError, TypeError, ValueError):
            counts["not_testable"] += 1
            continue
        total = area * density
        fits_total = abs(volume - total) <= TOLERANCE
        fits_density = abs(volume - density) <= TOLERANCE
        counts["tested"] += 1
        counts["match_total"] += fits_total
        counts["match_per_hectare"] += fits_density
        if abs(total - density) > 2 * TOLERANCE:
            counts["distinguishing"] += 1
            counts["distinguishing_match_total"] += fits_total
            counts["distinguishing_match_per_hectare"] += fits_density
    return dict(counts)


def check(root, table_path):
    digests, table = verified_checksums(root), read_yield_table(table_path)
    years = {}
    for year, name, encoding, sheet in (
        ("2024", "register-2024.csv", "cp932", None),
        ("2025", "register-2025.xlsx", None, "Sheet1"),
    ):
        with register_rows(root / name, encoding, sheet, 1) as (columns, rows, _):
            selected = [columns.index(field) for field in FIELDS]
            years[year] = compare(([row[i] for i in selected] for row, _ in rows), table)
    return {
        "schema_version": 1,
        "scope": "single-layer sugi and hinoki plantation records",
        "tolerance_m3": TOLERANCE,
        "yield_table_url": YIELD_TABLE_URL,
        "yield_table_sha256": YIELD_TABLE_SHA256,
        "register_sha256": {k: v for k, v in digests.items() if k.startswith("register")},
        "years": years,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample_dir", type=Path)
    parser.add_argument("yield_table", type=Path, help=f"Local copy of {YIELD_TABLE_URL}")
    args = parser.parse_args()
    try:
        report = check(args.sample_dir, args.yield_table)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Tenryu volume basis: {error}\n")
    print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))
