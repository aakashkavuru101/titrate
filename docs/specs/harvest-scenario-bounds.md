# M2 P10 · Tenryu harvest scenario bounds

[日本語](harvest-scenario-bounds.ja.md)

Product specification §8 calls for uncertainty in stock change. This phase reports a conditional range for the real Tenryu B1 scenario using the cached inputs from P9. The range quantifies the effects of the existing tested NBR thresholds and incomplete optical coverage while holding starting stock and the zero-retention scenario fixed.

| Batch | Tasks |
| --- | --- |
| 1. Inputs and scope | 1. Verify the B0 inventory, B1 candidate files and their fingerprints. 2. Preserve the selected study groups and define how unresolved optical area enters the bounds. |
| 2. Conditional bounds | 3. Check shared grid, dates and nested masks. 4. Measure partial cells and propagate both cutoffs and missing area into the carbon change. 5. Report aggregate bounds with explicit denominators and fingerprints. |
| 3. Proof and handoff | 6. Test coverage, provenance and aggregation, and run the real cached data twice. 7. Record results and limitations in English and Japanese. |

## Acceptance criteria

- AC1: Use the exact B0 and B1 evidence from the cached study. Reject altered rasters, mismatched inventory and incompatible or non-nested masks.
- AC2: Use true area intersections. With visible candidate area at the broad and strict cutoffs, bound the contribution of unobserved area between zero and its full potential loss.
- AC3: Keep the original point estimate cohort separate from all stands with usable B0. Report withheld stands and aggregate provenance without publishing stand-level records.

## Test evidence

- AC1: `test_tenryu_harvest_bounds.HarvestBoundsTest.test_pinned_b1_rejects_changed_candidate_or_inventory`
- AC1: `test_tenryu_harvest_bounds.HarvestBoundsTest.test_rejects_inconsistent_optical_inputs`
- AC2: `test_tenryu_harvest_bounds.HarvestBoundsTest.test_propagates_missing_support_and_ordered_cutoffs`
- AC2: `test_tenryu_harvest_bounds.HarvestBoundsTest.test_full_support_and_no_support_have_distinct_bounds`
- AC3: `test_tenryu_harvest_bounds.HarvestBoundsTest.test_aggregate_has_denominators_and_no_stand_records`

## Calculation

For stand area A, let V be the area with valid optical observations in both periods. Let B and S be the candidate areas at the existing 0.15 and 0.30 NBR cutoffs. These are the broad and strict masks built from the same optical inputs. The tool checks the masks share valid pixels and are nested on the assessed support. Let C₀ be the B0 starting stock and r the remaining fraction, fixed at the P9 assumption of zero. The modeled change lies between `−C₀ × (1 − r) × (B + A − V) / A` and `−C₀ × (1 − r) × S / A`. This calculation assumes uniform starting carbon density and no growth. It permits all or none of the missing area to contribute optical candidate loss in the scenario.

The endpoints come from the archived B1 files. Their raster and report fingerprints are recorded alongside the underlying inventory and group membership hashes. Use the optical extra, then run from the repository checkout:

```sh
run="$HOME/Desktop/titrate/runs/tenryu-audit/harvest-estimate"
uv run --no-sync python scripts/bound-tenryu-harvest.py "$run" \
  --output "$run/scenario-bounds.json"
```

The computation uses existing local artifacts and needs no network. The result has planning dates and `source_assumption` status. The stand-level estimate contract and scoring gate are unchanged.

## Real-data result

Ranges below report signed B1 change in tC. The more negative endpoint corresponds to greater modeled loss. Values are rounded here. The linked JSON retains the aggregate replay values.

| Population | Stands | Conditional change range | Original B1 point estimate at cutoff 0.20 |
| --- | ---: | ---: | ---: |
| Leads with a P9 point estimate | 28 of 35 | −2,095.4 to −1,665.1 | −1,953.8 |
| Controls with a P9 point estimate | 32 of 35 | −739.6 to −244.5 | −493.5 |
| All leads with usable B0 stock and area | 31 of 35 | −2,412.8 to −1,924.1 | — |
| All controls with usable B0 stock and area | 35 of 35 | −741.4 to −246.3 | — |

Three leads and three controls had partial optical coverage. They receive a conditional range while retaining their original point-estimate omission. Four leads lack a usable B0 result, so their stock change stays outside the bounded cohort. [Aggregate bounds](../evidence/tenryu-harvest-scenario-bounds.json) · [P9 method and starting assumptions](harvest-estimate.md)

The report sets statistical coverage to null. The ranges leave acquisition timing, starting-stock error, coefficient applicability, actual retention and event cause unresolved. The leads were selected using an optical signal, and the comparison stands may include real change. Calibrated prediction intervals and harvest accuracy still require independent observations. Keep the forestry review open and use the P9 results as a source-assumption scenario.
