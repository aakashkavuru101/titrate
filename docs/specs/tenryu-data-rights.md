# Tenryu sample rights and audit

[日本語](tenryu-data-rights.ja.md)

The next phase prepares the first field-level audit of the 2024 and 2025 original releases.
Public portal metadata are confirmed. The original bytes still need to be staged and audited.

## Acceptance criteria

- AC1: Stage both register formats, the two planning archives and their codebooks with checksums.
- AC2: Stream CSV and XLSX registers to report key counts and blank fields without exporting keys.
- AC3: Preserve the published age boundary and reproduce above-ground-only coefficient examples.

## Test evidence

- AC2: `test_register_audit.RegisterAuditTest.test_counts_duplicates_without_exposing_identifiers`
- AC2: `test_register_audit.RegisterAuditTest.test_audits_xlsx_without_conflating_text_and_numeric_keys`
- AC3: `test_factor_candidate.FactorCandidateTest.test_aboveground_conversion_at_age_boundary`
- AC3: `test_factor_candidate.FactorCandidateTest.test_open_ended_age_range_rejects_overlaps`

## Review questions

- AC1: Can the original files and their checksums be independently confirmed, including any source-specific reuse notices?
- AC3: Has a forestry reviewer approved the candidate coefficients for the pilot's volume definitions and target domain?
