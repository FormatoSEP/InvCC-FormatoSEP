"""Check margin roles, observable infringements and header/number exclusions."""

from copy import deepcopy
import unittest

from margin_verifier import (classify_horizontal_layout, detect_running_headers, horizontal_roles,
                             is_page_number_line, measure_minimum_margins, verify_margins)
from models import Document, Page
from fixtures import CM, block, frame_page, line, rules


def fragmented_page(number=2, left=3.5, right=3.1, counts=(2, 3), size=12, numbered=False):
    """Place explicit short paragraph groups, separated by gaps larger than line spacing."""
    blocks = []
    y = 100
    for group, count in enumerate(counts):
        blocks.append(block(*(line(
            f"{group + 1}. Texto de lista" if numbered else f"Texto del párrafo {group}, renglón {index}.",
            x=left * CM, right=612 - right * CM, y=y + index * size * 1.5, size=size)
            for index in range(count))))
        y += count * size * 1.5 + 60
    return Page(number, 612, 792, blocks)


class MarginTests(unittest.TestCase):
    """Protect physical binding layouts and distinguish whitespace from infringements."""

    def test_fixed_left_inner_and_symmetric_layouts_pass(self) -> None:
        """Symmetric digital margins are both judged as external margins."""

        for left, right in ((3.5, 2.5), (2.75, 2.75)):
            with self.subTest(left=left, right=right):
                document = Document([frame_page(n, left, right) for n in (1, 2, 3)])
                self.assertTrue(verify_margins(document, rules()["margin"]).passed)

    def test_mirrored_layout_allows_right_inner_on_alternate_pages(self) -> None:
        """Either parity may carry the internal right margin if it alternates consistently."""

        for first_side in ("left", "right"):
            with self.subTest(first_side=first_side):
                pages = [frame_page(n, 3.5, 2.5) if (n % 2 == 1) == (first_side == "left")
                         else frame_page(n, 2.5, 3.5) for n in (1, 2, 3, 4)]
                self.assertTrue(verify_margins(Document(pages), rules()["margin"]).passed)

    def test_fixed_right_inner_layout_is_invalid(self) -> None:
        """A larger margin only on the right is not a mirrored binding layout."""

        result = verify_margins(Document([frame_page(n, 2.5, 3.5) for n in (1, 2, 3)]), rules()["margin"])
        self.assertTrue(result.violations)
        self.assertIn("solo a la derecha", result.violations[0].message)

    def test_inconsistent_alternation_is_invalid(self) -> None:
        """Different internal sides on the same parity cannot form a mirrored layout."""

        margins = {1: {"left": 3.5, "right": 2.5}, 2: {"left": 2.5, "right": 3.5},
                   3: {"left": 2.5, "right": 3.5}}
        self.assertEqual(classify_horizontal_layout(margins, 0.25).mode, "inconsistent")

    def test_symmetry_tolerance_is_inclusive(self) -> None:
        """A 0.25 cm difference remains symmetric, but a larger one does not."""

        self.assertEqual(classify_horizontal_layout({1: {"left": 3.0, "right": 2.75}}, 0.25).mode, "symmetric")
        self.assertEqual(classify_horizontal_layout({1: {"left": 3.01, "right": 2.75}}, 0.25).mode, "left_inner")

    def test_mirrored_roles_use_physical_parity(self) -> None:
        """Missing PDF pages in a filtered document do not change left/right roles."""

        layout = classify_horizontal_layout({2: {"left": 2.5, "right": 3.5},
                                             7: {"left": 3.5, "right": 2.5}}, 0.25)
        self.assertEqual(horizontal_roles(layout, 2), {"right": "inner", "left": "outer"})
        self.assertEqual(horizontal_roles(layout, 7), {"left": "inner", "right": "outer"})

    def test_all_four_minimum_margins_are_measured_in_centimeters(self) -> None:
        """Explicit box edges produce the expected centimeter distances."""

        page = frame_page(left=3.5, right=2.5, top=2.75, bottom=2.75)
        measured = measure_minimum_margins(page)
        for side, value in {"left": 3.5, "right": 2.5, "top": 2.75, "bottom": 2.75}.items():
            self.assertAlmostEqual(measured[side], value)

    def test_minimum_infringements_are_localized_by_side(self) -> None:
        """Changing one frame edge identifies that side rather than all pages."""

        cases = [(dict(left=3.0), "inner"), (dict(right=2.0), "outer"),
                 (dict(top=2.0), "top"), (dict(bottom=2.0), "bottom")]
        for parameters, side in cases:
            with self.subTest(side=side):
                result = verify_margins(Document([frame_page(4, **parameters)]), rules()["margin"])
                self.assertIn((4, f"margin.{side}.too_small"),
                              [(v.page_number, v.violation_id) for v in result.violations])

    def test_horizontal_maximum_is_checked_for_continuous_text(self) -> None:
        """A consistently narrow prose frame is evidence of an excessive horizontal margin."""

        result = verify_margins(Document([frame_page(3, left=4.0)]), rules()["margin"])
        self.assertIn((3, "margin.inner.too_large"), [(v.page_number, v.violation_id) for v in result.violations])

    def test_inner_margin_measurement_tolerance_is_inclusive(self) -> None:
        """The measurement tolerance permits its endpoints but not larger deviations."""

        for left, expected_id in ((3.45, None), (3.44, "margin.inner.too_small"),
                                  (3.55, None), (3.56, "margin.inner.too_large")):
            with self.subTest(left=left):
                result = verify_margins(Document([frame_page(left=left)]), rules()["margin"])
                ids = [v.violation_id for v in result.violations]
                if expected_id is None:
                    self.assertEqual(ids, [])
                else:
                    self.assertIn(expected_id, ids)

    def test_guide_maximum_is_used_only_when_selected(self) -> None:
        """The same 4 cm inner margin fails regulation but satisfies guide configuration."""

        document = Document([frame_page(n, left=4.0) for n in (1, 2, 3)])
        self.assertTrue(verify_margins(document, rules("sep-guide")["margin"]).passed)
        self.assertIn("margin.inner.too_large", [v.violation_id for v in verify_margins(document, rules()["margin"]).violations])

    def test_short_centered_heading_does_not_establish_a_maximum_margin(self) -> None:
        """A chapter heading far below the top edge must not fail a maximum check."""

        page = Page(1, 612, 792, [block(line("Introducción", x=230, y=200, right=400, size=24))])
        result = verify_margins(Document([page]), rules()["margin"])
        self.assertEqual(result.violations, [])
        self.assertTrue(result.uncertainties)

    def test_vertical_maximum_is_a_document_level_inference(self) -> None:
        """An excessive top frame across enough pages is reported without a fabricated page."""

        document = Document([frame_page(n, top=4.0) for n in (1, 2, 3)])
        result = verify_margins(document, rules()["margin"])
        self.assertIn((None, "margin.top.too_large"), [(v.page_number, v.violation_id) for v in result.violations])

    def test_excessive_bottom_frame_is_a_global_infringement(self) -> None:
        """A consistently wide bottom frame is not dismissed as merely short content."""

        result = verify_margins(Document([frame_page(n, bottom=4.0) for n in (1, 2, 3)]), rules()["margin"])
        self.assertIn((None, "margin.bottom.too_large"), [(v.page_number, v.violation_id) for v in result.violations])

    def test_chapter_opening_does_not_override_other_top_frame_evidence(self) -> None:
        """Extra space above one chapter is not proof that the document frame is too wide."""

        document = Document([frame_page(1, top=6), frame_page(2), frame_page(3)])
        self.assertNotIn("margin.top.too_large", [v.violation_id for v in verify_margins(document, rules()["margin"]).violations])

    def test_insufficient_text_is_uncertain_not_a_maximum_failure(self) -> None:
        """A blank page cannot establish the document's horizontal or vertical frame."""

        result = verify_margins(Document([Page(1, 612, 792, [], is_blank=True)]), rules()["margin"])
        self.assertEqual(result.violations, [])
        self.assertEqual(len(result.uncertainties), 2)

    def test_multiline_recurring_headers_are_excluded(self) -> None:
        """Changing digits do not hide a repeated multiline header."""

        headers = [block(line("1.1 JUSTIFICACIÓN", y=30), line("CAPÍTULO 1 INTRODUCCIÓN", y=44)),
                   block(line("1.2 JUSTIFICACIÓN", y=31), line("CAPÍTULO 1 INTRODUCCIÓN", y=45))]
        pages = [frame_page(n) for n in (1, 2)]
        for page, header in zip(pages, headers):
            page.text_blocks.insert(0, header)
        excluded = detect_running_headers(Document(pages), 2.5)
        self.assertEqual(excluded, {id(header) for header in headers})
        self.assertAlmostEqual(measure_minimum_margins(pages[0], excluded)["top"], 2.75)

    def test_body_text_at_same_height_is_not_a_running_header(self) -> None:
        """Different short continuations remain evidence of a top-margin infringement."""

        first = block(line("Primera continuación del cuerpo", y=30))
        second = block(line("Otra continuación diferente", y=30))
        document = Document([Page(1, 612, 792, [first]), Page(2, 612, 792, [second])])
        self.assertEqual(detect_running_headers(document, 2.5), set())
        result = verify_margins(document, rules()["margin"])
        self.assertEqual([v.page_number for v in result.violations if v.violation_id == "margin.top.too_small"], [1, 2])

    def test_number_exclusion_does_not_hide_cover_year(self) -> None:
        """Top-left numbers are ignored, but the centered title-page year is content."""

        page = Page(1, 612, 792, [])
        self.assertTrue(is_page_number_line(line("1", x=60, y=50, right=70), page))
        self.assertFalse(is_page_number_line(line("2026", x=290, y=730, right=320), page))

    def test_margin_measurement_does_not_mutate_document(self) -> None:
        """Verification only reads the extracted page objects."""

        document = Document([frame_page(n) for n in (1, 2, 3)])
        original = deepcopy(document)
        verify_margins(document, rules()["margin"])
        self.assertEqual(document, original)

    def test_short_paragraphs_share_an_established_excessive_margin(self):
        """Two short groups can corroborate the frame even with one unfinished final line."""
        short = fragmented_page()
        last = short.text_blocks[-1].lines
        last[-1].bounding_box = (last[-1].bounding_box[0], last[-1].bounding_box[1],
                                612 - 7 * CM, last[-1].bounding_box[3])
        short.text_blocks[-1] = block(*last)
        result = verify_margins(Document([frame_page(1, right=3.1), short]), rules()["margin"])
        self.assertEqual([v.page_number for v in result.violations
                          if v.violation_id == "margin.outer.too_large"], [1, 2])

    def test_short_groups_do_not_establish_their_own_frame(self):
        """Many isolated short paragraphs cannot bootstrap a supposedly reliable frame."""
        result = verify_margins(Document([fragmented_page(1), fragmented_page(2)]), rules()["margin"])
        self.assertFalse(any(v.violation_id == "margin.outer.too_large" for v in result.violations))
        self.assertTrue(result.uncertainties)

    def test_fragmented_content_with_too_few_lines_is_not_promoted(self):
        """The fallback preserves the five-line evidence minimum."""
        result = verify_margins(Document([frame_page(1, right=3.1), fragmented_page(counts=(2, 2))]), rules()["margin"])
        self.assertEqual([v.page_number for v in result.violations
                          if v.violation_id == "margin.outer.too_large"], [1])

    def test_indented_quotes_do_not_redefine_the_body_frame(self):
        """Short quotes with a narrower frame are not evidence of excessive page margins."""
        for left, right in ((4.2, 3.1), (4.2, 4.0), (3.5, 4.0)):
            with self.subTest(left=left, right=right):
                result = verify_margins(Document([frame_page(1, right=3.1),
                    fragmented_page(left=left, right=right)]), rules()["margin"])
                self.assertFalse(any(v.page_number == 2 and v.violation_id == "margin.outer.too_large"
                                     for v in result.violations))

    def test_repeated_large_headings_do_not_supply_prose_evidence(self):
        """Matching edges alone do not make larger-font headings body prose."""
        result = verify_margins(Document([frame_page(1, right=3.1),
            fragmented_page(size=18)]), rules()["margin"])
        self.assertFalse(any(v.page_number == 2 and v.violation_id == "margin.outer.too_large"
                             for v in result.violations))

    def test_numbered_lists_are_not_pooled_as_short_paragraphs(self):
        """Existing list exclusions remain active in the fallback path."""
        result = verify_margins(Document([frame_page(1, right=3.1),
            fragmented_page(numbered=True)]), rules()["margin"])
        self.assertFalse(any(v.page_number == 2 and v.violation_id == "margin.outer.too_large"
                             for v in result.violations))

    def test_inconsistent_right_edges_do_not_establish_consensus(self):
        """A few aligned lines do not turn ragged short groups into a justified frame."""
        page = fragmented_page(counts=(2, 4))
        group = page.text_blocks[-1].lines
        for item in group[:2]:
            x0, y0, _, y1 = item.bounding_box
            item.bounding_box = (x0, y0, 612 - 5 * CM, y1)
        page.text_blocks[-1] = block(*group)
        result = verify_margins(Document([frame_page(1, right=3.1), page]), rules()["margin"])
        self.assertFalse(any(v.page_number == 2 and v.violation_id == "margin.outer.too_large"
                             for v in result.violations))

    def test_fragmented_text_can_match_a_mirrored_frame(self):
        """References on the corresponding binding side preserve valid alternating margins."""
        document = Document([frame_page(1), frame_page(2, left=2.5, right=3.5),
                             fragmented_page(4, left=2.5, right=3.5)])
        result = verify_margins(document, rules()["margin"])
        self.assertEqual(result.violations, [])

    def test_valid_short_paragraph_frame_does_not_add_failures(self):
        """Recovering prose evidence does not make a valid frame fail a margin check."""
        result = verify_margins(Document([frame_page(1), fragmented_page(right=2.5)]), rules()["margin"])
        self.assertEqual(result.violations, [])
