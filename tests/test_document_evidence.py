"""Known-answer extraction tests with an original synthetic Japanese PDF."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from forestcarbon.cli import main
from forestcarbon.pipeline import file_hash

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "documents" / "forestry-layout.pdf"


class DocumentSourceTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "source.json"
        self.output = self.root / "evidence.json"
        self.asset = json.loads(FIXTURE.with_name("forestry-layout-source.json").read_bytes())

    def extract(self, *options, path=FIXTURE):
        self.source.write_text(json.dumps(self.asset))
        return main(
            [
                "document-evidence",
                str(path),
                "--source",
                str(self.source),
                "--output",
                str(self.output),
                *options,
            ]
        )

    def test_unauthorized_source_does_not_create_evidence(self):
        self.asset["rights"] = "unverified"
        self.assertEqual(self.extract(), 2)
        self.asset["rights"] = "synthetic"
        self.asset["allowed_uses"] = ["baseline"]
        self.assertEqual(self.extract(), 2)
        self.assertFalse(self.output.exists())

    def test_checksum_mismatch_does_not_create_evidence(self):
        self.asset["sha256"] = "0" * 64
        self.assertEqual(self.extract(), 2)
        self.assertFalse(self.output.exists())

    @unittest.skipUnless(find_spec("pdfplumber"), "documents extra is absent")
    def test_preserves_raw_text_coordinates_and_normalized_preview(self):
        self.assertEqual(self.extract("--vertical-page", "2"), 0)
        report = json.loads(self.output.read_bytes())
        self.assertEqual(report["source"]["sha256"], self.asset["sha256"])
        self.assertEqual(report["review_status"], "unreviewed")
        self.assertEqual(report["method"]["name"], "pdfplumber")
        self.assertEqual(report["page_count"], 4)
        first, second, third, fourth = report["pages"]
        self.assertEqual(first["status"], "native_text")
        self.assertEqual(
            [(span["text"], span["normalized_text"]) for span in first["spans"]],
            [("令和６年", "令和6年"), ("１２．５", "12.5"), ("ｔＣ", "tC")],
        )
        boxes = [span["bbox"] for span in first["spans"]]
        self.assertTrue(all(0 <= l < r <= 300 and 0 <= t < b <= 300 for l, t, r, b in boxes))
        self.assertTrue(boxes[0][2] < boxes[1][0] < boxes[2][0])
        self.assertEqual(second["reading_order"], "vertical")
        self.assertEqual([span["text"] for span in second["spans"]], ["観測"])
        self.assertEqual(third["status"], "ocr_candidate")
        self.assertEqual(third["spans"], [])
        self.assertEqual(fourth["status"], "no_embedded_text")
        original = self.output.read_bytes()
        self.assertEqual(self.extract("--vertical-page", "2"), 0)
        self.assertEqual(self.output.read_bytes(), original)

    @unittest.skipUnless(find_spec("pdfplumber"), "documents extra is absent")
    def test_selects_pages_and_rejects_outside_page_range(self):
        self.assertEqual(self.extract("--page", "7"), 2)
        self.assertEqual(self.extract("--page", "1", "--vertical-page", "2"), 2)
        self.assertFalse(self.output.exists())
        self.assertEqual(self.extract("--page", "2", "--vertical-page", "2"), 0)
        report = json.loads(self.output.read_bytes())
        self.assertEqual([row["page"] for row in report["pages"]], [2])

    @unittest.skipUnless(find_spec("pdfplumber"), "documents extra is absent")
    def test_invalid_pdf_is_rejected_without_an_artifact(self):
        path = self.root / self.asset["filename"]
        path.write_bytes(b"%PDF invalid")
        self.asset["sha256"] = file_hash(path)
        self.assertEqual(self.extract(path=path), 2)
        self.assertFalse(self.output.exists())
