"""Logical labels and reference reconstruction for contents and illustration lists."""

import unittest

from index_verifier import index_entries, logical_page_label, verify_indexes
from models import Document, Page, PageLabel
from fixtures import block, line, numbered_page, rules, thesis_document


class IndexTests(unittest.TestCase):
    """Compare index entries to actual logical numbering, not physical page indices."""

    def test_title_page_has_hidden_roman_one(self) -> None:
        """A title without visible numbering still counts as logical page i in contents."""

        self.assertEqual(logical_page_label(thesis_document(), 1, rules()["document_structure"]), "i")

    def test_pdf_labels_preserve_roman_arabic_case_and_prefixes(self) -> None:
        """Logical references honor style ranges and prefixes in PDF metadata."""

        document = thesis_document()
        for label, page, expected in ((PageLabel(2, "r", 2, ""), 3, "iii"),
                                       (PageLabel(2, "R", 2, ""), 3, "III"),
                                       (PageLabel(6, "D", 1, "A-"), 8, "A-3"),
                                       (PageLabel(2, "", 1, "especial"), 3, "especial")):
            with self.subTest(label=label):
                document.page_labels = [label]
                self.assertEqual(logical_page_label(document, page, rules()["document_structure"]), expected)

    def test_visible_number_is_used_when_labels_are_absent(self) -> None:
        """A unique printed Roman number is a fallback for unavailable label metadata."""

        document = Document([numbered_page(1, None), numbered_page(2, "ii")])
        self.assertEqual(logical_page_label(document, 2, rules()["document_structure"]), "ii")

    def test_missing_logical_label_is_unknown_not_physical_number(self) -> None:
        """Lack of numbering evidence does not cause a guessed physical-page reference."""

        self.assertIsNone(logical_page_label(Document([numbered_page(1, None), numbered_page(2, None)]), 2, rules()["document_structure"]))

    def test_wrapped_titles_and_dotted_leaders_are_reconstructed(self) -> None:
        """Index headings and the running Roman page number are not entries."""

        lines = [line("Índice", y=100), line("Un título largo", y=140), line("que continúa ....... 12", y=160),
                 line("Resumen ....... v", y=180), line("iv", x=300, y=710, right=312)]
        document = Document([Page(1, 612, 792, [block(*lines)])])
        self.assertEqual(index_entries(document, 1, 1, ["^índice$"]),
                         [("Un título largo que continúa", "12"), ("Resumen", "v")])

    def test_index_title_and_page_can_be_separate_coordinate_fragments(self) -> None:
        """Text pieces sharing a baseline form one entry in left-to-right order."""

        document = Document([Page(1, 612, 792, [block(line("12", x=500, y=140, right=512),
                                                        line("Introducción", x=100, y=140, right=250))])])
        self.assertEqual(index_entries(document, 1, 1, []), [("Introducción", "12")])

    def test_contents_reference_checks_only_run_when_enabled(self) -> None:
        """The regulation profile does not implicitly inherit the guide's index checks."""

        document = thesis_document()
        ranges = {"table_of_contents": [(4, 4)]}
        self.assertTrue(verify_indexes(document, ranges, rules()["document_structure"]).passed)
        result = verify_indexes(document, ranges, rules("sep-guide")["document_structure"])
        self.assertTrue(result.violations)
        self.assertTrue(any("portada" in v.message for v in result.violations))

    def test_list_reference_uses_caption_identifier_and_logical_page(self) -> None:
        """Composite figure IDs such as 1.2 refer to the logical body page."""

        document = thesis_document()
        document.pages[1].text_blocks = [block(line("Lista de Figuras"), line("1.2 Diagrama ....... 1", y=140))]
        document.pages[5].text_blocks.append(block(line("Figura 1.2: Diagrama", y=500)))
        ranges = {"list_of_figures": [(2, 2)]}
        self.assertTrue(verify_indexes(document, ranges, rules("sep-guide")["document_structure"]).passed)
        document.pages[1].text_blocks = [block(line("Lista de Figuras"), line("1.2 Diagrama ....... 6", y=140))]
        result = verify_indexes(document, ranges, rules("sep-guide")["document_structure"])
        self.assertEqual(len(result.violations), 1)
        self.assertIn("página 1", result.violations[0].message)

    def test_appendix_captions_do_not_require_list_references(self) -> None:
        """Appendix illustration formatting stays outside the normal figure list checks."""

        document = thesis_document(appendix=True)
        document.pages[1].text_blocks = [block(line("Lista de Figuras"))]
        document.pages[-1].text_blocks.append(block(line("Figura A.1: Complemento", y=150)))
        result = verify_indexes(document, {"list_of_figures": [(2, 2)]}, rules("sep-guide")["document_structure"])
        self.assertTrue(result.passed)
