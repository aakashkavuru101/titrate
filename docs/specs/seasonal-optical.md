# M2 P1 · Seasonal optical composites

[日本語](seasonal-optical.ja.md)

This phase implements the local compositing step of product specification P1-01. The goal is to produce a traceable seasonal input for the existing NBR screening command.

| Batch | Tasks |
| --- | --- |
| 1. Observation contract | 1. Check Sentinel-2 band, quality and reflectance metadata requirements against the product documentation. 2. Reuse the source manifest to validate rights, dates and checksums for local observations. |
| 2. Composite pipeline | 3. Check the common projected grid and decoded raster format. 4. Aggregate jointly valid observations in windows using per-band medians and a minimum observation count. 5. Publish a Cloud Optimized GeoTIFF with observation, manifest and coverage metadata. |
| 3. Verification and operation | 6. Run a known-answer before/after comparison and exercise rejection and zero-coverage paths. 7. Publish bilingual operator instructions and record the next field evidence needed. |

## Acceptance criteria

- AC1: Require authorized, checksum-pinned, self-contained local GeoTIFF observations, one per acquisition day in the target window and on the same projected metric grid. Reject unapproved use, changed files, repeated days, mismatched grids, undecoded reflectance and external masks.
- AC2: Apply the same valid-observation mask to both reflectance bands. Produce per-band medians only where the minimum observation count is met. Preserve nodata and an explicit zero valid-pixel count in a cloud-only composite.
- AC3: Produce identical COG bytes on repeat with the same manifest and environment. Record observation window, first and last acquisition, support count and manifest checksum. Feed two ordered composites into the existing NBR screen and recover the known-answer loss and candidate pixels.

## Test evidence

- AC1: `test_optical_composite.OpticalCompositeTest.test_rejects_changed_input_and_unapproved_source`
- AC1: `test_optical_composite.OpticalCompositeTest.test_rejects_out_of_window_observation_and_misaligned_grid`
- AC1: `test_optical_composite.OpticalCompositeTest.test_rejects_duplicate_acquisition_day`
- AC1: `test_optical_composite.OpticalCompositeTest.test_rejects_undecoded_reflectance_and_unpinned_mask`
- AC2: `test_optical_composite.OpticalCompositeTest.test_composite_replays_and_interoperates_with_screen`
- AC2: `test_optical_composite.OpticalCompositeTest.test_cloud_only_composite_keeps_zero_valid_support`
- AC3: `test_optical_composite.OpticalCompositeTest.test_composite_replays_and_interoperates_with_screen`

## Input and operation

Use Python 3.12 and the existing optical extra with NumPy and Rasterio/GDAL. Install the extra before working offline. Supply a version 1 JSON source manifest with the structure shown in [the synthetic source manifest](../../fixtures/synthetic/sources.json). List every observation to be composited and keep one input per acquisition day. Set `acquisition_start` and `acquisition_end` to that day, use `baseline` in `allowed_uses`, and set rights uniformly to `synthetic` or review-backed `approved`. Record the upstream product IDs, band mapping, mask policy and alignment procedure in lineage. Pin the normalized GeoTIFF bytes with `sha256`.

Each observation must have a projected metric CRS and exactly three bands named `nir`, `swir2`, and `valid`, in that order. The first two bands contain decoded reflectance. The third uses 1 for pixels retained by upstream quality screening and 0 for excluded pixels. The compositor also excludes nodata, nonfinite values, negative reflectances and zero band sums, using the same policy as the NBR screen. Use the same grid, sensor or documented harmonization, and quality definition across both seasonal windows.

```sh
uv sync --extra optical
uv run --no-sync titrate compose-optical --manifest before-scenes.json \
  --input-dir observations --start 2024-07-01 --end 2024-07-31 \
  --min-observations 2 --output before.tif
uv run --no-sync titrate compose-optical --manifest after-scenes.json \
  --input-dir observations --start 2025-07-01 --end 2025-07-31 \
  --min-observations 2 --output after.tif
uv run --no-sync titrate screen-optical --before before.tif --after after.tif \
  --threshold 0.3 --output candidates.tif
uv run --no-sync python -m pytest -q tests/test_optical.py tests/test_optical_composite.py
```

The dates, two-observation minimum and NBR threshold above are example settings. Choose operational settings in a benchmark protocol. The COG preserves the three-band interface, with `valid=0` and nodata reflectance where support is below the minimum. It records the requested window, actual first and last acquisition days, manifest hash, source count, synthetic status, and valid and total pixel counts. Keep each manifest alongside its composite. The screening output refers to each composite by checksum.

## Product evidence and field gate

Sentinel-2 Level-2A includes bands B8A and B12 and the Scene Classification Layer at 20 m. The product metadata specifies per-band radiometric offsets and quantification values. An upstream preparation step must decode reflectance using the metadata for the specific source and apply a documented cloud, shadow and other quality-mask policy before compositing. The local phase starts with already prepared observations. [Copernicus Sentinel-2 products](https://sentiwiki.copernicus.eu/web/s2-products) · [GDAL Cloud Optimized GeoTIFF driver](https://gdal.org/en/stable/drivers/raster/cog.html)

The known-answer case checks replay and calculates NBR losses of 1.0 and 0.0 on two pixels of common support. Real Tenryu optical screening still needs pinned seasonal imagery, a reviewed mask and season policy, and a coverage audit. Harvest-loss accuracy still requires independently qualified paired references.
