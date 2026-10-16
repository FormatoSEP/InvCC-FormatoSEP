"""Business examples and inclusive tolerance boundaries for paper dimensions."""

import unittest

from models import Document, Page
from page_size_verifier import verify_page_size
from fixtures import CM, rules


class PageSizeTests(unittest.TestCase):
    """Accept configured Letter dimensions, not A4 or out-of-range dimensions."""

    def test_letter_size_passes(self) -> None:
        """The configured Letter page measures 21.59 by 27.94 cm."""

        result = verify_page_size(Document([Page(1, 612, 792, [])]), rules()["page_size"])
        self.assertTrue(result.passed)

    def test_a4_and_landscape_letter_fail(self) -> None:
        """Similar standard paper and swapped dimensions are not accepted as Letter."""

        for width, height in ((21, 29.7), (27.94, 21.59)):
            with self.subTest(width=width, height=height):
                result = verify_page_size(Document([Page(4, width * CM, height * CM, [])]), rules()["page_size"])
                self.assertEqual([(v.page_number, v.violation_id) for v in result.violations],
                                 [(4, "page_size.not_letter")])

    def test_tolerance_boundaries_are_inclusive(self) -> None:
        """Exactly the permitted deviation on either axis is still compliant."""

        for width, height in ((21.49, 27.94), (21.69, 27.94), (21.59, 27.84), (21.59, 28.04)):
            with self.subTest(width=width, height=height):
                result = verify_page_size(Document([Page(1, width * CM, height * CM, [])]), rules()["page_size"])
                self.assertTrue(result.passed, result.violations)

    def test_outside_either_tolerance_fails(self) -> None:
        """A hundredth of a centimeter beyond either limit is rejected."""

        for width, height in ((21.48, 27.94), (21.70, 27.94), (21.59, 27.83), (21.59, 28.05)):
            with self.subTest(width=width, height=height):
                result = verify_page_size(Document([Page(1, width * CM, height * CM, [])]), rules()["page_size"])
                self.assertEqual(len(result.violations), 1)

    def test_only_failing_physical_pages_are_reported(self) -> None:
        """Nonconsecutive page numbers remain physical, not list indices."""

        result = verify_page_size(Document([Page(2, 612, 792, []), Page(9, 595, 842, [])]), rules()["page_size"])
        self.assertEqual([v.page_number for v in result.violations], [9])

    def test_dimensions_come_from_selected_rule(self) -> None:
        """The verifier does not hardcode its accepted dimensions."""

        rule = {"width": 21, "height": 29.7, "tolerance": {"width": 0.1, "height": 0.1}}
        self.assertTrue(verify_page_size(Document([Page(1, 21 * CM, 29.7 * CM, [])]), rule).passed)
