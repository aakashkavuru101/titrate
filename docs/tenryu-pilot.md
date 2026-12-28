# Tenryu stand pilot and reference screening

[日本語](tenryu-pilot.ja.md)

## Engineering pilot

The 2024-03-31 and 2025-03-31 dates are planning snapshot dates. The selector compares the
exact composite key across both releases, excludes multi-component keys and changed polygons,
and requires matching sugi or hinoki records with usable positive values in both snapshots.
It limits the pilot to the codebook's single-layer plantation class. From the eligible records,
it takes the first sorted sugi key with a non-overlapping hinoki candidate and chooses the
nearest such hinoki. The rule is deterministic and the sample serves to check the software.

| Result | Count |
| --- | ---: |
| Composite register keys appearing in both snapshots | 264,913 |
| Eligible sugi records | 8,734 |
| Eligible hinoki records | 3,033 |
| Selected records | 2 |
| Selected common area | 7,201.11 m² |
| Excluded for missing map linkage | 3,584 |
| Excluded for duplicate composite or multi-component keys | 87,972 |
| Excluded for invalid or changed geometry | 112 |
| Excluded by register attribute checks | 161,478 |

The [aggregate evidence](evidence/tenryu-pilot-2024-2025.json) contains original checksums but
no record identifiers, geometries, or raw volumes. The local candidate file contains the
selected geometries and numeric register values. The artifact is marked `candidate_only`.
Its `volume_basis` is unset until the register values and the wood-density assumptions are
reviewed together. Polygon equality establishes common map support for this restricted pilot.
Parcel splits, merges, and boundary changes remain excluded.

```sh
uv run --no-sync python -m forestcarbon.tenryu_pilot \
  runs/tenryu-audit/sample.CLOQXs --output runs/tenryu-audit/pilot-2024-2025/candidate.json
```

## Paired-reference decision

**Zero eligible pairs established.** A harvest-loss reference needs compatible independent
measurements before and after an executed harvest, common spatial support, dates and
uncertainty, documented biomass methods, and suitable reuse rights. None of the reviewed
leads establishes all of those for the selected Tenryu sample.

| Lead | Evidence found | What is still needed |
| --- | --- | --- |
| Shizuoka forest resource analysis and VIRTUAL SHIZUOKA | The prefecture describes resource analysis derived from FY2019–21 airborne observations. The catalogue and academic library record describe forest-resource polygons and an analysis footprint. | Asset-specific dates, use notices, spatial overlap across independent acquisitions, comparable biomass methods, and harvest linkage. [Prefecture catalogue](https://opendata.pref.shizuoka.jp/dataset/12839.html) · [Tenryu dataset record](https://ndlsearch.ndl.go.jp/books/R100000136-I1690870761388677504) |
| Shizuoka University Tenryu | The university lists a 2015 tree inventory and weather files. | Another comparable biomass epoch, footprint correspondence, event evidence, and asset reuse terms. [Tenryu downloads](https://wwp.shizuoka.ac.jp/agr-fc-forecol/?page_id=145) |
| National forest ecosystem survey | The Forestry Agency describes a five-year survey cycle on plots of 0.1 ha and links detailed data for periods 1–5. | Permitted files, compatible locations, matched repeat records, verified harvest history, and reuse review. [Forestry Agency programme](https://www.rinya.maff.go.jp/j/keikaku/tayouseichousa/) |
| Monitoring Sites 1000 | The 2023 guide describes 61 forest plots from 2004–22, including five plantation plots, and gives attribution and use conditions. | Relevant plantation plots with harvest history, usable footprints and dates, compatible biomass derivation, and intended-use review. [Tree census guide, pp. 2–4](https://www.biodic.go.jp/moni1000/data_file/TreeDataPackage.pdf) |
| Himi and Midori repeat LiDAR | The Forestry Agency report identifies 2018 and 2024 acquisitions for both districts and describes scope and source data. | Access and asset-specific rights, matched footprints, comparable biomass and independent event labels. These are candidates for a separate district benchmark. [Forestry Agency study, pp. 7–8](https://www.rinya.maff.go.jp/j/keikaku/smartforest/attach/pdf/smart_forestry-86.pdf#page=8) |

The engineering pilot may be used for reviewing the local data workflow. A real B0 stock
estimate still needs the reviewed volume basis, coefficient applicability, and asset-use
decision. Supervised harvest-loss training and independent accuracy claims remain blocked.
