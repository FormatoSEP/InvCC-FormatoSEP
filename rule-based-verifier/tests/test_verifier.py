"""Rule selection and cross-rule regressions in the document verification flow."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from document_structure_verifier import verify_thesis_structure
from models import Document, Page
from verifier import verify_document
from fixtures import block, line, prose_page, rules, thesis_document


class VerifierTests(unittest.TestCase):
    """Available capabilities only run when the selected rules enable them."""

    def test_no_rules_do_not_run_available_checks(self) -> None:
        """A capability's existence must not implicitly enable its requirement."""

        self.assertTrue(verify_document(Document([Page(1, 300, 400, [])]), {}).passed)

    def test_explicit_null_rules_are_disabled(self) -> None:
        """A null override disables inherited checks without producing an uncertainty."""

        selected = {key: None for key in ("margin", "page_size", "line_spacing", "typography", "page_numbering", "document_structure")}
        self.assertTrue(verify_document(Document([]), selected).passed)

    def test_only_selected_rule_is_run(self) -> None:
        """Page-size verification can run alone without adding thesis-structure failures."""

        result = verify_document(Document([Page(1, 300, 400, [])]), {"page_size": rules()["page_size"]})
        self.assertEqual([v.rule for v in result.violations], ["page_size"])
        self.assertEqual(result.uncertainties, [])

    def test_typography_is_not_enabled_by_unselected_guide_capability(self) -> None:
        """Only the guide-configured typography property enables its consistency check."""

        document = Document([prose_page(1), prose_page(2, font="Helvetica")])
        regulation = rules()
        self.assertTrue(verify_document(document, {"typography": regulation.get("typography")}).passed)
        self.assertTrue(verify_document(document, {"typography": rules("sep-guide")["typography"]}).violations)

    def test_numbering_and_body_spacing_without_structure_are_inconclusive(self) -> None:
        """Missing prerequisites are uncertainties, not skipped successful checks."""

        selected = {key: rules()[key] for key in ("page_numbering", "line_spacing")}
        result = verify_document(Document([prose_page()]), selected)
        self.assertEqual(result.violations, [])
        self.assertEqual(len(result.uncertainties), 2)

    def test_incomplete_cover_does_not_block_numbering(self) -> None:
        """Regression for thesis 43: a missing legend does not erase cover identification."""

        document = thesis_document(complete_cover=False)
        selected = {key: rules("sep-guide")[key] for key in ("document_structure", "page_numbering")}
        result = verify_document(document, selected)
        self.assertEqual(result.uncertainties, [])
        self.assertTrue(any(v.page_number == 1 and "optar al grado y título" in v.message for v in result.violations))
        self.assertFalse(any(v.rule == "page_numbering" for v in result.violations))

    def test_cover_content_failure_does_not_hide_visible_title_number(self) -> None:
        """The cover can fail both its text and its hidden-number requirement."""

        document = thesis_document(complete_cover=False)
        document.pages[0].text_blocks.append(block(line("i", x=300, y=710, right=312)))
        selected = {key: rules("sep-guide")[key] for key in ("document_structure", "page_numbering")}
        result = verify_document(document, selected)
        self.assertIn("numbering.title.visible", [v.violation_id for v in result.violations])

    def test_structure_message_wording_does_not_control_numbering(self) -> None:
        """Changing a diagnostic's wording must not change which checks execute."""

        selected = {key: rules("sep-guide")[key] for key in ("document_structure", "page_numbering")}
        document = thesis_document(complete_cover=False)
        original = verify_document(document, selected)

        def replace_messages(*args, **kwargs):
            """Keep structure facts intact while changing their human descriptions."""

            result = verify_thesis_structure(*args, **kwargs)
            for finding in result.violations:
                finding.message = "Descripción completamente diferente."
            return result

        with patch("verifier.verify_thesis_structure", side_effect=replace_messages):
            changed = verify_document(document, selected)
        self.assertEqual([(v.rule, v.page_number, v.violation_id) for v in original.violations],
                         [(v.rule, v.page_number, v.violation_id) for v in changed.violations])
        self.assertEqual(original.uncertainties, changed.uncertainties)

    def test_appendix_size_is_not_verified(self) -> None:
        """An appendix's intentionally different sheet format is outside normal checks."""

        document = thesis_document(appendix=True)
        selected = {key: rules()[key] for key in ("document_structure", "page_size")}
        self.assertTrue(verify_document(document, selected).passed)

    def test_bibliography_after_misplaced_appendix_is_still_checked(self) -> None:
        """Regression: a final-section order error cannot hide later page-size failures."""

        document = thesis_document(appendix=True)
        document.pages[8].text_blocks, document.pages[9].text_blocks = document.pages[9].text_blocks, document.pages[8].text_blocks
        for entry in document.outline:
            if entry.title == "Anexos": entry.page_number = 9
            elif entry.title == "Bibliografía": entry.page_number = 10
        selected = {key: rules()[key] for key in ("document_structure", "page_size")}
        result = verify_document(document, selected)
        self.assertIn((10, "page_size.not_letter"), [(v.page_number, v.violation_id) for v in result.violations])

    def test_misordered_body_spacing_starts_before_introduction(self) -> None:
        """A misplaced Introduction does not exempt preceding body paragraphs."""

        document = thesis_document()
        # Isolate bookmark-based ordering; conflicting label evidence is tested separately.
        document.page_labels = []
        document.pages[5].text_blocks[0], document.pages[6].text_blocks[0] = document.pages[6].text_blocks[0], document.pages[5].text_blocks[0]
        document.pages[5].text_blocks[2:] = prose_page(6, factor=1.0, top=200).text_blocks
        for entry in document.outline:
            if entry.title == "Introducción": entry.page_number = 7
            elif entry.title == "Desarrollo": entry.page_number = 6
        selected = {key: rules()[key] for key in ("document_structure", "line_spacing")}
        result = verify_document(document, selected)
        self.assertIn((6, "line_spacing.too_small"), [(v.page_number, v.violation_id) for v in result.violations])

    def test_unknown_body_does_not_block_independent_size_check(self) -> None:
        """An unavailable structural boundary is not grounds to skip all other rules."""

        document = Document([Page(1, 300, 400, [])])
        selected = {key: rules()[key] for key in ("document_structure", "page_size", "page_numbering", "line_spacing")}
        result = verify_document(document, selected)
        self.assertIn("page_size.not_letter", [v.violation_id for v in result.violations])
        self.assertTrue(result.uncertainties)

    def test_same_document_and_rules_produce_same_output_without_mutation(self) -> None:
        """Repeated verification is deterministic and does not rewrite the inputs."""

        document = thesis_document()
        selected = {key: rules()[key] for key in ("document_structure", "page_numbering", "line_spacing")}
        before = deepcopy((document, selected))
        self.assertEqual(verify_document(document, selected), verify_document(document, selected))
        self.assertEqual((document, selected), before)
