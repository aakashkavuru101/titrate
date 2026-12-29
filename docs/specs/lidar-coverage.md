# M2 P7 · LiDAR coverage of the Tenryu leads

[日本語](lidar-coverage.ja.md)

This phase checks which [clear-cut leads](clearcut-leads.md) have airborne LiDAR data and when it was flown. It covers the first two steps of the first sprint in product specification §14: verify Tenryu's processed LiDAR products and dates, then intersect them with stand footprints.

**Result: 29 of the 35 supported leads (30.7 ha) have LiDAR canopy heights from before the clearing. In 25 of them the median height was at least 10 m.** Shizuoka's later survey may supply the matching "after" heights. Its host is closed until 3 January 2027, so that half is blocked. Zero pairs are qualified.

| Batch | Tasks |
| --- | --- |
| 1. Source discovery | 1. Find the LiDAR products that cover Tenryu, with their survey years and terms. 2. Record what cannot be checked yet. |
| 2. Coverage | 3. Pin the older height maps by checksum. 4. Measure coverage, survey year and canopy height for each stand. |
| 3. Verification and handoff | 5. Test coverage, timing, source and privacy rules on known answers. 6. Publish aggregates and limits in English and Japanese. |

## Acceptance criteria

- AC1: Count a stand as covered only if at least 80% of its pixels hold a height and one survey year applies.
- AC2: Count a stand towards a possible pair only if it had tall canopy in the older survey and was cleared before FY2021.
- AC3: Refuse height maps that do not match the pinned checksums.
- AC4: Publish aggregates only. Keep stand locations and identifiers local.

## Test evidence

- AC1: `test_tenryu_lidar_coverage.TenryuLidarCoverageTest.test_measures_heights_and_rejects_missing_or_mixed_surveys`
- AC2: `test_tenryu_lidar_coverage.TenryuLidarCoverageTest.test_counts_only_tall_stands_cleared_before_the_next_survey`
- AC3: `test_tenryu_lidar_coverage.TenryuLidarCoverageTest.test_refuses_archives_that_do_not_match_the_pinned_files`
- AC4: `test_tenryu_lidar_coverage.TenryuLidarCoverageTest.test_report_leaves_out_stand_keys_and_locations`

## Surveys found

| Product | Flown | Terms | Status |
| --- | --- | --- | --- |
| Shizuoka canopy height maps, western sheets 1 to 3, 5 m cells | FY2006, FY2009 or FY2012 at the leads, from the publisher's index | CC BY | Downloaded, pinned and measured |
| Shizuoka forest resource analysis, Tenryu plan area: tree points, species polygons and resource polygons | FY2021 (R3) for the Hamamatsu files. One file shared with Shimada and Mori is FY2020 (R2) | CC BY. The record also points to the Public Data License 1.0 | Blocked. Footprints not checked |
| VIRTUAL SHIZUOKA point cloud, central and western area | Published March 2022. The record lists a flight-date spreadsheet. 117 tiles added in October 2025 were flown in FY2024–25 | CC BY 4.0 or ODbL | Blocked. Flight dates and tiles not checked |

The two blocked products are hosted by the G-Spatial Information Center. It suspended its service from 29 December 2026 to 3 January 2027 as a security measure. The facts above come from a separate public catalogue's copy of the records.

[Western sheet 1](https://opendata.pref.shizuoka.jp/dataset/fuji-81.html) · [Sheet 2](https://opendata.pref.shizuoka.jp/dataset/fuji-82.html) · [Sheet 3](https://opendata.pref.shizuoka.jp/dataset/fuji-83.html) · [Resource analysis record](https://search.ckan.jp/datasets/www.geospatial.jp__ckan__dataset:tenryu-keikaku) · [Point cloud record](https://search.ckan.jp/datasets/www.geospatial.jp__ckan__dataset:virtual-shizuoka-mw) · [Closure notice](https://aigid.jp/2026/12/3563/)

## Results

| Stands | Covered | Median canopy height | At least 10 m |
| --- | ---: | ---: | ---: |
| Supported leads | 29 of 35 | 21.0 m | 25 |
| Other young stands | 26 of 34 | 20.9 m | 20 |
| Comparison stands | 56 of 69 | 23.3 m | 53 |

| Drop year of supported leads | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Covered by the older survey | 3 | 7 | 7 | 2 | 6 | 3 | 1 |

**The first places to look for a pair are 15 stands (13.6 ha).** They had tall canopy in the older survey and were cleared by 2020, so a FY2021 flight would have seen them after the clearing. Any that fall in the shared FY2020 file need exact flight dates first. Leads cleared in 2022 or later would need the FY2024–25 tiles instead.

The 80% and 10 m limits were set before the heights were read. The split at FY2021 follows the survey label and was added after the first run.

[Aggregate report](../evidence/tenryu-lidar-coverage.json) · [Pinned sources](../../configs/tenryu-height-maps.json)

## Limits

- The heights carry no biomass. The publisher does not say how each 5 m cell value was derived, so the later [candidate height method](height-to-carbon.md) cannot be applied to them yet.
- The index gives fiscal years only. Reference qualification needs actual measurement dates.
- The older surveys were flown at least four years before the clearings. A comparison with FY2021 would combine growth and harvest.
- Four covered leads had a median height below 10 m, two of them below 6 m in FY2012. A plantation harvest a few years later is unlikely in those two.
- Tall canopy followed by a clearing fits a harvest. It does not prove one. Event evidence is still needed.

## Run the check

```sh
uv sync --locked --extra optical
uv run --no-sync python scripts/check-tenryu-lidar-coverage.py \
  runs/tenryu-audit/clearcut-leads/leads.gpkg western-1.zip western-2.zip western-3.zip \
  --output runs/tenryu-audit/lidar-coverage/coverage.gpkg
```

The run takes about 3 seconds. The GeoPackage holds stand locations and register keys. Keep it under the ignored `runs/` path.

Source: 静岡県樹高分布図, Shizuoka Prefecture, CC BY. Aggregated by this project.

## Next evidence

When the host reopens, check the FY2021 footprints and flight dates against the 15 stands, then read the terms and method notes. If both surveys cover the same ground, choose a documented height-to-carbon method and look for harvest records. A pair can enter the benchmark only through [reference qualification](reference-qualification.md).
