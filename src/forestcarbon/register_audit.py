"""Streaming aggregate audit of a locally acquired forestry register CSV."""

import csv
from collections import Counter

from .pipeline import file_hash


def audit_register(path, encoding, keys, fields):
    histogram = Counter()
    missing = Counter({field: 0 for field in fields})
    rows = malformed = incomplete_keys = 0
    with path.open(encoding=encoding, newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        columns = reader.fieldnames or []
        if not columns or len(columns) != len(set(columns)):
            raise ValueError("CSV header is missing or contains repeated column names")
        absent = sorted(set(keys + fields) - set(columns))
        if absent:
            raise ValueError(f"columns not found: {', '.join(absent)}")
        for row in reader:
            rows += 1
            if None in row or any(value is None for value in row.values()):
                malformed += 1
                continue
            key = tuple(row[column].strip() for column in keys)
            if all(key):
                histogram[key] += 1
            else:
                incomplete_keys += 1
            for field in fields:
                if not row[field].strip():
                    missing[field] += 1
    return {
        "schema_version": 1,
        "sha256": file_hash(path),
        "encoding": encoding,
        "columns": columns,
        "row_count": rows,
        "malformed_rows": malformed,
        "rows_without_complete_key": incomplete_keys,
        "key_columns": keys,
        "distinct_complete_keys": len(histogram),
        "repeated_key_groups": sum(count > 1 for count in histogram.values()),
        "largest_key_group": max(histogram.values(), default=0),
        "blank_field_counts": dict(missing),
    }
