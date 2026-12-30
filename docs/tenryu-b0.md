# Tenryu B0 review and workflow

[日本語](tenryu-b0.ja.md)

The 2024 and 2025 Tenryu inputs represent planning snapshots. The pilot compares two unchanged
mapped polygons. The engine labels their dates `planning_snapshot` in JSON and GeoPackage.
The source manifests store a snapshot date and leave physical acquisition dates empty.

## Working assumption

The forestry review stays open. Until it closes, the project uses a [source-backed assumption](specs/b0-source-assumption.md): register volume is the record total in m³, and the ministry coefficients apply to it. Outputs carry `review_status: source_assumption`. **The year-to-year difference is yield-table growth, so it is not an observed change.**

## What the sources establish

| Question | Evidence |
| --- | --- |
| Is `材積` a total or a density? | The codebook supplied with the 2024 and 2025 releases lists `材積` but gives no explicit definition of its volume convention. The published registers settle the unit: volume equals reported area times the yield-table volume per hectare. Shizuoka’s 2021 attribute definition describes the planning map’s own volume field in m³, but that field [holds per-hectare values](specs/harvest-estimate.md#map-volumes-are-not-totals). [Volume check](specs/b0-source-assumption.md#volume-check) · [Shizuoka attribute definition](https://opendata.pref.shizuoka.jp/dataset/8836/resource/63999/%E6%A3%AE%E6%9E%97%E8%A8%88%E7%94%BB%E5%9B%B320210331_%E5%B1%9E%E6%80%A7%E5%AE%9A%E7%BE%A9%E6%9B%B8.pdf#page=1) |
| What do the factors convert? | The environment ministry’s table gives dry biomass per cubic metre and species/age-specific above-ground expansion. It describes the volume convention as `気乾材積`. The national method independently corroborates the numerical values and age groups. Titrate uses only the above-ground terms. [MOE manual, table 3](https://policies.env.go.jp/earth/ghg-santeikohyo/files/manual/99_appendix_forest_carbon_changes.pdf#page=16) · [National methodology](https://www.env.go.jp/content/000398404.pdf#page=14) |
| What can a year-to-year difference show? | Shizuoka describes annual updates and indirect inventory methods. Sugi and hinoki plantation volumes follow a yield table, so a stand with unchanged area gains one modelled year of growth. A difference can also reflect revised planning values. Event attribution requires separate evidence. [Prefectural use notes](https://fcloud.pref.shizuoka.jp/info/Ryuuiten.html) |

The reviewer needs to confirm for the exact 2024 and 2025 exports whether `材積` is total
standing stem volume per record, what reference condition and bark convention it uses, and
whether both are compatible with the density factors in the proposed table. The review
also records applicable reuse terms and attribution for the inputs and coefficients. Review
whether the reported volume can be assigned to the entire unchanged planning polygon. The
total-volume path preserves the reported total on full support. The density path uses the
polygon's measured area.

## Local review and execution

The actual pilot's pending review template is in the ignored directory
`runs/tenryu-audit/pilot-2024-2025/`. Generate an equivalent draft with:

```sh
pilot=runs/tenryu-audit/pilot-2024-2025
factors=configs/factors/moe-table3-candidate.json
uv run --no-sync python -m forestcarbon.tenryu_baseline review-template \
  --candidate "$pilot/candidate.json" --factors "$factors"
```

A completed review records the reviewer and date, the selected volume basis and supporting
evidence, coefficient applicability and licensing, and authorized local use. Its hashes tie
the decision to the precise files. Keep the review and per-stand data in the local run directory.

After a completed review exists, run:

```sh
handoff="$pilot/b0-handoff"
uv run --no-sync python -m forestcarbon.tenryu_baseline prepare \
  --candidate "$pilot/candidate.json" --factors "$factors" \
  --review "$pilot/volume-and-coefficients-review.json" --output "$handoff"
uv run --no-sync titrate fetch "$handoff/run.json" --import-dir "$handoff"
uv run --no-sync titrate prepare "$handoff/run.json"
uv run --no-sync titrate estimate "$handoff/run.json"
uv run --no-sync titrate export "$handoff/run.json" --output "$handoff/estimates.gpkg"
```

The handoff uses a new directory and publishes `run.json` after writing the inputs and
manifest. Both snapshots must share their date basis. The resulting experimental comparison
uses the same mapped area for both stocks and preserves unknown event attribution. Use the
GeoPackage local layers for review. Independent paired measurements are required for
harvest-loss validation.

## Status

The actual pending review was exercised. The command stopped before creating the normalized
input directory. The synthetic test produced signed stock change and a readable GeoPackage
with the planning date basis. The reviewed-data run remains pending a source-specific forestry review.

## Provisional scenario before review

The provisional command reproduces the real two-stand engineering run. Provide the volume
basis explicitly and use the same candidate, factors, and pending review hashes:

```sh
pilot=runs/tenryu-audit/pilot-2024-2025
uv run --no-sync python -m forestcarbon.tenryu_baseline scenario \
  --candidate "$pilot/candidate.json" --factors configs/factors/moe-table3-candidate.json \
  --review "$pilot/volume-and-coefficients-review.json" --assume-volume-basis m3_total \
  --output "$pilot/b0-cli-scenario"
```

Use a fresh output directory for a replay. Both `scenario.json` and `scenario.gpkg` carry
`provisional_assumption` and the planning snapshot date basis. The JSON records the
assumption of coefficient compatibility, artifact checksums, and the unchanged review
status. The scenario publishes a local GIS layer and an aggregate report. Reviewed
baseline inputs use the separate handoff above. The real CLI replay produced identical
JSON and matched the earlier local scenario totals when the GeoPackage was reopened.
