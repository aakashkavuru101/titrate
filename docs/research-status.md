# Source audit and validation status

[日本語](research-status.ja.md)

The [Tenryu B0 guide](tenryu-b0.md) describes the reproducible provisional pilot and reviewed-input workflow.

The [candidate ledger](../configs/source-candidates.yml) records discovery leads. It grants no
permission to use the assets. The Shizuoka portal lists the 2024 Tenryu CSV and its detailed
codebook, both with a CC BY label. It describes the register and planning polygons as indirectly
compiled planning information. The planning-map page gives Japan Plane Rectangular CS Zone VIII.
Confirm the actual datum, row grain, volume basis and area rules from the downloads before
constructing normalized snapshots. The source-file audit has not been rerun in this workspace.
[2024 register](https://opendata.pref.shizuoka.jp/dataset/11738.html) ·
[2024 planning map](https://opendata.pref.shizuoka.jp/dataset/11739.html)

Shizuoka’s resource portal describes analysis derived from point-cloud measurements acquired
in FY2019–21 and links a Tenryu collection. The Forestry Agency report describes repeat LiDAR
acquisitions in Himi and Midori. Monitoring Sites 1000 provides a tree-census data guide.
Actual footprints, dates, independence, documented harvest, and permissions still need file-level
review before any source can qualify for the independent change benchmark.
[Shizuoka resource analysis](https://opendata.pref.shizuoka.jp/dataset/12839.html) ·
[Forestry Agency study](https://www.rinya.maff.go.jp/j/keikaku/smartforest/attach/pdf/smart_forestry-86.pdf#page=8) ·
[Tree census guide](https://www.biodic.go.jp/moni1000/data_file/TreeDataPackage.pdf)

| Gate | Current evidence | Required next evidence |
| --- | --- | --- |
| Repository and environment | Local source, bilingual specs, CI workflow, synthetic tests, macOS ARM dependency pins. | Authenticated GitHub publication and phase PR. Run CI on Linux and verify plugins. |
| Real B0 sample | Verified portal metadata, candidate URLs, normalized-input contract and aggregate register audit tool. | Approved original bytes, hashes, mapping to normalized records, join audit, and peer-reviewed coefficient table. |
| Optical and comparator work | Product documentation, candidate sources, and synthetic tests for aligned NBR screening. | Pinned imagery and quality masks, comparable dates and support, B1/B2 runs. |
| Harvest-loss benchmark | Evaluation harness including a synthetic report. No qualified real pairs in the workspace. | Eligible independent pairs, frozen splits and thresholds, complete lineage review and matching prediction artifacts. |
| Model and release | Package intended for experimental local use. | CPU training only after the reference gate, independent evaluation, practitioner workflow, and reviewed release rights. |

The current implementation uses Setuptools because the offline cache contains its build backend.
The fixture completes on cached macOS ARM dependencies. A cross-platform uv lock, real QGIS
inspection, and installation on the release platforms remain to be verified.
