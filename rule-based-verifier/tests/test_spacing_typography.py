"""Check measured leading, exceptions, evidence sufficiency and font consistency."""

from copy import deepcopy
import unittest

from line_spacing_verifier import (is_allowed_spacing, page_spacing_groups, spacing_ratio,
                                   verify_document_spacing, verify_line_spacing)
from typography_verifier import font_family, verify_typography
from models import Document, Page
from fixtures import block, line, prose_page, rules


class LineSpacingTests(unittest.TestCase):
    """Use explicitly positioned baselines rather than generated verifier expectations."""

    def test_one_and_a_half_and_double_spacing_pass(self) -> None:
        """Both permitted leading factors are accepted with sufficient prose."""

        for factor in (1.5, 2.0):
            with self.subTest(factor=factor):
                result = verify_line_spacing(Document([prose_page(factor=factor)]), rules()["line_spacing"], 1, 1)
                self.assertTrue(result.passed)

    def test_too_small_and_large_spacing_have_distinct_page_local_ids(self) -> None:
        """A global failure still identifies each affected physical page and error direction."""

        document = Document([prose_page(3, factor=1.0), prose_page(8, factor=2.25), prose_page(10)])
        result = verify_line_spacing(document, rules()["line_spacing"], 1, 20)
        self.assertEqual([(v.page_number, v.violation_id) for v in result.violations],
                         [(3, "line_spacing.too_small"), (8, "line_spacing.too_large")])

    def test_allowed_spacing_tolerance_is_inclusive(self) -> None:
        """Values at the tolerance endpoints pass, while values beyond them fail."""

        for factor in (1.35, 1.65, 1.85, 2.15):
            with self.subTest(factor=factor):
                self.assertTrue(is_allowed_spacing(factor, [1.5, 2.0], 0.15))
        for factor in (1.34, 1.66, 1.84, 2.16):
            with self.subTest(factor=factor):
                self.assertFalse(is_allowed_spacing(factor, [1.5, 2.0], 0.15))

    def test_only_selected_page_range_is_checked(self) -> None:
        """Preliminaries and final sections outside the supplied body range are ignored."""

        document = Document([prose_page(1, factor=1.0), prose_page(2), prose_page(3, factor=1.0)])
        self.assertTrue(verify_line_spacing(document, rules()["line_spacing"], 2, 2).passed)

    def test_not_enough_line_pairs_is_uncertain(self) -> None:
        """One line or one short group is not enough evidence of a global violation."""

        for count in (1, 3):
            with self.subTest(count=count):
                result = verify_line_spacing(Document([prose_page(count=count)]), rules()["line_spacing"], 1, 1)
                self.assertEqual(result.violations, [])
                self.assertTrue(result.uncertainties)

    def test_incomparable_lines_do_not_form_spacing_evidence(self) -> None:
        """Missing metrics, different font sizes, columns and short lines are excluded."""

        rule = rules()["line_spacing"]
        page = Page(1, 612, 792, [])
        first = line(y=100)
        cases = [line(y=118, size=18), line(x=510, y=118, right=610), line(y=500)]
        missing = line(y=118)
        missing.baseline_y = None
        cases.append(missing)
        for second in cases:
            with self.subTest(second=second):
                self.assertIsNone(spacing_ratio(first, second, page, rule))
        self.assertIsNone(spacing_ratio(line(right=120), line(y=118, right=120), page, rule))

    def test_line_order_does_not_change_measured_groups(self) -> None:
        """PyMuPDF extraction order is normalized by baseline and x coordinate."""

        page = prose_page()
        expected = page_spacing_groups(page, rules()["line_spacing"])
        page.text_blocks[0].lines.reverse()
        self.assertEqual(page_spacing_groups(page, rules()["line_spacing"]), expected)

    def test_document_compliance_threshold_is_inclusive(self) -> None:
        """Nine allowed groups out of ten satisfy the configured 90 percent threshold."""

        document = Document([prose_page(n) for n in range(1, 10)] + [prose_page(10, factor=1.0)])
        self.assertTrue(verify_line_spacing(document, rules()["line_spacing"], 1, 10).passed)
        document.pages[0] = prose_page(1, factor=1.0)
        self.assertEqual([v.page_number for v in verify_line_spacing(document, rules()["line_spacing"], 1, 10).violations], [1, 10])

    def test_guide_allows_single_spaced_abstract_but_not_body(self) -> None:
        """The abstract exception is section-scoped, not a document-wide permission."""

        document = Document([prose_page(1, factor=1.0), prose_page(2, factor=1.0)])
        result = verify_document_spacing(document, {"spanish_abstract": [(1, 1)]}, rules("sep-guide")["line_spacing"])
        self.assertEqual([(v.page_number, v.violation_id) for v in result.violations], [(2, "line_spacing.too_small")])

    def test_guide_requires_consistency_outside_abstract(self) -> None:
        """Both factors can be legal individually while their mixture violates consistency."""

        result = verify_document_spacing(Document([prose_page(1), prose_page(2, factor=2.0)]),
                                         {}, rules("sep-guide")["line_spacing"])
        self.assertEqual(len(result.violations), 1)
        self.assertIsNone(result.violations[0].page_number)
        self.assertIn("mezcla", result.violations[0].message)
        self.assertTrue(verify_document_spacing(Document([prose_page(1), prose_page(2, factor=2.0)]),
                        {"spanish_abstract": [(2, 2)]}, rules("sep-guide")["line_spacing"]).passed)

    def test_guide_excludes_configured_sections_and_monospace_prose(self) -> None:
        """Index and code formatting do not contaminate ordinary paragraph leading."""

        document = Document([prose_page(1, factor=1.0), prose_page(2, factor=1.0, font="Courier"), prose_page(3)])
        result = verify_document_spacing(document, {"table_of_contents": [(1, 1)]}, rules("sep-guide")["line_spacing"])
        self.assertTrue(result.passed)

    def test_disabled_consistency_does_not_reject_mixed_legal_factors(self) -> None:
        """Capabilities are only enforced when their rule properties enable them."""

        rule = rules("sep-guide")["line_spacing"]
        rule["consistent"] = False
        result = verify_document_spacing(Document([prose_page(1), prose_page(2, factor=2.0)]), {}, rule)
        self.assertTrue(result.passed)


class TypographyTests(unittest.TestCase):
    """Font variants are normalized while distinct body families remain distinguishable."""

    def test_subset_prefixes_and_style_variants_share_family(self) -> None:
        """Bold, italic and subset prefixes alone are not inconsistent typography."""

        for font in ("ABCDEF+Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic"):
            with self.subTest(font=font):
                self.assertEqual(font_family(font), "times")
        self.assertEqual(font_family("CMR10"), font_family("CMBX12"))

    def test_uniform_body_family_passes(self) -> None:
        """A body with one family satisfies the guide's consistency requirement."""

        self.assertTrue(verify_typography(Document([prose_page()]), rules("sep-guide")["typography"]).passed)

    def test_inconsistent_body_families_fail(self) -> None:
        """Significant use of a second family is a confirmed document-level violation."""

        result = verify_typography(Document([prose_page(1), prose_page(2, font="Helvetica")]), rules("sep-guide")["typography"])
        self.assertEqual(len(result.violations), 1)
        self.assertIsNone(result.violations[0].page_number)

    def test_short_headings_do_not_change_body_family(self) -> None:
        """An unrelated font on a standalone heading is not body-font inconsistency."""

        page = prose_page()
        page.text_blocks.insert(0, block(line("Introducción", y=60, size=24, font="Helvetica")))
        self.assertTrue(verify_typography(Document([page]), rules("sep-guide")["typography"]).passed)

    def test_missing_font_metadata_is_inconclusive(self) -> None:
        """No identifiable family must not be reported as successful typography verification."""

        page = prose_page()
        for item in page.text_blocks[0].lines:
            item.font_names = ()
        result = verify_typography(Document([page]), rules("sep-guide")["typography"])
        self.assertEqual(result.violations, [])
        self.assertTrue(result.uncertainties)

    def test_verification_does_not_mutate_text_geometry(self) -> None:
        """Font classification and spacing measurement leave extracted objects untouched."""

        document = Document([prose_page()])
        before = deepcopy(document)
        verify_typography(document, rules("sep-guide")["typography"])
        verify_document_spacing(document, {}, rules("sep-guide")["line_spacing"])
        self.assertEqual(document, before)
