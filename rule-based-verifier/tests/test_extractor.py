"""Read real temporary PDFs and verify the information exposed by PyMuPDF."""

from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import pymupdf

from extractor import decode_label_prefix, extract_document, extract_text_blocks
from fixtures import write_pdf


class ExtractionTests(unittest.TestCase):
    """Geometry, text, metadata and blank-page detection survive PDF extraction."""

    def setUp(self) -> None:
        """Keep every generated PDF in an automatically cleaned temporary directory."""

        directory = tempfile.TemporaryDirectory(prefix="pdf-extraction-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "input.pdf"

    def test_physical_numbers_dimensions_and_blank_page(self) -> None:
        """Physical pages start at one regardless of any logical numbering metadata."""

        with pymupdf.open() as pdf:
            pdf.new_page(width=612, height=792).insert_text((100, 100), "Cover 2026", fontsize=12)
            pdf.new_page(width=612, height=792)
            pdf.new_page(width=595, height=842).insert_text((100, 100), "Body text", fontsize=12)
            pdf.save(self.path)
        document = extract_document(self.path)
        self.assertEqual([(p.number, p.width, p.height, p.is_blank) for p in document.pages],
                         [(1, 612, 792, False), (2, 612, 792, True), (3, 595, 842, False)])

    def test_text_lines_boxes_fonts_and_baselines_are_extracted(self) -> None:
        """A known text insertion yields positive boxes and the inserted font/baseline."""

        write_pdf(self.path, text="First line\nSecond line")
        document = extract_document(self.path)
        lines = [item for b in document.pages[0].text_blocks for item in b.lines]
        self.assertEqual([item.text for item in lines], ["First line", "Second line"])
        self.assertAlmostEqual(lines[0].font_size, 12)
        self.assertAlmostEqual(lines[0].baseline_y, 100)
        self.assertAlmostEqual(lines[0].bounding_box[0], 100)
        self.assertGreater(lines[0].bounding_box[2], 100)
        self.assertLess(lines[0].bounding_box[1], lines[0].baseline_y)
        self.assertGreater(lines[0].bounding_box[3], lines[0].baseline_y)
        self.assertEqual(lines[0].font_names, ("Helvetica",))

    def test_bookmarks_and_label_ranges_are_physical_one_based(self) -> None:
        """PDF zero-based label ranges are converted without changing printed labels."""

        with pymupdf.open() as pdf:
            for _ in range(3): pdf.new_page()
            pdf.set_toc([[1, "Introducción", 3]])
            pdf.set_page_labels([{"startpage": 0, "style": "r", "firstpagenum": 1},
                                 {"startpage": 2, "style": "D", "firstpagenum": 1, "prefix": "A-"}])
            pdf.save(self.path)
        document = extract_document(self.path)
        self.assertEqual([(e.level, e.title, e.page_number) for e in document.outline], [(1, "Introducción", 3)])
        self.assertEqual([(e.start_page, e.style, e.first_page_number, e.prefix) for e in document.page_labels],
                         [(1, "r", 1, ""), (3, "D", 1, "A-")])
        self.assertEqual([p.logical_label for p in document.pages], ["i", "ii", "A-1"])

    def test_drawing_only_page_is_not_blank(self) -> None:
        """No text does not imply a physically blank page when vector content exists."""

        with pymupdf.open() as pdf:
            pdf.new_page().draw_rect((100, 100, 200, 200))
            pdf.save(self.path)
        page = extract_document(self.path).pages[0]
        self.assertFalse(page.is_blank)
        self.assertEqual(page.text_blocks, [])

    def test_image_only_page_is_not_blank(self) -> None:
        """Raster images count as page content even though no text blocks are extracted."""

        image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 4, 4), False)
        image.clear_with(128)
        with pymupdf.open() as pdf:
            pdf.new_page().insert_image((100, 100, 200, 200), stream=image.tobytes("png"))
            pdf.save(self.path)
        page = extract_document(self.path).pages[0]
        self.assertFalse(page.is_blank)
        self.assertEqual(page.text_blocks, [])

    def test_absent_labels_do_not_become_invented_logical_numbers(self) -> None:
        """A PDF without label metadata retains unknown labels for reporting fallback."""

        write_pdf(self.path)
        document = extract_document(self.path)
        self.assertEqual(document.page_labels, [])
        self.assertIsNone(document.pages[0].logical_label)

    def test_multi_span_metrics_are_weighted_and_empty_spans_ignored(self) -> None:
        """Mixed-size spans produce one text line without dividing by blank text length."""

        raw = {"blocks": [{"type": 1}, {"type": 0, "bbox": (10, 20, 100, 120), "lines": [
            {"bbox": (10, 20, 100, 120), "spans": [
                {"text": "ab", "size": 10, "origin": (10, 100), "font": "FontA"},
                {"text": "cdefgh", "size": 20, "origin": (20, 110), "font": "FontB"},
                {"text": " ", "size": 99, "origin": (0, 999), "font": "Ignored"},
            ]}, {"bbox": (0, 0, 0, 0), "spans": [{"text": " "}]}]}]}
        blocks = extract_text_blocks(SimpleNamespace(get_text=lambda mode: raw))
        self.assertEqual(len(blocks), 1)
        self.assertEqual(len(blocks[0].lines), 1)
        self.assertEqual(blocks[0].text, "abcdefgh")
        self.assertAlmostEqual(blocks[0].lines[0].font_size, 17.5)
        self.assertAlmostEqual(blocks[0].lines[0].baseline_y, 107.5)
        self.assertEqual(blocks[0].lines[0].font_names, ("FontA", "FontB"))

    def test_utf16_labels_are_decoded_and_malformed_prefixes_preserved(self) -> None:
        """Labels such as vi must not leak their hexadecimal encoding into reports."""

        for encoded, decoded in (("<FEFF00760069>", "vi"), ("plain", "plain"),
                                  ("<bad hex>", "<bad hex>"), ("<FF>", "<FF>")):
            with self.subTest(encoded=encoded):
                self.assertEqual(decode_label_prefix(encoded), decoded)

    def test_missing_or_corrupt_pdf_does_not_return_fake_document(self) -> None:
        """The extraction boundary reports errors instead of fabricating empty success."""

        with self.assertRaises(pymupdf.FileNotFoundError):
            extract_document(self.path)
        self.path.write_bytes(b"This is not a PDF")
        with self.assertRaises(pymupdf.FileDataError):
            extract_document(self.path)

    def test_extracted_objects_do_not_require_an_open_pdf(self) -> None:
        """Returned data remains usable after the source file is removed."""

        write_pdf(self.path)
        document = extract_document(self.path)
        self.path.unlink()
        self.assertIn("Texto de prueba", document.pages[0].text_blocks[0].text)
