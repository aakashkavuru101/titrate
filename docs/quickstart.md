# Offline baseline quick start

[日本語](quickstart.ja.md)

Titrate runs a deterministic inventory-volume baseline (B0). The bundled data are synthetic.
The known-answer example checks calculations and the GIS interface. It provides no estimate
of an actual Tenryu harvest.

## Install and run

Use Python 3.12 and uv. Install the dependencies before disconnecting from the network.

```sh
uv sync
uv run --no-sync titrate --help
uv run --no-sync titrate fetch fixtures/synthetic/run.json --workspace runs/demo --import-dir fixtures/synthetic
uv run --no-sync titrate prepare fixtures/synthetic/run.json --workspace runs/demo
uv run --no-sync titrate estimate fixtures/synthetic/run.json --workspace runs/demo
uv run --no-sync titrate export fixtures/synthetic/run.json --workspace runs/demo --output runs/demo/estimates.gpkg
uv run --no-sync python -m pytest -q
```

Apple Silicon macOS developers can reproduce the tested dependency set with
`uv venv --python 3.12`, `uv pip sync requirements-macos-arm64.txt`, and
`uv pip install --no-deps -e .`. Run the same commands using `.venv/bin/titrate`
and `.venv/bin/python`. Add `--offline` to the pip commands if the required wheels
are already in uv's cache. The platform dependency file pins versions. The committed
`uv.lock` covers Apple Silicon macOS and Linux x86-64. Install from it with `uv sync --locked`.

Open `runs/demo/estimates.gpkg` in QGIS. The `estimates` layer shows the stand
footprints. The `common_support` layer shows the geometry used for the two stock totals.
For `stand-a`, the result is 180 → 30 tC, or **−150 tC** and **−550 tCO₂ mass equivalent**,
on 2 ha of common support. `stand-b` has a missing post-observation volume and receives
`no_estimate` with null stock numbers. Read source and calculation provenance in
`estimate.json` and process status in `events.jsonl`. The incoming volume observations do
not establish harvest attribution, so event class is `unknown` and interval fields are null.

A missing or altered cached file causes input validation to fail. Rerun `fetch` with a verified
source to restore it. Input or engine changes use a new workspace. GeoPackage export refuses
to overwrite an existing output path. Choose a new filename for a repeated export.

## Bring a reviewed input

The [synthetic configuration](../fixtures/synthetic/run.json) and its
[source manifest](../fixtures/synthetic/sources.json) show the version 1 shapes.

- Each normalized snapshot declares a date, CRS and polygon parts. Use the same stable
  `stand_uid` for pieces that belong to the same analysis stand across dates, with a unique
  source row ID per part per snapshot. Resolve actual split and merge identity upstream using
  the codebook and geometry. Unresolved identities cannot support a stand comparison.
- Each part supplies species, age and volume components. `m3_total` is the component volume
  over the entire part polygon. `m3_per_ha` is its contribution per hectare of the entire
  polygon. Do not submit a per-species occupied-area density without converting its basis.
- For real input, record review-backed `approved` rights and `baseline` use in the manifest,
  use independently reviewed coefficient values, and set `synthetic` to false in the config
  and factors. Capture lineage back to the raw source and the rules used for normalization.
  Coefficients are never taken from the synthetic fixture.
- Inspect a permitted local register with
  `titrate audit-register REGISTRY.csv --encoding ENCODING --key COLUMN --field COLUMN`.
  Choose the encoding and column names from verified documentation or file inspection.
  Repeat `--key` for composite keys. The audit returns aggregate row, repeated-key and
  blank-field counts. It does not infer species codes or record grain.
- Once independent references qualify, use `titrate evaluate --help`. Supply a version 1
  reference JSON and separately reviewed source record with a pinned checksum and `benchmark`
  use. Reference pairs identify the group and split, basis, dates, polygon, and two stocks.
  Provide estimate bundles in comparison order, with the baseline first. The command requires
  equal spatial support and dates for a comparable case. It reports stock and change errors,
  exclusions and coverage, and experimental group-bootstrap intervals for improvements.
  Reference qualification and final accuracy claims require separate scientific review.

The code has no Shizuoka-specific raw-file adapter yet. The [research status](research-status.md)
records what must be verified before producing a historical example.

## Optical screening experiment

Install with `uv sync --extra optical` and run
`titrate screen-optical --before BEFORE.tif --after AFTER.tif --threshold LOSS --output CANDIDATES.tif`.
Supply aligned, projected, seasonal composites with three named bands in order,
`nir`, `swir2`, and `valid`. The first two bands are decoded reflectance. The third is
1 for usable pixels after external cloud, shadow and quality screening and 0 for excluded
pixels. Set `observation_start` and `observation_end` ISO dates in each raster's metadata.
Inputs must have the same grid and nonoverlapping date windows.

The COG holds NBR loss and a binary candidate band, with nodata outside valid common support.
Both input checksums and the explicit threshold are in the output metadata. Choose the threshold
and seasonal comparison in a benchmark protocol. The current command starts from prepared
rasters and does not obtain imagery, create a cloud mask, or turn a candidate into a harvest
label or carbon estimate.

To build the seasonal inputs locally from pinned, prepared observations, see the
[seasonal optical composite procedure](specs/seasonal-optical.md).

To calculate the conditional B1 carbon scenario from a candidate raster and a B0 estimate,
see the [optical disturbance scenario](specs/disturbance-scenario.md).

For matching historical observation years, the
[annual stock comparator](specs/annual-stock-comparator.md) compares B0 with two local biomass maps.

To record the reference gate or attach a B2 report to a paired benchmark, see the
[benchmark readiness procedure](specs/benchmark-readiness.md).

For a reviewed reference file, [freeze the eligible pairs](specs/reference-qualification.md)
before applying them to a benchmark.

For review-only native PDF extraction, see the
[document evidence pilot](specs/document-evidence.md).
