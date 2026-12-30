# Tenryu sample audit

[日本語](tenryu-sample-audit.ja.md)

## Verified catalogue metadata

| Snapshot | Published assets for Tenryu | Portal last modified |
| --- | --- | --- |
| 2024-03-31 | Register CSV, 47 MB as listed. Separate codebook DOCX and planning-map ZIP, 32.8 MB. | Register 2025-03-10. Map 2024-12-26. |
| 2025-03-31 | Register XLSX, 58.7 MB. Separate codebook DOCX and planning-map ZIP, 30.2 MB. | Both portal entries 2025-08-19. |

These are planning snapshots. The dates identify the snapshots and catalogue entries. They do
not establish when every stand was measured or what changed on the ground. The map listings
state Japan Plane Rectangular Zone VIII. The original projection metadata still need review.
The 2025 register page links a codebook named for Reiwa 6. Compare the two codebook checksums
and check their version coverage before applying their definitions to both releases.
[2024 register](https://opendata.pref.shizuoka.jp/dataset/11738.html) ·
[2024 plan](https://opendata.pref.shizuoka.jp/dataset/11739.html) ·
[2025 register](https://opendata.pref.shizuoka.jp/dataset/12530.html) ·
[2025 plan](https://opendata.pref.shizuoka.jp/dataset/12528.html)

The listed assets carry a CC BY label. Section 4 of the prefecture’s terms identifies CC BY 4.0
as the default subject to notices and calls for attribution, including an indication of adaptations.
Record the title, credited publisher, license, source URL, and modifications. Check asset notices
and third-party material after acquisition. The sample staging script records observed checksums
for inspection. It does not add the bytes to an approved model-input manifest or establish an
open training set. [Shizuoka terms, §4](https://opendata.pref.shizuoka.jp/privacy.html) ·
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

## Stage and inspect the originals

Run from the checkout in a terminal with access to the Shizuoka catalogue.

```sh
stage=$(sh scripts/stage-tenryu-sample.sh)
(cd "$stage" && shasum -a 256 -c SHA256SUMS)
unzip -l "$stage/plan-2024.zip"
unzip -l "$stage/plan-2025.zip"
```

Inspect the codebooks and actual headings first. Record the encoding, worksheet, header row,
candidate key columns, and columns for species, age, area and volume before running the audit.
Use `titrate audit-register --help` for options. For example, after replacing the environment
variables with values checked against the assets:

```sh
titrate audit-register "$stage/register-2024.csv" --encoding "$encoding_2024" --key "$key_2024"
titrate audit-register "$stage/register-2025.xlsx" --sheet "$sheet_2025" \
  --header-row "$header_2025" --key "$key_2025"
```

The workbook audit keeps numeric keys distinct from text keys, omits identifiers from reports,
and counts rows with formulas or Excel errors in selected columns separately. Add repeated
`--key` options for composite identities and `--field` for selected blank-field counts.
Record aggregate counts and file identities in the phase evidence. Keep raw inputs under the
ignored `runs/` path. Resolve units, row grain, cross-year identities, and common-area support
before preparing normalized snapshots.

## Candidate coefficient check

[Table 3 candidate values](../configs/factors/moe-table3-candidate.json) transcribe the MOE
manual’s wood density, biomass expansion and carbon fraction for sugi and hinoki. The source
uses classes of up to 20 years and over 20 years. The candidate leaves the upper bound open.
For a hypothetical 100 m³ of compatible stem volume, the corresponding above-ground results
are 24.8217 and 19.4463 tC for sugi, and 32.4105 and 25.9284 tC for hinoki. The worksheet
uses an additional root-to-shoot term for its broader pool. Titrate’s above-ground calculation
uses only stem volume × density × above-ground expansion × carbon fraction. A change of age
class can change an estimate even with unchanged stem volume. This is a coefficient effect.
The candidate still requires review of volume compatibility, scientific applicability,
and source terms before real use. [MOE manual, Table 3, p. 16](https://policies.env.go.jp/earth/ghg-santeikohyo/files/manual/99_appendix_forest_carbon_changes.pdf#page=16)

## Results on the supplied originals

All six input hashes matched the staged manifest. Both codebooks have the same SHA-256.
The bundled attribute definitions identify `KEY1` as the register linkage code. Both
shapefiles resolve to JGD2011 / Japan Plane Rectangular CS VIII (`EPSG:6676`). The codebook
maps `01` to sugi and `02` to hinoki. The 2024 register decodes as CP932. The 2025 workbook
uses `Sheet1` with the header on row 1. The files stay local. The checked-in report contains
aggregate counts and checksums only.

| Check | 2024 | 2025 |
| --- | ---: | ---: |
| Register rows | 267,267 | 265,091 |
| Distinct register `KEY1` values | 221,733 | 219,781 |
| Repeated register `KEY1` groups | 43,827 | 43,634 |
| Map features | 263,641 | 261,490 |
| Unusable map geometries | 157 | 158 |
| Register-only `KEY1` groups | 3,169 | 3,148 |
| Many-to-many `KEY1` groups | 43,386 | 43,197 |
| One-to-one `KEY1` joins with usable polygons | 175,106 | 173,364 |
| One-to-one joins using `KEY1` and both record-number fields | 263,631 | 261,452 |
| Composite identifiers still duplicated on both sides | 5 | 19 |

Using the register’s two `整理番号` fields and the corresponding map fields `整理番号_`
and `整理番号1` resolves most of the repeated linkage codes within each year. The duplicate
composite groups require review. Unique record joins can still reference overlapping polygons.
The composite counts above do not screen geometry or establish cross-year identity.

**173,283** `KEY1` values meet the one-to-one and usable-geometry checks in both releases.
**172,123** of those have topologically equal polygons and **1,160** have different geometry.
This gives the baseline a candidate set for checking common area. The audit did not establish
cross-year inventory identity, parcel boundaries, stock change, or harvest execution.
Versions of a planning polygon can change independently of living biomass.

The older prefectural attribute definition gives hectares for register area and cubic metres
for register volume summed across the rows of a subcompartment. Later checks found that the map's volume
field [holds per-hectare values](specs/harvest-estimate.md#map-volumes-are-not-totals).
The current packages still require confirmation that the `材積` definition and its volume basis
are compatible with the candidate wood-density factors, especially for components linked to
multiple or overlapping polygons. This audit produced no carbon estimate. The [B0 guide](tenryu-b0.md)
covers the later provisional scenario.
[Prefectural 2021 map attribute definition](https://opendata.pref.shizuoka.jp/dataset/8836/resource/63999/%E6%A3%AE%E6%9E%97%E8%A8%88%E7%94%BB%E5%9B%B320210331_%E5%B1%9E%E6%80%A7%E5%AE%9A%E7%BE%A9%E6%9B%B8.pdf#page=1)

Reproduce the [aggregate report](evidence/tenryu-2024-2025-audit.json) after installing the
project dependencies.

```sh
uv run --no-sync python scripts/audit-tenryu-sample.py "$stage"
```
