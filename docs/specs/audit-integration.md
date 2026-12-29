# M1 P6 · Tenryu audit integration

[日本語](audit-integration.ja.md)

The original-data audit and the pilot selector were built on `phase/data-rights-samples`. PR #2 merged into that branch, so neither reached `main`. This phase brings both into `main` and checks that the combined code still reproduces the recorded results.

| Batch | Tasks |
| --- | --- |
| 1. Merge | 1. Merge the audit branch with its history and keep both sides of each conflict. 2. Add the XLSX reader dependency to `uv.lock`. |
| 2. Replay | 3. Rerun the aggregate audit and pilot selection on the checksum-pinned originals. 4. Rerun the provisional B0 scenario and the blocked reviewed-input path. |
| 3. Handoff | 5. Correct status text that predates the merged phases, in English and Japanese. 6. Record the evidence and open the phase PR. |

## Acceptance criteria

- AC1: The CSV and XLSX register audit, the planning-map join audit and the pilot selector pass their tests alongside the existing engine.
- AC2: On the original files, the merged code reproduces both committed aggregate reports and the local candidate file pinned by the pending review.
- AC3: The pending review still blocks reviewed Tenryu inputs.
- AC4: Published files contain aggregates and checksums, with no record identifiers, stand geometries or stand-level register values.

## Test evidence

- AC1: `test_register_audit.RegisterAuditTest.test_audits_xlsx_without_conflating_text_and_numeric_keys`
- AC1: `test_tenryu_audit.TenryuAuditTest.test_audit_groups_composite_keys_and_reports_only_aggregates`
- AC1: `test_tenryu_pilot.TenryuPilotTest.test_selects_one_safe_record_per_species`
- AC1: `test_tenryu_pilot.TenryuPilotTest.test_abstains_if_only_overlapping_pair_exists`
- AC3: `test_tenryu_baseline.TenryuBaselineTest.test_pending_review_blocks_handoff_without_creating_outputs`

## Replay on the original files

Run on 2026-12-29 with Python 3.12 on Apple Silicon macOS. The originals and the candidate file stay local, so CI cannot repeat this check.

| Output | Compared with | Result |
| --- | --- | --- |
| Aggregate audit | [Committed report](../evidence/tenryu-2024-2025-audit.json) | Byte-identical |
| Pilot selection report | [Committed report](../evidence/tenryu-pilot-2024-2025.json) | Byte-identical |
| Candidate file | Local file pinned by the pending review, SHA-256 `a1f0d355e961f96a09cd3be7789d9a648c0ec31ff654f1f945e8fb8fbf054df5` | Byte-identical |
| Provisional B0 scenario report | Earlier local run | Same except `engine_sha256`, which changes with the code. 33.78989 → 34.39143 tC over 0.72011 ha |
| Reviewed-input command | Pending review | Exit code 2, no output directory |

`$stage` is the directory of staged originals and `$out` is a new local directory. The [sample audit](../tenryu-sample-audit.md) explains staging.

```sh
uv run --no-sync python scripts/audit-tenryu-sample.py "$stage" > "$out/audit.json"
cmp "$out/audit.json" docs/evidence/tenryu-2024-2025-audit.json
uv run --no-sync python -m forestcarbon.tenryu_pilot "$stage" \
  --output "$out/candidate.json" > "$out/pilot.json"
cmp "$out/pilot.json" docs/evidence/tenryu-pilot-2024-2025.json
```

## Remaining gates

The replay shows that the software is reproducible. It says nothing about accuracy. The B0 result stays provisional until a forestry reviewer confirms the volume basis, coefficient applicability and asset use. Zero independent Tenryu harvest pairs are qualified. [B0 review](../tenryu-b0.md) · [Reference qualification](reference-qualification.md)
