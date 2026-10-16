"""Deterministic body-boundary evidence and printed page-number requirements."""

from copy import deepcopy
import unittest

from models import Document, OutlineEntry, PageLabel
from page_numbering_verifier import (find_number_candidates, matches_number_style, select_candidate,
                                     to_roman, verify_main_position, verify_page_numbering,
                                     verify_preliminary_position)
from structure_detector import detect_main_content_start
from fixtures import CM, block, line, numbered_page, rules


class BoundaryTests(unittest.TestCase):
    """Reconcile independent metadata sources without guessing a boundary on conflict."""

    def test_bookmark_alone_identifies_body_start(self) -> None:
        """Visible thesis metadata need not include PDF page labels."""

        result = detect_main_content_start(Document([], [OutlineEntry(1, "Introducción", 7)]), rules()["document_structure"])
        self.assertEqual((result.status, result.page_number, result.sources), ("detected", 7, ["bookmarks"]))

    def test_roman_to_arabic_restart_alone_identifies_body(self) -> None:
        """A label transition to Arabic page one can supply the boundary without bookmarks."""

        for roman in (PageLabel(1, "r", 1, ""), PageLabel(1, "R", 1, ""), PageLabel(1, "", 1, "iv")):
            with self.subTest(roman=roman):
                document = Document([], page_labels=[PageLabel(8, "D", 1, ""), roman])
                result = detect_main_content_start(document, rules()["document_structure"])
                self.assertEqual((result.status, result.page_number), ("detected", 8))

    def test_agreeing_sources_identify_one_boundary(self) -> None:
        """Two agreeing sources reinforce a location, not create duplicate candidates."""

        document = Document([], [OutlineEntry(1, "Introducción", 7)],
                            [PageLabel(1, "r", 1, ""), PageLabel(7, "D", 1, "")])
        result = detect_main_content_start(document, rules()["document_structure"])
        self.assertEqual(result.status, "detected")
        self.assertEqual(result.page_number, 7)
        self.assertEqual(result.sources, ["bookmarks", "page_labels"])

    def test_disagreeing_sources_are_inconclusive(self) -> None:
        """Neither bookmark nor label evidence silently takes priority on disagreement."""

        document = Document([], [OutlineEntry(1, "Introducción", 9)],
                            [PageLabel(1, "r", 1, ""), PageLabel(7, "D", 1, "")])
        result = detect_main_content_start(document, rules()["document_structure"])
        self.assertEqual(result.status, "conflict")
        self.assertIsNone(result.page_number)

    def test_multiple_matching_bookmark_pages_are_ambiguous(self) -> None:
        """Multiple Introduction locations are not resolved by arbitrary input order."""

        entries = [OutlineEntry(1, "Introducción", 9), OutlineEntry(1, "Introducción", 7)]
        result = detect_main_content_start(Document([], entries), rules()["document_structure"])
        self.assertEqual(result.status, "conflict")
        self.assertIsNone(result.page_number)

    def test_duplicate_bookmarks_at_same_page_are_not_a_conflict(self) -> None:
        """Two metadata entries at one physical page still represent one boundary."""

        entries = [OutlineEntry(1, "Introducción", 7), OutlineEntry(2, "Introducción", 7)]
        self.assertEqual(detect_main_content_start(Document([], entries), rules()["document_structure"]).page_number, 7)

    def test_multiple_label_transitions_are_ambiguous(self) -> None:
        """Repeated Roman-to-Arabic restarts must not silently pick the first one."""

        labels = [PageLabel(1, "r", 1, ""), PageLabel(7, "D", 1, ""),
                  PageLabel(12, "r", 1, ""), PageLabel(14, "D", 1, "")]
        self.assertEqual(detect_main_content_start(Document([], page_labels=labels), rules()["document_structure"]).status, "conflict")

    def test_missing_evidence_does_not_guess_first_page(self) -> None:
        """No metadata means an undetermined boundary, not an invented body start."""

        result = detect_main_content_start(Document([]), rules()["document_structure"])
        self.assertEqual(result.status, "undetermined")
        self.assertIsNone(result.page_number)

    def test_arabic_continuation_is_not_a_body_restart(self) -> None:
        """An Arabic label starting at two is not the configured page-one transition."""

        labels = [PageLabel(1, "r", 1, ""), PageLabel(7, "D", 2, "")]
        self.assertEqual(detect_main_content_start(Document([], page_labels=labels), rules()["document_structure"]).status, "undetermined")


class NumberingTests(unittest.TestCase):
    """Use explicit printed values and positions instead of metadata as a substitute."""

    def test_lowercase_roman_conversion_handles_subtractive_values(self) -> None:
        """Number conversion preserves valid lowercase Roman sequences."""

        for number, expected in ((1, "i"), (4, "iv"), (9, "ix"), (19, "xix"), (49, "xlix"), (1999, "mcmxcix")):
            with self.subTest(number=number):
                self.assertEqual(to_roman(number), expected)

    def test_hidden_cover_counts_as_one_and_preliminaries_start_at_two(self) -> None:
        """A correct title/preliminary/body sequence has no numbering findings."""

        document = Document([numbered_page(1, None), numbered_page(2, "ii"),
                             numbered_page(3, "1", "top_right"), numbered_page(4, "2", "top_right")])
        self.assertTrue(verify_page_numbering(document, rules()["page_numbering"], 3).passed)

    def test_visible_cover_number_is_a_confirmed_violation(self) -> None:
        """Both Arabic one and Roman i are prohibited on the title page."""

        for text in ("i", "1"):
            with self.subTest(text=text):
                result = verify_page_numbering(Document([numbered_page(1, text)]), rules()["page_numbering"], 2)
                self.assertEqual([(v.page_number, v.violation_id) for v in result.violations], [(1, "numbering.title.visible")])

    def test_uppercase_romans_and_arabic_preliminaries_fail_style(self) -> None:
        """The preliminary rule requires lowercase Roman, not merely numeric-looking text."""

        for value in ("II", "2"):
            with self.subTest(value=value):
                result = verify_page_numbering(Document([numbered_page(1, None), numbered_page(2, value)]), rules()["page_numbering"], 3)
                self.assertIn("numbering.preliminary.wrong_style", [v.violation_id for v in result.violations])

    def test_roman_main_number_fails_style(self) -> None:
        """Body pages use Arabic numbering even if metadata claims another style."""

        document = Document([numbered_page(1, None), numbered_page(2, "i", "top_right")])
        result = verify_page_numbering(document, rules()["page_numbering"], 2)
        self.assertIn("numbering.main.wrong_style", [v.violation_id for v in result.violations])

    def test_preliminary_and_body_values_are_verified(self) -> None:
        """Correct styles do not excuse gaps or an incorrect body first number."""

        document = Document([numbered_page(1, None), numbered_page(2, "iii"), numbered_page(3, "2", "top_right")])
        result = verify_page_numbering(document, rules()["page_numbering"], 3)
        self.assertEqual([v.page_number for v in result.violations], [2, 3])
        self.assertIn("'ii'", result.violations[0].message)
        self.assertIn("'1'", result.violations[1].message)

    def test_missing_visible_number_is_reported(self) -> None:
        """The absence of a body number is not a successful or inconclusive check."""

        result = verify_page_numbering(Document([numbered_page(1, None), numbered_page(2, None)]), rules()["page_numbering"], 2)
        self.assertEqual(len(result.violations), 1)
        self.assertEqual(result.violations[0].page_number, 2)

    def test_top_left_body_number_fails_position(self) -> None:
        """Finding the expected value in the wrong corner must still fail placement."""

        result = verify_page_numbering(Document([numbered_page(1, None), numbered_page(2, "1", "top_left")]), rules()["page_numbering"], 2)
        self.assertIn("numbering.main.wrong_position", [v.violation_id for v in result.violations])

    def test_preliminary_bottom_distance_is_inclusive(self) -> None:
        """Exactly two centimeters is accepted, while less than two is not."""

        for distance in (2.0, 1.9):
            with self.subTest(distance=distance):
                page = numbered_page(2, "ii", bottom=distance)
                violations = []
                verify_preliminary_position(page, page.text_blocks[0].lines[0], rules()["page_numbering"]["preliminary_pages"], violations)
                self.assertEqual(bool(violations), distance < 2.0)

    def test_main_position_distances_depend_on_selected_profile(self) -> None:
        """A 2.2 cm top/right distance satisfies regulation but not the guide."""

        page = numbered_page(2, "1", "top_right", top=2.2, right=2.2)
        for profile, expected_count in (("sep-regulation", 0), ("sep-guide", 2)):
            with self.subTest(profile=profile):
                violations = []
                verify_main_position(page, page.text_blocks[0].lines[0], rules(profile)["page_numbering"]["main_content"], violations)
                self.assertEqual(len(violations), expected_count)

    def test_preceding_blank_sheet_does_not_count_as_title(self) -> None:
        """A physical blank page shifts the title position but not its logical count."""

        blank = numbered_page(1, None)
        blank.is_blank = True
        document = Document([blank, numbered_page(2, None), numbered_page(3, "ii"), numbered_page(4, "1", "top_right")])
        self.assertTrue(verify_page_numbering(document, rules()["page_numbering"], 4).passed)

    def test_unknown_cover_only_blocks_checks_that_require_its_count(self) -> None:
        """Even without a cover, preliminary styles and body placement remain checkable."""

        document = Document([numbered_page(1, "ii"), numbered_page(2, "i", "top_right")])
        result = verify_page_numbering(document, rules()["page_numbering"], 2, title_page_identified=False)
        self.assertTrue(result.uncertainties)
        self.assertEqual([v.violation_id for v in result.violations], ["numbering.main.wrong_style"])

    def test_number_inside_merged_index_block_is_found(self) -> None:
        """An isolated text block is not required for a bottom-center Roman number."""

        page = numbered_page(2, None)
        number = line("ii", x=300, y=710, right=312)
        page.text_blocks = [block(line("Introducción ........ 1", y=680), number)]
        self.assertEqual(find_number_candidates(page), [number])

    def test_duplicate_expected_numbers_are_reported(self) -> None:
        """Repeated correct values are not silently treated as one valid number."""

        page = numbered_page(2, "ii")
        page.text_blocks.append(deepcopy(page.text_blocks[0]))
        violations = []
        select_candidate(page, "ii", "lower_roman", violations, "preliminary")
        self.assertEqual(len(violations), 1)

    def test_unsupported_style_raises_configuration_error(self) -> None:
        """Unknown styles are not quietly interpreted as Arabic or Roman."""

        with self.assertRaises(ValueError):
            matches_number_style("1", "unsupported")
