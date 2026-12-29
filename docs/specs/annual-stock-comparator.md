# M2 P3 · Annual stock comparator

[日本語](annual-stock-comparator.ja.md)

This phase implements B2 for the historical annual maps specified on pp. 14 and 22 of the product specification. B2 compares modeled stock change with B0 on the same stand support and calendar years. The report preserves each method's time precision.

| Batch | Tasks |
| --- | --- |
| 1. Source and compatibility | 1. Verify the FFPRI release span, grid and model lineage. 2. Define a manifest for two pinned annual biomass maps, a documented carbon fraction and a source-dependence note. |
| 2. Annual comparison | 3. Validate rights, dates, decoded units and the common raster grid. 4. Integrate biomass over each stand's paired valid raster cells in the map CRS. 5. Publish signed model differences and explicit reasons for abstention, with source and software fingerprints. |
| 3. Verification and operation | 6. Exercise the numerical, date, grid and missing-data contracts. 7. Document the workflow in English and Japanese and record the remaining field evidence. |

## Acceptance criteria

- AC1: Accept only B0 with provenance and two checksum-pinned, authorized, self-contained maps on the same north-up metric grid. Require ordered years, an explicit carbon fraction, and decoded above-ground dry biomass density.
- AC2: Compare only matching observation years on complete, paired raster support. Measure partial cells in the raster CRS, preserve valid zeros and report why unsupported cases abstain.
- AC3: Write a deterministic annual comparison with stand and map dates, both modeled changes, source and manifest hashes, carbon-fraction rationale and source dependence. Write a blocked report and return exit code 2 when no stands qualify.

## Test evidence

- AC1: `test_stock_comparator.StockComparatorTest.test_rejects_unpinned_unapproved_and_incompatible_maps`
- AC1: `test_stock_comparator.StockComparatorTest.test_partial_cells_and_replay`
- AC2: `test_stock_comparator.StockComparatorTest.test_partial_cells_and_replay`
- AC2: `test_stock_comparator.StockComparatorTest.test_requires_shared_pixel_support`
- AC2: `test_stock_comparator.StockComparatorTest.test_valid_zero_density_is_not_missing`
- AC2: `test_stock_comparator.StockComparatorTest.test_refuses_year_mismatch_and_planning_dates`
- AC2: `test_stock_comparator.StockComparatorTest.test_reprojects_inventory_support_to_the_native_map_grid`
- AC3: `test_stock_comparator.StockComparatorTest.test_partial_cells_and_replay`
- AC3: `test_stock_comparator.StockComparatorTest.test_requires_shared_pixel_support`

## Input and operation

Use Python 3.12 and the existing NumPy, Rasterio/GDAL, pyproj and Shapely dependencies. Supply the existing B0 estimate bundle and a version 1 JSON manifest with these fields.

| Field | Value |
| --- | --- |
| `schema_version` | `1` |
| `before`, `after` | Each has a `map_year` integer and a `source` object using the existing [source record format](../../fixtures/synthetic/sources.json). Record the original product and year, masking, unit normalization and native-grid crop in lineage. |
| `carbon_fraction` | Tonnes of carbon per tonne of dry biomass, greater than zero and at most one. |
| `carbon_fraction_evidence` | Citation or review reference justifying that fraction for this use. |
| `dependence_note` | Document known or unresolved overlap between the models' upstream inputs and training data. |

The two local GeoTIFFs must have one band named `agb_density` with unit metadata `Mg/ha` and decoded values for living above-ground dry biomass per hectare. Preserve original raster spacing and alignment when preparing the local pair. Verify scale, offsets, units, bias correction and nodata against the selected release before normalizing. Record each normalized file SHA-256 and `baseline` use with `approved` rights and review evidence, or `synthetic` rights for test data.

```sh
uv sync --extra optical
uv run --no-sync titrate compare-stock --inventory b0.json \
  --manifest annual-maps.json --input-dir maps --output b2-comparison.json
uv run --no-sync python -m pytest -q tests/test_stock_comparator.py
```

The program reprojects polygon vertices to the metric map CRS and keeps the native raster grid. The paired mask requires both endpoints to have finite, nonnegative unmasked density. Area-weighted density integrates to dry biomass, which the documented fraction converts to tC. The annual year labels must match the endpoint years of B0 observation dates. This allows a year-level comparison. It makes no claim about exact day matching. Planning snapshot dates, incomplete paired coverage and missing B0 estimates produce row-level abstention. Use a suitable map projection for area calculations and inspect transformed boundaries during field preparation.

The synthetic fixture integrates two cell intersections of 0.9 and 1.1 ha and uses an illustrative carbon fraction of 0.5. B2 returns 155.0 → 143.5 tC, or −11.5 tC. Its difference from the B0 change of −150.0 tC is +138.5 tC. This is model disagreement. The separate annual report preserves the distinction from `titrate evaluate`, which requires independent paired references and exact observation intervals.

## Historical source and field gate

The FFPRI dataset provides modeled 30 m above-ground biomass and other structural attributes annually for 1990–2021. The archive describes a native Albers Equal Area Conic projection, bias-correction factors, and integer exports for 1990–2019. The methods paper describes use of Landsat time series, airborne LiDAR and National Forest Inventory information. Those inputs make explicit dependence review important before comparing with inventory- or optical-based models. The reported 2021 prediction-uncertainty map does not establish uncertainty for paired changes. [FFPRI release](https://zenodo.org/records/18608780) · [Shimizu et al. methods paper](https://doi.org/10.1016/j.isprsjprs.2026.02.022)

The 2024–25 Tenryu planning pilot is outside this release. A field run requires two reviewed native-grid assets for a matching historical period, a B0 estimate with observation dates in those years, and documented carbon conversion and reuse. An independent paired benchmark is still required to assess actual stock-change accuracy.
