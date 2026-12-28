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

**Remaining evidence.** This session could reach the catalogue pages through the web tool,
but its downloader could not resolve the Shizuoka host. No original hashes, register counts,
geometry joins, or real coefficient approvals have been established.
