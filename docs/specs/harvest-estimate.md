# M2 P9 · First real harvest carbon estimate

[日本語](harvest-estimate.ja.md)

This phase runs Titrate's core calculation on real clear-cut leads for the first time: carbon before, carbon after, and the change. It follows the first measurable task in product specification §1.

**Result: for 28 cleared stands (29.6 ha) holding a modelled 2,497 tC, the register shows a change of −529 tC and the satellite scenario shows −1,954 tC.** For 19 of the 28, the register still shows growth in the year after the satellite sees the clearing. These are modelled stocks and a loss scenario. No carbon was measured, so accuracy is unknown.

| Batch | Tasks |
| --- | --- |
| 1. Register history | 1. Pin the 2017 to 2023 registers and planning maps. 2. Check the volume fields and link each lead to the stand it was cut from. |
| 2. Real estimates | 3. Run the register estimate (B0) through the normal pipeline. 4. Build yearly Sentinel-2 composites and run the loss scenario (B1). 5. Run the same steps on uncut comparison stands. |
| 3. Verification and handoff | 6. Fix the engine faults found on real polygons. 7. Test the new steps, correct earlier text and record limits in English and Japanese. |

## Acceptance criteria

- AC1: Take each stand's volume from the register's own totals, on the polygons it lies on in each year.
- AC2: Use only clear, aligned pixels, and merge same-day tiles into one observation.
- AC3: Allow planning dates in B1 only by explicit choice, and keep the result labelled so it cannot be scored.
- AC4: Return a valid common area when polygons change shape between years.
- AC5: Pin every register file. Publish group totals only.

## Test evidence

- AC1: `test_tenryu_harvest_estimate.TenryuHarvestEstimateTest.test_turns_register_totals_into_per_hectare_components`
- AC1: `test_tenryu_harvest_estimate.TenryuHarvestEstimateTest.test_compares_a_new_stand_with_the_larger_stand_it_was_cut_from`
- AC2: `test_tenryu_harvest_estimate.TenryuHarvestEstimateTest.test_reads_clear_reflectance_and_merges_one_day`
- AC3: `test_disturbance.DisturbanceTest.test_planning_scenario_needs_an_explicit_choice_and_stays_labelled`
- AC3: `test_benchmark_readiness.BenchmarkReadinessTest.test_planning_dates_cannot_match_observed_dates`
- AC4: `test_baseline.BaselineTest.test_touching_polygons_leave_only_areas_in_the_common_support`
- AC5: `test_tenryu_harvest_estimate.TenryuHarvestEstimateTest.test_refuses_a_changed_register_file`
- AC5: `test_tenryu_harvest_estimate.TenryuHarvestEstimateTest.test_report_holds_group_totals_without_stand_records`

## Method

For a stand whose largest satellite drop falls in year Y:

| Step | Input |
| --- | --- |
| Carbon before | Register of 31 March, year Y−1. The Y−1 images, taken after that date, still show forest. |
| Register change (B0) | Registers of 31 March, years Y−1 and Y+1 |
| Satellite change (B1) | Share of the stand whose NBR falls by at least 0.20 between the Y−1 and Y composites, times the carbon before |

- **Stands:** the 35 supported [clear-cut leads](clearcut-leads.md) and their 35 matched comparison stands. Each comparison stand uses its lead's year.
- **Conversion:** register volume × the existing [above-ground coefficients](../../configs/factors/moe-table3-candidate.json). Species other than sugi and hinoki are not estimated.
- **After a clear-cut:** the scenario assumes that no living above-ground carbon remains on cleared pixels.
- **Composites:** the median of the clear pixels from the [53 pinned scenes](../../configs/tenryu-clearcut-scenes.json), 15 April to 31 October each year.

The 0.20 cutoff, the zero remainder and the 90% coverage minimum were set before the results were seen.

## Results

| | Cleared leads | Comparison stands |
| --- | ---: | ---: |
| Stands estimated | 28 of 35 | 32 of 35 |
| Area | 29.6 ha | 76.0 ha |
| Modelled carbon before | 2,497 tC | 6,652 tC |
| Register change (B0) | −529 tC | +192 tC |
| Register still shows growth | 19 | 32 |
| **Satellite change (B1)** | **−1,954 tC** | **−494 tC** |
| Share of carbon lost, B1 | 78% | 7% |
| Stands losing at least half, B1 | 25 | 2 |

| NBR cutoff | Leads, B1 | Comparison stands, B1 |
| ---: | ---: | ---: |
| 0.15 | −2,095 tC (84%) | −740 tC (11%) |
| **0.20** | **−1,954 tC (78%)** | **−494 tC (7%)** |
| 0.30 | −1,665 tC (67%) | −244 tC (4%) |

Ten stands have no estimate. In six, a pixel had no clear view (3 leads, 3 comparison stands). In four leads, the earlier register lists another species. [Aggregate report](../evidence/tenryu-harvest-estimate.json)

## Map volumes are not totals

Shizuoka's 2021 attribute definition describes the planning map's volume field (`森林簿材積`) as m³. In the 2017 to 2022 maps, that field equals the register volume **per hectare** for every single-row polygon tested. For mixed stands it is a sum of per-hectare values, as all 41,869 two-row polygons in the 2020 map show. Using it as a total gives the wrong carbon, so this phase reads volumes from the register files. Earlier documents cited that definition as support for the unit. They are corrected here. The [direct volume check](b0-source-assumption.md#volume-check) on the register is unaffected.

## Limits

- **The two sides are not independent.** These leads were chosen because their NBR dropped. The 78% shows that the calculation works on them. It does not measure detection accuracy.
- **Carbon before is a yield-table value.** Its fit to the real stands is unknown, and the bark and moisture questions stay open. The [forestry review](b0-source-assumption.md) has not been done.
- **The comparison loss is not pure error.** Two comparison stands lose at least half their carbon in the scenario and may be real clearings that the register has not recorded.
- **Some clearings may be only partly counted.** Images from early in year Y can show forest that was cut later that year.
- **The cause is not known.** The event class stays `unknown`. No harvest record was checked.
- **No uncertainty interval is given.** The cutoff table shows one source of variation only.
- The result carries planning dates and cannot enter the benchmark. Zero reference pairs are qualified.

## Run the estimate

```sh
uv sync --locked --extra optical
uv run --no-sync python scripts/estimate-tenryu-clearcuts.py \
  runs/tenryu-audit/clearcut-leads/leads.gpkg runs/tenryu-audit/history "$stage" \
  --work runs/tenryu-audit/harvest-estimate
```

`history` holds the [pinned register and map files](../../configs/tenryu-register-history.json), and `$stage` is the audited 2024 and 2025 folder. The script needs network access and took 97 seconds. The work folder holds stand locations. Keep it under the ignored `runs/` path.

For other inventories, the command-line option is `titrate estimate-disturbance --allow-planning-dates`.

Sources: forest registers and planning maps, Shizuoka Prefecture, CC BY 4.0. Contains modified Copernicus Sentinel data 2017–2024.

## Next evidence

1. Attach an uncertainty interval to the carbon change, as product specification §8 requires.
2. Replace the modelled "before" stock with a measured one where LiDAR allows it, using the [candidate height method](height-to-carbon.md).
3. Search all sugi and hinoki stands, not only the preselected leads, to measure missed and false detections.

The next phase quantifies threshold and missing-coverage effects in a separate
[conditional scenario bounds report](harvest-scenario-bounds.md).
