# M1 P3 · Tenryu stand identity and paired references

[日本語](tenryu-stand-identity.ja.md)

## Batches and tasks

| Batch | Tasks |
| --- | --- |
| 1. Source readers | 1. Share the checksum and shapefile readers with the aggregate audit. 2. Test exclusion of duplicate, changed, and overlapping matches. |
| 2. Engineering pilot | 3. Implement the conservative pilot selector and local evidence format. 4. Run the selector on the original 2024 and 2025 files. 5. Publish aggregate provenance and selection counts. |
| 3. Paired references | 6. Screen existing Japanese reference leads against the eligibility requirements. 7. Record the decision, verify the phase, and prepare the phase PR. |

## Acceptance criteria

- AC1: Reject ambiguous joins, changed boundaries, unsupported records, and overlapping pilot selections.
- AC2: Produce a local pilot with one sugi and one hinoki, an aggregate report and pinned source checksums.
- AC3: Separate eligible references from leads and record any gap that blocks the harvest benchmark.
- AC4: Publish phase batch and task counts and a summary before opening the PR.

## Test evidence

- AC1: `test_tenryu_pilot.TenryuPilotTest.test_selects_one_safe_record_per_species`
- AC1: `test_tenryu_pilot.TenryuPilotTest.test_abstains_if_only_overlapping_pair_exists`
- AC1: `test_tenryu_audit.TenryuAuditTest.test_audit_groups_composite_keys_and_reports_only_aggregates`

## Phase evidence

The run results and remaining gates are recorded in the [pilot and reference report](../tenryu-pilot.md).
