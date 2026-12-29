# M2 P6 · Tenryu clear-cut leads

[日本語](clearcut-leads.ja.md)

This phase looks for places in Tenryu where a clear-cut probably happened, so that the search for measured before and after data can start there. It combines the register's young stands with free Sentinel-2 scenes from 2017 to 2025.

**Result: 35 of 69 recently replanted stands (40.2 ha) show a clearing that fits the register. The same signal appears in 5 of 69 comparison stands.** These are leads. They are not verified harvests, and they carry no measured carbon.

| Batch | Tasks |
| --- | --- |
| 1. Register signals | 1. Test which register changes can indicate a harvest. 2. Select young stands and matched comparison stands. |
| 2. Satellite screen | 3. Pin the scene list and check reflectance offsets and terms of use. 4. Measure yearly NBR and score the drops. |
| 3. Verification and handoff | 5. Test selection, measurement, scoring and offset checks on known answers. 6. Run the real screen and record its limits in English and Japanese. |

## Acceptance criteria

- AC1: Pair each young stand with the nearest unused old stand of the same species whose polygon did not change.
- AC2: Count a lead only if its NBR drop meets the cutoff, lasts, and fits the register age. Remove changes shared by all comparison stands.
- AC3: Use clear pixels only, and refuse a scene whose reflectance offset is not marked as applied.
- AC4: Publish aggregates and scene IDs only. Keep stand locations and identifiers local.

## Test evidence

- AC1: `test_tenryu_clearcuts.TenryuClearcutTest.test_pairs_young_stands_with_nearest_unchanged_old_stands`
- AC2: `test_tenryu_clearcuts.TenryuClearcutTest.test_scores_only_timed_and_sustained_drops`
- AC3: `test_tenryu_clearcuts.TenryuClearcutTest.test_measures_clear_pixels_and_skips_cloudy_stands`
- AC3: `test_tenryu_clearcuts.TenryuClearcutTest.test_refuses_scene_without_applied_offset`

## What the register can show

| Signal between the 2024 and 2025 snapshots | Finding |
| --- | --- |
| Change to the harvested-land class `伐採跡地` | None. Both years list 114 records. |
| Age falls by more than 5 years | 74 records, 65 of them sugi or hinoki before the change. In 2025, 20 of the 65 are aged 2. Others are aged 27 to 72, which looks more like a corrected record than a replanted stand. |
| Operation history | The codebook defines only selective cutting (`択伐`) and thinning (`間伐`) as methods, so it cannot identify a clear-cut. |

The screen therefore starts from single-component sugi and hinoki plantation stands of at least 0.5 ha that the 2025 register lists as aged 1 to 8. That gives 69 stands.

## Method

- **Comparison stands:** the nearest unused stand of the same species, aged 40 or more, whose age rose by one year on an unchanged polygon.
- **Scenes:** 53 Sentinel-2 Level-2A scenes on tiles 53SQU and 53SQV, listed in the [scene file](../../configs/tenryu-clearcut-scenes.json) with the selection rule.
- **Measure:** the median NBR, (B8A − B12) / (B8A + B12), over vegetation and bare-ground pixels. A stand needs at least 8 pixels and 80% clear cover.
- **Season:** each scene's median over the comparison stands is subtracted. Spring scenes read lower than autumn scenes across all stands.
- **Rule:** the largest drop between consecutive years is at least 0.20. The mean of the drop year and the next year is also at least 0.20 lower. The last forested year is no later than 2025 minus the register age. That year is an inferred planting year.

The 0.20 cutoff was set before any result was seen. Three rules came after the first run. One scene gave impossible NBR values and was removed, because its metadata wrongly says the offset was not applied. The seasonal correction and the two-year rule were then added. All three affect the counts, so treat this as an exploratory screen. Use a fixed protocol for any accuracy claim.

## Results

| Cutoff | Leads supported | Comparison stands flagged |
| ---: | ---: | ---: |
| 0.15 | 44 of 69 | 5 of 69 |
| **0.20** | **35 of 69** | **5 of 69** |
| 0.30 | 26 of 69 | 2 of 69 |

| Drop year | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Supported leads | 3 | 8 | 8 | 4 | 6 | 4 | 2 |

[Aggregate report](../evidence/tenryu-clearcut-leads.json)

## Limits

- A lasting NBR drop shows lost canopy. It does not show the cause. Landslides, storm damage and land conversion can look the same.
- The 34 unsupported stands may have been cleared before 2017, cleared in part, or recorded wrongly. The screen does not separate these.
- Flagged comparison stands are either false alarms or clearings that the register has not recorded. The screen cannot tell which.
- The register age was used to select the stands and to time the drop. The two sources are not a fully independent confirmation.
- The annual comparison dates a drop only to the interval between two yearly medians.

## Run the screen

```sh
uv sync --locked --extra optical
uv run --no-sync python scripts/screen-tenryu-clearcuts.py "$stage" \
  --output runs/tenryu-audit/clearcut-leads/leads.gpkg
```

The script needs network access to read parts of the public scenes. The 2026-12-29 run took 86 seconds. The GeoPackage holds stand locations and register keys. Keep it under the ignored `runs/` path.

Contains modified Copernicus Sentinel data 2017–2025. The European Commission's notice permits reproduction, distribution and adaptation with this attribution. [Legal notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice) · [Public scene archive](https://registry.opendata.aws/sentinel-2-l2a-cogs/)

## Next evidence

Check the supported leads against high-resolution imagery or harvest notifications, then look for LiDAR or field surveys on both sides of the drop year. A lead can enter the benchmark only through [reference qualification](reference-qualification.md). Zero pairs are qualified.
