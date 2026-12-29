# Tenryu sample rights and audit

[日本語](tenryu-data-rights.ja.md)

This phase audits the 2024 and 2025 original releases using checksum-pinned copies. It
records aggregate join evidence before the project selects or normalizes individual stands.

## Acceptance criteria

- AC1: Stage both register formats, the two planning archives and their codebooks with checksums.
- AC2: Stream CSV and XLSX registers to report key counts and blank fields without exporting keys.
- AC3: Preserve the published age boundary and reproduce above-ground-only coefficient examples.
- AC4: Report single-key and composite-key join cardinality without exposing source identifiers.

## Test evidence

- AC2: `test_register_audit.RegisterAuditTest.test_counts_duplicates_without_exposing_identifiers`
- AC2: `test_register_audit.RegisterAuditTest.test_audits_xlsx_without_conflating_text_and_numeric_keys`
- AC3: `test_factor_candidate.FactorCandidateTest.test_aboveground_conversion_at_age_boundary`
- AC3: `test_factor_candidate.FactorCandidateTest.test_open_ended_age_range_rejects_overlaps`
- AC4: `test_tenryu_audit.TenryuAuditTest.test_audit_groups_composite_keys_and_reports_only_aggregates`

## Review questions

- AC1: Confirm the aggregate evidence uses the supplied originals and that the intended derivative release respects the source notices.
- AC3: Has a forestry reviewer approved the candidate coefficients for the pilot's volume definitions and target domain?
