# M1 P7 · Source-backed B0 assumption

[日本語](b0-source-assumption.ja.md)

The project owner decided to keep the forestry review open and continue on an assumption checked against sources. This phase tests that assumption, records its gaps, and labels every output that depends on it.

| Batch | Tasks |
| --- | --- |
| 1. Evidence | 1. Test the total and per-hectare readings of `材積` against Shizuoka's yield tables. 2. Check how the ministry method applies its coefficients to register stock. 3. Check the reuse terms of each source. |
| 2. Labelled path | 4. Add a `source_assumption` record that requires evidence and open questions and rejects a reviewer. 5. Carry its status into the estimate and GeoPackage. |
| 3. Pilot and handoff | 6. Run the pilot through fetch, prepare, estimate and export. 7. Record the findings in English and Japanese. |

## Acceptance criteria

- AC1: Distinguish a record total from a per-hectare volume, and publish aggregate counts with pinned sources only.
- AC2: Accept a source assumption only with complete evidence and at least one open question. Reject one that names a reviewer or a review date.
- AC3: Label the estimate, source records and GeoPackage as a source assumption. Keep a pending review blocked.

## Test evidence

- AC1: `test_tenryu_volume_basis.TenryuVolumeBasisTest.test_separates_total_from_per_hectare_volume`
- AC1: `test_tenryu_volume_basis.TenryuVolumeBasisTest.test_reads_volumes_for_pilot_species_only`
- AC1: `test_tenryu_volume_basis.TenryuVolumeBasisTest.test_rejects_a_different_yield_table`
- AC2: `test_tenryu_baseline.TenryuBaselineTest.test_source_assumption_cannot_pass_as_a_review`
- AC3: `test_tenryu_baseline.TenryuBaselineTest.test_source_assumption_runs_and_stays_labelled`
- AC3: `test_tenryu_baseline.TenryuBaselineTest.test_pending_review_blocks_handoff_without_creating_outputs`

## What the sources support

| Question | Finding | Status |
| --- | --- | --- |
| Is `材積` a record total? | Yes. See the volume check below. Shizuoka's 2021 attribute definition also gives register volume in m³, summed over rows. [Definition](https://opendata.pref.shizuoka.jp/dataset/8836/resource/63999/%E6%A3%AE%E6%9E%97%E8%A8%88%E7%94%BB%E5%9B%B320210331_%E5%B1%9E%E6%80%A7%E5%AE%9A%E7%BE%A9%E6%9B%B8.pdf#page=1) | Verified |
| Do the coefficients apply to register volume? | The ministry manual defines stock as stem volume, takes it from the forest register, and multiplies it by these coefficients. The values match Table 6-21 of the 2026 national inventory document. [Manual, pp. 5, 9 and 16](https://policies.env.go.jp/earth/ghg-santeikohyo/files/manual/99_appendix_forest_carbon_changes.pdf#page=9) · [Inventory document, p. 6-15](https://www.env.go.jp/content/000398404.pdf#page=15) | Supported by the official method |
| May the project reuse the sources? | The registers and maps are CC BY 4.0 by default. Ministry content is under Public Data License 1.0, which states compatibility with CC BY 4.0. Both require attribution and a note of changes. [Shizuoka terms, §4](https://opendata.pref.shizuoka.jp/privacy.html) · [Ministry terms](https://www.env.go.jp/mail.html) · [PDL 1.0](https://www.digital.go.jp/resources/open_data/public_data_license_v1.0) | Supported by published terms |
| Does the volume include bark? | No source found states this for Shizuoka's yield tables. | Open |
| Which moisture basis applies? | The manual defines wood density as dry mass per air-dry volume. No source found states the moisture basis of register volume. The manual applies the density to register stock without an adjustment, and Titrate does the same. | Open |

## Volume check

If `材積` is a record total, it equals reported area × yield-table m³/ha for the record's species, age and site class. If it is per hectare, it equals the table value alone. The check covers single-layer sugi and hinoki plantation records, with a tolerance of 1 m³ for rounding. A record can tell the readings apart when they differ by more than 2 m³. [Yield tables](https://www.pref.shizuoka.jp/_res/projects/default_project/_page_/001/058/941/shizuokamaster.pdf) · [Aggregate report](../evidence/tenryu-volume-basis-2024-2025.json)

| Records | 2024 | 2025 |
| --- | ---: | ---: |
| In scope | 169,322 | 169,167 |
| No matching table entry | 253 | 252 |
| Can tell the two readings apart | 168,366 | 168,208 |
| Of those, match the record total | 168,366 | 168,208 |
| Of those, match per hectare | 0 | 0 |

```sh
uv sync --locked --extra documents
uv run --no-sync python scripts/check-tenryu-volume-basis.py "$stage" "$yield_table_pdf"
```

## What this means for the pilot

The register volumes are calculated from area, age and site class. Shizuoka's forestry centre says the same, and notes that real stands do not always match the tables. [Commentary, p. 2](https://www.pref.shizuoka.jp/_res/projects/default_project/_page_/001/057/439/kaisetsu.pdf#page=2)

Both pilot stands keep the same reported area and age by one year. Their **+0.60154 tC** is therefore one year of yield-table growth. It checks the software and the units. It is not evidence of an actual stock change, and register volumes cannot validate a harvest estimate. The engine already excludes planning snapshots from B1, B2 and benchmark scoring.

Reported area and mapped area also differ. The total-volume path keeps the reported total on the mapped polygon.

## Run the pilot

The [assumption record](../../configs/assumptions/tenryu-b0-source-assumption.json) is pinned to the candidate and coefficient hashes. The local pending review is unchanged.

```sh
pilot=runs/tenryu-audit/pilot-2024-2025
handoff="$pilot/b0-source-assumption"
uv run --no-sync python -m forestcarbon.tenryu_baseline prepare \
  --candidate "$pilot/candidate.json" --factors configs/factors/moe-table3-candidate.json \
  --review configs/assumptions/tenryu-b0-source-assumption.json --output "$handoff"
uv run --no-sync titrate fetch "$handoff/run.json" --import-dir "$handoff"
uv run --no-sync titrate prepare "$handoff/run.json"
uv run --no-sync titrate estimate "$handoff/run.json"
uv run --no-sync titrate export "$handoff/run.json" --output "$handoff/estimates.gpkg"
```

The 2026-12-29 run gave 33.78989 → 34.39143 tC over 0.72011 ha, equal to the earlier provisional scenario. Both GeoPackage rows carry `source_assumption`.

## When to replace the assumption

Replace it when a qualified reviewer completes the review, or when a source contradicts it. The first real harvest benchmark still needs observed before and after stocks. [B0 review](../tenryu-b0.md) · [Reference qualification](reference-qualification.md)
