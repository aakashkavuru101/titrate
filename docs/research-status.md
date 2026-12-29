# Source audit and validation status

[日本語](research-status.ja.md)

The [Tenryu B0 guide](tenryu-b0.md) describes the reproducible provisional pilot and reviewed-input workflow.

The [Tenryu pilot and reference screening](tenryu-pilot.md) records the selected sample and remaining gates.

The [audit integration record](specs/audit-integration.md) reports the replay of both on the merged code.

See the [Tenryu sample audit](tenryu-sample-audit.md) for acquisition and source checks.

The [candidate ledger](../configs/source-candidates.yml) records discovery leads. It grants no
permission to use the assets. The Shizuoka portal lists the 2024 Tenryu CSV and its detailed
codebook, both with a CC BY label. It describes the register and planning polygons as indirectly
compiled planning information. The planning-map page gives Japan Plane Rectangular CS Zone VIII.
Confirm the actual datum, row grain, volume basis and area rules from the downloads before
constructing normalized snapshots. The original files have now been checksum-verified and the join audited. Raw and normalized stand-level data remain local.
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
| Repository and environment | Public GitHub repository, Linux CI on each phase PR, a cross-platform `uv.lock`, and macOS ARM dependency pins. | Confirm clean installs on the release platforms and plugin operation. |
| Real B0 sample | Verified original checksums, CRS and join counts. Two-stand pilot selected on unchanged polygons. The [source-backed assumption](specs/b0-source-assumption.md) runs through the full pipeline. The change it reports is modelled growth. | Observed before and after inputs. The forestry review remains open for bark, moisture basis and fit to actual stands. |
| Optical and comparator work | Seasonal composites, B1 and B2 run on synthetic inputs. A [clear-cut screen](specs/clearcut-leads.md) on real Sentinel-2 scenes supports 35 of 69 replanted Tenryu stands as leads. [Older LiDAR heights](specs/lidar-coverage.md) cover 29 of the 35. The [first real B0 and B1 run](specs/harvest-estimate.md) covers 28 of the 35. | Measured stocks to test the B1 scenario, a wider search beyond the preselected leads, and a real B2 run. |
| Harvest-loss benchmark | Evaluation harness including a synthetic report. No qualified real pairs in the workspace. | Eligible independent pairs, a validated [height-to-carbon method](specs/height-to-carbon.md), frozen splits and thresholds, complete lineage review and matching prediction artifacts. |
| Model and release | Package intended for experimental local use. | CPU training only after the reference gate, independent evaluation, practitioner workflow, and reviewed release rights. |

The current implementation uses Setuptools because the offline cache contains its build backend.
The fixture completes on cached macOS ARM dependencies. Real QGIS
inspection and installation on the release platforms remain to be verified.
