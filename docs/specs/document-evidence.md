# M3 P1 · Native PDF evidence pilot

[日本語](document-evidence.ja.md)

This phase implements the file inventory and native PDF baseline of product specification P2-01 and §18. The goal is reviewable source text for forestry documents where native tabular data does not cover the evidence need.

| Batch | Tasks |
| --- | --- |
| 1. File inventory and scope | 1. Identify evidence already available in native data and gaps where PDF review adds value. 2. Verify the optional parser and define the review-only source authorization and evidence format. |
| 2. Local evidence extraction | 3. Check the filename, rights and SHA-256 before opening the exact local PDF bytes. 4. Extract native spans with page coordinates and a Japanese normalization preview. 5. Mark pages that need further review when no native text is present. |
| 3. Verification and operation | 6. Verify known-answer Japanese text, a vertical page, image-only and blank pages, and the CLI's input failure cases. 7. Run selected pages of the local project PDFs and document operation in English and Japanese. |

## Acceptance criteria

- AC1: Accept only a local PDF that matches a pinned source record authorized for document review. Reject unauthorized, changed, unreadable and invalid input without publishing evidence.
- AC2: Preserve source metadata, parser version, one-based pages, raw text, NFKC preview and positioned bounding boxes. Support explicit vertical reading order and page selection. Replay identical inputs deterministically with the same dependencies.
- AC3: Flag image-only pages for OCR review, distinguish pages with no extractable native text or images, and label all extracted evidence unreviewed.

## Test evidence

- AC1: `test_document_evidence.DocumentSourceTest.test_unauthorized_source_does_not_create_evidence`
- AC1: `test_document_evidence.DocumentSourceTest.test_checksum_mismatch_does_not_create_evidence`
- AC1: `test_document_evidence.DocumentSourceTest.test_invalid_pdf_is_rejected_without_an_artifact`
- AC2: `test_document_evidence.DocumentSourceTest.test_preserves_raw_text_coordinates_and_normalized_preview`
- AC2: `test_document_evidence.DocumentSourceTest.test_selects_pages_and_rejects_outside_page_range`
- AC3: `test_document_evidence.DocumentSourceTest.test_preserves_raw_text_coordinates_and_normalized_preview`

## Evidence inventory

| Evidence needed | Existing source and role | Remaining gap |
| --- | --- | --- |
| 2024–25 Tenryu register and geometry | Native CSV, XLSX and planning shapefile releases are the inputs used by the engineering pilot. | Keep using native parsers. Confirm stock-volume and coefficient compatibility through forestry review. |
| Coefficients and units | The Environment Ministry forestry carbon reporting manual has a coefficient table in §2.1.5. The B0 guide records the technical review question. | Capture table citations and visually verify the species, age class, unit, and applicability before normalizing any value. |
| Historical harvest execution and paired stocks | The independent-reference qualification phase identified acquisition routes. A public survey description or planning snapshot establishes a lead. | Obtain two compatible observations with an independent execution record. A PDF excerpt does not establish that pair by itself. |

[Tenryu B0 review guide](../tenryu-b0.md) · [Environment Ministry manual, §2.1.5](https://policies.env.go.jp/earth/ghg-santeikohyo/files/manual/99_appendix_forest_carbon_changes.pdf#page=16) · [Independent reference discovery](reference-qualification.md#source-discoveries-and-remaining-evidence)

## Run the pilot

```sh
uv sync --extra documents
uv run --no-sync titrate document-evidence fixtures/documents/forestry-layout.pdf \
  --source fixtures/documents/forestry-layout-source.json \
  --vertical-page 2 --output runs/documents/synthetic.json
uv run --no-sync python -m pytest -q tests/test_document_evidence.py
```

Use a normal version 1 source record with a matching local filename, exact SHA-256, applicable license or review reference, and `document_review` in `allowed_uses`. Set `synthetic` for generated fixtures and review-backed `approved` for permitted documents. Supply a source URL where available. Keep the PDF and extracted text local unless redistribution is permitted.

Select particular one-based pages using repeatable `--page`. Use repeatable `--vertical-page` for explicitly known vertical layouts. Page records use PDF points and coordinate order `[x0, top, x1, bottom]` in pdfplumber's page frame. Use the reported page bounds and rotation when reviewing a highlight. The parser groups positioned text spans. Adjacent table cells and mixed reading directions still need visual verification. The NFKC field is a search and review aid. Era-to-date conversion, unit conversion, and row or cell linking require separate rules and review.

The native PDF path uses Python and the optional MIT-licensed pdfplumber package. Page status `native_text` means text was found. `ocr_candidate` means the parser found image content without native words. `no_embedded_text` means it found neither words nor images. These statuses describe parser output, including the possibility of outlined text or an incomplete embedded text layer. Every result remains `unreviewed`. There is no path from this report to approved coefficient values or reference labels. [pdfplumber README and license](https://github.com/jsvine/pdfplumber)

The original synthetic PDF uses made-up values and contains horizontal Japanese text, one vertical column, a raster drawing, and a blank page. Its text evidence, including Japanese era notation and full-width decimals, has a known answer. OCR and optional model comparisons require a rights-cleared, annotated corpus of relevant forestry documents and held-out layouts. The linked final LayoutLMv3-Japanese card was unavailable during this phase; the pilot requires no model weights or inference framework.
