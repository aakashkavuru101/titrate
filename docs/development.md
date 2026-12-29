# Development lifecycle

[日本語](development.ja.md)

Work in rapid agile iterations. Keep batches small, use the latest evidence to reprioritize tasks, and advance when acceptance criteria are met. Use no fixed dates, sprint lengths, or timeboxes.

| Level | Purpose |
| --- | --- |
| Milestone | An outcome a user or researcher can verify. |
| Phase | A reviewable step toward the milestone, with explicit acceptance criteria and one pull request when complete. |
| Batch | A small group of related tasks inside one phase. |
| Task | A concrete change or research question with a verifiable result. |

Work from a phase branch. After the phase batches meet their acceptance criteria, run applicable tests and Katsuo quality checks, update both languages, and open the phase PR. Include the reproducible evidence, any failed or unavailable checks, and open decisions. Close the phase after review and merge.

Before opening each phase PR, report the batch count, task count, and a short summary of
completed work, verification, and any downstream blockers. Include this summary in the PR.

## First milestone

Deliver an experimental, reproducible Tenryu baseline on a CPU. The working breakdown below follows the specification's first development sprint (p. 22) and reference protocol (p. 17).

| Phase | Batches and tasks | Acceptance evidence |
| --- | --- | --- |
| Repository and offline foundation | Establish the repository workflow. Scaffold the Python CLI and offline synthetic fixture. | Bilingual workflow, runnable CLI help, passing offline checks. |
| Data rights and samples | Audit source terms, codebooks, sample rows, units, dates and carbon factors. | Source versions and reuse conditions, reproducible sample audit, reviewed coefficient provenance. |
| Stand identity and paired references | Build the common-area crosswalk, then qualify existing reference candidates. | Area and join audit, paired-reference eligibility or a documented blocker. |
| Deterministic baseline | Reconcile common stand area, apply documented carbon coefficients, and export a small historical area. | Reproducible run, verified units and area totals, manifest, GIS-readable output, explicit missing-data status. |

The [observability addendum](observability.md) defines when tracing, scientific experiment tracking, and optional agent tools enter this lifecycle.

## Evidence requirements

- Cite the primary source, version or observation date, and the specific table, section, or artifact supporting each factual claim.
- Record input provenance, reuse terms, analysis commands and configurations, results, and limitations. Mark synthetic fixtures and proposed acceptance criteria explicitly.
- Report stock and stock-change performance separately. Harvest-loss accuracy requires independent before-and-after reference data with compatible dates, geometry, and biomass definitions. Record the validation as blocked if suitable references are unavailable.
