# M2 P5 · Independent reference qualification

[日本語](reference-qualification.ja.md)

This phase implements the benchmark review handoff from product specification P0-05 and §16. The command applies a documented review to one pinned reference file. The reviewer is responsible for verifying the evidence and deciding which pairs can be used.

| Batch | Tasks |
| --- | --- |
| 1. Discovery and scope | 1. Recheck the public documents and access routes for the strongest existing survey leads. 2. Define the decisions and evidence required for stock-change and harvest-loss benchmarks. |
| 2. Review and frozen selection | 3. Verify source rights, reference and review hashes, and per-pair decisions. 4. Check spatial leakage across splits and freeze eligible reviewed test IDs with explicit blocked outcomes. 5. Apply an optional frozen selection to the paired evaluator and link its hash in the aggregate output. |
| 3. Verification and handoff | 6. Exercise accepted, pending, amended, overlapping and harvest-control cases. 7. Publish the operating procedure and source findings in English and Japanese. |

## Acceptance criteria

- AC1: Require benchmark use rights and exact agreement between the reviewed file and the reference checksum. Require documented evidence for accepted decisions and reject positive-area overlap across splits.
- AC2: Freeze only eligible, independently reviewed test pairs. A harvest-loss benchmark requires at least one accepted clear-cut or thinning pair within its observation dates, together with documented event evidence. Return a blocked audit when those requirements are missing.
- AC3: Let the evaluator use a supplied audit only with its exact reviewed reference file and data class. Record the audit fingerprint and selected count without copying its stand-level records into the benchmark report.

## Test evidence

- AC1: `test_reference_audit.ReferenceAuditTest.test_review_and_audit_are_bound_to_exact_reference_bytes`
- AC1: `test_reference_audit.ReferenceAuditTest.test_accepted_review_requires_complete_evidence`
- AC1: `test_reference_audit.ReferenceAuditTest.test_spatial_overlap_crossing_splits_is_rejected`
- AC2: `test_reference_audit.ReferenceAuditTest.test_freezes_reviewed_pair_and_tracks_audit_fingerprint`
- AC2: `test_reference_audit.ReferenceAuditTest.test_pending_or_unreviewed_pairs_do_not_enter_benchmark`
- AC2: `test_reference_audit.ReferenceAuditTest.test_harvest_task_requires_a_verified_harvest`
- AC2: `test_reference_audit.ReferenceAuditTest.test_bounded_harvest_pair_can_be_frozen`
- AC3: `test_reference_audit.ReferenceAuditTest.test_freezes_reviewed_pair_and_tracks_audit_fingerprint`
- AC3: `test_reference_audit.ReferenceAuditTest.test_review_and_audit_are_bound_to_exact_reference_bytes`

## Review and run

Use the existing version 1 paired reference and source records. The source must record `benchmark` use, applicable rights, and the SHA-256 of the reference file. Actual observations, normalized stock values in tC, suitable common support, and disjoint split groups are required for evaluation.

Prepare a separate local version 1 JSON review with `task` (`stock_change` or `harvest_loss`), `reference_sha256`, `reviewer`, and a `decisions` list. Each decision includes `reference_id`, `decision` (`accepted`, `pending`, or `rejected`), and the evidence record when accepted. Use local evidence references or citations for these fields.

| Evidence field | Review what it represents |
| --- | --- |
| `spatial_support` | Same footprint, location precision and CRS at both observations. Check masking or coordinate offsets against intended use. |
| `measurement_dates` | Actual observation dates and, for event comparisons, timing relative to the event. |
| `biomass_conversion` | Comparable living above-ground pool, measurement basis, conversion methods and uncertainty. |
| `independence` | Disjoint training lineage, no shared or derived labels, and appropriate spatial or event grouping. |
| `reuse_rights` | Asset-specific permission for this benchmark and constraints on publishing results. |
| `event` | For a harvest task, an independent execution record with a bounded date window or evidence for a no-change control. |

```sh
uv run --no-sync titrate audit-references --reference paired.json \
  --reference-source paired-source.json --review pair-review.json --output reference-audit.json

uv run --no-sync titrate evaluate --reference paired.json \
  --reference-source paired-source.json --reference-audit reference-audit.json \
  --estimate b0.json --estimate b1.json --output benchmark.json
```

The audit is a local artifact. It contains accepted IDs, counts, exclusions, task and input hashes. The audit does not transfer the geometry, stock values, reviewer identity or evidence text to the benchmark. The software checks positive-area geometric intersections across splits as one leakage test. Adjacent sites, shared acquisition lineage and overlapping predictors also need human review. A ready audit is a procedural gate for the supplied candidate file. Sample size and statistical representativeness require a separate study design. Training and redistribution require their own rights review.

Exit code 2 covers `blocked_no_accepted_pairs` and `blocked_no_harvest_pairs` in a saved audit. Feeding a blocked audit to the evaluator produces no eligible scored pairs. Changing any bytes in the reference file invalidates the existing review and audit. Keep candidate and review files local and publish aggregate findings only when the terms permit.

## Source discoveries and remaining evidence

The later [clear-cut screen](clearcut-leads.md) lists Tenryu stands where existing field or LiDAR observations would be most useful. Its leads are not qualified pairs. The [LiDAR coverage check](lidar-coverage.md) finds canopy heights from before the clearing for 29 of the 35 supported leads. A [candidate height method](height-to-carbon.md) is pinned for `biomass_conversion`. It has not been validated on independent plots.

**Zero qualified Tenryu harvest pairs established in this phase.** These findings use publisher pages and method documents. The review did not examine or accept plot-level records.

| Lead | Evidence and next acquisition boundary |
| --- | --- |
| Shizuoka University Tenryu | The public catalogue lists a 2015 tree census and weather series. Seek an existing second tree census with the same surveyed footprint and recorded event history, plus the asset-level reuse terms. |
| Monitoring Sites 1000 | Its 2023 guide describes repeated tree censuses from 2004–22, including five plantation plots, and lists workbook metadata for plot geometry, position and survey records. The download page requests a questionnaire and instructs users to read the terms and guide. Verify the actual plot versions, spatial precision and event evidence before matching. |
| Forestry Agency national survey | The programme describes 0.1 ha plots and a five-year survey cycle. The results page routes users to a data-download application for detailed phase data. Verify permitted spatial precision, repeat plot identity, methods and event support on the obtained assets. |
| Himi and Midori | The Forestry Agency's study describes repeat aerial LiDAR in FY2018 and FY2024. Its Midori description mentions university forest management histories. Confirm paired file access, compatible footprints, biomass conversion and separately documented executions. Treat any qualifying data as a secondary-district benchmark. |

[Shizuoka University catalogue](https://wwp.shizuoka.ac.jp/agr-fc-forecol/?page_id=145) · [Monitoring Sites 1000 guide, pp. 2–4](https://www.biodic.go.jp/moni1000/data_file/TreeDataPackage.pdf) · [Tree census download route](https://www.biodic.go.jp/moni1000/findings/data/index_file.html) · [Forestry Agency programme](https://www.rinya.maff.go.jp/j/keikaku/tayouseichousa/) · [National survey data access](https://www.rinya.maff.go.jp/j/keikaku/tayouseichousa/chousakekka.html) · [Himi and Midori study, pp. 2 and 7](https://www.rinya.maff.go.jp/j/keikaku/smartforest/attach/pdf/smart_forestry-86.pdf#page=7)

The checked catalogues establish where to request or inspect existing observations. Real Tenryu benchmark scoring and supervised M1 training still require reviewed, independent observations and a frozen study protocol.
