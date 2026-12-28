# Offline deterministic baseline

Evaluate two dated, normalized stand snapshots in a verified metric CRS. Inputs carry content
hashes, use permissions, inventory basis, and an attribution record. Synthetic inputs exercise
the pipeline while the Tenryu source files and conversion factors remain under audit.

## Acceptance criteria

- AC1: Convert total volume and density consistently, apply the age-matched species factors,
  preserve the direction of change, and distinguish a measured zero from missing input.
- AC2: Crosswalk stands that split or merge and use the same valid spatial support for both
  stocks. Reject overlapping stand polygons and flag unsupported components.
- AC3: Verify source bytes against the manifest before processing. Reject a source whose
  permission for the intended use remains unknown.
- AC4: Produce reproducible, experimental JSON and a readable GeoPackage with evidence links.

## Test evidence

- AC1: `test_baseline.BaselineTest.test_signed_change_and_units`
- AC1: `test_baseline.BaselineTest.test_zero_and_missing`
- AC1: `test_baseline.BaselineTest.test_species_age_classes`
- AC2: `test_baseline.BaselineTest.test_split_merge_common_support`
- AC2: `test_baseline.BaselineTest.test_overlapping_inputs_are_rejected`
- AC2: `test_baseline.BaselineTest.test_coverage_threshold_abstains`
- AC3: `test_baseline.PipelineTest.test_hash_and_rights_gate`
- AC3: `test_baseline.PipelineTest.test_recovers_corrupt_cache_and_rejects_stale_preparation`
- AC4: `test_baseline.PipelineTest.test_offline_workflow`
