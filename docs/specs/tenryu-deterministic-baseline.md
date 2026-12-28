# M1 P4 · Tenryu deterministic baseline

[日本語](tenryu-deterministic-baseline.ja.md)

## Batches and tasks

| Batch | Tasks |
| --- | --- |
| 1. Source evidence | 1. Verify the volume evidence against published prefectural sources. 2. Cross-check the coefficients and record the outstanding review question. |
| 2. Review and handoff | 3. Bind the review decision to the pilot and coefficient file checksums. 4. Preserve planning snapshot dates and common area through the engine. 5. Verify normalized inputs, estimates and GeoPackage with a synthetic known-answer case. |
| 3. Real pilot | 6. Verify the pending review blocks reviewed-input generation. 7. Rerun the real pilot through the provisional CLI and verify its reproducible JSON and GeoPackage. |

## Acceptance criteria

- AC1: Require an explicit review of volume basis, coefficient applicability and reuse rights for the exact input files.
- AC2: Emit deterministic signed above-ground change and the planning date basis on the reviewed handoff path.
- AC3: Reproduce the real scenario with explicit volume assumptions and review status. Require a completed review to produce reviewed normalized inputs.

## Test evidence

- AC1: `test_tenryu_baseline.TenryuBaselineTest.test_pending_review_blocks_handoff_without_creating_outputs`
- AC1: `test_tenryu_baseline.TenryuBaselineTest.test_review_cannot_authorize_changed_candidate`
- AC2: `test_tenryu_baseline.TenryuBaselineTest.test_reviewed_handoff_runs_with_planning_snapshot_dates`
- AC2: `test_baseline.BaselineTest.test_mixed_date_basis_is_rejected`
- AC3: `test_tenryu_baseline.TenryuBaselineTest.test_pending_review_blocks_handoff_without_creating_outputs`
- AC3: `test_tenryu_baseline.TenryuBaselineTest.test_scenario_is_reproducible_and_keeps_a_pending_review`
- AC3: `test_tenryu_baseline.TenryuBaselineTest.test_scenario_rejects_changed_inputs_before_writing`

## Scientific boundary

The real scenario runs before the forestry review as requested. The reviewed handoff still requires confirmation of the volume basis, applicability of the coefficients, and intended reuse.

## Phase evidence

See the [B0 review and workflow](../tenryu-b0.md). The real scenario was replayed and its GeoPackage reopened. The scientific review is pending.
