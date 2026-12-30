# M2 P2 · Optical disturbance scenario

[日本語](disturbance-scenario.ja.md)

This phase implements the B1 experimental comparator from the product specification (pp. 14 and 22). It uses the NBR candidate raster and the starting stock from B0 to calculate a conditional change on the same support. The output can be compared with B0 using the existing held-out evaluator.

| Batch | Tasks |
| --- | --- |
| 1. Input and model contract | 1. Define the explicit remaining-stock and uniform-density assumptions. 2. Verify inventory provenance, candidate use rights, checksum, CRS and dated optical windows. |
| 2. Scenario engine | 3. Measure valid and candidate-covered area with exact cell intersections. 4. Calculate signed stock change or abstain for unsupported dates or area. 5. Record the input hashes, explicit fraction and software identity in a replayable estimate bundle. |
| 3. Evaluation | 6. Exercise a known-answer comparison with B0 and verify reject and abstain paths. 7. Document use in English and Japanese and record the remaining validation gates. |

## Acceptance criteria

- AC1: Require a B0 bundle, authorized and checksum-pinned candidate GeoTIFF, compatible projected grid, ordered optical windows, and a finite remaining fraction from zero to one.
- AC2: Use exact cell intersections and the B0 common support, with full optical coverage. Compute signed conditional change and keep event class unknown. Return `no_estimate` for missing support or incompatible dates.
- AC3: Replay the scenario byte for byte in the same environment. Carry the input fingerprints and remaining fraction. Compare B0 and B1 on the same independent synthetic pair using the existing evaluator.

## Test evidence

- AC1: `test_disturbance.DisturbanceTest.test_rejects_invalid_provenance_grid_or_assumption`
- AC2: `test_disturbance.DisturbanceTest.test_partial_cells_and_benchmark_handoff`
- AC2: `test_disturbance.DisturbanceTest.test_abstains_with_incomplete_coverage_or_dates`
- AC2: `test_disturbance.DisturbanceTest.test_abstains_outside_raster_extent_and_on_planning_dates`
- AC2: `test_disturbance.DisturbanceTest.test_no_candidate_gives_no_loss_scenario`
- AC3: `test_disturbance.DisturbanceTest.test_partial_cells_and_benchmark_handoff`

## Scenario and use

Assume the B0 starting carbon stock is uniformly distributed over each stand's common support. Assume no carbon change outside candidate pixels and retain an explicit fraction `r` of starting carbon on the candidate-covered area. With area fraction `f`, the scenario computes `ΔC = −C0 × f × (1 − r)` and `C1 = C0 + ΔC`. The fraction is a scenario input. The B0 ending stock is independent of this calculation. B1 does not estimate growth, identify harvest type, or assign uncertainty.

Pass a local B0 estimate bundle, a self-contained raster from `screen-optical`, and a version 1 source record for the exact candidate output. Use rights `synthetic` or review-backed `approved`, declare `baseline` use, and capture the preceding composite, mask and screening lineage. The GeoTIFF must be north-up and use the same metric CRS as the B0 support. Its two optical windows must fit within each stand's B0 observation interval. Candidate cells with nodata or lacking raster extent cause abstention on that support. Planning snapshot dates cause abstention unless `--allow-planning-dates` is given. That scenario keeps its planning label, and the evaluator refuses to score it. The [real Tenryu harvest estimate](harvest-estimate.md) uses it. The output preserves the B0 support fields and records why B1 abstained.

```sh
uv sync --extra optical
uv run --no-sync titrate estimate-disturbance --inventory b0.json \
  --candidate candidates.tif --candidate-source candidate-source.json \
  --remaining-fraction 0.25 --output b1.json
uv run --no-sync titrate evaluate --reference qualified-pairs.json \
  --reference-source paired-source.json --estimate b0.json --estimate b1.json \
  --output comparison.json
uv run --no-sync python -m pytest -q tests/test_disturbance.py
```

The example fraction `0.25` is for the synthetic test. Choose and justify any field scenario fraction in the benchmark protocol. The synthetic 2 ha case has 45% candidate area and 180 tC starting stock. It gives `−60.75 tC` change and `119.25 tC` ending stock. The evaluator uses the exact same 2 ha and observation interval for both models.

The CPU implementation uses the existing Python, NumPy, Rasterio/GDAL and Shapely stack. Rasterio bounds each stand's read to a pixel window, and Shapely measures partial-cell intersections. [Rasterio geometry windows](https://rasterio.readthedocs.io/en/stable/api/rasterio.features.html#rasterio.features.geometry_window) · [USGS Normalized Burn Ratio](https://www.usgs.gov/landsat-missions/landsat-normalized-burn-ratio)

## Remaining scientific evidence

Real Tenryu B1 requires qualified observation dates, pinned optical inputs and an independently justified remaining-stock scenario. Real loss-accuracy claims require independent paired stocks. The B2 national comparator remains a separate work item. The FFPRI source provides annual 30 m aboveground biomass maps through 2021, which require a matching historical interval and their own provenance review. [FFPRI source record](https://zenodo.org/records/18608780)
