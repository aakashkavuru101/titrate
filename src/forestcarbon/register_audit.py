"""Streaming aggregate audit of a locally acquired forestry register."""

import csv
from collections import Counter
from contextlib import contextmanager
from itertools import islice
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .pipeline import file_hash


def blank(value):
    return value is None or isinstance(value, str) and not value.strip()


@contextmanager
def register_rows(path, encoding, sheet, header_row):
    if path.suffix.lower() == ".csv":
        if encoding is None or sheet is not None:
            raise ValueError("CSV input requires --encoding and does not take --sheet")
        with path.open(encoding=encoding, newline="") as stream:
            reader = islice(csv.reader(stream, strict=True), header_row - 1, None)
            columns = next(reader, [])
            yield columns, ((row, set()) for row in reader if row), {"encoding": encoding}
        return
    if path.suffix.lower() != ".xlsx" or encoding is not None:
        raise ValueError("input must be a CSV with --encoding or an XLSX without --encoding")

    try:
        workbook = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    except (BadZipFile, InvalidFileException) as error:
        raise ValueError(f"invalid XLSX workbook: {error}") from error
    try:
        if not workbook.worksheets:
            raise ValueError("workbook contains no readable worksheets")
        if sheet is None:
            if len(workbook.worksheets) != 1:
                raise ValueError("select a worksheet with --sheet for a multi-sheet workbook")
            worksheet = workbook.worksheets[0]
        else:
            if sheet not in {page.title for page in workbook.worksheets}:
                raise ValueError(f"worksheet not found: {sheet}")
            worksheet = workbook[sheet]
        # Stream actual rows even if the producer wrote a stale worksheet dimension.
        worksheet.reset_dimensions()
        rows = worksheet.iter_rows(min_row=header_row)
        columns = [cell.value for cell in next(rows, ())]
        while columns and columns[-1] is None:
            columns.pop()

        def values():
            for row in rows:
                cells = [cell.value for cell in row]
                if all(blank(cell) for cell in cells):
                    continue
                invalid = {index for index, cell in enumerate(row) if cell.data_type in {"f", "e"}}
                # Sparse XLSX cells are blank rather than malformed.
                cells.extend([None] * max(0, len(columns) - len(cells)))
                yield cells, invalid

        yield (
            columns,
            values(),
            {"encoding": None, "sheet": worksheet.title, "header_row": header_row},
        )
    finally:
        workbook.close()


def audit_register(path, encoding, keys, fields, *, sheet=None, header_row=1):
    if header_row < 1:
        raise ValueError("header row must be at least 1")
    if not keys or len(set(keys)) != len(keys) or len(set(fields)) != len(fields):
        raise ValueError("specify distinct key columns and distinct audit columns")
    sha256 = file_hash(path)
    histogram = Counter()
    missing = Counter({field: 0 for field in fields})
    rows = malformed = incomplete_keys = formula_or_error_rows = 0
    with register_rows(path, encoding, sheet, header_row) as (columns, records, metadata):
        if not columns or any(not isinstance(column, str) or blank(column) for column in columns):
            raise ValueError("header must contain nonblank text column names")
        if len(columns) != len(set(columns)):
            raise ValueError("header contains repeated column names")
        absent = sorted(set(keys + fields) - set(columns))
        if absent:
            raise ValueError(f"columns not found: {', '.join(absent)}")
        key_indices = [columns.index(column) for column in keys]
        field_indices = {column: columns.index(column) for column in fields}
        selected = set(key_indices) | set(field_indices.values())
        for values, invalid in records:
            rows += 1
            if metadata.get("sheet") and all(blank(value) for value in values[len(columns) :]):
                values = values[: len(columns)]
            if len(values) != len(columns):
                malformed += 1
                continue
            if selected & invalid:
                formula_or_error_rows += 1
                continue
            key = [values[index] for index in key_indices]
            if any(blank(value) for value in key):
                incomplete_keys += 1
            else:
                histogram[
                    tuple(
                        (type(value).__name__, value.strip() if isinstance(value, str) else value)
                        for value in key
                    )
                ] += 1
            for field, index in field_indices.items():
                if blank(values[index]):
                    missing[field] += 1

    if sha256 != file_hash(path):
        raise ValueError("source file changed during the audit")
    return {
        "schema_version": 1,
        "sha256": sha256,
        **metadata,
        "columns": columns,
        "row_count": rows,
        "malformed_rows": malformed,
        "formula_or_error_rows": formula_or_error_rows,
        "rows_without_complete_key": incomplete_keys,
        "key_columns": keys,
        "distinct_complete_keys": len(histogram),
        "repeated_key_groups": sum(count > 1 for count in histogram.values()),
        "largest_key_group": max(histogram.values(), default=0),
        "blank_field_counts": dict(missing),
    }
