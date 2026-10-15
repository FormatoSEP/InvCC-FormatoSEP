"""Regression checks for PDF numbering, captions, index references and spacing."""

import unittest
from pathlib import Path

from document_structure_verifier import (
    caption_details, detect_conditional_content, document_before_appendices,
)
from extractor import decode_label_prefix
from index_verifier import index_entries, logical_page_label, verify_indexes
from line_spacing_verifier import verify_document_spacing
from models import Document, Page, PageLabel, TextBlock, TextLine
from page_numbering_verifier import verify_main_position
from rules_reader import load_rules
from structure_detector import find_page_label_candidates


def make_page(number: int, texts: list[str], gap: float = 18, font: str = "Times-Roman") -> Page:
    """Build a page with comparable prose lines and selectable typography."""

    lines = [TextLine(text, (100, 100 + i * gap, 500, 112 + i * gap),
                      12, 109 + i * gap, (font,)) for i, text in enumerate(texts)]
    return Page(number, 612, 792, [TextBlock("\n".join(texts), (100, 100, 500, 750), lines)])


class VerificationRegressions(unittest.TestCase):
    """Distinguish actual formatting failures from extraction artifacts."""

    def setUp(self) -> None:
        """Load the selected profile without changing its inherited defaults."""

        self.rules = load_rules(Path(__file__).resolve().parents[2] / "sep-guide.yaml")

    def test_distance_precision(self) -> None:
        """Sub-micrometer conversion differences pass; a real shortfall fails."""

        points = 72 / 2.54
        page = make_page(1, [])
        for distance, expected in ((2.499987, 0), (2.48, 1)):
            line = TextLine("1", (500, 3 * points, 612 - distance * points, 3 * points + 12))
            findings = []
            verify_main_position(page, line, self.rules["page_numbering"]["main_content"], findings)
            self.assertEqual(len(findings), expected)

    def test_unicode_and_constant_page_labels(self) -> None:
        """UTF-16 constant labels remain valid Roman numbering evidence."""

        self.assertEqual(decode_label_prefix("<FEFF0076006900690069>"), "viii")
        self.assertEqual(decode_label_prefix("not hex"), "not hex")
        doc = Document([make_page(1, []), make_page(2, [])],
                       page_labels=[PageLabel(1, "D", 1, ""), PageLabel(2, "", 1, "ii")])
        self.assertEqual(logical_page_label(doc, 1, self.rules["document_structure"]), "i")
        self.assertEqual(logical_page_label(doc, 2, self.rules["document_structure"]), "ii")
        doc.page_labels.append(PageLabel(3, "D", 1, ""))
        self.assertEqual(find_page_label_candidates(doc), [3])

    def test_caption_ids_and_continuations(self) -> None:
        """Composite caption IDs survive parsing; prose and continuations do not."""

        self.assertEqual(caption_details("Cuadro C.12: Syntax"), ("Cuadro", "C.12", "Syntax"))
        self.assertIsNone(caption_details("Tabla C.1 (continuación)"))
        self.assertIsNone(caption_details("Cuadro 4.2 presenta los resultados"))

    def test_continuation_does_not_require_another_list(self) -> None:
        """A table continuation is not evidence of a separate collection."""

        section = {"id": "list_of_tables", "required": "when_present",
                   "evidence": {"line_patterns": [r"^tabla\s+[A-Z0-9]+"]}}
        for text, expected in (("Tabla C.1 (continuación)", False), ("Tabla 2.1: Results", True)):
            result = detect_conditional_content(Document([make_page(1, [text])]), [section], 1)
            self.assertEqual(result["list_of_tables"], expected)

    def test_index_rows_without_space_before_label(self) -> None:
        """Dot leaders may touch a Roman label without joining adjacent entries."""

        doc = Document([make_page(1, ["Índice general", "Índice de cuadros......viii", "Índice de figuras .... ix"])])
        self.assertEqual(index_entries(doc, 1, 1, ["^índice general$"]),
                         [("Índice de cuadros", "viii"), ("Índice de figuras", "ix")])

    def test_composite_list_reference_and_wrong_page(self) -> None:
        """List checks match an exact caption ID and still detect a wrong page."""

        section = {"id": "list_of_tables", "patterns": ["^lista de tablas$"],
                   "page_references": True, "evidence": {"line_patterns": [r"^Cuadro\s+"]}}
        structure = {"title_page": {"physical_page": 1}, "presentation_sections": [section], "final_sections": []}
        doc = Document([make_page(1, ["4.12. Results .... 1"]), make_page(2, ["Cuadro 4.12: Results"])],
                       page_labels=[PageLabel(2, "D", 1, "")])
        self.assertFalse(verify_indexes(doc, {"list_of_tables": [(1, 1)]}, structure).violations)
        doc.pages[0] = make_page(1, ["4.12. Results .... 2"])
        self.assertTrue(verify_indexes(doc, {"list_of_tables": [(1, 1)]}, structure).violations)

    def test_visible_preliminary_title_without_bookmark(self) -> None:
        """A missing bookmark does not make visible titles inconclusive."""

        toc = {"id": "table_of_contents", "patterns": ["^índice$"], "page_references": {}}
        toc["page_references"] = {"include_title_page": False}
        dedication = {"id": "dedication", "patterns": ["^dedicatoria$"]}
        structure = {"title_page": {"physical_page": 1}, "presentation_sections": [toc, dedication], "final_sections": []}
        doc = Document([make_page(1, []), make_page(2, ["Dedicatoria .... iii"]), make_page(3, ["Dedicatoria"])],
                       page_labels=[PageLabel(3, "", 1, "iii")])
        result = verify_indexes(doc, {"table_of_contents": [(2, 2)], "dedication": [(3, 3)]}, structure)
        self.assertEqual(result.decision, "PASS")

    def test_appendix_content_is_excluded(self) -> None:
        """Appendix cover pages and their contents are outside format checks."""

        doc = Document([make_page(1, ["Body"]), make_page(2, ["Apéndice A"]), make_page(3, ["Article"])])
        result = document_before_appendices(doc, self.rules["document_structure"])
        self.assertEqual([page.number for page in result.pages], [1])

    def test_single_spacing_and_code_exceptions(self) -> None:
        """Natural single leading passes in abstracts only; code is excluded."""

        text = ["This is a sufficiently long prose line for reliable baseline measurement."] * 12
        rule = self.rules["line_spacing"]
        doc = Document([make_page(1, text, gap=14.5)])
        self.assertFalse(verify_document_spacing(doc, {"spanish_abstract": [(1, 1)]}, rule).violations)
        self.assertTrue(verify_document_spacing(doc, {}, rule).violations)
        doc = Document([make_page(1, text), make_page(2, text, gap=27, font="SourceCodePro-Regular")])
        self.assertFalse(verify_document_spacing(doc, {}, rule).violations)
        doc.pages[1] = make_page(2, text, gap=27)
        self.assertTrue(verify_document_spacing(doc, {}, rule).violations)


if __name__ == "__main__":
    unittest.main()
