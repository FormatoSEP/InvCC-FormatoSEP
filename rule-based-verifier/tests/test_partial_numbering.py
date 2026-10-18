"""Local numbering checks remain independent of an unresolved global sequence."""

import unittest

from fixtures import numbered_page, rules
from models import Document
from page_numbering_verifier import verify_partial_page_numbering


class PartialNumberingTests(unittest.TestCase):
    """Use explicit section membership rather than inferring it from number style."""

    def test_unknown_pages_are_not_classified_from_their_printed_number(self):
        """No identified section means no guessed style, position or sequence failure."""
        document = Document([numbered_page(1, "ii", "top_left")])
        result = verify_partial_page_numbering(document, rules()["page_numbering"], [], set(), set())
        self.assertEqual(result.violations, [])

    def test_identified_sections_still_require_the_configured_number_style(self):
        """A wrong style cannot masquerade as membership in the other thesis part."""
        document = Document([numbered_page(1, "2"), numbered_page(2, "ii", "top_right")])
        result = verify_partial_page_numbering(document, rules()["page_numbering"], [], {1}, {2})
        self.assertEqual([(item.page_number, item.violation_id) for item in result.violations],
                         [(1, "numbering.preliminary.wrong_style"), (2, "numbering.main.wrong_style")])

    def test_displaced_cover_is_checked_without_treating_unknown_page_as_cover(self):
        """Only the uniquely recognized cover is subject to hidden-number verification."""
        document = Document([numbered_page(1, "1", "top_right"), numbered_page(2, "i")])
        result = verify_partial_page_numbering(document, rules()["page_numbering"], [2], set(), set())
        self.assertEqual([(item.page_number, item.violation_id) for item in result.violations],
                         [(2, "numbering.title.visible")])

    def test_local_checks_do_not_guess_sequence_values(self):
        """Nonconsecutive values may still have valid styles and positions."""
        document = Document([numbered_page(1, "v"), numbered_page(2, "8", "top_right")])
        result = verify_partial_page_numbering(document, rules()["page_numbering"], [], {1}, {2})
        self.assertEqual(result.violations, [])
